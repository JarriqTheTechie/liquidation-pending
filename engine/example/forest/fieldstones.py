"""Glacial fieldstone shoulders, moss mantles and fruiting fungi beside woodland gaps."""

from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from math import cos, floor, hypot, sin, tau
from random import Random
from struct import Struct

from .creek_bars import Bar, bars
from .layout import HOLLOW_FIR, RECORDER_POSITIONS, TRAIL, trail_offset
from .source_assets.wilderness_mesh import uv
from .stream_mesh import PreparedMesh
from .stream_pacing import yield_stream
from .terrain import trail_distance, value_noise
from .wilderness import CHUNK, CORE, World, mix


@dataclass(frozen=True, slots=True)
class _Shoulder:
    x: float
    z: float
    along_x: float
    along_z: float
    size: float
    seed: int
    moss: float

    def reveal(self, x: float, z: float) -> float:
        dx, dz = x - self.x, z - self.z
        if max(abs(dx), abs(dz)) > 6.5 * self.size:
            return 0.0
        along = (dx * self.along_x + dz * self.along_z) / self.size
        across = (dz * self.along_x - dx * self.along_z) / self.size
        if abs(along) >= 5.1:
            return 0.0
        center = 1.64 + 0.43 * sin(along * 0.8 + (self.seed % 9)) + 0.18 * along
        width = (1 - (along / 5.2) ** 2) * 1.12
        if width <= 0.05:
            return 0.0
        mask = max(0.0, 1 - abs(across - center) / width)
        return mask * mask * (3 - 2 * mask)


def _trail_bank(
    index: int, side: float, along: float, size: float, seed: int
) -> _Shoulder:
    x, z = trail_offset(index, side, along)
    dx, dz = (
        TRAIL[index][0] - TRAIL[index - 1][0],
        TRAIL[index][1] - TRAIL[index - 1][1],
    )
    norm = hypot(dx, dz) * (1 if side > 0 else -1)
    return _Shoulder(x, z, dx / norm, dz / norm, size, seed, 0.84)


# Alternate the near and far shoulders as the player rounds the first bend.
_TRAIL_BANKS = (
    _trail_bank(1, 4.2, 2.8, 0.79, 419),
    _trail_bank(2, -4.2, -1.1, 0.90, 241),
    _trail_bank(3, 4.2, -8.2, 1.04, 907),
    _trail_bank(3, -4.0, 2.0, 1.10, 183),
    _trail_bank(4, -4.8, -2.1, 0.83, 613),
    _trail_bank(5, 4.9, -2.6, 0.88, 729),
)
_CELL = 24


@lru_cache(maxsize=384)
def _backcountry(seed: int, ix: int, iz: int) -> _Shoulder | None:
    rng = Random(mix(seed, ix, iz, 5615))
    if rng.random() > 0.48:
        return None
    x, z = (
        _CELL * (ix + rng.uniform(0.35, 0.65)),
        _CELL * (iz + rng.uniform(0.35, 0.65)),
    )
    if max(abs(x), abs(z)) < CORE + 8:
        return None
    yaw = rng.uniform(0, tau)
    return _Shoulder(
        x,
        z,
        cos(yaw),
        sin(yaw),
        rng.uniform(0.72, 1.08),
        mix(seed, ix, iz, 712),
        rng.uniform(0.43, 0.84),
    )


def earth_reveal(world: World, x: float, z: float) -> float:
    """Fraction of exposed duff along a sheltered run beside a stony shoulder."""
    if max(abs(x), abs(z)) <= CORE + 2:
        if not (-32 < x < 14 and -47 < z < 11):
            return 0.0
        return max(p.reveal(x, z) for p in _TRAIL_BANKS)
    group = _backcountry(world.seed, floor(x / _CELL), floor(z / _CELL))
    return group.reveal(x, z) if group else 0.0


@dataclass(frozen=True, slots=True)
class _Stone:
    x: float
    z: float
    radius: float
    width: float
    height: float
    yaw: float
    moss: float
    seed: int


