"""Game-facing contracts and bindings to the project's SDL3 game engine.

Distances are metres, angles are degrees, and +Z is forward. The private GLB
primitive reader used below is isolated at this boundary.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from math import atan2, ceil, cos, degrees, exp, hypot, pi, radians, sin, sqrt
from pathlib import Path
from typing import Any, cast
import base64
import json
import tempfile

from engine import assets as native_assets
from engine.audio import Audio
from engine.collision import Bounds, CollisionWorld, Wall
from engine.geometry import (WHITE, Color, Matrix, MeshData, Position, Scale,
                             Transform as NativePose, Vertex, compose, pose_matrix)
from engine.input import Button, Controls, GamepadButton, Key, MouseButton
from engine.mesh_builder import MeshBuilder
from engine.raycast import Ray
from engine.ui import Anchor, FilledRect, ScreenLayout, ScreenMesh
from engine.scene import Camera, Drawable, Scene

from .port_renderer import Surface, WorldObject, model_surface, run_port


@dataclass(frozen=True, slots=True)
class Vec3:
    x: float = 0
    y: float = 0
    z: float = 0

    def __add__(self, b: Vec3) -> Vec3:
        return Vec3(self.x + b.x, self.y + b.y, self.z + b.z)

    def __sub__(self, b: Vec3) -> Vec3:
        return Vec3(self.x - b.x, self.y - b.y, self.z - b.z)

    def __mul__(self, factor: float) -> Vec3:
        return Vec3(self.x * factor, self.y * factor, self.z * factor)

    __rmul__ = __mul__

    def __truediv__(self, factor: float) -> Vec3:
        return self * (1 / factor)

    def dot(self, b: Vec3) -> float:
        return self.x * b.x + self.y * b.y + self.z * b.z

    def length(self) -> float:
        return hypot(self.x, self.y, self.z)

    def normalized(self) -> Vec3:
        length = self.length()
        return self / length if length else Vec3()


@dataclass(slots=True)
class Transform:
    position: Vec3 = Vec3()
    yaw: float = 0
    pitch: float = 0
    roll: float = 0
    scale: Vec3 = Vec3(1, 1, 1)
    visible: bool = True


@dataclass(frozen=True, slots=True)
class RaycastHit:
    point: Vec3
    normal: Vec3
    distance: float
    object_id: int


class EnginePhysics(ABC):
    @abstractmethod
    def raycast(self, origin: Vec3, direction: Vec3, max_distance: float) -> RaycastHit | None:
        """Return the nearest solid hit within max_distance metres."""

    @abstractmethod
    def overlaps(self, center: Vec3, size: Vec3) -> bool:
        """Test a world-space axis-aligned box, using its full dimensions."""

    @abstractmethod
    def slide(self, center: Vec3, delta: Vec3, size: Vec3) -> Vec3:
        """Move a box along unblocked axes and return its new center."""

    @abstractmethod
    def apply_force(self, velocity: Vec3, force: Vec3, mass: float, seconds: float) -> Vec3:
        """Integrate force over the step and return velocity in metres per second."""


class EngineInput(ABC):
    @abstractmethod
    def held(self, name: str) -> bool:
        """Read a named button's current state."""

    @abstractmethod
    def pressed(self, name: str) -> bool:
        """Read a button's press edge for this update."""

    @property
    @abstractmethod
    def mouse_dx(self) -> float:
        """Horizontal relative mouse counts accumulated this update."""

    @property
    @abstractmethod
    def mouse_dy(self) -> float:
        """Vertical relative mouse counts accumulated this update."""

    @property
    @abstractmethod
    def focused(self) -> bool:
        """Whether the game window has input focus."""

    @property
    @abstractmethod
    def captured(self) -> bool:
        """Whether mouse motion currently controls the camera."""


