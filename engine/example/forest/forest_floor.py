"""Paint the authored reserve with the same ground layers used by the backcountry."""

from dataclasses import replace
from math import hypot

from engine.geometry import Color, MeshData, Position
from engine.scene import SceneObject

from .fieldstones import earth_reveal
from .layout import HOLLOW_FIR
from .terrain import trail_distance, value_noise
from .weather import ForestMaterial
from .wilderness import CORE, STEP, World


def leaf_cover(world: World, x: float, z: float) -> float:
    """Broadleaf litter clusters below alder and along disturbed, damp verges."""
    return {"old_growth": 0.16, "upland": 0.10, "storm_gap": 0.40, "shore": 0.71}[
        world.habitat_at(x, z)
    ]


def woodland_weights(
    world: World, x: float, z: float, slope: float
) -> tuple[float, float]:
    """Return dry-ground coverage and the local moss mask for a terrain vertex."""
    habitat = world.habitat_at(x, z)
    moss = {"old_growth": 0.74, "upland": 0.57, "storm_gap": 0.53, "shore": 0.70}[
        habitat
    ]
    moss += 0.34 * value_noise(x / 10 + 52, z / 12) + 0.29 * value_noise(x / 27, z / 34)
    moss -= min(0.33, max(0.0, slope - 0.50) * 0.54)
    moss *= 1 - 0.85 * earth_reveal(world, x, z)
    edge = (world.bank_distance(x, z) - 0.7 + 1.8 * value_noise(x / 5, z / 7)) / 6.0
    edge = max(0.0, min(1.0, edge))
    return edge * edge * (3 - 2 * edge), max(0.0, min(1.0, moss))


def survey_floor(world: World, ground: list[SceneObject]) -> list[SceneObject]:
    surface = ForestMaterial(kind="floor")
    result = []
    weights: dict[tuple[float, float], tuple[float, float, Color, Position | None]] = {}
    for obj in ground:
        vertices = []
        for v in obj.mesh.vertices:
            key = (v.x, v.z)
            if key not in weights:
                x, z = key
                normal = v.normal
                slope = (
                    hypot(normal.x, normal.z) / max(0.01, normal.y) if normal else 0.0
                )
                tread = min(1.0, max(0.0, (trail_distance(x, z) - 0.48) / 1.85))
                bank = max(0.0, min(1.0, (6.0 - world.bank_distance(x, z)) / 6.0))
                damp = 0.46 + 0.40 * value_noise(x / 11 + 52, z / 12)
                damp += 0.20 * value_noise(x / 3.5 + 9, z / 4.3) - 0.23 * slope
                roots = max(0.0, 1 - hypot(x - HOLLOW_FIR[0], z - HOLLOW_FIR[1]) / 6)
                moss = max(0.0, min(1.0, (damp + roots * 0.33) * tread + bank * 0.1))
                exposed = earth_reveal(world, x, z)
                moss *= 1 - 0.85 * exposed
                tread *= 1 - 0.65 * exposed
                margin = max(abs(x), abs(z)) - (CORE - 14)
                if margin > 0:
                    dx = (
                        world.node(x + STEP, z).height - world.node(x - STEP, z).height
                    ) / (2 * STEP)
                    dz = (
                        world.node(x, z + STEP).height - world.node(x, z - STEP).height
                    ) / (2 * STEP)
                    dry, outer_moss = woodland_weights(world, x, z, hypot(dx, dz))
                    t = min(1.0, margin / 14)
                    t *= t * (3 - 2 * t)
                    moss += (outer_moss - moss) * t
                    bank += (1.0 - dry - bank) * t
                    if margin >= 14:
                        n = Position(x=-dx, y=1.0, z=-dz)
                        normal = n.scaled(1 / n.length())
                weights[key] = (
                    tread,
                    moss,
                    Color(
                        bank,
                        min(0.94, leaf_cover(world, x, z) + 0.24 * (1 - tread)),
                        1.0,
                    ),
                    normal,
                )
            tread, moss, tint, normal = weights[key]
            vertices.append(replace(v, u=tread, v=moss, color=tint, normal=normal))
        result.append(
            replace(obj, mesh=MeshData(vertices, obj.mesh.indices), material=surface)
        )
    return result
