"""Distant stands of spruce on the lower mountain slopes beyond the playable forest."""

from __future__ import annotations

from functools import cache
from math import cos, hypot, sin, tau
from random import Random

from engine.geometry import Color, MeshData, Position, Vertex
from engine.scene import SceneObject

from .foliage_texture import treeline_atlas
from .layout import SUN_DIRECTION
from .terrain import height_at, value_noise


def _needle_color(light: float, haze: float, warmth: float) -> Color:
    # At the far end of the valley the shadow side takes on the color of the air.
    return Color(
        (0.19 + warmth) * light * (1 - haze) + 0.52 * haze,
        0.32 * light * (1 - haze) + 0.61 * haze,
        (0.225 - warmth) * light * (1 - haze) + 0.64 * haze,
    )


def _tree(
    mesh: MeshData,
    x: float,
    y: float,
    z: float,
    height: float,
    spread: float,
    distance: float,
    exposure: float,
    rng: Random,
) -> None:
    angle = rng.random() * tau
    crown_sides = rng.choice((4, 4, 5))
    warmth = rng.uniform(-0.02, 0.04)
    haze = 0.07 + 0.30 * min(1.0, max(0.0, (distance - 60) / 102))
    # An open-grown spruce keeps low limbs. Crowded and wind-exposed trees
    # carry the live crown higher, sometimes on a leader that leans downhill.
    skirt = rng.triangular(0.09, 0.54, 0.20)
    lean = rng.uniform(0.012, 0.11) * height
    lean_x, lean_z = lean * cos(angle), lean * sin(angle)
    # A visibly round stem and a tapered opaque core give the crown its interior volume.
    neutral = (1.5 / 256, 126.5 / 128)
    start = len(mesh.vertices)
    for y_frac, r in ((-0.075, 0.025), (0.60, 0.012)):
        for i in range(3):
            a = angle + i * tau / 3
            normal = Position(x=cos(a), z=sin(a))
            light = 0.83 + 0.17 * normal.dot(SUN_DIRECTION)
            color = Color(
                (0.25 + 0.09 * haze) * light,
                (0.23 + 0.14 * haze) * light,
                (0.21 + 0.17 * haze) * light,
            )
            mesh.vertices.append(
                Vertex(
                    x=x + r * height * normal.x,
                    y=y + height * y_frac,
                    z=z + r * height * normal.z,
                    color=color,
                    u=neutral[0],
                    v=neutral[1],
                    normal=normal,
                )
            )
    for i in range(3):
        j = (i + 1) % 3
        mesh.indices.extend(
            (
                start + i,
                start + i + 3,
                start + j,
                start + j,
                start + i + 3,
                start + j + 3,
            )
        )
    start = len(mesh.vertices)
    for i in range(crown_sides):
        a = angle + i * tau / crown_sides
        nx, nz = cos(a), sin(a)
        n = Position(x=nx * 0.94, y=0.341, z=nz * 0.94)
        light = 0.51 + exposure * (0.32 + 0.24 * n.dot(SUN_DIRECTION))
        mesh.vertices.append(
            Vertex(
                x=x + 0.34 * spread * nx,
                y=y + height * (skirt + 0.15),
                z=z + 0.34 * spread * nz,
                color=_needle_color(light, haze, warmth),
                u=neutral[0],
                v=neutral[1],
                normal=n,
            )
        )
    top = len(mesh.vertices)
    mesh.vertices.append(
        Vertex(
            x=x + lean_x,
            y=y + height * 0.96,
            z=z + lean_z,
            color=_needle_color(0.74 + 0.46 * exposure, haze, warmth),
            u=neutral[0],
            v=neutral[1],
            normal=Position(y=1),
        )
    )
    for i in range(crown_sides):
        mesh.indices.extend((start + i, top, start + (i + 1) % crown_sides))

    # Radial boughs curve around the woody core. Their cutout edge carries the secondary
    # branches even from the lookout; each bough has a differently lit outer face.
    for i in range(crown_sides):
        a = angle + (i + rng.uniform(-0.08, 0.08)) * tau / crown_sides
        width = spread * rng.uniform(0.64, 1.21)
        variant = rng.randrange(2)
        bottom = skirt + rng.uniform(-0.06, 0.10)
        bend = rng.uniform(0.26, 0.67)
        first = len(mesh.vertices)
        for row in range(2):
            for u in (0.0, 0.48, 1.0):
                turn = a + bend * u - 0.20 * row
                dx, dz = cos(turn), sin(turn)
                n = Position(x=0.76 * dx, y=0.65, z=0.76 * dz)
                light = (
                    0.56
                    + 0.15 * u
                    + 0.18 * row
                    + exposure * (0.20 + 0.64 * max(0.0, n.dot(SUN_DIRECTION)))
                )
                r = width * u * (1.0 - 0.16 * row)
                mesh.vertices.append(
                    Vertex(
                        x=x + dx * r + lean_x * row,
                        y=y + height * (bottom if not row else 1.0),
                        z=z + dz * r + lean_z * row,
                        color=_needle_color(light, haze, warmth),
                        u=(variant + 0.012 + 0.976 * u) / 2,
                        v=0.017 if row else 0.962,
                        normal=n,
                    )
                )
        mesh.indices.extend(
            (
                first,
                first + 1,
                first + 3,
                first + 1,
                first + 4,
                first + 3,
                first + 1,
                first + 2,
                first + 4,
                first + 2,
                first + 5,
                first + 4,
            )
        )


