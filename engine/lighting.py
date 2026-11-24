"""Local lights in world space. Spotlights point along their transform's positive Z axis."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from math import cos, hypot, isfinite, radians, sin

from ._visibility import Bounds
from .geometry import WHITE, Color, Matrix, Transform, _world_matrix


@dataclass(frozen=True, slots=True, kw_only=True)
class PointLight:
    transform: Transform = field(default_factory=Transform)
    color: Color = WHITE
    intensity: float = 1
    range: float = 8

    def __post_init__(self) -> None:
        if not isfinite(self.range) or self.range <= 0 or not isfinite(self.intensity) or self.intensity < 0:
            raise ValueError("Expected a positive light range and nonnegative intensity")
        if not all(0 <= channel <= 1 for channel in self.color):
            raise ValueError("Expected normalized light color")


@dataclass(frozen=True, slots=True, kw_only=True)
class SpotLight(PointLight):
    inner_degrees: float = 20
    outer_degrees: float = 35

    def __post_init__(self) -> None:
        PointLight.__post_init__(self)
        if not 0 <= self.inner_degrees < self.outer_degrees <= 90:
            raise ValueError("Spot cone angles must satisfy 0 <= inner < outer <= 90")


def _lights(lights: Sequence[PointLight], bounds: Bounds,
            matrix: Callable[[Transform], Matrix] = _world_matrix) -> tuple[float, ...]:
    center = tuple((bounds[i] + bounds[i+3]) * .5 for i in range(3))
    radius = hypot(*(bounds[i+3] - bounds[i] for i in range(3))) * .5
    candidates = []
    for index, light in enumerate(lights):
        if not light.transform.world_visible or not light.intensity:
            continue
        m = matrix(light.transform)
        point = m[12:15]
        distance = hypot(*(max(0, bounds[i]-x, x-bounds[i+3]) for i, x in enumerate(point)))
        if distance >= light.range:
            continue
        length = hypot(*m[8:11])
        direction = tuple(n/length for n in m[8:11])
        inner, outer = 0., -2.
        if isinstance(light, SpotLight):
            angle = radians(light.outer_degrees)
            inner, outer = cos(radians(light.inner_degrees)), cos(angle)
            offset = tuple(c - p for c, p in zip(center, point))
            axial = sum(x * axis for x, axis in zip(offset, direction))
            radial = hypot(*(x - axial * axis for x, axis in zip(offset, direction)))
            if axial < -radius or radial * outer - axial * sin(angle) > radius:
                continue
        data = (*point, light.range, *light.color, light.intensity, *direction, outer, inner, 0., 0., 0.)
        candidates.append((-light.intensity*(1-distance/light.range)**2, index, data))
    chosen = sorted(candidates)[:8]
    return (float(len(chosen)), 0., 0., 0., *(n for _, _, row in chosen for n in row),
            *((0.,)*16*(8-len(chosen))))
