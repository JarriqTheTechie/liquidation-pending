"""Alderwatch's field equipment, trail furniture, and late-afternoon sky."""

from dataclasses import dataclass, replace
from functools import cache
from itertools import pairwise
from math import cos, exp, hypot, pi, sin, tau
from random import Random

from engine.assets import TextureData
from engine.geometry import WHITE, Color, MeshData, Position, Vertex
from engine.scene import Material, SceneObject

from .layout import RECORDER_SIDE, STATIONS, SUN_DIRECTION, TRAIL, trail_offset
from .terrain import height_at, value_noise

type Point = tuple[float, float, float]
type RGB = tuple[int, int, int]
type Obstacle = tuple[float, float, float]

_WOOD = Color(0.48, 0.36, 0.23)
_BARK = Color(0.33, 0.28, 0.21)
_STEEL = Color(0.22, 0.27, 0.26)
_AMBER = Color(1.0, 0.63, 0.17)
_LIT = Material(lit=True)


def _tint(color: Color, factor: float) -> Color:
    return Color(
        min(1.0, color.red * factor),
        min(1.0, color.green * factor),
        min(1.0, color.blue * factor),
    )


@dataclass(frozen=True, slots=True)
class _Frame:
    x: float
    y: float
    z: float
    right_x: float = 1.0
    right_z: float = 0.0

    def point(self, x: float, y: float, z: float) -> Point:
        return (
            self.x + self.right_x * x - self.right_z * z,
            self.y + y,
            self.z + self.right_z * x + self.right_x * z,
        )


def _route_frame(i: int, side: float) -> _Frame:
    x, z = TRAIL[i]
    px, pz = TRAIL[i - 1]
    length = hypot(x - px, z - pz)
    rx, rz = (z - pz) / length, (px - x) / length
    x, z = trail_offset(i, side)
    return _Frame(x, height_at(x, z), z, rx, rz)


def _quad(
    mesh: MeshData,
    a: Point,
    b: Point,
    c: Point,
    d: Point,
    color: Color,
    uv: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
) -> None:
    start = len(mesh.vertices)
    u0, v0, u1, v1 = uv
    for (x, y, z), (u, v) in zip(
        (a, b, c, d), ((u0, v0), (u1, v0), (u1, v1), (u0, v1)), strict=True
    ):
        mesh.vertices.append(Vertex(x=x, y=y, z=z, color=color, u=u, v=v))
    mesh.indices.extend((start, start + 1, start + 2, start, start + 2, start + 3))


def _triangle(mesh: MeshData, a: Point, b: Point, c: Point, color: Color) -> None:
    start = len(mesh.vertices)
    mesh.vertices.extend(Vertex(x=x, y=y, z=z, color=color) for x, y, z in (a, b, c))
    mesh.indices.extend((start, start + 1, start + 2))


def _box(mesh: MeshData, f: _Frame, center: Point, size: Point, color: Color) -> None:
    x, y, z = center
    w, h, d = (s / 2 for s in size)
    near = (
        f.point(x - w, y + h, z - d),
        f.point(x + w, y + h, z - d),
        f.point(x + w, y - h, z - d),
        f.point(x - w, y - h, z - d),
    )
    far = (
        f.point(x - w, y + h, z + d),
        f.point(x + w, y + h, z + d),
        f.point(x + w, y - h, z + d),
        f.point(x - w, y - h, z + d),
    )
    _quad(mesh, *near, color)
    _quad(mesh, far[1], far[0], far[3], far[2], color)
    for i in range(4):
        j = (i + 1) % 4
        _quad(mesh, near[j], near[i], far[i], far[j], color)


