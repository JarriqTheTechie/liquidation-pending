"""Display indexed meshes in a shared perspective scene."""

from array import array
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack, contextmanager
import ctypes as c
from dataclasses import dataclass, field, replace
from itertools import groupby
from functools import lru_cache, partial
from math import atan2, degrees, hypot, isfinite, radians, tan
from pathlib import Path
from typing import Literal
from weakref import WeakKeyDictionary

from . import _gpu_types as t
from . import _handles as h
from ._interpolation import _RenderPoses
from .physics import PhysicsWorld
from . import _mesh as mesh
from ._sprite_render import _SpriteRenderer
from . import _visibility as visibility
from .shadows import ShadowMap, ShadowSettings
from ._runtime import FixedStep as FixedStep, SceneFactory, Simulation, _Loop, _run_session, _run_window
from .animation import AnimationEvent, ModelAnimationPlayer, _ModelClip, _ordered_events
from .assets import AssetDirectory, AssetError, TextureData, _ModelAsset, _Node, _Sampling
from .audio import Audio, AudioBus, SpatialVoice
from .collision import Bounds, BoxCollider, ColliderRegistration, CollisionWorld, MeshCollider, TriggerVolume
from .debug import CollisionDebug
from .geometry import _inverse_affine, _transform_point, _world_matrix, WHITE, Color, Scale, Matrix, MeshData, MeshInstance, Position, Transform, compose, pose_matrix
from .ui import Anchor, FilledRect, Image, Label, Overlay, ScreenLayout, ScreenMesh, Text, _LabelKey, _region_panel, _screen_uniform, rasterize
from .input import Controls, InputFrame, Keyboard, PointerPosition, Viewport
from .lighting import PointLight, _lights
from .navigation import WaypointGraph
from .navmesh import NavigationMesh, NavigationProfile
from .picking import FocusTracker, PickHit
from .raycast import Ray
from .sdl import GPURect, GPUViewport, SDL
from .world2d import ArtProfile, Camera2D, Lighting2D, Sprite, Transform2D, _ResolvedSprite
from .world2d import art_profile as _check_art_profile
from .vector import VectorArtwork
from .camera_effects import CameraEffects
from .material2d import Material2D
from .actor_motion2d import ActorMotion2D, character_motion
from .property_animation2d import PropertyAnimation2D
from .navigation2d import Navigation2D
from .rendering2d import Rendering2D
from .cutout import CutoutRig
from .tiles import TileLayer
from .collision2d import Collider2D, CollisionWorld2D, Shape2D


def _clip_range(near: float, far: float) -> None:
    if not (0 < near < far and isfinite(far)):
        raise ValueError("Expected 0 < near < far with finite clipping distances")


@dataclass(frozen=True, slots=True, kw_only=True)
class Perspective:
    vertical_fov_degrees: float = 48
    near: float = 0.1
    far: float = 100

    def __post_init__(self) -> None:
        _clip_range(self.near, self.far)
        if not 0 < self.vertical_fov_degrees < 180:
            raise ValueError("Vertical field of view must be between 0 and 180 degrees")


@dataclass(frozen=True, slots=True, kw_only=True)
class Orthographic:
    view_height: float
    near: float = 0.1
    far: float = 100

    def __post_init__(self) -> None:
        _clip_range(self.near, self.far)
        if not (isfinite(self.view_height) and self.view_height > 0):
            raise ValueError("Orthographic view height must be finite and positive")


def _half_view_height(lens: Perspective | Orthographic) -> float:
    """Half the visible height one local unit in front of the camera."""
    if isinstance(lens, Perspective):
        return tan(radians(lens.vertical_fov_degrees) / 2)
    return lens.view_height / 2


@dataclass(slots=True, kw_only=True)
class Camera(Transform):
    """World-space camera looking along positive Z at zero rotation."""

    projection: Perspective | Orthographic = Perspective()

    def ray_at(self, point: PointerPosition, viewport: Viewport) -> Ray:
        """Cast through a logical window coordinate using the rendered camera transform."""
        width, height = viewport.window_size
        x = (2 * point.x / width - 1) * viewport.aspect
        y = 1 - 2 * point.y / height
        lens = self.projection
        span = _half_view_height(lens)
        if isinstance(lens, Orthographic):
            origin = Position(x=x*span, y=y*span)
            direction = Position(z=1)
        else:
            origin = Position()
            direction = Position(x=x*span, y=y*span, z=1)
        world = self.to_world(origin)
        return Ray(origin=world, direction=self.to_world(origin + direction) - world)

    def project(self, point: Position, viewport: Viewport) -> PointerPosition | None:
        """Project a visible-depth world point into logical window coordinates."""
        local = _transform_point(_inverse_affine(self.matrix()), point)
        lens = self.projection
        if not lens.near <= local.z <= lens.far:
            return None
        span = _half_view_height(lens) * (local.z if isinstance(lens, Perspective) else 1.)
        width, height = viewport.window_size
        return PointerPosition(x=width * (.5 + local.x/(2*span*viewport.aspect)),
                               y=height * (.5 - local.y/(2*span)))

    def forward(self) -> Position:
        m = self.matrix()
        length = hypot(m[8], m[9], m[10])
        return Position(x=m[8]/length, y=m[9]/length, z=m[10]/length)


@dataclass(frozen=True, slots=True, kw_only=True)
class Material:
    lit: bool = False
    casts_shadow: bool = True
    receives_shadow: bool = True
    alpha_cutoff: float | None = None
    blend: bool = False
    opacity: float = 1.0
    sampling: Literal["auto", "sharp", "linear", "mipmap"] = "auto"

    def __post_init__(self) -> None:
        if not 0 <= self.opacity <= 1 or (self.opacity != 1 and not self.blend):
            raise ValueError("opacity requires blending and must be between zero and one")
        if self.blend and self.alpha_cutoff is not None:
            raise ValueError("Choose blending or an alpha cutoff")
        if self.sampling not in ("auto", "sharp", "linear", "mipmap"):
            raise ValueError("Unknown texture sampling mode")
        if self.alpha_cutoff is not None and not (isfinite(self.alpha_cutoff) and self.alpha_cutoff >= 0):
            raise ValueError("alpha_cutoff must be finite and nonnegative")


@dataclass(frozen=True, slots=True, kw_only=True)
class DirectionalLight:
    """Direction from the surface toward the light, and minimum diffuse intensity."""
    direction: Position = Position(x=-1, y=2, z=-2)
    ambient: float = 0.2
    shadows: ShadowSettings | None = None

    def __post_init__(self) -> None:
        d = self.direction
        if not 0 <= self.ambient <= 1 or not 0 < hypot(d.x, d.y, d.z) < float("inf"):
            raise ValueError("Expected a finite light direction and ambient between zero and one")



@dataclass(frozen=True, slots=True)
class MeshLOD:
    """Use this alternate mesh below a projected diameter in fractions of viewport height."""
    below_fraction: float
    mesh: MeshData


@dataclass(frozen=True, slots=True)
class ModelLOD:
    """A static alternate GLB mesh, relative to the base model's asset directory."""
    below_fraction: float
    path: str | Path


def _validate_lods(lods: Sequence[MeshLOD | ModelLOD]) -> None:
    previous = float("inf")
    for lod in lods:
        if not 0 < lod.below_fraction < previous:
            raise ValueError("LOD thresholds must be finite, positive and strictly descending")
        if isinstance(lod, MeshLOD) and not lod.mesh.indices:
            raise ValueError("A LOD mesh must contain triangles")
        previous = lod.below_fraction


@dataclass(frozen=True, slots=True, kw_only=True)
class SceneObject(MeshInstance):
    """Mesh placement, relative to a live parent transform when supplied."""

    mesh: MeshData
    transform: Transform | None = None
    texture: TextureData | None = None
    material: Material = Material()
    lods: tuple[MeshLOD, ...] = ()
    _sampling: _Sampling | None = field(default=None, repr=False)
    _joints: tuple[tuple[Transform, Matrix], ...] = field(default=(), repr=False)


    def __post_init__(self) -> None:
        _validate_lods(self.lods)

    def _sampler(self) -> _Sampling | None:
        mode = self.material.sampling
        if mode == "auto":
            return self._sampling
        source = self._sampling or _Sampling(1, 1, 2, 2)
        return _Sampling(int(mode != "sharp"), int(mode != "sharp"), source.wrap_u, source.wrap_v,
                         1 if mode == "mipmap" else None)


@dataclass(frozen=True, slots=True)
class Model(MeshInstance):
    """A GLB file and optional PNG, relative to the asset directory passed to run()."""

    path: str | Path
    material: Material = field(default=Material(), kw_only=True)
    position: Position = field(default=Position(), kw_only=True)
    texture: str | Path | None = field(default=None, kw_only=True)
    transform: Transform | None = field(default=None, kw_only=True)

    lods: tuple[ModelLOD, ...] = field(default=(), kw_only=True)

    def __post_init__(self) -> None:
        _validate_lods(self.lods)

    def _alternates(self, assets: AssetDirectory) -> tuple[MeshLOD, ...]:
        return tuple(MeshLOD(lod.below_fraction, assets.mesh(lod.path)) for lod in self.lods)

    def _material(self, cutoff: float | None, blended: bool) -> Material:
        if cutoff is not None:
            return replace(self.material, alpha_cutoff=cutoff, blend=False, opacity=1.)
        return replace(self.material, blend=True) if blended else self.material

    def _resources(self, assets: AssetDirectory) -> tuple[_ModelAsset, TextureData | None]:
        base = assets._model(self.path)
        if self.lods:
            if len(base.draws) != 1 or base.draws[0].skin is not None:
                raise AssetError("LOD requires a single unskinned base primitive")
            self._alternates(assets)
        return base, assets.texture(self.texture) if self.texture is not None else None

    def load(self, assets: AssetDirectory) -> SceneObject:
        """Load one flat mesh placement. Scene rendering also supports complete model hierarchies."""
        asset, texture = self._resources(assets)
        if any(d.blended for d in asset.draws) and not all(d.blended for d in asset.draws):
            raise AssetError("Use a Model placement for a mixture of blended and opaque primitives")
        cutoff = asset.draws[0].cutoff if len(asset.draws) == 1 else None
        return self._flat_draw(asset.flat_mesh, texture, cutoff=cutoff, blended=any(d.blended for d in asset.draws),
                               lods=self._alternates(assets))

    def _flat_draw(self, mesh: MeshData, texture: TextureData | None, sampling: _Sampling | None = None,
                   cutoff: float | None = None, blended: bool = False, lods: tuple[MeshLOD, ...] = ()) -> SceneObject:
        return SceneObject(mesh=mesh, position=self.position, tint=self.tint,
                           rotation_y_degrees=self.rotation_y_degrees, pitch_degrees=self.pitch_degrees,
                           roll_degrees=self.roll_degrees, scale=self.scale, material=self._material(cutoff, blended), lods=lods, transform=self.transform,
                           texture=texture, _sampling=sampling)


