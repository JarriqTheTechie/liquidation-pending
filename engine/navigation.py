"""Route walking characters over authored waypoints or a baked collision surface."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from heapq import heappop, heappush
from math import hypot, inf, isfinite
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .navmesh import NavigationMesh

from .character import CharacterController
from .geometry import Position, Transform


def _finite(point: Position) -> Position:
    if not all(map(isfinite, (point.x, point.y, point.z))):
        raise ValueError("Waypoint positions must be finite")
    return point


def _positive(value: float, name: str) -> float:
    if isinstance(value, bool) or not isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and positive")
    return value


@dataclass(frozen=True, slots=True)
class WaypointConnection:
    start: str
    end: str
    cost: float = 1.0  # Multiplier on the world-space length in meters.
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class NavigationPath:
    """Ordered authored marker names, route cost, and baked world-space foot positions."""

    waypoints: tuple[str, ...]
    cost: float
    points: tuple[Position, ...] = ()


class WaypointGraph:
    """Bidirectional links between named markers. Unconnected scene markers are ignored."""

    def __init__(self, markers: Mapping[str, Position | Transform]) -> None:
        self._markers = markers
        self._neighbors: dict[str, dict[str, WaypointConnection]] = {}
        self._positions: dict[str, Position] = {}
        self._revision = 0

    def _point(self, name: str) -> Position:
        try:
            marker = self._markers[name]
        except KeyError:
            raise KeyError(f"Missing waypoint marker {name!r}") from None
        return _finite(marker.to_world(Position()) if isinstance(marker, Transform) else marker)

    def _sync(self) -> int:
        positions = {name: self._point(name) for name in self._neighbors if name in self._markers}
        if positions != self._positions:
            self._positions = positions
            self._revision += 1
        return self._revision

    @property
    def connections(self) -> tuple[WaypointConnection, ...]:
        return tuple(link for name, neighbors in self._neighbors.items()
                     for link in neighbors.values() if link.start == name)

    def connect(self, start: str, end: str, *, cost: float = 1., enabled: bool = True) -> None:
        """Connect existing floor markers. A cost below one makes this route cheaper."""
        if start == end or not start.strip() or not end.strip():
            raise ValueError("A connection requires two distinct named markers")
        if end in self._neighbors.get(start, {}):
            raise ValueError(f"Duplicate waypoint connection {start!r} to {end!r}")
        self._point(start)
        self._point(end)
        self._store(WaypointConnection(start, end, cost, enabled))

    def _store(self, link: WaypointConnection) -> None:
        _positive(link.cost, "cost")
        if type(link.enabled) is not bool:
            raise ValueError("enabled must be a boolean")
        self._neighbors.setdefault(link.start, {})[link.end] = link
        self._neighbors.setdefault(link.end, {})[link.start] = link
        self._revision += 1

    def set_enabled(self, start: str, end: str, enabled: bool) -> None:
        link = self._neighbors[start][end]
        if link.enabled is not enabled:
            self._store(replace(link, enabled=enabled))

    def set_cost(self, start: str, end: str, cost: float) -> None:
        link = self._neighbors[start][end]
        if _positive(cost, "cost") != link.cost:
            self._store(replace(link, cost=cost))

    def _nearest(self, point: Position) -> str | None:
        return min(self._positions, key=lambda name: ((self._positions[name]-point).length(), name), default=None)

    def find_path(self, start: str, end: str) -> NavigationPath | None:
        """Return the least-cost enabled route between two connected markers."""
        self._sync()
        return self._search(start, end)

    def _search(self, start: str, end: str) -> NavigationPath | None:
        goal = self._positions[end]
        if start not in self._positions:
            raise KeyError(start)
        # Scaling straight-line distance keeps the heuristic admissible for discounted links.
        cheapest = min((link.cost for link in self.connections if link.enabled), default=1.)
        # Marker names break ties consistently, including after a scene round trip.
        frontier = [(0., start, 0.)]
        distances = {start: 0.}
        parent: dict[str, str] = {}
        while frontier:
            _, name, distance = heappop(frontier)
            if distance != distances[name]:
                continue
            if name == end:
                names = [end]
                while names[-1] != start:
                    names.append(parent[names[-1]])
                return NavigationPath(tuple(reversed(names)), distance)
            point = self._positions[name]
            for neighbor, link in self._neighbors[name].items():
                target = self._positions.get(neighbor)
                if not link.enabled or target is None:
                    continue
                candidate = distance + (target-point).length()*link.cost
                if candidate < distances.get(neighbor, inf):
                    distances[neighbor], parent[neighbor] = candidate, name
                    estimate = candidate + (goal-target).length()*cheapest
                    heappush(frontier, (estimate, neighbor, candidate))
        return None


class NavigationStatus(StrEnum):
    IDLE = "idle"
    MOVING = "moving"
    ARRIVED = "arrived"
    UNREACHABLE = "unreachable"
    BLOCKED = "blocked"


class NavigationAgent:
    """Drive one controller once per simulation tick. Destinations are world-space foot positions."""

    def __init__(self, controller: CharacterController, graph: WaypointGraph | NavigationMesh, *, speed: float = 3.,
                 arrival_distance: float = .08, height_tolerance: float = .35, blocked_timeout: float = 1.) -> None:
        self.controller = controller
        self.graph = graph if isinstance(graph, WaypointGraph) else graph._graph
        self._mesh = None if isinstance(graph, WaypointGraph) else graph
        self._speed = _positive(speed, "speed")
        self._radius = _positive(arrival_distance, "arrival_distance")
        self._height = _positive(height_tolerance, "height_tolerance")
        self._timeout = _positive(blocked_timeout, "blocked_timeout")
        self._goal: Position | None = None
        self._goal_name: str | None = None
        self._status = NavigationStatus.IDLE
        self._path: NavigationPath | None = None
        self._index = 0
        self._revision = -1
        self._anchor: str | None = None  # Last reached marker, on the known side of a closing gate.
        self._outbound: str | None = None  # Edge actually entered from that marker.
        self._best = inf
        self._stalled = 0.

    @property
    def status(self) -> NavigationStatus:
        return self._status

    @property
    def path(self) -> NavigationPath | None:
        return self._path

    @property
    def remaining_points(self) -> tuple[Position, ...]:
        if self._path is None or self._goal is None or self._status != NavigationStatus.MOVING:
            return ()
        if self._mesh is not None:
            return self._path.points[self._index:]
        points = tuple(self.graph._positions[n] for n in self._path.waypoints[self._index:]
                       if n in self.graph._positions)
        return points if points and points[-1] == self._goal else (*points, self._goal)

    def move_to(self, destination: Position | str) -> NavigationStatus:
        """Set a world-space foot position or a connected marker name and report route availability."""
        if self._mesh is None:
            self.graph._sync()
        if isinstance(destination, str):
            self._goal = (self.graph._positions[destination] if self._mesh is None else self._mesh._point(destination))
            self._goal_name = destination
        else:
            self._goal = _finite(destination)
            self._goal_name = None
        self._plan()
        return self._status

    def stop(self) -> None:
        self._goal = self._goal_name = self._path = self._anchor = self._outbound = None
        self._status = NavigationStatus.IDLE

    def _plan(self) -> None:
        assert self._goal is not None
        graph = self.graph
        if self._mesh is not None:
            self._revision = graph._revision
            self._index, self._best, self._stalled = 0, inf, 0.
            self._path = self._mesh.find_path(self.controller.feet_position, self._goal)
            self._status = NavigationStatus.MOVING if self._path else NavigationStatus.UNREACHABLE
            if self._path:
                self._next_point()
            return
        if self._anchor not in graph._positions:
            self._anchor = self._outbound = None
        start = self._anchor or graph._nearest(self.controller.feet_position)
        end = self._goal_name
        if end is None:
            end = graph._nearest(self._goal)
        elif end in graph._positions:
            self._goal = graph._positions[end]
        else:
            end = None
        self._revision = graph._revision
        self._index, self._best, self._stalled = 0, inf, 0.
        if (end is not None or self._goal_name is None) and self._reached(self._goal):
            names = (self._goal_name,) if self._goal_name is not None else ()
            self._path = NavigationPath(names, 0.)
            if self._goal_name is not None:
                self._anchor, self._outbound = self._goal_name, None
            self._status = NavigationStatus.ARRIVED
            return
        self._path = graph._search(start, end) if start is not None and end is not None else None
        if self._path is None:
            self._status = NavigationStatus.UNREACHABLE
            return
        # Continue along the same edge on an unrelated edit. For a detour,
        # retrace the current edge to its entrance before taking the new turn.
        if self._outbound and self._path.waypoints[1:2] == (self._outbound,):
            self._index = 1
        self._status = NavigationStatus.MOVING
        self._next_point()

    def _reached(self, target: Position) -> bool:
        delta = target - self.controller.feet_position
        return hypot(delta.x, delta.z) <= self._radius and abs(delta.y) <= self._height

    def _next_point(self) -> Position | None:
        assert self._path is not None and self._goal is not None
        if self._mesh is not None:
            for i in range(self._index, len(self._path.points)):
                target = self._path.points[i]
                delta = target - self.controller.feet_position
                radius = self._radius if i == len(self._path.points)-1 else min(self._radius, .005)
                if hypot(delta.x, delta.z) > radius or abs(delta.y) > self._height:
                    return target
                self._index = i + 1
                self._best, self._stalled = inf, 0.
            self._status = NavigationStatus.ARRIVED
            return None
        while True:
            on_graph = self._index < len(self._path.waypoints)
            name = self._path.waypoints[self._index] if on_graph else None
            target = self.graph._positions[name] if name is not None else self._goal
            if not self._reached(target):
                if name is not None and self._anchor is not None and name != self._anchor:
                    self._outbound = name
                return target
            if name is None:
                self._status = NavigationStatus.ARRIVED
                return None
            self._anchor, self._outbound = name, None
            self._index += 1
            self._best, self._stalled = inf, 0.

    def step(self, seconds: float) -> Position:
        """Advance physics, steering only while the destination is reachable."""
        if not isfinite(seconds) or seconds < 0:
            raise ValueError("seconds must be finite and nonnegative")
        if self._goal is not None and (self._status != NavigationStatus.ARRIVED or self._goal_name is not None):
            revision = self.graph._sync() if self._mesh is None else self.graph._revision
            if revision != self._revision:
                self._plan()
        if self._status != NavigationStatus.MOVING or seconds == 0:
            return self.controller.step(seconds)
        target = self._next_point()
        if target is None:
            return self.controller.step(seconds)
        delta = target - self.controller.feet_position
        planar = Position(x=delta.x, z=delta.z)
        distance = planar.length()
        velocity = planar.scaled(min(self._speed, distance/seconds) / distance) if distance else Position()
        result = self.controller.step(seconds, planar_velocity=velocity)
        # A controller trigger may cancel the order or redirect the agent during this tick.
        if self._status != NavigationStatus.MOVING or self._revision != self.graph._revision:
            return result
        if self._next_point() == target:
            remaining = (target - self.controller.feet_position).length()
            if remaining < self._best - 1e-8:
                self._best, self._stalled = remaining, 0.
            else:
                self._stalled += seconds
                if self._stalled >= self._timeout:
                    self._status = NavigationStatus.BLOCKED
        return result