def _beam(
    mesh: MeshData,
    a: Point,
    b: Point,
    r0: float,
    r1: float,
    color: Color,
    sides: int = 7,
) -> None:
    """A sawn post or branch with planar bark facets and end grain."""
    dx, dy, dz = (b[k] - a[k] for k in range(3))
    length = hypot(dx, dy, dz)
    nx, ny, nz = dx / length, dy / length, dz / length
    length_xz = hypot(nx, nz)
    rx, rz = (nz / length_xz, -nx / length_xz) if length_xz > 0.0001 else (1.0, 0.0)
    ux, uy, uz = ny * rz, nz * rx - nx * rz, -ny * rx
    ring_a, ring_b = [], []
    for k in range(sides):
        c, s = cos(tau * k / sides), sin(tau * k / sides)
        vx, vy, vz = c * rx + s * ux, s * uy, c * rz + s * uz
        ring_a.append((a[0] + vx * r0, a[1] + vy * r0, a[2] + vz * r0))
        ring_b.append((b[0] + vx * r1, b[1] + vy * r1, b[2] + vz * r1))
    for i in range(sides):
        j = (i + 1) % sides
        _quad(
            mesh,
            ring_a[i],
            ring_a[j],
            ring_b[j],
            ring_b[i],
            _tint(color, 0.89 + 0.13 * cos(i * 2.3)),
        )
        _triangle(mesh, b, ring_b[i], ring_b[j], _tint(color, 1.18))
        _triangle(mesh, a, ring_a[j], ring_a[i], _tint(color, 1.18))


# A small, legible paint stencil for the park's printed boards.
_FONT = {
    "A": (2, 5, 7, 5, 5),
    "B": (6, 5, 6, 5, 6),
    "C": (3, 4, 4, 4, 3),
    "D": (6, 5, 5, 5, 6),
    "E": (7, 4, 6, 4, 7),
    "F": (7, 4, 6, 4, 4),
    "G": (3, 4, 5, 5, 3),
    "H": (5, 5, 7, 5, 5),
    "I": (7, 2, 2, 2, 7),
    "K": (5, 5, 6, 5, 5),
    "L": (4, 4, 4, 4, 7),
    "M": (5, 7, 7, 5, 5),
    "N": (5, 7, 7, 7, 5),
    "O": (2, 5, 5, 5, 2),
    "P": (6, 5, 6, 4, 4),
    "R": (6, 5, 6, 5, 5),
    "S": (3, 4, 2, 1, 6),
    "T": (7, 2, 2, 2, 2),
    "U": (5, 5, 5, 5, 7),
    "V": (5, 5, 5, 5, 2),
    "W": (5, 5, 7, 7, 5),
    "Y": (5, 5, 2, 2, 2),
    "0": (7, 5, 5, 5, 7),
    "1": (2, 6, 2, 2, 7),
    "2": (6, 1, 2, 4, 7),
    "3": (6, 1, 2, 1, 6),
}

_ATLAS_W, _ATLAS_H = 256, 256


@cache
def _sign_atlas() -> TextureData:
    cream, green, gold = (232, 220, 177), (29, 65, 57), (235, 170, 73)
    pixels = bytearray(bytes((*green, 255)) * (_ATLAS_W * _ATLAS_H))

    def rect(x: int, y: int, w: int, h: int, color: RGB) -> None:
        row = bytes((*color, 255)) * w
        for py in range(y, y + h):
            start = (py * _ATLAS_W + x) * 4
            pixels[start : start + len(row)] = row

    def label(x: int, y: int, text: str, scale: int, color: RGB) -> None:
        for char in text:
            for row, pattern in enumerate(_FONT.get(char, ())):
                for col in range(3):
                    if pattern & (4 >> col):
                        rect(x + col * scale, y + row * scale, scale, scale, color)
            x += 4 * scale

    def map_xy(x: float, z: float) -> tuple[int, int]:
        return round(76 + x * 1.26), round(95 - z * 0.9)

    rect(3, 3, 250, 151, cream)
    rect(6, 6, 244, 28, green)
    label(13, 11, "ALDERWATCH", 3, cream)
    label(154, 18, "FIELD SURVEY", 2, gold)
    for py in range(38, 150):
        for px in range(8, 146):
            elevation = height_at((px - 76) / 1.26, (95 - py) / 0.9)
            band = int(elevation * 1.7) % 7
            shade = 157 + min(42, round(elevation))
            if band == 0:
                shade -= 28
            rect(px, py, 1, 1, (shade - 12, shade, shade - 31))
    for (ax, az), (bx, bz) in pairwise(TRAIL):
        x0, y0 = map_xy(ax, az)
        x1, y1 = map_xy(bx, bz)
        n = max(abs(x0 - x1), abs(y0 - y1))
        for i in range(n + 1):
            x, y = round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n)
            rect(x - 1, y - 1, 3, 3, (109, 66, 37))
    label(153, 47, "STATIONS", 2, green)
    for i, station in enumerate(STATIONS):
        mx, my = map_xy(station.x, station.z)
        rect(mx - 3, my - 3, 7, 7, green)
        rect(mx - 1, my - 1, 3, 3, gold)
        y = 70 + i * 27
        label(153, y - 1, f"0{i + 1}", 2, green)
        label(174, y + 1, station.name.upper(), 1, green)
        top = 160 + i * 32
        rect(1, top, 254, 30, (196, 188, 149))
        rect(4, top + 3, 49, 24, green)
        label(13, top + 5, f"0{i + 1}", 4, cream)
        label(65, top + 7, station.name.upper(), 3, green)
    return TextureData(width=_ATLAS_W, height=_ATLAS_H, rgba=bytes(pixels))