class ModelInstance:
    """Live transforms of the selected GLB scene, private to one entity."""

    def __init__(self, model: Model, layout: tuple[_Node, ...], clips: tuple[_ModelClip, ...] = ()) -> None:
        self._layout = layout
        self._clips = clips
        self._marked_clips: dict[str, _ModelClip] = {}
        self._playback: ModelAnimationPlayer | None = None
        root = Transform(position=model.position, scale=model.scale, pitch_degrees=model.pitch_degrees,
                         rotation_y_degrees=model.rotation_y_degrees, roll_degrees=model.roll_degrees)
        root.reparent(model.transform)
        self._root = root
        self._poses: list[Transform] = []
        self._names: dict[str, list[Transform]] = {}
        for node in layout:
            pose = replace(node.local)
            pose.reparent(root if node.parent is None else self._poses[node.parent])
            self._poses.append(pose)
            if node.name is not None:
                self._names.setdefault(node.name, []).append(pose)

    @property
    def clip_names(self) -> tuple[str, ...]:
        return tuple(clip.name for clip in self._clips)

    @property
    def playback(self) -> ModelAnimationPlayer | None:
        return self._playback

    def _clip(self, name: str) -> _ModelClip:
        matches = [clip for clip in self._clips if clip.name == name]
        if not matches:
            raise KeyError(f"missing model clip {name!r}, available clips: {self.clip_names}")
        if len(matches) > 1:
            raise ValueError(f"ambiguous model clip {name!r}: {len(matches)} clips share this name")
        return self._marked_clips.get(name, matches[0])

    def set_clip_events(self, name: str, events: Sequence[AnimationEvent]) -> None:
        """Mark an imported clip for this placement, including its current playback."""
        clip = self._clip(name)
        marked = replace(clip, events=_ordered_events(events, clip.duration))
        self._marked_clips[name] = marked
        if self._playback is not None and self._playback.name == name:
            self._playback._clip = marked

    def play(self, name: str, *, loop: bool = False) -> ModelAnimationPlayer:
        """Start a clip from its beginning and return this placement's playback controls."""
        clip = self._clip(name)
        if self._playback is None:
            self._playback = ModelAnimationPlayer(clip, self._poses, loop=loop)
        else:
            self._playback._select(clip, [node.local for node in self._layout], loop)
        self._playback.play()
        return self._playback

    def crossfade(self, name: str, *, seconds: float = .2, loop: bool = False) -> ModelAnimationPlayer:
        if not isfinite(seconds) or seconds < 0:
            raise ValueError("Fade duration must be finite and nonnegative")
        if self._playback is None or seconds == 0:
            return self.play(name, loop=loop)
        self._playback._crossfade(self._clip(name), [node.local for node in self._layout], seconds, loop)
        return self._playback

    @property
    def part_names(self) -> tuple[str, ...]:
        return tuple(self._names)

    def part(self, name: str) -> Transform:
        matches = self._names.get(name)
        if not matches:
            raise KeyError(f"missing model part {name!r}")
        if len(matches) != 1:
            raise ValueError(f"ambiguous model part {name!r}: {len(matches)} nodes share this name")
        return matches[0]


type Drawable = SceneObject | Model | Overlay | Sprite | Transform2D | TileLayer | CutoutRig


@dataclass(frozen=True, slots=True, eq=False)
class Entity:
    """Identity for one placement in one scene. Names are optional and scene-local."""
    name: str | None = None


class Scene:
    """Edit placements and optionally attach callbacks on the game thread."""

    def __init__(self, objects: Sequence[Drawable] = (), *, on_enter: Callable[[], None] | None = None,
                 on_update: Callable[[float], None] | None = None, on_exit: Callable[[], None] | None = None,
                 physics: PhysicsWorld | None = None, camera2d: Camera2D | None = None,
                 collision2d: CollisionWorld2D | None = None, art_profile: ArtProfile = "pixel-art",
                 lighting2d: Lighting2D | None = None, rendering2d: Rendering2D | None = None) -> None:
        self.physics = physics
        self.art_profile = _check_art_profile(art_profile)
        self.camera2d = camera2d if camera2d is not None else Camera2D()
        self.split_cameras: tuple[Camera2D, Camera2D] | None = None
        self.lighting2d = lighting2d
        self.rendering2d = rendering2d
        self.elapsed_seconds = 0.
        self.collision2d = collision2d
        self.viewport = Viewport()
        self.on_enter, self.on_update, self.on_exit = on_enter, on_update, on_exit
        self._revision = 0
        self._entities: dict[Entity, Drawable] = {}
        self._objects: tuple[Drawable, ...] | None = None
        self._names: dict[str, Entity] = {}
        self._models: dict[Entity, ModelInstance] = {}
        self._animated: dict[Sprite | CutoutRig, int] = {}
        self._on_remove: dict[Entity, list[Callable[[], None]]] = {}
        self.actor_motion: dict[Entity, ActorMotion2D] = {}
        self.motion_bodies: dict = {}
        self.independent_actors: set[Entity] = set()
        self.motion_controls: Controls | None = None
        self.property_animation: PropertyAnimation2D | None = None
        self.navigation2d: Navigation2D | None = None
        self.replace(objects)

    @property
    def objects(self) -> tuple[Drawable, ...]:
        if self._objects is None:
            self._objects = tuple(self._entities.values())
        return self._objects

    @property
    def entities(self) -> tuple[Entity, ...]:
        return tuple(self._entities)

    def get(self, entity: Entity) -> Drawable:
        return self._entities[entity]

    def entity(self, name: str) -> Entity:
        try:
            return self._names[name]
        except KeyError:
            raise KeyError(f"missing scene entity {name!r}") from None

    def _advance_animations(self, seconds: float) -> None:
        self.elapsed_seconds += seconds
        if self.rendering2d is not None:
            self.rendering2d.seek(self.rendering2d.time + seconds)
        for sprite in self._animated:
            sprite._advance(seconds)
        if self.property_animation is not None:
            self.property_animation.apply(self,self.elapsed_seconds)
        for instance in self._models.values():
            if instance.playback is not None:
                instance.playback.update(seconds)

    def _binding(self, entity: Entity, model: Model, asset: _ModelAsset) -> ModelInstance:
        instance = self._models.get(entity)
        if instance is None or instance._layout != asset.layout or instance._clips != asset.clips:
            return ModelInstance(model, asset.layout, asset.clips)
        return instance

    def model(self, entity: Entity, assets: AssetDirectory) -> ModelInstance:
        """Access the editable GLB parts of a model placement before or during a run."""
        model = self.get(entity)
        if not isinstance(model, Model):
            raise TypeError(f"entity {entity.name!r} is not a file-backed Model")
        instance = self._binding(entity, model, assets._model(model.path))
        self._models[entity] = instance
        return instance

    def _resources_for(self, entity: Entity, model: Model, assets: AssetDirectory) -> tuple[_ModelAsset, TextureData | None]:
        try:
            return model._resources(assets)
        except AssetError as error:
            raise AssetError(f"placement {entity.name or str(model.path)!r}: {error}") from error

    def _preflight(self, assets: AssetDirectory) -> None:
        for entity, item in self._entities.items():
            if isinstance(item, Model):
                self._resources_for(entity, item, assets)
            elif isinstance(item, (Sprite, TileLayer)):
                self._sprite_pixels(item, assets)
            elif isinstance(item, CutoutRig):
                for part in item.parts.values():
                    self._sprite_pixels(part, assets)
            elif isinstance(item, Image) and isinstance(item.texture,(str,Path)):
                assets.raster_art(assets.artwork(item.texture))
                if isinstance(item.material,(str,Path)):assets.material(item.material)
            elif isinstance(item, ScreenMesh) and isinstance(item.texture, (str, Path)):
                assets.texture(item.texture)

    @staticmethod
    def _sprite_pixels(sprite: Sprite | TileLayer, assets: AssetDirectory) -> TextureData | VectorArtwork:
        pixels = sprite.texture if isinstance(sprite.texture, (TextureData,VectorArtwork)) else assets.artwork(sprite.texture)
        if isinstance(sprite, TileLayer):
            sprite._origin()
            sprite.tileset._check_texture(pixels)
            return pixels
        sprite._validate()
        if sprite.polygon is not None and isinstance(pixels,VectorArtwork):
            raise ValueError("Textured polygon meshes require raster artwork")
        sprite.transform.world_matrix()
        sizes: dict[str, tuple[int, int]] = {}
        for clip in sprite.clips.values():
            for frame in clip.frames:
                if frame.texture is None:
                    frame.region.uv_bounds(pixels.width, pixels.height)
                    continue
                if frame.texture not in sizes:
                    source = assets._path(frame.texture)
                    with source.open("rb") as stream:
                        header = stream.read(24)
                    if source.suffix.lower() != ".png" or len(header) != 24 or header[:8] != bytes.fromhex("89504e470d0a1a0a") or header[12:16] != b"IHDR":
                        raise ValueError(f"Expected a PNG frame: {frame.texture}")
                    sizes[frame.texture] = int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")
                frame.region.uv_bounds(*sizes[frame.texture])
        if sprite.region is not None and not (sprite.current_frame and sprite.current_frame.texture):
            sprite.region.uv_bounds(pixels.width, pixels.height)
        return pixels

    def _resolve_sprite(self, sprite: Sprite | TileLayer, assets: AssetDirectory) -> _ResolvedSprite:
        material = assets.material(sprite.material) if sprite.material else None
        pixels = self._sprite_pixels(sprite, assets)
        normal = assets.raster_art(assets.artwork(sprite.normal_map)) if sprite.normal_map else None
        if (normal or material and material.samples_art) and isinstance(pixels,VectorArtwork):
            pixels = assets.raster_art(pixels)
        files = ({name: assets._path(name) for name in {f.texture for clip in sprite.clips.values() for f in clip.frames if f.texture}}
                 if isinstance(sprite, Sprite) else {})
        return _ResolvedSprite(sprite, pixels, material, files, normal)

    def _resolve(self, assets: AssetDirectory) -> tuple[list[SceneObject | Overlay | _ResolvedSprite], dict[Entity, ModelInstance]]:
        objects: list[SceneObject | Overlay | _ResolvedSprite] = []
        bindings: dict[Entity, ModelInstance] = {}
        for entity, item in self._entities.items():
            if isinstance(item, Transform2D):
                continue
            if isinstance(item, CutoutRig):
                objects.extend(self._resolve_sprite(part, assets) for part in item.parts.values())
                continue
            if isinstance(item, (Sprite, TileLayer)):
                objects.append(self._resolve_sprite(item, assets))
                continue
            if isinstance(item,Image):
                texture=assets.raster_art(assets.artwork(item.texture)) if isinstance(item.texture,(str,Path)) else item.texture
                inst=assets.material(item.material) if isinstance(item.material,(str,Path)) else item.material
                objects.append(replace(item,texture=texture,material=inst))
                continue
            if isinstance(item, ScreenMesh) and isinstance(item.texture, (str, Path)):
                objects.append(replace(item, texture=assets.texture(item.texture)))
                continue
            if not isinstance(item, Model):
                objects.append(item)
                continue
            asset, override = self._resources_for(entity, item, assets)
            lods = item._alternates(assets)
            if asset.flat_placement:
                objects.extend(item._flat_draw(draw.mesh, override or draw.texture, draw.sampling, draw.cutoff, draw.blended, lods) for draw in asset.draws)
                continue
            instance = self._binding(entity, item, asset)
            bindings[entity] = instance
            objects.extend(SceneObject(mesh=draw.mesh, transform=instance._poses[draw.node], position=Position(),
                                       tint=item.tint, material=item._material(draw.cutoff, draw.blended), lods=lods,
                                       texture=override or draw.texture, _sampling=draw.sampling,
                                       _joints=tuple((instance._poses[i], m) for i, m in zip(draw.skin.joints, draw.skin.inverse_bind)) if draw.skin else ())
                           for draw in asset.draws)
        if self.rendering2d is not None:
            objects.extend(self._resolve_sprite(s, assets) for emitter in self.rendering2d.emitters for s in emitter.sprites)
            objects.extend(replace(image,texture=assets.raster_art(assets.artwork(image.texture)),
                           material=assets.material(image.material) if image.material else None) for image in self.rendering2d.hud)
            objects.extend(row.label for row in self.rendering2d.hud_labels)
        return objects, bindings

    def replace(self, objects: Sequence[Drawable]) -> None:
        replacements = tuple(objects)
        for item in replacements:
            if isinstance(item, TileLayer):
                item._origin()
        self.actor_motion.clear()
        self.motion_bodies.clear()
        self.independent_actors.clear()
        if self.collision2d is not None:
            for entity in self._entities:
                self.collision2d.remove(entity)
        for callbacks in self._on_remove.values():
            for detach in callbacks:
                detach()
        self._on_remove.clear()
        self._names.clear()
        self._models.clear()
        self._animated.clear()
        self._objects = replacements
        self._entities = {Entity(): obj for obj in self._objects}
        for entity, item in self._entities.items():
            self._bind_2d(entity, item)
        self._revision += 1

    def _bind_2d(self, entity: Entity, item: Drawable) -> None:
        if isinstance(item, (Sprite, CutoutRig)) and item.clips:
            self._animated[item] = self._animated.get(item, 0) + 1
        if isinstance(item, TileLayer) and item.collision_layer and any(t.collision != "empty" for t in item.tileset.tiles):
            if self.collision2d is None:
                self.collision2d = CollisionWorld2D()
            detach = item._attach(self.collision2d, entity)
            self._on_remove.setdefault(entity, []).append(detach)

    def add(self, obj: Drawable, *, name: str | None = None) -> Entity:
        if name is not None and (not name.strip() or name in self._names):
            raise ValueError(f"empty or duplicate scene entity name {name!r}")
        entity = Entity(name)
        self._bind_2d(entity, obj)
        if name is not None:
            self._names[name] = entity
        self._entities[entity] = obj
        self._objects = None
        self._revision += 1
        return entity

    def remove(self, obj: Drawable | Entity) -> None:
        entity: Entity | None
        if isinstance(obj, Entity):
            entity = obj
        else:
            entity = next((key for key, value in self._entities.items() if value is obj), None)
            if entity is None:
                raise ValueError("Object is not in this scene")
        item = self._entities.pop(entity)
        self.actor_motion.pop(entity, None)
        self.motion_bodies.pop(entity, None)
        self.independent_actors.discard(entity)
        if self.collision2d is not None:
            self.collision2d.remove(entity)
        self._models.pop(entity, None)
        if isinstance(item, (Sprite, CutoutRig)) and item in self._animated:
            self._animated[item] -= 1
            if not self._animated[item]:
                del self._animated[item]
        if entity.name is not None:
            del self._names[entity.name]
        for detach in self._on_remove.pop(entity, []):
            detach()
        self._objects = None
        self._revision += 1

    def add_collider(self, entity: Entity, shape: Shape2D, *, sensor: bool = False,
                     layer: int = 1, mask: int = -1, one_way: bool = False) -> Collider2D:
        """Attach a collider to the same transform as a sprite or an empty 2D placement."""
        item = self.get(entity)
        if not isinstance(item, (Sprite, Transform2D, CutoutRig)):
            raise TypeError("A 2D collider requires a Sprite, CutoutRig or Transform2D placement")
        if self.collision2d is None:
            self.collision2d = CollisionWorld2D()
        return self.collision2d.add(entity, item if isinstance(item, Transform2D) else item.transform,
                                    shape, sensor=sensor, layer=layer, mask=mask, one_way=one_way)

    def character_motion(self, entity: Entity, family, collider: Collider2D, **options):
        return character_motion(self, entity, family, collider, **options)

    def character_collider(self, entity: Entity, default: Shape2D, *, layer: int, mask: int) -> Collider2D:
        """Use the actor's authored locomotion shape, falling back to the starter's body."""
        if self.collision2d is not None:
            if any(c.entity is entity for c in self.collision2d.bodies):
                raise ValueError(f"{entity.name}: choose character movement or a dynamic body for this actor")
            for collider in self.collision2d.colliders:
                if collider.entity is entity and collider.character_root is not None:
                    return collider
        return self.add_collider(entity, default, layer=layer, mask=mask)


