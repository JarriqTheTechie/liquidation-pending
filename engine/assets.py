"""Load GLB models and PNG textures from project assets."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
import ctypes as c
from dataclasses import dataclass, replace
from functools import cached_property
import json
from math import hypot, isfinite
from pathlib import Path
from struct import Struct
import sys
from typing import TYPE_CHECKING, NamedTuple, cast
from weakref import WeakValueDictionary

if TYPE_CHECKING:
    from .scene import SceneObject, _PartBoxes

from . import _handles as h, sdl
from .animation import _ModelClip, _NodeTrack, _Path
from .geometry import WHITE, Color, Matrix, MeshData, Position, Scale, SkinWeights, Transform, Vertex
from .vector import VectorArtwork, load_svg
from .material2d import Material2D


class AssetError(ValueError):
    """An asset could not be read or uses unsupported data."""


class AssetDirectory:
    """Load and share meshes and textures by name within one project's asset root."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()
        self._meshes: dict[Path, _ModelAsset] = {}
        self._textures: dict[Path, TextureData] = {}
        self._vectors: dict[Path, VectorArtwork] = {}
        self._materials: dict[Path, tuple[int, int, Material2D]] = {}
        self._rasterized: dict[VectorArtwork, TextureData] = {}

        self._part_owners: WeakValueDictionary[tuple[Path, int], _PartBoxes] = WeakValueDictionary()
        self._stage_draw: Callable[[SceneObject, ExitStack], None] | None = None
        self._preloaded: set[Path] = set()
        self._refresh: Callable[[], None] | None = None

    @property
    def root(self) -> Path:
        return self._root

    def preload(self, *names: str | Path) -> None:
        """Decode a group once and keep it available across scene transitions."""
        meshes = self._meshes.copy()
        textures = self._textures.copy()
        vectors = self._vectors.copy()
        paths = {self._path(name) for name in names}
        for path in paths:
            if path.suffix.lower() == ".glb":
                if path not in meshes:
                    meshes[path] = _load_model(path)
            elif path.suffix.lower() == ".png":
                if path not in textures:
                    textures[path] = load_png(path)
            elif path.suffix.lower() == ".svg":
                if path not in vectors:
                    vectors[path] = load_svg(path)
            else:
                raise AssetError(f"{path}: expected a GLB mesh, PNG texture or SVG artwork")
        self._meshes, self._textures, self._vectors = meshes, textures, vectors
        self._preloaded.update(paths)

    def reload(self, name: str | Path) -> None:
        """Replace a cached asset and its active GPU bindings together on the game thread."""
        path = self._path(name)
        meshes, textures, vectors = self._meshes, self._textures, self._vectors
        staged_meshes, staged_textures = meshes.copy(), textures.copy()
        staged_vectors = vectors.copy()
        if path in meshes:
            staged_meshes[path] = _load_model(path)
        elif path in textures:
            staged_textures[path] = load_png(path)
        elif path in vectors:
            staged_vectors[path] = load_svg(path)
        else:
            raise AssetError(f"{path}: load or preload the asset before reloading it")
        self._meshes, self._textures, self._vectors = staged_meshes, staged_textures, staged_vectors
        try:
            with ExitStack() as changes:
                if path in staged_meshes:
                    for (source, _), owner in list(self._part_owners.items()):
                        if source == path:
                            changes.enter_context(owner.rebind(staged_meshes[path]))
                if self._refresh is not None:
                    self._refresh()
        except BaseException:
            self._meshes, self._textures, self._vectors = meshes, textures, vectors
            raise

    def _retain(self, meshes: set[int], textures: set["TextureData | None"], vectors: set[VectorArtwork] | None = None) -> None:
        attached = {source for source, _ in self._part_owners}
        self._meshes = {path: asset for path, asset in self._meshes.items()
                        if path in self._preloaded or path in attached or asset.uses_mesh(meshes)}
        self._textures = {path: t for path, t in self._textures.items() if t in textures or path in self._preloaded}
        self._vectors = {path: v for path, v in self._vectors.items() if path in self._preloaded or vectors and v in vectors}

    def _path(self, name: str | Path) -> Path:
        relative = Path(name)
        path = (self._root / relative).resolve()
        if relative.anchor or not path.is_relative_to(self._root):
            raise AssetError(f"{name!s} must be relative to asset directory {self._root}")
        return path

    def material(self, name: str | Path) -> Material2D:
        path = (Path(__file__).parent/"shaders"/"edge_smoothing.material.json" if name=="@engine/edge-smoothing" else self._path(name))
        stat = path.stat()
        cached = self._materials.get(path)
        if cached is None or cached[:2] != (stat.st_mtime_ns, stat.st_size):
            material = Material2D.load(path)
            cached = stat.st_mtime_ns, stat.st_size, self.material_inputs(material,material.textures)
            self._materials[path] = cached
        return cached[2]

    def raster_art(self, art: "TextureData | VectorArtwork") -> "TextureData":
        if isinstance(art,TextureData):
            return art
        if art not in self._rasterized:
            self._rasterized[art] = TextureData(width=art.width,height=art.height,rgba=art.rgba())
        return self._rasterized[art]

    def material_inputs(self, material: Material2D, names: tuple[str | None,...]) -> Material2D:
        return replace(material,textures=names,images=tuple(
            self.raster_art(self.artwork(name)) if name else _MATERIAL_WHITE for name in names))

    def _model(self, name: str | Path) -> "_ModelAsset":
        path = self._path(name)
        if path not in self._meshes:
            self._meshes[path] = _load_model(path)
        return self._meshes[path]

    def mesh(self, name: str | Path) -> MeshData:
        return self._model(name).flat_mesh

    def texture(self, name: str | Path) -> "TextureData":
        path = self._path(name)
        if path not in self._textures:
            self._textures[path] = load_png(path)
        return self._textures[path]

    def artwork(self, name: str | Path) -> "TextureData | VectorArtwork":
        """Resolve world-space artwork by its source format."""
        if Path(name).suffix.lower() != ".svg":
            return self.texture(name)
        path = self._path(name)
        if path not in self._vectors:
            self._vectors[path] = load_svg(path)
        return self._vectors[path]