@dataclass(frozen=True, slots=True)
class _Colony:
    x: float
    z: float
    seed: int
    scale: float


@dataclass(frozen=True, slots=True)
class StoneField:
    stones: tuple[_Stone, ...]
    fungi: tuple[_Colony, ...]
    obstacles: tuple[tuple[float, float, float], ...]


def field_layout(
    world: World,
    cx: int,
    cz: int,
    trunks: tuple[tuple[float, float, float], ...],
    wood: tuple[tuple[float, float], ...],
) -> StoneField:
    x0, z0 = cx * CHUNK, cz * CHUNK
    groups = [
        p
        for p in _TRAIL_BANKS
        if x0 - 6 <= p.x < x0 + CHUNK + 6 and z0 - 6 <= p.z < z0 + CHUNK + 6
    ]
    for i in range(cx * 2, cx * 2 + 2):
        for j in range(cz * 2, cz * 2 + 2):
            p = _backcountry(world.seed, i, j)
            if (
                p
                and world.bank_distance(p.x, p.z) > 5
                and world.habitat_at(p.x, p.z) != "storm_gap"
            ):
                groups.append(p)
    stones: list[_Stone] = []
    fungi = []
    for p in groups:
        yield_stream()
        rng = Random(p.seed)
        bearing = rng.uniform(0, tau)
        opening = rng.randint(1, 5)
        first = len(stones)
        # One fractured ridge with two overlapping rows, tapering to a handful of splinters.
        for k in range(14):
            row, col = divmod(k, 7)
            if row and col == opening:
                continue
            along = ((col - 3) * 0.91 + rng.uniform(-0.38, 0.38) + row * 0.35) * p.size
            side = (
                (row - 0.5) * 0.96
                + rng.uniform(-0.44, 0.44)
                + 0.56 * sin(0.92 * along + bearing)
            ) * p.size
            x, z = (
                p.x + along * p.along_x - side * p.along_z,
                p.z + along * p.along_z + side * p.along_x,
            )
            girth = min(
                0.65, p.size * rng.uniform(0.48, 0.71) * (1 - 0.27 * abs(col - 3) / 3)
            )
            if col in (0, 6) and rng.random() < 0.63:
                girth *= rng.uniform(0.48, 0.81)
            width = girth * rng.uniform(0.65, 1.02)
            height = girth * rng.uniform(0.72, 1.43) * (0.88 if row else 1.0)
            if max(abs(x), abs(z)) <= CORE + 4 and (
                trail_distance(x, z) < 1.64 + girth
                or hypot(x - HOLLOW_FIR[0], z - HOLLOW_FIR[1]) < 2.70 + girth
                or any(
                    hypot(x - xx, z - zz) < 2.05 + girth
                    for xx, zz in RECORDER_POSITIONS
                )
            ):
                continue
            if any(hypot(x - xx, z - zz) < r + girth * 0.73 for xx, zz, r in trunks):
                continue
            if world.water_at(x, z) is not None:
                continue
            dx = world.height_at(x + 0.5, z) - world.height_at(x - 0.5, z)
            dz = world.height_at(x, z + 0.5) - world.height_at(x, z - 0.5)
            if hypot(dx, dz) > 0.88:
                continue
            wet = p.moss * (0.70 + 0.3 * rng.random()) * (0.84 if dx - dz > 0.3 else 1)
            stone = _Stone(
                x,
                z,
                girth,
                width,
                height,
                rng.uniform(0, tau),
                wet,
                rng.getrandbits(32),
            )
            stones.append(stone)
        if len(stones) - first >= 3:
            for s in rng.sample(
                stones[first:], k=min(rng.randint(1, 3), len(stones) - first)
            ):
                # Fruit at the cool foot of the cap, beyond the stone's contact lip.
                a = rng.uniform(0.3, 2.3)
                x, z = (
                    s.x + cos(a) * (s.radius + 0.19),
                    s.z + sin(a) * (s.radius + 0.19),
                )
                if world.water_at(x, z) is None and (
                    max(abs(x), abs(z)) > CORE or trail_distance(x, z) > 1.75
                ):
                    fungi.append(
                        _Colony(x, z, rng.getrandbits(32), rng.uniform(0.79, 1.15))
                    )
    for x, z in wood:
        rng = Random(mix(world.seed, round(x * 40), round(z * 40), 2441))
        if rng.random() < 0.31 and world.habitat_at(x, z) in ("old_growth", "shore"):
            dx, dz = rng.uniform(-0.65, 0.65), rng.uniform(-0.65, 0.65)
            if world.water_at(x + dx, z + dz) is None:
                fungi.append(_Colony(x + dx, z + dz, rng.getrandbits(32), 0.80))
    stones = [s for s in stones if x0 <= s.x < x0 + CHUNK and z0 <= s.z < z0 + CHUNK]
    fungi = [p for p in fungi if x0 <= p.x < x0 + CHUNK and z0 <= p.z < z0 + CHUNK]
    discs = tuple(
        (s.x, s.z, min(s.radius, s.width) * 0.86) for s in stones if s.height >= 0.21
    )
    return StoneField(tuple(stones), tuple(fungi), discs)


