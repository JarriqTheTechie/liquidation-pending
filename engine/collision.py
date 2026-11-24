"""Query static walls and moving box colliders through the engine's C library."""

from __future__ import annotations

import ctypes as c
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import cache
from itertools import chain
from math import cos, hypot, inf, isfinite, isnan, radians
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, cast
from weakref import WeakSet

from .geometry import MeshData, Position, Transform
from .native import COLLISION_LIBRARY

if TYPE_CHECKING:
    from .character import CharacterController
    from .picking import FocusTracker
    from .raycast import Ray


class _Box(c.Structure):
    _fields_ = [(name, c.c_double) for name in
                ("min_x", "min_y", "min_z", "max_x", "max_y", "max_z")]


@dataclass(frozen=True, slots=True, kw_only=True)
class Bounds:
    """Full width (X), height (Y), and depth (Z) around an object's center."""

    width: float
    height: float
    depth: float

    def __post_init__(self) -> None:
        if not all(isfinite(size) and size > 0 for size in (self.width, self.height, self.depth)):
            raise ValueError("Box dimensions must be finite and positive")

    def _at(self, center: Position) -> _Box:
        def limits(coordinate: float, size: float) -> tuple[float, float]:
            low, high = coordinate - size / 2, coordinate + size / 2
            if not (isfinite(low) and isfinite(high) and low < high):
                raise ValueError("Box limits must be distinct finite coordinates")
            return low, high

        min_x, max_x = limits(center.x, self.width)
        min_y, max_y = limits(center.y, self.height)
        min_z, max_z = limits(center.z, self.depth)
        return _Box(min_x, min_y, min_z, max_x, max_y, max_z)


def _check_surface(surface: str | None) -> None:
    if surface is not None and (not isinstance(surface, str) or not surface.strip()):
        raise ValueError("surface must be a nonempty string")


@dataclass(frozen=True, slots=True, kw_only=True)
class Wall:
    center: Position
    bounds: Bounds

    surface: str | None = None

    def __post_init__(self) -> None:
        _check_surface(self.surface)

    def _shape(self) -> _OrientedBox:
        return _OrientedBox(_vector(self.center), _WORLD_AXES, _half(self.bounds))


class _Vector(c.Structure):
    _fields_ = [(axis, c.c_double) for axis in ("x", "y", "z")]


class _OrientedBox(c.Structure):
    _fields_ = [("center", _Vector), ("axis", _Vector * 3), ("half", _Vector)]


class _Triangle(c.Structure):
    _fields_ = [(name, _Vector) for name in ("a", "b", "c")]


class _Contact(c.Structure):
    _fields_ = [("distance", c.c_double), ("normal", _Vector)]


def _vector(p: Position) -> _Vector:
    if not all(isfinite(n) for n in (p.x, p.y, p.z)):
        raise ValueError("Expected finite world coordinates")
    return _Vector(p.x, p.y, p.z)


def _half(bounds: Bounds) -> _Vector:
    return _Vector(bounds.width/2, bounds.height/2, bounds.depth/2)


_WORLD_AXES = (_Vector * 3)(_Vector(1,0,0), _Vector(0,1,0), _Vector(0,0,1))
type _CastQuery = Callable[[_Vector, _Vector, _Vector, float, _OrientedBox, _Contact], int]
type _OverlapQuery = Callable[[_Box, c.Array[_Box], int], int]


type _TriangleQuery = Callable[[_Vector, _Vector, _Vector, float, _Triangle, _Contact], int]


class _Queries(NamedTuple):
    walls: _OverlapQuery
    cast_box: _CastQuery
    triangle: _TriangleQuery


def _check_abi(library: c.CDLL) -> None:
    version = library.lp_abi_version
    version.argtypes = ()
    version.restype = c.c_uint32
    actual = version()
    if actual != 3:
        raise ValueError(f"expected collision ABI 3, received {actual}")
    layout = library.lp_abi_layout
    layout.argtypes = (c.c_uint32,)
    layout.restype = c.c_size_t
    index = 0
    for structure in (_Box, _Vector, _OrientedBox, _Contact, _Triangle):
        for field, expected in [("size", c.sizeof(structure)), *(
            (name, getattr(structure, name).offset) for name, *_ in structure._fields_
        )]:
            if layout(index) != expected:
                raise ValueError(f"incompatible layout for {structure.__name__}.{field}")
            index += 1