@dataclass(frozen=True, slots=True, kw_only=True, eq=False)
class TextureData:
    """Rows of RGBA8 pixels starting at the top left."""

    width: int
    height: int
    rgba: bytes

    def __post_init__(self) -> None:
        if self.width < 1 or self.height < 1 or len(self.rgba) != self.width * self.height * 4:
            raise ValueError("expected four bytes per pixel and positive texture dimensions")


_MATERIAL_WHITE = TextureData(width=1,height=1,rgba=b"\xff"*4)


def load_png(path: str | Path) -> TextureData:
    """Decode a project PNG to pixels that can be shared by scene objects."""
    source = Path(path).resolve()
    try:
        if source.suffix.lower() != ".png":
            raise ValueError("expected a .png file")
        api = sdl.load()
        return _surface_pixels(api, api.SDL_LoadPNG(str(source).encode("utf-8")))
    except (OSError, RuntimeError, ValueError) as error:
        raise AssetError(f"{source}: {error}") from error


def _surface_pixels(api: sdl.SDL, original: h.Surface) -> TextureData:
    with ExitStack() as surfaces:
        surfaces.callback(api.SDL_DestroySurface, original)
        rgba32 = 0x16762004 if sys.byteorder == "little" else 0x16462004
        surface = api.SDL_ConvertSurface(original, rgba32)
        surfaces.callback(api.SDL_DestroySurface, surface)
        view = c.cast(surface, c.POINTER(sdl.SurfacePixels)).contents
        row_bytes = view.width * 4
        if view.pitch == row_bytes:
            pixels = c.string_at(view.pixels, row_bytes * view.height)
        else:
            pixels = b"".join(c.string_at(view.pixels + y * view.pitch, row_bytes) for y in range(view.height))
        return TextureData(width=view.width, height=view.height, rgba=pixels)


_HEADER = Struct("<4sII")
_CHUNK = Struct("<I4s")
_COMPONENTS = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
_WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _object(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"expected an object for {label}")
    return value


def _list(value: object, label: str) -> list[object]:
    if not isinstance(value, list):
        raise ValueError(f"expected an array for {label}")
    return value


def _uint(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"expected a nonnegative integer for {label}")
    return value


def _entry(doc: dict[str, object], table: str, reference: object) -> dict[str, object]:
    index = _uint(reference, f"{table} index")
    values = _list(doc.get(table), table)
    if index >= len(values):
        raise ValueError(f"{table}[{index}] is out of range")
    return _object(values[index], f"{table}[{index}]")