class EngineScene(ABC):
    delta_time: float
    camera_position: Vec3
    camera_direction: Vec3

    @abstractmethod
    def load_gltf_model(self, path: str) -> ModelResource:
        """Load reusable mesh, material and joint data for an asset-relative path."""

    @abstractmethod
    def model(self, path: str, transform: Transform | None = None) -> ModelInstance:
        """Place an instance with independently editable joints."""

    @abstractmethod
    def box(self, center: Vec3, size: Vec3, color: tuple[float, float, float]) -> None:
        """Add static geometry with linear RGB tint."""

    @abstractmethod
    def block(self, size: Vec3, color: tuple[float, float, float], transform: Transform) -> None:
        """Attach a box to a live transform for markers and visual effects."""

    @abstractmethod
    def follow(self, target: Vec3, yaw: float, pitch: float, physics: EnginePhysics,
               vehicle: bool = False) -> None:
        """Place the orbit camera behind a subject, retracting it at obstructions."""

    @abstractmethod
    def sound(self, name: str) -> None:
        """Play a named project audio cue."""

    @abstractmethod
    def run(self, input: EngineInput, ui: EngineUI, on_update: Callable[[float], None],
            fullscreen: bool = False, mute: bool = False) -> None:
        """Invoke on_update with elapsed seconds before each drawable frame."""


class EngineUI(ABC):
    @abstractmethod
    def update(self, *, health: int, cash: int, weapon: str, wanted: int, position: Vec3,
               yaw: float, markers: Sequence[tuple[Vec3, str]], ammo: int = 0,
               status: str = "", prompt: str = "", aiming: bool = False) -> None:
        """Present player stats and project world markers onto the circular radar."""


def _position(v: Vec3) -> Position:
    return Position(x=v.x, y=v.y, z=v.z)


def _bounds(v: Vec3) -> Bounds:
    return Bounds(width=v.x, height=v.y, depth=v.z)


def ray_box_distance(origin: Vec3, direction: Vec3, center: Vec3, size: Vec3) -> float | None:
    if direction == Vec3():
        return None
    return Ray(origin=_position(origin), direction=_position(direction)).box_distance(_bounds(size), at=_position(center))


class CustomPhysics(EnginePhysics):
    # TODO: Bind to custom Python engine API here when porting collision/forces.
    def __init__(self, solids: Iterable[tuple[Vec3, Vec3]]) -> None:
        self.solids = tuple(solids)
        self._walls = tuple(Wall(center=_position(p), bounds=_bounds(s)) for p, s in self.solids)
        self._world = CollisionWorld(self._walls)

    def overlaps(self, center: Vec3, size: Vec3) -> bool:
        return self._world.would_collide(_bounds(size), at=_position(center))

    def slide(self, center: Vec3, delta: Vec3, size: Vec3) -> Vec3:
        # Short steps bound travel relative to the body, including at vehicle speeds.
        count = max(1, ceil(delta.length() / (min(size.x, size.y, size.z) * 0.45)))
        step = delta / count
        axes = [v for v in (Vec3(x=step.x), Vec3(y=step.y), Vec3(z=step.z)) if v != Vec3()]
        bounds = _bounds(size)
        for _ in range(count):
            for offset in axes:
                next_position = center + offset
                if not self._world.would_collide(bounds, at=_position(next_position)):
                    center = next_position
        return center

    def raycast(self, origin: Vec3, direction: Vec3, max_distance: float) -> RaycastHit | None:
        if direction == Vec3() or max_distance < 0:
            return None
        ray = Ray(origin=_position(origin), direction=_position(direction))
        nearest: RaycastHit | None = None
        for index, wall in enumerate(self._walls):
            distance = ray.box_distance(wall.bounds, at=wall.center)
            if distance is None or distance > max_distance or (nearest and nearest.distance <= distance):
                continue
            point = origin + direction.normalized() * distance
            center, size = self.solids[index]
            p = point - center
            ratios = (p.x / size.x, p.y / size.y, p.z / size.z)
            axis = max(range(3), key=lambda i: abs(ratios[i]))
            normal = [0., 0., 0.]
            normal[axis] = 1. if ratios[axis] >= 0 else -1.
            nearest = RaycastHit(point, Vec3(*normal), distance, index)
        return nearest

    def apply_force(self, velocity: Vec3, force: Vec3, mass: float, seconds: float) -> Vec3:
        if mass <= 0 or seconds < 0:
            raise ValueError("Force integration requires positive mass and a nonnegative step")
        return velocity + force * (seconds / mass)


