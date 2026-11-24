"""Sword ferns growing in pockets along the wet side of the Fern Hollow trail."""

from functools import cache
from math import cos, floor, hypot, sin, tau
from random import Random

from engine.assets import TextureData
from engine.geometry import MeshData, Position
from engine.mesh_builder import MeshBuilder
from engine.scene import Material, SceneObject

from .layout import HOLLOW_FIR, RECORDER_POSITIONS, trail_offset
from .source_assets.fern import fern_mesh
from .terrain import height_at, trail_distance, value_noise


@cache
def _sites() -> tuple[tuple[float, float, float, int], ...]:
    from .landmarks import landmark_obstacles
    from .vegetation import trunk_obstacles

    tx, tz = HOLLOW_FIR
    # Larger crowns collect on sheltered banks. A few small plants spill out
    # toward the trail, with breaks of bare litter between these separate beds.
    beds = (
        (*trail_offset(1, -2.7, -4.5), 1.45, 5),
        (*trail_offset(1, 3.4, -1.2), 1.2, 3),
        (*trail_offset(2, -2.15, -5.1), 1.5, 6),
        (*trail_offset(2, 3.45, -2.7), 1.95, 7),
        (*trail_offset(2, -3.6, 1.7), 1.35, 4),
        (*trail_offset(3, 2.65, -6.3), 1.25, 4),
        (*trail_offset(3, -3.8, -3.8), 1.65, 5),
        (tx - 1.45, tz - 1.55, 1.05, 4),
        (tx + 1.80, tz + 0.80, 1.65, 6),
        (tx - 1.25, tz + 2.35, 1.5, 4),
    )
    obstacles = (*trunk_obstacles(), *landmark_obstacles())
    rx, rz = RECORDER_POSITIONS[0]
    rng = Random(91274)
    placed: list[tuple[float, float, float, int]] = []
    for bx, bz, radius, target in beds:
        for _ in range(target * 12):
            angle, spread = rng.random() * tau, radius * rng.random() ** 0.5
            x, z = bx + spread * cos(angle), bz + 0.83 * spread * sin(angle)
            size = rng.uniform(0.43, 0.89) * (1 - 0.24 * spread / radius)
            if (
                trail_distance(x, z) < 1.27 + size * 0.7
                or hypot(tx - x, tz - z) < 1.35
                or hypot(rx - x, rz - z) < 0.70 + size * 0.42
                or any(hypot(x - a, z - b) < r + 0.30 for a, b, r in obstacles)
                or any(hypot(x - a, z - b) < 0.48 * (s + size) for a, b, s, _ in placed)
            ):
                continue
            placed.append((x, z, size, rng.randrange(2**31)))
            target -= 1
            if target == 0:
                break
    return tuple(placed)


def clear_verge(x: float, z: float) -> bool:
    """Leave a break in the sedges for fern crowns and the occasional open needle bed."""
    if not (-50 < z < -15 and -24 < x < 9):
        return False
    if value_noise(0.44 * x + 36, 0.39 * z) > 0.16 and trail_distance(x, z) < 5.2:
        return True
    return any(
        (x - fx) ** 2 + (z - fz) ** 2 < (0.36 + size * 0.76) ** 2
        for fx, fz, size, _ in _sites()
    )


@cache
def _patch_meshes() -> tuple[MeshData, ...]:
    patches: dict[int, MeshBuilder] = {}
    for x, z, size, seed in _sites():
        key = floor((z + 50.0) / 9.0)
        if key not in patches:
            patches[key] = MeshBuilder()
        fronds = fern_mesh(size, seed=seed)
        y = height_at(x, z) - 0.025 * size
        dx = height_at(x + 0.5, z) - height_at(x - 0.5, z)
        dz = height_at(x, z + 0.5) - height_at(x, z - 0.5)
        # Tilt the rosette's ground plane onto the hillside, keeping its stalks upright.
        hillside = (1, dx, 0, 0, 0, 1, 0, 0, 0, dz, 1, 0, x, y, z, 1)
        patches[key].add_mesh(fronds, transform=hillside)
    return tuple(mesh for key in sorted(patches) for mesh in patches[key].build())


def hollow_fern_objects(texture: TextureData) -> list[SceneObject]:
    return [
        SceneObject(
            mesh=m, position=Position(), texture=texture, material=Material(lit=True)
        )
        for m in _patch_meshes()
    ]
