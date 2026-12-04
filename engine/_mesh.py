"""Static indexed meshes and their SDL GPU pipeline."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
import ctypes as c
from pathlib import Path
from typing import Literal

from . import _gpu_types as t
from . import gpu
from . import _handles as h
from .assets import TextureData
from .material2d import Material2D
from .sdl import SDL


D16_UNORM = 58
FLOAT3 = 11
FLOAT2 = 10
RGBA8_UNORM = 4
BUFFER_VERTEX = 1
BUFFER_INDEX = 2
SHADERS = Path(__file__).with_name("shaders")


def _shader(api: SDL, device: h.Device, driver: str, stage: Literal["vertex", "fragment"], *, program: str = "mesh",
            material: Material2D | None = None) -> h.Shader:
    formats = {
        "direct3d12": ("dxil", gpu.SHADER_FORMAT_DXIL),
        "vulkan": ("spv", gpu.SHADER_FORMAT_SPIRV),
        "metal": ("metal", gpu.SHADER_FORMAT_MSL),
    }
    if driver not in formats:
        raise RuntimeError(f"No mesh shaders for SDL GPU driver {driver}")
    suffix, shader_format = formats[driver]
    stem = stage if program == "mesh" else f"{program}_{stage}"
    path = SHADERS / (f"{program.removeprefix('skinned_')}.metal" if driver == "metal" and program not in ("sprite","vector") else f"{stem}.{suffix}")
    try:
        data = material.programs[program][suffix] if material else path.read_bytes()
        if driver == "metal" and program.startswith("skinned_"):
            data = b"#define SKINNED 1\n" + data
        program = program.removeprefix("skinned_")
        code = c.create_string_buffer(data)
        vertex = stage == "vertex"
        info = t.ShaderCreateInfo(
            code_size=len(data), code=c.addressof(code), entrypoint=f"{stage}_main".encode(),
            format=shader_format, stage=0 if vertex else 1,
            num_uniform_buffers=(2 if program in ("caster", "masked_depth") else 1) if vertex else
            (2 if material else int(program in ("surface", "sprite", "vector"))),
            num_samplers=((2 if program in ("receiver","surface") or program=="sprite" and (not material or material.normal_slot) else 0 if program=="vector" else 1)
                          + (len(material.textures) if material else 0)) if not vertex else 0,
        )
        return api.SDL_CreateGPUShader(device, info)
    except (OSError, RuntimeError) as error:
        raise RuntimeError(f"Loading {path.name} for {driver}: {error}") from error


def create_pipeline(api: SDL, device: h.Device, window: h.Window, *, overlay: bool = False,
                    program: str = "mesh", color_format: int | None = None, blend: bool = False,
                    material: Material2D | None = None) -> h.Pipeline:
    driver = api.SDL_GetGPUDeviceDriver(device).decode()
    if overlay:
        program = "overlay"
    with ExitStack() as shaders:
        info = t.GraphicsPipelineCreateInfo()
        info.vertex_shader = _shader(api, device, driver, "vertex", program=program)
        shaders.callback(api.SDL_ReleaseGPUShader, device, info.vertex_shader)
        info.fragment_shader = _shader(api, device, driver, "fragment", program=program, material=material)
        shaders.callback(api.SDL_ReleaseGPUShader, device, info.fragment_shader)

        skin = program.startswith("skinned_")
        extended = skin or program in ("surface", "masked_depth")
        instanced = program in ("instanced", "sprite", "vector")
        instance_fields = 4 if program in ("sprite","vector") else 5
        layouts = (t.VertexBufferDescription * (2 if instanced else 1))(
            t.VertexBufferDescription(slot=0, pitch=80 if skin else 48 if extended else 44),
            *((t.VertexBufferDescription(slot=1, pitch=16*instance_fields, input_rate=1),) if instanced else ()))
        attributes = (t.VertexAttribute * (4 + instance_fields if instanced else 7 if skin else 5 if extended else 4))(
            t.VertexAttribute(location=0, format=FLOAT3, offset=0),
            t.VertexAttribute(location=1, format=FLOAT3, offset=12),
            t.VertexAttribute(location=2, format=FLOAT2, offset=24),
            t.VertexAttribute(location=3, format=FLOAT3, offset=32),
            *(t.VertexAttribute(location=4+i, buffer_slot=1, format=12, offset=16*i) for i in range(instance_fields) if instanced),
            *((t.VertexAttribute(location=4, format=9, offset=44),) if extended else ()),
            *((t.VertexAttribute(location=5, format=12, offset=48),
               t.VertexAttribute(location=6, format=12, offset=64)) if skin else ()),
        )
        if program == "vector":
            layouts[0].pitch = 24
            attributes = (t.VertexAttribute * 6)(
                t.VertexAttribute(location=0,format=FLOAT2),t.VertexAttribute(location=1,format=12,offset=8),
                *(t.VertexAttribute(location=4+i,buffer_slot=1,format=12,offset=16*i) for i in range(4)))
        info.vertex_input_state = t.VertexInputState(layouts, len(layouts), attributes, len(attributes))
        info.rasterizer_state.enable_depth_clip = True
        info.depth_stencil_state = t.DepthStencilState(
            compare_op=2,  # SDL_GPU_COMPAREOP_LESS
            enable_depth_test=not (overlay or program in ("sprite", "vector")), enable_depth_write=not (overlay or blend),
        )
        color = t.ColorTargetDescription(format=color_format if color_format is not None else
                                        api.SDL_GetGPUSwapchainTextureFormat(device, window))
        if overlay or blend:
            color.blend_state = t.ColorTargetBlendState(
                src_color_blendfactor=7, dst_color_blendfactor=8, color_blend_op=1,
                src_alpha_blendfactor=2, dst_alpha_blendfactor=8, alpha_blend_op=1, enable_blend=True,
            )
        info.target_info = t.GraphicsPipelineTargetInfo(c.pointer(color), 1, D16_UNORM, True)
        return api.SDL_CreateGPUGraphicsPipeline(device, info)


@contextmanager
def _staged_copy(api: SDL, device: h.Device, data: bytes) -> Iterator[tuple[h.CopyPass, h.TransferBuffer]]:
    if len(data) > 0xFFFFFFFF:
        raise ValueError("Upload exceeds SDL's 32-bit transfer buffer size")
    staging_info = t.TransferBufferCreateInfo(size=len(data))
    staging = api.SDL_CreateGPUTransferBuffer(device, staging_info)
    try:
        mapped = api.SDL_MapGPUTransferBuffer(device, staging, False)
        try:
            c.memmove(mapped, data, len(data))
        finally:
            api.SDL_UnmapGPUTransferBuffer(device, staging)

        command = api.SDL_AcquireGPUCommandBuffer(device)
        try:
            copy = api.SDL_BeginGPUCopyPass(command)
            try:
                yield copy, staging
            finally:
                api.SDL_EndGPUCopyPass(copy)
        except BaseException:
            api.SDL_CancelGPUCommandBuffer(command)
            raise
        api.SDL_SubmitGPUCommandBuffer(command)
    finally:
        api.SDL_ReleaseGPUTransferBuffer(device, staging)


def upload_buffer(api: SDL, device: h.Device, usage: int, data: bytes, resources: ExitStack) -> t.BufferBinding:
    info = t.BufferCreateInfo(usage=usage, size=len(data))
    buffer = api.SDL_CreateGPUBuffer(device, info)
    resources.callback(api.SDL_ReleaseGPUBuffer, device, buffer)
    write_buffer(api, device, buffer, data, cycle=False)
    return t.BufferBinding(buffer=buffer)


def write_buffer(api: SDL, device: h.Device, buffer: h.Buffer, data: bytes, *, cycle: bool) -> None:
    with _staged_copy(api, device, data) as (copy, staging):
        source = t.TransferBufferLocation(transfer_buffer=staging)
        destination = t.BufferRegion(buffer=buffer, size=len(data))
        api.SDL_UploadToGPUBuffer(copy, source, destination, cycle)


def upload_texture(api: SDL, device: h.Device, image: TextureData, resources: ExitStack) -> h.Texture:
    levels = max(image.width, image.height).bit_length()
    info = t.TextureCreateInfo(format=RGBA8_UNORM, usage=3 if levels > 1 else 1, width=image.width, height=image.height,
                               layer_count_or_depth=1, num_levels=levels)
    texture = api.SDL_CreateGPUTexture(device, info)
    resources.callback(api.SDL_ReleaseGPUTexture, device, texture)
    with _staged_copy(api, device, image.rgba) as (copy, staging):
        source = t.TextureTransferInfo(transfer_buffer=staging)
        region = t.TextureRegion(texture=texture, w=image.width, h=image.height, d=1)
        api.SDL_UploadToGPUTexture(copy, source, region, False)
    if levels > 1:
        command = api.SDL_AcquireGPUCommandBuffer(device)
        api.SDL_GenerateMipmapsForGPUTexture(command, texture)
        api.SDL_SubmitGPUCommandBuffer(command)
    return texture
