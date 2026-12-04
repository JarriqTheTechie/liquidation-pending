"""Simple polygon validation and swept collision for convex shapes with rounded edges."""

from dataclasses import dataclass, field
from math import hypot, isfinite, sqrt
from typing import NamedTuple

from .world2d import Vec2

_EPS = 1e-9


def dot(a: Vec2, b: Vec2) -> float:
    return a.x * b.x + a.y * b.y


def cross(a: Vec2, b: Vec2) -> float:
    return a.x * b.y - a.y * b.x


def turn(a: Vec2, b: Vec2, c: Vec2) -> float:
    return cross(b - a, c - a)


def edges(points: tuple[Vec2, ...]):
    return zip(points, points[1:] + points[:1])


def _intersects(a: Vec2, b: Vec2, c: Vec2, d: Vec2) -> bool:
    if (
        max(a.x, b.x) < min(c.x, d.x)
        or max(c.x, d.x) < min(a.x, b.x)
        or max(a.y, b.y) < min(c.y, d.y)
        or max(c.y, d.y) < min(a.y, b.y)
    ):
        return False
    return turn(a, b, c) * turn(a, b, d) <= 0 and turn(c, d, a) * turn(c, d, b) <= 0


def _outline(points: tuple[Vec2, ...]) -> tuple[Vec2, ...]:
    if not 3 <= len(points) <= 128 or len(set(points)) != len(points):
        raise ValueError("A polygon needs 3 to 128 distinct vertices")
    for i, (a, b) in enumerate(edges(points)):
        for j, (c, d) in enumerate(edges(points)):
            if j > i + 1 and (i, j) != (0, len(points) - 1) and _intersects(a, b, c, d):
                raise ValueError("Polygon edges must not cross")
    area = sum(cross(a, b) for a, b in edges(points))
    if abs(area) <= _EPS:
        raise ValueError("A polygon needs a nonzero area")
    result = points if area > 0 else tuple(reversed(points))
    if any(abs(turn(result[i - 1], v, result[(i + 1) % len(result)])) <= _EPS for i, v in enumerate(result)):
        raise ValueError("Remove collinear polygon vertices")
    return result


@dataclass(frozen=True, slots=True)
class ConvexPolygon2D:
    points: tuple[Vec2, ...]

    def __post_init__(self) -> None:
        pts = _outline(tuple(self.points))
        if any(turn(pts[i - 1], v, pts[(i + 1) % len(pts)]) <= 0 for i, v in enumerate(pts)):
            raise ValueError("A convex polygon cannot have inward corners")
        object.__setattr__(self, "points", pts)


@dataclass(frozen=True, slots=True)
class Polygon2D:
    points: tuple[Vec2, ...]
    pieces: tuple[tuple[Vec2, ...], ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        points = _outline(tuple(self.points))
        object.__setattr__(self, "points", points)
        remaining = list(points)
        parts = []
        while len(remaining) > 3:
            for index, b in enumerate(remaining):
                a, c = remaining[index - 1], remaining[(index + 1) % len(remaining)]
                if turn(a, b, c) <= 0 or any(
                    min(turn(a, b, p), turn(b, c, p), turn(c, a, p)) >= -_EPS
                    for p in remaining
                    if p not in (a, b, c)
                ):
                    continue
                parts.append((a, b, c))
                del remaining[index]
                break
            else:
                raise ValueError("Unable to triangulate polygon boundary")
        object.__setattr__(self, "pieces", (*parts, tuple(remaining)))


@dataclass(frozen=True, slots=True)
class Capsule2D:
    radius: float
    height: float

    def __post_init__(self) -> None:
        if (
            not isfinite(self.radius)
            or not isfinite(self.height)
            or self.radius <= 0
            or self.height < 2 * self.radius
        ):
            raise ValueError("Capsule height must be at least twice its positive radius")


class RoundedOutline(NamedTuple):
    center: Vec2
    pieces: tuple[tuple[Vec2, ...], ...]  # offsets from center, already rotated and scaled
    radius: float = 0.0

    def radius_on(self, axis: Vec2) -> float:
        return max(abs(dot(point, axis)) for part in self.pieces for point in part) + self.radius


def _hull(points: set[Vec2]) -> tuple[Vec2, ...]:
    ordered = sorted(points, key=lambda p: (p.x, p.y))
    if len(ordered) <= 2:
        return tuple(ordered)

    def chain(walk):
        result = []
        for p in walk:
            while len(result) >= 2 and turn(result[-2], result[-1], p) <= _EPS:
                result.pop()
            result.append(p)
        return result[:-1]

    return tuple(chain(ordered) + chain(reversed(ordered)))


def _rounded_cast(
    origin: Vec2, direction: Vec2, limit: float, hull: tuple[Vec2, ...], radius: float, blocking: bool
):
    # The Minkowski difference reduces the sweep to a point against rounded edges and corners.
    segments = []
    nearest = None
    max_side = None
    for a, b in edges(hull):
        span = b - a
        length = hypot(span.x, span.y)
        if not length:
            continue
        tangent = span * (1 / length)
        normal = Vec2(tangent.y, -tangent.x)
        side = dot(origin - a, normal)
        projection = max(0.0, min(length, dot(origin - a, tangent)))
        delta = origin - (a + tangent * projection)
        distance = hypot(delta.x, delta.y)
        if nearest is None or distance < nearest[0]:
            nearest = distance, delta * (1 / distance) if distance else normal
        if max_side is None or side > max_side[0]:
            max_side = side, normal
        segments.append((a, tangent, normal, length, side))
    if nearest is None:
        delta = origin - hull[0]
        distance = hypot(delta.x, delta.y)
        nearest = distance, delta * (1 / distance) if distance else Vec2(1, 0)
    inside = len(hull) >= 3 and max_side[0] <= _EPS
    if inside or nearest[0] <= radius + _EPS:
        normal = max_side[1] if inside else nearest[1]
        return None if blocking and dot(direction, normal) >= -_EPS else (0.0, normal)
    best = None
    for a, tangent, normal, length, side in segments:
        speed = dot(direction, normal)
        if speed >= -_EPS:
            continue
        t = (radius - side) / speed
        if 0 <= t <= limit and -_EPS <= dot(origin + direction * t - a, tangent) <= length + _EPS:
            best = t, normal
            limit = t
    if radius > 0 and dot(direction, direction) > 0:
        for p in hull:
            delta = origin - p
            along = dot(delta, direction)
            disc = along * along - dot(delta, delta) + radius * radius
            if along >= 0 or disc < -_EPS:
                continue
            t = -along - sqrt(max(0, disc))
            if 0 <= t <= limit:
                normal = (delta + direction * t) * (1 / radius)
                best = t, normal
                limit = t
    return best


def cast_outlines(a: RoundedOutline, b: RoundedOutline, direction: Vec2, limit: float, blocking: bool):
    best = None
    for pa in a.pieces:
        for pb in b.pieces:
            hull = _hull({y - x for x in pa for y in pb})
            hit = _rounded_cast(a.center - b.center, direction, limit, hull, a.radius + b.radius, blocking)
            if hit is not None and (best is None or hit[0] < best[0]):
                best = hit
                limit = hit[0]
    return best
