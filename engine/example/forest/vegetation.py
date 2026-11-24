"""Trees and forest-floor plants for Alderwatch, grown from repeatable local meshes."""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cache
from math import atan, ceil, cos, degrees, floor, hypot, pi, radians, sin, tau
from random import Random

from engine.geometry import (
    Color,
    MeshData,
    Position,
    Scale,
    Vertex,
)
from engine.scene import Material, SceneObject

from .foliage_texture import foliage_atlas
from .hollow_firs import fir_objects, fir_obstacles, leaves_canopy_space
from .hollow_floor import clear_verge
from .layout import SPAWN, STATIONS
from .terrain import height_at, trail_distance
from .verges import verge_objects

_BARK, _BIRCH, _STONE, _SPRUCE, _FIR, _LEAVES, _FERN, _HERB, _SOIL = range(9)
_LIT = Material(lit=True)
_UP = Position(y=1)
_X = Position(x=1)
_SEEDS = (631, 317, 47, 724, 49, 321, 71, 476)
_SPECIES = (_SPRUCE, _SPRUCE, _SPRUCE, _FIR, _FIR, _BIRCH, _BIRCH, _BIRCH)


def _unit(p: Position) -> Position:
    return p.scaled(1 / p.length())


def _step(p: Position, angle: float, distance: float, dy: float) -> Position:
    return Position(
        x=p.x + cos(angle) * distance, y=p.y + dy, z=p.z + sin(angle) * distance
    )


def _tint(r: float, g: float, b: float, light: float = 1.0) -> Color:
    return Color(min(1.0, r * light), min(1.0, g * light), min(1.0, b * light))


