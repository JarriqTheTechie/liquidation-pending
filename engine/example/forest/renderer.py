"""Alderwatch's directional shadow pass and woodland material pipeline."""

from __future__ import annotations

import ctypes as c
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field
from functools import lru_cache, partial
from itertools import groupby
from math import floor
from pathlib import Path
from random import Random
from time import monotonic
from typing import TYPE_CHECKING, cast

from engine import _gpu_types as t
from engine import _handles as h
from engine import _mesh as mesh
from engine import gpu, sdl
from engine._runtime import _run_window
from engine._visibility import Bounds as _Bounds
from engine._visibility import Plane as _Plane
from engine._visibility import frustum as _frustum
from engine._visibility import mesh_bounds
from engine._visibility import visible as _visible
from engine._visibility import world_bounds as _world_bounds
from engine.assets import AssetDirectory, TextureData, load_png
from engine.audio import Audio
from engine.geometry import (
    Color,
    Matrix,
    MeshData,
    Position,
    Vertex,
    compose,
    pose_matrix,
)
from engine.input import Controls
from engine.scene import (
    Camera,
    DirectionalLight,
    Scene,
    SceneManager,
    SceneObject,
    _Drawable,
    _GeometryScene,
    _normal_columns,
    _Resident,
    _UploadedMesh,
    _view_projection,
)
from engine.shadows import ShadowMap
from engine.ui import Text
from engine.world2d import _ResolvedSprite

from .foliage_texture import treeline_atlas
from .shore_material import shore_texture
from .stream_buffers import StreamBuffers
from .stream_mesh import PreparedMesh
from .trail_materials import (
    cutout_levels,
    mip_sheet_levels,
    texture_name,
    trail_detail,
)
from .weather import ForestMaterial, ForestWeather

if TYPE_CHECKING:
    from engine.ui import Overlay

_SIZE = 4096
_INSPECTION_LIGHT_CENTER = Position(y=15)
_SHADERS = Path(__file__).with_name("shaders")
_FORMATS = {
    "direct3d12": ("dxil", gpu.SHADER_FORMAT_DXIL),
    "vulkan": ("spv", gpu.SHADER_FORMAT_SPIRV),
    "metal": ("metal", gpu.SHADER_FORMAT_MSL),
}
_IDENTITY: Matrix = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
_SURFACE_MODES = {
    "alpine": -2,
    "sky": -1,
    "distant": 0,
    "solid": 1,
    "canopy": 2,
    "ground": 3,
    "bark": 4,
    "leaf": 5,
    "floor": 6,
    "root_bark": 10,
    "shore": 9,
    "water": 7,
}


def _stream_timing(resources: ExitStack) -> None:
    # During uploads the worker competes for the interpreter with input, the
    # driver and the frame loop. Long scheduling quanta compound across calls.
    previous = sys.getswitchinterval()
    if previous > 0.001:
        sys.setswitchinterval(0.001)
        resources.callback(sys.setswitchinterval, previous)
    if sys.platform == "win32":
        # Without a matching OS timer period, the timed GIL wait can round
        # to 15.6 ms on Windows. Match begin/end for this window's lifetime.
        timers = c.WinDLL("winmm")
        begin, end = timers.timeBeginPeriod, timers.timeEndPeriod
        for function in (begin, end):
            function.argtypes = [c.c_uint]
            function.restype = c.c_uint
        if begin(1) == 0:
            resources.callback(end, 1)


class _RenderCommands:
    """Keep short command recordings together while a Python worker builds tiles."""

    def __init__(self, source: c.CDLL) -> None:
        self.source = source
        # ctypes.CDLL hands the GIL to the worker at every native call. Hundreds
        # of buffer bindings/draws can then pay hundreds of scheduling intervals.
        # Bind only void, non-blocking encoder calls through PyDLL. Resource
        # creation, staging maps, submission and presentation retain SDL's CDLL.
        encoder = c.PyDLL(source._name, handle=source._handle)
        for name in (
            "SDL_BindGPUGraphicsPipeline",
            "SDL_BindGPUVertexBuffers",
            "SDL_BindGPUIndexBuffer",
            "SDL_BindGPUFragmentSamplers",
            "SDL_PushGPUVertexUniformData",
            "SDL_DrawGPUIndexedPrimitives",
            "SDL_UploadToGPUBuffer",
            "SDL_UploadToGPUTexture",
            "SDL_EndGPURenderPass",
            "SDL_EndGPUCopyPass",
        ):
            original = getattr(source, name)
            op = getattr(encoder, name)
            op.argtypes, op.restype = original.argtypes, original.restype
            setattr(self, name, op)

    def __getattr__(self, name: str) -> object:
        return getattr(self.source, name)


