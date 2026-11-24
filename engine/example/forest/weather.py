"""Moving maritime showers and the surface materials used by streamed woodland."""

from dataclasses import dataclass
from math import cos, exp, sin, tau
from typing import Literal

from engine.assets import TextureData
from engine.scene import Material

type Surface = Literal[
    "solid",
    "ground",
    "floor",
    "shore",
    "canopy",
    "leaf",
    "bark",
    "root_bark",
    "water",
    "distant",
    "alpine",
    "sky",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class ForestMaterial(Material):
    lit: bool = True
    kind: Surface = "solid"
    casts: bool = False
    detail: TextureData | None = None
    mip_sheet: str | None = None


def _smooth(value: float) -> float:
    value = min(1.0, max(0.0, value))
    return value * value * (3.0 - 2.0 * value)


class ForestWeather:
    """Sample fronts in absolute metres; keep shader coordinates local to the camera."""

    def __init__(self, seed: int, preset: str = "dynamic") -> None:
        if preset not in ("dynamic", "clear", "mist", "rain"):
            raise ValueError(f"Unknown forest weather {preset!r}")
        self.preset = preset
        self.phase = ((seed * 2654435761) & 0xFFFFFFFF) * (tau / 2**32)
        self.origin = (0.0, 0.0)
        self.clock = 0.0
        self.mist = self.cloud = self.rain = self.wetness = 0.0
        self.mist_height = 0.0
        self._first = True
        self.shelter = 0.0

    def update(
        self,
        dt: float,
        world_x: float,
        world_z: float,
        terrain_y: float,
        *,
        water_proximity: float = 0.0,
        valley_height: float | None = None,
    ) -> None:
        self.clock += max(0.0, dt)
        damp = min(1.0, max(0.0, water_proximity))
        if self.preset == "dynamic":
            # Two oblique wave trains advect broad fronts and narrower showers.
            phase = self.phase
            front = cos(world_x / 285 + world_z / 490 - self.clock / 34 + phase)
            cell = sin(world_z / 165 - world_x / 310 + self.clock / 47 - phase * 2)
            cloud = _smooth(0.54 + 0.38 * front + 0.19 * cell)
            rain = _smooth((cloud - 0.58) / 0.36)
            mist = _smooth(
                0.09
                + 0.35 * cloud
                + 0.34 * damp
                + 0.22 * sin(self.clock / 49 + world_x / 480 + phase)
            )
        elif self.preset == "rain":
            cloud, rain, mist = 0.96, 0.88, 0.33 + 0.26 * damp
        elif self.preset == "mist":
            cloud, rain, mist = 0.55, 0.0, 0.76 + 0.22 * damp
        else:
            cloud, rain, mist = 0.03, 0.0, 0.04 * damp
        self.cloud, self.rain, self.mist = cloud, rain, mist
        # Ground holds water when a shower moves on. A direct sample at session
        # start initializes the view coherently even if the opening front is wet.
        target = min(1.0, rain + 0.08 * damp)
        smoothing = (
            1.0
            if self._first
            else 1.0 - exp(-max(dt, 0.0) / (8.0 if target > self.wetness else 55.0))
        )
        self.wetness += (target - self.wetness) * smoothing
        layer = (
            (terrain_y if valley_height is None else valley_height) + 3.0 + 4.0 * damp
        )
        self.mist_height += (layer - self.mist_height) * (
            1.0 if self._first else 1.0 - exp(-max(dt, 0.0) / 5)
        )
        self._first = False