def _plate(
    mesh: MeshData,
    f: _Frame,
    x: float,
    y: float,
    z: float,
    w: float,
    h: float,
    top: int,
    bottom: int,
) -> None:
    _quad(
        mesh,
        f.point(x - w / 2, y + h / 2, z),
        f.point(x + w / 2, y + h / 2, z),
        f.point(x + w / 2, y - h / 2, z),
        f.point(x - w / 2, y - h / 2, z),
        WHITE,
        (0.004, (top + 0.5) / _ATLAS_H, 0.996, (bottom - 0.5) / _ATLAS_H),
    )


def _kiosk(solid: MeshData, signs: MeshData, obstacles: list[Obstacle]) -> None:
    x, z = 2.7, -38.4
    f = _Frame(x, height_at(x, z), z, 0.95, 0.31)
    for side in (-0.78, 0.78):
        _beam(
            solid,
            f.point(side, -0.48, 0.11),
            f.point(side, 2.15, 0.11),
            0.107,
            0.088,
            _WOOD,
        )
        px, _, pz = f.point(side, 0, 0.11)
        obstacles.append((px, pz, 0.13))
    _box(solid, f, (0.0, 1.40, 0.0), (1.79, 1.12, 0.14), _BARK)
    _plate(signs, f, 0.0, 1.41, -0.078, 1.65, 1.03, 0, 157)
    # Pitched shelter with a projecting eave and exposed rafters.
    for side in (-1.0, 1.0):
        _quad(
            solid,
            f.point(1.06 * side, 2.30, 0),
            f.point(-1.06 * side, 2.30, 0),
            f.point(-1.06 * side, 2.10, 0.46 * side),
            f.point(1.06 * side, 2.10, 0.46 * side),
            _STEEL,
        )
        _beam(
            solid,
            f.point(-1.04, 2.08, 0.44 * side),
            f.point(1.04, 2.08, 0.44 * side),
            0.045,
            0.045,
            _WOOD,
        )
    obstacles.append((x, z, 0.42))


def _recorder(solid: MeshData, signs: MeshData, f: _Frame, i: int) -> None:
    _beam(solid, f.point(0, -0.35, 0), f.point(0, 1.86, 0), 0.087, 0.072, _WOOD)
    _box(solid, f, (0, 1.35, -0.08), (0.45, 0.57, 0.28), _STEEL)
    _box(solid, f, (0, 1.63, -0.10), (0.51, 0.065, 0.37), Color(0.28, 0.33, 0.30))
    _box(solid, f, (0, 1.38, -0.229), (0.35, 0.23, 0.035), Color(0.07, 0.13, 0.13))
    _plate(signs, f, 0.0, 1.20, -0.229, 0.405, 0.063, 160 + i * 32, 190 + i * 32)
    for k in range(5):
        _box(
            solid,
            f,
            (-0.031, 1.318 + k * 0.028, -0.25),
            (0.19, 0.008, 0.012),
            Color(0.48, 0.52, 0.41),
        )
    _box(solid, f, (0.121, 1.43, -0.251), (0.035, 0.036, 0.018), _AMBER)
    # The lookout can also be approached from behind. Retain the equipment ID
    # and show the case's mounting hardware on the rear service panel.
    rear = _Frame(f.x, f.y, f.z, -f.right_x, -f.right_z)
    _box(solid, rear, (0, 1.36, -0.085), (0.36, 0.28, 0.035), Color(0.31, 0.36, 0.32))
    _plate(signs, rear, 0.0, 1.39, -0.106, 0.33, 0.051, 160 + i * 32, 190 + i * 32)
    for side in (-1.0, 1.0):
        _box(
            solid,
            f,
            (0.219 * side, 1.38, -0.047),
            (0.036, 0.132, 0.071),
            Color(0.51, 0.53, 0.47),
        )
        _box(
            solid,
            rear,
            (0.145 * side, 1.27, -0.106),
            (0.018, 0.018, 0.014),
            Color(0.64, 0.65, 0.56),
        )
        _beam(
            solid,
            f.point(0.07 * side, 1.65, -0.15),
            f.point(0.13 * side, 1.79, -0.18),
            0.017,
            0.026,
            _STEEL,
        )
        _beam(
            solid,
            f.point(0.13 * side, 1.78, -0.18),
            f.point(0.19 * side, 1.86, -0.19),
            0.047,
            0.041,
            Color(0.28, 0.32, 0.31),
        )
    _beam(
        solid,
        f.point(0.10, 1.47, 0.025),
        f.point(0.10, 2.63, 0.025),
        0.018,
        0.012,
        _STEEL,
    )
    # Fold a stitched swallowtail flag along two seams to catch the raking sunlight.
    a, b = f.point(0.10, 2.56, 0.025), f.point(0.10, 2.27, 0.025)
    c, d = f.point(0.38, 2.52, -0.045), f.point(0.38, 2.28, -0.045)
    _quad(solid, a, c, d, b, _AMBER)
    e, notch, end = (
        f.point(0.77, 2.47, 0.08),
        f.point(0.58, 2.37, 0.015),
        f.point(0.72, 2.27, 0.07),
    )
    _quad(solid, c, e, notch, d, Color(0.96, 0.49, 0.12))
    _triangle(solid, d, notch, end, Color(1.0, 0.60, 0.15))


