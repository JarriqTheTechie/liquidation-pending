"""Prepare a chunk's GPU geometry while it still belongs to its streaming worker."""

from array import array
from collections.abc import Iterator, Sequence
from math import hypot
from struct import Struct
from typing import cast, overload

from engine.geometry import Color, MeshData, Position, Vertex

from .stream_pacing import yield_stream

_VERTEX = Struct("=11f")
type _Bounds = tuple[float, float, float, float, float, float]


class _PackedVertices(Sequence[Vertex]):
    """Read back an immutable streamed mesh without retaining a Python object per vertex."""

    def __init__(self, data: bytes) -> None:
        self.data = data

    def __len__(self) -> int:
        return len(self.data) // _VERTEX.size

    @overload
    def __getitem__(self, key: int) -> Vertex: ...
    @overload
    def __getitem__(self, key: slice) -> list[Vertex]: ...

    def __getitem__(self, key: int | slice) -> Vertex | list[Vertex]:
        if isinstance(key, slice):
            return [self[i] for i in range(*key.indices(len(self)))]
        if key < 0:
            key += len(self)
        if key < 0 or key >= len(self):
            raise IndexError("Stream vertex index outside mesh")
        x, y, z, r, g, b, u, v, nx, ny, nz = _VERTEX.unpack_from(
            self.data, key * _VERTEX.size
        )
        return Vertex(
            x=x,
            y=y,
            z=z,
            color=Color(r, g, b),
            u=u,
            v=v,
            normal=Position(x=nx, y=ny, z=nz),
        )


class _PackedIndices(Sequence[int]):
    """Share the upload's 16-bit indices with CPU readers and release the builder list."""

    def __init__(self, data: bytes) -> None:
        self.view = memoryview(data).cast("H")

    def __len__(self) -> int:
        return len(self.view)

    @overload
    def __getitem__(self, key: int) -> int: ...
    @overload
    def __getitem__(self, key: slice) -> list[int]: ...

    def __getitem__(self, key: int | slice) -> int | list[int]:
        if isinstance(key, slice):
            return list(self.view[key])
        return int(self.view[key])

    def __iter__(self) -> Iterator[int]:
        return iter(self.view)


class PreparedMesh(MeshData):
    _packed: bytes
    packed_indices: bytes
    bounds: _Bounds

    @classmethod
    def from_packed(
        cls, vertices: bytes, indices: list[int], bounds: _Bounds
    ) -> "PreparedMesh":
        if len(vertices) % _VERTEX.size:
            raise ValueError("Incomplete packed stream vertex")
        view = _PackedVertices(vertices)
        if indices and (min(indices) < 0 or max(indices) >= min(len(view), 65536)):
            raise ValueError("Stream geometry exceeds its local vertex/index range")
        # MeshData also serves editors and builders with mutable vertex lists.
        # This completed worker product is read-only; indexing and iteration
        # decode the identical GPU float32 layout on demand for inspection.
        encoded = array("H", indices).tobytes()
        result = cls(cast(list[Vertex], view), cast(list[int], _PackedIndices(encoded)))
        result._packed = vertices
        result.packed_indices = encoded
        result.bounds = bounds
        return result

    @classmethod
    def from_mesh(cls, mesh: MeshData) -> "PreparedMesh":
        if isinstance(mesh, cls):
            return mesh
        vertices, indices = mesh
        if indices and (min(indices) < 0 or max(indices) >= min(len(vertices), 65536)):
            raise ValueError("Stream geometry exceeds its local vertex/index range")
        result = cls(vertices, indices)
        result.packed_indices = array("H", indices).tobytes()
        if vertices:
            result.bounds = (
                min(v.x for v in vertices),
                min(v.y for v in vertices),
                min(v.z for v in vertices),
                max(v.x for v in vertices),
                max(v.y for v in vertices),
                max(v.z for v in vertices),
            )
        else:
            result.bounds = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        if all(v.normal is not None for v in vertices):
            layout = Struct("=11f")
            data = bytearray(len(vertices) * layout.size)
            for i, v in enumerate(vertices):
                if i % 192 == 0:
                    yield_stream()
                n = v.normal
                assert n is not None
                length = hypot(n.x, n.y, n.z) or 1.0
                layout.pack_into(
                    data,
                    i * layout.size,
                    v.x,
                    v.y,
                    v.z,
                    *v.color,
                    v.u,
                    v.v,
                    n.x / length,
                    n.y / length,
                    n.z / length,
                )
            result._packed = bytes(data)
        else:
            result._packed = mesh.vertex_bytes()
        return result

    def vertex_bytes(self) -> bytes:
        return self._packed