type _Point = tuple[float, float, float]
type _RGB = tuple[float, float, float]
_VERTEX = Struct("=11f")


class _Builder:
    def __init__(self, x0: int, z0: int) -> None:
        self.x0, self.z0 = x0, z0
        self.data = bytearray()
        self.indices: list[int] = []
        self.low = [float("inf")] * 3
        self.high = [-float("inf")] * 3

    def face(
        self,
        corners: tuple[_Point, ...],
        material: str,
        rgb: _RGB,
        uvs: tuple[tuple[float, float], ...],
        corner_colors: tuple[_RGB, ...] = (),
        corner_normals: tuple[_Point, ...] = (),
    ) -> None:
        # Order faces toward the light. Flat normals retain fractured rock planes.
        a, b, c = corners[:3]
        bx, by, bz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        cx, cy, cz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx, ny, nz = by * cz - bz * cy, bz * cx - bx * cz, bx * cy - by * cx
        mag = hypot(nx, ny, nz)
        if mag < 1e-8:
            return
        nx, ny, nz = nx / mag, ny / mag, nz / mag
        start = len(self.data) // _VERTEX.size
        for k, ((x, y, z), (s, t)) in enumerate(zip(corners, uvs, strict=True)):
            p = x - self.x0, y, z - self.z0
            for i, v in enumerate(p):
                self.low[i] = min(v, self.low[i])
                self.high[i] = max(v, self.high[i])
            u, v = uv(material, s, t)
            color = corner_colors[k] if corner_colors else rgb
            if corner_normals:
                vx, vy, vz = corner_normals[k]
                vx, vy, vz = (
                    0.66 * vx + 0.34 * nx,
                    0.66 * vy + 0.34 * ny,
                    0.66 * vz + 0.34 * nz,
                )
                n = hypot(vx, vy, vz) or 1.0
                normal = vx / n, vy / n, vz / n
            else:
                normal = nx, ny, nz
            self.data.extend(_VERTEX.pack(*p, *color, u, v, *normal))
        self.indices.extend((start, start + 1, start + 2))
        if len(corners) == 4:
            self.indices.extend((start, start + 2, start + 3))

    def finish(self) -> PreparedMesh | None:
        if not self.indices:
            return None
        x, y, z = self.low
        xx, yy, zz = self.high
        return PreparedMesh.from_packed(
            bytes(self.data), self.indices, (x, y, z, xx, yy, zz)
        )