def _chunks(raw: bytes) -> tuple[dict[str, object], memoryview]:
    if len(raw) < _HEADER.size or _HEADER.unpack_from(raw) != (b"glTF", 2, len(raw)):
        raise ValueError("expected a GLB 2 header with the file's actual byte length")
    offset = _HEADER.size
    chunks: list[memoryview] = []
    for tag in (b"JSON", b"BIN\0"):
        if offset + _CHUNK.size > len(raw):
            raise ValueError(f"missing {tag!r} chunk")
        size, kind = _CHUNK.unpack_from(raw, offset)
        offset += _CHUNK.size
        if kind != tag or size % 4 or offset + size > len(raw):
            raise ValueError(f"invalid {tag!r} chunk")
        chunks.append(memoryview(raw)[offset:offset + size])
        offset += size
    # GLB readers may skip unknown trailing chunks, respecting their boundaries.
    while offset < len(raw):
        if offset + _CHUNK.size > len(raw):
            raise ValueError("truncated trailing GLB chunk")
        size, kind = _CHUNK.unpack_from(raw, offset)
        offset += _CHUNK.size + size
        if kind in (b"JSON", b"BIN\0") or size % 4 or offset > len(raw):
            raise ValueError("invalid trailing GLB chunk")
    doc = _object(json.loads(bytes(chunks[0]).decode("utf-8")), "glTF")
    if _object(doc.get("asset"), "asset").get("version") != "2.0":
        raise ValueError("expected glTF asset.version 2.0")
    buffers = _list(doc.get("buffers"), "buffers")
    if len(buffers) != 1:
        raise ValueError("export one embedded binary buffer")
    buffer = _object(buffers[0], "buffer")
    if "uri" in buffer:
        raise ValueError("export one embedded binary buffer")
    length = _uint(buffer.get("byteLength"), "buffer byteLength")
    if not 0 <= len(chunks[1]) - length <= 3:
        raise ValueError("embedded buffer byteLength does not match the BIN chunk")
    return doc, chunks[1][:length]


@dataclass(frozen=True, slots=True)
class _Accessor:
    data: memoryview
    layout: Struct
    stride: int
    count: int
    component: int

    def rows(self) -> Iterator[tuple[int | float, ...]]:
        for i in range(self.count):
            yield self.layout.unpack_from(self.data, i * self.stride)


def _accessor(doc: dict[str, object], binary: memoryview, ref: object, label: str,
              shapes: tuple[str, ...], components: tuple[int, ...]) -> _Accessor:
    spec = _entry(doc, "accessors", ref)
    shape = spec.get("type")
    component = _uint(spec.get("componentType"), f"{label} componentType")
    if not isinstance(shape, str) or shape not in shapes or component not in components or "sparse" in spec:
        raise ValueError(f"unsupported {label} accessor layout")
    normalized = spec.get("normalized", False)
    if type(normalized) is not bool or normalized != (label in ("COLOR_0", "TEXCOORD_0", "WEIGHTS_0", "rotation") and component != 5126):
        raise ValueError(f"invalid {label} normalization")
    view = _entry(doc, "bufferViews", spec.get("bufferView"))
    if _uint(view.get("buffer"), "buffer index") != 0:
        raise ValueError(f"{label} requires the embedded buffer")
    start = _uint(view.get("byteOffset", 0), "bufferView byteOffset")
    size = _uint(view.get("byteLength"), "bufferView byteLength")
    offset = _uint(spec.get("byteOffset", 0), f"{label} byteOffset")
    layout = Struct("<" + _COMPONENTS[component] * _WIDTHS[shape])
    stride = _uint(view.get("byteStride", layout.size), "bufferView byteStride")
    count = _uint(spec.get("count"), f"{label} count")
    if "byteStride" in view and (label == "indices" or stride % 4 or stride > 252):
        raise ValueError(f"invalid {label} byteStride")
    if (count == 0 or stride < layout.size or start + size > len(binary)
            or offset + (count - 1) * stride + layout.size > size):
        raise ValueError(f"{label} accessor exceeds its buffer view or has invalid count/stride")
    return _Accessor(binary[start + offset:start + size], layout, stride, count, component)


def _factor(pbr: dict[str, object]) -> Color:
    factor = _list(pbr.get("baseColorFactor", [1, 1, 1, 1]), "baseColorFactor")
    if len(factor) != 4 or not all(type(v) in (float, int) and 0 <= cast(float, v) <= 1 for v in factor):
        raise ValueError("baseColorFactor requires four numbers between 0 and 1")
    channels = cast(list[float], factor)
    return Color(red=channels[0], green=channels[1], blue=channels[2])


def _colors(accessor: _Accessor) -> Iterator[tuple[Color, float]]:
    divisor = {5121: 255, 5123: 65535, 5126: 1}[accessor.component]
    for row in accessor.rows():
        if not all(0 <= channel <= divisor for channel in row):
            raise ValueError("COLOR_0 channels must be in the normalized range")
        yield Color(red=row[0] / divisor, green=row[1] / divisor, blue=row[2] / divisor), row[3]/divisor if len(row) == 4 else 1.


def _influences(doc: dict[str, object], binary: memoryview, attributes: dict[str, object],
                count: int) -> Iterator[SkinWeights]:
    joints = _accessor(doc, binary, attributes.get("JOINTS_0"), "JOINTS_0", ("VEC4",), (5121, 5123))
    weights = _accessor(doc, binary, attributes.get("WEIGHTS_0"), "WEIGHTS_0", ("VEC4",), (5121, 5123, 5126))
    if joints.count != count or weights.count != count:
        raise ValueError("Joint and weight counts must match POSITION")
    divisor = {5121: 255., 5123: 65535., 5126: 1.}[weights.component]
    for ids, values in zip(joints.rows(), weights.rows(), strict=True):
        total = sum(values)
        if not all(0 <= w <= divisor for w in values) or total <= 0 or abs(total/divisor-1) > max(.001, 2/divisor if divisor > 1 else .001):
            raise ValueError("WEIGHTS_0 must contain normalized nonnegative influences summing to one")
        yield SkinWeights((int(ids[0]), int(ids[1]), int(ids[2]), int(ids[3])),
                          (values[0]/total, values[1]/total, values[2]/total, values[3]/total))