def _waymarker(solid: MeshData, f: _Frame) -> None:
    _box(solid, f, (0, 0.48, 0), (0.13, 1.25, 0.13), _WOOD)
    _box(solid, f, (0, 1.02, -0.025), (0.218, 0.29, 0.13), Color(0.19, 0.30, 0.24))

    def p(x: float, y: float) -> Point:
        return f.point(x, y, -0.094)

    _quad(solid, p(-0.065, 1.025), p(0, 1.109), p(0.065, 1.025), p(0, 1.075), _AMBER)
    _box(solid, f, (0, 1.017, -0.095), (0.037, 0.094, 0.008), _AMBER)


def _windfall(f: _Frame, obstacles: list[Obstacle]) -> SceneObject:
    from .wilderness_art import asset_parts

    template = asset_parts("windfall", 0)[0]
    ground: dict[float, float] = {}

    def bed(t: float) -> float:
        if t not in ground:
            x, _, z = f.point(0.25 * t, 0, t)
            ground[t] = height_at(x, z)
        return ground[t]

    vertices = []
    for v in template.mesh.vertices:
        t = v.z - 0.15
        x, _, z = f.point(v.x + 0.25 * t, 0, t)
        assert v.normal is not None
        n = v.normal
        slope = (bed(t + 0.05) - bed(t - 0.05)) / 0.10
        nz = n.z - 0.25 * n.x - slope * n.y
        normal = Position(
            x=f.right_x * n.x - f.right_z * nz,
            y=n.y,
            z=f.right_z * n.x + f.right_x * nz,
        )
        vertices.append(
            replace(
                v, x=x, y=bed(t) + v.y, z=z, normal=normal.scaled(1 / normal.length())
            )
        )
    for t in (-1.85, -1.3, -0.75, -0.2, 0.35, 0.9, 1.45):
        x, _, z = f.point(0.25 * t, 0, t)
        obstacles.append((x, z, 0.29))
    # Perching birds and the renderer query the same world-space vertices.
    return replace(template, mesh=MeshData(vertices, template.mesh.indices))