def _stone_mesh(mesh: _Builder, world: World, s: _Stone, distant: bool = False) -> None:
    """One fractured, weathered surface. The moss/stone boundary is inside the texture."""
    rng = Random(s.seed)
    phase = rng.uniform(0, tau)
    cs, ss = cos(s.yaw), sin(s.yaw)
    wet = s.moss * rng.uniform(0.67, 1.17)
    bare = wet < 0.42 or rng.random() < 0.13
    center_y = world.height_at(s.x, s.z)
    gx = world.height_at(s.x + 0.5, s.z) - world.height_at(s.x - 0.5, s.z)
    gz = world.height_at(s.x, s.z + 0.5) - world.height_at(s.x, s.z - 0.5)
    # Weathered blocks lean independently within the local bedding plane.
    crest_x = s.radius * (0.27 * cos(phase) - 0.22 * gx)
    crest_z = s.width * (0.27 * sin(phase) - 0.22 * gz)
    incline = rng.uniform(0.21, 0.46)
    joint = rng.uniform(0.68, 0.93)
    n = 6 if distant else rng.choice((8, 9, 10))
    outline = []
    for i in range(n):
        a = tau * (i + rng.uniform(-0.21, 0.21)) / n
        ax, az = cos(a), sin(a)
        dx = (
            s.radius
            * (1 if ax >= 0 else -1)
            * abs(ax) ** joint
            * rng.uniform(0.81, 1.08)
        )
        dz = (
            s.width
            * (1 if az >= 0 else -1)
            * abs(az) ** joint
            * rng.uniform(0.83, 1.07)
        )
        outline.append((dx * cs - dz * ss, dx * ss + dz * cs, ax, az))

    pts: list[_Point] = []
    tints: list[_RGB] = []
    verts: list[_Point] = []
    rows = []
    tile = "granite" if bare else "moss_granite"

    def add(
        x: float, y: float, z: float, band_height: float, ax: float, az: float
    ) -> int:
        # Feathered grain and broad scoured patches are baked into moss_granite.
        # Both the bare areas of the crown and the isolated tongues down its sides
        # sample that same atlas cell. Changes in light do not expose a second mesh.
        curl = 0.35 * sin(3.1 * ax + 1.3 * az + phase) + 0.23 * sin(
            4.9 * az - 2.7 * ax - phase
        )
        cool_fissure = max(0.0, cos(phase + 1.4) * ax + sin(phase + 1.4) * az) ** 3
        noise = value_noise((x + 3.4) * 3.8, (z - 2.1) * 3.8)
        mask = (
            0.57
            + 0.33 * (1 - band_height)
            + 0.37 * (0.68 - wet)
            - 0.53 * curl
            - 0.21 * cool_fissure
            - 0.15 * noise
        )
        if not bare and band_height > 0.16 and mask < 0.43:
            y += min(0.012, 0.045 * (0.43 - mask)) * s.radius / 0.5
        light = min(1.0, 0.59 + 0.39 * min(1, band_height * 2.7) + 0.04 * noise)
        pts.append((x, y, z))
        lichen = 0 if bare else max(0.0, min(1.0, (0.56 - mask) * 3.0))
        tints.append(
            (light * (0.99 - 0.06 * lichen), light, light * (0.96 - 0.12 * lichen))
        )
        verts.append((0, 0, 0))
        return len(pts) - 1

    for band in (0, 2) if distant else (0, 1, 2, 3):
        row = []
        for dx, dz, ax, az in outline:
            tilt = cos(phase) * ax + sin(phase) * az
            frac = (0, 0.37, 0.69, 0.92)[band]
            rad = (0.86, 1.0, 0.67, 0.29)[band]
            rad *= 1 + 0.14 * tilt * frac + rng.uniform(-0.055, 0.055)
            x = s.x + dx * rad + crest_x * frac
            z = s.z + dz * rad + crest_z * frac
            terrain = world.height_at(x, z)
            if band == 0:
                y = terrain - s.radius * rng.uniform(0.12, 0.17)
            else:
                frac += incline * tilt * (1 if band == 2 else 0.59) + rng.uniform(
                    -0.075, 0.075
                )
                frac = max(0.10, min(1.08, frac))
                grade = gx * (x - s.x) + gz * (z - s.z)
                y = (
                    terrain
                    + (center_y + 0.70 * grade - terrain) * min(0.8, frac)
                    + s.height * frac
                )
            row.append(add(x, y, z, frac, ax * rad, az * rad))
        rows.append(row)
    crown = add(
        s.x + crest_x,
        center_y + s.height + 0.7 * (crest_x * gx + crest_z * gz),
        s.z + crest_z,
        1.0,
        0.0,
        0.0,
    )
    # Project each triangle onto its most face-on plane in rock space. All
    # three charts have identical scale in metres, including steep shoulders.
    # Fit the complete block in its atlas cell once; per-corner clamping can
    # collapse the UV determinant and stretch a single scanline across a face.
    local = [
        (
            (x - s.x) * cs + (z - s.z) * ss,
            y - center_y,
            -(x - s.x) * ss + (z - s.z) * cs,
        )
        for x, y, z in pts
    ]
    low = tuple(min(p[i] for p in local) for i in range(3))
    high = tuple(max(p[i] for p in local) for i in range(3))
    scale = 0.88 / max(high[i] - low[i] for i in range(3))

    def chart(i: int, sign: float, preferred_center: float) -> list[float]:
        a, b = sorted((sign * low[i] * scale, sign * high[i] * scale))
        shift = max(0.04 - a, min(0.96 - b, preferred_center - (a + b) * 0.5))
        return [p[i] * scale * sign + shift for p in local]

    ux_chart = chart(0, 1, 0.5)
    uz_chart = chart(2, 1, 0.5)
    side_v = chart(1, -1, 0.69 - 0.13 * wet)
    top_v = chart(2, 1, 0.52 - 0.10 * wet)
    planes = ((uz_chart, side_v), (ux_chart, top_v), (ux_chart, side_v))
    faces: list[tuple[int, int, int]] = []
    for i in range(n):
        k = (i + 1) % n
        for lower, upper in pairwise(rows):
            faces.extend(
                ((lower[i], upper[i], upper[k]), (lower[i], upper[k], lower[k]))
            )
        faces.append((rows[-1][i], crown, rows[-1][k]))
    axes = []
    for face in faces:
        p0, p1, p2 = (pts[j] for j in face[:3])
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        normal = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        nx, ny, nz = normal
        projected = (abs(nx * cs + nz * ss), abs(ny), abs(-nx * ss + nz * cs))
        axes.append(projected.index(max(projected)))
        for j in face:
            nx, ny, nz = verts[j]
            verts[j] = nx + normal[0], ny + normal[1], nz + normal[2]
    for j, (nx, ny, nz) in enumerate(verts):
        length = hypot(nx, ny, nz) or 1.0
        verts[j] = nx / length, ny / length, nz / length
    for face, axis in zip(faces, axes, strict=True):
        us, vs = planes[axis]
        mesh.face(
            tuple(pts[k] for k in face),
            tile,
            (1, 1, 1),
            tuple((us[k], vs[k]) for k in face),
            tuple(tints[k] for k in face),
            tuple(verts[k] for k in face),
        )


