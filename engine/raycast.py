"""Three-dimensional ray queries in engine world coordinates."""

from dataclasses import dataclass
from math import hypot, inf, isfinite

from .collision import Bounds
from .geometry import Position


@dataclass(frozen=True, slots=True, kw_only=True)
class Ray:
    """A half-line with a world-space origin and a normalized direction."""

    origin: Position
    direction: Position

    def __post_init__(self) -> None:
        if not all(isfinite(value) for value in (self.origin.x, self.origin.y, self.origin.z)):
            raise ValueError("Ray origin must be finite")
        d = self.direction
        length = hypot(d.x, d.y, d.z)
        if not isfinite(length) or length == 0:
            raise ValueError("Ray direction must have a finite, positive length")
        object.__setattr__(self, "direction", Position(x=d.x / length, y=d.y / length, z=d.z / length))

    def box_distance(self, bounds: Bounds, *, at: Position) -> float | None:
        """Meters to first contact with a closed axis-aligned box, or None on a miss.

        Origins on or inside the box return zero. A ray grazing an edge counts.
        """
        if not all(isfinite(value) for value in (at.x, at.y, at.z)):
            raise ValueError("Box center must be finite")
        near, far = 0.0, inf
        for origin, direction, center, size in (
            (self.origin.x, self.direction.x, at.x, bounds.width),
            (self.origin.y, self.direction.y, at.y, bounds.height),
            (self.origin.z, self.direction.z, at.z, bounds.depth),
        ):
            low, high = center - size / 2, center + size / 2
            if direction == 0:
                if not low <= origin <= high:
                    return None
                continue
            entry, leave = (low - origin) / direction, (high - origin) / direction
            near = max(near, min(entry, leave))
            far = min(far, max(entry, leave))
            if near > far:
                return None
        return near
