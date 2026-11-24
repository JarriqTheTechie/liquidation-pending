"""Foot-scale woody litter, exposed roots and glacial debris on the walking triangles."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import cos, hypot, sin, tau
from random import Random
from struct import Struct

from .hollow_firs import fir_obstacles
from .layout import RECORDER_POSITIONS
from .source_assets.wilderness_mesh import uv
from .stream_mesh import PreparedMesh
from .stream_pacing import yield_stream
from .terrain import trail_distance, value_noise
from .wilderness import CORE, World, mix

CELL = 16
_VERTEX = Struct("=11f")
_LIMIT = 2600


class _Floor:
    def __init__(self, world: World, cx: int, cz: int) -> None:
        self.world = world
        self.x0, self.z0 = CELL * cx, CELL * cz
        self.data = bytearray()
        self.faces: list[int] = []
        self.lo = [float("inf")] * 3
        self.hi = [-float("inf")] * 3

    @property
    def count(self) -> int:
        return len(self.data) // _VERTEX.size

    def vertex(
        self,
        x: float,
        z: float,
        height: float,
        tile: str,
        s: float,
        t: float,
        light: float,
        nx: float,
        nz: float,
    ) -> int:
        xyz = (x - self.x0, self.world.height_at(x, z) + height, z - self.z0)
        for i, value in enumerate(xyz):
            self.lo[i] = min(self.lo[i], value)
            self.hi[i] = max(self.hi[i], value)
        u, v = uv(tile, s, t)
        n = 1 / hypot(nx, 1, nz)
        index = self.count
        if index % 32 == 0:
            yield_stream()
        self.data.extend(
            _VERTEX.pack(*xyz, light, light, light, u, v, nx * n, n, nz * n)
        )
        return index

    def strip(self, a: int, b: int, c: int, d: int) -> None:
        self.faces.extend((a, b, c, b, d, c))

    def finish(self) -> PreparedMesh | None:
        if not self.faces:
            return None
        x, y, z = self.lo
        xx, yy, zz = self.hi
        return PreparedMesh.from_packed(
            bytes(self.data), self.faces, (x, y, z, xx, yy, zz)
        )


@dataclass(frozen=True, slots=True)
class _Site:
    x: float
    z: float
    dx: float
    dz: float
    yaw: float
    scale: float
    light: float


def _wood(mesh: _Floor, p: _Site, rng: Random, root: bool = False) -> None:
    """A crooked, tapered length of wood with two grounded sides and a raised ridge."""

    def limb(
        x: float,
        z: float,
        length: float,
        heading: float,
        width: float,
        steps: int,
        tile: str,
        fork: bool,
    ) -> None:
        last: tuple[int, int, int] | None = None
        takeoff: tuple[float, float, float] | None = None
        phase = rng.uniform(0, 0.33)
        for j in range(steps + 1):
            f = j / steps
            co, si = cos(heading), sin(heading)
            thick = width * (1 - 0.88 * f)
            top = thick * (1.05 if root else 1.40)
            across = (
                (-1.0, -0.005, -0.8, 0.63),
                (0.0, top, 0.0, 1.0),
                (1.0, -0.005, 0.8, 0.77),
            )
            row = []
            for side, h, normal, light in across:
                row.append(
                    mesh.vertex(
                        x - side * si * thick,
                        z + side * co * thick,
                        h,
                        tile,
                        0.5 + side * 0.31,
                        0.09 + phase + 0.53 * f,
                        p.light * light,
                        -p.dx - si * normal,
                        -p.dz + co * normal,
                    )
                )
            here = row[0], row[1], row[2]
            if last is not None:
                mesh.strip(last[0], last[1], here[0], here[1])
                mesh.strip(last[1], last[2], here[1], here[2])
            if j == steps // 2:
                takeoff = x, z, heading
            last = here
            heading += rng.uniform(-0.5, 0.5)
            x += length / steps * cos(heading)
            z += length / steps * sin(heading)
        if fork and takeoff is not None:
            x, z, a = takeoff
            limb(
                x,
                z,
                length * rng.uniform(0.27, 0.53),
                a + rng.choice((-1, 1)) * rng.uniform(0.48, 1.09),
                width * 0.49,
                2,
                tile,
                False,
            )

    length = p.scale * (rng.uniform(0.9, 1.55) if root else rng.uniform(0.35, 0.97))
    width = p.scale * (rng.uniform(0.041, 0.069) if root else rng.uniform(0.012, 0.029))
    if root:
        x, z = p.x, p.z
    else:
        x, z = p.x - cos(p.yaw) * length * 0.46, p.z - sin(p.yaw) * length * 0.46
    limb(
        x,
        z,
        length,
        p.yaw,
        width,
        rng.choice((3, 4)),
        rng.choice(
            ("fir_bark", "hemlock_bark")
            if root
            else ("silverwood", "alder_bark", "fir_bark")
        ),
        root or rng.random() < 0.58,
    )


def _bark(mesh: _Floor, p: _Site, rng: Random) -> None:
    """Curled bark flakes. A thin pale fracture shows under the lifted edge."""
    length = p.scale * rng.uniform(0.19, 0.56)
    width = p.scale * rng.uniform(0.045, 0.12)
    co, si = cos(p.yaw), sin(p.yaw)
    curves = rng.uniform(0.015, 0.043) * p.scale
    last: list[int] = []
    crop = rng.uniform(0.06, 0.40)
    for j in range(4):
        f = j / 3
        along = length * (f - 0.5)
        wobble = width * rng.uniform(-0.21, 0.21)
        half = width * rng.uniform(0.61, 1) * (0.69 if j in (0, 3) else 1)
        row = []
        for side, h, tile, s, k in (
            (-1.0, -0.004, "alder_bark", 0.1, 0.75),
            (-0.15, 0.014, "alder_bark", 0.51, 0.97),
            (0.88, curves * (0.40 + 0.6 * sin(f * 2.6)), "alder_bark", 0.85, 1.0),
            (1.0, -0.004, "fiber", 0.95, 0.73),
        ):
            lateral = wobble + half * side
            row.append(
                mesh.vertex(
                    p.x + co * along - si * lateral,
                    p.z + si * along + co * lateral,
                    h,
                    tile,
                    s,
                    crop + 0.50 * f,
                    p.light * k,
                    -p.dx + si * 0.20,
                    -p.dz - co * 0.20,
                )
            )
        if last:
            for k in range(2):
                mesh.strip(last[k], last[k + 1], row[k], row[k + 1])
            # Keep both ends of the fracture inside the fiber tile of the atlas.
            a, b = last[3], row[3]
            for k in (last[2], row[2]):
                values = list(_VERTEX.unpack_from(mesh.data, k * _VERTEX.size))
                values[6:8] = uv(
                    "fiber",
                    0.29,
                    crop + (0.5 * (f - 1 / 3) if k == last[2] else 0.5 * f),
                )
                mesh.data.extend(_VERTEX.pack(*values))
            mesh.strip(mesh.count - 2, a, mesh.count - 1, b)
        last = row


def _mound(mesh: _Floor, p: _Site, rng: Random, moss: bool) -> None:
    sides = rng.choice((6, 7)) if moss else rng.choice((4, 5))
    radius = p.scale * (rng.uniform(0.20, 0.49) if moss else rng.uniform(0.067, 0.23))
    depth = radius * rng.uniform(0.48, 0.85)
    relief = min(
        0.13,
        radius * rng.uniform(0.16, 0.31) if moss else depth * rng.uniform(0.35, 0.72),
    )
    co, si = cos(p.yaw), sin(p.yaw)
    tile = "moss" if moss else rng.choice(("granite", "cobble", "moss_granite"))
    crop_x, crop_z = rng.uniform(0.33, 0.66), rng.uniform(0.33, 0.66)
    outline = []
    for j in range(sides):
        a = tau * (j + rng.uniform(-0.14, 0.14)) / sides
        ux, uz = cos(a), sin(a)
        drift = rng.uniform(0.77, 1.18)
        outline.append(
            (
                ux,
                uz,
                (co * ux * radius - si * uz * depth) * drift,
                (si * ux * radius + co * uz * depth) * drift,
            )
        )
    rows = []
    for ring in range(2):
        row = []
        for ux, uz, ox, oz in outline:
            f = 1.0 if ring == 0 else rng.uniform(0.52, 0.77)
            h = -0.007 if ring == 0 else relief * rng.uniform(0.62, 0.95)
            illumination = p.light * (
                (0.60 if moss else 0.69) if ring == 0 else rng.uniform(0.83, 1)
            )
            slope = relief / max(depth, 0.04) * (0.7 if ring else 1.4)
            row.append(
                mesh.vertex(
                    p.x + f * ox,
                    p.z + f * oz,
                    h,
                    tile,
                    crop_x + 0.27 * ux * f,
                    crop_z + 0.27 * uz * f,
                    illumination,
                    -p.dx + (co * ux - si * uz) * slope,
                    -p.dz + (si * ux + co * uz) * slope,
                )
            )
        rows.append(row)
    crown = mesh.vertex(
        p.x + rng.uniform(-0.18, 0.18) * radius,
        p.z + rng.uniform(-0.15, 0.15) * depth,
        relief,
        tile,
        crop_x,
        crop_z,
        p.light,
        -p.dx,
        -p.dz,
    )
    for j in range(sides):
        k = (j + 1) % sides
        mesh.strip(rows[0][j], rows[1][j], rows[0][k], rows[1][k])
        mesh.faces.extend((rows[1][j], crown, rows[1][k]))


def debris_mesh(
    world: World, cx: int, cz: int, trunks: Sequence[tuple[float, float, float]]
) -> PreparedMesh | None:
    """One stable 16 m cell. All low-profile details are visual and nonblocking."""
    mesh = _Floor(world, cx, cz)
    rng = Random(mix(world.seed, cx, cz, 38111))
    x0, z0 = mesh.x0, mesh.z0
    authored_firs = (
        fir_obstacles()
        if -CORE - CELL < x0 <= CORE and -CORE - CELL < z0 <= CORE
        else ()
    )
    # Emit roots only for trunks owned by this cell. A limb may cross into the
    # next cell; its contact points still sample that neighbor's actual triangles.
    for x, z, radius in trunks:
        if mesh.count >= _LIMIT or not (x0 <= x < x0 + CELL and z0 <= z < z0 + CELL):
            continue
        if any(hypot(x - xx, z - zz) < 5.1 * r for xx, zz, r in authored_firs):
            continue
        if any(hypot(x - xx, z - zz) < 3.4 for xx, zz in RECORDER_POSITIONS):
            continue
        roots = Random(mix(world.seed, round(x * 100), round(z * 100), 1491))
        yaw = roots.uniform(0, tau)
        for j in range(roots.randrange(1, 4)):
            a = yaw + j * 2.2 + roots.uniform(-0.34, 0.34)
            rx, rz = x + cos(a) * radius * 0.48, z + sin(a) * radius * 0.48
            if max(abs(rx), abs(rz)) < CORE and trail_distance(rx, rz) < 1.35:
                continue
            if world.water_at(rx, rz) is not None:
                continue
            h = world.height_at(rx, rz)
            site = _Site(
                rx,
                rz,
                (world.height_at(rx + 0.25, rz) - h) * 4,
                (world.height_at(rx, rz + 0.25) - h) * 4,
                a,
                min(1.30, max(0.53, radius * 1.9)),
                roots.uniform(0.73, 0.91),
            )
            _wood(mesh, site, roots, True)
    for j in range(4):
        for i in range(4):
            yield_stream()
            px = x0 + (i + rng.uniform(0.1, 0.9)) * 4
            pz = z0 + (j + rng.uniform(0.1, 0.9)) * 4
            winding = rng.uniform(0, tau)
            co, si = cos(winding), sin(winding)
            habitat = world.habitat_at(px, pz)
            bank = world.bank_distance(px, pz)
            h = world.height_at(px, pz)
            dx = world.height_at(px + 0.5, pz) - world.height_at(px - 0.5, pz)
            dz = world.height_at(px, pz + 0.5) - world.height_at(px, pz - 0.5)
            hollow = (
                world.height_at(px + 2, pz)
                + world.height_at(px - 2, pz)
                + world.height_at(px, pz + 2)
                + world.height_at(px, pz - 2)
                - 4 * h
            )
            moist = habitat in ("old_growth", "shore") or (
                hollow > 0.04 and value_noise(px / 6, pz / 6) > -0.32
            )
            if bank < -1.6 or hypot(dx, dz) > 1.3 or rng.random() < 0.12:
                continue
            assortment = (
                ("stone", "stone", "twig", "bark", "stone")
                if bank < 2.4 or hypot(dx, dz) > 0.72
                else ("moss", "bark", "twig", "moss", "stone", "twig")
                if moist
                else ("stone", "bark", "twig", "bark", "stone", "moss")
            )
            dominant = rng.choice(assortment)
            for k in range(rng.randint(4, 10)):
                if mesh.count >= _LIMIT:
                    return mesh.finish()
                a, b = rng.uniform(-1.65, 1.65), rng.uniform(-0.90, 0.90)
                x, z = px + co * a - si * b, pz + si * a + co * b
                kind = dominant if k < 3 else rng.choice(assortment)
                scale = rng.uniform(0.65, 1.26)
                if max(abs(x), abs(z)) < CORE + 2:
                    if any(
                        hypot(x - xx, z - zz) < 2.0 for xx, zz in RECORDER_POSITIONS
                    ):
                        continue
                    if any(
                        hypot(x - xx, z - zz) < 4.7 * r for xx, zz, r in authored_firs
                    ):
                        continue
                    tread = trail_distance(x, z)
                    if tread < 0.95:
                        if kind not in ("stone", "bark") or rng.random() < 0.83:
                            continue
                        scale *= 0.49
                    elif tread < 1.55 and rng.random() < 0.45:
                        continue
                if world.water_at(x, z) is not None:
                    continue
                p = _Site(
                    x, z, dx, dz, rng.uniform(0, tau), scale, rng.uniform(0.74, 0.99)
                )
                if kind == "twig":
                    _wood(mesh, p, rng)
                elif kind == "bark":
                    _bark(mesh, p, rng)
                else:
                    _mound(mesh, p, rng, kind == "moss")
    return mesh.finish()