def _vertex(
    p: Position, normal: Position, color: Color, tile: int, u: float, v: float
) -> Vertex:
    # Inset into each atlas cell so linear filtering cannot sample the neighboring plant.
    return Vertex(
        x=p.x,
        y=p.y,
        z=p.z,
        normal=normal,
        color=color,
        u=(tile % 3 + 0.009 + 0.982 * u) / 3,
        v=(tile // 3 + 0.009 + 0.982 * v) / 3,
    )


def _wood(
    mesh: MeshData,
    spine: tuple[Position, ...],
    radii: tuple[float, ...],
    sides: int,
    tile: int,
    light: float = 1.0,
) -> None:
    """Sweep a bark-textured, fluted branch through its actual forks."""
    axis = _unit(spine[-1] - spine[0])
    reference = _X if abs(axis.y) > 0.80 else _UP
    # Split where the bark repeats. Its furrows keep the same physical length on
    # the flared base, tall stem and thin branches of a tree.
    repeat = 2.25 if tile == _BIRCH else 1.95
    path = [spine[0]]
    widths = [radii[0]]
    phase = (0.23 + 0.34 * spine[0].y + 0.27 * spine[0].x) % 1.0
    arcs = [phase]
    for j in range(1, len(spine)):
        joint, end = spine[j - 1], spine[j]
        delta = end - joint
        advance = delta.length() / repeat
        first = arcs[-1]
        last = first + advance
        for split in range(floor(first) + 1, ceil(last - 1e-8)):
            t = (split - first) / advance
            path.append(joint + delta.scaled(t))
            widths.append(radii[j - 1] + (radii[j] - radii[j - 1]) * t)
            arcs.append(float(split))
        path.append(end)
        widths.append(radii[j])
        arcs.append(last)
    bark_width = min(1.0, max(0.036, tau * max(radii) / 1.9))
    u_start = (1 - bark_width) * (
        (0.29 * spine[0].y + 0.73 * axis.x + 0.37 * axis.z) % 1.0
    )
    rings: list[list[tuple[Position, Position]]] = []
    for j, (center, radius) in enumerate(zip(path, widths, strict=True)):
        tangent = _unit(path[min(j + 1, len(path) - 1)] - path[max(0, j - 1)])
        right = _unit(tangent.cross(reference))
        front = right.cross(tangent)
        ring = []
        for i in range(sides + 1):
            a = tau * i / sides
            n = right.scaled(cos(a)) + front.scaled(sin(a))
            r = radius * (
                1
                + 0.055 * cos(5 * a + 0.51 + 0.48 * j)
                + 0.039 * sin(3 * a + 1 - 0.27 * j)
            )
            ring.append((center + n.scaled(r), n))
        rings.append(ring)
    for j in range(len(rings) - 1):
        start = len(mesh.vertices)
        cycle = floor((arcs[j] + arcs[j + 1]) * 0.5)
        for row in (0, 1):
            color = _tint(
                1.0, 0.99, 0.96, light * (0.85 + 0.15 * (j + row) / (len(rings) - 1))
            )
            v = min(1.0, max(0.0, 1 - (arcs[j + row] - cycle)))
            for i, (p, n) in enumerate(rings[j + row]):
                mesh.vertices.append(
                    _vertex(p, n, color, tile, u_start + bark_width * i / sides, v)
                )
        for i in range(sides):
            a = start + i
            b = a + sides + 1
            mesh.indices.extend((a, b, a + 1, a + 1, b, b + 1))


def _spray(
    mesh: MeshData,
    origin: Position,
    angle: float,
    length: float,
    width: float,
    rise: float,
    arch: float,
    roll: float,
    tile: int,
    color: Color,
    *,
    short: bool = False,
) -> None:
    """A curved bough bearing an alpha-cutout of its secondary twigs and needles."""
    start = len(mesh.vertices)
    dx, dz = cos(angle), sin(angle)
    rows = (0.0, 1.0) if short else (0.0, 0.48, 1.0)
    for t in rows:
        radius = width * (0.76 + 0.24 * sin(pi * t))
        cy = origin.y + rise * t + arch * (4 * t * (1 - t))
        slope = (rise + 4 * arch * (1 - 2 * t)) / length
        row_tint = color
        if tile in (_SPRUCE, _FIR):
            row_tint = _tint(
                color.red * (0.73 + 0.27 * t),
                color.green * (0.80 + 0.20 * t),
                color.blue * (0.87 + 0.13 * t),
            )
        for column in (-1, 0, 1):
            sideways = column * radius
            fold = (0.24 + 0.16 * t) * abs(sideways)
            y = cy + sideways * roll - fold
            p = Position(
                x=origin.x + dx * length * t - dz * sideways,
                y=y,
                z=origin.z + dz * length * t + dx * sideways,
            )
            tilt = column * (0.24 + 0.16 * t) - roll
            n = _unit(
                Position(x=-slope * dx - tilt * dz, y=1.0, z=-slope * dz + tilt * dx)
            )
            mesh.vertices.append(_vertex(p, n, row_tint, tile, (column + 1) / 2, 1 - t))
    for row in range(len(rows) - 1):
        for column in (0, 1):
            a = start + 3 * row + column
            mesh.indices.extend((a, a + 1, a + 3, a + 1, a + 4, a + 3))


def _roots(mesh: MeshData, rng: Random, radius: float, tile: int) -> None:
    for i in range(6):
        angle = tau * i / 6 + rng.uniform(-0.29, 0.29)
        root = Position(y=rng.uniform(0.15, 0.45))
        middle = _step(root, angle, radius * 1.25, -root.y + 0.04)
        tip = _step(middle, angle + 0.2, radius * rng.uniform(1.2, 2.5), -0.36)
        _wood(
            mesh,
            (root, middle, tip),
            (radius * 0.6, radius * 0.46, 0.024),
            5,
            tile,
            0.90,
        )


def _trunk_dimensions(rng: Random, species: int) -> tuple[float, float]:
    if species == _BIRCH:
        return rng.uniform(12.8, 15.2), rng.uniform(0.21, 0.27)
    height = rng.uniform(13.2, 17.5) if species == _FIR else rng.uniform(15.4, 19.2)
    return height, height * (0.023 if species == _FIR else 0.021)


def _broken_limb(
    mesh: MeshData,
    origin: Position,
    angle: float,
    span: float,
    thickness: float,
    rng: Random,
    light: float,
) -> None:
    """A branch collar with a fractured end and exposed heartwood."""
    elbow = _step(origin, angle, span * 0.46, -span * 0.12)
    tip = _step(
        elbow,
        angle + rng.uniform(-0.27, 0.27),
        span * 0.54,
        span * rng.uniform(0.12, 0.58),
    )
    _wood(
        mesh,
        (origin, elbow, tip),
        (thickness * 1.35, thickness * 0.72, thickness * 0.45),
        7,
        _BARK,
        light,
    )
    axis = _unit(tip - elbow)
    tangent = _unit(axis.cross(_UP))
    bitangent = tangent.cross(axis)
    center = len(mesh.vertices)
    mesh.vertices.append(
        _vertex(tip, axis, Color(0.74, 0.58, 0.39), _BIRCH, 0.44, 0.31)
    )
    for i in range(7):
        a = tau * i / 7
        radial = tangent.scaled(cos(a)) + bitangent.scaled(sin(a))
        end = (
            tip
            + radial.scaled(thickness * 0.46)
            + axis.scaled(rng.uniform(0.0, thickness * 0.70))
        )
        mesh.vertices.append(
            _vertex(
                end,
                axis,
                Color(0.84, 0.69, 0.46),
                _BIRCH,
                0.44 + 0.035 * cos(a),
                0.31 + 0.035 * sin(a),
            )
        )
    for i in range(7):
        mesh.indices.extend((center, center + 1 + (i + 1) % 7, center + i + 1))
    if span > 0.96:
        spur = _step(
            elbow,
            angle + rng.choice((-0.87, 0.87)),
            span * 0.33,
            span * rng.uniform(0.15, 0.36),
        )
        _wood(
            mesh, (elbow, spur), (thickness * 0.35, thickness * 0.12), 4, _BARK, light
        )


def _conifer(seed: int, tile: int, *, mature: bool = False) -> MeshData:
    rng = Random(seed)
    mesh = MeshData([], [])
    height, radius = _trunk_dimensions(rng, tile)
    fir = tile == _FIR
    radius *= 1.32 if mature else 1.0
    lean_x, lean_z = rng.uniform(-2.1, 2.1), rng.uniform(-1.6, 1.6)
    sway = rng.uniform(-1.2, 1.2)

    def center(t: float) -> Position:
        return Position(
            x=lean_x * t * t + sway * sin(t * 6.0) * t,
            y=t * height,
            z=lean_z * t * t - 0.23 * sin(t * 5.4) * t,
        )

    trunk = (
        Position(y=-1.24),
        center(0.017),
        center(0.047),
        center(0.12),
        center(0.31),
        center(0.52),
        center(0.75),
        center(0.93),
        center(1),
    )
    _wood(
        mesh,
        trunk,
        tuple(
            radius * r for r in (1.60, 1.35, 1.09, 0.94, 0.78, 0.61, 0.41, 0.16, 0.022)
        ),
        17 if mature else 10,
        _BARK,
    )
    _roots(mesh, rng, radius, _BARK)
    crown_base = rng.uniform(0.31, 0.49) if mature else rng.uniform(0.16, 0.34)
    for i in range(10 if mature else 5):
        t = rng.uniform(0.072, crown_base + 0.03)
        a = i * 2.40 + rng.uniform(-0.5, 0.5)
        origin = _step(center(t), a, radius * (1.0 - 0.62 * t) * 0.70, 0.0)
        _broken_limb(
            mesh,
            origin,
            a,
            rng.uniform(0.24, 1.60),
            rng.uniform(0.055, 0.13),
            rng,
            0.88,
        )
    tiers = rng.randrange(8, 12) if mature else rng.randrange(9, 13)
    spread = rng.uniform(3.55, 4.65) if fir else rng.uniform(3.35, 4.23)
    if mature:
        spread *= 1.08
    azimuth = rng.random() * tau
    windward = rng.random() * tau
    gap = rng.uniform(0.25, 0.63)
    for ring in range(tiers):
        fraction = ring / tiers
        t = crown_base + (1 - crown_base) * (ring + rng.uniform(-0.21, 0.21)) / tiers
        widest = 0.76 + 0.24 * sin(pi * min(1.0, fraction * 3.2) / 2)
        span = spread * (1 - fraction) ** (0.80 if fir else 0.69) * widest
        count = rng.choice((5, 6, 7)) if ring < tiers - 3 else 5
        azimuth += rng.uniform(0.37, 1.3)
        for i in range(count):
            a = azimuth + tau * i / count + rng.uniform(-0.16, 0.16)
            exposure = 0.5 + 0.5 * cos(a - windward - 0.55 * fraction)
            length = span * rng.uniform(0.78, 1.19) * (0.81 + 0.34 * exposure)
            p = center(t + rng.uniform(-0.025, 0.025))
            if abs(fraction - gap) < 0.22 and exposure < 0.32:
                if rng.random() < 0.55:
                    _broken_limb(
                        mesh, p, a, length * rng.uniform(0.23, 0.59), 0.095, rng, 0.79
                    )
                continue
            droop = length * (
                rng.uniform(-0.23, 0.10) if fir else rng.uniform(-0.45, -0.14)
            )
            rise = 0.62 * fraction**2.4 * length + droop
            elbow = _step(p, a, length * 0.43, -0.05 * length)
            tip = _step(p, a + 0.04, length * 0.91, rise)
            _wood(
                mesh,
                (p, elbow, tip),
                (0.018 + 0.018 * length, 0.012 + 0.009 * length, 0.007),
                4,
                _BARK,
                0.73,
            )
            light = rng.uniform(0.87, 1.04) * (0.83 + 0.17 * fraction)
            color = _tint(0.88 + 0.11 * fraction, 0.98, 0.96, light)
            _spray(
                mesh,
                _step(p, a, 0.075 * length, -0.015),
                a,
                length,
                length * (0.40 if fir else 0.35),
                rise,
                0.09 * length,
                rng.uniform(-0.28, 0.28),
                tile,
                color,
            )
            # The sprays hang away from each other in depth on both sides of this limb.
            for side in (-1, 1):
                reach = rng.uniform(0.34, 0.50)
                start = _step(p, a, reach * length, rise * reach + 0.06 * length)
                side_length = length * rng.uniform(0.48, 0.69)
                side_rise = (
                    side_length * rng.uniform(-0.35, 0.08) + 0.22 * fraction * length
                )
                _spray(
                    mesh,
                    start,
                    a + side * rng.uniform(0.54, 0.88),
                    side_length,
                    side_length * 0.35,
                    side_rise,
                    0.06 * length,
                    side * rng.uniform(0.08, 0.40),
                    tile,
                    color,
                    short=True,
                )
            # Needled branchlets spread from both sides of the woody limb, then fall in
            # overlapping curtains. Their rolled planes show needle mass from beneath.
            for j in range(rng.randrange(2, 5) if fraction < 0.75 else 2):
                side = -1 if j % 2 else 1
                reach = rng.uniform(0.22, 0.43) + 0.33 * (j // 2)
                brush = _step(p, a, reach * length, rise * reach + 0.08 * length)
                side_angle = a + side * rng.uniform(0.58, 1.03)
                brush_length = length * rng.uniform(0.45, 0.70) * (1.06 - 0.32 * reach)
                brush = _step(brush, side_angle, 0.085 * length, -0.045 * length)
                fall = brush_length * (
                    rng.uniform(0.48, 0.85) if fir else rng.uniform(0.72, 1.08)
                )
                _spray(
                    mesh,
                    brush,
                    side_angle,
                    brush_length,
                    brush_length * rng.uniform(0.34, 0.54),
                    -fall,
                    0.16 * brush_length,
                    side * rng.uniform(0.50, 1.30),
                    tile,
                    color,
                )
            if ring > tiers - 4:
                _spray(
                    mesh,
                    p,
                    a + 0.44,
                    length * 0.69,
                    length * 0.35,
                    0.71 * length,
                    0.11 * length,
                    rng.uniform(-0.78, 0.78),
                    tile,
                    color,
                    short=True,
                )
    for i in range(7):
        t = 0.938 + i * 0.007
        length = (1.02 - t) * height
        _spray(
            mesh,
            center(t),
            2.40 * i,
            length * 0.40,
            length * 0.26,
            length * 0.72,
            0.065 * length,
            0.74 * sin(i),
            tile,
            _tint(0.86, 0.97, 1.0),
            short=True,
        )
    return mesh


def _birch(seed: int, *, mature: bool = False) -> MeshData:
    rng = Random(seed)
    mesh = MeshData([], [])
    h, radius = _trunk_dimensions(rng, _BIRCH)
    radius *= 1.32 if mature else 1.0
    crown = rng.random() * tau
    p = Position(y=-0.51)
    fork = _step(
        p,
        crown,
        rng.uniform(0.51, 1.25) if mature else 0.26,
        h * (rng.uniform(0.29, 0.43) if mature else 0.42),
    )
    _wood(
        mesh,
        (p, Position(y=0.34), _step(p, crown, 0.13, h * 0.22), fork),
        (radius * 1.44, radius * 1.10, radius * 0.87, radius * 0.72),
        16 if mature else 10,
        _BIRCH,
    )
    _roots(mesh, rng, radius, _BIRCH)
    if mature:
        for i in range(4):
            t = rng.uniform(0.15, 0.87)
            a = crown + i * 2.4
            origin = _step(p + (fork - p).scaled(t), a, 0.65 * radius, 0.0)
            _broken_limb(mesh, origin, a, rng.uniform(0.25, 0.74), 0.078, rng, 0.91)
    for k in range(3):
        a = crown + k * 2.27
        base = fork if k < 2 else _step(p, crown, 0.16, h * 0.28)
        extent = rng.uniform(1.10, 2.50) if k != 2 else 2.34
        peak = _step(base, a, extent, h * (0.6 if k < 2 else 0.53))
        limb = _step(base, a + 0.22, extent * 0.52, (peak.y - base.y) * 0.51)
        _wood(
            mesh,
            (base, limb, peak),
            (radius * (0.64 if k == 0 else 0.50), 0.091, 0.011),
            7,
            _BIRCH,
        )
        for j in range(9):
            t = 0.09 + 0.86 * j / 9 + rng.uniform(-0.035, 0.035)
            origin = base + (peak - base).scaled(t)
            angle = a + j * 2.40 + rng.uniform(-0.4, 0.4)
            reach = (1.12 + 1.36 * (1 - t) ** 0.67) * rng.uniform(0.76, 1.22)
            rise = rng.uniform(0.9, 1.8) + 0.45 * t
            elbow = _step(origin, angle, reach * 0.53, rise * 0.36)
            tip = _step(origin, angle + 0.12, reach, rise)
            _wood(mesh, (origin, elbow, tip), (0.062, 0.044, 0.008), 5, _BIRCH)
            for side in (-1, 0, 1):
                twig = angle + side * rng.uniform(0.52, 1.17)
                start = elbow if side else tip
                twig_length = rng.uniform(0.83, 1.33)
                knee = _step(start, twig, twig_length * 0.50, rng.uniform(0.41, 0.77))
                end = _step(
                    knee, twig + 0.17, twig_length * 0.50, rng.uniform(-0.18, 0.28)
                )
                _wood(mesh, (start, knee, end), (0.032, 0.022, 0.006), 4, _BARK)
                light = rng.uniform(0.83, 1.0) * (0.94 + 0.06 * t)
                color = _tint(0.91, 1.0, 0.85, light)
                _spray(
                    mesh,
                    knee,
                    twig,
                    twig_length * 1.16,
                    0.64,
                    rng.uniform(-0.61, 0.20),
                    0.17,
                    rng.uniform(-0.68, 0.68),
                    _LEAVES,
                    color,
                )
                _spray(
                    mesh,
                    start,
                    twig - 0.68,
                    twig_length * 0.87,
                    0.52,
                    0.44,
                    0.18,
                    -0.46,
                    _LEAVES,
                    color,
                    short=True,
                )
                _spray(
                    mesh,
                    knee,
                    twig + 0.77,
                    twig_length * 0.88,
                    0.53,
                    -0.43,
                    0.10,
                    0.56,
                    _LEAVES,
                    color,
                    short=True,
                )
    return mesh


def _fern_patch(seed: int, heath: bool) -> MeshData:
    rng = Random(seed)
    mesh = MeshData([], [])
    for i in range(rng.randrange(3, 6)):
        a = i * 2.40 + rng.uniform(-0.4, 0.4)
        r = 0.0 if i == 0 else rng.uniform(0.27, 0.76)
        center = _step(Position(), a, r, -0.14)
        scale = rng.uniform(0.72, 1.08)
        if heath:
            for j in range(6):
                direction = j * tau / 6 + rng.uniform(-0.32, 0.32)
                length = scale * rng.uniform(0.32, 0.59)
                tip = _step(
                    center, direction, length * 0.68, scale * rng.uniform(0.4, 0.81)
                )
                _wood(mesh, (center, tip), (0.021, 0.007), 4, _BARK, 0.89)
                for k in (-1, 0, 1):
                    joint = center + (tip - center).scaled(0.62 + 0.08 * k)
                    _spray(
                        mesh,
                        joint,
                        direction + k * 0.97,
                        length,
                        0.22 * scale,
                        0.32 * scale,
                        0.07 * scale,
                        k * 0.42,
                        _HERB,
                        _tint(0.94, 1.0, 0.92),
                        short=True,
                    )
        else:
            for j in range(9):
                direction = j * 2.40 + rng.uniform(-0.33, 0.33)
                length = scale * rng.uniform(0.45, 1.02)
                # Young interior fronds stand upright; older ones bow out over the litter.
                rise = rng.uniform(0.26, 0.50) * scale + (1 - length) * 0.41
                _spray(
                    mesh,
                    center,
                    direction,
                    length,
                    0.26 * length,
                    rise,
                    0.27 * scale,
                    rng.uniform(-0.42, 0.42),
                    _FERN,
                    _tint(0.94, 1.0, 0.86, rng.uniform(0.86, 1.0)),
                )
    return mesh


def _stones(seed: int) -> MeshData:
    rng = Random(seed)
    mesh = MeshData([], [])
    for stone in range(rng.randrange(3, 6)):
        a = stone * 2.40
        center = _step(Position(), a, rng.uniform(0.57, 1.24) if stone else 0.0, -0.17)
        radius = rng.uniform(0.21, 0.48) if stone else rng.uniform(0.65, 0.94)
        size_x, size_z = (
            radius * rng.uniform(0.88, 1.36),
            radius * rng.uniform(0.72, 1.03),
        )
        height = radius * rng.uniform(0.73, 1.18)
        sides = 8
        outline = [rng.uniform(0.85, 1.16) for _ in range(sides)]
        rings = []
        for spread, elevation in (
            (0.64, -0.44),
            (1.0, 0.23),
            (0.76, 0.73),
            (0.26, 0.98),
        ):
            ring = []
            for i in range(sides):
                angle = tau * i / sides + 0.19 * elevation
                x = size_x * spread * outline[i] * cos(angle)
                z = size_z * spread * outline[i] * sin(angle)
                y = height * (elevation + rng.uniform(-0.07, 0.07))
                ring.append(center + Position(x=x, y=y, z=z))
            rings.append(ring)
        for j in range(len(rings) - 1):
            for i in range(sides):
                k = (i + 1) % sides
                corners = (rings[j][i], rings[j + 1][i], rings[j + 1][k], rings[j][k])
                n = _unit((corners[1] - corners[0]).cross(corners[2] - corners[0]))
                shade = rng.uniform(0.84, 1.0)
                tint = _tint(0.87 + 0.05 * j, 0.91 + 0.04 * j, 0.87 - 0.06 * j, shade)
                start = len(mesh.vertices)
                for point, (u, v) in zip(
                    corners,
                    ((0.0, 1.0), (0.0, 0.0), (1.0, 0.0), (1.0, 1.0)),
                    strict=True,
                ):
                    mesh.vertices.append(_vertex(point, n, tint, _STONE, u, v))
                mesh.indices.extend(
                    (start, start + 1, start + 2, start, start + 2, start + 3)
                )
        start = len(mesh.vertices)
        for i, point in enumerate(rings[-1]):
            a = tau * i / sides
            mesh.vertices.append(
                _vertex(
                    point,
                    _UP,
                    _tint(0.85, 0.96, 0.74),
                    _STONE,
                    0.5 + 0.45 * cos(a),
                    0.5 + 0.45 * sin(a),
                )
            )
        for i in range(1, sides - 1):
            mesh.indices.extend((start, start + i + 1, start + i))
    return mesh


@dataclass(frozen=True, slots=True)
class _Plant:
    model: int
    x: float
    z: float
    yaw: float
    width: float
    height: float
    tint: Color


def _station_distance(x: float, z: float) -> float:
    return min(hypot(x - station.x, z - station.z) for station in STATIONS)


def _lookout_vista(x: float, z: float) -> bool:
    # Leave an opening down the far slope to the ridges, widening in the distance.
    return z > 47.0 and 3.0 < x - (z - 47.0) * 0.63 < 16.0 + (z - 47.0) * 0.34


@cache
def _stand() -> tuple[_Plant, ...]:
    rng = Random(3921)
    trees: list[_Plant] = []
    cells: dict[tuple[int, int], list[_Plant]] = {}
    while len(trees) < 364:
        x, z = rng.uniform(-64.0, 64.0), rng.uniform(-64.0, 64.0)
        if (
            trail_distance(x, z) < 3.55
            or _station_distance(x, z) < 5.1
            or hypot(x - SPAWN[0], z - SPAWN[1]) < 5.65
            or _lookout_vista(x, z)
        ):
            continue
        # The density waxes and wanes across the slope and thins in the drainage hollow.
        if abs(x - 29.0 - 5 * sin(z / 14.0)) < 3.8 and rng.random() < 0.74:
            continue
        copse = (
            0.61 + 0.21 * sin(x * 0.12 + z * 0.072) + 0.12 * cos(z * 0.165 - x * 0.031)
        )
        if rng.random() > copse:
            continue
        cx, cz = int((x + 64.0) // 5), int((z + 64.0) // 5)
        if any(
            hypot(x - tree.x, z - tree.z) < 3.90
            for ix in (cx - 1, cx, cx + 1)
            for iz in (cz - 1, cz, cz + 1)
            for tree in cells.get((ix, iz), ())
        ):
            continue
        birch_chance = 0.19 + 0.09 * sin(0.11 * x + 0.056 * z) + 0.05 * cos(0.14 * z)
        if rng.random() < birch_chance:
            model = rng.randrange(5, 8)
        elif rng.random() < 0.44:
            model = rng.randrange(3, 5)
        else:
            model = rng.randrange(3)
        width = rng.uniform(0.76, 1.17)
        height = width * rng.uniform(0.84, 1.16)
        if rng.random() < 0.12:
            width *= 0.64
            height *= 0.63
        tone = rng.uniform(0.87, 1.0)
        tint = _tint(rng.uniform(0.92, 1.0), 1.0, rng.uniform(0.88, 1.0), tone)
        tree = _Plant(model, x, z, rng.uniform(0, 360), width, height, tint)
        trees.append(tree)
        cells.setdefault((cx, cz), []).append(tree)
    # The last switchback passes between a wind-pruned fir and a pale birch;
    # their stems frame the recorder and fall away as the walker reaches the rail.
    for x, z in ((4.0, 42.6), (13.8, 46.8)):
        i = min(range(len(trees)), key=lambda i: hypot(trees[i].x - x, trees[i].z - z))
        tree = trees[i]
        trees[i] = replace(
            tree, x=x, z=z, width=max(1.10, tree.width), height=max(1.05, tree.height)
        )
    return tuple(trees)


def _mature(tree: _Plant) -> bool:
    return (
        tree.model < len(_SPECIES)
        and tree.width >= 0.74
        and trail_distance(tree.x, tree.z) <= 8.5
    )


@cache
def _retained_stand() -> tuple[_Plant, ...]:
    # Preserve the random sequence of the established woodland outside the hollow.
    return tuple(t for t in _stand() if leaves_canopy_space(t.x, t.z))


@cache
def trunk_obstacles() -> tuple[tuple[float, float, float], ...]:
    """World-space trunk discs at walking height, matching the rendered species and scale."""
    radii = tuple(
        _trunk_dimensions(Random(seed), species)[1]
        for seed, species in zip(_SEEDS, _SPECIES, strict=True)
    )
    return (
        tuple(
            (t.x, t.z, radii[t.model] * t.width * (1.32 if _mature(t) else 1.0))
            for t in _retained_stand()
        )
        + fir_obstacles()
    )


@cache
def _understory() -> tuple[_Plant, ...]:
    rng = Random(807)
    floor: list[_Plant] = []
    while len(floor) < 155:
        x, z = rng.uniform(-60.0, 60.0), rng.uniform(-58.0, 60.0)
        distance = trail_distance(x, z)
        # Concentrate the ground cover where the player can see the individual fronds.
        if distance < 2.55 or (distance > 9.2 and rng.random() < 0.92):
            continue
        if _station_distance(x, z) < 2.65 or hypot(x - SPAWN[0], z - SPAWN[1]) < 2.65:
            continue
        if any(hypot(x - t.x, z - t.z) < 1.2 for t in _stand()):
            continue
        if any(hypot(x - p.x, z - p.z) < 1.48 for p in floor):
            continue
        pick = rng.random()
        model = (
            rng.randrange(8, 11)
            if pick < 0.54
            else rng.randrange(11, 13)
            if pick < 0.79
            else rng.randrange(13, 16)
        )
        width = rng.uniform(0.7, 1.30)
        floor.append(
            _Plant(
                model,
                x,
                z,
                rng.uniform(0, 360),
                width,
                width * rng.uniform(0.84, 1.06),
                _tint(0.98, 1.0, 0.90, rng.uniform(0.86, 1.0)),
            )
        )
    return tuple(floor)


@cache
def _meshes() -> tuple[MeshData, ...]:
    return (
        tuple(_conifer(_SEEDS[i], _SPECIES[i]) for i in range(5))
        + tuple(_birch(i) for i in _SEEDS[5:])
        + tuple(_fern_patch(i, False) for i in (490, 32, 76))
        + tuple(_fern_patch(i, True) for i in (208, 539))
        + tuple(_stones(i) for i in (174, 502, 98))
    )


@cache
def _mature_tree(model: int) -> MeshData:
    species, seed = _SPECIES[model], _SEEDS[model]
    return (
        _birch(seed, mature=True)
        if species == _BIRCH
        else _conifer(seed, species, mature=True)
    )


def forest_objects() -> list[SceneObject]:
    """Return independently placed native draws sharing the species meshes and botanical atlas."""
    texture = foliage_atlas()
    meshes = _meshes()
    objects = []
    for p in (*_retained_stand(), *_understory()):
        pitch, roll = 0.0, 0.0
        if p.model >= len(_SPECIES):
            if (p.model < 13 and clear_verge(p.x, p.z)) or any(
                hypot(p.x - x, p.z - z) < 2 * radius for x, z, radius in fir_obstacles()
            ):
                continue
            # Lay a patch of ferns or stones against the hillside in its own rotated axes.
            dx = height_at(p.x + 0.5, p.z) - height_at(p.x - 0.5, p.z)
            dz = height_at(p.x, p.z + 0.5) - height_at(p.x, p.z - 0.5)
            yaw = radians(p.yaw)
            pitch = atan(dx * sin(yaw) + dz * cos(yaw))
            roll = atan((dx * cos(yaw) - dz * sin(yaw)) * cos(pitch))
        objects.append(
            SceneObject(
                position=Position(x=p.x, y=height_at(p.x, p.z), z=p.z),
                pitch_degrees=degrees(pitch),
                roll_degrees=degrees(roll),
                rotation_y_degrees=p.yaw,
                scale=Scale(x=p.width, y=p.height, z=p.width),
                tint=p.tint,
                mesh=_mature_tree(p.model) if _mature(p) else meshes[p.model],
                texture=texture,
                material=_LIT,
            )
        )
    return [*objects, *verge_objects(), *fir_objects()]