@dataclass(frozen=True, slots=True)
class _PartBox:
    part: str
    box: BoxCollider
    registration: ColliderRegistration
    inherited: bool


@dataclass(frozen=True, slots=True)
class _PartMesh:
    part: str
    source: str
    registration: ColliderRegistration
    inherited: bool


class _PartBoxes:
    """The solid boxes owned by one placement, including their stable collision handles."""

    def __init__(self, scene: Scene, entity: Entity, model: Model, world: CollisionWorld) -> None:
        self.scene, self.entity, self.model, self.world = scene, entity, model, world
        self.voices: WeakKeyDictionary[SpatialVoice, str] = WeakKeyDictionary()
        self.boxes: dict[str, _PartBox | _PartMesh] = {}

    def _part(self, instance: ModelInstance, name: str) -> Transform:
        try:
            return instance.part(name)
        except (KeyError, ValueError) as error:
            raise AssetError(f"placement {self.entity.name!r}, {self.model.path}: {error}") from error

    def add(self, instance: ModelInstance, name: str, part: str, bounds: Bounds, center: Position,
            layer: int, inherited: bool, surface: str | None) -> ColliderRegistration:
        if not name.strip() or (name in self.boxes and self.boxes[name].registration in self.world):
            raise ValueError(f"empty or duplicate collider name {name!r} on placement {self.entity.name!r}")
        if not all(map(isfinite, (center.x, center.y, center.z))):
            raise ValueError("collider center must be finite")
        mount = Transform()
        mount.reparent(self._part(instance, part))
        box = BoxCollider(transform=mount, bounds=bounds, center=center, surface=surface)
        registration = self.world.register(box, layer=layer)
        self.boxes[name] = _PartBox(part, box, registration, inherited)
        return registration

    def mesh(self, instance: ModelInstance, asset: _ModelAsset, part: str, source: str,
             surface: str | None) -> MeshCollider:
        target = self._part(instance, part)
        source_pose = self._part(instance, source)
        node = next(i for i, pose in enumerate(instance._poses) if pose is source_pose)
        geometry = MeshData([], [])
        for draw in asset.draws:
            if draw.node == node:
                offset = len(geometry.vertices)
                geometry.vertices.extend(draw.mesh.vertices)
                geometry.indices.extend(offset + i for i in draw.mesh.indices)
        if not geometry.indices:
            raise AssetError(f"placement {self.entity.name!r}: collision source {source!r} contains no geometry")
        return MeshCollider(geometry, transform=target, surface=surface)

    @contextmanager
    def rebind(self, asset: _ModelAsset) -> Iterator[None]:
        active = [item for item in self.boxes.values() if item.registration in self.world]
        voices = [(voice, part) for voice, part in self.voices.items() if voice.playing]
        if not active and not voices:
            yield
            return
        previous = self.scene._models[self.entity]
        replacement = self.scene._binding(self.entity, self.model, asset)
        targets = [(item.box.transform, self._part(replacement, item.part)) for item in active if isinstance(item, _PartBox)]
        meshes = [(item.registration, self.mesh(replacement, asset, item.part, item.source, item.registration.collider.surface))
                  for item in active if isinstance(item, _PartMesh)]
        mounts = [(voice, self._part(replacement, part)) for voice, part in voices]
        if not meshes and not mounts and replacement is previous and all(mount.parent is parent for mount, parent in targets):
            yield
            return
        with ExitStack() as rollback:
            for voice, pose in mounts:
                rollback.callback(setattr, voice, "source", voice.source)
                voice.source = pose
            for registration, mesh_shape in meshes:
                old = registration.collider
                assert isinstance(old, MeshCollider)
                rollback.callback(self.world._replace_mesh, registration, old)
                self.world._replace_mesh(registration, mesh_shape)
            for mount, parent in targets:
                rollback.callback(mount.reparent, mount.parent)
                mount.reparent(parent)
            rollback.callback(self.scene._models.__setitem__, self.entity, previous)
            self.scene._models[self.entity] = replacement
            yield  # A later placement or GPU upload may still reject this asset.
            rollback.pop_all()


@dataclass(frozen=True, slots=True)
class PrefabInstance:
    """One named model and its attachments, moved together through transform."""
    entity: Entity
    transform: Transform
    trigger: TriggerVolume | None
    marker: Transform | None
    source: Path
    _trigger_enabled: bool = field(default=True, repr=False)
    _marker_enabled: bool = field(default=True, repr=False)
    _collider_names: frozenset[str] = field(default=frozenset(), repr=False)