def _add_primitive(mesh: MeshData, doc: dict[str, object], binary: memoryview,
                   primitive: dict[str, object], factor: Color, alpha: float | None = None) -> None:
    if primitive.get("mode", 4) != 4 or "targets" in primitive:
        raise ValueError("export static triangle primitives")
    attributes = _object(primitive.get("attributes"), "attributes")
    positions = _accessor(doc, binary, attributes.get("POSITION"), "POSITION", ("VEC3",), (5126,))
    base = len(mesh.vertices)
    if base + positions.count > 65536:
        raise ValueError("mesh exceeds the renderer's 65,536 vertex limit")
    if any(k.startswith(("JOINTS_", "WEIGHTS_")) and k not in ("JOINTS_0", "WEIGHTS_0") for k in attributes):
        raise ValueError("Only four skin influences per vertex are supported")
    skin = _influences(doc, binary, attributes, positions.count) if "JOINTS_0" in attributes or "WEIGHTS_0" in attributes else None
    colors = None
    if "COLOR_0" in attributes:
        accessor = _accessor(doc, binary, attributes["COLOR_0"], "COLOR_0", ("VEC3", "VEC4"), (5121, 5123, 5126))
        if accessor.count != positions.count:
            raise ValueError("POSITION and COLOR_0 counts differ")
        colors = _colors(accessor)
    texcoords = None
    if "TEXCOORD_0" in attributes:
        uv = _accessor(doc, binary, attributes["TEXCOORD_0"], "TEXCOORD_0", ("VEC2",), (5121, 5123, 5126))
        if uv.count != positions.count:
            raise ValueError("POSITION and TEXCOORD_0 counts differ")
        divisor = {5121: 255, 5123: 65535, 5126: 1}[uv.component]
        texcoords = ((u / divisor, v / divisor) for u, v in uv.rows())
    normals = None
    if "NORMAL" in attributes:
        normal_data = _accessor(doc, binary, attributes["NORMAL"], "NORMAL", ("VEC3",), (5126,))
        if normal_data.count != positions.count:
            raise ValueError("POSITION and NORMAL counts differ")
        normals = normal_data.rows()
    for x, y, z in positions.rows():
        if not all(isfinite(axis) for axis in (x, y, z)):
            raise ValueError("POSITION contains a non-finite coordinate")
        tint = factor
        opacity = 1. if alpha is None else alpha
        if colors is not None:
            color, vertex_alpha = next(colors)
            if alpha is not None:
                opacity *= vertex_alpha
            tint = Color(red=color.red * factor.red, green=color.green * factor.green, blue=color.blue * factor.blue)
        u, v = next(texcoords) if texcoords is not None else (0.0, 0.0)
        if not isfinite(u) or not isfinite(v):
            raise ValueError("TEXCOORD_0 contains a non-finite coordinate")
        normal = None
        if normals is not None:
            nx, ny, nz = next(normals)
            if not all(isfinite(value) for value in (nx, ny, nz)):
                raise ValueError("NORMAL contains a non-finite coordinate")
            normal = Position(x=nx, y=ny, z=-nz)
        mesh.vertices.append(Vertex(x=x, y=y, z=-z, color=tint, u=u, v=v, normal=normal, alpha=opacity,
                                    skin=next(skin) if skin is not None else None))

    if "indices" in primitive:
        indices = _accessor(doc, binary, primitive["indices"], "indices", ("SCALAR",), (5121, 5123, 5125))
        order = [int(row[0]) for row in indices.rows()]
    else:
        order = list(range(positions.count))
    if len(order) % 3 or max(order) >= positions.count:
        raise ValueError("invalid triangle indices or vertex reference")
    # Reflecting Z changes handedness. Reverse each triangle to preserve its front face.
    for i in range(0, len(order), 3):
        mesh.indices.extend((base + order[i], base + order[i + 2], base + order[i + 1]))


@contextmanager
def _at(label: str) -> Iterator[None]:
    try:
        yield
    except (OSError, ValueError, RuntimeError, OverflowError, ZeroDivisionError) as error:
        raise AssetError(f"{label}: {error}") from error


@dataclass(frozen=True, slots=True)
class _Node:
    name: str | None
    parent: int | None  # Index in the parent-first layout.
    local: Transform


