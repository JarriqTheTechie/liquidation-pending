"""Prepare static world regions off-thread and publish their contents on simulation ticks."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Executor, Future, ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass, field
import json
from math import hypot, isfinite
from pathlib import Path
from threading import get_ident
from types import MappingProxyType

from .assets import AssetDirectory
from .audio import Audio
from .collision import Bounds, BoxCollider, ColliderRegistration, Solid
from .geometry import MeshData, Position, Transform
from .scene import Entity, SceneFile, SceneObject
from .scene_file import _bounds, _position, _record, _records, _string


@dataclass(frozen=True, slots=True)
class RegionPlacement:
    name: str
    drawable: SceneObject


@dataclass(frozen=True, slots=True)
class RegionEmitter:
    sound: str
    source: Position | Transform
    max_distance: float = 20
    bus: str = "default"


@dataclass(frozen=True, slots=True)
class RegionData:
    placements: tuple[RegionPlacement, ...] = ()
    colliders: tuple[tuple[Solid, int], ...] = ()
    emitters: tuple[RegionEmitter, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Region:
    name: str
    center: Position
    bounds: Bounds
    source: Path | Callable[[], RegionData]

    def distance(self, point: Position) -> float:
        delta = self.center - point
        return hypot(max(0, abs(delta.x)-self.bounds.width/2), max(0, abs(delta.y)-self.bounds.height/2),
                     max(0, abs(delta.z)-self.bounds.depth/2))


@dataclass(frozen=True, slots=True)
class LoadedRegion:
    name: str
    entities: Mapping[str, Entity]


def _prepare(region: Region, root: Path) -> RegionData:
    if callable(region.source):
        data = region.source()
    else:
        assets = AssetDirectory(root)
        doc = _record(json.loads(assets._path(region.source).read_text(encoding="utf-8")))
        if type(doc.get("version")) is not int or doc["version"] != 1:
            raise ValueError("Expected region format 1")
        placements = []
        solids: list[tuple[Solid, int]] = []
        for row in _records(doc.get("placements", []), "placements"):
            position = _position(row["position"])
            size = _bounds(row["bounds"]) if "bounds" in row else None
            if "mesh" in row:
                mesh = assets.mesh(_string(row["mesh"]))
            elif size:
                mesh = MeshData.box(width=size.width, height=size.height, depth=size.depth)
            else:
                raise ValueError("Region placement requires mesh or bounds")
            texture = assets.texture(_string(row["texture"])) if "texture" in row else None
            pose = Transform(position=position)
            obj = SceneObject(mesh=mesh, texture=texture, position=Position(), transform=pose)
            placements.append(RegionPlacement(_string(row["name"]), obj))
            if "layer" in row:
                layer = row["layer"]
                if type(layer) is not int or layer <= 0 or size is None:
                    raise ValueError("Region collision requires bounds and a positive layer")
                solids.append((BoxCollider(bounds=size, transform=pose), layer))
        emitters = tuple(RegionEmitter(_string(row["sound"]), _position(row["position"]),
                                      bus=_string(row.get("bus", "default")))
                         for row in _records(doc.get("emitters", []), "emitters"))
        data = RegionData(tuple(placements), tuple(solids), emitters)
    names = [p.name for p in data.placements]
    if len(names) != len(set(names)) or any(not n.strip() or "/" in n for n in names):
        raise ValueError(f"Invalid or duplicate placement name in region {region.name!r}")
    return data


@dataclass(slots=True)
class _Pending:
    future: Future[RegionData]
    stage: ExitStack = field(default_factory=ExitStack)
    cursor: int = 0


class RegionStreamer:
    """Call update from the simulation thread. Close releases all region-owned resources."""

    def __init__(self, level: SceneFile, regions: Sequence[Region], *, enter_distance: float,
                 leave_distance: float, uploads_per_tick: int = 4, audio: Audio | None = None,
                 on_load: Callable[[LoadedRegion], None] | None = None,
                 on_unload: Callable[[LoadedRegion], None] | None = None, executor: Executor | None = None) -> None:
        if not (0 <= enter_distance < leave_distance and isfinite(leave_distance)):
            raise ValueError("Expected finite enter distance below leave distance")
        if type(uploads_per_tick) is not int or uploads_per_tick < 1:
            raise ValueError("uploads_per_tick must be a positive integer")
        self.regions = {r.name: r for r in regions}
        if len(self.regions) != len(regions) or any(not n.strip() or "/" in n for n in self.regions):
            raise ValueError("Regions require unique names without slashes")
        self.level, self.audio = level, audio
        self.enter_distance, self.leave_distance = enter_distance, leave_distance
        self.on_load, self.on_unload = on_load, on_unload
        self._budget, self._owner = uploads_per_tick, get_ident()
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="engine-region") if executor is None else None
        self._executor = executor or self._pool
        self._pending: dict[str, _Pending] = {}
        self._live: dict[str, tuple[LoadedRegion, ExitStack]] = {}
        self.errors: dict[str, Exception] = {}
        self._closed = False

    @property
    def loaded(self) -> tuple[str, ...]:
        return tuple(self._live)

    def retry(self, name: str) -> None:
        del self.errors[name]

    def update(self, point: Position) -> None:
        if self._closed or get_ident() != self._owner:
            raise RuntimeError("Update the open region streamer on its owning thread")
        if not all(map(isfinite, (point.x, point.y, point.z))):
            raise ValueError("Expected a finite streaming position")
        budget = self._budget
        assert self._executor is not None
        for name, region in self.regions.items():
            distance = region.distance(point)
            if distance > self.leave_distance:
                self._unload(name)
                continue
            if name in self._live or name in self.errors:
                continue
            pending = self._pending.get(name)
            if pending is None and distance <= self.enter_distance:
                pending = self._pending[name] = _Pending(self._executor.submit(_prepare, region, self.level.assets.root))
            if pending is None or not pending.future.done() or budget == 0:
                continue
            try:
                data = pending.future.result()
                while pending.cursor < len(data.placements) and budget:
                    draw = data.placements[pending.cursor].drawable
                    if draw.mesh.indices and self.level.assets._stage_draw is not None:
                        self.level.assets._stage_draw(draw, pending.stage)
                    pending.cursor += 1
                    budget -= 1
                if pending.cursor == len(data.placements):
                    self._publish(name, data)
                    budget = 0  # At most one region becomes visible per tick.
                else:
                    continue
            except Exception as error:
                self.errors[name] = error
            pending.stage.close()
            del self._pending[name]

    def _publish(self, name: str, data: RegionData) -> None:
        level = self.level
        entities = {}
        with ExitStack() as ownership:
            for placement in data.placements:
                entity = level.scene.add(placement.drawable, name=f"{name}/{placement.name}")
                entities[placement.name] = entity
                ownership.callback(self._remove_entity, entity)
            for collider, layer in data.colliders:
                handle = level.collision.register(collider, layer=layer)
                ownership.callback(self._remove_collider, handle)
            for emitter in data.emitters:
                if self.audio is None:
                    raise ValueError("Supply audio to stream positional emitters")
                voice = self.audio.play_at(emitter.sound, emitter.source, loop=True, max_distance=emitter.max_distance,
                                           bus=emitter.bus)
                ownership.callback(voice.stop)
            group = LoadedRegion(name, MappingProxyType(entities))
            if self.on_load:
                self.on_load(group)
            if level.assets._refresh:
                level.assets._refresh()
            self._live[name] = group, ownership.pop_all()

    def _remove_entity(self, entity: Entity) -> None:
        if entity in self.level.scene._entities:
            self.level.scene.remove(entity)

    def _remove_collider(self, member: ColliderRegistration) -> None:
        if member in self.level.collision:
            self.level.collision.remove(member)

    def _unload(self, name: str) -> None:
        pending = self._pending.pop(name, None)
        if pending:
            pending.future.cancel()
            pending.stage.close()
        live = self._live.pop(name, None)
        if live:
            group, ownership = live
            try:
                if self.on_unload:
                    self.on_unload(group)
            finally:
                ownership.close()

    def close(self) -> None:
        if get_ident() != self._owner:
            raise RuntimeError("Close the streamer on its owning thread")
        self._closed = True
        with ExitStack() as cleanup:
            if self._pool:
                cleanup.callback(self._pool.shutdown, wait=True, cancel_futures=True)
            for name in self.regions:
                cleanup.callback(self._unload, name)