@cache
def _load_queries(path: Path) -> _Queries:
    try:
        library = c.CDLL(path)
        _check_abi(library)
        walls = library.lp_overlaps_any
        query = library.lp_cast_box
        triangle = library.lp_cast_triangle
    except (OSError, AttributeError, ValueError) as error:
        raise RuntimeError(f"Cannot load collision library {path}. Run python -m engine.native.build. {error}") from error
    walls.argtypes = (c.POINTER(_Box), c.POINTER(_Box), c.c_size_t)
    walls.restype = c.c_int32
    query.argtypes = (c.POINTER(_Vector), c.POINTER(_Vector), c.POINTER(_Vector), c.c_double,
                      c.POINTER(_OrientedBox), c.POINTER(_Contact))
    query.restype = c.c_int32
    triangle.argtypes = (*query.argtypes[:4], c.POINTER(_Triangle), c.POINTER(_Contact))
    triangle.restype = c.c_int32
    return _Queries(cast(_OverlapQuery, walls), cast(_CastQuery, query), cast(_TriangleQuery, triangle))


@dataclass(frozen=True, slots=True, kw_only=True)
class BoxCollider:
    """A box whose center is in local coordinates of a movable transform."""

    bounds: Bounds
    transform: Transform
    center: Position = Position()

    surface: str | None = None

    def __post_init__(self) -> None:
        _check_surface(self.surface)

    def _shape(self) -> _OrientedBox:
        m = self.transform.matrix()
        sizes = [hypot(*m[k:k+3]) for k in (0, 4, 8)]
        axes = (_Vector * 3)(*(_Vector(m[k]/s, m[k+1]/s, m[k+2]/s) for k, s in zip((0, 4, 8), sizes)))
        half = _Vector(self.bounds.width*sizes[0]/2, self.bounds.height*sizes[1]/2, self.bounds.depth*sizes[2]/2)
        return _OrientedBox(_vector(self.transform.to_world(self.center)), axes, half)

    def overlaps(self, bounds: Bounds, *, at: Position) -> bool:
        query = _load_queries(COLLISION_LIBRARY).cast_box
        return bool(query(_vector(at), _half(bounds), _Vector(), 0, self._shape(), _Contact()))

    def distance_to(self, point: Position) -> float:
        return _BoxFrame.from_collider(self).distance_to(point)


@dataclass(frozen=True, slots=True)
class _Branch:
    bounds: tuple[tuple[float, float], ...]
    children: tuple[_Branch, ...]
    triangles: tuple[int, ...]

    def intersects(self, origin: _Vector, half: _Vector, direction: _Vector, limit: float) -> bool:
        entry = 0.0
        for axis, (low, high) in zip(("x", "y", "z"), self.bounds):
            center, extent, speed = (float(getattr(v, axis)) for v in (origin, half, direction))
            low, high = low - extent - center, high + extent - center
            if speed == 0:
                if low > 0 or high < 0:
                    return False
            else:
                first, last = low / speed, high / speed
                entry, limit = max(entry, min(first, last)), min(limit, max(first, last))
                if entry > limit:
                    return False
        return True