@dataclass(frozen=True, slots=True)
class _Sampling:
    min_filter: int
    mag_filter: int
    wrap_u: int
    wrap_v: int
    mip_filter: int | None = None


class _Primitive(NamedTuple):
    mesh: MeshData
    texture: TextureData | None
    sampling: _Sampling | None
    cutoff: float | None
    blended: bool


@dataclass(frozen=True, slots=True)
class _Skin:
    joints: tuple[int, ...]
    inverse_bind: tuple[Matrix, ...]


@dataclass(frozen=True, slots=True)
class _Draw:
    node: int
    mesh: MeshData
    texture: TextureData | None
    sampling: _Sampling | None
    cutoff: float | None = None
    blended: bool = False
    skin: _Skin | None = None


@dataclass(eq=False)
class _ModelAsset:
    path: Path
    layout: tuple[_Node, ...]
    draws: tuple[_Draw, ...]
    clips: tuple[_ModelClip, ...] = ()
    _combined: MeshData | None = None

    def uses_mesh(self, active: set[int]) -> bool:
        return ((self._combined is not None and id(self._combined) in active)
                or any(id(draw.mesh) in active for draw in self.draws))

    @cached_property
    def flat_placement(self) -> bool:
        return not self.clips and not any(d.skin for d in self.draws) and len(self.layout) == 1 and self.layout[0].name is None and self.layout[0].local == Transform()

    @property
    def flat_mesh(self) -> MeshData:
        if self._combined is not None:
            return self._combined
        if self.clips or any(d.skin for d in self.draws) or len(self.layout) != 1 or self.layout[0].local != Transform() or any(d.texture for d in self.draws):
            raise AssetError(f"{self.path}: use Model for node translation, rotation, scale, animation or embedded textures")
        if len(self.draws) == 1:
            return self.draws[0].mesh
        mesh = MeshData(vertices=[], indices=[])
        for draw in self.draws:
            offset = len(mesh.vertices)
            if offset + len(draw.mesh.vertices) > 65536:
                raise AssetError(f"{self.path}: combined mesh exceeds 65,536 vertices")
            mesh.vertices.extend(draw.mesh.vertices)
            mesh.indices.extend(offset + i for i in draw.mesh.indices)
        self._combined = mesh
        return mesh


def _numbers(value: object, size: int, label: str) -> list[float]:
    values = _list(value, label)
    if len(values) != size or not all(type(x) in (int, float) and isfinite(cast(float, x)) for x in values):
        raise ValueError(f"{label} requires {size} finite numbers")
    return cast(list[float], values)


def _quaternion(values: list[float] | tuple[float, ...], *, tolerance: float = 0.001) -> tuple[float, ...]:
    x, y, z, w = values
    length = hypot(x, y, z, w)
    if not isfinite(length) or abs(length - 1) > tolerance:
        raise ValueError("rotation must be a unit XYZW quaternion")
    # Reflect the quaternion's axial vector into the same basis as imported vertices.
    return -x/length, -y/length, z/length, w/length


