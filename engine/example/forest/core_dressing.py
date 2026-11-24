"""Locally fitted plants and glacial rock at the two upper survey stations."""

from dataclasses import dataclass, replace
from functools import cache
from math import cos, radians, sin

from engine.geometry import MeshData, Position
from engine.scene import SceneObject

from .layout import trail_offset
from .stream_mesh import PreparedMesh
from .terrain import height_at
from .wilderness_art import asset_parts


@dataclass(frozen=True, slots=True)
class _Placement:
    name: str
    side: float
    along: float
    scale: float
    yaw: float
    lod: int = 0


_BANKS = (
    # The granite shelf emerges uphill of the erratic. Low fronds still leave
    # the two high lobes of Split Rock visible from its recorder and bird perches.
    (
        6,
        (
            _Placement("granite_slab", -6, -4, 0.74, 28),
            _Placement("deer_fern", -4.3, -3.5, 0.98, 26),
            _Placement("deer_fern", -3.1, -3.2, 0.80, 137),
            _Placement("deer_fern", -5.35, -2.27, 0.92, 229),
            _Placement("deer_fern", -6.0, -2.18, 0.61, 8),
            _Placement("sword_fern", -5.73, -1.81, 0.78, 166),
            _Placement("salal", -6.37, -0.39, 0.72, 234),
            _Placement("moss_boulder", -5.0, 2.45, 0.54, 211),
        ),
    ),
    # The broken fir and regeneration occupy the inland shoulder at the last
    # bend. The north-facing view from the lookout rail stays open.
    (
        10,
        (
            _Placement("broken_fir", -7.50, -1.0, 0.47, 247, 1),
            _Placement("splintered_stump", -4.65, 1.28, 0.60, 215),
            _Placement("fir_seedling", -4.20, 0.48, 0.78, 75),
            _Placement("fir_seedling", -5.45, 1.98, 1.14, 304),
            _Placement("huckleberry", -5.88, 2.72, 0.82, 131),
            _Placement("huckleberry", -7.3, 1.67, 0.65, 236),
            _Placement("sedge", -3.80, 1.13, 0.74, 305),
        ),
    ),
)


@cache
def core_wilderness_obstacles() -> tuple[tuple[float, float, float], ...]:
    discs = []
    for index, plants in _BANKS:
        for p in plants:
            x, z = trail_offset(index, p.side, p.along)
            if p.name == "granite_slab":
                a = radians(p.yaw)
                for t in (-1.16, 0, 1.16):
                    discs.append(
                        (
                            x + t * p.scale * cos(a),
                            z - t * p.scale * sin(a),
                            1.08 * p.scale,
                        )
                    )
            elif p.name in ("broken_fir", "splintered_stump", "moss_boulder"):
                radius = {
                    "broken_fir": 0.63,
                    "splintered_stump": 0.70,
                    "moss_boulder": 1.1,
                }[p.name]
                discs.append((x, z, radius * p.scale))
    return tuple(discs)


@cache
def core_wilderness_objects() -> tuple[SceneObject, ...]:
    result: list[SceneObject] = []
    for index, plants in _BANKS:
        batches: dict[int, SceneObject] = {}
        for p in plants:
            x, z = trail_offset(index, p.side, p.along)
            y = height_at(x, z)
            angle = radians(p.yaw)
            co, si = cos(angle), sin(angle)
            # Follow the bank with the low plants. The fir keeps its upright
            # stem and puts its flared, partially buried roots into the slope.
            dx = height_at(x + 0.5, z) - height_at(x - 0.5, z)
            dz = height_at(x, z + 0.5) - height_at(x, z - 0.5)
            for part in asset_parts(p.name, p.lod):
                key = id(part.material)
                if key not in batches:
                    batches[key] = replace(part, mesh=MeshData([], []))
                mesh = batches[key].mesh
                base = len(mesh.vertices)
                for v in part.mesh.vertices:
                    assert v.normal is not None
                    ox, oz = (
                        p.scale * (v.x * co + v.z * si),
                        p.scale * (v.z * co - v.x * si),
                    )
                    fade = (
                        max(0.0, min(1.0, 1 - v.y)) if p.name == "broken_fir" else 1.0
                    )
                    n = v.normal
                    normal = Position(
                        x=co * n.x + si * n.z - dx * n.y * fade,
                        y=n.y,
                        z=co * n.z - si * n.x - dz * n.y * fade,
                    )
                    mesh.vertices.append(
                        replace(
                            v,
                            x=x + ox,
                            z=z + oz,
                            y=y + (dx * ox + dz * oz) * fade + p.scale * (v.y - 0.026),
                            normal=normal.scaled(1 / normal.length()),
                        )
                    )
                mesh.indices.extend(base + i for i in part.mesh.indices)
        result.extend(
            replace(part, mesh=PreparedMesh.from_mesh(part.mesh))
            for part in batches.values()
        )
    return tuple(result)
