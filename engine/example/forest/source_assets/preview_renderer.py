"""Render the source materials with their normal, roughness and height channels."""

from __future__ import annotations

import ctypes as c
from collections.abc import Sequence
from contextlib import ExitStack
from itertools import groupby
from pathlib import Path

from engine import _gpu_types as t
from engine import _handles as h
from engine import _mesh as mesh
from engine import sdl
from engine.assets import AssetDirectory, TextureData
from engine.geometry import Matrix, compose
from engine.scene import Camera, DirectionalLight, SceneManager, SceneObject, _Resident
from engine.ui import Overlay

from ..renderer import _FORMATS, _SHADERS, _Draw, _ForestRenderer, _upload_mipped

_LOCAL_SHADERS = Path(__file__).with_name("shaders")


def _pipeline(api: sdl.SDL, device: h.Device, window: h.Window) -> h.Pipeline:
    suffix, fmt = _FORMATS[api.SDL_GetGPUDeviceDriver(device).decode()]
    info = t.GraphicsPipelineCreateInfo()
    with ExitStack() as shaders:
        for stage, (directory, entry) in enumerate(
            ((_SHADERS, "forest_vertex"), (_LOCAL_SHADERS, "material_fragment"))
        ):
            source = (directory / f"{entry}.{suffix}").read_bytes()
            code = c.create_string_buffer(source)
            shader = api.SDL_CreateGPUShader(
                device,
                t.ShaderCreateInfo(
                    code_size=len(source),
                    code=c.addressof(code),
                    entrypoint=entry.encode(),
                    format=fmt,
                    stage=stage,
                    num_uniform_buffers=0 if stage else 2,
                    num_samplers=5 if stage else 0,
                ),
            )
            shaders.callback(api.SDL_ReleaseGPUShader, device, shader)
            if stage:
                info.fragment_shader = shader
            else:
                info.vertex_shader = shader
        layout = t.VertexBufferDescription(slot=0, pitch=44)
        attributes = (t.VertexAttribute * 4)(
            *(
                t.VertexAttribute(location=i, format=fmt_, offset=offset)
                for i, (fmt_, offset) in enumerate(
                    (
                        (mesh.FLOAT3, 0),
                        (mesh.FLOAT3, 12),
                        (mesh.FLOAT2, 24),
                        (mesh.FLOAT3, 32),
                    )
                )
            )
        )
        info.vertex_input_state = t.VertexInputState(
            c.pointer(layout), 1, attributes, 4
        )
        info.rasterizer_state.enable_depth_clip = True
        info.depth_stencil_state = t.DepthStencilState(
            compare_op=2, enable_depth_test=True, enable_depth_write=True
        )
        color = t.ColorTargetDescription(
            format=api.SDL_GetGPUSwapchainTextureFormat(device, window)
        )
        info.target_info = t.GraphicsPipelineTargetInfo(
            c.pointer(color), 1, mesh.D16_UNORM, True
        )
        return api.SDL_CreateGPUGraphicsPipeline(device, info)


class InspectorRenderer(_ForestRenderer):
    def __init__(
        self,
        api: sdl.SDL,
        device: h.Device,
        window: h.Window,
        resources: ExitStack,
        *,
        camera: Camera,
        assets: AssetDirectory,
        manager: SceneManager,
        light: DirectionalLight,
        kinds: dict[int, int],
        casters: Sequence[SceneObject],
        details: dict[int, TextureData],
        moss: TextureData,
        moss_detail: TextureData,
    ) -> None:
        self._kinds = kinds
        self._detail_bindings: dict[int, t.TextureSamplerBinding] = {}

        def sampler(address: int) -> h.Sampler:
            result = api.SDL_CreateGPUSampler(
                device,
                t.SamplerCreateInfo(
                    min_filter=1,
                    mag_filter=1,
                    mipmap_mode=1,
                    address_mode_u=address,
                    address_mode_v=address,
                    max_lod=13.0,
                ),
            )
            resources.callback(api.SDL_ReleaseGPUSampler, device, result)
            return result

        self._repeat, self._clamp = sampler(0), sampler(2)
        super().__init__(
            api,
            device,
            window,
            resources,
            camera=camera,
            assets=assets,
            manager=manager,
            light=light,
            canopy=(),
            ground=(),
            casters=casters,
        )
        self._modes.update(kinds)
        self._forest_pipeline = _pipeline(api, device, window)
        resources.callback(
            api.SDL_ReleaseGPUGraphicsPipeline, device, self._forest_pipeline
        )
        # A specimen occupies a small fraction of the gameplay forest's shadow frustum.
        zoom: Matrix = (3.0, 0, 0, 0, 0, 3.0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
        self._light_projection = compose(zoom, self._light_projection)
        flat = TextureData(width=1, height=1, rgba=bytes((128, 128, 226, 128)))
        self._flat = _upload_mipped(api, device, flat, self._repeat, resources)
        self._moss = _upload_mipped(api, device, moss, self._repeat, resources)
        self._moss_data = _upload_mipped(
            api, device, moss_detail, self._repeat, resources
        )
        bindings: dict[int, t.TextureSamplerBinding] = {}
        for key, material in details.items():
            if id(material) not in bindings:
                bindings[id(material)] = _upload_mipped(
                    api, device, material, self._repeat, resources
                )
            self._detail_bindings[key] = bindings[id(material)]

    def _replace(self, objects: Sequence[SceneObject | Overlay]) -> None:
        for obj in objects:
            if (
                not isinstance(obj, SceneObject)
                or obj.texture is None
                or obj.texture in self.textures
            ):
                continue
            sampler = self._clamp if self._kinds.get(id(obj)) == 2 else self._repeat
            with ExitStack() as owner:
                binding = _upload_mipped(
                    self.api, self.device, obj.texture, sampler, owner
                )
                self.textures[obj.texture] = _Resident(binding, owner.pop_all())
        super()._replace(objects)

    def _draw_meshes(
        self,
        command: h.CommandBuffer,
        render_pass: h.RenderPass,
        draws: Sequence[_Draw],
    ) -> None:
        if draws is self._casters:
            super()._draw_meshes(command, render_pass, draws)
            return
        self.api.SDL_BindGPUFragmentSamplers(render_pass, 3, self._moss, 1)
        self.api.SDL_BindGPUFragmentSamplers(render_pass, 4, self._moss_data, 1)
        for binding, batch in groupby(
            draws, key=lambda d: self._detail_bindings.get(id(d.obj), self._flat)
        ):
            self.api.SDL_BindGPUFragmentSamplers(render_pass, 2, binding, 1)
            super()._draw_meshes(command, render_pass, list(batch))
