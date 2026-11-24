"""Low vegetation and wind-thrown litter on the margins of the survey trail."""

from __future__ import annotations

from functools import cache
from itertools import pairwise
from math import cos, floor, hypot, pi, sin, tau
from random import Random

from engine.geometry import Color, MeshData, Position, Vertex
from engine.scene import Material, SceneObject

from .foliage_texture import foliage_atlas
from .hollow_floor import clear_verge
from .layout import RECORDER_POSITIONS, TRAIL
from .terrain import height_at, trail_distance, value_noise

type Point = tuple[float, float, float]
type UV = tuple[float, float]
_LIT = Material(lit=True)
_CELL = 12
_UP = Position(y=1.0)

# A pale patch of birch fills the solid blades and lets the vertex pigments show through.
_FIBER: UV = ((128 + 53.5) / 384, 54.5 / 384)
_SEDGE = (
    (0.53, 0.63, 0.36),
    (0.63, 0.65, 0.33),
    (0.42, 0.59, 0.43),
    (0.72, 0.61, 0.35),
)


def _rgb(p: tuple[float, float, float], light: float) -> Color:
    return Color(min(1.0, p[0] * light), min(1.0, p[1] * light), min(1.0, p[2] * light))


def _vertex(p: Point, n: Position, color: Color, uv: UV = _FIBER) -> Vertex:
    return Vertex(x=p[0], y=p[1], z=p[2], normal=n, color=color, u=uv[0], v=uv[1])


def _blade(
    mesh: MeshData,
    x: float,
    y: float,
    z: float,
    heading: float,
    length: float,
    run: float,
    width: float,
    colors: tuple[Color, Color, Color],
) -> None:
    dx, dz = cos(heading), sin(heading)
    across_x, across_z = -dz * width, dx * width
    middle = x + run * 0.32 * dx, y + length * 0.69, z + run * 0.32 * dz
    tip = x + run * dx, y + length, z + run * dz
    left = Position(x=-dx * 0.49 - dz * 0.47, y=0.79, z=-dz * 0.49 + dx * 0.47)
    right = Position(x=-dx * 0.49 + dz * 0.47, y=0.79, z=-dz * 0.49 - dx * 0.47)
    start = len(mesh.vertices)
    mesh.vertices.extend(
        (
            _vertex((x - across_x, y, z - across_z), left, colors[0]),
            _vertex((x + across_x, y, z + across_z), right, colors[0]),
            _vertex(
                (middle[0] - across_x * 0.81, middle[1], middle[2] - across_z * 0.81),
                left,
                colors[1],
            ),
            _vertex(
                (middle[0] + across_x * 0.81, middle[1], middle[2] + across_z * 0.81),
                right,
                colors[1],
            ),
            _vertex(tip, _UP, colors[2]),
        )
    )
    mesh.indices.extend(
        (
            start,
            start + 2,
            start + 1,
            start + 1,
            start + 2,
            start + 3,
            start + 2,
            start + 4,
            start + 3,
        )
    )


def _tuft(
    mesh: MeshData,
    ox: float,
    oz: float,
    wx: float,
    wz: float,
    size: float,
    palette: int,
    rng: Random,
) -> None:
    x0, z0 = wx - ox, wz - oz
    count = rng.randrange(7, 15)
    heading = rng.random() * tau
    pigment = _SEDGE[palette]
    for i in range(count):
        angle = heading + i * 2.39996 + rng.uniform(-0.35, 0.35)
        spread = rng.uniform(0.006, 0.101) * size
        dx, dz = cos(angle) * spread, sin(angle) * spread
        ground = height_at(wx + dx, wz + dz) - 0.013
        length = size * rng.uniform(0.095, 0.32)
        run = length * rng.uniform(0.24, 1.18)
        if i % 5 == 0:
            length *= 1.38
            run *= 0.64
        if i == count - 1 and palette != 3:
            pigment = _SEDGE[3]
        light = rng.uniform(0.83, 1.09)
        colors = (
            _rgb(pigment, 0.54 * light),
            _rgb(pigment, light),
            _rgb(pigment, 1.19 * light),
        )
        _blade(
            mesh,
            x0 + dx,
            ground,
            z0 + dz,
            angle,
            length,
            run,
            size * rng.uniform(0.008, 0.019),
            colors,
        )
    if palette == 3 and size > 1.1:
        # Thin spent culms remain above last summer's bent tussock leaves.
        for _ in range(2):
            a = heading + rng.random() * 2.2
            length = size * rng.uniform(0.33, 0.43)
            z = height_at(wx, wz)
            run = length * rng.uniform(0.20, 0.53)
            c = Color(0.72, 0.61, 0.38)
            _blade(mesh, x0, z - 0.01, z0, a, length, run, 0.0047, (c, c, c))
            for j in range(4):
                t = 0.74 + 0.065 * j
                stem_x, stem_z = x0 + run * t * cos(a), z0 + run * t * sin(a)
                _blade(
                    mesh,
                    stem_x,
                    z + length * t,
                    stem_z,
                    a + (-1) ** j * 0.88,
                    0.041,
                    0.033,
                    0.007,
                    (c, c, c),
                )