class CustomInput(EngineInput):
    # TODO: Bind to custom Python engine API here for held keys, edges and orbit input.
    _buttons = {**{k.name.lower(): k for k in Key},
                "mouse1": MouseButton.LEFT, "mouse2": MouseButton.RIGHT,
                "south": GamepadButton.SOUTH, "north": GamepadButton.NORTH,
                "tab": 43, "shift": 225, "1": 30, "2": 31, "f": 9,
                "q": 20, "c": 6, "enter": 40}

    def __init__(self) -> None:
        self.controls = Controls(mouse_look=True)

    def held(self, name: str) -> bool:
        if name.lower() == "shift":
            return self.controls.held(cast(Button, 225), cast(Button, 229))
        return self.controls.held(cast(Button, self._buttons[name.lower()]))

    def pressed(self, name: str) -> bool:
        if name.lower() == "shift":
            return self.controls.pressed(cast(Button, 225), cast(Button, 229))
        return self.controls.pressed(cast(Button, self._buttons[name.lower()]))

    @property
    def mouse_dx(self) -> float:
        return self.controls.mouse_delta_x

    @property
    def mouse_dy(self) -> float:
        return self.controls.mouse_delta_y

    @property
    def focused(self) -> bool:
        return self.controls.focused

    @property
    def captured(self) -> bool:
        return self.controls.mouse_captured


@dataclass(frozen=True, slots=True)
class _Node:
    name: str
    parent: int
    rest: Matrix
    primitives: tuple[tuple[MeshData, native_assets.TextureData | None], ...]


@dataclass(frozen=True, slots=True)
class ModelResource:
    nodes: tuple[_Node, ...]


def _resource_bytes(folder: Path, uri: str) -> bytes:
    if uri.startswith("data:"):
        prefix, encoded = uri.split(",", 1)
        if not prefix.endswith(";base64"):
            raise ValueError("Expected a base64 glTF data URI")
        return base64.b64decode(encoded, validate=True)
    path = (folder / uri).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError("glTF URI must stay inside its asset directory")
    return path.read_bytes()


@lru_cache(maxsize=12)
def _png(data: bytes) -> native_assets.TextureData:
    # SDL's engine PNG decoder takes a filename. Keep embedded material images
    # self-contained and share decoded atlas bytes across separate model files.
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "color.png"
        path.write_bytes(data)
        return native_assets.load_png(path)


