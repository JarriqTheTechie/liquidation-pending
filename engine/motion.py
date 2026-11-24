"""Distance-based spline motion and a swept third-person camera."""

from bisect import bisect_right
from collections.abc import Mapping
from math import atan2, degrees, expm1, hypot, isfinite

from .character import CharacterController
from .collision import Bounds, CollisionWorld, Solid
from .geometry import Position, Scale, Transform, _inverse_affine, _transform_point, compose, pose_matrix
from .scene import Camera, Orthographic, Perspective


class SplinePath:
    """A world-space Catmull–Rom spline through named points in insertion order.

    Distance sampling uses an arc-length table with 128 subdivisions per segment.
    Closed paths wrap continuously through the last and first points.
    """

    def __init__(self, points: Mapping[str, Position], *, closed: bool = False) -> None:
        if len(points) < 2 or any(not name.strip() for name in points):
            raise ValueError("a path requires at least two named points")
        self._points = tuple(points.values())
        if any(not isfinite(p.length()) for p in self._points):
            raise ValueError("spline positions must be finite")
        self.closed = closed
        self._segments = len(points) if closed else len(points) - 1
        self._lengths = [0.]
        self._markers: dict[str, float] = {}
        previous = self._points[0]
        names = tuple(points)
        for index in range(self._segments):
            self._markers[names[index]] = self._lengths[-1]
            if previous == self._points[(index+1) % len(points)]:
                raise ValueError("consecutive spline positions must be distinct")
            for sample in range(1, 129):
                point = self._evaluate(index, sample / 128)
                self._lengths.append(self._lengths[-1] + (point - previous).length())
                previous = point
        if not closed:
            self._markers[names[-1]] = self.length

    @property
    def length(self) -> float:
        return self._lengths[-1]

    def distance_at(self, name: str) -> float:
        return self._markers[name]

    def _evaluate(self, segment: int, t: float) -> Position:
        points = self._points

        def at(index: int) -> Position:
            return points[index % len(points) if self.closed else max(0, min(len(points)-1, index))]

        a, b, c, d = (at(i) for i in range(segment-1, segment+3))
        # Cubic Hermite form with Catmull–Rom tangents.
        t2, t3 = t*t, t*t*t
        return (b.scaled(2*t3-3*t2+1) + c.scaled(3*t2-2*t3)
                + (c-a).scaled(.5*(t3-2*t2+t)) + (d-b).scaled(.5*(t3-t2)))

    def _distance(self, meters: float) -> float:
        if not isfinite(meters):
            raise ValueError("spline distance must be finite")
        return meters % self.length if self.closed else min(self.length, max(0., meters))

    def sample(self, meters: float) -> Position:
        distance = self._distance(meters)
        if distance == self.length:
            return self._points[-1]
        lower = bisect_right(self._lengths, distance) - 1
        fraction = (distance - self._lengths[lower]) / (self._lengths[lower+1] - self._lengths[lower])
        segment, sample = divmod(lower, 128)
        return self._evaluate(segment, (sample + fraction) / 128)


class SplineFollower:
    """Advance a transform along a shared path at a signed speed in meters per second."""

    def __init__(self, path: SplinePath, target: Transform, *, speed: float, distance: float = 0.) -> None:
        self.path, self.target = path, target
        self.speed = speed
        self.distance = distance
        self.update(0.)

    def update(self, seconds: float) -> None:
        if not isfinite(seconds) or seconds < 0 or not isfinite(self.speed):
            raise ValueError("expected finite speed and finite nonnegative seconds")
        self.distance = self.path._distance(self.distance + self.speed * seconds)
        position = self.path.sample(self.distance)
        parent = self.target.parent
        self.target.position = position if parent is None else _transform_point(_inverse_affine(parent.matrix()), position)


class ThirdPersonCamera(Camera):
    """Sweep a clearance box from a clear target pivot along a world-space boom.

    Call update after moving the target each tick. Exclude the target's own solid by
    layer or collider. Obstructions shorten the boom immediately. Recovery uses an
    exponential rate in inverse seconds.
    """

    def __init__(self, world: CollisionWorld, target: Transform | CharacterController, *,
                 preferred_distance: float = 4., direction: Position = Position(y=.4, z=-1),
                 offset: Position = Position(), radius: float = .15, recovery_rate: float = 5.,
                 layers: int = -1, exclude: Solid | None = None,
                 projection: Perspective | Orthographic = Perspective()) -> None:
        super().__init__(projection=projection)
        self.world, self.target = world, target
        self.preferred_distance, self.direction, self.offset = preferred_distance, direction, offset
        self.layers, self.exclude = layers, exclude
        self.recovery_rate = recovery_rate
        self._box = Bounds(width=2*radius, height=2*radius, depth=2*radius)
        self.distance = preferred_distance
        self.update(0.)

    def update(self, seconds: float) -> None:
        if not isfinite(seconds) or seconds < 0 or not isfinite(self.recovery_rate) or self.recovery_rate <= 0:
            raise ValueError("expected nonnegative seconds and a positive finite recovery rate")
        if not isfinite(self.preferred_distance) or self.preferred_distance <= 0:
            raise ValueError("preferred_distance must be positive and finite")
        length = self.direction.length()
        if not isfinite(length) or length == 0:
            raise ValueError("camera boom requires a finite nonzero direction")
        pivot = (self.target.to_world(Position()) if isinstance(self.target, Transform) else self.target.position) + self.offset
        axis = self.direction.scaled(1 / length)
        hit = self.world.sweep(self._box, at=pivot, displacement=axis.scaled(self.preferred_distance),
                               layers=self.layers, exclude=self.exclude)
        allowed = self.preferred_distance if hit is None else max(0., hit.distance - 1e-6)
        obstructed = allowed < self.distance
        if obstructed:
            self.distance = allowed
        else:
            self.distance += (allowed - self.distance) * -expm1(-self.recovery_rate * seconds)
        position = pivot + axis.scaled(self.distance)
        yaw = degrees(atan2(-axis.x, -axis.z))
        pitch = degrees(atan2(-axis.y, hypot(axis.x, axis.z)))
        if self.parent is None:
            self.position, self.pitch_degrees, self.rotation_y_degrees = position, pitch, yaw
        else:
            world = pose_matrix(position, pitch, yaw, 0, Scale())
            self._set_local_matrix(compose(_inverse_affine(self.parent.matrix()), world))
        if obstructed:
            self.teleport(self.position)  # Display the newly cleared camera immediately.
