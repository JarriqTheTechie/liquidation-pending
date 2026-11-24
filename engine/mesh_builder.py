"""Assemble static indexed triangles sharing a texture and material."""

from dataclasses import dataclass
from math import isfinite

from .geometry import (
    WHITE, Color, Matrix, MeshData, Position, Transform, Vertex, _inverse_affine, _transform_point,
)


@dataclass(frozen=True, slots=True)
class AtlasRegion:
    """A rectangle in texture pixels, measured from the top left."""

    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        if not all(type(n) is int for n in (self.x, self.y, self.width, self.height)):
            raise ValueError("Atlas coordinates and dimensions must be integers")
        if min(self.x, self.y) < 0 or min(self.width, self.height) < 1:
            raise ValueError("Expected nonnegative atlas coordinates and positive dimensions")

    def uv_bounds(self, texture_width: int, texture_height: int) -> tuple[float, float, float, float]:
        right, bottom = self.x + self.width, self.y + self.height
        if type(texture_width) is not int or type(texture_height) is not int:
            raise ValueError("Texture dimensions must be integers")
        if right > texture_width or bottom > texture_height:
            raise ValueError("Atlas region extends outside its texture")
        return self.x / texture_width, self.y / texture_height, right / texture_width, bottom / texture_height


type _Corner = Position | tuple[float, float, float]
_CAPACITY = 1 << 16
_UNIT_UVS = (0., 0., 1., 1.)


def _baked_vertices(mesh: MeshData, transform: Transform | Matrix | None, tint: Color,
                    uv: tuple[float, float, float, float]) -> list[Vertex]:
    matrix = transform.matrix() if isinstance(transform, Transform) else transform
    if matrix is not None and (len(matrix) != 16 or matrix[3::4] != (0, 0, 0, 1)
                               or not all(isfinite(value) for value in matrix)):
        raise ValueError("Expected a finite affine transform")
    try:
        inverse = _inverse_affine(matrix) if matrix is not None else None
    except ZeroDivisionError as exc:
        raise ValueError("Expected an invertible transform") from exc
    # Generate missing normals on the full source so reflected geometry and
    # vertices shared across chunk boundaries retain their original lighting.
    need_normals = matrix is not None or len(mesh.vertices) > _CAPACITY
    sums = mesh._normal_sums() if need_normals and any(v.normal is None for v in mesh.vertices) else None
    vertices: list[Vertex] = []
    for i, vertex in enumerate(mesh.vertices):
        normal = vertex.normal
        if normal is None and sums is not None:
            x, y, z = sums[i]
            normal = Position(x=x, y=y, z=z)
        if normal is not None and inverse is not None:
            # Multiply by the transpose of the inverse linear transform.
            x, y, z = normal.x, normal.y, normal.z
            normal = Position(x=inverse[0]*x + inverse[1]*y + inverse[2]*z,
                              y=inverse[4]*x + inverse[5]*y + inverse[6]*z,
                              z=inverse[8]*x + inverse[9]*y + inverse[10]*z)
        if normal is not None and need_normals:
            normal = normal.scaled(1 / (normal.length() or 1))
        point = Position(x=vertex.x, y=vertex.y, z=vertex.z)
        if matrix is not None:
            point = _transform_point(matrix, point)
        color = Color(tint.red * vertex.color.red, tint.green * vertex.color.green, tint.blue * vertex.color.blue)
        vertices.append(Vertex(x=point.x, y=point.y, z=point.z, color=color, normal=normal, alpha=vertex.alpha,
                               u=uv[0] + vertex.u * (uv[2] - uv[0]), v=uv[1] + vertex.v * (uv[3] - uv[1])))
    return vertices


class MeshBuilder:
    """Bake placements at append time. Each output chunk fits 16-bit indexed drawing."""

    def __init__(self) -> None:
        self._chunks: list[MeshData] = []

    def add_mesh(self, mesh: MeshData, *, transform: Transform | Matrix | None = None,
                 tint: Color = WHITE, region: AtlasRegion | None = None,
                 texture_size: tuple[int, int] | None = None) -> None:
        """Append triangles in source order, optionally mapping their UVs into an atlas cell."""
        if (region is None) != (texture_size is None):
            raise ValueError("Supply an atlas region and its texture size together")
        uv = region.uv_bounds(*texture_size) if region is not None and texture_size is not None else _UNIT_UVS
        indices = mesh.indices
        if len(indices) % 3:
            raise ValueError("Expected a complete list of indexed triangles")
        if not indices:
            return
        if any(type(i) is not int or i < 0 or i >= len(mesh.vertices) for i in indices):
            raise ValueError("Mesh index refers to a missing vertex")

        if transform is None and tint == WHITE and uv == _UNIT_UVS and len(mesh.vertices) <= _CAPACITY:
            vertices = mesh.vertices
        else:
            vertices = _baked_vertices(mesh, transform, tint, uv)
        if len(vertices) <= _CAPACITY:
            if not self._chunks or len(self._chunks[-1].vertices) + len(vertices) > _CAPACITY:
                self._chunks.append(MeshData([], []))
            chunk = self._chunks[-1]
            base = len(chunk.vertices)
            chunk.vertices.extend(vertices)
            chunk.indices.extend(base + i for i in indices)
            return

        # Large source meshes may reference any vertex at any time. Remap each
        # triangle's indices and duplicate only the vertices shared across chunks.
        remap: dict[int, int] = {}
        for start in range(0, len(indices), 3):
            triangle = indices[start:start + 3]
            needed = len(set(triangle).difference(remap))
            if not self._chunks or len(self._chunks[-1].vertices) + needed > _CAPACITY:
                self._chunks.append(MeshData([], []))
                remap.clear()
            chunk = self._chunks[-1]
            for source in triangle:
                if source not in remap:
                    remap[source] = len(chunk.vertices)
                    chunk.vertices.append(vertices[source])
                chunk.indices.append(remap[source])

    def add_quad(self, top_left: _Corner, top_right: _Corner, bottom_right: _Corner, bottom_left: _Corner,
                 *, tint: Color = WHITE, transform: Transform | Matrix | None = None,
                 region: AtlasRegion | None = None, texture_size: tuple[int, int] | None = None,
                 uv_bounds: tuple[float, float, float, float] = _UNIT_UVS) -> None:
        """Append two triangles. UV bounds use normalized coordinates within the supplied region."""
        u0, v0, u1, v1 = uv_bounds
        vertices: list[Vertex] = []
        for point, u, v in ((top_left, u0, v0), (top_right, u1, v0),
                            (bottom_right, u1, v1), (bottom_left, u0, v1)):
            x, y, z = (point.x, point.y, point.z) if isinstance(point, Position) else point
            vertices.append(Vertex(x=x, y=y, z=z, u=u, v=v, color=tint))
        self.add_mesh(MeshData(vertices, [0, 1, 2, 0, 2, 3]), transform=transform,
                      region=region, texture_size=texture_size)

    def build(self) -> tuple[MeshData, ...]:
        """Return independent snapshots, suitable for one draw per chunk."""
        return tuple(MeshData(mesh.vertices.copy(), mesh.indices.copy()) for mesh in self._chunks)
