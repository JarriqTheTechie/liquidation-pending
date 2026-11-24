"""Inspect collision shapes and queries as colored world-space line segments."""

from collections.abc import Iterable, Iterator
from itertools import pairwise
from dataclasses import dataclass
from math import isfinite

from .collision import Bounds, CollisionWorld, Hit, MeshCollider, MotionResult, Wall, _BoxFrame
from .geometry import Color, Position
from .navmesh import NavigationMesh
from .picking import FocusTracker
from .raycast import Ray


@dataclass(frozen=True, slots=True)
class DebugLine:
    start: Position
    end: Position
    color: Color


_OUTLINE = Color(0.1, 0.95, 0.9)
_REQUEST = Color(1, 0.67, 0.1)
_TRAVEL = Color(0.4, 1, 0.25)
_CONTACT = Color(1, 0.25, 0.45)


def _clip_edge(a: Position, b: Position, box: _BoxFrame) -> Iterator[Position]:
    # Clip against six face planes. Intersecting box edges locate the contact patch,
    # including edge-on-edge and partial face contacts.
    low, high = 0.0, 1.0
    direction = b - a
    for normal, radius in box.planes():
        offset, speed = (a - box.center).dot(normal), direction.dot(normal)
        radius += 1e-9
        if abs(speed) <= 1e-15:
            if abs(offset) > radius:
                return
            continue
        first, second = (-radius - offset) / speed, (radius - offset) / speed
        low, high = max(low, min(first, second)), min(high, max(first, second))
        if low > high:
            return
    yield a + direction.scaled(low)
    yield a + direction.scaled(high)


def _contact_point(hit: Hit, bounds: Bounds) -> Position:
    moving = _BoxFrame.from_collider(Wall(center=hit.position, bounds=bounds))
    if isinstance(hit.collider, MeshCollider):
        n = hit.normal
        radius = (abs(n.x)*bounds.width + abs(n.y)*bounds.height + abs(n.z)*bounds.depth) / 2
        return hit.position - n.scaled(radius)
    target = hit._shape_at_hit or _BoxFrame.from_collider(hit.collider)
    points = [p for source, other in ((moving, target), (target, moving))
              for a, b in source.edges() for p in _clip_edge(a, b, other)]
    if not points:
        return hit.position
    return sum(points, Position()).scaled(1 / len(points))


class CollisionDebug:
    """Live world outlines and query traces. Clear traces when starting a new inspection."""

    def __init__(self, world: CollisionWorld, *, enabled: bool = True, thickness: float = 0.025,
                 layers: int = -1) -> None:
        if not isfinite(thickness) or thickness <= 0:
            raise ValueError("Debug line thickness must be finite and positive")
        self.world = world
        self.enabled = enabled
        self.layers = layers
        self.thickness = thickness
        self._traces: list[DebugLine] = []
        self._focus: FocusTracker | None = None

    def inspect(self, tracker: FocusTracker | None) -> None:
        """Highlight this tracker's nearest hit and show its ownership and distance."""
        self._focus = tracker

    @property
    def inspection_text(self) -> str:
        if not self.enabled or self._focus is None:
            return ""
        hit = self._focus.hit
        if hit is None or hit.registration not in self.world:
            return "Pick: clear"
        target = type(hit.collider).__name__
        if hit.entity is not None:
            target = f"{ascii(hit.entity.name)} / {ascii(hit.part)} / {ascii(hit.collider_name)}"
        return f"Pick: {target}  {hit.distance:.2f} m"

    def clear(self) -> None:
        self._traces.clear()

    def path(self, points: Iterable[Position], *, color: Color = _TRAVEL) -> None:
        """Trace an ordered world-space path until the next clear."""
        self._traces.extend(DebugLine(start, end, color) for start, end in pairwise(points) if start != end)

    def navigation(self, mesh: NavigationMesh, *, origin: str | Position) -> None:
        """Trace the baked surface grid, coloring regions disconnected from origin red."""
        offset = Position(y=.025)
        for a, b, reachable in mesh.debug_edges(origin):
            self._traces.append(DebugLine(a+offset, b+offset, _OUTLINE if reachable else _CONTACT))

    def lines(self) -> Iterator[DebugLine]:
        if self.enabled:
            hit = self._focus.hit if self._focus is not None else None
            for member in self.world.registrations:
                selected = hit is not None and hit.registration is member
                if selected or member.layer & self.layers:
                    shape = member.collider if isinstance(member.collider, MeshCollider) else _BoxFrame.from_collider(member.collider)
                    for start, end in shape.edges():
                        yield DebugLine(start, end, _REQUEST if selected else _OUTLINE)
            yield from self._traces

    def _hit(self, point: Position, normal: Position) -> None:
        size = 3 * self.thickness
        for axis in (Position(x=size), Position(y=size), Position(z=size)):
            self._traces.append(DebugLine(point-axis, point+axis, _CONTACT))
        self._traces.append(DebugLine(point, point + normal.scaled(max(size*4, 0.5)), _CONTACT))

    def ray(self, ray: Ray, *, length: float, hit: Hit | None = None) -> None:
        if not isfinite(length) or length < 0:
            raise ValueError("Debug ray length must be finite and nonnegative")
        self._traces.append(DebugLine(ray.origin, ray.origin + ray.direction.scaled(length), _REQUEST))
        if hit:
            self._hit(hit.position, hit.normal)

    def sweep(self, bounds: Bounds, *, at: Position, displacement: Position, hit: Hit | None = None) -> None:
        self._traces.append(DebugLine(at, at + displacement, _REQUEST))
        end = hit.position if hit else at + displacement
        self._traces.append(DebugLine(at, end, _TRAVEL))
        for start, finish in _BoxFrame.from_collider(Wall(center=end, bounds=bounds)).edges():
            self._traces.append(DebugLine(start, finish, _TRAVEL))
        if hit:
            self._hit(_contact_point(hit, bounds), hit.normal)

    def motion(self, result: MotionResult) -> None:
        self._traces.append(DebugLine(result.start, result.start + result.displacement, _REQUEST))
        for a, b in zip(result.path, result.path[1:]):
            self._traces.append(DebugLine(a, b, _TRAVEL))
        for hit in result.contacts:
            self._hit(_contact_point(hit, result.bounds), hit.normal)