def _lichen_granite() -> TextureData:
    size = 300
    rng = Random(7734)
    pixels = bytearray(size * size * 4)
    for j in range(size):
        for i in range(size):
            x, y = i / size, j / size
            fold = value_noise(5.1 * x + 36.0, 5.7 * y + 18.0)
            feldspar = value_noise(27 * x + fold, 36 * y + 67.0)
            flakes = value_noise(104 * x + 78.0, 94 * y)
            band = value_noise(x * 6.5 - y * 3.2 + 0.4 * fold, y * 7.9 + 55.0)
            quartz = max(0.0, 1.0 - abs(band + 0.09 * feldspar) * 7.5) * (
                0.58 + 0.42 * fold
            )
            grain = (
                19 * fold
                + 20 * feldspar
                + 16 * flakes
                + 50 * quartz
                + rng.uniform(-12, 12)
            )
            if rng.random() < 0.085:
                grain -= rng.uniform(16, 47)
            r, g, b = 158 + grain, 156 + grain, 144 + grain
            # Crustose lichen colonies have dark rims, warm olive thalli and
            # tiny pale mineral flecks showing through the crust.
            colony = (
                0.58 * value_noise(x * 9.7 + 35.0, y * 9.2 - 17.0)
                + 0.28 * value_noise(x * 23.0, y * 24.0)
                + 0.14 * flakes
            )
            coverage = min(1.0, max(0.0, (colony - 0.075) * 6.0))
            if coverage:
                rim = max(0.0, 1.0 - abs(colony - 0.16) * 12.0)
                fleck = 14 * flakes + 9 * feldspar + rng.uniform(-7, 7) - 32 * rim
                r += (145 + fleck + 16 * fold - r) * coverage
                g += (153 + fleck + 12 * fold - g) * coverage
                b += (96 + fleck + 9 * fold - b) * coverage
            n = (j * size + i) * 4
            pixels[n : n + 4] = bytes(
                (
                    round(min(255, max(0.0, r))),
                    round(min(255, max(0.0, g))),
                    round(min(255, max(0.0, b))),
                    255,
                )
            )
    return TextureData(width=size, height=size, rgba=bytes(pixels))


def _split_rock(rock: MeshData, f: _Frame, obstacles: list[Obstacle]) -> None:
    rng = Random(21891)
    sides = 11
    for half in (-1.0, 1.0):
        # The original glacial erratic broke down an inclined joint. Its two
        # lobes retain weather-rounded outer shells and dark, freshly split faces.
        tall = 1.0 if half > 0 else 0.80
        angles = (
            [-pi / 2]
            + [
                -pi / 2 + (i + rng.uniform(-0.23, 0.23)) * pi / sides
                for i in range(1, sides)
            ]
            + [pi / 2]
        )
        strata = (
            (-1.0, 0.79, -0.45),
            (-0.21, 0.98, -0.19),
            (0.32, 1.04, -0.04),
            (0.71, 0.94, 0.20),
            (1.12, 0.78, 0.46),
            (1.42, 0.51, 0.76),
        )
        rows: list[list[Vertex]] = []
        for y, scale, ny in strata:
            row = []
            for i, angle in enumerate(angles):
                ca, sa = cos(angle), sin(angle)
                inherited = 0.10 * sin(4 * angle + 0.7 * half) + 0.066 * cos(
                    7 * angle + half
                )
                rough = inherited + rng.uniform(-0.035, 0.035)
                z = sa * (1.08 + rough) * scale + 0.11 * ca * scale
                fracture = 0.16 * z + 0.14 * (y - 0.45)
                x = half * (0.13 + ca * (1.48 + rough) * scale) + fracture
                py = y * tall - 0.19 * z + inherited * 0.75 + rng.uniform(-0.06, 0.06)
                # Project the outer shell into one continuous strip of granite.
                u = 0.04 + 0.92 * i / sides
                if half < 0:
                    u = 1.0 - u
                v = min(0.98, max(0.02, 0.63 - py * 0.36 + 0.028 * sa))
                nx, nz = half * ca * (1.0 - abs(ny)), sa * (1.0 - abs(ny))
                normal = Position(
                    x=nx * f.right_x - nz * f.right_z,
                    y=ny,
                    z=nx * f.right_z + nz * f.right_x,
                )
                mineral = 0.93 + 0.07 * ca + rng.uniform(-0.035, 0.035)
                color = Color(
                    min(1.0, mineral), min(1.0, mineral), min(1.0, mineral * 0.98)
                )
                wx, wy, wz = f.point(x, py, z)
                row.append(
                    Vertex(x=wx, y=wy, z=wz, normal=normal, color=color, u=u, v=v)
                )
            rows.append(row)
        first = len(rock.vertices)
        for row in rows:
            rock.vertices.extend(row)
        width = sides + 1
        for j in range(len(rows) - 1):
            for i in range(sides):
                a = first + j * width + i
                b, c, d = a + width, a + width + 1, a + 1
                rock.indices.extend(
                    (a, b, c, a, c, d) if half > 0 else (a, c, b, a, d, c)
                )
        end = f.point(0.59 * half + 0.08, 1.54 * tall, -0.14)

        def add_face(points: list[Point], color: Color, crown: bool) -> None:
            start = len(rock.vertices)
            for wx, wy, wz in points:
                dx, dz = wx - f.x, wz - f.z
                local_x = dx * f.right_x + dz * f.right_z
                local_z = -dx * f.right_z + dz * f.right_x
                u = 0.54 + (local_x * 0.23 if crown else local_z * 0.36)
                v = 0.47 + (local_z * 0.32 if crown else -(wy - f.y - 0.5) * 0.29)
                rock.vertices.append(Vertex(x=wx, y=wy, z=wz, color=color, u=u, v=v))
            for k in range(1, len(points) - 1):
                rock.indices.extend((start, start + k, start + k + 1))

        def xyz(v: Vertex) -> Point:
            return (v.x, v.y, v.z)

        for i in range(sides):
            left, right = xyz(rows[-1][i]), xyz(rows[-1][i + 1])
            add_face(
                [end, right, left] if half > 0 else [end, left, right],
                Color(0.95, 0.95, 0.84),
                True,
            )
        for j in range(len(rows) - 1):
            corners = [
                xyz(rows[j][0]),
                xyz(rows[j + 1][0]),
                xyz(rows[j + 1][-1]),
                xyz(rows[j][-1]),
            ]
            if half > 0:
                corners.reverse()
            add_face(corners, Color(0.70, 0.71, 0.70), False)
        end_face = [xyz(rows[-1][0]), end, xyz(rows[-1][-1])]
        add_face(
            end_face if half < 0 else end_face[::-1], Color(0.83, 0.82, 0.74), True
        )
        px, _, pz = f.point(0.72 * half, 0.0, 0.0)
        obstacles.append((px, pz, 0.77))


