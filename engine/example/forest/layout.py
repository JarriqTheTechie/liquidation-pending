"""Survey route in metres. Positive Z points up the valley."""

from dataclasses import dataclass
from math import cos, hypot, radians, sin

from engine.geometry import Position


@dataclass(frozen=True)
class Station:
    name: str
    x: float
    z: float


SPAWN = (0.0, -44.0)
_AZIMUTH, _ELEVATION = radians(-44.0), radians(29.0)
SUN_DIRECTION = Position(
    x=sin(_AZIMUTH) * cos(_ELEVATION),
    y=sin(_ELEVATION),
    z=cos(_AZIMUTH) * cos(_ELEVATION),
)
TRAIL = (
    (0.0, -48.0),
    (0.0, -39.0),
    (-5.0, -29.0),
    (-15.0, -21.0),
    (-22.0, -8.0),
    (-16.0, 4.0),
    (-5.0, 11.0),
    (9.0, 16.0),
    (20.0, 27.0),
    (17.0, 38.0),
    (6.0, 46.0),
)
STATIONS = (
    Station("Fern Hollow", -15.0, -21.0),
    Station("Split Rock", -5.0, 11.0),
    Station("High Lookout", 6.0, 46.0),
)


def trail_offset(index: int, side: float, along: float = 0.0) -> tuple[float, float]:
    """Offset from a waypoint relative to the incoming trail direction."""
    x, z = TRAIL[index]
    px, pz = TRAIL[index - 1]
    dx, dz = x - px, z - pz
    length = hypot(dx, dz)
    return x + (side * dz + along * dx) / length, z + (along * dz - side * dx) / length


RECORDER_SIDE = 1.52
RECORDER_POSITIONS = tuple(
    trail_offset(TRAIL.index((site.x, site.z)), RECORDER_SIDE) for site in STATIONS
)

# The old Douglas-fir on the outside shoulder of the first bend.
HOLLOW_FIR = trail_offset(TRAIL.index((STATIONS[0].x, STATIONS[0].z)), 4.4, -2.1)