@dataclass(slots=True, kw_only=True)
class SceneFile:
    scene: Scene
    assets: AssetDirectory
    camera: Camera = field(default_factory=Camera)
    collision: CollisionWorld = field(default_factory=CollisionWorld)
    markers: dict[str, Transform] = field(default_factory=dict)
    lights: list[PointLight] = field(default_factory=list)
    navigation: WaypointGraph = field(init=False, repr=False)

    _instances: dict[Entity, PrefabInstance] = field(default_factory=dict, init=False, repr=False)

    _part_boxes: dict[Entity, _PartBoxes] = field(default_factory=dict, init=False, repr=False)

    viewport: Viewport = field(default_factory=Viewport)
    _pick_owners: WeakKeyDictionary[ColliderRegistration, tuple[Entity, str, str]] = field(
        default_factory=WeakKeyDictionary, init=False, repr=False)
    _focus: FocusTracker | None = field(default=None, init=False, repr=False)
    _focus_controls: Controls | None = field(default=None, init=False, repr=False)
    _focus_range: float = field(default=float("inf"), init=False, repr=False)
    _focus_layers: int = field(default=-1, init=False, repr=False)

    def __post_init__(self) -> None:
        self.navigation = WaypointGraph(self.markers)

    def placement_transform(self, name: str) -> Transform:
        """Get the editable placement mount while preserving independent model and part poses."""
        entity = self.scene.entity(name)
        model = self.scene.get(entity)
        if not isinstance(model, Model):
            raise ValueError(f"{name!r} is not a model placement")
        instance = self._instances.get(entity)
        if instance is not None and not any(
                other is not entity and isinstance(item, Model) and item.transform is instance.transform
                for other, item in self.scene._entities.items()):
            return instance.transform
        mount = model.transform
        if mount is not None:
            def uses_mount(other: Transform | None) -> bool:
                while other is not None:
                    if other is mount:
                        return True
                    other = other.parent
                return False

            shared = uses_mount(self.camera) or any(
                key is not entity and isinstance(other, Model) and uses_mount(other.transform)
                for key, other in self.scene._entities.items())
            direct_solid = any(isinstance(r.collider, BoxCollider) and r.collider.transform is mount
                               for r in self.collision.registrations)
            identity = (model.position == Position() and model.scale == Scale() and
                        model.pitch_degrees == model.rotation_y_degrees == model.roll_degrees == 0.)
            if not shared and (direct_solid or identity):
                return mount
        # Transfer the inline placement into a private editable child, retaining its world pose.
        pose = Transform(position=model.position, scale=model.scale, pitch_degrees=model.pitch_degrees,
                         rotation_y_degrees=model.rotation_y_degrees, roll_degrees=model.roll_degrees)
        pose.reparent(mount)
        if instance is not None:
            # Two file placements may explicitly reference the very same transform record.
            # Give the edited instance its own sibling mount, including its marker and trigger.
            pose = replace(instance.transform)
            pose.reparent(instance.transform.parent)
            marker = pose if instance.marker is not None else None
            if marker is not None and self.markers.get(name) is instance.marker:
                self.markers[name] = marker
            zone = instance.trigger
            if zone is not None and isinstance(zone.collider, BoxCollider):
                zone._collider = replace(zone.collider, transform=pose)
            self._instances[entity] = replace(instance, transform=pose, marker=marker)
        updated = replace(model, transform=pose, position=Position(), scale=Scale(), pitch_degrees=0,
                          rotation_y_degrees=0, roll_degrees=0)
        self.scene._entities[entity] = updated
        self.scene._objects = None
        self.scene._revision += 1
        binding = self.scene._models.get(entity)
        if binding is not None:
            root = binding._root
            root.position, root.scale = updated.position, updated.scale
            root.pitch_degrees, root.rotation_y_degrees, root.roll_degrees = (
                updated.pitch_degrees, updated.rotation_y_degrees, updated.roll_degrees)
            root.reparent(pose)
        group = self._part_boxes.get(entity)
        if group is not None:
            group.model = updated
        return pose

    def _refresh_edited_meshes(self, entity: Entity) -> None:
        group = self._part_boxes.get(entity)
        if group and any(isinstance(item, _PartMesh) and item.registration in self.collision for item in group.boxes.values()):
            self.scene.model(entity, self.assets)
            with group.rebind(self.assets._model(group.model.path)):
                pass

    def bake_navigation(self, profile: NavigationProfile, *, cell_size: float = .5, layers: int = -1) -> NavigationMesh:
        """Bake the current solid geometry for one character, retaining the authored waypoint graph."""
        return NavigationMesh(self.collision, profile, markers=self.markers, cell_size=cell_size, layers=layers)

    def pick(self, ray: Ray, *, max_distance: float = float("inf"), layers: int = -1) -> PickHit | None:
        """Return the nearest solid hit, including an ordinary wall blocking a model."""
        hit = self.collision.raycast(ray, max_distance=max_distance, layers=layers)
        if hit is None:
            return None
        registration = hit._registration
        assert registration is not None
        owner = self._pick_owners.get(registration)
        if owner is None:
            return PickHit(registration, hit.distance, hit.position, hit.normal)
        return PickHit(registration, hit.distance, hit.position, hit.normal, *owner)

    def pick_at(self, point: PointerPosition, *, max_distance: float = float("inf"), layers: int = -1) -> PickHit | None:
        width, height = self.viewport.window_size
        if not (0 <= point.x < width and 0 <= point.y < height):
            return None
        return self.pick(self.camera.ray_at(point, self.viewport), max_distance=max_distance, layers=layers)

    def pick_center(self, *, max_distance: float = float("inf"), layers: int = -1) -> PickHit | None:
        width, height = self.viewport.window_size
        return self.pick_at(PointerPosition(x=width/2, y=height/2), max_distance=max_distance, layers=layers)

    def track_focus(self, controls: Controls, *, max_distance: float = float("inf"), layers: int = -1) -> FocusTracker:
        """Configure this level's automatic tracker. Reconfiguration retains its handle."""
        if not max_distance >= 0:
            raise ValueError("max_distance must be nonnegative")
        self._focus_range, self._focus_layers = max_distance, layers
        self._focus_controls = controls
        if self._focus is None:
            self._focus = FocusTracker()
        return self._focus

    def _clear_focus(self) -> None:
        if self._focus is not None:
            self._focus.update(None)

    def _sample_focus(self) -> None:
        controls, tracker = self._focus_controls, self._focus
        if controls is None or tracker is None:
            return
        if not controls.focused:
            tracker.update(None)
        elif not controls.aiming_with_pointer:
            tracker.update(self.pick_center(max_distance=self._focus_range, layers=self._focus_layers))
        else:
            point = controls.pointer
            tracker.update(None if point is None else self.pick_at(point, max_distance=self._focus_range,
                                                                   layers=self._focus_layers))

    def attach_box(self, placement: str, part: str, *, bounds: Bounds, center: Position = Position(),
                   layer: int = 1, name: str | None = None, surface: str | None = None) -> ColliderRegistration:
        """Attach a solid box in a model part's local coordinates. Its name defaults to the part."""
        return self._attach_box(placement, part, bounds, center, layer, name if name is not None else part, False, surface)

    def attach_mesh_collider(self, placement: str, part: str, *, source_part: str | None = None,
                             layer: int = 1, name: str | None = None, surface: str | None = None) -> ColliderRegistration:
        """Snapshot a part's geometry and pose. A proxy supplies vertices in the target part's local frame."""
        return self._attach_mesh(placement, part, source_part if source_part is not None else part,
                                 layer, name if name is not None else part, False, surface)

    def _attach_mesh(self, placement: str, part: str, source: str, layer: int, name: str,
                     inherited: bool, surface: str | None = None) -> ColliderRegistration:
        entity = self.scene.entity(placement)
        instance = self.scene.model(entity, self.assets)
        model = self.scene.get(entity)
        assert isinstance(model, Model)
        group = self._part_boxes.get(entity) or _PartBoxes(self.scene, entity, model, self.collision)
        if not name.strip() or name in group.boxes and group.boxes[name].registration in self.collision:
            raise ValueError(f"empty or duplicate collider name {name!r} on placement {placement!r}")
        shape = group.mesh(instance, self.assets._model(model.path), part, source, surface)
        registration = self.collision.register(shape, layer=layer)
        group.boxes[name] = _PartMesh(part, source, registration, inherited)
        self._own_collider(group, registration, part, name)
        return registration

    def part_collider(self, placement: str, name: str) -> ColliderRegistration:
        """Find a live part collider by its placement and local collider name."""
        entity = self.scene.entity(placement)
        group = self._part_boxes.get(entity)
        item = group.boxes.get(name) if group is not None else None
        if item is None or item.registration not in self.collision:
            raise KeyError(f"missing collider {name!r} on placement {placement!r}")
        return item.registration

    def _attach_box(self, placement: str, part: str, bounds: Bounds, center: Position,
                    layer: int, name: str, inherited: bool, surface: str | None = None) -> ColliderRegistration:
        entity = self.scene.entity(placement)
        instance = self.scene.model(entity, self.assets)
        model = self.scene.get(entity)
        assert isinstance(model, Model)
        group = self._part_boxes.get(entity)
        if group is None:
            group = _PartBoxes(self.scene, entity, model, self.collision)
        registration = group.add(instance, name, part, bounds, center, layer, inherited, surface)
        self._own_collider(group, registration, part, name)
        return registration

    def attach_voice(self, placement: str, part: str, audio: Audio, filename: str | Path, *,
                     loop: bool = False, min_distance: float = 1, max_distance: float = 20,
                     volume: float = 1, bus: str | AudioBus = "default") -> SpatialVoice:
        entity = self.scene.entity(placement)
        instance = self.scene.model(entity, self.assets)
        model = self.scene.get(entity)
        assert isinstance(model, Model)
        group = self._part_boxes.get(entity) or _PartBoxes(self.scene, entity, model, self.collision)
        voice = audio.play_at(filename, group._part(instance, part), loop=loop, min_distance=min_distance,
                              max_distance=max_distance, volume=volume, bus=bus)
        group.voices[voice] = part
        self._own_group(group)
        return voice

    def _own_collider(self, group: _PartBoxes, registration: ColliderRegistration, part: str, name: str) -> None:
        self._pick_owners[registration] = (group.entity, part, name)
        self._own_group(group)

    def _own_group(self, group: _PartBoxes) -> None:
        entity, model = group.entity, group.model
        if entity not in self._part_boxes:
            self._part_boxes[entity] = group
            self.assets._part_owners[self.assets._path(model.path), id(group)] = group
            self.scene._on_remove.setdefault(entity, []).append(partial(self._detach_boxes, entity))

    def _detach_boxes(self, entity: Entity) -> None:
        group = self._part_boxes.pop(entity)
        for voice in group.voices:
            voice.stop()
        for item in group.boxes.values():
            if item.registration in self.collision:
                self.collision.remove(item.registration)
        del self.assets._part_owners[self.assets._path(group.model.path), id(group)]

    def place_prefab(self, path: str | Path, *, name: str, transform: Transform | None = None,
                     tint: Color = WHITE) -> PrefabInstance:
        """Place a file-backed prefab relative to this level's asset directory."""
        from .scene_file import _place_prefab
        return _place_prefab(self, path, name, transform or Transform(), tint)

    def model(self, name: str) -> ModelInstance:
        return self.scene.model(self.scene.entity(name), self.assets)

    def instance(self, name: str) -> PrefabInstance:
        entity = self.scene.entity(name)
        try:
            return self._instances[entity]
        except KeyError:
            raise KeyError(f"scene entity {name!r} is not a prefab instance") from None

    def marker(self, name: str) -> Transform:
        try:
            return self.markers[name]
        except KeyError:
            raise KeyError(f"missing scene marker {name!r}") from None


class SceneManager:
    """Switch scenes or complete loaded levels in the same session."""
    def __init__(self, initial: Scene | SceneFile) -> None:
        self._prepare: Callable[[Scene | SceneFile], None] | None = None
        self._selection = initial

    @property
    def current(self) -> Scene:
        return self._selection.scene if isinstance(self._selection, SceneFile) else self._selection

    @current.setter
    def current(self, scene: Scene) -> None:
        self.switch_to(scene)

    @property
    def level(self) -> SceneFile | None:
        return self._selection if isinstance(self._selection, SceneFile) else None

    @property
    def collision(self) -> CollisionWorld | None:
        return self.level.collision if self.level is not None else None

    def switch_to(self, scene: Scene | SceneFile) -> None:
        if self._selection is scene:
            return
        if self._prepare and (isinstance(scene, SceneFile) or self.level is not None):
            self._prepare(scene)
        elif isinstance(scene, SceneFile):
            scene.scene._preflight(scene.assets)
        previous = self.level
        self._selection = scene
        if previous is not None:
            previous._clear_focus()


def run(title: str = "Engine", *, objects: Sequence[Drawable] = (), scene: Scene | SceneFile | SceneManager | None = None,
        light: DirectionalLight = DirectionalLight(), audio: Audio | None = None, fixed_step: FixedStep | None = None,
        on_update: Callable[[float], None] | None = None, asset_dir: str | Path | AssetDirectory = "assets",
        debug: CollisionDebug | None = None, simulation: Simulation | None = None, on_frame: Callable[[float], None] | None = None,
        camera: Camera | None = None, controls: Keyboard | None = None,
        window_size: tuple[int, int] = (960, 540), fullscreen: bool = False) -> None:
    """Open a window on the main thread. Select a fixed or per-drawable-frame update."""
    create_scene: SceneFactory | None = None
    if scene is not None and objects:
        raise ValueError("Supply scene or objects")
    assets = asset_dir if isinstance(asset_dir, AssetDirectory) else AssetDirectory(asset_dir)
    render_poses = _RenderPoses() if fixed_step is not None and fixed_step.interpolate else None
    manager = None
    if scene is not None:
        manager = scene if isinstance(scene, SceneManager) else SceneManager(scene)
        manager.current._preflight(manager.level.assets if manager.level is not None else assets)
        create_scene = partial(_GeometryScene, objects=(), camera=camera or Camera(),
                               manager=manager, assets=assets, light=light, debug=debug, audio=audio, render_poses=render_poses)
    elif objects or debug is not None:
        initial = Scene(objects)
        drawables, initial._models = initial._resolve(assets)
        manager = SceneManager(initial) if any(isinstance(obj, (Model, Image, ScreenMesh, Sprite, TileLayer, CutoutRig)) for obj in objects) else None
        create_scene = partial(_GeometryScene, objects=drawables, camera=camera or Camera(), light=light,
                               manager=manager, assets=assets, debug=debug, render_poses=render_poses)
    if simulation is not None and fixed_step is None:
        fixed_step = FixedStep()
    if manager is not None and manager.level is not None:
        assets = manager.level.assets
    if controls is None and manager is not None and manager.level is not None:
        controls = manager.level._focus_controls
    if audio is not None:
        audio._camera = manager.level.camera if manager and manager.level else camera or Camera()
    _run_window(title, create_scene, controls, on_update, fixed_step=fixed_step, audio=audio, assets=assets,
                manager=manager, simulation=simulation, on_frame=on_frame,
                window_size=window_size, fullscreen=fullscreen, render_poses=render_poses)