def _rest_matrix(node: dict[str, Any]) -> Matrix:
    if "matrix" in node:
        matrix = tuple(float(n) for n in node["matrix"])
    else:
        x, y, z, w = node.get("rotation", (0., 0., 0., 1.))
        sx, sy, sz = node.get("scale", (1., 1., 1.))
        px, py, pz = node.get("translation", (0., 0., 0.))
        matrix = ((1-2*y*y-2*z*z)*sx, (2*x*y+2*w*z)*sx, (2*x*z-2*w*y)*sx, 0.,
                  (2*x*y-2*w*z)*sy, (1-2*x*x-2*z*z)*sy, (2*y*z+2*w*x)*sy, 0.,
                  (2*x*z+2*w*y)*sz, (2*y*z-2*w*x)*sz, (1-2*x*x-2*y*y)*sz, 0., px, py, pz, 1.)
    if len(matrix) != 16:
        raise ValueError("Expected a four-column glTF node matrix")
    # Convert right-handed glTF to the native left-handed mesh coordinates.
    return tuple(-v if ((i % 4 == 2) != (i // 4 == 2)) else v for i, v in enumerate(matrix))


@lru_cache(maxsize=64)
def load_gltf_model(path: str) -> ModelResource:
    """Load a glTF 2.0 scene with named joints, triangle primitives and PNG base colors."""
    source = Path(path)
    doc: dict[str, Any]
    if source.suffix.lower() == ".glb":
        parsed, binary = native_assets._chunks(source.read_bytes())
        doc = cast(dict[str, Any], parsed)
    elif source.suffix.lower() == ".gltf":
        doc = json.loads(source.read_text(encoding="utf-8"))
        if doc["asset"]["version"] != "2.0" or len(doc["buffers"]) != 1:
            raise ValueError("Expected a glTF 2.0 asset with one geometry buffer")
        binary = memoryview(_resource_bytes(source.parent, doc["buffers"][0]["uri"]))
    else:
        raise ValueError(f"Expected .glb or .gltf: {path}")

    meshes: dict[int, tuple[tuple[MeshData, native_assets.TextureData | None], ...]] = {}
    def primitives(index: int) -> tuple[tuple[MeshData, native_assets.TextureData | None], ...]:
        if index not in meshes:
            parts: list[tuple[MeshData, native_assets.TextureData | None]] = []
            for prim in doc["meshes"][index]["primitives"]:
                material = doc["materials"][prim["material"]] if "material" in prim else {}
                pbr = dict(material.get("pbrMetallicRoughness", {}))
                mapping = pbr.pop("baseColorTexture", None)
                tex = None
                if mapping is not None:
                    img = doc["images"][doc["textures"][mapping["index"]]["source"]]
                    if "uri" in img:
                        data = _resource_bytes(source.parent, img["uri"])
                    else:
                        view = doc["bufferViews"][img["bufferView"]]
                        offset = view.get("byteOffset", 0)
                        data = bytes(binary[offset:offset + view["byteLength"]])
                    tex = _png(data)
                geometry = MeshData([], [])
                native_assets._add_primitive(geometry, doc, binary, prim, native_assets._factor(pbr))
                parts.append((geometry, tex))
            meshes[index] = tuple(parts)
        return meshes[index]

    nodes: list[_Node] = []
    seen: set[int] = set()
    def visit(index: int, parent: int) -> None:
        if index in seen:
            raise ValueError("Expected a glTF tree with unique parentage")
        seen.add(index)
        node = doc["nodes"][index]
        slot = len(nodes)
        nodes.append(_Node(node.get("name", f"node_{index}"), parent, _rest_matrix(node),
                           primitives(node["mesh"]) if "mesh" in node else ()))
        for child in node.get("children", []):
            visit(child, slot)

    for root in doc["scenes"][doc.get("scene", 0)]["nodes"]:
        visit(root, -1)
    return ModelResource(tuple(nodes))


class _WorldPose(NativePose):
    world: Matrix
    def matrix(self) -> Matrix:
        return self.world


def _matrix(p: Transform) -> Matrix:
    return pose_matrix(_position(p.position), p.pitch, p.yaw, p.roll,
                       Scale(x=p.scale.x, y=p.scale.y, z=p.scale.z))


class ModelInstance:
    """Each part is an editable transform relative to its authored joint pivot."""
    type _PoseKey = tuple[Vec3, float, float, float, Vec3]
    _identity = _matrix(Transform())

    @staticmethod
    def _pose_key(transform: Transform) -> _PoseKey:
        return transform.position, transform.pitch, transform.yaw, transform.roll, transform.scale

    def __init__(self, resource: ModelResource, transform: Transform, model: str = "") -> None:
        self.transform = transform
        self.parts = {node.name: Transform() for node in resource.nodes}
        self._nodes = resource.nodes
        self._poses = [_WorldPose() for _ in self._nodes]
        self._root_key: ModelInstance._PoseKey | None = None
        self._root_world = self._identity
        self._local_keys: list[ModelInstance._PoseKey | None] = [None] * len(self._nodes)
        self._local_matrices = [node.rest for node in self._nodes]
        self._parent_matrices: list[Matrix | None] = [None] * len(self._nodes)
        self.objects: list[WorldObject] = []
        for i, node in enumerate(self._nodes):
            surface = model_surface(model, node.name)
            caster = surface in (Surface.MATTE, Surface.PAINT, Surface.GLASS, Surface.CHROME)
            footprint = None
            if surface == Surface.PAINT:
                footprint = (1.16, 2.58 if model == "van" else 2.18, .72)
            elif node.name == "torso" and model in ("player", "civilian", "officer"):
                footprint = (.46, .38, .52)
            for mesh, texture in node.primitives:
                self.objects.append(WorldObject(position=Position(), mesh=mesh, texture=texture,
                                                transform=self._poses[i], surface=surface, casts_shadow=caster,
                                                footprint=footprint))
                footprint = None
        self.sync()

    def sync(self) -> None:
        root_key = self._pose_key(self.transform)
        if root_key != self._root_key:
            self._root_world = _matrix(self.transform)
            self._root_key = root_key
        for i, (node, pose) in enumerate(zip(self._nodes, self._poses)):
            local = self.parts[node.name]
            parent = self._poses[node.parent] if node.parent >= 0 else None
            pose.visible = local.visible and (parent.visible if parent else self.transform.visible)
            parent_world = parent.world if parent else self._root_world
            key = self._pose_key(local)
            if key != self._local_keys[i]:
                motion = _matrix(local)
                self._local_matrices[i] = node.rest if motion == self._identity else compose(node.rest, motion)
                self._local_keys[i] = key
            elif parent_world is self._parent_matrices[i]:
                continue
            relative = self._local_matrices[i]
            pose.world = parent_world if relative == self._identity else compose(parent_world, relative)
            self._parent_matrices[i] = parent_world

class CustomScene(EngineScene):
    # TODO: Bind to custom Python engine API here for geometry, camera, audio and frame time.
    def __init__(self, asset_dir: Path) -> None:
        self.asset_dir = Path(asset_dir).resolve()
        self.camera = Camera()
        self._audio = Audio()
        self._scene = Scene()
        self._world: list[Drawable] = []
        self._revision_needed = False
        self.instances: list[ModelInstance] = []
        self._blocks: list[tuple[Transform, _WorldPose]] = []
        self._static = MeshBuilder()
        self._boom = 0.
        self._vehicle_blend = 0.
        self._following_vehicle = False
        self._subject: Vec3 | None = None
        self._transition_offset = Vec3()
        self.delta_time = 1 / 60
        self.aspect = 16 / 9
        self.camera_position = Vec3()
        self.camera_direction = Vec3(z=1)
        self._muted = False

    def load_gltf_model(self, path: str) -> ModelResource:
        candidate = (self.asset_dir / path).resolve()
        if not candidate.is_relative_to(self.asset_dir):
            raise ValueError("Model must be inside the project asset directory")
        return load_gltf_model(str(candidate))

    def model(self, path: str, transform: Transform | None = None) -> ModelInstance:
        result = ModelInstance(self.load_gltf_model(path), transform or Transform(), Path(path).stem)
        self.instances.append(result)
        self._world.extend(result.objects)
        self._revision_needed = True
        return result

    def box(self, center: Vec3, size: Vec3, color: tuple[float, float, float]) -> None:
        part = MeshData.box(width=size.x, height=size.y, depth=size.z)
        self._static.add_mesh(part, transform=NativePose(position=_position(center)), tint=Color(*color))
        self._revision_needed = True

    def block(self, size: Vec3, color: tuple[float, float, float], transform: Transform) -> None:
        pose = _WorldPose()
        pose.world, pose.visible = _matrix(transform), transform.visible
        mesh = MeshData.box(width=size.x, height=size.y, depth=size.z)
        self._world.append(WorldObject(mesh=mesh, position=Position(), tint=Color(*color), transform=pose,
                                       surface=Surface.EMISSIVE, casts_shadow=False))
        self._blocks.append((transform, pose))
        self._revision_needed = True

    def _flush_static(self) -> None:
        for mesh in self._static.build():
            self._world.append(WorldObject(position=Position(), mesh=mesh))
        self._static = MeshBuilder()

    def follow(self, target: Vec3, yaw: float, pitch: float, physics: EnginePhysics,
               vehicle: bool = False) -> None:
        pitch = max(-65., min(35., pitch))
        angle, tilt = radians(yaw), radians(pitch)
        forward = Vec3(sin(angle)*cos(tilt), sin(tilt), cos(angle)*cos(tilt))
        right = Vec3(cos(angle), 0, -sin(angle))
        fade = exp(-9 * self.delta_time)
        if self._subject is None:
            self._vehicle_blend = float(vehicle)
        elif vehicle != self._following_vehicle:
            self._transition_offset = self._subject - target
        self._transition_offset *= fade
        self._subject = target + self._transition_offset
        self._following_vehicle = vehicle
        self._vehicle_blend = self._vehicle_blend * fade + float(vehicle) * (1 - fade)
        pivot = self._subject + Vec3(y=1.52 - .17 * self._vehicle_blend)
        shoulder = .38 * (1 - self._vehicle_blend)
        side = physics.raycast(pivot, right, shoulder + .2) if shoulder else None
        pivot += right * (min(shoulder, max(0., side.distance-.2)) if side else shoulder)
        distance = 3.85 + 2.15 * self._vehicle_blend
        # Retract the boom immediately at an obstruction, extend after it clears.
        # Probe the center and near-plane edges so building corners cannot clip the camera.
        for offset in (Vec3(), right*.16, right*-.16, Vec3(y=.14)):
            obstruction = physics.raycast(pivot + offset, forward * -1, distance + .2)
            if obstruction:
                distance = min(distance, max(.12, obstruction.distance - .21))
        if forward.y > .001:
            distance = min(distance, max(.12, (pivot.y-.21)/forward.y))
        if self._boom <= 0 or distance < self._boom:
            self._boom = distance
        else:
            self._boom += (distance-self._boom) * (1-exp(-7*self.delta_time))
        eye = pivot - forward * self._boom
        self.camera.position = _position(eye)
        self.camera.rotation_y_degrees = yaw
        self.camera.pitch_degrees = pitch
        self.camera_position, self.camera_direction = eye, forward

    def sound(self, name: str) -> None:
        if not self._muted:
            try:
                self._audio.play(Path("audio") / f"{name}.wav", channel="effects")
            except RuntimeError as error:
                self._muted = True
                print(f"Audio disabled: {error}", flush=True)

    def run(self, input: EngineInput, ui: EngineUI, on_update: Callable[[float], None],
            fullscreen: bool = False, mute: bool = False) -> None:
        if not isinstance(input, CustomInput) or not isinstance(ui, CustomUI):
            raise TypeError("Use the matching SDL input and UI adapters with CustomScene")
        self._flush_static()
        self._muted = mute
        self._scene.replace([*self._world, *ui.objects])
        self._revision_needed = False
        def frame(seconds: float) -> None:
            self.delta_time = min(max(seconds, 0.), .1)
            self.aspect = input.controls.viewport.aspect
            on_update(self.delta_time)
            for instance in self.instances:
                instance.sync()
            for transform, pose in self._blocks:
                pose.visible = transform.visible
                if pose.visible:
                    pose.world = _matrix(transform)
            if ui.dirty or self._revision_needed:
                self._flush_static()
                self._scene.replace([*self._world, *ui.objects])
                ui.dirty = False
                self._revision_needed = False

        def launch() -> None:
            run_port("Port Calder | South Quay", scene=self._scene, camera=self.camera, controls=input.controls,
                     on_update=frame, asset_dir=self.asset_dir, audio=None if self._muted else self._audio,
                     window_size=(1920,1080), fullscreen=fullscreen)
        try:
            launch()
        except RuntimeError as error:
            if self._muted or "audio" not in str(error).lower():
                raise
            self._muted = True
            print(f"Audio disabled: {error}", flush=True)
            launch()

def _fan(points: Sequence[tuple[float, float]]) -> MeshData:
    vertices = [Vertex(x=0, y=0, color=WHITE), *(Vertex(x=x, y=y, color=WHITE) for x, y in points)]
    indices = [index for i in range(len(points)) for index in (0, i + 1, (i + 1) % len(points) + 1)]
    return MeshData(vertices, indices)


def _glyph(char: str) -> int:
    if char == "·":
        return 95
    return ord(char) - 32 if " " <= char <= "~" else ord("?") - 32


@lru_cache(maxsize=256)
def _line_width(text: str, advances: tuple[int, ...]) -> float:
    return sum(advances[_glyph(char)] for char in text) / 1000


@lru_cache(maxsize=256)
def _lettering(text: str, advances: tuple[int, ...]) -> MeshData:
    """Build a proportional line with its origin at the top of the capitals."""
    from .generate_hud import CAP_TOP, CELL, COLUMNS, EM, ORIGIN, ROWS

    result = MeshData([], [])
    cursor = 0.
    for char in text:
        code = _glyph(char)
        if char != " ":
            u, v = (code % COLUMNS) / COLUMNS, (code // COLUMNS) / ROWS
            left, right = cursor - ORIGIN / EM, cursor + (CELL - ORIGIN) / EM
            top, bottom = CAP_TOP / EM, (CAP_TOP - CELL) / EM
            offset = len(result.vertices)
            for x, y, du, dv in ((left, top, 0, 0), (right, top, 1, 0),
                                 (right, bottom, 1, 1), (left, bottom, 0, 1)):
                result.vertices.append(Vertex(x=x, y=y, color=WHITE, u=u + du / COLUMNS, v=v + dv / ROWS))
            result.indices.extend(offset + i for i in (0, 1, 2, 0, 2, 3))
        cursor += advances[code] / 1000
    return result


class CustomUI(EngineUI):
    # TODO: Bind to custom Python engine API here when porting the 2D instruments.
    _INK = Color(.055, .067, .079)
    _WHITE = Color(.98, .97, .94)
    _SILVER = Color(.74, .78, .79)
    _MINT = Color(.68, .91, .72)
    _AMBER = Color(1., .76, .39)
    _PINK = Color(.99, .42, .58)
    _RADIUS = 36.
    _RANGE = 42.

    def __init__(self, scene: CustomScene, roads: Sequence[tuple[Vec3, Vec3]] = ()) -> None:
        self.scene = scene
        self.roads = tuple(roads)
        self.dirty = True
        self._hud_scale = 1.
        self._shapes: list[ScreenMesh | FilledRect] = []
        self._labels: dict[str, tuple[str, ScreenMesh]] = {}
        self._font = native_assets.load_png(scene.asset_dir / "hud-type.png")
        self._advances = tuple(json.loads((scene.asset_dir / "hud-type-metrics.json").read_text(encoding="utf-8")))
        quad = None  # Solid quads use the engine rectangle primitive.
        disc = _fan([(.5 * cos(i * pi / 40), .5 * sin(i * pi / 40)) for i in range(80)])
        diamond = _fan([(0, .5), (.5, 0), (0, -.5), (-.5, 0)])
        pointer = _fan([(0, .58), (.41, -.45), (0, -.25), (-.41, -.45)])
        star = _fan([(cos(pi / 2 + i * pi / 5) * (.5 if i % 2 == 0 else .23),
                      sin(pi / 2 + i * pi / 5) * (.5 if i % 2 == 0 else .23)) for i in range(10)])
        self._bezel = [self._shape(disc, color) for color in
                       (self._INK, Color(.56, .57, .56), Color(.20, .23, .24))]
        self._road_poses = [self._shape(quad, Color(.48, .49, .47)) for _ in roads]
        self._pools = {kind: [self._shape(shape, color) for _ in range(limit)] for kind, shape, color, limit in
                       (("ped", disc, self._MINT, 24), ("car", quad, self._WHITE, 24),
                        ("police", diamond, self._PINK, 12), ("target", diamond, self._AMBER, 3))}
        self._pointer_outline = self._shape(pointer, self._INK)
        self._pointer = self._shape(pointer, self._WHITE)
        self._bar_bg = self._shape(quad, self._INK)
        self._bar = self._shape(quad, self._MINT)
        self._low_bar = self._shape(quad, self._PINK)
        self._stars = [(self._shape(star, self._INK), self._shape(star, self._AMBER)) for _ in range(3)]
        self._reticle = [self._shape(quad, self._WHITE) for _ in range(4)]

    @property
    def objects(self) -> list[Drawable]:
        return [*self._shapes, *(value[1] for value in self._labels.values())]

    def _shape(self, mesh: MeshData | None, tint: Color) -> ScreenLayout:
        layout = ScreenLayout(anchor=Anchor.CENTER, reference_height=540, tint=tint, visible=False)
        self._shapes.append(FilledRect(layout=layout) if mesh is None else ScreenMesh(mesh, layout=layout))
        return layout

    def _place(self, pose: ScreenLayout, x: float, y: float, w: float, h: float,
               roll: float = 0.) -> None:
        pose.visible = w > 0 and h > 0
        if pose.visible:
            pose.inset_x, pose.inset_y = x * self._hud_scale, -y * self._hud_scale
            pose.width, pose.height = w * self._hud_scale, h * self._hud_scale
            pose.rotation_degrees = roll

    def _label(self, key: str, text: str, x: float, y: float, size: float, color: Color,
               *, align: float = 0., room: float = 0.) -> None:
        prior = self._labels.get(key)
        if not text:
            if prior is not None:
                del self._labels[key]
                self.dirty = True
            return
        if prior is None or prior[0] != text or prior[1].layout.tint != color:
            pose = ScreenLayout(anchor=Anchor.CENTER, reference_height=540, tint=color)
            obj = ScreenMesh(_lettering(text, self._advances), texture=self._font, layout=pose)
            self._labels[key] = (text, obj)
            self.dirty = True
        else:
            pose = prior[1].layout
        width = _line_width(text, self._advances)
        if room and width:
            size = min(size, room / width)
        self._place(pose, x - align * width * size, y, size, size)

    def _radar(self, x: float, y: float, p: Vec3, yaw: float, markers: Sequence[tuple[Vec3, str]]) -> None:
        radius, scale = self._RADIUS, self._RADIUS / self._RANGE
        for pose, diameter in zip(self._bezel, (2 * radius + 4, 2 * radius + 2, 2 * radius)):
            self._place(pose, x, y, diameter, diameter)
        for (start, end), pose in zip(self.roads, self._road_poses):
            ax, ay = (start.x - p.x) * scale, (start.z - p.z) * scale
            dx, dy = (end.x - start.x) * scale, (end.z - start.z) * scale
            a, b = dx * dx + dy * dy, ax * dx + ay * dy
            disc = b * b - a * (ax * ax + ay * ay - (radius - 1.6) ** 2)
            if a <= 0 or disc <= 0:
                pose.visible = False
                continue
            root = sqrt(disc)
            t0, t1 = max(0., (-b - root) / a), min(1., (-b + root) / a)
            self._place(pose, x + ax + dx * (t0 + t1) / 2, y + ay + dy * (t0 + t1) / 2,
                        hypot(dx, dy) * (t1 - t0), 2.5, degrees(atan2(dy, dx)))
        used = dict.fromkeys(self._pools, 0)
        for world, kind in markers:
            pool = self._pools.get(kind)
            if pool is None or used[kind] >= len(pool):
                continue
            dx, dz = (world.x - p.x) * scale, (world.z - p.z) * scale
            distance = hypot(dx, dz)
            if distance > radius - 3:
                if kind != "target":
                    continue
                edge = (radius - 3) / distance
                dx, dz = dx * edge, dz * edge
            pose = pool[used[kind]]
            used[kind] += 1
            size = 5.5 if kind == "target" else 4.5 if kind == "police" else 2.8
            self._place(pose, x + dx, y + dz, size, size)
        for kind, pool in self._pools.items():
            for pose in pool[used[kind]:]:
                pose.visible = False
        self._place(self._pointer_outline, x, y, 8.4, 9.6, -yaw)
        self._place(self._pointer, x, y, 6.2, 7.2, -yaw)
        self._label("north", "N", x, y + radius + 3, 8.5, self._WHITE, align=.5)

    def update(self, *, health: int, cash: int, weapon: str, wanted: int, position: Vec3,
               yaw: float, markers: Sequence[tuple[Vec3, str]], ammo: int = 0,
               status: str = "", prompt: str = "", aiming: bool = False) -> None:
        self._hud_scale = min(1., 540 * self.scene.aspect / 310)
        half_height = 270 / self._hud_scale
        half_width = half_height * self.scene.aspect
        left, right = -half_width + 17, half_width - 17
        top, bottom = half_height - 17, -half_height + 16
        self._radar(left + 38, bottom + 38, position, yaw, markers)
        self._label("city", "PORT CALDER", right, bottom + 19, 9.5, self._SILVER, align=1.)
        self._label("district", "South Quay", right, bottom + 9, 15., self._WHITE, align=1.)

        self._label("cash", f"${int(cash):,}", right, top, 22., self._MINT, align=1.)
        hp_text = f"{int(health)} HP"
        self._label("health", hp_text, right, top - 20, 12.5, self._WHITE, align=1.)
        hp = min(1., max(0., health / 100))
        bar_right = right - 5 - 12.5 * _line_width(hp_text, self._advances)
        self._place(self._bar_bg, bar_right - 21, top - 24.3, 43.4, 3.5)
        fill = self._low_bar if health <= 30 else self._bar
        (self._bar if health <= 30 else self._low_bar).visible = False
        self._place(fill, bar_right - 42 + 21 * hp, top - 24.3, 42 * hp, 2.)
        weapon_line = f"Pistol  ·  {int(ammo)}" if weapon.lower() == "pistol" else weapon.capitalize()
        self._label("weapon", weapon_line, right, top - 35, 14., self._WHITE, align=1.)
        for i, (shadow, star) in enumerate(self._stars):
            if i < wanted:
                x = right - 4 - i * 10
                self._place(shadow, x, top - 54, 10.2, 10.2)
                self._place(star, x, top - 54, 8., 8.)
            else:
                shadow.visible = star.visible = False

        for pose, (x, y, w, h) in zip(self._reticle, ((0, 5, 1.2, 3), (0, -5, 1.2, 3),
                                                      (-5, 0, 3, 1.2), (5, 0, 3, 1.2))):
            if aiming:
                self._place(pose, x, y, w, h)
            else:
                pose.visible = False

        # Lift the two contextual lines above both instruments on narrow displays.
        centered = status in ("OUT OF ACTION", "PAUSED")
        compact = half_width < 295
        prompt_top = -8. if centered else bottom + (92 if compact else 12)
        message_top = 24. if centered else prompt_top + 18
        available = 2 * half_width - (42 if centered or compact else 196)
        self._label("status", status, 0., message_top, 22. if centered else 15., self._AMBER, align=.5, room=available)
        first, separator, action = prompt.partition("  /  ")
        prompt_line = f"[{first}]  {action}" if separator else prompt.replace("   |   ", "   ·   ")
        self._label("prompt", prompt_line, 0., prompt_top, 14., self._WHITE, align=.5, room=available)