class MeshCollider:
    """Two-sided static triangle surfaces in world coordinates, indexed by a bounds tree."""

    def __init__(self, mesh: MeshData, *, transform: Transform | None = None, surface: str | None = None) -> None:
        _check_surface(surface)
        self.surface = surface
        pose = transform or Transform()
        points = [pose.to_world(Position(x=v.x, y=v.y, z=v.z)) for v in mesh.vertices]
        vectors = [_vector(p) for p in points]
        if not mesh.indices or len(mesh.indices) % 3:
            raise ValueError("Mesh collision requires indexed triangles")
        if any(type(i) is not int or not 0 <= i < len(points) for i in mesh.indices):
            raise ValueError("Invalid collision mesh vertex index")
        self._faces: list[tuple[Position, Position, Position]] = []
        self._native: list[_Triangle] = []
        for start in range(0, len(mesh.indices), 3):
            i, j, k = mesh.indices[start:start+3]
            a, b, d = points[i], points[j], points[k]
            if (b-a).cross(d-a).length() == 0:
                continue
            self._faces.append((a, b, d))
            self._native.append(_Triangle(vectors[i], vectors[j], vectors[k]))
        if not self._faces:
            raise ValueError("Collision mesh has no nondegenerate triangles")
        self._root = self._build(list(range(len(self._faces))))

    def _build(self, indices: list[int]) -> _Branch:
        bounds = []
        for axis in ("x", "y", "z"):
            values = [float(getattr(p, axis)) for i in indices for p in self._faces[i]]
            bounds.append((min(values), max(values)))
        if len(indices) <= 8:
            return _Branch(tuple(bounds), (), tuple(indices))
        longest = max(range(3), key=lambda i: bounds[i][1] - bounds[i][0])
        axis = ("x", "y", "z")[longest]
        indices.sort(key=lambda i: sum(float(getattr(p, axis)) for p in self._faces[i]))
        middle = len(indices) // 2
        return _Branch(tuple(bounds), (self._build(indices[:middle]), self._build(indices[middle:])), ())

    def edges(self) -> Iterable[tuple[Position, Position]]:
        for a, b, d in self._faces:
            yield a, b
            yield b, d
            yield d, a

    def _cast(self, query: _TriangleQuery, origin: _Vector, half: _Vector, direction: _Vector,
              limit: float) -> _Contact | None:
        best = None
        index = len(self._faces)
        pending = [self._root]
        while pending:
            branch = pending.pop()
            if not branch.intersects(origin, half, direction, limit):
                continue
            pending.extend(branch.children)
            for i in branch.triangles:
                contact = _Contact()
                if query(origin, half, direction, limit, self._native[i], contact):
                    if best is None or contact.distance < limit or i < index:
                        best, limit, index = contact, contact.distance, i
        return best


type Solid = Wall | BoxCollider | MeshCollider


@dataclass(frozen=True, slots=True)
class _BoxFrame:
    center: Position
    sides: tuple[Position, Position, Position]  # Center to face along each edge direction.

    @classmethod
    def from_collider(cls, obj: Wall | BoxCollider) -> "_BoxFrame":
        if isinstance(obj, Wall):
            half = _half(obj.bounds)
            return cls(obj.center, (Position(x=half.x), Position(y=half.y), Position(z=half.z)))
        return cls.from_shape(obj._shape())

    @classmethod
    def from_shape(cls, shape: _OrientedBox) -> "_BoxFrame":
        def side(i: int, half_size: float) -> Position:
            axis = shape.axis[i]
            return Position(x=axis.x, y=axis.y, z=axis.z).scaled(half_size)
        return cls(Position(x=shape.center.x, y=shape.center.y, z=shape.center.z),
                   (side(0, shape.half.x), side(1, shape.half.y), side(2, shape.half.z)))

    def edges(self) -> Iterable[tuple[Position, Position]]:
        for i, side in enumerate(self.sides):
            for a in (-1, 1):
                for b in (-1, 1):
                    mid = self.center + self.sides[(i+1)%3].scaled(a) + self.sides[(i+2)%3].scaled(b)
                    yield mid - side, mid + side

    def planes(self) -> Iterable[tuple[Position, float]]:
        """Unit face normals and projected half extents."""
        for i, side in enumerate(self.sides):
            normal = self.sides[(i+1)%3].cross(self.sides[(i+2)%3])
            normal = normal.scaled(1 / normal.length())
            yield normal, abs(side.dot(normal))

    def distance_to(self, point: Position) -> float:
        offset = point - self.center
        planes = tuple(self.planes())
        if all(abs(offset.dot(n)) <= half for n, half in planes):
            return 0
        best = inf
        for n, half in planes:
            signed = offset.dot(n)
            gap = abs(signed) - half
            if gap > 0:
                projected = offset - n.scaled(gap if signed > 0 else -gap)
                if all(abs(projected.dot(axis)) <= h + 1e-12 for axis, h in planes):
                    best = min(best, gap)
        for a, b in self.edges():
            edge = b - a
            along = max(0.0, min(1.0, (point-a).dot(edge) / edge.dot(edge)))
            best = min(best, (point - (a + edge.scaled(along))).length())
        return best


