"""Directional shadow settings and the shared alpha-tested shadow-map pass."""

from collections.abc import Iterable
from contextlib import ExitStack
import ctypes as c
from dataclasses import dataclass
from math import isfinite
from typing import TYPE_CHECKING

from . import _gpu_types as t, _handles as h, _mesh as mesh, sdl
from .geometry import Matrix, Position

if TYPE_CHECKING:
    from .scene import _UploadedMesh


@dataclass(frozen=True, slots=True, kw_only=True)
class ShadowSettings:
    """Light-space coverage in meters around a fixed world center."""

    resolution: int = 2048
    center: Position = Position()
    width: float = 64
    height: float = 64
    depth: float = 128

    def __post_init__(self) -> None:
        if type(self.resolution) is not int or not 1 <= self.resolution <= 0xffffffff:
            raise ValueError("Shadow resolution must be a positive 32-bit integer")
        if not all(isfinite(n) and n > 0 for n in (self.width, self.height, self.depth)):
            raise ValueError("Shadow coverage must have finite positive dimensions")
        if not all(isfinite(n) for n in (self.center.x, self.center.y, self.center.z)):
            raise ValueError("Shadow center must be finite")

    def projection(self, toward_light: Position) -> Matrix:
        forward = toward_light.scaled(-1 / toward_light.length())
        up = Position(y=1) if abs(forward.y) < 0.99 else Position(z=1)
        right = up.cross(forward)
        right = right.scaled(1 / right.length())
        vertical = forward.cross(right).scaled(2 / self.height)
        right = right.scaled(2 / self.width)
        forward = forward.scaled(1 / self.depth)
        return (right.x, vertical.x, forward.x, 0, right.y, vertical.y, forward.y, 0,
                right.z, vertical.z, forward.z, 0, -right.dot(self.center),
                -vertical.dot(self.center), 0.5 - forward.dot(self.center), 1)


class ShadowMap:
    """Draw any renderer's caster list using its world matrices and albedo cutouts."""

    def __init__(self, api: sdl.SDL, device: h.Device, window: h.Window,
                 resources: ExitStack, resolution: int) -> None:
        self.api = api
        self.device = device
        self._window, self._resources = window, resources
        self._masked: dict[bool, h.Pipeline] = {}
        with ExitStack() as pending:
            self.pipeline = mesh.create_pipeline(api, device, window, program="caster", color_format=mesh.RGBA8_UNORM)
            pending.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, self.pipeline)

            def target(fmt: int, usage: int) -> h.Texture:
                image = api.SDL_CreateGPUTexture(device, t.TextureCreateInfo(
                    format=fmt, usage=usage, width=resolution, height=resolution,
                    layer_count_or_depth=1, num_levels=1))
                pending.callback(api.SDL_ReleaseGPUTexture, device, image)
                return image

            self.color = target(mesh.RGBA8_UNORM, 1 | 2)
            self.depth = target(mesh.D16_UNORM, 4)
            sampler = api.SDL_CreateGPUSampler(device, t.SamplerCreateInfo(address_mode_u=2, address_mode_v=2))
            pending.callback(api.SDL_ReleaseGPUSampler, device, sampler)
            self.binding = t.TextureSamplerBinding(texture=self.color, sampler=sampler)
            resources.callback(pending.pop_all().close)

    def render(self, projection: Matrix, casters: Iterable[tuple["_UploadedMesh", t.TextureSamplerBinding,
                                                                  c.Array[c.c_float]]]) -> None:
        """Submit the light view before the window pass on SDL's graphics queue."""
        api = self.api
        command = api.SDL_AcquireGPUCommandBuffer(self.device)
        try:
            color = sdl.ColorTargetInfo(texture=self.color, clear_color=(1, 1, 1, 1), load_op=1, store_op=0, cycle=True)
            depth = t.DepthStencilTargetInfo(texture=self.depth, clear_depth=1, load_op=1, store_op=1, cycle=True)
            render_pass = api.SDL_BeginGPURenderPass(command, color, 1, depth)
            try:
                api.SDL_BindGPUGraphicsPipeline(render_pass, self.pipeline)
                light = (c.c_float * 16)(*projection)
                api.SDL_PushGPUVertexUniformData(command, 1, light, c.sizeof(light))
                previous_texture = previous_mesh = None
                active = self.pipeline
                for buffers, texture, world in casters:
                    if buffers.surface_format and buffers.skinned not in self._masked:
                        program = "skinned_masked_depth" if buffers.skinned else "masked_depth"
                        caster = mesh.create_pipeline(api, self.device, self._window, program=program, color_format=mesh.RGBA8_UNORM)
                        self._resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, self.device, caster)
                        self._masked[buffers.skinned] = caster
                    pipeline = self._masked[buffers.skinned] if buffers.surface_format else self.pipeline
                    if pipeline is not active:
                        assert pipeline is not None
                        api.SDL_BindGPUGraphicsPipeline(render_pass, pipeline)
                        active = pipeline
                    if texture is not previous_texture:
                        api.SDL_BindGPUFragmentSamplers(render_pass, 0, texture, 1)
                        previous_texture = texture
                    if buffers is not previous_mesh:
                        api.SDL_BindGPUVertexBuffers(render_pass, 0, buffers.vertices, 1)
                        api.SDL_BindGPUIndexBuffer(render_pass, buffers.indices, 0)
                        previous_mesh = buffers
                    # Custom renderers may keep more object data after the first sixteen floats.
                    api.SDL_PushGPUVertexUniformData(command, 0, world, c.sizeof(world) if buffers.surface_format else c.sizeof(light))
                    api.SDL_DrawGPUIndexedPrimitives(render_pass, buffers.index_count, 1, 0, 0, 0)
            finally:
                api.SDL_EndGPURenderPass(render_pass)
        except BaseException:
            api.SDL_CancelGPUCommandBuffer(command)
            raise
        api.SDL_SubmitGPUCommandBuffer(command)
