"""Forward-kinematic 2D cutouts. Parts share the renderer and texture cache used by sprites."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
from typing import TYPE_CHECKING

from .assets import AssetDirectory
from .polygon_art import PolygonArt
from .world2d import Sprite, SpriteSampling, Transform2D, Vec2, sprite_sampling

if TYPE_CHECKING:
    from .animation2d import AnimationController2D


@dataclass(frozen=True, slots=True)
class _Pose:
    position: Vec2 = Vec2()
    rotation: float = 0.
    scale: Vec2 = Vec2(1, 1)

    def apply(self, bone: Transform2D) -> None:
        bone.position, bone.rotation_degrees, bone.scale = self.position, self.rotation, self.scale

    def between(self, other: _Pose, t: float) -> _Pose:
        arc = (other.rotation - self.rotation + 180.) % 360. - 180.
        return _Pose(self.position + (other.position - self.position) * t, self.rotation + t * arc,
                     self.scale + (other.scale - self.scale) * t)


@dataclass(frozen=True, slots=True)
class _Track:
    times: tuple[float, ...]
    poses: tuple[_Pose, ...]

    def sample(self, time: float) -> _Pose:
        index = bisect_right(self.times, time)
        if index == 0 or index == len(self.times):
            return self.poses[0 if index == 0 else -1]
        t = (time - self.times[index-1]) / (self.times[index] - self.times[index-1])
        return self.poses[index-1].between(self.poses[index], t)


@dataclass(frozen=True, slots=True)
class _Clip:
    duration: float
    loop: bool
    tracks: Mapping[str, _Track]


class CutoutRig:
    """A reusable rigid-part animation instance. Local bone positions use world units."""

    def __init__(self, assets: AssetDirectory, path: str | Path, *, transform: Transform2D | None = None,
                 layer: int = 0, visible: bool = True, sampling: SpriteSampling = "inherit",
                 initial_clip: str | None = None, flip_x: bool = False, flip_y: bool = False) -> None:
        from .scene_file import _boolean, _field, _integer, _number, _record, _records, _region, _string, _vec2

        self.path = Path(path)
        source = assets._path(path)
        self.transform = transform if transform is not None else Transform2D()
        # Facing belongs to the artwork. The gameplay root can also carry a collider.
        self._visual = Transform2D(parent=self.transform)
        self.flip_x, self.flip_y = flip_x, flip_y
        self.initial_clip = initial_clip
        self.clip_name: str | None = None
        self.playing = False
        self.time = 0.
        self.on_clip_event: Callable[[str, str, int, str], None] | None = None
        self.animation_controller: AnimationController2D | None = None
        self.bones: dict[str, Transform2D] = {}
        self._rest: dict[str, _Pose] = {}
        self.parts: dict[str, Sprite] = {}
        self.clips: dict[str, _Clip] = {}
        self._layers: dict[str, int] = {}
        self._skin: dict[str,list[list[tuple[Transform2D,Vec2,float]]]] = {}

        def pose(row: Mapping[str, object], rest: _Pose) -> _Pose:
            scale = _vec2(row["scale"]) if "scale" in row else rest.scale
            if not (scale.x and scale.y):
                raise ValueError("Bone scale must be nonzero")
            return _Pose(_vec2(row["position"]) if "position" in row else rest.position,
                         _number(row, "rotation_degrees") if "rotation_degrees" in row else rest.rotation, scale)

        with _field(str(path)):
            if source.suffix.lower() != ".json":
                raise ValueError("Expected a rig JSON asset")
            doc = _record(json.loads(source.read_bytes()))
            if _integer(doc["version"], "version") != 1:
                raise ValueError("Unknown cutout rig version")
            parents: dict[str, str] = {}
            for bone in _records(doc["bones"], "bones"):
                name = _string(bone["id"])
                if name in self.bones:
                    raise ValueError(f"Duplicate bone {name!r}")
                self.bones[name] = Transform2D(parent=self._visual)
                self._rest[name] = pose(bone, _Pose())
                self._rest[name].apply(self.bones[name])
                if bone.get("parent") is not None:
                    parents[name] = _string(bone["parent"])
            for name, parent in parents.items():
                self.bones[name].parent = self.bones[parent]
            for node in self.bones.values():
                node.world_matrix()
            for part in _records(doc["parts"], "parts"):
                name = _string(part["id"])
                if name in self.parts:
                    raise ValueError(f"Duplicate part {name!r}")
                source_name = _string(part["texture"])
                assets._path(source_name)
                self._layers[name] = _integer(part.get("layer", 0), "part layer")
                self.parts[name] = Sprite(source_name, transform=self.bones[_string(part["bone"])],
                    material=_string(part["material"]) if part.get("material") else None,
                    normal_map=_string(part["normal_map"]) if part.get("normal_map") else None,
                    polygon=PolygonArt.read(part["polygon"]) if "polygon" in part else None,
                    size=_vec2(part["size"]) if "size" in part else None,
                    pivot=_vec2(part["pivot"]) if "pivot" in part else Vec2(.5, .5),
                    region=_region(part["region"]) if "region" in part else None)
                sprite=self.parts[name]
                if sprite.polygon and any(v.weights for v in sprite.polygon.vertices):
                    size=sprite.size
                    if size is None:
                        raise ValueError("Weighted rig parts require a world size")
                    influences=[]
                    for vertex in sprite.polygon.vertices:
                        point=sprite.transform.transform_point(Vec2((vertex.x-sprite.pivot.x)*size.x,(vertex.y-sprite.pivot.y)*size.y))
                        row=[]
                        for joint,weight in vertex.weights or ((part["bone"],1.),):
                            if joint not in self.bones:
                                raise ValueError(f"Unknown weighted bone {joint!r}")
                            bone=self.bones[joint]
                            row.append((bone,bone.inverse_transform_point(point),weight))
                        influences.append(row)
                    self._skin[name]=influences
            if not self.parts:
                raise ValueError("A rig needs at least one painted part")
            for name, value in _record(doc["clips"]).items():
                _string(name)
                with _field(f"clip {name!r}"):
                    definition = _record(value)
                    duration = _number(definition, "duration")
                    if duration <= 0:
                        raise ValueError("Clip duration must be positive")
                    tracks: dict[str, _Track] = {}
                    for bone_id, keys in _record(definition["tracks"]).items():
                        rest = self._rest[bone_id]
                        times: list[float] = []
                        poses: list[_Pose] = []
                        for key in _records(keys, "keyframes"):
                            time = _number(key, "time")
                            if not 0 <= time <= duration or (times and time <= times[-1]):
                                raise ValueError(f"Keys for {bone_id!r} must increase within the clip duration")
                            current = pose(key, rest)
                            if poses and (poses[-1].scale.x * current.scale.x < 0 or poses[-1].scale.y * current.scale.y < 0):
                                raise ValueError(f"Scale keys for {bone_id!r} cross zero")
                            times.append(time)
                            poses.append(current)
                        if not times:
                            raise ValueError(f"Empty track for {bone_id!r}")
                        tracks[bone_id] = _Track(tuple(times), tuple(poses))
                    self.clips[name] = _Clip(duration, _boolean(definition.get("loop", True)), tracks)
            self.visible, self.layer, self.sampling = visible, layer, sampling
            if initial_clip is not None:
                self.play(initial_clip)

    @property
    def flip_x(self) -> bool:
        return self._visual.scale.x < 0

    @flip_x.setter
    def flip_x(self, value: bool) -> None:
        self._visual.scale = Vec2(-1 if value else 1, self._visual.scale.y)

    @property
    def flip_y(self) -> bool:
        return self._visual.scale.y < 0

    @flip_y.setter
    def flip_y(self, value: bool) -> None:
        self._visual.scale = Vec2(self._visual.scale.x, -1 if value else 1)

    @property
    def visible(self) -> bool:
        return self._visible

    @visible.setter
    def visible(self, value: bool) -> None:
        self._visible = value
        for part in self.parts.values():
            part.visible = value

    @property
    def sampling(self) -> SpriteSampling:
        return self._sampling

    @sampling.setter
    def sampling(self, value: SpriteSampling) -> None:
        self._sampling = sprite_sampling(value)
        for part in self.parts.values():
            part.sampling = self._sampling

    @property
    def layer(self) -> int:
        return self._layer

    @layer.setter
    def layer(self, value: int) -> None:
        if type(value) is not int:
            raise ValueError("Rig layer must be an integer")
        self._layer = value
        for name, part in self.parts.items():
            part.layer = value + self._layers[name]

    def _notify(self, event: str) -> None:
        if self.on_clip_event and self.clip_name is not None:
            self.on_clip_event(event, self.clip_name, 0, "")

    def play(self, name: str, *, restart: bool = False) -> None:
        if name not in self.clips:
            raise ValueError(f"Unknown rig clip {name!r}")
        if name == self.clip_name and not restart:
            return
        if self.playing:
            self._notify("clip.interrupted")
        self.clip_name, self.playing = name, True
        for bone, rest in self._rest.items():
            rest.apply(self.bones[bone])
        self.seek(0)
        self._notify("clip.started")

    def seek(self, seconds: float) -> None:
        """Sample a clip without advancing playback or emitting lifecycle events."""
        if not isfinite(seconds):
            raise ValueError("Rig time must be finite")
        if self.clip_name is None:
            raise ValueError("Select a rig clip before seeking")
        clip = self.clips[self.clip_name]
        self.time = min(max(0., seconds), clip.duration)
        for bone, track in clip.tracks.items():
            track.sample(self.time).apply(self.bones[bone])
        for name,vertices in self._skin.items():
            part=self.parts[name]
            positions=[]
            for influences in vertices:
                total=Vec2()
                for bone,rest,weight in influences:
                    total+=bone.transform_point(rest)*weight
                local=part.transform.inverse_transform_point(total)
                positions.append((local.x/part.size.x+part.pivot.x,local.y/part.size.y+part.pivot.y))
            part._mesh_pose=tuple(positions)

    def pause(self) -> None:
        if self.playing:
            self.playing = False
            self._notify("clip.paused")

    @property
    def clip_finished(self) -> bool:
        if self.clip_name is None or self.playing:
            return False
        clip = self.clips[self.clip_name]
        return not clip.loop and self.time >= clip.duration

    def resume(self) -> None:
        if self.clip_name is not None and not self.playing and self.time < self.clips[self.clip_name].duration:
            self.playing = True
            self._notify("clip.resumed")

    def _advance(self, seconds: float) -> None:
        if self.clip_name is None or not self.playing:
            return
        name = self.clip_name
        clip = self.clips[name]
        target = self.time + seconds
        if target < clip.duration:
            self.seek(target)
        elif not clip.loop:
            self.seek(clip.duration)
            self.playing = False
            self._notify("clip.finished")
        else:
            cycles, remainder = divmod(target, clip.duration)
            self.seek(remainder)
            if self.on_clip_event:
                for _ in range(int(cycles)):
                    if not self.playing or self.clip_name != name:
                        break
                    self._notify("clip.looped")
