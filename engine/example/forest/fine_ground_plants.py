"""Curved grass tussocks, wood sorrel and fruitless bilberry on the near ground."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from math import cos, hypot, sin, tau
from pathlib import Path
from random import Random
from struct import Struct

from engine.assets import TextureData, load_png
from engine.geometry import Position, Transform
from engine.scene import SceneObject

from .fieldstones import earth_reveal
from .layout import HOLLOW_FIR, RECORDER_POSITIONS
from .stream_mesh import PreparedMesh
from .stream_pacing import yield_stream
from .terrain import trail_distance, value_noise
from .weather import ForestMaterial
from .wilderness import CHUNK, CORE, World, mix

_LAYOUT = Struct("=11f")
_MATERIAL = ForestMaterial(kind="leaf", casts=False, mip_sheet="fine_ground_mips.png")
_GRASS, _PANICLE, _SORREL, _BILBERRY, _SWARD, _SHADE, _BLADE, _STRAW = range(8)
type Vertex = tuple[
    float, float, float, float, float, float, float, float, float, float, float
]


@cache
def _texture() -> TextureData:
    return load_png(Path(__file__).with_name("assets") / "fine_ground.png")


def _uv(slot: int, u: float, v: float) -> tuple[float, float]:
    # Each 512-pixel cell is protected by a transparent gutter.
    return ((slot % 4 + (5 + 502 * u) / 512) / 4, (slot // 4 + (5 + 502 * v) / 512) / 2)


class _Crown:
    def __init__(self) -> None:
        self.vertices: list[Vertex] = []
        self.indices: list[int] = []
        self.feet: list[tuple[int, float, float]] = []

    def leaf(
        self,
        x: float,
        z: float,
        yaw: float,
        h: float,
        w: float,
        lean: float,
        slot: int,
        r: Random,
    ) -> None:
        """A curved, twisting tuft, twig or blade. The narrow blades end in a single vertex."""
        blade = slot in (_BLADE, _STRAW)
        first = len(self.vertices)
        self.feet.append((first, x, z))
        twist = r.uniform(-0.76, 0.76)
        droop = r.uniform(0.74, 0.99) if blade else r.uniform(0.81, 0.98)
        arch = r.uniform(0.20, 0.35)
        warm = r.uniform(0.90, 1.05)
        flip = r.random() < 0.5
        dx, dz = cos(yaw), sin(yaw)
        rows = (0.0, 0.43, 0.77, 1.0) if blade else (0.0, 0.52, 1.0)
        for j, t in enumerate(rows):
            # Bending accelerates toward the end, while the lower stem stays erect.
            midx, midz = x + dx * lean * t * t, z + dz * lean * t * t
            y = -0.012 + h * (droop * t + arch * sin(t * 3.14159))
            theta = yaw + twist * t
            radius = w * ((1.0 - t) ** 0.69 if blade else 0.89 + 0.17 * sin(t * 2.8))
            pigment = 0.63 + 0.37 * t**0.57
            tip = blade and j == len(rows) - 1
            for sign in (0,) if tip else (-1, 1):
                u = (1 - sign if flip else 1 + sign) * 0.5
                uv = _uv(slot, u, 1 - t)
                nx = -dx * (0.40 - 0.15 * t) - sin(theta) * sign * 0.38
                nz = -dz * (0.40 - 0.15 * t) + cos(theta) * sign * 0.38
                ny = 0.71 + 0.25 * t
                normal = 1 / hypot(nx, ny, nz)
                self.vertices.append(
                    (
                        midx - sin(theta) * sign * radius,
                        y,
                        midz + cos(theta) * sign * radius,
                        pigment * warm,
                        pigment,
                        pigment * (0.93 + 0.05 * (1 - t)),
                        *uv,
                        nx * normal,
                        ny * normal,
                        nz * normal,
                    )
                )
            if j:
                base = first + (j - 1) * 2
                self.indices.extend((base, base + 2, base + 1))
                if not tip:
                    self.indices.extend((base + 1, base + 2, base + 3))


@cache
def _crown(kind: str, variant: int) -> _Crown:
    if kind == "sward":
        return _sward(variant)
    code = ("meadow", "verge", "shade", "sorrel", "bilberry").index(kind)
    r = Random(80375 + variant * 337 + code * 7927)
    out = _Crown()
    orientation = r.random() * tau
    # Several separate basal crowns make one irregular colony. Their spacing,
    # rotation, height and leaf architecture vary independently.
    feet = {"meadow": 4, "verge": 4, "shade": 3, "sorrel": 5, "bilberry": 3}[kind]
    for j in range(feet):
        a = orientation + j * 2.39996 + r.uniform(-0.52, 0.52)
        reach = 0.0 if j == 0 else r.uniform(0.17, 0.69)
        x, z = cos(a) * reach, sin(a) * reach
        face = r.random() * tau
        height = r.uniform(0.67, 1.21)
        if kind in ("meadow", "verge", "shade"):
            h = {"meadow": 0.44, "verge": 0.31, "shade": 0.18}[kind] * height
            for k in range(2):
                a = face + k * r.uniform(1.0, 2.2)
                slot = (
                    _SWARD
                    if k == 0 and kind != "shade"
                    else _GRASS
                    if kind != "shade"
                    else _SHADE
                )
                out.leaf(
                    x,
                    z,
                    a,
                    h * r.uniform(0.77, 1.13),
                    h * r.uniform(0.51, 0.85),
                    h * r.uniform(0.15, 0.62),
                    slot,
                    r,
                )
            if j in (0, 2):
                for k in range(3):
                    a = face + 1.95 * k + r.uniform(-0.51, 0.51)
                    # Flat blades twist and taper independently of the photographed fans.
                    out.leaf(
                        x + 0.023 * cos(a),
                        z + 0.023 * sin(a),
                        a,
                        h * r.uniform(0.73, 1.23),
                        r.uniform(0.004, 0.011),
                        h * r.uniform(0.30, 1.04),
                        _STRAW if k == 2 and variant % 3 == 0 else _BLADE,
                        r,
                    )
            if kind == "meadow" and (j + variant) % 3 == 0:
                out.leaf(
                    x,
                    z,
                    face + 1.4,
                    h * r.uniform(1.22, 1.48),
                    h * 0.23,
                    h * 0.22,
                    _PANICLE,
                    r,
                )
        elif kind == "sorrel":
            for k in range(2):
                a = face + k * 1.8
                h = r.uniform(0.105, 0.19) * height
                out.leaf(
                    x,
                    z,
                    a,
                    h,
                    h * r.uniform(0.58, 0.88),
                    h * r.uniform(0.42, 0.82),
                    _SORREL,
                    r,
                )
        else:
            for k in range(3):
                a = face + k * 2.399 + r.uniform(-0.42, 0.42)
                h = r.uniform(0.17, 0.34) * height
                out.leaf(
                    x,
                    z,
                    a,
                    h,
                    h * r.uniform(0.35, 0.56),
                    h * r.uniform(0.47, 0.94),
                    _BILBERRY,
                    r,
                )
    return out


def _sward(variant: int) -> _Crown:
    """A continuous part of a grass bed, several metres across at shin height."""
    rng = Random(43989 + variant * 2917)
    out = _Crown()
    heading = rng.uniform(0, tau)
    # Large photographed multi-tuft fans fill the space between basal crowns.
    # The asymmetric footprint overlaps neighbouring colonies. The faces arc
    # towards several headings, so a grazing view sees many separate blades.
    for j in range(12):
        a = heading + 2.39996 * j + rng.uniform(-0.39, 0.39)
        distance = 1.38 * ((j + 0.20) / 12) ** 0.53
        x, z = cos(a) * distance, sin(a) * distance
        face = a + rng.uniform(-1.51, 1.51)
        h = rng.uniform(0.34, 0.59)
        out.leaf(
            x,
            z,
            face,
            h,
            rng.uniform(0.40, 0.66),
            h * rng.uniform(0.22, 0.60),
            _SWARD,
            rng,
        )
        if j in (1, 6, 8):
            out.leaf(
                x,
                z,
                face + 1.81,
                h * 1.10,
                rng.uniform(0.15, 0.25),
                0.17,
                _PANICLE,
                rng,
            )
        if j in (0, 3, 7, 9):
            out.leaf(
                x + 0.07,
                z - 0.04,
                face + 1.20,
                h * rng.uniform(1.03, 1.31),
                rng.uniform(0.010, 0.017),
                h * rng.uniform(0.46, 1.02),
                _STRAW if j == 9 else _BLADE,
                rng,
            )
    return out


@dataclass(frozen=True, slots=True)
class _Planting:
    x: float
    z: float
    y: float
    slope_x: float
    slope_z: float
    kind: str
    variant: int
    yaw: float
    size: float
    tint: float


def _plantings(world: World, cx: int, cz: int) -> Iterator[_Planting]:
    # Every near 48 m tile owns a jittered grid. Broad pockets leave exposed
    # woodland earth and coherent fallow lanes between much denser colonies.
    x0, z0 = CHUNK * cx, CHUNK * cz
    r = Random(mix(world.seed, cx, cz, 27331))
    count = 26
    step = CHUNK / count
    seed_phase = (world.seed % 977) * 0.086
    core_tile = max(abs(x0 + CHUNK / 2), abs(z0 + CHUNK / 2)) < CORE + CHUNK / 2
    # A named storm clearing already reserves open sky above its centre.
    # These sheltered dry meadows follow that usable opening in each region.
    clearings = tuple(
        p
        for p in world.nearby_discoveries(x0 + CHUNK / 2, z0 + CHUNK / 2, 64)
        if p.kind == "clearing"
    )
    lake = world.basin(0, 0)
    lx, lz = lake.point(lake.width + 12, 0.05 * lake.length)
    near_lake = abs(x0 + CHUNK / 2 - lx) < 54 and abs(z0 + CHUNK / 2 - lz) < 54
    for j in range(count):
        yield_stream()
        for i in range(count):
            x = x0 + (i + r.uniform(0.10, 0.90)) * step
            z = z0 + (j + r.uniform(0.10, 0.90)) * step
            core = core_tile and max(abs(x), abs(z)) <= CORE
            path = trail_distance(x, z) if core else 1000.0
            if path < 2.05 or (
                core and any(hypot(x - u, z - v) < 2.05 for u, v in RECORDER_POSITIONS)
            ):
                continue
            if core and hypot(x - HOLLOW_FIR[0], z - HOLLOW_FIR[1]) < 2.45:
                continue
            habitat = world.habitat_at(x, z)
            cover = value_noise(x / 6.3 + seed_phase, z / 7.1 - 17)
            broad = value_noise(x / 17.5 - 8, z / 14.6 + seed_phase)
            sunny = habitat in ("storm_gap", "shore")
            verge = core and path < 8.8
            sward = False
            if not core:
                opening = any(
                    ((x - p.x) / 18) ** 2 + ((z - p.z) / 22) ** 2 < 1 for p in clearings
                )
                bench = False
                if near_lake:
                    rx, rz = x - lx, z - lz
                    u = (rx * lake.axis_z - rz * lake.axis_x) / 13.5
                    v = (rx * lake.axis_x + rz * lake.axis_z) / 25.0
                    bench = u * u + v * v < 1 and world.bank_distance(x, z) > 3.3
                sward = (
                    opening
                    or bench
                    or (
                        sunny
                        and cover + 0.38 * broad > 0.08
                        and world.bank_distance(x, z) > 3.3
                    )
                )
            # The trailhead opening and bends admit more light than deep stands.
            spring_light = verge and (z < -27 or broad > 0.08)
            if sward:
                # Bare-earth lanes run through the beds as continuous shapes.
                # Away from the lanes, the grass fills the spaces between cells.
                lane = abs(
                    value_noise(x / 5.1 + 3.7, z / 6.3 - seed_phase) + 0.32 * broad
                )
                density = 0.13 + 0.85 * min(1.0, max(0.0, (lane - 0.045) / 0.169))
                grass = "sward"
            elif sunny or spring_light:
                density = 0.62 + 0.57 * cover + 0.27 * broad
                grass = "meadow"
            elif verge:
                density = 0.74 + 0.49 * cover + 0.16 * broad
                grass = "verge"
            elif habitat == "upland":
                density = 0.43 + 0.57 * cover + 0.25 * broad
                grass = "verge"
            else:
                density = 0.33 + 0.56 * cover + 0.22 * broad
                grass = "shade"
            reveal = earth_reveal(world, x, z)
            density *= max(0.0, 1.0 - 1.42 * reveal)
            if r.random() > density or world.water_at(x, z) is not None:
                continue
            xground = world.height_at
            y = xground(x, z)
            gx = xground(x + 0.42, z) - y
            gz = xground(x, z + 0.42) - y
            slope = hypot(gx, gz) / 0.42
            if slope > 0.88 or (slope > 0.56 and r.random() < 0.66):
                continue
            chance = r.random()
            if grass == "sward":
                kind = "sorrel" if chance < 0.032 else "sward"
            elif grass == "meadow":
                kind = (
                    "sorrel"
                    if chance < 0.10
                    else "bilberry"
                    if chance < 0.14
                    else grass
                )
            else:
                kind = (
                    "sorrel"
                    if chance < 0.27
                    else "bilberry"
                    if chance < 0.41
                    else grass
                )
            scale = (
                r.uniform(0.94, 1.17) if kind == "sward" else r.uniform(0.74, 1.22)
            ) * (0.87 if path < 2.75 else 1.0)
            yield _Planting(
                x,
                z,
                y,
                gx / 0.42,
                gz / 0.42,
                kind,
                r.randrange(12),
                r.random() * tau,
                scale,
                r.uniform(1.07, 1.22) if kind == "sward" else r.uniform(0.83, 1.04),
            )


class _Sector:
    def __init__(self) -> None:
        self.data = bytearray()
        self.indices: list[int] = []
        self.bounds = (float("inf"),) * 3 + (-float("inf"),) * 3

    def add(self, site: _Planting, left: float, south: float, world: World) -> None:
        crown = _crown(site.kind, site.variant)
        offset = len(self.data) // _LAYOUT.size
        self.indices.extend(i + offset for i in crown.indices)
        co, si = cos(site.yaw) * site.size, sin(site.yaw) * site.size
        nc, ns = cos(site.yaw), sin(site.yaw)
        x, z = site.x - left, site.z - south
        # The wide swards often cross a terrain triangle diagonal. Anchor each
        # constituent tuft at its real walking height, keeping leaves attached
        # when an eroded bank turns more steeply than the colony centre.
        feet = iter(crown.feet) if site.kind == "sward" else iter(())
        stop, fx, fz = next(feet, (-1, 0.0, 0.0))
        lift = low = high = 0.0
        for i, (vx, vy, vz, r, g, b, u, v, nx, ny, nz) in enumerate(crown.vertices):
            if i == stop:
                bx, bz = co * fx + si * fz, co * fz - si * fx
                lift = (
                    world.height_at(site.x + bx, site.z + bz)
                    - site.y
                    - bx * site.slope_x
                    - bz * site.slope_z
                )
                low, high = min(low, lift), max(high, lift)
                stop, fx, fz = next(feet, (-1, 0.0, 0.0))
            dx, dz = co * vx + si * vz, co * vz - si * vx
            self.data.extend(
                _LAYOUT.pack(
                    x + dx,
                    site.y
                    + lift
                    + dx * site.slope_x
                    + dz * site.slope_z
                    + site.size * vy,
                    z + dz,
                    r * site.tint,
                    g * site.tint,
                    b * site.tint,
                    u,
                    v,
                    nc * nx + ns * nz,
                    ny,
                    nc * nz - ns * nx,
                )
            )
        xa, ya, za, xb, yb, zb = self.bounds
        reach = (2.37 if site.kind == "sward" else 1.76) * site.size
        vertical = reach * hypot(site.slope_x, site.slope_z)
        self.bounds = (
            min(xa, x - reach),
            min(ya, site.y + low - vertical - 0.05),
            min(za, z - reach),
            max(xb, x + reach),
            max(yb, site.y + high + vertical + 1.05),
            max(zb, z + reach),
        )


def fine_ground_plants(
    world: World,
    cx: int,
    cz: int,
    anchor: Transform,
    stones: tuple[tuple[float, float, float], ...] = (),
) -> tuple[SceneObject, ...]:
    """Bake four 24 m culling sectors only while the parent tile has near detail."""
    x0, z0 = CHUNK * cx, CHUNK * cz
    sectors = [_Sector() for _ in range(4)]
    for site in _plantings(world, cx, cz):
        yield_stream()
        if any(
            (site.x - u) ** 2 + (site.z - v) ** 2 < (radius + 0.18) ** 2
            for u, v, radius in stones
        ):
            continue
        key = int(site.x - x0 >= CHUNK / 2) + 2 * int(site.z - z0 >= CHUNK / 2)
        sectors[key].add(site, x0, z0, world)
    return tuple(
        SceneObject(
            position=Position(),
            transform=anchor,
            mesh=PreparedMesh.from_packed(bytes(q.data), q.indices, q.bounds),
            texture=_texture(),
            material=_MATERIAL,
        )
        for q in sectors
        if q.indices
    )
