"""A distant granite divide above the headwaters of the first watershed."""

from functools import lru_cache
from math import atan2, cos, degrees, hypot, sin

from engine.geometry import Color, MeshData, Position, Transform, Vertex
from engine.scene import SceneObject

from .stream_mesh import PreparedMesh
from .terrain import value_noise
from .weather import ForestMaterial
from .wilderness import World


def _smooth(lo: float, hi: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - lo) / (hi - lo)))
    return t * t * (3.0 - 2.0 * t)


@lru_cache(maxsize=2)
def _massif(seed: int) -> PreparedMesh:
    # A single finite watershed with two broken cirque headwalls. Physical
    # dimensions are metres; ridge lines and channels run down the grade.
    phase = (seed % 241) * 0.31
    step = 22.0
    cols, rows = 199, 85
    heights: list[float] = []
    gullies: list[float] = []
    for j in range(rows):
        z = (j - 42) * step
        for i in range(cols):
            x = (i - 99) * step
            crest = (
                70 * sin(x / 310 + phase)
                + 79 * sin(x / 178 + phase * 0.3)
                + 110 * value_noise(x / 380, phase)
            )
            peak = max(
                0.0,
                1710 - abs(x - 35) * 1.07,
                1360 - abs(x + 615) * 0.91,
                1280 - abs(x - 690) * 1.07,
                760 - abs(x + 1290) * 0.90,
            )
            taper = max(0.0, 1.0 - abs(z - crest) / (1010 + 70 * sin(x / 370)))
            side = 32 * value_noise(x / 185, z / 167 + phase) + 20 * value_noise(
                x / 61 + phase, z / 59
            )
            gully_axis = x + 0.34 * (z - crest) + side + 26 * sin(z / 177 + x / 241)
            chutes = 1.0 - _smooth(
                0.08, 0.67, abs(sin(gully_axis / 88 + 0.91 * sin(x / 278)))
            )
            ground = peak * taper**1.13
            roof = _smooth(180, 950, ground)
            rib = 95 * abs(value_noise(x / 156 + phase, z / 280)) + 43 * value_noise(
                x / 66, z / 88 + phase
            )
            heights.append(ground + roof * (rib - 115 * chutes) - 75)
            gullies.append(chutes)
    vertices = []
    for j in range(rows):
        for i in range(cols):
            k = j * cols + i
            x, z = (i - 99) * step, (j - 42) * step
            h = heights[k]
            dx = (
                heights[j * cols + min(i + 1, cols - 1)]
                - heights[j * cols + max(i - 1, 0)]
            ) / (2 * step)
            dz = (
                heights[min(j + 1, rows - 1) * cols + i]
                - heights[max(j - 1, 0) * cols + i]
            ) / (2 * step)
            length = hypot(dx, 1.0, dz)
            normal = Position(x=-dx / length, y=1 / length, z=-dz / length)
            grain = value_noise(x / 59 + phase, z / 41) + 0.47 * value_noise(
                x / 27, z / 30 + phase
            )
            bedrock = _smooth(240, 740, h + 83 * grain)
            stone = 0.45 + 0.065 * grain + 0.035 * cos((h + 0.23 * x) / 73)
            color = Color(
                0.20 + bedrock * (stone - 0.20),
                0.265 + bedrock * (stone + 0.025 - 0.265),
                0.245 + bedrock * (stone + 0.045 - 0.245),
            )
            # Residual snow lodges in sheltered channels and less exposed
            # benches. Steep ribs stay visibly granite all the way to the crest.
            catchment = 0.66 * gullies[k] + 0.87 * normal.y + 0.12 * grain
            snow = _smooth(690, 1300, h) * _smooth(0.58, 1.18, catchment)
            snow = max(
                snow, 0.34 * _smooth(1380, 1700, h) * _smooth(0.25, 0.70, normal.y)
            )
            color = Color(
                *(
                    a + (b - a) * snow
                    for a, b in zip(color, (0.90, 0.92, 0.94), strict=True)
                )
            )
            vertices.append(Vertex(x=x, y=h, z=z, color=color, normal=normal))
    indices: list[int] = []
    for j in range(rows - 1):
        for i in range(cols - 1):
            a = j * cols + i
            b = a + cols
            indices.extend(
                (a, b, b + 1, a, b + 1, a + 1)
                if (i + j) % 2
                else (a, b, a + 1, a + 1, b, b + 1)
            )
    return PreparedMesh.from_mesh(MeshData(vertices, indices))


def alpine_divide(world: World, origin_anchor: Transform) -> SceneObject:
    basin = world.basin(0, 0)
    distance = 5600.0
    return SceneObject(
        mesh=_massif(world.seed),
        transform=origin_anchor,
        position=Position(
            x=basin.x + distance * basin.axis_x,
            y=basin.elevation,
            z=basin.z + distance * basin.axis_z,
        ),
        rotation_y_degrees=degrees(atan2(basin.axis_x, basin.axis_z)),
        material=ForestMaterial(kind="alpine", casts=False),
    )