def _mushrooms(mesh: _Builder, world: World, colony: _Colony) -> None:
    rng = Random(colony.seed)
    tone = rng.choice(
        ((0.89, 0.60, 0.36), (0.99, 0.70, 0.37), (0.76, 0.42, 0.29), (0.89, 0.76, 0.55))
    )
    for _ in range(rng.randint(3, 7)):
        yield_stream()
        a = rng.uniform(0, tau)
        d = rng.uniform(0, 0.39) * colony.scale
        x, z = colony.x + cos(a) * d, colony.z + sin(a) * d
        if world.water_at(x, z) is not None:
            continue
        h = colony.scale * rng.uniform(0.072, 0.19)
        w = h * rng.uniform(0.36, 0.64)
        stalk = w * rng.uniform(0.17, 0.26)
        ground = world.height_at(x, z)
        lean_x, lean_z = w * rng.uniform(-0.27, 0.27), w * rng.uniform(-0.25, 0.25)
        n = 7
        rings = []
        for rad, y in (
            (stalk, -0.007),
            (0.79 * stalk, h * 0.68),
            (w, h * 0.66),
            (0.74 * w, h * 0.91),
            (0.28 * w, h),
        ):
            f = max(0.0, y / h)
            ring = []
            for i in range(n):
                az = tau * i / n
                rr = rad * rng.uniform(0.95, 1.05)
                xx, zz = x + lean_x * f + rr * cos(az), z + lean_z * f + rr * sin(az)
                base = world.height_at(xx, zz) if y < 0 else ground
                ring.append((xx, base + y, zz))
            rings.append(ring)
        for i in range(n):
            j = (i + 1) % n
            for band in range(4):
                four = (
                    rings[band][i],
                    rings[band + 1][i],
                    rings[band + 1][j],
                    rings[band][j],
                )
                tile = "fiber" if band < 2 else "endgrain"
                tint = (
                    ((0.89, 0.87, 0.75) if band == 0 else (0.66, 0.60, 0.48))
                    if band < 2
                    else tone
                )
                uvs = ((0.37, 0.61), (0.37, 0.29), (0.49, 0.29), (0.49, 0.61))
                mesh.face(four, tile, tint, uvs)
            top = rings[4][i], (x + lean_x, ground + h * 1.01, z + lean_z), rings[4][j]
            mesh.face(top, "endgrain", tone, ((0.37, 0.4), (0.39, 0.36), (0.41, 0.4)))