@dataclass(frozen=True, slots=True)
class Hit:
    """Position of the ray origin or moving box center at first contact, in meters."""
    collider: Solid
    distance: float
    position: Position
    normal: Position
    _shape_at_hit: _BoxFrame | None = field(default=None, repr=False, compare=False)
    _registration: ColliderRegistration | None = field(default=None, repr=False, compare=False)


    @property
    def surface(self) -> str | None:
        return self.collider.surface


class ColliderRegistration:
    __slots__ = ("_collider", "_layer", "_dynamic", "_live", "_trackers", "__weakref__")

    def __init__(self, collider: Solid, layer: int, *, dynamic: bool = False) -> None:
        if type(layer) is not int or layer <= 0:
            raise ValueError("layer must be a positive integer bit mask")
        self._collider, self._layer, self._dynamic = collider, layer, dynamic
        self._live = True
        self._trackers: WeakSet[FocusTracker] = WeakSet()

    @property
    def collider(self) -> Solid:
        return self._collider

    @property
    def dynamic(self) -> bool:
        """Runtime motion managed outside the static level. Omitted from saved collision."""
        return self._dynamic

    @property
    def layer(self) -> int:
        return self._layer


@dataclass(frozen=True, slots=True)
class TriggerEvent:
    """The character's box center at the crossing, in world coordinates."""
    character: CharacterController
    trigger: TriggerVolume
    position: Position


class TriggerVolume(ColliderRegistration):
    __slots__ = ("_name", "on_enter", "on_exit")

    def __init__(self, name: str, collider: Wall | BoxCollider, layer: int,
                 on_enter: Callable[[TriggerEvent], None] | None,
                 on_exit: Callable[[TriggerEvent], None] | None) -> None:
        super().__init__(collider, layer)
        if not name.strip():
            raise ValueError("trigger name must contain text")
        self._name, self.on_enter, self.on_exit = name, on_enter, on_exit

    @property
    def collider(self) -> Wall | BoxCollider:
        return cast(Wall | BoxCollider, self._collider)

    @property
    def name(self) -> str:
        return self._name


class _Layer:
    """Keep static native buffers together while sampling movable transforms at query time."""

    def __init__(self, members: Iterable[ColliderRegistration]) -> None:
        self.walls: list[tuple[ColliderRegistration, _OrientedBox]] = []
        boxes: list[_Box] = []
        self.meshes: list[tuple[ColliderRegistration, MeshCollider]] = []
        self.moving: list[tuple[ColliderRegistration, BoxCollider]] = []
        for member in members:
            if isinstance(member, TriggerVolume):
                continue
            if isinstance(member.collider, Wall):
                self.walls.append((member, member.collider._shape()))
                boxes.append(member.collider.bounds._at(member.collider.center))
            elif isinstance(member.collider, MeshCollider):
                self.meshes.append((member, member.collider))
            else:
                self.moving.append((member, member.collider))
        self.boxes = (_Box * len(boxes))(*boxes)


@dataclass(frozen=True, slots=True)
class MotionResult:
    bounds: Bounds
    start: Position
    displacement: Position
    position: Position
    contacts: tuple[Hit, ...]
    path: tuple[Position, ...]


