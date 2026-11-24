"""Distance representations matched to orthographic captures of each full tree."""

import json
from functools import cache
from pathlib import Path

from engine.geometry import WHITE, MeshData, Vertex

from .wilderness_mesh import point, unit
from .wilderness_species import TALL


@cache
def _bounds() -> dict[str, list[float]]:
    data: dict[str, list[float]] = json.loads(
        (
            Path(__file__).resolve().parent.parent / "assets" / "wilderness_crowns.json"
        ).read_text(encoding="utf8")
    )
    return data


def crown_mesh(name: str) -> MeshData:
    x0, y0, z0, x1, y1, z1 = _bounds()[name]
    idx = TALL.index(name)
    mesh = MeshData([], [])
    # Two perpendicular captured silhouettes share the source tree's exact
    # dimensions. Soft outward normals keep foliage lit consistently as the camera turns.
    for view, plane in enumerate(
        (
            ((x0, y0, 0.0), (x1, y0, 0.0), (x0, y1, 0.0), (x1, y1, 0.0)),
            ((0.0, y0, z1), (0.0, y0, z0), (0.0, y1, z1), (0.0, y1, z0)),
        )
    ):
        begin = len(mesh.vertices)
        for j, (x, y, z) in enumerate(plane):
            u, v = j % 2, 1 - j // 2
            # Select pixel centers, retaining the capture's transparent guard region.
            s = (idx + (0.5 + u * 255) / 256) / len(TALL)
            t = (view + (0.5 + v * 511) / 512) / 2
            n = unit(
                point(
                    (2 * u - 1) * (0.38 if not view else 0),
                    0.87,
                    (1 - 2 * u) * (0.38 if view else 0),
                )
            )
            mesh.vertices.append(Vertex(x=x, y=y, z=z, color=WHITE, u=s, v=t, normal=n))
        mesh.indices.extend(
            (begin, begin + 1, begin + 2, begin + 1, begin + 3, begin + 2)
        )
    return mesh