def run_headless(*, scene: Scene | SceneFile | SceneManager, ticks: int, fixed_step: FixedStep = FixedStep(),
                 controls: Keyboard | None = None, inputs: Callable[[int], InputFrame] | None = None,
                 on_update: Callable[[float], None] | None = None) -> None:
    """Run fixed ticks synchronously, sampling input by zero-based tick number."""
    if type(ticks) is not int or ticks < 0:
        raise ValueError("ticks must be a nonnegative integer")
    manager = scene if isinstance(scene, SceneManager) else SceneManager(scene)
    if controls is None and manager.level is not None:
        controls = manager.level._focus_controls
    if inputs is not None and controls is None:
        raise ValueError("Supply controls to receive the input frames")
    with _run_session() as quit_requested, ExitStack() as resources:
        if controls:
            controls._clear()
            resources.callback(controls._clear)
        loop = _Loop(manager, on_update, controls, fixed_step, None, quit_requested)
        resources.callback(loop.close)
        loop.settle()
        for tick in range(ticks):
            if quit_requested.is_set():
                break
            if controls and inputs:
                inputs(tick).apply(controls)
            loop.frame(1 / fixed_step.hz)


def show_scene(objects: Sequence[SceneObject], *, camera: Camera | None = None,
               title: str = "Engine", on_update: Callable[[float], None] | None = None,
               keyboard: Keyboard | None = None, controls: Controls | None = None, fixed_step: FixedStep | None = None) -> None:
    """Upload the starting objects and draw them in order. on_update receives elapsed seconds."""
    if keyboard is not None and controls is not None:
        raise ValueError("Pass either keyboard or controls to show_scene")
    run(title, objects=objects, camera=camera, on_update=on_update,
        controls=controls if controls is not None else keyboard, fixed_step=fixed_step)


def show_mesh(geometry: MeshData, *, instances: Sequence[MeshInstance], title: str = "Engine") -> None:
    """Open a window and draw the mesh at each supplied placement until the window closes."""
    objects = [
        SceneObject(mesh=geometry, position=instance.position, tint=instance.tint,
                    rotation_y_degrees=instance.rotation_y_degrees, pitch_degrees=instance.pitch_degrees,
                    roll_degrees=instance.roll_degrees, scale=instance.scale)
        for instance in instances
    ]
    show_scene(objects, title=title)


@lru_cache(maxsize=1024)
def _normal_columns(m: Matrix) -> Matrix:
    # Columns of the inverse transpose, valid for nonuniform and mirrored scales.
    a, b, c = m[:3]
    d, e, f = m[4:7]
    g, h, i = m[8:11]
    cofactors = (e*i-f*h, f*g-d*i, d*h-e*g, 0,
                 h*c-i*b, i*a-g*c, g*b-h*a, 0,
                 b*f-c*e, c*d-a*f, a*e-b*d, 0)
    determinant = a*cofactors[0] + b*cofactors[1] + c*cofactors[2]
    return tuple(n / determinant for n in cofactors)


@lru_cache(maxsize=256)
def _view_projection(aspect: float, camera: Matrix, lens: Perspective | Orthographic = Perspective()) -> Matrix:
    n = _normal_columns(camera)
    x, y, z = camera[12:15]
    view = (n[0],n[4],n[8],0, n[1],n[5],n[9],0, n[2],n[6],n[10],0,
            -(n[0]*x+n[1]*y+n[2]*z), -(n[4]*x+n[5]*y+n[6]*z), -(n[8]*x+n[9]*y+n[10]*z), 1)
    span = lens.far - lens.near
    if isinstance(lens, Perspective):
        focal = 1 / _half_view_height(lens)
        depth = lens.far / span
        projection = (focal/aspect,0,0,0, 0,focal,0,0, 0,0,depth,1, 0,0,-lens.near*depth,0)
    else:
        height = 1 / _half_view_height(lens)
        projection = (height/aspect,0,0,0, 0,height,0,0, 0,0,1/span,0, 0,0,-lens.near/span,1)
    return compose(projection, view)


def _object_uniform(aspect: float, instance: SceneObject, camera: Camera,
                    light: DirectionalLight = DirectionalLight(),
                    matrix: Callable[[Transform], Matrix] = _world_matrix) -> c.Array[c.c_float]:
    world = pose_matrix(instance.position, instance.pitch_degrees, instance.rotation_y_degrees,
                        instance.roll_degrees, instance.scale)
    if instance.transform is not None:
        world = compose(matrix(instance.transform), world)
    clip = compose(_view_projection(aspect, matrix(camera), camera.projection), world)
    direction = light.direction
    return (c.c_float * 36)(*clip, *instance.tint, 1, *_normal_columns(world),
                            direction.x, direction.y, direction.z, light.ambient if instance.material.lit else 1)


@dataclass(slots=True, eq=False)
class _UploadedMesh:
    vertices: t.BufferBinding
    indices: t.BufferBinding
    index_count: int
    bounds: visibility.Bounds | None = None
    extended: "_UploadedMesh | None" = None
    surface_format: bool = False
    skinned: bool = False
    skinned_buffers: "_UploadedMesh | None" = None


@dataclass(slots=True)
class _WorldPlacement:
    obj: SceneObject
    buffers: _UploadedMesh
    texture: t.TextureSamplerBinding
    base_texture: t.TextureSamplerBinding
    local: Matrix
    extents: visibility.Bounds
    world: Matrix = ()
    bounds: visibility.Bounds = field(init=False)
    palette: tuple[Matrix, ...] = ()
    packed_world: c.Array[c.c_float] | None = None
    lod_index: int = 0
    last_view: Matrix = ()
    uniform: c.Array[c.c_float] = field(init=False)

    def update_pose(self, matrix: Callable[[Transform], Matrix] = _world_matrix) -> None:
        parent = self.obj.transform
        world = self.local if parent is None else compose(matrix(parent), self.local)
        joints = self.obj._joints
        if joints:
            inverse = _inverse_affine(world)
            palette = tuple(compose(inverse, compose(matrix(p), bind)) for p, bind in joints)
        else:
            palette = ()
        if world != self.world or palette != self.palette:
            self.world, self.palette = world, palette
            if palette:
                boxes = [visibility.world_bounds(compose(world, m), self.extents) for m in palette]
                self.bounds = (min(b[0] for b in boxes), min(b[1] for b in boxes), min(b[2] for b in boxes),
                               max(b[3] for b in boxes), max(b[4] for b in boxes), max(b[5] for b in boxes))
            else:
                self.bounds = visibility.world_bounds(world, self.extents)
            self.packed_world = None
            self.last_view = ()

    def view_depth(self, inverse_camera: Matrix) -> float:
        b = self.bounds
        return (inverse_camera[2]*(b[0]+b[3]) + inverse_camera[6]*(b[1]+b[4]) +
                inverse_camera[10]*(b[2]+b[5]))*.5 + inverse_camera[14]

    def detail(self, inverse_camera: Matrix, lens: Perspective | Orthographic) -> MeshData:
        b = self.bounds
        diameter = hypot(b[3]-b[0], b[4]-b[1], b[5]-b[2])
        height = 2 * _half_view_height(lens)
        if isinstance(lens, Perspective):
            height *= max(lens.near, self.view_depth(inverse_camera))
        fraction = diameter / height
        lods = self.obj.lods
        while self.lod_index < len(lods) and fraction < lods[self.lod_index].below_fraction * .95:
            self.lod_index += 1
        while self.lod_index and fraction > lods[self.lod_index-1].below_fraction * 1.05:
            self.lod_index -= 1
        return lods[self.lod_index-1].mesh if self.lod_index else self.obj.mesh

    def camera_uniform(self, view: Matrix, light: DirectionalLight,
                       light_projection: Matrix | None) -> c.Array[c.c_float]:
        if view != self.last_view:
            color = self.obj.tint
            direction = light.direction
            values = (*compose(view, self.world), *color, 1, *_normal_columns(self.world),
                      direction.x, direction.y, direction.z, light.ambient if self.obj.material.lit else 1)
            if light_projection is not None:
                values += compose(light_projection, self.world)
            self.uniform = (c.c_float * len(values))(*values)
            self.last_view = view
        return self.uniform


@dataclass
class _Resident[T]:
    value: T
    owner: ExitStack


type _Drawable = SceneObject | Overlay | _ResolvedSprite


