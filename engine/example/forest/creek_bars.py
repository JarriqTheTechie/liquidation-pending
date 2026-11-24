"""Point bars and emergent vegetation tied to the original creek's measured waterline."""

from dataclasses import dataclass
from functools import cache
from math import floor, hypot, pi, pow, sin, tau
from random import Random

from .stream_pacing import yield_stream
from .terrain import height_at
from .wilderness import CHUNK, creek_axis, creek_level

type Point = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Pebble:
    x: float
    z: float
    width: float
    length: float
    height: float
    deposit: float
    angle: float
    seed: int


@dataclass(frozen=True, slots=True)
class Reed:
    x: float
    y: float
    z: float
    name: str
    size: float
    yaw: float


@dataclass(frozen=True, slots=True)
class Bar:
    quads: tuple[tuple[Point, ...], ...]
    pebbles: tuple[Pebble, ...]
    plants: tuple[Reed, ...]


_BENDS = (
    (-58.5, -1, 3.45),
    (-46.4, -1, 4.60),
    (-26.1, 1, 5.15),
    (-9.8, 1, 3.66),
    (6.8, -1, 4.3),
)


def _depth(x: float, z: float) -> float:
    ground = height_at(x, z)
    return creek_level(x, z, ground) - ground


def _bank(z: float, side: int) -> float:
    # Follow the actual shoreline; on some bends the deepest point is a few
    # metres off the procedural axis because the protected land follows its old survey.
    axis = creek_axis(z)
    dry = axis + side * 8
    for i in range(1, 41):
        wet = dry - side * 0.40
        if _depth(wet, z) > 0:
            for _ in range(7):
                mid = (dry + wet) * 0.5
                if _depth(mid, z) > 0:
                    wet = mid
                else:
                    dry = mid
            return (dry + wet) * 0.5
        dry = wet
    return axis


@cache
def _bar(index: int) -> Bar:
    center, side, half = _BENDS[index]
    # Cross-shore material partly submerges before the plant roots take over.
    # Both ends taper into the bank; exposed thickness stays below a walking step.
    rng = Random(9814 + index)
    n = round(half * 4)

    def limits(z: float) -> tuple[float, float]:
        t = min(1, abs((z - center) / half))
        w = pow(max(0, 1 - t * t), 0.64)
        return -0.65 * w, w * (1.25 + 0.17 * sin((z - center) * 1.55 + index))

    def bump(f: float, z: float) -> float:
        t = min(1, abs((z - center) / half))
        return pow(max(0.0, sin(f * pi)), 1.6) * (1 - t * t) * 0.084

    outline = []
    pebbles = []
    plants = []
    for j in range(n + 1):
        yield_stream()
        z = center + half * (2 * j / n - 1)
        shore = _bank(z, side)
        lo, hi = limits(z)
        row = []
        for k in range(7):
            f = k / 6
            x = shore + side * (lo + (hi - lo) * f)
            lifted = bump(f, z) - 0.009
            row.append((x, height_at(x, z) + lifted, z))
        outline.append(row)
    quads = []
    for j in range(n):
        for k in range(6):
            a, b = outline[j], outline[j + 1]
            quad = (
                (a[k], b[k], b[k + 1], a[k + 1])
                if side > 0
                else (a[k + 1], b[k + 1], b[k], a[k])
            )
            quads.append(quad)
    for j in range(121):
        if j % 8 == 0:
            yield_stream()
        z = center + half * rng.uniform(-0.97, 0.97)
        shore = _bank(z, side)
        lo, hi = limits(z)
        f = rng.uniform(0.08, 0.98)
        x = shore + side * (lo + (hi - lo) * f)
        size = rng.uniform(0.037, 0.115) * (1.63 if j % 13 == 0 else 1.0)
        if _depth(x, z) > 0.18:
            continue
        pebbles.append(
            Pebble(
                x,
                z,
                size * 0.72,
                size,
                size * rng.uniform(0.31, 0.59),
                max(0, bump(f, z) - 0.009),
                rng.uniform(0, tau),
                rng.getrandbits(24),
            )
        )
    for j in range(9):
        z = center + half * rng.uniform(-0.85, 0.85)
        shore = _bank(z, side)
        # Tufts can root in a little water or in the silt at the uphill margin.
        x = shore + side * rng.uniform(-0.06, 1.24)
        for k in range(rng.randint(3, 6)):
            dx, dz = rng.uniform(-0.32, 0.32), rng.uniform(-0.58, 0.58)
            xx, zz = x + dx, z + dz
            dep = _depth(xx, zz)
            h = height_at(xx, zz)
            slope = (
                hypot(
                    height_at(xx + 0.4, zz) - height_at(xx - 0.4, zz),
                    height_at(xx, zz + 0.4) - height_at(xx, zz - 0.4),
                )
                / 0.8
            )
            if dep > 0.16 or slope > 0.89:
                continue
            species = (
                rng.choice(("sedge", "sedge", "rush", "reed_clump"))
                if k > 1
                else "sedge"
            )
            plants.append(
                Reed(
                    xx,
                    h - 0.022,
                    zz,
                    species,
                    rng.uniform(0.65, 1.18),
                    rng.uniform(0, 360),
                )
            )
    return Bar(tuple(quads), tuple(pebbles), tuple(plants))


def bars(cx: int, cz: int) -> tuple[Bar, ...]:
    if cx != 0 or cz not in (-2, -1, 0):
        return ()
    return tuple(
        _bar(i) for i, (z, _, _) in enumerate(_BENDS) if floor(z / CHUNK) == cz
    )