def _half_tile(src: bytes, size: int, cutout: bool) -> bytes:
    half = size // 2
    result = bytearray(half * half * 4)
    stride = size * 4
    even = b"".join(src[i : i + stride] for i in range(0, len(src), 2 * stride))
    odd = b"".join(src[i : i + stride] for i in range(stride, len(src), 2 * stride))

    def samples(channel: int) -> tuple[bytes, bytes, bytes, bytes]:
        return (
            even[channel::8],
            even[channel + 4 :: 8],
            odd[channel::8],
            odd[channel + 4 :: 8],
        )

    alphas = samples(3)
    weights = [a + b + c + d for a, b, c, d in zip(*alphas, strict=True)]
    result[3::4] = bytes((w + 2) // 4 for w in weights)
    for channel in range(3):
        values = samples(channel)
        if cutout:
            # Weight colors by coverage so transparent texels cannot tint a needle's edge.
            result[channel::4] = bytes(
                (a + b + c + d + 2) // 4
                if w == 0 or w == 1020
                else (a * wa + b * wb + c * wc + d * wd + w // 2) // w
                for a, b, c, d, wa, wb, wc, wd, w in zip(
                    *values, *alphas, weights, strict=True
                )
            )
        else:
            result[channel::4] = bytes(
                (a + b + c + d + 2) // 4 for a, b, c, d in zip(*values, strict=True)
            )
    return bytes(result)


def _preserve_coverage(tile: bytes, fraction: float) -> bytes:
    """Keep the area passing the shader's 0.5 cutoff constant as leaves recede."""
    alpha = tile[3::4]
    histogram = Counter(alpha)
    target = round(fraction * len(alpha))
    covered = 0
    for pivot in range(255, -1, -1):
        count = histogram[pivot]
        if count and covered + count >= target:
            break
        covered += count
    if pivot == 0 or pivot == 255:
        return tile
    scale = bytes(
        round(
            128 * v / pivot if v <= pivot else 128 + 127 * (v - pivot) / (255 - pivot)
        )
        for v in range(256)
    )
    # A flat group of partly covered texels can straddle the target percentile.
    # Distribute that group evenly by one alpha code on either side of the cutoff.
    corrected = bytearray(alpha.translate(scale))
    remaining = target - covered
    balance = 0
    for i, value in enumerate(alpha):
        if value == pivot:
            balance += remaining
            corrected[i] = 128 if balance >= count else 127
            if balance >= count:
                balance -= count
    result = bytearray(tile)
    result[3::4] = corrected
    return bytes(result)


@lru_cache(maxsize=2)
def _atlas_mips(image: TextureData, columns: int) -> tuple[bytes, ...]:
    """Box-filter each square atlas cell, retaining the original full-resolution level."""
    size = image.width // columns
    rows = image.height // size
    # At 64 texels the 0.9% UV inset on the botanical meshes still contains
    # a full bilinear half-footprint. Smaller cells could sample another species.
    levels: list[bytearray] = []
    s = size
    while s % 2 == 0 and s // 2 >= 64:
        s //= 2
        levels.append(bytearray(columns * rows * s * s * 4))
    for ty in range(rows):
        for tx in range(columns):
            stride = image.width * 4
            start = ty * size * stride + tx * size * 4
            tile = b"".join(
                image.rgba[i : i + size * 4]
                for i in range(start, start + size * stride, stride)
            )
            alpha = tile[3::4]
            cutout = 0 in alpha
            fraction = (
                sum(n for a, n in Counter(alpha).items() if a >= 128) / len(alpha)
                if cutout
                else 1.0
            )
            s = size
            for output in levels:
                tile = _half_tile(tile, s, cutout)
                filtered = _preserve_coverage(tile, fraction) if cutout else tile
                s //= 2
                pitch = columns * s * 4
                for row in range(s):
                    dest = (ty * s + row) * pitch + tx * s * 4
                    output[dest : dest + s * 4] = filtered[
                        row * s * 4 : (row + 1) * s * 4
                    ]
    return (image.rgba, *(bytes(level) for level in levels))


def _upload_levels(
    api: sdl.SDL,
    device: h.Device,
    owner: ExitStack,
    image: TextureData,
    levels: tuple[bytes, ...],
    sampler: h.Sampler,
) -> t.TextureSamplerBinding:
    texture = api.SDL_CreateGPUTexture(
        device,
        t.TextureCreateInfo(
            format=mesh.RGBA8_UNORM,
            usage=1,
            width=image.width,
            height=image.height,
            layer_count_or_depth=1,
            num_levels=len(levels),
        ),
    )
    owner.callback(api.SDL_ReleaseGPUTexture, device, texture)
    with mesh._staged_copy(api, device, b"".join(levels)) as (copy, staging):
        offset = 0
        for lod, pixels in enumerate(levels):
            region = t.TextureRegion(
                texture=texture,
                mip_level=lod,
                w=max(1, image.width >> lod),
                h=max(1, image.height >> lod),
                d=1,
            )
            api.SDL_UploadToGPUTexture(
                copy,
                t.TextureTransferInfo(transfer_buffer=staging, offset=offset),
                region,
                False,
            )
            offset += len(pixels)
    return t.TextureSamplerBinding(texture=texture, sampler=sampler)


def _upload_mipped(
    api: sdl.SDL,
    device: h.Device,
    image: TextureData,
    sampler: h.Sampler,
    owner: ExitStack,
    *,
    other_layers: Sequence[TextureData] = (),
) -> t.TextureSamplerBinding:
    levels = max(image.width, image.height).bit_length()
    images = (image, *other_layers)
    if any(
        (layer.width, layer.height) != (image.width, image.height)
        for layer in other_layers
    ):
        raise ValueError("Texture array layers must share dimensions")
    texture = api.SDL_CreateGPUTexture(
        device,
        t.TextureCreateInfo(
            format=mesh.RGBA8_UNORM,
            usage=3,
            width=image.width,
            height=image.height,
            type=int(bool(other_layers)),
            layer_count_or_depth=len(images),
            num_levels=levels,
        ),
    )
    owner.callback(api.SDL_ReleaseGPUTexture, device, texture)
    with mesh._staged_copy(api, device, b"".join(layer.rgba for layer in images)) as (
        copy,
        staging,
    ):
        for i in range(len(images)):
            api.SDL_UploadToGPUTexture(
                copy,
                t.TextureTransferInfo(
                    transfer_buffer=staging, offset=i * len(image.rgba)
                ),
                t.TextureRegion(
                    texture=texture, layer=i, w=image.width, h=image.height, d=1
                ),
                False,
            )
    if levels > 1:
        # SDL generates the remaining levels on this device before the first draw.
        mipmaps = cast(c.CDLL, api).SDL_GenerateMipmapsForGPUTexture
        mipmaps.argtypes, mipmaps.restype = [h.CommandBuffer, h.Texture], None
        command = api.SDL_AcquireGPUCommandBuffer(device)
        try:
            mipmaps(command, texture)
        except BaseException:
            api.SDL_CancelGPUCommandBuffer(command)
            raise
        api.SDL_SubmitGPUCommandBuffer(command)
    return t.TextureSamplerBinding(texture=texture, sampler=sampler)


def _pipeline(
    api: sdl.SDL, device: h.Device, name: str, target_format: int
) -> h.Pipeline:
    driver = api.SDL_GetGPUDeviceDriver(device).decode()
    suffix, fmt = _FORMATS[driver]
    info = t.GraphicsPipelineCreateInfo()
    with ExitStack() as shaders:
        for stage, label in enumerate(("vertex", "fragment")):
            entry = f"{name}_{label}"
            path = _SHADERS / f"{entry}.{suffix}"
            source = path.read_bytes()
            code = c.create_string_buffer(source)
            shader = api.SDL_CreateGPUShader(
                device,
                t.ShaderCreateInfo(
                    code_size=len(source),
                    code=c.addressof(code),
                    entrypoint=entry.encode(),
                    format=fmt,
                    stage=stage,
                    num_uniform_buffers=2 if stage == 0 else 0,
                    num_samplers={
                        "forest": 2,
                        "trail": 5,
                        "rain": 0,
                        "bank": 1,
                        "water": 5,
                    }[name]
                    if stage == 1
                    else 0,
                ),
            )
            shaders.callback(api.SDL_ReleaseGPUShader, device, shader)
            if stage == 0:
                info.vertex_shader = shader
            else:
                info.fragment_shader = shader
        layout = t.VertexBufferDescription(slot=0, pitch=44)
        attributes = (t.VertexAttribute * 4)(
            t.VertexAttribute(location=0, format=mesh.FLOAT3, offset=0),
            t.VertexAttribute(location=1, format=mesh.FLOAT3, offset=12),
            t.VertexAttribute(location=2, format=mesh.FLOAT2, offset=24),
            t.VertexAttribute(location=3, format=mesh.FLOAT3, offset=32),
        )
        info.vertex_input_state = t.VertexInputState(
            c.pointer(layout), 1, attributes, 4
        )
        info.rasterizer_state.enable_depth_clip = True
        info.depth_stencil_state = t.DepthStencilState(
            compare_op=2, enable_depth_test=True, enable_depth_write=name != "rain"
        )
        color = t.ColorTargetDescription(format=target_format)
        if name == "rain":
            # SDL_GPU_BLENDFACTOR_SRC_ALPHA / ONE_MINUS_SRC_ALPHA; preserve target alpha.
            color.blend_state = t.ColorTargetBlendState(
                src_color_blendfactor=7,
                dst_color_blendfactor=8,
                color_blend_op=1,
                src_alpha_blendfactor=1,
                dst_alpha_blendfactor=2,
                alpha_blend_op=1,
                enable_blend=True,
            )
        info.target_info = t.GraphicsPipelineTargetInfo(
            c.pointer(color), 1, mesh.D16_UNORM, True
        )
        return api.SDL_CreateGPUGraphicsPipeline(device, info)


def _sun_projection(
    sun: Position,
    center: Position = _INSPECTION_LIGHT_CENTER,
    *,
    origin: tuple[float, float] = (0.0, 0.0),
) -> Matrix:
    """Snap the absolute light anchor to texels; return a matrix in render-local space."""
    forward = sun.scaled(-1)
    reference = Position(y=1) if abs(sun.y) < 0.99 else Position(z=1)
    horizontal = reference.cross(forward)
    horizontal = horizontal.scaled(1 / horizontal.length())
    vertical = forward.cross(horizontal)
    right, up, depth = (
        horizontal.scaled(1 / 100),
        vertical.scaled(1 / 90),
        forward.scaled(1 / 220),
    )
    return (
        right.x,
        up.x,
        depth.x,
        0,
        right.y,
        up.y,
        depth.y,
        0,
        right.z,
        up.z,
        depth.z,
        0,
        right.x * origin[0]
        + right.z * origin[1]
        - round(right.dot(center) * (_SIZE / 2)) / (_SIZE / 2),
        up.x * origin[0]
        + up.z * origin[1]
        - round(up.dot(center) * (_SIZE / 2)) / (_SIZE / 2),
        0.5
        - depth.dot(
            Position(x=center.x - origin[0], y=center.y, z=center.z - origin[1])
        ),
        1,
    )


def _rain_streaks() -> MeshData:
    rng = Random(3971)
    batch = MeshData([], [])
    for _ in range(2600):
        x, y, z = rng.random() * 32, rng.random() * 16, rng.random() * 32
        pigment = Color(rng.random(), rng.random(), rng.random())
        start = len(batch.vertices)
        for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
            batch.vertices.append(
                Vertex(x=x, y=y, z=z, color=pigment, u=u, v=v, normal=Position(y=1))
            )
        batch.indices.extend((start, start + 1, start + 2, start, start + 2, start + 3))
    return batch


@dataclass(slots=True, eq=False)
class _Draw:
    obj: SceneObject
    buffers: _UploadedMesh
    texture: t.TextureSamplerBinding
    local: Matrix
    extents: _Bounds
    mode: int
    casts: bool
    detail_key: int = 0
    parent: Matrix = ()
    bounds: _Bounds = field(init=False)
    uniform: c.Array[c.c_float] = field(init=False)
    sort_key: tuple[int, int, int, int] = field(init=False)

    def __post_init__(self) -> None:
        if self.mode in (6, 9):
            group = 1
        elif self.mode in (4, 10):
            group = 2
        elif self.mode == 7:
            group = 3
        elif self.mode in (2, 5):
            group = 4
        elif self.mode <= 0:
            group = 5
        else:
            group = 0
        self.sort_key = (
            group,
            self.detail_key or self.mode,
            id(self.texture),
            id(self.buffers),
        )

    def pose(self, parent: Matrix) -> bool:
        if parent == self.parent:
            return False
        self.parent = parent
        world = self.local if parent == _IDENTITY else compose(parent, self.local)
        self.bounds = (
            self.extents if world == _IDENTITY else _world_bounds(world, self.extents)
        )
        self.uniform = (c.c_float * 32)(
            *world, *_normal_columns(world), *self.obj.tint, self.mode
        )
        return True


def _alpine_in_view(
    bounds: _Bounds, planes: list[_Plane], eye_x: float, eye_z: float
) -> bool:
    dx = (bounds[0] + bounds[3]) * 0.5 - eye_x
    dz = (bounds[2] + bounds[5]) * 0.5 - eye_z
    return 2550.0**2 < dx * dx + dz * dz < 12000.0**2 and _visible(bounds, planes[:-1])


class _ForestRenderer(_GeometryScene):
    def __init__(
        self,
        api: sdl.SDL,
        device: h.Device,
        window: h.Window,
        resources: ExitStack,
        *,
        manager: SceneManager,
        camera: Camera,
        assets: AssetDirectory,
        light: DirectionalLight,
        canopy: Sequence[SceneObject],
        ground: Sequence[SceneObject],
        casters: Sequence[SceneObject],
        hollow_ground: Sequence[SceneObject] = (),
        weather: ForestWeather | None = None,
        sky: Sequence[SceneObject] = (),
    ) -> None:
        if weather is not None and isinstance(api, c.CDLL):
            _stream_timing(resources)
            api = cast(sdl.SDL, _RenderCommands(api))
        self._weather = weather
        self._sky_ids = {id(obj) for obj in sky}
        self._sky_binding: t.TextureSamplerBinding | None = None
        self._shadow_anchor: tuple[float, ...] = ()
        self._local_casters: list[_Draw] = []
        self._check_casters = True
        self._shadow_due = 0.0
        self._bank_due = 0.0
        self._bank_dirty = True
        self._bank_camera: Matrix | None = None
        self._bank_projection = _IDENTITY
        self._bank_level = 0.0
        self._bank_cloud = -1.0
        self._bank_domain: tuple[float, ...] = ()
        self._hud: _GeometryScene | None = None
        self._hud_items: tuple[Overlay, ...] = ()
        self._hud_words: dict[
            str, tuple[TextureData, _Resident[t.TextureSamplerBinding]]
        ] = {}
        self._world_items: tuple[int, ...] = ()
        self._art_textures: dict[TextureData, t.TextureSamplerBinding] = {}
        self._resources = resources
        self._stream_buffers = StreamBuffers(api, device)
        resources.callback(self._stream_buffers.close)
        self._extra_maps: dict[TextureData, int] = {}
        self._prepared_uploads: dict[int, _Resident[_UploadedMesh]] = {}
        self._modes = {id(obj): 2 for obj in canopy if obj.texture is not None}
        self._modes.update((id(obj), 3) for obj in ground)
        self._modes.update((id(obj), 6) for obj in hollow_ground)
        self._atlases = {
            id(obj.texture): 3
            for obj in canopy
            if obj.texture is not None
            and texture_name(obj.texture) is None
            and not isinstance(obj.material, ForestMaterial)
        }
        self._atlases[id(treeline_atlas())] = 2
        self._mip_sampler = api.SDL_CreateGPUSampler(
            device,
            t.SamplerCreateInfo(
                min_filter=1,
                mag_filter=1,
                mipmap_mode=1,
                address_mode_u=2,
                address_mode_v=2,
                max_lod=12.0,
            ),
        )
        resources.callback(api.SDL_ReleaseGPUSampler, device, self._mip_sampler)
        self._caster_ids = {id(obj) for obj in casters}
        self._world: list[_Draw] = []
        self._casters: list[_Draw] = []
        self._shadow_dirty = True
        self._sun = light.direction.scaled(1 / light.direction.length())
        self._light_projection = _sun_projection(self._sun)
        super().__init__(
            api,
            device,
            window,
            resources,
            objects=(),
            camera=camera,
            manager=manager,
            assets=assets,
            light=light,
        )
        self._forest_pipeline = _pipeline(
            api, device, "forest", api.SDL_GetGPUSwapchainTextureFormat(device, window)
        )
        resources.callback(
            api.SDL_ReleaseGPUGraphicsPipeline, device, self._forest_pipeline
        )
        self._forest_shadow = ShadowMap(api, device, window, resources, _SIZE)

        def target(
            fmt: int, usage: int, width: int = _SIZE, height: int = _SIZE
        ) -> h.Texture:
            texture = api.SDL_CreateGPUTexture(
                device,
                t.TextureCreateInfo(
                    format=fmt,
                    usage=usage,
                    width=width,
                    height=height,
                    layer_count_or_depth=1,
                    num_levels=1,
                ),
            )
            resources.callback(api.SDL_ReleaseGPUTexture, device, texture)
            return texture

        self._trail_pipeline: h.Pipeline | None = None
        self._trail_bindings: dict[int, tuple[t.TextureSamplerBinding, ...]] = {}
        if (
            weather is not None
            or hollow_ground
            or any(texture_name(o.texture) == "fir_bark" for o in casters)
        ):
            self._trail_pipeline = _pipeline(
                api,
                device,
                "trail",
                api.SDL_GetGPUSwapchainTextureFormat(device, window),
            )
            resources.callback(
                api.SDL_ReleaseGPUGraphicsPipeline, device, self._trail_pipeline
            )
            self._repeat = api.SDL_CreateGPUSampler(
                device,
                t.SamplerCreateInfo(
                    min_filter=1,
                    mag_filter=1,
                    mipmap_mode=1,
                    address_mode_u=0,
                    address_mode_v=0,
                    max_lod=13.0,
                ),
            )
            resources.callback(api.SDL_ReleaseGPUSampler, device, self._repeat)

            floor_art = Path(__file__).with_name("assets") / "groundcover"
            floor_arrays = []
            for channel in ("color", "detail"):
                images = [
                    load_png(floor_art / f"{name}-{channel}.png")
                    for name in (
                        "needle",
                        "moss",
                        "roots",
                        "alluvium",
                        "broadleaf",
                        "root_bark",
                    )
                ]
                floor_arrays.append(
                    _upload_mipped(
                        api,
                        device,
                        images[0],
                        self._repeat,
                        resources,
                        other_layers=images[1:],
                    )
                )
            bark = _upload_mipped(
                api, device, trail_detail("fir_bark"), self._repeat, resources
            )
            self._trail_bindings[4] = (bark, *floor_arrays)
            self._trail_bindings[10] = self._trail_bindings[4]
            self._trail_bindings[6] = self._trail_bindings[4]
            self._trail_bindings[9] = self._trail_bindings[6]
        if weather is not None:
            # The map, distance readout, recording meter and bearing can all
            # change without causing a full woodland residency transaction.
            self._hud = _GeometryScene(
                api, device, window, resources, objects=(), camera=camera, manager=None
            )
            self._rain_pipeline = _pipeline(
                api,
                device,
                "rain",
                api.SDL_GetGPUSwapchainTextureFormat(device, window),
            )
            resources.callback(
                api.SDL_ReleaseGPUGraphicsPipeline, device, self._rain_pipeline
            )
            self._rain_buffers = self._upload_mesh(_rain_streaks(), resources)
            self._bank_pipeline = _pipeline(api, device, "bank", mesh.RGBA8_UNORM)
            self._water_pipeline = _pipeline(
                api,
                device,
                "water",
                api.SDL_GetGPUSwapchainTextureFormat(device, window),
            )
            for pipeline in (self._bank_pipeline, self._water_pipeline):
                resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, pipeline)
            self._bank_color = target(mesh.RGBA8_UNORM, 1 | 2, 384, 216)
            self._bank_depth = target(mesh.D16_UNORM, 4, 384, 216)
            bank = t.TextureSamplerBinding(
                texture=self._bank_color, sampler=self._mip_sampler
            )
            slope = _upload_mipped(
                api,
                device,
                load_png(Path(__file__).with_name("assets") / "lake_slopes.png"),
                self._repeat,
                resources,
            )
            gravel = _upload_mipped(
                api, device, shore_texture(), self._repeat, resources
            )
            self._art_textures[shore_texture()] = gravel
            self._water_bindings = (bank, slope, gravel)

    def _upload_mesh(self, geometry: MeshData, owner: ExitStack) -> _UploadedMesh:
        ready = self._prepared_uploads.pop(id(geometry), None)
        if ready is None:
            return super()._upload_mesh(geometry, owner)
        owner.enter_context(ready.owner.pop_all())
        return ready.value

    def _stage_chunks(
        self, objects: Sequence[_Drawable], pending: ExitStack
    ) -> None:
        entering: dict[int, PreparedMesh] = {}
        for obj in objects:
            if not isinstance(obj, SceneObject) or not isinstance(
                obj.mesh, PreparedMesh
            ):
                continue
            geometry = obj.mesh
            key = id(geometry)
            if geometry.indices and key not in self.meshes:
                entering[key] = geometry
        self._prepared_uploads.update(
            self._stream_buffers.stage(tuple(entering.values()), pending)
        )

    def _replace(self, objects: Sequence[_Drawable]) -> None:
        # Seed the stock residency cache so the engine will bind our mip chain for
        # both passes, retain it across HUD refreshes, and release it on scene exit.
        if self._hud is not None:
            terrain_and_plants: list[SceneObject | _ResolvedSprite] = []
            labels: list[Overlay] = []
            for item in objects:
                if isinstance(item, (SceneObject, _ResolvedSprite)):
                    terrain_and_plants.append(item)
                else:
                    labels.append(item)
            notes = tuple(labels)
            if notes != self._hud_items:
                # Keep recurring labels such as the eight compass headings on
                # the GPU. Turning through NE/E must not upload a fresh texture.
                words = {
                    n.text
                    for n in notes
                    if isinstance(n, Text)
                    and n.text
                    and len(n.text) <= 64
                    and not any(c.isdigit() for c in n.text)
                }
                for word in words & self._hud_words.keys():
                    pixels, resident = self._hud_words[word]
                    self._hud.glyphs[word] = pixels
                    self._hud.textures[pixels] = resident
                self._hud._replace(notes)
                for word in words - self._hud_words.keys():
                    if len(self._hud_words) >= 64:
                        break
                    pixels = self._hud.glyphs[word]
                    resident = self._hud.textures[pixels]
                    self._resources.callback(resident.owner.pop_all().close)
                    self._hud_words[word] = pixels, resident
                self._hud_items = notes
            world_items = tuple(map(id, terrain_and_plants))
            if self._world_items == world_items:
                return
            objects = terrain_and_plants
        else:
            world_items = ()
        for obj in objects:
            if (
                isinstance(obj, SceneObject)
                and obj.texture is not None
                and obj.texture not in self.textures
            ):
                columns = self._atlases.get(id(obj.texture))
                name = texture_name(obj.texture)
                if obj.texture in self._art_textures:
                    self.textures[obj.texture] = _Resident(
                        self._art_textures[obj.texture], ExitStack()
                    )
                    continue
                with ExitStack() as owner:
                    mat = obj.material
                    levels: tuple[bytes, ...] | None = None
                    if isinstance(mat, ForestMaterial) and mat.mip_sheet:
                        levels = mip_sheet_levels(mat.mip_sheet, obj.texture)
                    elif isinstance(mat, ForestMaterial) and mat.kind == "canopy":
                        levels = _atlas_mips(obj.texture, 3)
                    elif columns is not None:
                        levels = _atlas_mips(obj.texture, columns)
                    elif name in ("fir_spray", "sword_fern"):
                        levels = cutout_levels(name, obj.texture)
                    elif name == "fir_bark" or (
                        isinstance(mat, ForestMaterial)
                        and mat.kind in ("leaf", "solid", "bark")
                    ):
                        binding = _upload_mipped(
                            self.api,
                            self.device,
                            obj.texture,
                            self._repeat
                            if name == "fir_bark"
                            or (isinstance(mat, ForestMaterial) and mat.kind == "bark")
                            else self._mip_sampler,
                            owner,
                        )
                    else:
                        continue
                    if levels is not None:
                        binding = _upload_levels(
                            self.api,
                            self.device,
                            owner,
                            obj.texture,
                            levels,
                            self._mip_sampler,
                        )
                    if self._weather is not None and len(self._art_textures) < 32:
                        # The same authored atlases return as habitats stream in.
                        # Keep their handles until exit and release only tile meshes.
                        self._resources.callback(owner.pop_all().close)
                        self._art_textures[obj.texture] = binding
                    self.textures[obj.texture] = _Resident(binding, owner.pop_all())
        with ExitStack() as pending:
            try:
                self._stage_chunks(objects, pending)
                super()._replace(objects)
            finally:
                self._prepared_uploads.clear()
        previous = {id(draw.obj): draw for draw in self._world}
        extents = {id(draw.buffers): draw.extents for draw in self._world}
        self._world = []
        for obj, buffers, texture in self.draws[: self._world_count]:
            key = id(obj)
            draw = previous.get(key)
            if (
                draw is None
                or draw.buffers is not buffers
                or draw.texture is not texture
            ):
                bounds = extents.get(id(buffers))
                if bounds is None:
                    bounds = extents[id(buffers)] = buffers.bounds or mesh_bounds(
                        obj.mesh
                    )
                mode = self._modes.get(key, 1) if obj.material.lit else 0
                casts = key in self._caster_ids
                detail_key = 0
                if key in self._sky_ids:
                    mode = -1
                elif isinstance(obj.material, ForestMaterial):
                    mat = obj.material
                    mode = _SURFACE_MODES[mat.kind]
                    casts = mat.casts
                    if mat.detail is not None and mat.kind == "solid":
                        mode = 4
                        if mat.detail not in self._extra_maps:
                            detail_key = 16 + len(self._extra_maps)
                            binding = _upload_mipped(
                                self.api,
                                self.device,
                                mat.detail,
                                self._mip_sampler,
                                self._resources,
                            )
                            self._extra_maps[mat.detail] = detail_key
                            self._trail_bindings[detail_key] = (
                                binding,
                                *self._trail_bindings[4][1:],
                            )
                        detail_key = self._extra_maps[mat.detail]
                elif mode:
                    name = texture_name(obj.texture)
                    if name == "fir_bark":
                        mode = 4
                    elif name in ("fir_spray", "sword_fern"):
                        mode = 5
                local = pose_matrix(
                    obj.position,
                    obj.pitch_degrees,
                    obj.rotation_y_degrees,
                    obj.roll_degrees,
                    obj.scale,
                )
                draw = _Draw(
                    obj, buffers, texture, local, bounds, mode, casts, detail_key
                )
            self._world.append(draw)
        casters = [draw for draw in self._world if draw.casts]
        self._sky_binding = next((d.texture for d in self._world if d.mode == -1), None)
        if casters != self._casters:
            self._casters = casters
            self._check_casters = True
            if self._weather is None:
                self._shadow_dirty = True
        # The stock draw method handles pixel-aligned text and its depth-free pipeline.
        self.draws = self.draws[self._world_count :]
        self._world_count = 0
        self._world_items = world_items
        self._bank_dirty = True

    def _draw_meshes(
        self,
        command: h.CommandBuffer,
        render_pass: h.RenderPass,
        draws: Sequence[_Draw],
    ) -> None:
        api = self.api
        texture_binding = api.SDL_BindGPUFragmentSamplers
        vertex_binding = api.SDL_BindGPUVertexBuffers
        index_binding = api.SDL_BindGPUIndexBuffer
        uniform = api.SDL_PushGPUVertexUniformData
        indexed = api.SDL_DrawGPUIndexedPrimitives
        previous_texture = previous_buffers = None
        for draw in draws:
            texture = (
                self._sky_binding
                if draw.mode in (-2, 7) and self._sky_binding is not None
                else draw.texture
            )
            if texture is not previous_texture:
                texture_binding(render_pass, 0, texture, 1)
                previous_texture = texture
            if draw.buffers is not previous_buffers:
                vertex_binding(render_pass, 0, draw.buffers.vertices, 1)
                index_binding(render_pass, draw.buffers.indices, 0)
                previous_buffers = draw.buffers
            uniform(command, 0, draw.uniform, c.sizeof(draw.uniform))
            indexed(render_pass, draw.buffers.index_count, 1, 0, 0, 0)

    def _offscreen(
        self,
        pipeline: h.Pipeline,
        color_target: h.Texture,
        depth_target: h.Texture,
        clear: float,
        draws: Sequence[_Draw],
    ) -> None:
        api = self.api
        command = api.SDL_AcquireGPUCommandBuffer(self.device)
        try:
            color = sdl.ColorTargetInfo(
                texture=color_target,
                clear_color=(clear, clear, clear, clear),
                load_op=1,
                store_op=0,
            )
            depth = t.DepthStencilTargetInfo(
                texture=depth_target, clear_depth=1.0, load_op=1, store_op=1
            )
            render_pass = api.SDL_BeginGPURenderPass(command, color, 1, depth)
            try:
                api.SDL_BindGPUGraphicsPipeline(render_pass, pipeline)
                api.SDL_PushGPUVertexUniformData(
                    command, 1, self._frame, c.sizeof(self._frame)
                )
                self._draw_meshes(command, render_pass, draws)
            finally:
                api.SDL_EndGPURenderPass(render_pass)
        except BaseException:
            api.SDL_CancelGPUCommandBuffer(command)
            raise
        api.SDL_SubmitGPUCommandBuffer(command)

    def _bake_shadow(self) -> None:
        casters = self._local_casters if self._weather is not None else self._casters
        self._forest_shadow.render(
            self._light_projection, ((d.buffers, d.texture, d.uniform) for d in casters)
        )
        self._shadow_dirty = False

    def _mirror_water(
        self, vp: Matrix, camera: Matrix, domain: tuple[float, ...]
    ) -> None:
        eye_x, eye_y, eye_z = camera[12:15]

        def horizontal_distance(draw: _Draw) -> float:
            x, _, z, xx, _, zz = draw.bounds
            return (
                max(0.0, x - eye_x, eye_x - xx) ** 2
                + max(0.0, z - eye_z, eye_z - zz) ** 2
            )

        water = min(
            (d for d in self._on_screen if d.mode == 7),
            key=horizontal_distance,
            default=None,
        )
        if water is None or horizontal_distance(water) > 120.0**2:
            return
        plane = min(water.bounds[4], max(water.bounds[1], eye_y - 0.6))
        old = self._bank_camera
        invalid = (
            old is None
            or domain != self._bank_domain
            or abs(plane - self._bank_level) > 0.6
        )
        cloud = self._weather.cloud if self._weather is not None else 0.0
        moved = old is None or (
            sum((old[i] - camera[i]) ** 2 for i in (12, 13, 14)) > 0.36
            or sum(old[i] * camera[i] for i in (8, 9, 10)) < 0.999
        )
        now = monotonic()
        refresh = invalid or (
            now >= self._bank_due
            and (moved or self._bank_dirty or abs(cloud - self._bank_cloud) > 0.12)
        )
        if refresh:
            mirror = (
                1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                -1.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1.0,
                0.0,
                0.0,
                2.0 * plane,
                0.0,
                1.0,
            )
            self._bank_projection = compose(vp, mirror)
            self._bank_level = plane
            self._bank_cloud = cloud
            self._bank_camera = camera
            self._bank_domain = domain
            self._bank_dirty = False
            self._bank_due = now + 0.2
        self._frame[56:72] = list(self._bank_projection)
        self._frame[72] = self._bank_level
        self._frame[73] = 1.0
        if refresh:
            planes = _frustum(self._bank_projection)
            bank = [
                draw
                for draw in self._world
                if draw.mode not in (-1, 7)
                and draw.bounds[4] >= plane - 0.04
                and (draw.obj.transform is None or draw.obj.transform.world_visible)
                and (
                    _alpine_in_view(draw.bounds, planes, eye_x, eye_z)
                    if draw.mode == -2
                    else (
                        _visible(draw.bounds, planes)
                        and horizontal_distance(draw) < 205.0**2
                    )
                )
            ]
            self._offscreen(
                self._bank_pipeline, self._bank_color, self._bank_depth, 0.0, bank
            )

    def depth_target(self, width: int, height: int) -> t.DepthStencilTargetInfo:
        depth = super().depth_target(width, height)
        camera = self.camera.matrix()
        vp = _view_projection(width / height, camera, self.camera.projection)
        weather = self._weather
        conditions = (-1.0, 0.0, 0.0, 0.0)
        place = (0.0, 0.0, 0.0, 0.0)
        origin = (0.0, 0.0)
        if weather is not None:
            origin = weather.origin
            x = floor((camera[12] + origin[0] + 24.0) / 48.0) * 48.0
            z = floor((camera[14] + origin[1] + 24.0) / 48.0) * 48.0
            y = floor((camera[13] + 8.0) / 16.0) * 16.0 + 12.0
            anchor = (x, y, z, *origin)
            if anchor != self._shadow_anchor:
                self._shadow_anchor = anchor
                self._light_projection = _sun_projection(
                    self._sun, Position(x=x, y=y, z=z), origin=origin
                )
                self._shadow_dirty = self._check_casters = True
                self._shadow_due = 0.0
            conditions = (weather.cloud, weather.rain, weather.wetness, weather.mist)
            place = (
                weather.mist_height,
                origin[0] % 512.0,
                origin[1] % 512.0,
                weather.clock % 1024.0,
            )
        light = self._light_projection
        eye_x, eye_y, eye_z = camera[12:15]
        self._frame = (c.c_float * 80)(
            *vp,
            *self._light_projection,
            *camera[12:15],
            self.light.ambient,
            self._sun.x,
            self._sun.y,
            self._sun.z,
            1 / _SIZE,
            *conditions,
            *place,
            origin[0] % 18.0,
            origin[1] % 18.0,
            camera[0],
            camera[2],
            0.0 if weather is None else weather.phase,
            origin[0] % 8192.0,
            origin[1] % 8192.0,
            0.0,
            *self._bank_projection,
            self._bank_level,
            0.0,
            0.0,
            0.0,
            *(
                light[i] * eye_x
                + light[i + 4] * eye_y
                + light[i + 8] * eye_z
                + light[i + 12]
                for i in range(3)
            ),
            0.0,
        )
        planes = _frustum(vp)
        self._on_screen: list[_Draw] = []
        transforms: dict[int, tuple[Matrix, bool]] = {}
        for draw in self._world:
            parent = draw.obj.transform
            pose, shown = _IDENTITY, True
            if parent is not None:
                state = transforms.get(id(parent))
                if state is None:
                    state = transforms[id(parent)] = (
                        parent.matrix(),
                        parent.world_visible,
                    )
                pose, shown = state
            # A cluster hidden by the walk camera can still shadow a visible trail.
            if draw.pose(pose) and draw.casts:
                self._check_casters = True
                if weather is None or draw in self._local_casters:
                    self._shadow_dirty = True
            if shown and (
                _alpine_in_view(draw.bounds, planes, eye_x, eye_z)
                if draw.mode == -2
                else _visible(draw.bounds, planes)
            ):
                self._on_screen.append(draw)
        # Fill depth with terrain and trail furnishings first. Within the dense
        # forest, nearby foliage occludes more distant alpha-tested boughs.
        fx, fy, fz = camera[8:11]
        ix, iy, iz = (0 if fx >= 0 else 3), (1 if fy >= 0 else 4), (2 if fz >= 0 else 5)

        def draw_order(draw: _Draw) -> tuple[int, int, int, int]:
            if draw.mode in (2, 5):
                box = draw.bounds
                # Cutouts keep front-to-back rejection; nearby crowns within
                # one eight-metre band can share an atlas and mesh binding.
                band = floor((fx * box[ix] + fy * box[iy] + fz * box[iz]) / 8.0)
                return 4, band, draw.sort_key[2], draw.sort_key[3]
            return draw.sort_key

        self._on_screen.sort(key=draw_order)
        if weather is not None and self._check_casters:
            planes = _frustum(self._light_projection)
            local = [draw for draw in self._casters if _visible(draw.bounds, planes)]
            local.sort(key=lambda draw: draw.sort_key[2:])
            self._shadow_dirty |= local != self._local_casters
            self._local_casters = local
            self._check_casters = False
        if self._shadow_dirty and (weather is None or monotonic() >= self._shadow_due):
            self._bake_shadow()
            # Adjacent streamed tiles can arrive over several frames. One
            # cached bake covers those updates; a moved frustum refreshes immediately.
            self._shadow_due = monotonic() + 0.24
        if weather is not None:
            self._mirror_water(vp, camera, (width / height, *origin))
        return depth

    def draw(
        self, command: h.CommandBuffer, render_pass: h.RenderPass, aspect: float
    ) -> None:
        api = self.api
        api.SDL_PushGPUVertexUniformData(command, 1, self._frame, c.sizeof(self._frame))
        if self._trail_pipeline is None:
            api.SDL_BindGPUGraphicsPipeline(render_pass, self._forest_pipeline)
            api.SDL_BindGPUFragmentSamplers(
                render_pass, 1, self._forest_shadow.binding, 1
            )
            self._draw_meshes(command, render_pass, self._on_screen)
        else:
            previous_pipeline = None
            for mode, batch in groupby(
                self._on_screen,
                key=lambda d: (
                    (d.detail_key or d.mode) if d.mode in (4, 6, 7, 9, 10) else 0
                ),
            ):
                pipeline = (
                    self._water_pipeline
                    if mode == 7
                    else self._trail_pipeline
                    if mode
                    else self._forest_pipeline
                )
                changed = pipeline is not previous_pipeline
                if changed:
                    api.SDL_BindGPUGraphicsPipeline(render_pass, pipeline)
                    api.SDL_BindGPUFragmentSamplers(
                        render_pass, 1, self._forest_shadow.binding, 1
                    )
                    previous_pipeline = pipeline
                if mode == 7:
                    for slot, binding in enumerate(self._water_bindings, 2):
                        api.SDL_BindGPUFragmentSamplers(render_pass, slot, binding, 1)
                elif mode:
                    bindings = self._trail_bindings[mode]
                    # Bark and ground share both terrain arrays.
                    for slot, binding in enumerate(
                        bindings if changed else bindings[:1], 2
                    ):
                        api.SDL_BindGPUFragmentSamplers(render_pass, slot, binding, 1)
                self._draw_meshes(command, render_pass, list(batch))
        if self._weather is not None:
            count = int(
                self._rain_buffers.index_count
                // 6
                * self._weather.rain
                * (1.0 - 0.8 * self._weather.shelter)
            )
            if count:
                api.SDL_BindGPUGraphicsPipeline(render_pass, self._rain_pipeline)
                api.SDL_BindGPUVertexBuffers(
                    render_pass, 0, self._rain_buffers.vertices, 1
                )
                api.SDL_BindGPUIndexBuffer(render_pass, self._rain_buffers.indices, 0)
                api.SDL_DrawGPUIndexedPrimitives(render_pass, count * 6, 1, 0, 0, 0)
        self._draw_sprites(command, render_pass)
        self._draw_overlays(command, render_pass)
        if self._hud is not None and self._hud.draws:
            self._hud.size = self.size
            self._hud._draw_overlays(command, render_pass)


def run_forest(
    title: str,
    *,
    scene: Scene,
    camera: Camera,
    controls: Controls,
    audio: Audio | None,
    asset_dir: Path,
    light: DirectionalLight,
    on_update: Callable[[float], None],
    window_size: tuple[int, int],
    fullscreen: bool,
    canopy: Sequence[SceneObject],
    ground: Sequence[SceneObject],
    casters: Sequence[SceneObject],
    hollow_ground: Sequence[SceneObject] = (),
    weather: ForestWeather | None = None,
    sky: Sequence[SceneObject] = (),
) -> None:
    assets = AssetDirectory(asset_dir)
    manager = SceneManager(scene)
    renderer = partial(
        _ForestRenderer,
        manager=manager,
        camera=camera,
        assets=assets,
        light=light,
        canopy=canopy,
        ground=ground,
        casters=casters,
        hollow_ground=hollow_ground,
        weather=weather,
        sky=sky,
    )
    _run_window(
        title,
        renderer,
        controls,
        on_update,
        assets=assets,
        manager=manager,
        audio=audio,
        window_size=window_size,
        fullscreen=fullscreen,
    )
