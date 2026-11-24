"""Douglas-firs on the approach to Fern Hollow, placed in metres."""

from dataclasses import dataclass, replace
from functools import cache
from itertools import batched
from math import cos, hypot, radians, sin

from engine.geometry import Color, MeshData, Position, Scale
from engine.scene import Material, SceneObject

from .layout import HOLLOW_FIR, SUN_DIRECTION
from .source_assets.hero_tree import tree_parts
from .terrain import height_at
from .trail_materials import trail_texture
from .weather import ForestMaterial


@dataclass(frozen=True, slots=True)
class _Fir:
    x: float
    z: float
    yaw: float
    width: float
    height: float
    lod: int
    tint: Color


_FIRS = (
    _Fir(*HOLLOW_FIR, 192.0, 1.0, 1.0, 0, Color(1.0, 0.99, 0.97)),
    # The uphill fir and the tall tree beyond the bend share a lighter crown.
    _Fir(-18.71, -25.41, 73.0, 0.62, 0.71, 1, Color(0.90, 0.96, 0.93)),
    _Fir(-26.51, -10.57, 287.0, 0.91, 0.84, 1, Color(0.95, 0.95, 0.87)),
)


def leaves_canopy_space(x: float, z: float) -> bool:
    """Reserve the new stems and a slim window for sun on the lower trunk."""
    if any(hypot(x - fir.x, z - fir.z) < 3.7 * fir.width for fir in _FIRS):
        return False
    dx, dz = x - HOLLOW_FIR[0], z - HOLLOW_FIR[1]
    length = hypot(SUN_DIRECTION.x, SUN_DIRECTION.z)
    sx, sz = SUN_DIRECTION.x / length, SUN_DIRECTION.z / length
    along, across = dx * sx + dz * sz, dx * sz - dz * sx
    if 15.0 < along < 33.0 and abs(across) < 1.7:
        return False
    # Openings up-sun of successive bends let daylight reach the tread and
    # granite shoulders. The remaining boughs still break up the patch edges.
    for px, pz, width in ((-2.0, -36.0, 3.8), (-11.0, -24.5, 3.5), (-17.0, -14.3, 2.8)):
        dx, dz = x - px, z - pz
        ahead = dx * sx + dz * sz
        if 10 < ahead < 38 and abs(dx * sz - dz * sx) < width * (
            0.68 + 0.32 * sin((ahead - 10) * 0.112)
        ):
            return False
    return True


@cache
def fir_obstacles() -> tuple[tuple[float, float, float], ...]:
    return tuple((fir.x, fir.z, 0.70 * fir.width) for fir in _FIRS)


def _fit_base(mesh: MeshData, fir: _Fir, *, bark: bool = False) -> MeshData:
    """Seat the root flare on the actual walking surface while the stem stays upright."""
    cy, sy = cos(radians(fir.yaw)), sin(radians(fir.yaw))
    ground = height_at(fir.x, fir.z)
    # The correction fades out above the flare. Only the lowest vertices need
    # new positions and normals; the entire upper tree keeps its source data.
    vertices = list(mesh.vertices)
    for i, v in enumerate(vertices):
        if bark:
            # An uneven collar rises on the sheltered side and follows the
            # upper shoulders of buttresses. The shader breaks its edge on bark relief.
            side = 0.28 * cos(v.x * 3.1 - v.z) + 0.16 * sin(v.z * 6.4 + v.x)
            ceiling = 0.72 + side
            mask = min(0.97, max(0.0, (ceiling - v.y) * 1.74))
            v = replace(v, color=Color(v.color.red, v.color.green, mask))
            vertices[i] = v
        if v.y >= 1.45:
            continue
        x = fir.x + fir.width * (cy * v.x + sy * v.z)
        z = fir.z + fir.width * (cy * v.z - sy * v.x)
        t = max(0.0, (v.y - 0.30) / 1.15)
        fade = 1.0 - t * t * (3.0 - 2.0 * t)
        dy = (height_at(x, z) - ground) / fir.height
        dx = (height_at(x + 0.1, z) - height_at(x - 0.1, z)) / 0.2
        dz = (height_at(x, z + 0.1) - height_at(x, z - 0.1)) / 0.2
        n = v.normal
        assert n is not None
        # Inverse-transpose of the local height deformation.
        ny = n.y / (1.0 - dy * 6.0 * t * (1.0 - t) / 1.15)
        slope = ny * fade * fir.width / fir.height
        normal = Position(
            x=n.x - slope * (cy * dx - sy * dz),
            y=ny,
            z=n.z - slope * (sy * dx + cy * dz),
        )
        vertices[i] = replace(
            v, y=v.y + fade * dy, normal=normal.scaled(1 / normal.length())
        )
    return MeshData(vertices, mesh.indices)


def _height_bands(mesh: MeshData) -> tuple[MeshData, ...]:
    """Keep high boughs independently cullable as a walker passes below them."""
    bands = tuple(MeshData([], []) for _ in range(3))
    remaps: list[dict[int, int]] = [{}, {}, {}]
    for a, b, c in batched(mesh.indices, 3):
        # Assign whole triangles by their lowest point, keeping the minimum
        # height of each upper band's bounds at its actual cut (10 or 16 m).
        y = min(mesh.vertices[a].y, mesh.vertices[b].y, mesh.vertices[c].y)
        level = int(y >= 10.0) + int(y >= 16.0)
        band, remap = bands[level], remaps[level]
        for index in (a, b, c):
            local = remap.setdefault(index, len(band.vertices))
            if local == len(band.vertices):
                band.vertices.append(mesh.vertices[index])
            band.indices.append(local)
    return bands


@cache
def fir_objects() -> tuple[SceneObject, ...]:
    textures = {
        "bark": trail_texture("fir_bark"),
        "heartwood": None,
        "needles": trail_texture("fir_spray"),
    }
    objects = []
    for fir in _FIRS:
        base = Position(x=fir.x, y=height_at(fir.x, fir.z) - 0.018, z=fir.z)
        for kind, mesh in tree_parts(fir.lod).items():
            fitted = (
                mesh if kind == "needles" else _fit_base(mesh, fir, bark=kind == "bark")
            )
            bands = (
                _height_bands(fitted)
                if fir.lod == 0 and kind in ("bark", "needles")
                else (fitted,)
            )
            for band in bands:
                objects.append(
                    SceneObject(
                        mesh=band,
                        position=base,
                        rotation_y_degrees=fir.yaw,
                        scale=Scale(x=fir.width, y=fir.height, z=fir.width),
                        tint=fir.tint,
                        texture=textures[kind],
                        material=(
                            ForestMaterial(kind="root_bark", casts=True)
                            if kind == "bark"
                            else Material(lit=True)
                        ),
                    )
                )
    return tuple(objects)