class _GeometryScene:
    def __init__(self, api: SDL, device: h.Device, window: h.Window, resources: ExitStack,
                 *, objects: Sequence[_Drawable], camera: Camera, manager: SceneManager | None = None,
                 assets: AssetDirectory | None = None, light: DirectionalLight = DirectionalLight(),
                 debug: CollisionDebug | None = None, audio: Audio | None = None,
                 render_poses: _RenderPoses | None = None) -> None:
        self._display_matrix: Callable[[Transform], Matrix] = _world_matrix
        if render_poses is not None:
            render_poses.sources = self._render_transforms
            self._display_matrix = render_poses.matrix
        self.api = api
        self.device = device
        self.depth: h.Texture | None = None
        self.size: tuple[int, int] | None = None
        self.camera = camera
        self.light = light
        self._surface_pipelines: dict[tuple[bool, bool], h.Pipeline] = {}
        self._instance_pipeline: h.Pipeline | None = None
        self._sprite_renderer: _SpriteRenderer | None = None
        self._camera_effects: CameraEffects | None = None
        self._hud_materials = None
        self._prepared_camera_effect = False
        self._sprites: list[_ResolvedSprite] = []
        self._sprite_textures: dict[TextureData, h.Texture] = {}
        self._instance_buffers: dict[int, tuple[list[tuple[Matrix, Color]], t.BufferBinding, ExitStack]] = {}
        self._resources = resources
        self._placements: list[_WorldPlacement] | None = None
        self._sun_map: ShadowMap | None = None
        self._receiver: h.Pipeline | None = None
        self._stock_light_projection: Matrix | None = None
        self._shadow_state: tuple[tuple[_UploadedMesh, t.TextureSamplerBinding, _Sampling | None, Matrix, float | None, tuple[Matrix, ...]], ...] | None = None
        if light.shadows is not None:
            self._sun_map = ShadowMap(api, device, window, resources, light.shadows.resolution)
            self._receiver = mesh.create_pipeline(api, device, window, program="receiver")
            resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, self._receiver)
            self._stock_light_projection = light.shadows.projection(light.direction)
        self.manager = manager
        self.active: Scene | None = None
        self.revision = -1
        self.assets = assets
        self._default_camera, self._default_assets = camera, assets
        self._default_world = debug.world if debug else None
        self._audio = audio
        self._mesh_pins: dict[int, int] = {}
        self._texture_pins: dict[TextureData | None, int] = {}
        self.meshes: dict[int, _Resident[_UploadedMesh]] = {}
        self.textures: dict[TextureData | None, _Resident[t.TextureSamplerBinding]] = {}
        self._samplers: dict[_Sampling, _Resident[h.Sampler]] = {}
        self.glyphs: dict[str, TextureData] = {}
        self.panel = MeshData.panel(width=1, height=1)
        self.labels: dict[int, Overlay] = {}
        self._label_states: list[tuple[Label, _LabelKey, ScreenLayout]] = []
        self._label_source: Sequence[_Drawable] = ()
        self.overlay: h.Pipeline | None = None
        resources.callback(self.close)
        self.draws: list[tuple[SceneObject, _UploadedMesh, t.TextureSamplerBinding]] = []
        resources.callback(self.release_depth)
        self.pipeline = mesh.create_pipeline(api, device, window)
        resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, self.pipeline)
        sampler_info = t.SamplerCreateInfo(min_filter=1, mag_filter=1, address_mode_u=2, address_mode_v=2)
        self.sampler = api.SDL_CreateGPUSampler(device, sampler_info)
        resources.callback(api.SDL_ReleaseGPUSampler, device, self.sampler)
        self.window = window
        self.debug = debug
        self._inspection_text = ""
        self._inspection_objects: Sequence[_Drawable] = ()
        self._debug_buffers: _UploadedMesh | None = None
        if debug is not None:
            self._debug_cube = MeshData.cube()
            self._debug_buffers = self._upload_mesh(self._debug_cube, resources)
            white = TextureData(width=1, height=1, rgba=bytes([255]) * 4)
            image = mesh.upload_texture(api, device, white, resources)
            self._debug_texture = t.TextureSamplerBinding(texture=image, sampler=self.sampler)
        self._replace(objects)
        if manager is not None and assets is not None:
            manager._prepare = self._activate
            if manager.level is not None:
                self._activate(manager.level)
            else:
                assets._refresh = self._refresh
                if objects:
                    self.active, self.revision = manager.current, manager.current._revision

    def close(self) -> None:
        if self.manager is not None and self.manager._prepare == self._activate:
            self.manager._prepare = None
        if self.assets is not None and self.assets._refresh == self._refresh:
            self.assets._refresh = None
            self.assets._stage_draw = None
        for geometry in self.meshes.values():
            geometry.owner.close()
        for image in self.textures.values():
            image.owner.close()
        for sampler in self._samplers.values():
            sampler.owner.close()
        self._samplers.clear()
        for _, _, owner in self._instance_buffers.values():
            owner.close()
        self._instance_buffers.clear()
        self._sprites.clear()
        self._sprite_textures.clear()
        if self.overlay:
            self.api.SDL_ReleaseGPUGraphicsPipeline(self.device, self.overlay)
            self.overlay = None
        self.meshes.clear()
        self.textures.clear()
        self.draws.clear()
        self._placements = None
        self._shadow_state = None
        self.glyphs.clear()
        self.labels.clear()
        self._label_states.clear()
        self._label_source = ()
        self._inspection_objects = ()

    def _upload_mesh(self, geometry: MeshData, owner: ExitStack) -> _UploadedMesh:
        if min(geometry.indices) < 0 or max(geometry.indices) >= len(geometry.vertices):
            raise ValueError("Mesh index refers to a missing vertex")
        if max(geometry.indices) > 65535:
            raise ValueError("Mesh index exceeds the renderer's 16-bit index range")
        return _UploadedMesh(
            mesh.upload_buffer(self.api, self.device, mesh.BUFFER_VERTEX, geometry.vertex_bytes(), owner),
            mesh.upload_buffer(self.api, self.device, mesh.BUFFER_INDEX, array("H", geometry.indices).tobytes(), owner),
            len(geometry.indices),
            visibility.mesh_bounds(geometry),
        )

    def _surface_buffers(self, base: _UploadedMesh, geometry: MeshData, owner: ExitStack, skin: bool) -> _UploadedMesh:
        extended = base.skinned_buffers if skin else base.extended
        if extended is None:
            data = array("f", geometry.vertex_bytes())
            packed = array("f")
            for i, vertex in enumerate(geometry.vertices):
                packed.extend(data[i*11:i*11+11])
                packed.append(vertex.alpha)
                if skin:
                    assert vertex.skin is not None
                    packed.extend(vertex.skin.joints)
                    packed.extend(vertex.skin.weights)
            vertices = mesh.upload_buffer(self.api, self.device, mesh.BUFFER_VERTEX, packed.tobytes(), owner)
            extended = _UploadedMesh(vertices, base.indices, base.index_count, base.bounds, surface_format=True, skinned=skin)
            if skin:
                base.skinned_buffers = extended
            else:
                base.extended = extended
        return extended

    def _stage_draw(self, obj: SceneObject, lifetime: ExitStack) -> None:
        """Upload on the render thread and hold until publication or cancellation."""
        key = id(obj.mesh)
        if key not in self.meshes:
            with ExitStack() as owner:
                uploaded = self._upload_mesh(obj.mesh, owner)
                self.meshes[key] = _Resident(uploaded, owner.pop_all())
        self._mesh_pins[key] = self._mesh_pins.get(key, 0) + 1

        def release_mesh() -> None:
            self._mesh_pins[key] -= 1
            if not self._mesh_pins[key]:
                del self._mesh_pins[key]
                if key in self.meshes and all(
                        id(draw.mesh) != key and all(id(lod.mesh) != key for lod in draw.lods)
                        for draw, _, _ in self.draws) and not (self._sprites and key == id(self.panel)):
                    self.meshes.pop(key).owner.close()

        lifetime.callback(release_mesh)
        pixels = obj.texture
        if pixels not in self.textures:
            with ExitStack() as owner:
                source = pixels or TextureData(width=1, height=1, rgba=bytes([255])*4)
                texture = mesh.upload_texture(self.api, self.device, source, owner)
                self.textures[pixels] = _Resident(t.TextureSamplerBinding(texture=texture, sampler=self.sampler), owner.pop_all())
        self._texture_pins[pixels] = self._texture_pins.get(pixels, 0) + 1

        def release_texture() -> None:
            self._texture_pins[pixels] -= 1
            if not self._texture_pins[pixels]:
                del self._texture_pins[pixels]
                if pixels in self.textures and pixels not in self._sprite_textures and all(draw.texture != pixels for draw, _, _ in self.draws):
                    self.textures.pop(pixels).owner.close()

        lifetime.callback(release_texture)

    def _prepare_samplers(self, objects: Sequence[_Drawable], pending: ExitStack) -> dict[_Sampling, _Resident[h.Sampler]]:
        samplers: dict[_Sampling, _Resident[h.Sampler]] = {}
        for obj in objects:
            if not isinstance(obj, SceneObject):
                continue
            spec = obj._sampler()
            if spec is None or spec in samplers:
                continue
            if spec in self._samplers:
                samplers[spec] = self._samplers[spec]
            else:
                owner = pending.enter_context(ExitStack())
                info = t.SamplerCreateInfo(min_filter=spec.min_filter, mag_filter=spec.mag_filter,
                                           address_mode_u=spec.wrap_u, address_mode_v=spec.wrap_v,
                                           mipmap_mode=spec.mip_filter or 0, max_lod=32 if spec.mip_filter is not None else 0)
                sampler = self.api.SDL_CreateGPUSampler(self.device, info)
                owner.callback(self.api.SDL_ReleaseGPUSampler, self.device, sampler)
                samplers[spec] = _Resident(sampler, owner)
        return samplers

    def _replace(self, objects: Sequence[_Drawable]) -> None:
        source = objects
        inspection = self.debug.inspection_text if self.debug is not None else ""
        renderables: list[SceneObject | Text | Image | ScreenMesh | FilledRect | _ResolvedSprite] = []
        label_states = []
        for item in objects:
            if isinstance(item, Label):
                renderables.extend(item._drawables())
                label_states.append((item, item._key(), item.layout))
            else:
                renderables.append(item)
        if inspection:
            renderables.append(Text(inspection, anchor=Anchor.BOTTOM_LEFT, inset_x=12, inset_y=12))
        meshes: dict[int, _Resident[_UploadedMesh]] = {}
        textures: dict[TextureData | None, _Resident[t.TextureSamplerBinding]] = {}
        bindings: dict[tuple[TextureData | None, _Sampling], t.TextureSamplerBinding] = {}
        glyphs: dict[str, TextureData] = {}
        labels: dict[int, Overlay] = {}
        world_draws: list[tuple[SceneObject, _UploadedMesh, t.TextureSamplerBinding]] = []
        overlay_draws: list[tuple[SceneObject, _UploadedMesh, t.TextureSamplerBinding]] = []
        sprites: list[_ResolvedSprite] = []
        sprite_textures: dict[TextureData, h.Texture] = {}
        with ExitStack() as pending:
            samplers = self._prepare_samplers(renderables, pending)
            for item in renderables:
                if isinstance(item, _ResolvedSprite):
                    obj = SceneObject(mesh=self.panel, texture=item.pixels if isinstance(item.pixels,TextureData) else None, position=Position())
                elif isinstance(item, Text):
                    if not item.text:
                        continue
                    if item.text not in glyphs:
                        glyphs[item.text] = self.glyphs.get(item.text) or rasterize(item.text)
                    obj = SceneObject(mesh=self.panel, texture=glyphs[item.text], position=Position(), tint=item.color)
                    labels[id(obj)] = item
                elif isinstance(item, (Image, ScreenMesh, FilledRect)):
                    pixels = None if isinstance(item, FilledRect) else item.texture
                    if pixels is not None and not isinstance(pixels, TextureData):
                        raise ValueError("Overlay asset must be resolved through its scene asset directory")
                    geometry = item.mesh if isinstance(item, ScreenMesh) else self.panel
                    if isinstance(item, Image) and item.region is not None:
                        assert pixels is not None
                        geometry = _region_panel(item.region, pixels.width, pixels.height)
                    obj = SceneObject(mesh=geometry, texture=pixels, position=Position())
                    labels[id(obj)] = item
                else:
                    obj = item
                if not obj.mesh.indices:
                    continue
                key = id(obj.mesh)
                for geometry in (obj.mesh, *(lod.mesh for lod in obj.lods)):
                    mesh_key = id(geometry)
                    if mesh_key not in meshes:
                        if mesh_key in self.meshes:
                            meshes[mesh_key] = self.meshes[mesh_key]
                        else:
                            owner = pending.enter_context(ExitStack())
                            meshes[mesh_key] = _Resident(self._upload_mesh(geometry, owner), owner)
                if obj._joints or obj.material.alpha_cutoff is not None:
                    self._surface_buffers(meshes[key].value, obj.mesh, meshes[key].owner, bool(obj._joints))
                if obj.texture not in textures:
                    if obj.texture in self.textures:
                        textures[obj.texture] = self.textures[obj.texture]
                    else:
                        owner = pending.enter_context(ExitStack())
                        pixels = obj.texture or TextureData(width=1, height=1, rgba=b"\xff" * 4)
                        image = mesh.upload_texture(self.api, self.device, pixels, owner)
                        binding = t.TextureSamplerBinding(texture=image, sampler=self.sampler)
                        textures[obj.texture] = _Resident(binding, owner)
                binding = textures[obj.texture].value
                spec = obj._sampler()
                if spec is not None:
                    pair = (obj.texture, spec)
                    if pair not in bindings:
                        bindings[pair] = t.TextureSamplerBinding(texture=binding.texture, sampler=samplers[spec].value)
                    binding = bindings[pair]
                if isinstance(item, _ResolvedSprite):
                    sprites.append(item)
                    if isinstance(item.pixels, TextureData):
                        sprite_textures[item.pixels] = binding.texture
                else:
                    draws = world_draws if isinstance(item, SceneObject) else overlay_draws
                    draws.append((obj, meshes[key].value, binding))
            if (labels or self.debug is not None) and self.overlay is None:
                self.overlay = mesh.create_pipeline(self.api, self.device, self.window, overlay=True)
            pending.pop_all()
        meshes.update((key, self.meshes[key]) for key in self._mesh_pins)
        textures.update((key, self.textures[key]) for key in self._texture_pins)
        for key in self.meshes.keys() - meshes.keys():
            self.meshes[key].owner.close()
        for texture in self.textures.keys() - textures.keys():
            self.textures[texture].owner.close()
        for spec in self._samplers.keys() - samplers.keys():
            self._samplers[spec].owner.close()
        self.meshes, self.textures, self._samplers = meshes, textures, samplers
        if self.debug is not None:
            self._inspection_objects = source
            self._inspection_text = inspection
        self._label_states = label_states
        self._label_source = source if label_states else ()
        self.labels, self.glyphs = labels, glyphs
        self._world_count = len(world_draws)
        self.draws = world_draws + overlay_draws
        self._sprites, self._sprite_textures = sprites, sprite_textures
        if self._sprite_renderer is not None:
            self._sprite_renderer.retain(sprites)
        if not sprites and self._sprite_renderer is not None:
            self._sprite_renderer.close()
        if self._placements is not None:
            # Resolving a model can create equivalent drawables around the same live
            # transform. Reuse their placements through a HUD-only scene revision.
            if len(self._placements) != len(world_draws) or any(
                old.buffers is not buffers or old.obj.transform is not obj.transform
                or (old.obj is not obj and (old.obj != obj or any(
                    left.mesh is not right.mesh for left, right in zip(old.obj.lods, obj.lods))))
                for old, (obj, buffers, _) in zip(self._placements, world_draws)
            ):
                self._placements = None

    def release_depth(self) -> None:
        if self.depth:
            self.api.SDL_ReleaseGPUTexture(self.device, self.depth)
            self.depth = None

    def _activate(self, selection: Scene | SceneFile) -> None:
        level = selection if isinstance(selection, SceneFile) else None
        current = selection.scene if isinstance(selection, SceneFile) else selection
        assets = level.assets if level else self._default_assets
        assert assets is not None
        objects, bindings = current._resolve(assets)
        self._replace(objects)
        current._models = bindings
        if self.assets is not None and self.assets is not assets and self.assets._refresh == self._refresh:
            self.assets._refresh = None
            self.assets._stage_draw = None
            self.assets._retain(set(), set())
        self.assets = assets
        assets._retain(set(self.meshes), set(self.textures), {s.pixels for s in self._sprites if isinstance(s.pixels,VectorArtwork)})
        assets._refresh = self._refresh
        assets._stage_draw = self._stage_draw
        self.camera = level.camera if level else self._default_camera
        if self._audio is not None:
            self._audio._assets = assets
            self._audio._camera = self.camera
        world = level.collision if level else self._default_world
        if self.debug is not None and world is not None and self.debug.world is not world:
            self.debug.clear()
            self.debug.world = world
        self.active, self.revision = current, current._revision

    def _refresh(self) -> None:
        assert self.manager is not None
        self._activate(self.manager._selection)

    def depth_target(self, width: int, height: int) -> t.DepthStencilTargetInfo:
        current = self.manager.current if self.manager is not None else None
        if current is not None and (self.active is not current or self.revision != current._revision
                                    or any(item.sprite.texture != item.source or getattr(item.sprite, "material", None) != item.material_source
                                           or getattr(item.sprite,"normal_map",None)!=item.normal_source
                                           for item in self._sprites)):
            self._refresh()
        if any(label._key() != key or label.layout is not layout for label, key, layout in self._label_states):
            self._replace(self._label_source)
        if self.debug is not None and self.debug.inspection_text != self._inspection_text:
            self._replace(self._inspection_objects)
        if self.size != (width, height):
            info = t.TextureCreateInfo(
                format=mesh.D16_UNORM, usage=4,  # SDL_GPU_TEXTUREUSAGE_DEPTH_STENCIL_TARGET
                width=width, height=height, layer_count_or_depth=1, num_levels=1,
            )
            replacement = self.api.SDL_CreateGPUTexture(self.device, info)
            self.release_depth()
            self.depth, self.size = replacement, (width, height)
        if self._sun_map is not None and self._stock_light_projection is not None:
            self._prepare_shadow(self._sun_map, self._stock_light_projection)
        return t.DepthStencilTargetInfo(
            texture=self.depth, clear_depth=1.0, load_op=1, store_op=1, cycle=True,
        )

    def _render_transforms(self) -> Iterator[Transform]:
        yield self.camera
        if self.manager is not None:
            current = self.manager.current
            for obj in current.objects:
                if isinstance(obj, (Model, SceneObject)) and obj.transform is not None:
                    yield obj.transform
            for instance in current._models.values():
                yield from instance._poses
            if self.manager.level is not None:
                yield from (light.transform for light in self.manager.level.lights)
        for obj, _, _ in self.draws[:self._world_count]:
            if obj.transform is not None:
                yield obj.transform
            yield from (pose for pose, _ in obj._joints)

    def _lod_bounds(self, obj: SceneObject, base: _UploadedMesh) -> visibility.Bounds:
        bounds = base.bounds or visibility.mesh_bounds(obj.mesh)
        for lod in obj.lods:
            alt = self.meshes[id(lod.mesh)].value.bounds or visibility.mesh_bounds(lod.mesh)
            bounds = (min(bounds[0], alt[0]), min(bounds[1], alt[1]), min(bounds[2], alt[2]),
                      max(bounds[3], alt[3]), max(bounds[4], alt[4]), max(bounds[5], alt[5]))
        return bounds

    def _world_placements(self) -> list[_WorldPlacement]:
        if self._placements is None:
            self._placements = [
                _WorldPlacement(obj, buffers, texture, self.textures[obj.texture].value,
                                pose_matrix(obj.position, obj.pitch_degrees, obj.rotation_y_degrees,
                                            obj.roll_degrees, obj.scale),
                                self._lod_bounds(obj, buffers))
                for obj, buffers, texture in self.draws[:self._world_count]
            ]
        return self._placements

    def _prepare_shadow(self, shadow: ShadowMap, projection: Matrix) -> None:
        planes = visibility.frustum(projection)
        casters = []
        state = []
        for item in self._world_placements():
            obj = item.obj
            if obj.material.blend or not obj.material.casts_shadow or (obj.transform is not None and not obj.transform.world_visible):
                continue
            item.update_pose(self._display_matrix)
            if visibility.visible(item.bounds, planes):
                if item.packed_world is None:
                    item.packed_world = (c.c_float * 16)(*item.world)
                cutoff = obj.material.alpha_cutoff
                if cutoff is None and not item.palette:
                    casters.append((item.buffers, item.texture, item.packed_world))
                else:
                    values = (*item.world, .5 if cutoff is None else cutoff, 0, 0, 0, *(v for m in item.palette for v in m))
                    world = (c.c_float * len(values))(*values)
                    resident = self.meshes[id(obj.mesh)]
                    casters.append((self._surface_buffers(item.buffers, obj.mesh, resident.owner, bool(item.palette)), item.texture, world))
                # Custom sampler bindings are assembled anew on scene revisions.
                # The resident texture and sampling choices identify what is drawn.
                state.append((item.buffers, item.base_texture, obj._sampler(), item.world, cutoff, item.palette))
        new_state = tuple(state)
        if new_state != self._shadow_state:
            shadow.render(projection, casters)
            self._shadow_state = new_state

    def _draw_instances(self, command: h.CommandBuffer, render_pass: h.RenderPass, view: Matrix,
                        items: list[tuple[_WorldPlacement, MeshData, _UploadedMesh]], slot: int) -> None:
        api = self.api
        if self._instance_pipeline is None:
            self._instance_pipeline = mesh.create_pipeline(api, self.device, self.window, program="instanced")
            self._resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, self.device, self._instance_pipeline)
        first, _, buffers = items[0]
        state = [(item.world, item.obj.tint) for item, _, _ in items]
        cached = self._instance_buffers.get(slot)
        if cached is None or cached[0] != state:
            data = array("f")
            for world, color in state:
                data.extend(world)
                data.extend((*color, 1.))
            with ExitStack() as pending:
                binding = mesh.upload_buffer(api, self.device, mesh.BUFFER_VERTEX, data.tobytes(), pending)
                self._instance_buffers[slot] = (state, binding, pending.pop_all())
            if cached is not None:
                cached[2].close()
        instance_data = self._instance_buffers[slot][1]
        direction = self.light.direction
        uniform = (c.c_float * 20)(*view, direction.x, direction.y, direction.z,
                                   self.light.ambient if first.obj.material.lit else 1.)
        api.SDL_BindGPUGraphicsPipeline(render_pass, self._instance_pipeline)
        api.SDL_BindGPUFragmentSamplers(render_pass, 0, first.texture, 1)
        api.SDL_BindGPUVertexBuffers(render_pass, 0, buffers.vertices, 1)
        api.SDL_BindGPUVertexBuffers(render_pass, 1, instance_data, 1)
        api.SDL_BindGPUIndexBuffer(render_pass, buffers.indices, 0)
        api.SDL_PushGPUVertexUniformData(command, 0, uniform, c.sizeof(uniform))
        api.SDL_DrawGPUIndexedPrimitives(render_pass, buffers.index_count, len(items), 0, 0, 0)

    def _visible_groups(self, view: Matrix, local_lights: Sequence[PointLight]) -> Iterator[list[tuple[_WorldPlacement, MeshData, _UploadedMesh]]]:
        planes = visibility.frustum(view)
        inverse_camera = _inverse_affine(self._display_matrix(self.camera))
        opaque: list[tuple[_WorldPlacement, MeshData, _UploadedMesh]] = []
        transparent: list[tuple[_WorldPlacement, MeshData, _UploadedMesh]] = []
        for item in self._world_placements():
            obj = item.obj
            if obj.transform is not None and not obj.transform.world_visible:
                continue
            item.update_pose(self._display_matrix)
            if not visibility.visible(item.bounds, planes):
                continue
            geometry = item.detail(inverse_camera, self.camera.projection) if obj.lods else obj.mesh
            base = self.meshes[id(geometry)].value if obj.lods else item.buffers
            (transparent if obj.material.blend else opaque).append((item, geometry, base))
        transparent.sort(key=lambda row: row[0].view_depth(inverse_camera), reverse=True)

        def batch_key(row: tuple[_WorldPlacement, MeshData, _UploadedMesh]) -> tuple[int, int, Material] | int:
            placement, _, selected = row
            mat = placement.obj.material
            if mat.blend or mat.alpha_cutoff is not None or placement.palette or (mat.lit and
                    (local_lights or (self._sun_map and mat.receives_shadow))):
                return id(placement)
            return id(selected), id(placement.texture), mat

        # Only adjacent compatible opaque draws can share an instance buffer.
        for _, group in groupby(opaque, batch_key):
            yield list(group)
        for row in transparent:
            yield [row]

    def _draw_world_meshes(self, command: h.CommandBuffer, render_pass: h.RenderPass, aspect: float) -> None:
        api = self.api
        view = _view_projection(aspect, self._display_matrix(self.camera), self.camera.projection)
        bound_mesh: _UploadedMesh | None = None
        bound_texture: t.TextureSamplerBinding | None = None
        active: h.Pipeline | None = None
        level = self.manager.level if self.manager else None
        local_lights = level.lights if level else []
        batch_count = 0
        for members in self._visible_groups(view, local_lights):
            if len(members) > 1:
                self._draw_instances(command, render_pass, view, members, batch_count)
                batch_count += 1
                bound_mesh = bound_texture = active = None
                continue
            item, geometry, base = members[0]
            obj = item.obj
            receive = self._sun_map is not None and obj.material.lit and obj.material.receives_shadow
            advanced = obj.material.blend or obj.material.alpha_cutoff is not None or bool(item.palette or (obj.material.lit and local_lights))
            buffers = (self._surface_buffers(base, geometry, self.meshes[id(geometry)].owner, bool(item.palette))
                       if advanced else base)
            pipeline_key = buffers.skinned, obj.material.blend
            if advanced and pipeline_key not in self._surface_pipelines:
                program = "skinned_surface" if buffers.skinned else "surface"
                surface = mesh.create_pipeline(api, self.device, self.window, program=program, blend=obj.material.blend)
                self._resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, self.device, surface)
                self._surface_pipelines[pipeline_key] = surface
            pipeline = self._surface_pipelines[pipeline_key] if advanced else self._receiver if receive else self.pipeline
            if pipeline is not active:
                assert pipeline is not None
                api.SDL_BindGPUGraphicsPipeline(render_pass, pipeline)
                if receive and self._sun_map is not None:
                    api.SDL_BindGPUFragmentSamplers(render_pass, 1, self._sun_map.binding, 1)
                active = pipeline
            if advanced:
                shadow_binding = self._sun_map.binding if receive and self._sun_map else item.texture
                api.SDL_BindGPUFragmentSamplers(render_pass, 1, shadow_binding, 1)
            if bound_texture is not item.texture:
                api.SDL_BindGPUFragmentSamplers(render_pass, 0, item.texture, 1)
                bound_texture = item.texture
            if bound_mesh is not buffers:
                api.SDL_BindGPUVertexBuffers(render_pass, 0, buffers.vertices, 1)
                api.SDL_BindGPUIndexBuffer(render_pass, buffers.indices, 0)
                bound_mesh = buffers
            if advanced:
                shadow_clip = compose(self._stock_light_projection, item.world) if receive and self._stock_light_projection else (0.,)*16
                cutoff = obj.material.alpha_cutoff
                sun = self.light.direction
                values = (*compose(view, item.world), *item.world, *shadow_clip, *obj.tint, -1. if obj.material.blend else .5 if cutoff is None else cutoff,
                          *_normal_columns(item.world), sun.x, sun.y, sun.z, self.light.ambient if obj.material.lit else 1.,
                          float(receive), obj.material.opacity, 0., 0., *(v for m in item.palette for v in m))
                uniform = (c.c_float * len(values))(*values)
                lamps = _lights(local_lights if obj.material.lit else (), item.bounds, self._display_matrix)
                payload = (c.c_float * len(lamps))(*lamps)
                api.SDL_PushGPUFragmentUniformData(command, 0, payload, c.sizeof(payload))
            else:
                uniform = item.camera_uniform(view, self.light, self._stock_light_projection if receive else None)
            api.SDL_PushGPUVertexUniformData(command, 0, uniform, c.sizeof(uniform))
            api.SDL_DrawGPUIndexedPrimitives(render_pass, buffers.index_count, 1, 0, 0, 0)
        for slot in range(batch_count, len(self._instance_buffers)):
            self._instance_buffers.pop(slot)[2].close()

    def _debug_draws(self) -> Iterator[tuple[SceneObject, _UploadedMesh, t.TextureSamplerBinding]]:
        assert self.debug is not None and self._debug_buffers is not None
        for line in self.debug.lines():
            delta = line.end - line.start
            length = delta.length()
            if length == 0:
                continue
            obj = SceneObject(mesh=self._debug_cube, position=line.start + delta.scaled(0.5),
                              rotation_y_degrees=degrees(atan2(delta.x, delta.z)),
                              pitch_degrees=degrees(atan2(delta.y, hypot(delta.x, delta.z))),
                              scale=Scale(x=self.debug.thickness, y=self.debug.thickness, z=length), tint=line.color)
            yield obj, self._debug_buffers, self._debug_texture

    def _draw_overlays(self, command: h.CommandBuffer, render_pass: h.RenderPass) -> None:
        if self.overlay is None:
            return
        assert self.size is not None
        api = self.api
        api.SDL_BindGPUGraphicsPipeline(render_pass, self.overlay)
        previous_texture = previous_buffers = None
        for obj, buffers, texture in self.draws[self._world_count:]:
            item = self.labels[id(obj)]
            if not isinstance(item, Text) and not item.layout.visible:
                continue
            if isinstance(item,Image) and isinstance(item.material,Material2D):
                pixels=item.texture
                assert isinstance(pixels,TextureData)
                natural=(item.region.width,item.region.height) if item.region else (pixels.width,pixels.height)
                x,y,w,hgt=item.layout.rectangle(*self.size,natural)
                if w<=0 or hgt<=0:
                    continue
                if self._hud_materials is None:
                    self._hud_materials=(_SpriteRenderer(api,self.device,self.window,self._resources),
                                         self._upload_mesh(self.panel,self._resources))
                hud,quad=self._hud_materials
                from .world2d import Vec2
                sprite=Sprite(pixels,region=item.region,size=Vec2(w,hgt),tint=item.layout.tint,opacity=item.layout.opacity,
                    transform=Transform2D(position=Vec2(x+w/2,y+hgt/2),rotation_degrees=-item.layout.rotation_degrees),sampling="linear")
                hud.draw(command,render_pass,Camera2D(),Viewport(window_size=self.size),[_ResolvedSprite(sprite,pixels,item.material)],
                    {pixels:texture.texture},quad.vertices,quad.indices,seconds=self.manager.current.elapsed_seconds if self.manager else 0.)
                api.SDL_BindGPUGraphicsPipeline(render_pass,self.overlay)
                previous_texture=previous_buffers=None
                continue
            if previous_texture is not texture:
                api.SDL_BindGPUFragmentSamplers(render_pass, 0, texture, 1)
                previous_texture = texture
            if previous_buffers is not buffers:
                api.SDL_BindGPUVertexBuffers(render_pass, 0, buffers.vertices, 1)
                api.SDL_BindGPUIndexBuffer(render_pass, buffers.indices, 0)
                previous_buffers = buffers
            uniform = _screen_uniform(item, *self.size, obj.texture)
            api.SDL_PushGPUVertexUniformData(command, 0, uniform, c.sizeof(uniform))
            api.SDL_DrawGPUIndexedPrimitives(render_pass, buffers.index_count, 1, 0, 0, 0)

    def _draw_sprites(self, command: h.CommandBuffer, render_pass: h.RenderPass, *, screen: bool = False) -> None:
        if not self._sprites:
            return
        assert self.manager is not None
        if self._sprite_renderer is None:
            self._sprite_renderer = _SpriteRenderer(self.api, self.device, self.window, self._resources)
        scene = self.manager.current
        environment = scene.rendering2d
        if screen and (environment is None or not any(layer.screen for layer in environment.layers.values())):
            return
        panel = self.meshes[id(self.panel)].value
        groups = {}
        if environment is not None:
            for sprite in self._sprites:
                name = sprite.sprite.canvas_layer
                layer = environment.layer(name)
                if layer.screen == screen:
                    groups.setdefault(layer, []).append(sprite)
        lighting = environment.lighting if environment and environment.lighting else scene.lighting2d
        def draw(camera: Camera2D, viewport: Viewport) -> None:
            renderer = self._sprite_renderer
            assert renderer is not None
            if environment is None:
                renderer.draw(command, render_pass, camera, viewport, self._sprites, self._sprite_textures,
                              panel.vertices, panel.indices, scene.art_profile, lighting, seconds=scene.elapsed_seconds)
                return
            for layer in sorted(environment.layers.values(), key=lambda entry: entry.order):
                if layer not in groups:
                    continue
                positions = layer.positions(type(camera.position)() if screen else camera.position,scene.elapsed_seconds)
                for position in positions:
                    projected=Camera2D(position=position,zoom=1 if screen else camera.zoom)
                    renderer.draw(command,render_pass,projected,viewport,groups[layer],self._sprite_textures,
                        panel.vertices,panel.indices,scene.art_profile,None if screen else lighting,seconds=scene.elapsed_seconds)

        w, hgt = scene.viewport.window_size
        dw, dh = scene.viewport.drawable_size or scene.viewport.window_size
        if screen or scene.split_cameras is None or w < 2 or dw < 2:
            draw(scene.camera2d, scene.viewport)
            return
        left, drawable_left = w // 2, dw // 2
        api = self.api
        for camera, x, width, logical in ((scene.split_cameras[0], 0, drawable_left, left),
                                         (scene.split_cameras[1], drawable_left, dw - drawable_left, w - left)):
            api.SDL_SetGPUViewport(render_pass, GPUViewport(x, 0, width, dh, 0, 1))
            api.SDL_SetGPUScissor(render_pass, GPURect(x, 0, width, dh))
            draw(camera, Viewport(window_size=(logical, hgt), drawable_size=(width, dh)))
        api.SDL_SetGPUViewport(render_pass, GPUViewport(0, 0, dw, dh, 0, 1))
        api.SDL_SetGPUScissor(render_pass, GPURect(0, 0, dw, dh))

    def prepare_camera(self, command: h.CommandBuffer, width: int, height: int, depth: t.DepthStencilTargetInfo,
                       background: tuple[float, float, float, float]) -> None:
        self._prepared_camera_effect = False
        if self.manager is None or self.assets is None:
            return
        scene = self.manager.current
        camera = scene.camera2d
        views = [(0,width,(camera.effects,camera.after_hud_effects))]
        if scene.split_cameras is not None and width > 1:
            left = width//2
            views = [(x,w,(camera.effects+base.effects+split.effects,
                           camera.after_hud_effects+base.after_hud_effects+split.after_hud_effects))
                     for x,w,base,split in zip((0,left),(left,width-left),
                         (camera.left_effects,camera.right_effects),scene.split_cameras)]
        if scene.rendering2d and scene.rendering2d.antialiasing=="spatial":
            views=[(x,w,(before+("@engine/edge-smoothing",),after)) for x,w,(before,after) in views]
        if not any(any(stages) for _,_,stages in views):
            return
        if self._camera_effects is None:
            self._camera_effects = CameraEffects(self, self._resources)
        self._camera_effects.configure(self.assets, views, width, height)
        self._camera_effects.seconds = self.manager.current.elapsed_seconds
        self._camera_effects.prepare(self, command, depth, background)
        self._prepared_camera_effect = True

    def _draw_camera_world(self, command: h.CommandBuffer, render_pass: h.RenderPass, aspect: float) -> None:
        self._draw_world_meshes(command, render_pass, aspect)
        if self.debug is not None and self.debug.enabled:
            assert self.overlay is not None
            api = self.api
            api.SDL_BindGPUGraphicsPipeline(render_pass, self.overlay)
            for obj, buffers, texture in self._debug_draws():
                api.SDL_BindGPUFragmentSamplers(render_pass, 0, texture, 1)
                api.SDL_BindGPUVertexBuffers(render_pass, 0, buffers.vertices, 1)
                api.SDL_BindGPUIndexBuffer(render_pass, buffers.indices, 0)
                uniform = _object_uniform(aspect, obj, self.camera, self.light, self._display_matrix)
                api.SDL_PushGPUVertexUniformData(command, 0, uniform, c.sizeof(uniform))
                api.SDL_DrawGPUIndexedPrimitives(render_pass, buffers.index_count, 1, 0, 0, 0)
        self._draw_sprites(command, render_pass)

    def draw(self, command: h.CommandBuffer, render_pass: h.RenderPass, aspect: float) -> None:
        if self._prepared_camera_effect and self._camera_effects is not None:
            self._camera_effects.draw(command, render_pass)
            self._prepared_camera_effect = False
            return
        self._draw_camera_world(command, render_pass, aspect)
        self._draw_sprites(command, render_pass, screen=True)
        self._draw_overlays(command, render_pass)