def _lookout(solid: MeshData, obstacles: list[Obstacle]) -> None:
    previous: Point | None = None
    for x, z in ((2.0, 49.2), (4.0, 49.6), (6.1, 49.9), (8.1, 49.65), (9.8, 49.1)):
        y = height_at(x, z)
        post = (x, y, z)
        _beam(solid, (x, y - 0.30, z), (x, y + 1.10, z), 0.09, 0.075, _WOOD)
        obstacles.append((x, z, 0.11))
        if previous is not None:
            px, py, pz = previous
            for h, r in ((0.91, 0.058), (0.51, 0.046)):
                _beam(solid, (px, py + h, pz), (x, y + h, z), r, r * 0.90, _BARK)
            for t in (0.22, 0.5, 0.78):
                obstacles.append((px + (x - px) * t, pz + (z - pz) * t, 0.23))
        previous = post


@cache
def _landmarks() -> tuple[tuple[SceneObject, ...], tuple[Obstacle, ...]]:
    solid, signs, rock = MeshData([], []), MeshData([], []), MeshData([], [])
    obstacles: list[Obstacle] = []
    _kiosk(solid, signs, obstacles)
    for i, station in enumerate(STATIONS):
        index = TRAIL.index((station.x, station.z))
        f = _route_frame(index, RECORDER_SIDE)
        _recorder(solid, signs, f, i)
        obstacles.append((f.x, f.z, 0.25))
    windfall = _windfall(
        _route_frame(TRAIL.index((STATIONS[0].x, STATIONS[0].z)), -3.35),
        obstacles,
    )
    _split_rock(
        rock,
        _route_frame(TRAIL.index((STATIONS[1].x, STATIONS[1].z)), -3.75),
        obstacles,
    )
    _lookout(solid, obstacles)
    for index, side in ((2, -2.05), (4, 2.04), (7, -2.04), (9, 2.1)):
        f = _route_frame(index, side)
        _waymarker(solid, f)
        obstacles.append((f.x, f.z, 0.11))
    objects = (
        windfall,
        SceneObject(position=Position(), mesh=solid, material=_LIT),
        SceneObject(
            position=Position(), mesh=signs, texture=_sign_atlas(), material=_LIT
        ),
        SceneObject(
            position=Position(), mesh=rock, texture=_lichen_granite(), material=_LIT
        ),
    )
    return objects, tuple(obstacles)


def landmark_objects() -> list[SceneObject]:
    return list(_landmarks()[0])


def landmark_obstacles() -> tuple[Obstacle, ...]:
    """Horizontal collision circles, in world meters, for the solid trail props."""
    return _landmarks()[1]