@cache
def _slopes() -> tuple[SceneObject, ...]:
    rng = Random(16563)
    atlas = treeline_atlas()
    mesh = MeshData([], [])
    draws = []
    for i in range(-57, 58):
        for j in range(-57, 58):
            x, z = (
                (i + rng.uniform(-0.47, 0.47)) * 3.05,
                (j + rng.uniform(-0.47, 0.47)) * 3.05,
            )
            distance = hypot(x, z)
            if max(abs(x), abs(z)) < 65.0 or distance > 173.0:
                continue
            patch = value_noise(x * 0.053 - 7.0, z * 0.055 + 22.0)
            wide = value_noise(x * 0.018 + 11.0, z * 0.016 - 13.0)
            y = height_at(x, z)
            # A broken tree line winds across the lower ridges. Bare rock dominates
            # the summits and steep gullies while the sheltered basins grow dense.
            tree_line = 48.0 + 8.0 * wide + 5.0 * patch
            if y > tree_line + 3.0 or distance > 158.0 + 12.0 * wide + 5.0 * patch:
                continue
            dx = (height_at(x + 1.5, z) - height_at(x - 1.5, z)) / 3.0
            dz = (height_at(x, z + 1.5) - height_at(x, z - 1.5)) / 3.0
            slope = hypot(dx, dz)
            chance = (0.56 + 0.54 * patch + 0.21 * wide) * min(
                1.0, max(0.0, (1.35 - slope) / 0.83)
            )
            chance *= min(1.0, max(0.0, (tree_line + 3.0 - y) / 12.0))
            if rng.random() > chance:
                continue
            size = rng.triangular(0.50, 1.45, 0.95) * (
                1.0 - 0.19 * min(1.0, max(0.0, y - 21.0) / 25.0)
            )
            h = size * (9.78 + 1.66 * wide + 1.05 * patch + rng.uniform(-0.95, 0.95))
            w = h * rng.uniform(0.17, 0.33)
            facing = (
                SUN_DIRECTION.y - dx * SUN_DIRECTION.x - dz * SUN_DIRECTION.z
            ) / hypot(1, slope)
            # A crest between the tree and the fixed afternoon sun shades the whole stand.
            light_horizon = max(
                (height_at(x + SUN_DIRECTION.x * step, z + SUN_DIRECTION.z * step) - y)
                / step
                for step in (12.0, 28.0)
            )
            sky_opening = min(
                1.0, max(0.0, (SUN_DIRECTION.y - light_horizon) * 5 + 0.30)
            )
            exposure = min(1.0, max(0.0, facing + 0.10)) * sky_opening
            if len(mesh.vertices) > 63000:
                draws.append(SceneObject(position=Position(), mesh=mesh, texture=atlas))
                mesh = MeshData([], [])
            _tree(mesh, x, y, z, h, w, distance, exposure, rng)
    if mesh.indices:
        draws.append(SceneObject(position=Position(), mesh=mesh, texture=atlas))
    return tuple(draws)


def distant_forest_objects() -> list[SceneObject]:
    """Static, fog-colored slope meshes, independently drawable from the walkable woodland."""
    return list(_slopes())
