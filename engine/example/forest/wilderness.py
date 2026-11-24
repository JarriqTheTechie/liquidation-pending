"""Seeded watersheds, wildlife habitats and walking surfaces in absolute metres."""

from __future__ import annotations

import itertools
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from functools import cache, lru_cache
from math import cos, floor, hypot, sin, tau
from random import Random

from .stream_pacing import yield_stream
from .terrain import _AXIS, value_noise
from .terrain import height_at as original_height

CHUNK = 48
CORE = 72
STEP = 3
REGION = CHUNK * 8
_MASK = (1 << 64) - 1


def mix(seed: int, x: int, z: int, channel: int) -> int:
    """Stable integer avalanche, independent of Python hashing and generation order."""
    n = (seed ^ (x * 0x9E3779B97F4A7C15) ^ (z * 0xD1B54A32D192ED03) ^ channel) & _MASK
    n = ((n ^ (n >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
    n = ((n ^ (n >> 27)) * 0x94D049BB133111EB) & _MASK
    return n ^ (n >> 31)


def _smooth(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def creek_axis(z: float) -> float:
    return 29 + 5 * sin(z / 14) + 2.4 * sin(z / 31)


@cache
def _creek_profile() -> tuple[float, ...]:
    # Water descends south through the original authored glacial trough.
    levels: list[float] = []
    for z in range(-72, 25, 3):
        x = creek_axis(z)
        bed = min(original_height(x + dx, z) for dx in (-3, -2, -1, 0, 1, 2, 3))
        levels.append(max(bed + 0.47, levels[-1] + 0.018 if levels else -100))
    return tuple(levels)


def creek_level(x: float, z: float, h: float) -> float:
    if not (-72 <= z <= 24 and abs(x - creek_axis(z)) < 9):
        return h - 2
    profile = _creek_profile()
    idx = min(len(profile) - 2, floor((z + 72) / 3))
    t = (z + 72) / 3 - idx
    stage = profile[idx] + (profile[idx + 1] - profile[idx]) * t
    tapers = _smooth((z + 72) / 5) * _smooth((24 - z) / 7)
    return min(stage, h - 0.15 + tapers * 2.0)


@dataclass(frozen=True, slots=True)
class Discovery:
    key: str
    name: str
    x: float
    z: float
    kind: str


@dataclass(frozen=True, slots=True)
class WaterSample:
    level: float
    depth: float
    kind: str
    flow: tuple[float, float]


@dataclass(frozen=True, slots=True)
class Basin:
    x: float
    z: float
    width: float
    length: float
    axis_x: float
    axis_z: float
    elevation: float
    phase: float
    channel: float

    def point(self, side: float, along: float) -> tuple[float, float]:
        return (
            self.x + side * self.axis_z + along * self.axis_x,
            self.z - side * self.axis_x + along * self.axis_z,
        )

    def bend(self, along: float) -> float:
        return 3.4 * sin(along * 0.068 + self.phase) + 2.6 * sin(
            along * 0.109 - self.phase
        )

    @property
    def ford(self) -> tuple[float, float]:
        along = self.length + 24.0
        return self.point(self.bend(along), along)

    def fields(self, x: float, z: float) -> tuple[float, float, float, bool, float]:
        """Signed bank distance, local level, bed depth, channel flag and flow bearing offset."""
        dx, dz = x - self.x, z - self.z
        along = dx * self.axis_x + dz * self.axis_z
        side = dx * self.axis_z - dz * self.axis_x
        shore = (hypot(side / self.width, along / self.length) - 1.0) * self.width
        shore += 1.35 * sin(0.13 * side + self.phase) * sin(0.16 * along)
        shore += 2.8 * sin(0.085 * along) * cos(0.095 * side - self.phase)
        ford = 1 - _smooth((abs(along - self.length - 24) - 3) / 8)
        width = 3.8 + 1.3 * ford + 0.75 * sin(along * 0.079 - self.phase)
        transverse = abs(side - self.bend(along))
        # The channel rises to a spring and drains into a gravel fan below the lake.
        channel_dist = max(
            transverse - width,
            along - self.length - self.channel,
            -along - self.length - 29,
        )
        stream = channel_dist < shore
        distance = min(shore, channel_dist)
        rise = max(0.0, along - self.length) + min(0.0, along + self.length)
        level = self.elevation + 0.042 * rise
        if stream:
            depth = min(max(0.0, -distance) * 0.30, 0.90 - 0.68 * ford)
        else:
            depth = min(3.0, max(0.0, -distance) * 0.27)
        tangent = 0.2312 * cos(along * 0.068 + self.phase) + 0.2834 * cos(
            along * 0.109 - self.phase
        )
        return distance, level, depth, stream, tangent


@dataclass(frozen=True, slots=True)
class _Node:
    height: float
    water: float


_CORE_AXIS = tuple(v for v in _AXIS if -CORE <= v <= CORE)


def cell_triangles(x: int, z: int) -> tuple[tuple[tuple[float, float], ...], ...]:
    """Three-metre triangles, split at existing forest edge vertices for a watertight join."""
    s = STEP
    a, b, c, d = (x, z), (x, z + s), (x + s, z + s), (x + s, z)
    tris: list[tuple[tuple[float, float], ...]] = [(a, b, c), (a, c, d)]
    # A seam is a vertical or horizontal side of the core. A single triangle
    # touches each such side. Fan its smaller intervals from the opposite corner.
    if -CORE <= z < CORE and (x == CORE or x + s == -CORE):
        axis = x if x == CORE else x + s
        points: list[tuple[float, float]] = [
            (axis, u)
            for u in _CORE_AXIS[
                bisect_left(_CORE_AXIS, z) : bisect_right(_CORE_AXIS, z + s)
            ]
        ]
        if x == CORE:
            tris[:1] = [(lo, hi, c) for lo, hi in itertools.pairwise(points)]
        else:
            tris[1:] = [(a, hi, lo) for lo, hi in itertools.pairwise(points)]
    elif -CORE <= x < CORE and (z == CORE or z + s == -CORE):
        axis = z if z == CORE else z + s
        points = [
            (u, axis)
            for u in _CORE_AXIS[
                bisect_left(_CORE_AXIS, x) : bisect_right(_CORE_AXIS, x + s)
            ]
        ]
        if z == CORE:
            tris[1:] = [(lo, c, hi) for lo, hi in itertools.pairwise(points)]
        else:
            tris[:1] = [(a, lo, hi) for lo, hi in itertools.pairwise(points)]
    return tuple(tris)


class World:
    """One endless landscape. All world-space queries remain valid outside resident chunks."""

    def __init__(self, seed: int) -> None:
        self.seed = seed
        rng = Random(mix(seed, 0, 0, 490))
        self._offset = rng.uniform(-2700, 2700), rng.uniform(-2700, 2700)
        # Per-world caches avoid retaining discarded seeds in global method caches.
        self._node = lru_cache(maxsize=32768)(self._uncached_node)
        self.basin = lru_cache(maxsize=64)(self._basin)
        self._places = lru_cache(maxsize=64)(self._make_places)

    def _land(self, x: float, z: float) -> float:
        u, v = self._offset
        broad = value_noise(x / 148 + u, z / 148 + v)
        slope = value_noise(x / 49 + v, z / 49 - u)
        grit = value_noise(x / 14 - u, z / 14 + v)
        ridge = 1 - abs(value_noise(x / 215 - u, z / 227 - v))
        return 8 + 19 * broad + 6.8 * slope + 1.4 * grit + 17 * ridge * ridge

    @staticmethod
    def region(x: float, z: float) -> tuple[int, int]:
        return floor((x + REGION / 2) / REGION), floor((z + REGION / 2) / REGION)

    def _basin(self, rx: int, rz: int) -> Basin:
        rng = Random(mix(self.seed, rx, rz, 37))
        if rx == rz == 0:
            x, z = rng.uniform(126, 139), rng.uniform(-47, -31)
            bearing = rng.uniform(-0.30, 0.27)
        else:
            candidates = [
                (rx * REGION + rng.uniform(-53, 53), rz * REGION + rng.uniform(-51, 51))
                for _ in range(9)
            ]
            x, z = min(candidates, key=lambda p: self._land(*p))
            bearing = rng.uniform(0, tau)
        width, length = rng.uniform(18, 26), rng.uniform(26, 35)
        return Basin(
            x,
            z,
            width,
            length,
            sin(bearing),
            cos(bearing),
            self._land(x, z) - 2.0,
            rng.uniform(0, tau),
            rng.uniform(55, 72),
        )

    def _uncached_node(self, x: float, z: float) -> _Node:
        span = max(abs(x), abs(z))
        if span <= CORE:
            h = original_height(x, z)
            return _Node(h, creek_level(x, z, h))
        h = self._land(x, z)
        b = self.basin(*self.region(x, z))
        # Fast reject remote vertices before evaluating the channel's meanders.
        level = h - 3
        if abs(x - b.x) < 146 and abs(z - b.z) < 146:
            dist, water, depth, _, _ = b.fields(x, z)
            if dist < 25:
                shore = water - depth if dist <= 0 else water + 0.15 + 0.23 * dist
                h = shore + (h - shore) * _smooth((dist - 4) / 21)
                level = water if dist <= 6 else h - 3
        if span < CORE + 36:
            initial = original_height(
                min(CORE, max(-CORE, x)), min(CORE, max(-CORE, z))
            )
            blend = _smooth((span - CORE) / 36)
            h = initial + (h - initial) * blend
            level = min(level, h - (1 - blend) * 2) if blend < 0.93 else level
        return _Node(h, level)

    def node(self, x: float, z: float) -> _Node:
        return self._node(x, z)

    def _point(self, x: float, z: float) -> _Node:
        if max(abs(x), abs(z)) <= CORE:
            h = original_height(x, z)
            return _Node(h, creek_level(x, z, h))
        ix, iz = floor(x / STEP) * STEP, floor(z / STEP) * STEP
        u, v = (x - ix) / STEP, (z - iz) / STEP
        if ((ix == CORE or ix + STEP == -CORE) and -CORE <= iz < CORE) or (
            (iz == CORE or iz + STEP == -CORE) and -CORE <= ix < CORE
        ):
            for (ax, az), (bx, bz), (cx, cz) in cell_triangles(ix, iz):
                area = (bx - ax) * (cz - az) - (bz - az) * (cx - ax)
                wb = ((x - ax) * (cz - az) - (z - az) * (cx - ax)) / area
                wc = ((bx - ax) * (z - az) - (bz - az) * (x - ax)) / area
                wa = 1 - wb - wc
                if min(wa, wb, wc) >= -1.0e-8:
                    a, b, c = self._node(ax, az), self._node(bx, bz), self._node(cx, cz)
                    return _Node(
                        wa * a.height + wb * b.height + wc * c.height,
                        wa * a.water + wb * b.water + wc * c.water,
                    )
        a, c = self._node(ix, iz), self._node(ix + STEP, iz + STEP)
        if v >= u:
            b = self._node(ix, iz + STEP)
            return _Node(
                (1 - v) * a.height + (v - u) * b.height + u * c.height,
                (1 - v) * a.water + (v - u) * b.water + u * c.water,
            )
        d = self._node(ix + STEP, iz)
        return _Node(
            (1 - u) * a.height + v * c.height + (u - v) * d.height,
            (1 - u) * a.water + v * c.water + (u - v) * d.water,
        )

    def height_at(self, x: float, z: float) -> float:
        return self._point(x, z).height

    def water_at(self, x: float, z: float) -> WaterSample | None:
        p = self._point(x, z)
        if p.height + 1.0e-5 >= p.water:
            return None
        if max(abs(x), abs(z)) <= CORE:
            tangent = 5 / 14 * cos(z / 14) + 2.4 / 31 * cos(z / 31)
            return WaterSample(
                p.water,
                p.water - p.height,
                "stream",
                (-tangent / hypot(1, tangent), -1 / hypot(1, tangent)),
            )
        b = self.basin(*self.region(x, z))
        _, _, _, channel, angle = b.fields(x, z)
        norm = hypot(1, angle)
        flow = (
            (
                (-b.axis_x - b.axis_z * angle) / norm,
                (-b.axis_z + b.axis_x * angle) / norm,
            )
            if channel
            else (0.0, 0.0)
        )
        return WaterSample(
            p.water, p.water - p.height, "stream" if channel else "lake", flow
        )

    @property
    def first_lake(self) -> tuple[float, float]:
        b = self.basin(0, 0)
        return b.x, b.z

    @property
    def first_ford(self) -> tuple[float, float]:
        return self.basin(0, 0).ford

    @property
    def first_shore(self) -> tuple[float, float]:
        b = self.basin(0, 0)
        return b.point(-b.width - 4, 0)

    def habitat_at(self, x: float, z: float) -> str:
        rx, rz = self.region(x, z)
        b = self.basin(rx, rz)
        if (
            max(abs(x), abs(z)) > CORE
            and abs(x - b.x) < 128
            and abs(z - b.z) < 128
            and b.fields(x, z)[0] < 9
        ):
            return "shore"
        u, v = self._offset
        if value_noise(x / 47 - u, z / 47 + v) > 0.40:
            return "storm_gap"
        return "upland" if value_noise(x / 96 + u, z / 96 + v) > 0.06 else "old_growth"

    def water_proximity(self, x: float, z: float) -> float:
        if max(abs(x), abs(z)) <= CORE:
            if -72 <= z <= 24:
                return 1 - _smooth(abs(x - creek_axis(z)) / 19)
            return 0.0
        b = self.basin(*self.region(x, z))
        return 1 - _smooth(max(0.0, b.fields(x, z)[0]) / 30)

    def bank_distance(self, x: float, z: float) -> float:
        """Signed distance to the bank; negative in the bed and positive on dry ground."""
        if max(abs(x), abs(z)) <= CORE:
            return abs(x - creek_axis(z)) - 2.4 if -69 <= z <= 20 else 150.0
        b = self.basin(*self.region(x, z))
        if abs(x - b.x) > 138 or abs(z - b.z) > 138:
            return 150.0
        return b.fields(x, z)[0]

    def _make_places(self, rx: int, rz: int) -> tuple[Discovery, ...]:
        b = self.basin(rx, rz)
        rng = Random(mix(self.seed, rx, rz, 546))
        adjectives = (
            "Amber",
            "Copper",
            "Silver",
            "Blue",
            "White",
            "Red",
            "Still",
            "Hidden",
            "Long",
            "Twin",
            "Upper",
            "Low",
            "Rust",
            "Sable",
            "Golden",
            "Grey",
        )
        nouns = (
            "Heron",
            "Cedar",
            "Alder",
            "Raven",
            "Otter",
            "Willow",
            "Fir",
            "Wren",
            "Elk",
            "Fox",
            "Kingfisher",
            "Spruce",
            "Grouse",
            "Badger",
            "Owl",
            "Salmon",
        )
        prefix = adjectives[
            (mix(self.seed, 0, 0, 311) + rx * 3 + rz * 5) % len(adjectives)
        ]

        def name(label: str) -> str:
            return f"{prefix} {rng.choice(nouns)} {label}"

        shore = b.point(-b.width - 4, 0)
        places = [
            Discovery(f"{rx},{rz}/{kind}", name(label), *coords, kind)
            for kind, label, coords in (
                ("lake", "Lake", shore),
                ("ford", "Ford", b.ford),
            )
        ]
        candidates = [
            (
                rx * REGION + gx + rng.uniform(-7, 7),
                rz * REGION + gz + rng.uniform(-7, 7),
            )
            for gx in range(-144, 145, 24)
            for gz in range(-144, 145, 24)
        ]
        for kind, label, biome in (
            ("grove", "Grove", "old_growth"),
            ("clearing", "Clearing", "storm_gap"),
            ("outcrop", "Crag", "upland"),
        ):
            choices = []
            matching = []
            for index, p in enumerate(candidates):
                if index % 24 == 0:
                    yield_stream()
                if max(abs(p[0]), abs(p[1])) <= 82 or b.fields(*p)[0] <= 14:
                    continue
                if any(hypot(p[0] - d.x, p[1] - d.z) <= 38 for d in places):
                    continue
                choices.append(p)
                if self.habitat_at(*p) == biome:
                    matching.append(p)
            if kind == "outcrop":
                pos = max(matching or choices, key=lambda p: self._land(*p))
            else:
                pos = rng.choice(matching or choices)
            places.append(Discovery(f"{rx},{rz}/{kind}", name(label), *pos, kind))
        return tuple(places)

    def nearby_discoveries(
        self, x: float, z: float, radius: float = 180
    ) -> tuple[Discovery, ...]:
        left, bottom = self.region(x - radius, z - radius)
        right, top = self.region(x + radius, z + radius)
        return tuple(
            d
            for rz in range(bottom, top + 1)
            for rx in range(left, right + 1)
            for d in self._places(rx, rz)
            if hypot(d.x - x, d.z - z) <= radius
        )

    def discovery_at(self, x: float, z: float) -> Discovery | None:
        candidates = self.nearby_discoveries(x, z, 10)
        return min(candidates, key=lambda d: hypot(d.x - x, d.z - z), default=None)