def _sky_texture() -> TextureData:
    width, height = 768, 320
    pixels = bytearray(width * height * 4)
    sx, sy, sz = SUN_DIRECTION.x, SUN_DIRECTION.y, SUN_DIRECTION.z
    columns = [
        (sin(tau * x / (width - 1) - pi), cos(tau * x / (width - 1) - pi))
        for x in range(width)
    ]
    for y in range(height):
        elevation = pi * (0.5 - y / (height - 1))
        dy, radial = sin(elevation), cos(elevation)
        sky_height = max(0.0, dy) ** 0.55
        for x, (az_x, az_z) in enumerate(columns):
            dx, dz = radial * az_x, radial * az_z
            align = max(0.0, dx * sx + dy * sy + dz * sz)
            warm = align**7
            r = 193 - 98 * sky_height + (49 - 20 * sky_height) * warm
            g = 204 - 53 * sky_height + (12 - 11 * sky_height) * warm
            b = 210 - 13 * sky_height - (64 - 33 * sky_height) * warm
            if dy > -0.03:
                # Project two wind-stretched layers onto the sky. Sampling by
                # direction keeps the clouds continuous over the panorama seam.
                denom = max(0.08, dy + 0.13)
                fx, fz = dx / denom, dz / denom
                broad = value_noise(fx * 1.11 + 81, fz * 1.7 - 34)
                middle = value_noise(fx * 2.5 + broad * 0.65, fz * 4.3 + 12)
                detail = value_noise(fx * 5.5 - 8, fz * 12.0 + 2)
                field = 0.64 * broad + 0.27 * middle + 0.09 * detail
                cloud = min(1.0, max(0.0, (field - 0.015) * 2.65))
                cloud *= min(1.0, max(0.0, (dy + 0.03) * 7.0)) * (
                    0.90 - 0.29 * max(0.0, dy)
                )
                shade = max(0.0, min(1.0, field * 1.45))
                r += (220 + 29 * warm - 38 * shade - r) * cloud
                g += (220 + 10 * warm - 37 * shade - g) * cloud
                b += (214 - 25 * warm - 24 * shade - b) * cloud
                wisps = max(0.0, value_noise(fx * 1.7 + 45, fz * 9.1 + 25) - 0.40)
                r += wisps * 16
                g += wisps * 13
                b += wisps * 8
                # A small bright disk with a wider golden aureole, behind cloud.
                halo = exp(-max(0.0, 1.0 - align) * 180.0) * (1 - 0.59 * cloud)
                disk = min(1.0, max(0.0, (align - 0.99966) * 6800.0)) * (
                    1 - 0.76 * cloud
                )
                r += (252 - r) * (0.66 * halo + 0.34 * disk)
                g += (240 - g) * (0.46 * halo + 0.54 * disk)
                b += (194 - b) * (0.36 * halo + 0.64 * disk)
                r += (255 - r) * disk
                g += (254 - g) * disk
                b += (234 - b) * disk
            else:
                low = min(1.0, (-dy - 0.03) * 3.2)
                r += (122 - r) * low
                g += (145 - g) * low
                b += (153 - b) * low
            i = (y * width + x) * 4
            pixels[i : i + 4] = bytes(
                (min(255, round(r)), min(255, round(g)), min(255, round(b)), 255)
            )
    return TextureData(width=width, height=height, rgba=bytes(pixels))


@cache
def _sky() -> SceneObject:
    mesh = MeshData([], [])
    slices, rings, radius = 72, 32, 485.0
    for j in range(rings + 1):
        v = j / rings
        elevation = pi * (0.5 - v)
        y, radial = radius * sin(elevation), radius * cos(elevation)
        for i in range(slices + 1):
            u = i / slices
            angle = tau * u - pi
            mesh.vertices.append(
                Vertex(
                    x=radial * sin(angle),
                    y=y,
                    z=radial * cos(angle),
                    color=WHITE,
                    normal=Position(y=1),
                    u=u,
                    v=v,
                )
            )
    for j in range(rings):
        for i in range(slices):
            a = j * (slices + 1) + i
            b = a + slices + 1
            mesh.indices.extend((a, a + 1, b, a + 1, b + 1, b))
    return SceneObject(mesh=mesh, position=Position(), texture=_sky_texture())


def sky_objects() -> list[SceneObject]:
    """An unlit 485 m skydome. Parent to a transform tracking camera translation."""
    return [_sky()]