def _node_pose(node: dict[str, object]) -> Transform:
    pose = Transform()
    if "matrix" in node:
        if any(key in node for key in ("translation", "rotation", "scale")):
            raise ValueError("matrix and TRS cannot both specify a node pose")
        m = _numbers(node["matrix"], 16, "matrix")
        if m[3::4] != [0, 0, 0, 1]:
            raise ValueError("expected an affine node matrix")
        # Reflect the basis on both sides, matching the Z reflection applied to vertices.
        basis = (1, 1, -1, 1)
        try:
            pose._set_local_matrix(tuple(v * basis[i % 4] * basis[i // 4] for i, v in enumerate(m)))
        except (ZeroDivisionError, ValueError) as error:
            raise ValueError("node matrix has a singular or non-finite scale") from error
        return pose
    if "rotation" in node:
        pose._set_rotation_quaternion(*_quaternion(_numbers(node["rotation"], 4, "rotation")))
    tx, ty, tz = _numbers(node.get("translation", [0, 0, 0]), 3, "translation")
    sx, sy, sz = _numbers(node.get("scale", [1, 1, 1]), 3, "scale")
    pose.position, pose.scale = Position(x=tx, y=ty, z=-tz), Scale(x=sx, y=sy, z=sz)
    return pose


def _image(doc: dict[str, object], binary: memoryview, image: dict[str, object], masked: bool) -> TextureData:
    if image.get("mimeType") != "image/png" or "uri" in image:
        raise ValueError("expected a PNG embedded in a bufferView")
    view = _entry(doc, "bufferViews", image.get("bufferView"))
    start = _uint(view.get("byteOffset", 0), "image byteOffset")
    size = _uint(view.get("byteLength"), "image byteLength")
    if _uint(view.get("buffer"), "buffer index") != 0 or not size or start + size > len(binary) or "byteStride" in view:
        raise ValueError("invalid embedded PNG buffer view")
    data = bytes(binary[start:start + size])
    api = sdl.load()
    stream = api.SDL_IOFromConstMem(data, len(data))
    pixels = _surface_pixels(api, api.SDL_LoadPNG_IO(stream, True))
    # glTF OPAQUE ignores image alpha. External engine PNGs still support cutouts.
    alpha = pixels.rgba[3::4]
    if masked or alpha.count(255) == len(alpha):
        return pixels
    rgba = bytearray(pixels.rgba)
    rgba[3::4] = bytes([255]) * len(alpha)
    return TextureData(width=pixels.width, height=pixels.height, rgba=bytes(rgba))


def _sampling(data: dict[str, object]) -> _Sampling:
    def setting(key: str, default: int, values: dict[int, int]) -> int:
        value = _uint(data.get(key, default), key)
        if value not in values:
            raise ValueError(f"invalid sampler {key} {value}")
        return values[value]

    wrap = {10497: 0, 33648: 1, 33071: 2}  # Repeat, mirrored repeat, clamp to edge.
    return _Sampling(setting("minFilter", 9987, {9728:0, 9729:1, 9984:0, 9985:1, 9986:0, 9987:1}),
                     setting("magFilter", 9729, {9728:0, 9729:1}),
                     setting("wrapS", 10497, wrap), setting("wrapT", 10497, wrap),
                     {9984: 0, 9985: 0, 9986: 1, 9987: 1}.get(_uint(data.get("minFilter", 9987), "minFilter")))


def _material(doc: dict[str, object], binary: memoryview, primitive: dict[str, object],
              images: dict[tuple[int, bool], TextureData]) -> tuple[Color, TextureData | None, _Sampling | None, float | None, float | None, bool]:
    if "material" not in primitive:
        return WHITE, None, None, None, None, False
    ref = primitive["material"]
    with _at(f"materials[{ref}]"):
        material = _entry(doc, "materials", ref)
        mode = material.get("alphaMode", "OPAQUE")
        if mode not in ("OPAQUE", "MASK", "BLEND"):
            raise ValueError("expected alphaMode OPAQUE, MASK or BLEND")
        masked = mode == "MASK"
        raw = material.get("alphaCutoff", 0.5)
        if type(raw) not in (float, int) or not isfinite(cast(float, raw)) or cast(float, raw) < 0:
            raise ValueError("Invalid alphaCutoff")
        cutoff = float(cast(float, raw)) if masked else None
        pbr = _object(material.get("pbrMetallicRoughness", {}), "pbrMetallicRoughness")
        factor = _factor(pbr)
        alpha = cast(list[float], pbr.get("baseColorFactor", [1]*4))[3] if mode != "OPAQUE" else None
        if "baseColorTexture" not in pbr:
            return factor, None, None, alpha, cutoff, mode == "BLEND"
        info = _object(pbr["baseColorTexture"], "baseColorTexture")
        if _uint(info.get("texCoord", 0), "texCoord") != 0 or "TEXCOORD_0" not in _object(primitive.get("attributes"), "attributes"):
            raise ValueError("baseColorTexture requires TEXCOORD_0")
        texture_ref = info.get("index")
        with _at(f"textures[{texture_ref}]"):
            texture = _entry(doc, "textures", texture_ref)
            image_ref = _uint(texture.get("source"), "image source")
            sampler = _sampling(_entry(doc, "samplers", texture["sampler"]) if "sampler" in texture else {})
            with _at(f"images[{image_ref}]"):
                key = image_ref, mode != "OPAQUE"
                if key not in images:
                    images[key] = _image(doc, binary, _entry(doc, "images", image_ref), key[1])
                return factor, images[key], sampler, alpha, cutoff, mode == "BLEND"


def _read_mesh(doc: dict[str, object], binary: memoryview, ref: int,
               images: dict[tuple[int, bool], TextureData]) -> list[_Primitive]:
    primitives = _list(_entry(doc, "meshes", ref).get("primitives"), "primitives")
    if not primitives:
        raise ValueError("mesh has no primitives")
    result = []
    for index, value in enumerate(primitives):
        with _at(f"meshes[{ref}].primitives[{index}]"):
            primitive = _object(value, "primitive")
            factor, texture, sampling, alpha, cutoff, blended = _material(doc, binary, primitive, images)
            mesh = MeshData(vertices=[], indices=[])
            _add_primitive(mesh, doc, binary, primitive, factor, alpha)
            result.append(_Primitive(mesh, texture, sampling, cutoff, blended))
    return result


def _graph(doc: dict[str, object]) -> tuple[list[dict[str, object]], list[list[int]], list[int]]:
    meshes = _list(doc.get("meshes"), "meshes")
    if "nodes" not in doc and "scenes" not in doc:
        nodes: list[dict[str, object]] = [{"mesh": i} for i in range(len(meshes))]
    else:
        nodes = [_object(item, f"nodes[{i}]") for i, item in enumerate(_list(doc.get("nodes"), "nodes"))]
    children: list[list[int]] = []
    parents: dict[int, int] = {}
    for index, node in enumerate(nodes):
        with _at(f"nodes[{index}] {node.get('name', '')!r}"):
            branch = []
            for value in _list(node.get("children", []), "children"):
                child = _uint(value, "child node index")
                if child >= len(nodes):
                    raise ValueError(f"child nodes[{child}] is out of range")
                if child in parents:
                    raise ValueError(f"child nodes[{child}] already belongs to nodes[{parents[child]}]")
                parents[child] = index
                branch.append(child)
            children.append(branch)
    roots = [i for i in range(len(nodes)) if i not in parents]
    pending, seen = roots.copy(), set[int]()
    while pending:
        index = pending.pop()
        seen.add(index)
        pending.extend(children[index])
    if len(seen) != len(nodes):
        index = next(i for i in range(len(nodes)) if i not in seen)
        raise ValueError(f"cycle in node hierarchy at nodes[{index}] {nodes[index].get('name', '')!r}")
    if "scenes" in doc:
        scene = _entry(doc, "scenes", doc.get("scene", 0))
        roots = [_uint(value, "scene root node") for value in _list(scene.get("nodes", []), "scene nodes")]
        if len(set(roots)) != len(roots):
            raise ValueError("duplicate scene root node")
        for index in roots:
            if index >= len(nodes) or index in parents:
                raise ValueError(f"invalid scene root nodes[{index}]")
    return nodes, children, roots


def _read_track(doc: dict[str, object], binary: memoryview, sampler: dict[str, object],
                slot: int, path: _Path) -> _NodeTrack:
    mode = sampler.get("interpolation", "LINEAR")
    if mode != "STEP" and mode != "LINEAR":
        raise ValueError(f"unsupported interpolation {mode!r}, expected STEP or LINEAR")
    with _at(f"input accessors[{sampler.get('input')}]"):
        inputs = _accessor(doc, binary, sampler.get("input"), "key times", ("SCALAR",), (5126,))
        times = tuple(row[0] for row in inputs.rows())
        if not all(isfinite(t) and t >= 0 for t in times) or any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError("key times must be finite, nonnegative and strictly increasing")
    with _at(f"output accessors[{sampler.get('output')}]"):
        shape = "VEC4" if path == "rotation" else "VEC3"
        components = (5120, 5121, 5122, 5123, 5126) if path == "rotation" else (5126,)
        output = _accessor(doc, binary, sampler.get("output"), path, (shape,), components)
        divisor = {5120: 127, 5121: 255, 5122: 32767, 5123: 65535}.get(output.component)
        if output.count != len(times):
            raise ValueError("expected one output value for each input time")
        values: list[tuple[float, ...]] = []
        for row in output.rows():
            if not all(map(isfinite, row)):
                raise ValueError("key values must be finite")
            if path == "rotation":
                if divisor is None:
                    row = _quaternion(row)
                else:
                    decoded = tuple(max(-1.0, v/divisor) for v in row)
                    row = _quaternion(decoded, tolerance=0.001 + 1/divisor)
            elif path == "translation":
                row = (row[0], row[1], -row[2])
            elif 0 in row or (mode == "LINEAR" and values and
                              any((a < 0) != (b < 0) for a, b in zip(values[-1], row, strict=True))):
                raise ValueError("animated scale cannot pass through zero")
            values.append(row)
    return _NodeTrack(slot, path, "STEP" if mode == "STEP" else "LINEAR", times, tuple(values))


def _animations(doc: dict[str, object], binary: memoryview, slots: dict[int, int]) -> tuple[_ModelClip, ...]:
    clips: list[_ModelClip] = []
    for i, item in enumerate(_list(doc.get("animations", []), "animations")):
        animation = _object(item, f"animations[{i}]")
        name = animation.get("name", f"animation[{i}]")
        with _at(f"animations[{i}] {name!r}"):
            if not isinstance(name, str):
                raise ValueError("clip name must be a string")
            channels = _list(animation.get("channels"), "channels")
            if not channels:
                raise ValueError("a clip must contain at least one channel")
            seen: set[tuple[int, str]] = set()
            tracks: list[_NodeTrack] = []
            duration = 0.0
            for j, value in enumerate(channels):
                with _at(f"channels[{j}]"):
                    channel = _object(value, "channel")
                    target = _object(channel.get("target"), "target")
                    if "node" not in target:
                        continue  # Optional extension channels can omit a core node target.
                    index = _uint(target["node"], "target node")
                    node = _entry(doc, "nodes", index)
                    path = target.get("path")
                    with _at(f"nodes[{index}] {node.get('name')!r} {path!r}"):
                        if path not in ("translation", "rotation", "scale"):
                            raise ValueError(f"unsupported animation target {path!r}")
                        if "matrix" in node:
                            raise ValueError("animated nodes must use translation, rotation and scale")
                        if (index, path) in seen:
                            raise ValueError("duplicate channel for this node and path")
                        seen.add((index, path))
                        ref = channel.get("sampler")
                        with _at(f"samplers[{ref}]"):
                            track = _read_track(doc, binary, _entry(animation, "samplers", ref),
                                                slots.get(index, -1), path)
                        duration = max(duration, track.times[-1])
                        if index in slots:
                            tracks.append(track)
            if tracks:
                clips.append(_ModelClip(name, duration, tuple(tracks)))
    return tuple(clips)


def _skin(doc: dict[str, object], binary: memoryview, ref: int, slots: dict[int, int]) -> _Skin:
    spec = _entry(doc, "skins", ref)
    refs = [_uint(r, "joint node") for r in _list(spec.get("joints"), "joints")]
    if not 1 <= len(refs) <= 64 or len(set(refs)) != len(refs) or any(r not in slots for r in refs):
        raise ValueError("A skin needs 1 to 64 unique joint nodes in the selected scene")
    if "skeleton" in spec and _uint(spec["skeleton"], "skeleton root") not in slots:
        raise ValueError("Invalid skeleton root")
    identity = Transform().matrix()
    matrices = []
    if "inverseBindMatrices" in spec:
        data = _accessor(doc, binary, spec["inverseBindMatrices"], "inverseBindMatrices", ("MAT4",), (5126,))
        if data.count < len(refs):
            raise ValueError("Missing inverse bind matrices")
        for row in data.rows():
            if not all(map(isfinite, row)) or row[3::4] != (0, 0, 0, 1):
                raise ValueError("Expected finite affine inverse bind matrices")
            matrices.append(tuple(-v if (i//4 == 2) != (i%4 == 2) else v for i, v in enumerate(row)))
    else:
        matrices = [identity]*len(refs)
    return _Skin(tuple(slots[r] for r in refs), tuple(matrices[:len(refs)]))


def _load_model(path: Path) -> _ModelAsset:
    with _at(str(path)):
        if path.suffix.lower() != ".glb":
            raise ValueError("expected a .glb file")
        doc, binary = _chunks(path.read_bytes())
        if doc.get("extensionsRequired"):
            raise ValueError("export a model with core glTF attributes")
        nodes, children, roots = _graph(doc)
        layout: list[_Node] = []
        slots: dict[int, int] = {}
        skin_refs: dict[int, int] = {}
        draws: list[_Draw] = []
        meshes: dict[int, list[_Primitive]] = {}
        images: dict[tuple[int, bool], TextureData] = {}
        stack: list[tuple[int, int | None]] = [(i, None) for i in reversed(roots)]
        while stack:
            index, parent = stack.pop()
            node = nodes[index]
            name = node.get("name")
            with _at(f"nodes[{index}] {name!r}"):
                if name is not None and not isinstance(name, str):
                    raise ValueError("node name must be a string")
                slot = len(layout)
                if "skin" in node:
                    if "mesh" not in node:
                        raise ValueError("Skinned nodes must reference a mesh")
                    skin_refs[slot] = _uint(node["skin"], "skin index")
                slots[index] = slot
                layout.append(_Node(name, parent, _node_pose(node)))
                if "mesh" in node:
                    ref = _uint(node["mesh"], "mesh index")
                    if ref not in meshes:
                        meshes[ref] = _read_mesh(doc, binary, ref, images)
                    draws.extend(_Draw(slot, *primitive) for primitive in meshes[ref])
                stack.extend((child, slot) for child in reversed(children[index]))
        if not draws:
            raise ValueError("selected scene contains no mesh primitives")
        skins: dict[int, _Skin] = {}
        for i, draw in enumerate(draws):
            if draw.node in skin_refs:
                ref = skin_refs[draw.node]
                with _at(f"node {layout[draw.node].name!r} skins[{ref}]"):
                    if ref not in skins:
                        skins[ref] = _skin(doc, binary, ref, slots)
                    skin = skins[ref]
                    if any(v.skin is None or max(v.skin.joints) >= len(skin.joints) for v in draw.mesh.vertices):
                        raise ValueError("Missing skin attributes or JOINTS_0 references outside the skin")
                    draws[i] = replace(draw, skin=skin)
        return _ModelAsset(path, tuple(layout), tuple(draws), _animations(doc, binary, slots))


def load_glb(path: str | Path) -> MeshData:
    """Read untextured geometry with a single identity node for low-level mesh consumers."""
    return _load_model(Path(path).resolve()).flat_mesh