def _slide(vector: Position, normals: list[Position]) -> Position:
    # The closest permitted direction lies on a face, a two-plane crease, or the origin.
    choices = [Position(), vector]
    for i, normal in enumerate(normals):
        choices.append(vector - normal.scaled(vector.dot(normal)))
        for other in normals[:i]:
            crease = other.cross(normal)
            squared = crease.dot(crease)
            if squared > 1e-20:
                choices.append(crease.scaled(vector.dot(crease) / squared))
    tolerance = 1e-12 * vector.length()
    allowed = (v for v in choices if all(v.dot(n) >= -tolerance for n in normals))
    return min(allowed, key=lambda candidate: (candidate - vector).length())


def _walkable_normal_y(degrees: float) -> float:
    if not 0 <= degrees < 90:
        raise ValueError("max_slope_degrees must be between 0 (inclusive) and 90 (exclusive)")
    return cos(radians(degrees))


class CollisionWorld:
    def __init__(self, walls: Iterable[Wall] = (), *, colliders: Iterable[BoxCollider] = ()) -> None:
        self._queries = _load_queries(COLLISION_LIBRARY)
        self._members = {ColliderRegistration(obj, 1): None for obj in chain[Wall | BoxCollider](walls, colliders)}
        self._triggers: dict[str, TriggerVolume] = {}
        self._layers = {1: _Layer(self._members)}

    @property
    def registrations(self) -> tuple[ColliderRegistration, ...]:
        return tuple(self._members)

    def __contains__(self, member: object) -> bool:
        return isinstance(member, ColliderRegistration) and member in self._members

    def _restore_registration_order(self, explicit: Iterable[ColliderRegistration]) -> None:
        # Restore saved order for both registration queries and native casts within each layer.
        ordered = dict.fromkeys(explicit)
        ordered.update(self._members)
        self._members = ordered
        self._triggers = {member.name: member for member in ordered if isinstance(member, TriggerVolume)}
        solids: dict[int, list[ColliderRegistration]] = {}
        for member in ordered:
            if not isinstance(member, TriggerVolume):
                solids.setdefault(member.layer, []).append(member)
        self._layers = {layer: _Layer(members) for layer, members in solids.items()}

    def register_mesh(self, mesh: MeshData, *, transform: Transform | None = None, layer: int = 1,
                      surface: str | None = None) -> ColliderRegistration:
        return self.register(MeshCollider(mesh, transform=transform, surface=surface), layer=layer)

    def register(self, collider: Solid, *, layer: int = 1, dynamic: bool = False) -> ColliderRegistration:
        """Register on one or more layer bits and return a world-specific removal handle."""
        member = ColliderRegistration(collider, layer, dynamic=dynamic)
        group = _Layer(m for m in (*self._members, member) if m.layer == layer)
        self._members[member] = None
        self._layers[layer] = group
        return member

    def _replace_mesh(self, member: ColliderRegistration, mesh: MeshCollider) -> None:
        member._collider = mesh
        self._layers[member.layer] = _Layer(m for m in self._members if m.layer == member.layer)

    def contains(self, collider: Solid, *, layers: int = -1) -> bool:
        return any(member.collider is collider and member.layer & layers for member in self._members
                   if not isinstance(member, TriggerVolume))

    def remove(self, member: ColliderRegistration) -> None:
        del self._members[member]
        member._live = False
        if isinstance(member, TriggerVolume):
            del self._triggers[member.name]
            return
        remaining = [m for m in self._members if m.layer == member.layer and not isinstance(m, TriggerVolume)]
        if remaining:
            self._layers[member.layer] = _Layer(remaining)
        else:
            del self._layers[member.layer]
        for tracker in list(member._trackers):
            if tracker.hit is not None and tracker.hit.registration is member:
                tracker.update(None)

    def add_trigger(self, name: str, collider: Wall | BoxCollider, *, layer: int = 1,
                    on_enter: Callable[[TriggerEvent], None] | None = None,
                    on_exit: Callable[[TriggerEvent], None] | None = None) -> TriggerVolume:
        """Add a named box that observes characters without blocking movement."""
        if name in self._triggers:
            raise ValueError(f"duplicate trigger {name!r}")
        trigger = TriggerVolume(name, collider, layer, on_enter, on_exit)
        self._members[trigger] = None
        self._triggers[name] = trigger
        return trigger

    def trigger(self, name: str) -> TriggerVolume:
        return self._triggers[name]

    def overlap_all(self, bounds: Bounds, *, at: Position, layers: int = -1,
                    include_triggers: bool = True) -> tuple[ColliderRegistration, ...]:
        """All strictly overlapping registrations in insertion order. Touching faces are clear."""
        bounds._at(at)
        origin, half = _vector(at), _half(bounds)
        return tuple(member for member in self._members if member.layer & layers
                     and (include_triggers or not isinstance(member, TriggerVolume))
                     and (member.collider._cast(self._queries.triangle, origin, half, _Vector(), 0) is not None
                          if isinstance(member.collider, MeshCollider) else
                          self._queries.cast_box(origin, half, _Vector(), 0, member.collider._shape(), _Contact())))

    def _visit_triggers(self, character: CharacterController, bounds: Bounds, path: list[Position],
                        layers: int, inside: set[TriggerVolume]) -> None:
        if not self._triggers:
            inside.clear()
            return
        shapes = {t: t.collider._shape() for t in self._triggers.values() if t.layer & layers}
        inside.intersection_update(shapes)
        half, cast_box = _half(bounds), self._queries.cast_box
        events: list[tuple[TriggerVolume, bool, Position]] = []
        for trigger, shape in shapes.items():
            occupied = bool(cast_box(_vector(path[0]), half, _Vector(), 0, shape, _Contact()))
            if occupied != (trigger in inside):
                events.append((trigger, occupied, path[0]))
                if occupied:
                    inside.add(trigger)
                else:
                    inside.remove(trigger)
        for start, end in zip(path, path[1:]):
            delta = end - start
            distance = delta.length()
            direction = delta.scaled(1 / distance)
            forward, reverse = _vector(direction), _vector(direction.scaled(-1))
            origin, destination = _vector(start), _vector(end)
            crossings: list[tuple[float, TriggerVolume, bool]] = []
            for trigger, shape in shapes.items():
                entry, leave = _Contact(), _Contact()
                if not cast_box(origin, half, forward, distance, shape, entry):
                    continue
                if not cast_box(destination, half, reverse, distance, shape, leave):
                    continue
                exit_distance = distance - leave.distance
                if entry.distance >= exit_distance:
                    continue
                if trigger not in inside:
                    crossings.append((entry.distance, trigger, True))
                    inside.add(trigger)
                if not cast_box(destination, half, _Vector(), 0, shape, _Contact()):
                    crossings.append((exit_distance, trigger, False))
                    inside.discard(trigger)
            for traveled, trigger, entering in sorted(crossings, key=lambda item: item[0]):
                events.append((trigger, entering, start + direction.scaled(traveled)))
        for trigger, entering, point in events:
            callback = trigger.on_enter if entering else trigger.on_exit
            if callback and self._triggers.get(trigger.name) is trigger:
                callback(TriggerEvent(character, trigger, point))

    def would_collide(self, bounds: Bounds, *, at: Position, layers: int = -1) -> bool:
        """Test the selected layers, sampling each moving collider's current pose."""
        player = bounds._at(at)
        for mask, group in self._layers.items():
            if mask & layers:
                result = self._queries.walls(player, group.boxes, len(group.boxes))
                if result < 0:
                    raise RuntimeError("Native collision query rejected its box buffer")
                if any(mesh._cast(self._queries.triangle, _vector(at), _half(bounds), _Vector(), 0) is not None
                       for _, mesh in group.meshes):
                    return True
                if result or any(c.overlaps(bounds, at=at) for _, c in group.moving):
                    return True
        return False

    def raycast(self, ray: Ray, *, max_distance: float = inf, layers: int = -1) -> Hit | None:
        """Return the closest wall or live box collider touched by a ray."""
        if max_distance < 0 or isnan(max_distance):
            raise ValueError("max_distance must be nonnegative")
        return self._cast(ray.origin, _Vector(), ray.direction, max_distance, layers)

    def sweep(self, bounds: Bounds, *, at: Position, displacement: Position, layers: int = -1,
              exclude: Solid | None = None, exclude_registrations: frozenset[ColliderRegistration] = frozenset()) -> Hit | None:
        """Sweep an axis-aligned box along a displacement. A clear path returns None."""
        length = hypot(displacement.x, displacement.y, displacement.z)
        if not isfinite(length):
            raise ValueError("Sweep distance must be finite")
        unit = Position()
        if length:
            unit = Position(x=displacement.x / length, y=displacement.y / length, z=displacement.z / length)
        return self._cast(at, _half(bounds), unit, length, layers, exclude, exclude_registrations)

    def move_and_slide(self, bounds: Bounds, *, at: Position, displacement: Position,
                       layers: int = -1, max_slides: int = 6, exclude: Solid | None = None,
                       max_slope_degrees: float | None = None) -> MotionResult:
        """Sweep a world-aligned box, returning its reachable center and ordered contacts."""
        if type(max_slides) is not int or max_slides < 1:
            raise ValueError("max_slides must be a positive integer")
        min_floor_y = _walkable_normal_y(max_slope_degrees) if max_slope_degrees is not None else 0.0
        bounds._at(at)
        remaining = displacement
        point = at
        path = [at]
        contacts: list[Hit] = []
        normals: list[Position] = []
        for _ in range(max_slides):
            length = remaining.length()
            if length == 0:
                break
            hit = self.sweep(bounds, at=point, displacement=remaining, layers=layers, exclude=exclude)
            if hit is None:
                point = point + remaining
                path.append(point)
                break
            contacts.append(hit)
            if hit.normal == Position():  # Already inside a solid.
                break
            # Stay just outside contact so a tangent sweep starts on the clear side.
            travel = max(0.0, hit.distance - 1e-8)
            advance = remaining.scaled(travel / length)
            point = point + advance
            path.append(point)
            normals.append(hit.normal)
            if 0 < hit.normal.y < min_floor_y - 1e-12:
                # Also block horizontal travel into the slope. Walking cannot generate lift here.
                horizontal = Position(x=hit.normal.x, z=hit.normal.z)
                normals.append(horizontal.scaled(1 / horizontal.length()))
            remaining = _slide(remaining - advance, normals)
        return MotionResult(bounds, at, displacement, point, tuple(contacts), tuple(path))

    def _cast(self, at: Position, half: _Vector, direction: Position, limit: float, layers: int,
              exclude: Solid | None = None, exclude_registrations: frozenset[ColliderRegistration] = frozenset()) -> Hit | None:
        origin, velocity = _vector(at), _vector(direction)
        result: Hit | None = None

        def consider(member: ColliderRegistration, shape: _OrientedBox) -> None:
            nonlocal result, limit
            hit = _Contact()
            if not self._queries.cast_box(origin, half, velocity, limit, shape, hit):
                return
            distance = hit.distance
            if result is None or distance < limit:
                limit = distance
                point = Position(x=at.x + distance * direction.x, y=at.y + distance * direction.y,
                                 z=at.z + distance * direction.z)
                normal = Position(x=hit.normal.x, y=hit.normal.y, z=hit.normal.z)
                result = Hit(member.collider, distance, point, normal, _BoxFrame.from_shape(shape), member)

        for mask, group in self._layers.items():
            if mask & layers:
                for member, shape in group.walls:
                    if member.collider is not exclude and member not in exclude_registrations:
                        consider(member, shape)
                for member, collider in group.moving:
                    if collider is not exclude and member not in exclude_registrations:
                        consider(member, collider._shape())
                for member, mesh in group.meshes:
                    if mesh is exclude or member in exclude_registrations:
                        continue
                    contact = mesh._cast(self._queries.triangle, origin, half, velocity, limit)
                    if contact is not None and (result is None or contact.distance < limit):
                        limit = contact.distance
                        n = contact.normal
                        result = Hit(mesh, limit, at + direction.scaled(limit), Position(x=n.x, y=n.y, z=n.z),
                                     _registration=member)
        return result