def _fern(
    mesh: MeshData, ox: float, oz: float, wx: float, wz: float, size: float, rng: Random
) -> None:
    alpha_tile = 6 if rng.random() < 0.77 else 7
    y = height_at(wx, wz) - 0.018
    turn = rng.random() * tau
    for j in range(rng.randrange(4, 8)):
        a = turn + j * 2.39996 + rng.uniform(-0.29, 0.29)
        length = size * rng.uniform(0.28, 0.67)
        rise = size * rng.uniform(0.16, 0.38)
        tilt = rng.uniform(-0.48, 0.48)
        x, z = wx - ox, wz - oz
        dx, dz = cos(a), sin(a)
        start = len(mesh.vertices)
        pigment = _rgb((0.80, 0.90, 0.72), rng.uniform(0.89, 1.08))
        width = (0.21 if alpha_tile == 6 else 0.31) * length
        for t in (0.0, 0.53, 1.0):
            for side in (-1, 0, 1):
                across = side * width
                lift = (
                    t * rise
                    + sin(t * pi) * length * 0.27
                    + across * tilt
                    - abs(across) * 0.28
                )
                p = (
                    x + t * length * dx - dz * across,
                    y + lift,
                    z + t * length * dz + dx * across,
                )
                n = Position(
                    x=-dx * (rise / length + 0.61 * cos(pi * t)) - dz * side * 0.3,
                    y=1.0,
                    z=-dz * (rise / length + 0.61 * cos(pi * t)) + dx * side * 0.3,
                )
                u = (alpha_tile % 3 + 0.01 + 0.49 * (side + 1)) / 3
                v = (alpha_tile // 3 + 0.01 + 0.98 * (1 - t)) / 3
                mesh.vertices.append(_vertex(p, n, pigment, (u, v)))
        for k in (0, 1, 3, 4):
            i = start + k
            mesh.indices.extend((i, i + 1, i + 3, i + 1, i + 4, i + 3))


def _wood(mesh: MeshData, start: Point, end: Point, width: float) -> None:
    dx, dz = end[0] - start[0], end[2] - start[2]
    amount = hypot(dx, dz)
    px, pz = -dz / amount, dx / amount
    i = len(mesh.vertices)
    for p, rad in ((start, width), (end, width * 0.38)):
        for k in range(4):
            a = k * pi / 2 + 0.25
            normal = Position(x=px * cos(a), y=sin(a), z=pz * cos(a))
            point = p[0] + normal.x * rad, p[1] + normal.y * rad, p[2] + normal.z * rad
            uv = (0.01 + k * 0.100, 0.30 if p == start else 0.012)
            mesh.vertices.append(_vertex(point, normal, Color(0.88, 0.82, 0.69), uv))
    for k in range(4):
        j = (k + 1) % 4
        mesh.indices.extend((i + k, i + j, i + 4 + k, i + j, i + 4 + j, i + 4 + k))


def _litter(
    mesh: MeshData, ox: float, oz: float, wx: float, wz: float, rng: Random
) -> None:
    a, length = rng.random() * tau, rng.uniform(0.19, 0.64)
    x, z = wx - ox, wz - oz
    dx, dz = length * cos(a), length * sin(a)
    jx, jz = x + dx * 0.58, z + dz * 0.58
    y = height_at(wx, wz) + 0.012
    joint = jx, height_at(jx + ox, jz + oz) + 0.03, jz
    _wood(mesh, (x, y, z), joint, 0.013)
    _wood(mesh, joint, (x + dx, height_at(wx + dx, wz + dz) + 0.014, z + dz), 0.008)
    a += rng.uniform(0.48, 1.1)
    tip_x, tip_z = jx + 0.28 * length * cos(a), jz + 0.28 * length * sin(a)
    _wood(
        mesh, joint, (tip_x, height_at(tip_x + ox, tip_z + oz) + 0.029, tip_z), 0.0058
    )
    for j in range(3):
        bearing = a + 2.40 * j
        nx, nz = x + 0.20 * cos(bearing), z + 0.20 * sin(bearing)
        root_y = height_at(nx + ox, nz + oz) + 0.012
        # Weathered pairs lie flat at the twig's foot, following the slope.
        for fork in (-0.15, 0.15):
            tx, tz = cos(bearing + fork), sin(bearing + fork)
            reach = 0.073 + 0.10 * length
            tip_x, tip_z = nx + reach * tx, nz + reach * tz
            tint = Color(0.62, 0.48, 0.30)
            first = len(mesh.vertices)
            mesh.vertices.extend(
                (
                    _vertex((nx - 0.004 * tz, root_y, nz + 0.004 * tx), _UP, tint),
                    _vertex((nx + 0.004 * tz, root_y, nz - 0.004 * tx), _UP, tint),
                    _vertex(
                        (tip_x, height_at(tip_x + ox, tip_z + oz) + 0.014, tip_z),
                        _UP,
                        tint,
                    ),
                )
            )
            mesh.indices.extend((first, first + 1, first + 2))


@cache
def _cells() -> tuple[SceneObject, ...]:
    rng = Random(61028)
    meshes: dict[tuple[int, int], MeshData] = {}
    for (ax, az), (bx, bz) in pairwise(TRAIL):
        dx, dz = bx - ax, bz - az
        length = hypot(dx, dz)
        dx, dz = dx / length, dz / length
        for side in (-1, 1):
            steps = round(length / 0.46)
            for j in range(steps):
                t = (j + rng.random()) / steps * length
                cx, cz = ax + dx * t, az + dz * t
                bed = value_noise(cx * 0.16 + side * 11.0, cz * 0.16)
                width = 2.65 + 0.89 * bed + 0.56 * sin(0.11 * cx + 0.12 * cz + side)
                for _ in range(rng.randrange(4, 8)):
                    drift = rng.uniform(-0.40, 0.40)
                    across = side * (1.16 + width * rng.random() ** 1.37)
                    wx, wz = (
                        cx + dx * drift + dz * across,
                        cz + dz * drift - dx * across,
                    )
                    path = trail_distance(wx, wz)
                    if path < 1.08 or any(
                        hypot(wx - rx, wz - rz) < 0.36 for rx, rz in RECORDER_POSITIONS
                    ):
                        continue
                    moisture = value_noise(wx * 0.42 + 20.0, wz * 0.42)
                    if rng.random() > 0.73 + 0.20 * moisture + 0.10 * bed:
                        continue
                    key = floor(wx / _CELL), floor(wz / _CELL)
                    if key not in meshes:
                        meshes[key] = MeshData([], [])
                    mesh = meshes[key]
                    ox, oz = (key[0] + 0.5) * _CELL, (key[1] + 0.5) * _CELL
                    draw = rng.random()
                    size = rng.uniform(0.62, 1.42) * (
                        0.74 + 0.20 * min(2.1, path - 1.0)
                    )
                    fern = draw < 0.15 + 0.05 * moisture
                    if (fern or draw >= 0.23) and clear_verge(wx, wz):
                        # Generate into a throwaway mesh so the unchanged trail
                        # past the hollow retains its original seeded sequence.
                        mesh = MeshData([], [])
                    if fern:
                        _fern(mesh, ox, oz, wx, wz, size * 1.31, rng)
                    elif draw < 0.23:
                        _litter(mesh, ox, oz, wx, wz, rng)
                    else:
                        pale = rng.random() + 0.57 * bed
                        palette = (
                            3
                            if pale > 1.13
                            else 2
                            if pale < 0.14
                            else 1
                            if moisture < -0.18
                            else 0
                        )
                        _tuft(mesh, ox, oz, wx, wz, size, palette, rng)
    atlas = foliage_atlas()
    return tuple(
        SceneObject(
            mesh=mesh,
            position=Position(x=(i + 0.5) * _CELL, z=(j + 0.5) * _CELL),
            texture=atlas,
            material=_LIT,
        )
        for (i, j), mesh in sorted(meshes.items())
        if mesh.indices
    )


def verge_objects() -> list[SceneObject]:
    """Return the cell-centered native draws, sharing cached meshes and their woodland atlas."""
    return list(_cells())
