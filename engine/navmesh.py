"""Bake a layered grid of walkable triangles from a snapshot of solid scene collision."""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from math import floor, isfinite

from .collision import Bounds, BoxCollider, CollisionWorld, MeshCollider, Solid, TriggerVolume, Wall, _BoxFrame, _walkable_normal_y
from .geometry import Position, Transform
from .navigation import NavigationPath, WaypointGraph, _finite, _positive


_EPS = 1e-6
type Triangle = tuple[Position, Position, Position]
type Cell = tuple[int, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class NavigationProfile:
    name: str
    bounds: Bounds
    max_slope_degrees: float = 45.
    max_step_height: float = 0.

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("A character profile requires a name")
        _walkable_normal_y(self.max_slope_degrees)
        if not isfinite(self.max_step_height) or self.max_step_height < 0:
            raise ValueError("max_step_height must be finite and nonnegative")


@dataclass(frozen=True, slots=True)
class _Face:
    vertices: Triangle
    normal: Position

    def height(self, x: float, z: float) -> float | None:
        a, b, c = self.vertices
        # Project the convex triangle onto XZ. Either winding is accepted.
        sides = [(q.x-p.x)*(z-p.z) - (q.z-p.z)*(x-p.x) for p, q in ((a,b), (b,c), (c,a))]
        if min(sides) < -1e-10 and max(sides) > 1e-10:
            return None
        return a.y - ((x-a.x)*self.normal.x + (z-a.z)*self.normal.z) / self.normal.y


def _faces(solid: Solid) -> Iterator[Triangle]:
    if isinstance(solid, MeshCollider):
        yield from solid._faces
        return
    frame = _BoxFrame.from_collider(solid)
    for i, side in enumerate(frame.sides):
        u, v = frame.sides[(i+1)%3], frame.sides[(i+2)%3]
        # Only the exterior upward-facing side of a solid box can support a character.
        normal = u.cross(v)
        if normal.y == 0:
            continue
        mid = frame.center + side.scaled(1 if normal.y * normal.dot(side) > 0 else -1)
        a, b, c, d = mid-u-v, mid+u-v, mid+u+v, mid-u+v
        yield a, b, c
        yield a, c, d


@dataclass(frozen=True, slots=True)
class _Sample:
    ground: Position  # Pickable point on the surface.
    feet: Position    # Bottom of the supported upright character, including the ramp footprint.
    normal: Position


@dataclass(slots=True)
class _Link:
    center: Position
    bounds: Bounds
    edges: set[tuple[str, str]]
    enabled: bool


class NavigationMesh:
    """Static collision snapshot. Cell size controls the smallest resolvable surface features."""

    def __init__(self, world: CollisionWorld, profile: NavigationProfile, *,
                 markers: Mapping[str, Transform | Position] | None = None,
                 cell_size: float = .5, layers: int = -1) -> None:
        self.cell_size = _positive(cell_size, "cell_size")
        self.profile = profile
        self._markers = markers if markers is not None else {}
        self._world = CollisionWorld()
        self._faces: dict[Cell, list[_Face]] = defaultdict(list)
        self._samples: dict[str, _Sample] = {}
        self._cells: dict[Cell, list[str]] = defaultdict(list)
        self._links: dict[str, _Link] = {}
        self._minimum_floor_y = _walkable_normal_y(profile.max_slope_degrees)
        for member in world.registrations:
            if member.dynamic or isinstance(member, TriggerVolume) or not member.layer & layers:
                continue
            solid = member.collider
            if isinstance(solid, BoxCollider):
                matrix = solid.transform.matrix()
                if not any(matrix[i] for i in (1, 2, 4, 6, 8, 9)):
                    size = solid.bounds
                    solid = Wall(center=solid.transform.to_world(solid.center),
                                 bounds=Bounds(width=size.width*abs(matrix[0]), height=size.height*abs(matrix[5]),
                                               depth=size.depth*abs(matrix[10])))
                else:
                    pose = Transform()
                    pose._set_local_matrix(matrix)
                    solid = BoxCollider(bounds=solid.bounds, center=solid.center, transform=pose)
            self._world.register(solid)
            for triangle in _faces(solid):
                first, second, third = triangle
                n = (second-first).cross(third-first)
                normal = n.scaled((1 if n.y >= 0 else -1) / n.length())
                if normal.y < self._minimum_floor_y - 1e-12 or normal.y <= 0:
                    continue
                face = _Face(triangle, normal)
                xmin, xmax = min(p.x for p in triangle), max(p.x for p in triangle)
                zmin, zmax = min(p.z for p in triangle), max(p.z for p in triangle)
                for i in range(floor(xmin/cell_size), floor(xmax/cell_size) + 1):
                    for j in range(floor(zmin/cell_size), floor(zmax/cell_size) + 1):
                        self._faces[i, j].append(face)

        for i, j in sorted(self._faces):
            for sample in self._column(i*cell_size, j*cell_size):
                name = f"{i},{j},{len(self._cells[i,j])}"
                self._samples[name] = sample
                self._cells[i,j].append(name)
        self._graph = WaypointGraph({n: s.feet for n, s in self._samples.items()})
        for (i, j), names in self._cells.items():
            for di, dj in ((1,0), (0,1), (1,1), (1,-1)):
                for a in names:
                    for b in self._cells.get((i+di, j+dj), ()):
                        if self._connected(self._samples[a], self._samples[b]):
                            self._graph.connect(a, b)
        self._graph._sync()

    def _column(self, x: float, z: float) -> Iterator[_Sample]:
        size, profile = self.cell_size, self.profile
        bounds = profile.bounds
        seen: set[float] = set()
        for face in self._faces.get((floor(x/size), floor(z/size)), ()):
            y = face.height(x,z)
            if y is None or round(y, 8) in seen:
                continue
            n = face.normal
            offset = (abs(n.x)*bounds.width + abs(n.z)*bounds.depth) / (2*n.y)
            ground = Position(x=x, y=y, z=z)
            for lift in (offset, offset + profile.max_step_height):
                origin = ground + Position(y=bounds.height/2 + lift + _EPS)
                hit = self._world.sweep(bounds, at=origin, displacement=Position(y=-lift-2*_EPS))
                if hit is not None and hit.normal.y >= self._minimum_floor_y - 1e-12:
                    seen.add(round(y, 8))
                    yield _Sample(ground, hit.position - Position(y=bounds.height/2), n)
                    break

    def _sweep_clear(self, start: Position, end: Position) -> bool:
        travel = end - start
        hit = self._world.sweep(self.profile.bounds, at=start, displacement=travel)
        return hit is None or (hit.normal != Position() and hit.distance >= travel.length() - 1e-10)

    def _clear(self, a: _Sample, b: _Sample) -> bool:
        delta = b.ground - a.ground
        gradient = max(abs(n.x*delta.x + n.z*delta.z)/n.y for n in (a.normal, b.normal))
        if abs(delta.y) > self.profile.max_step_height + gradient + _EPS:
            return False
        bounds = self.profile.bounds
        offset = Position(y=bounds.height/2 + _EPS)
        low, high = sorted((a.feet + offset, b.feet + offset), key=lambda p: p.y)
        if self._sweep_clear(low, high):
            return True
        raised = Position(x=low.x, y=high.y, z=low.z)
        return (high.y > low.y and self._sweep_clear(low, raised)
                and self._sweep_clear(raised, high))

    def _connected(self, a: _Sample, b: _Sample) -> bool:
        mid = (a.ground + b.ground).scaled(.5)
        return any(self._clear(a, m) and self._clear(m, b) for m in self._column(mid.x, mid.z))

    def _point(self, value: str | Position) -> Position:
        if isinstance(value, str):
            marker = self._markers[value]
            return _finite(marker.to_world(Position()) if isinstance(marker, Transform) else marker)
        return _finite(value)

    def _crosses(self, a: Position, b: Position, center: Position, bounds: Bounds) -> bool:
        # Clip a segment of foot positions against the gate expanded by the upright body.
        body = self.profile.bounds
        low, high = 0., 1.
        for origin, delta, mid, radius in (
                (a.x,b.x-a.x,center.x,(bounds.width+body.width)/2),
                (a.y,b.y-a.y,center.y-body.height/2,(bounds.height+body.height)/2),
                (a.z,b.z-a.z,center.z,(bounds.depth+body.depth)/2)):
            if delta == 0:
                if abs(origin-mid) > radius:
                    return False
            else:
                t, u = (mid-radius-origin)/delta, (mid+radius-origin)/delta
                low, high = max(low,min(t,u)), min(high,max(t,u))
                if low > high:
                    return False
        return True

    def add_link(self, name: str, *, center: Position, bounds: Bounds, enabled: bool = True) -> None:
        """Name all traversals crossing a doorway volume. Overlapping closed gates accumulate."""
        if not name.strip() or name in self._links:
            raise ValueError(f"Empty or duplicate navigation link {name!r}")
        if type(enabled) is not bool:
            raise ValueError("enabled must be a boolean")
        _finite(center)
        edges = {(a,b) for a, neighbors in self._graph._neighbors.items() for b in neighbors if a < b and
                 self._crosses(self._samples[a].feet, self._samples[b].feet, center, bounds)}
        self._links[name] = _Link(center, bounds, edges, True)
        self.set_link_enabled(name, enabled)

    def set_link_enabled(self, name: str, enabled: bool) -> None:
        if type(enabled) is not bool:
            raise ValueError("enabled must be a boolean")
        link = self._links[name]
        if link.enabled == enabled:
            return
        link.enabled = enabled
        closed = {edge for gate in self._links.values() if not gate.enabled for edge in gate.edges}
        for edge in link.edges:
            self._graph.set_enabled(*edge, edge not in closed)
        self._graph._revision += 1  # Also invalidate endpoint traversals inside a gate without grid edges.

    def _locate(self, point: Position) -> tuple[str, _Sample] | None:
        samples = sorted(self._column(point.x, point.z),
                         key=lambda s: min(abs(s.feet.y-point.y), abs(s.ground.y-point.y)))
        for sample in samples:
            if min(abs(sample.feet.y-point.y), abs(sample.ground.y-point.y)) > max(.02, self.profile.max_step_height):
                continue
            i, j = floor(point.x/self.cell_size), floor(point.z/self.cell_size)
            candidates = [name for x in (i,i+1) for z in (j,j+1) for name in self._cells.get((x,z), ())]
            for name in sorted(candidates, key=lambda n: (self._samples[n].feet-sample.feet).length()):
                target = self._samples[name]
                if (self._connected(sample, target) and
                        all(g.enabled or not self._crosses(sample.feet, target.feet, g.center, g.bounds)
                            for g in self._links.values())):
                    return name, sample
        return None

    def find_path(self, start: str | Position, end: str | Position) -> NavigationPath | None:
        """Plan between named markers or exact surface positions, in foot coordinates."""
        source, goal = self._locate(self._point(start)), self._locate(self._point(end))
        if source is None or goal is None:
            return None
        names = tuple(p for p in (start, end) if isinstance(p, str))
        if (source[1].feet - goal[1].feet).length() <= _EPS:
            return NavigationPath(names, 0., (goal[1].feet,))
        via: tuple[str, ...] = (source[0],)
        if source[0] != goal[0]:
            if source[0] not in self._graph._positions or goal[0] not in self._graph._positions:
                return None
            path = self._graph._search(source[0], goal[0])
            if path is None:
                return None
            via = path.waypoints
        points = [source[1].feet]
        for point in [*(self._samples[n].feet for n in via), goal[1].feet]:
            if (point-points[-1]).length() > _EPS:
                points.append(point)
        return NavigationPath(names, sum((b-a).length() for a,b in zip(points, points[1:])), tuple(points))

    def _reachable(self, origin: str | Position) -> set[str]:
        located = self._locate(self._point(origin))
        reached = {located[0]} if located else set()
        pending = list(reached)
        while pending:
            for neighbor, link in self._graph._neighbors.get(pending.pop(), {}).items():
                if link.enabled and neighbor not in reached:
                    reached.add(neighbor)
                    pending.append(neighbor)
        return reached

    def surfaces(self) -> Iterator[Triangle]:
        """Yield walkable triangles between neighboring surface samples."""
        for (i,j), names in self._cells.items():
            for a in names:
                for b in self._cells.get((i+1,j+1), ()):
                    if b in self._graph._neighbors.get(a, {}):
                        for corner in ((i+1,j), (i,j+1)):
                            for c in self._cells.get(corner, ()):
                                if c in self._graph._neighbors.get(a, {}) and c in self._graph._neighbors.get(b, {}):
                                    yield self._samples[a].ground, self._samples[c].ground, self._samples[b].ground

    def debug_edges(self, origin: str | Position) -> Iterable[tuple[Position, Position, bool]]:
        """Walkable grid edges with connectivity relative to the supplied origin."""
        reached = self._reachable(origin)
        for a, neighbors in self._graph._neighbors.items():
            for b in neighbors:
                if a < b and self._graph._neighbors[a][b].enabled:
                    yield self._samples[a].ground, self._samples[b].ground, a in reached