def _gravel(mesh: _Builder, world: World, bar: Bar, lod: int) -> None:
    for quad in bar.quads:
        uvs = tuple(
            (0.5 + 0.42 * sin(x * 1.9 + z * 0.57), 0.5 + 0.42 * sin(z * 1.4 - x * 0.63))
            for x, _, z in quad
        )
        mesh.face(quad, "silt", (0.80, 0.82, 0.75), uvs)
    for index, p in enumerate(bar.pebbles):
        if lod and index % 7:
            continue
        if index % 7 == 0:
            yield_stream()
        rng = Random(p.seed)
        n = 5
        rings: list[list[_Point]] = [[], []]
        ca, sa = cos(p.angle), sin(p.angle)
        for i in range(n):
            a = tau * (i + rng.uniform(-0.16, 0.16)) / n
            dx, dz = p.length * cos(a), p.width * sin(a)
            xx, zz = dx * ca - dz * sa, dx * sa + dz * ca
            x, z = p.x + xx, p.z + zz
            rings[0].append((x, world.height_at(x, z) - 0.016, z))
            x, z = p.x + 0.61 * xx, p.z + 0.61 * zz
            rings[1].append(
                (
                    x,
                    world.height_at(x, z)
                    + p.deposit
                    + p.height * rng.uniform(0.51, 0.81),
                    z,
                )
            )
        peak = p.x, world.height_at(p.x, p.z) + p.deposit + p.height, p.z
        tone = rng.uniform(0.65, 0.98)
        color = tone, tone * rng.uniform(0.93, 1.02), tone * rng.uniform(0.82, 1.01)
        tile = rng.choice(("granite", "cobble"))
        for i in range(n):
            k = (i + 1) % n
            mesh.face(
                (rings[0][i], rings[1][i], rings[1][k], rings[0][k]),
                tile,
                color,
                ((0.28, 0.74), (0.30, 0.42), (0.56, 0.39), (0.62, 0.72)),
            )
            mesh.face(
                (rings[1][i], peak, rings[1][k]),
                tile,
                color,
                ((0.30, 0.42), (0.44, 0.32), (0.56, 0.39)),
            )


def field_mesh(
    world: World, cx: int, cz: int, field: StoneField, lod: int = 0
) -> PreparedMesh | None:
    mesh = _Builder(cx * CHUNK, cz * CHUNK)
    for bar in bars(cx, cz):
        _gravel(mesh, world, bar, lod)
    for stone in field.stones:
        yield_stream()
        _stone_mesh(mesh, world, stone, distant=bool(lod))
    if not lod:
        for colony in field.fungi:
            yield_stream()
            _mushrooms(mesh, world, colony)
    return mesh.finish()
