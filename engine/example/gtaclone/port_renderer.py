"""The sample's SDL GPU bindings for shadowed materials and a wide street camera."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import ExitStack
import ctypes as c
from dataclasses import dataclass, field
from enum import IntEnum
from functools import lru_cache, partial
from math import radians, tan
from pathlib import Path
from typing import cast

from engine import _gpu_types as t, _handles as h, _mesh as mesh, gpu, sdl
from engine._runtime import _run_window
from engine._visibility import Bounds as _Bounds, frustum as _frustum, mesh_bounds, visible as _in_view, world_bounds as _world_bounds
from engine.shadows import ShadowMap
from engine.assets import AssetDirectory
from engine.audio import Audio
from engine.geometry import Matrix, compose, pose_matrix
from engine.input import Controls
from engine.scene import (Camera, Scene, SceneManager, SceneObject, _Drawable, _GeometryScene, _UploadedMesh, _normal_columns)


class Surface(IntEnum):
    SKY = 0
    MATTE = 1
    PAINT = 2
    GLASS = 3
    CHROME = 4
    PAVEMENT = 5
    SKYLINE = 6
    EMISSIVE = 7
    WATER = 8
    CORONA = 9


@dataclass(frozen=True, slots=True, kw_only=True)
class WorldObject(SceneObject):
    surface: Surface = Surface.MATTE
    casts_shadow: bool = True
    # Half-width, half-length and opacity of the patch shielded from ambient sky light.
    footprint: tuple[float, float, float] | None = None


def model_surface(model: str, part: str) -> Surface:
    name = part.lower()
    if model == "sky":
        return Surface.SKY
    if "neon" in name or "emissive" in name or "beacon" in name:
        return Surface.EMISSIVE
    if model == "district":
        if name == "light_coronas":
            return Surface.CORONA
        if "skyline" in name:
            return Surface.SKYLINE
        if "water" in name and "tower" not in name:
            return Surface.WATER
    if model.startswith("road_"):
        return Surface.PAVEMENT
    if model in {"car", "coupe", "van", "cruiser"}:
        if "glass" in name:
            return Surface.GLASS
        if "chrome" in name:
            return Surface.CHROME
        if name == "body":
            return Surface.PAINT
    return Surface.MATTE


_FORMATS = {"direct3d12": ("dxil", gpu.SHADER_FORMAT_DXIL),
            "vulkan": ("spv", gpu.SHADER_FORMAT_SPIRV), "metal": ("metal", gpu.SHADER_FORMAT_MSL)}
_SHADERS = Path(__file__).with_name("shaders")
_SHADOW_SIZE = 2048
FIELD_OF_VIEW = 60.


def _pipeline(api: sdl.SDL, device: h.Device, color_format: int, name: str) -> h.Pipeline:
    suffix, fmt = _FORMATS[api.SDL_GetGPUDeviceDriver(device).decode()]
    corona = name == "corona"
    info = t.GraphicsPipelineCreateInfo()
    with ExitStack() as resources:
        for stage_index, stage in enumerate(("vertex", "fragment")):
            entry = name + "_" + stage
            data = (_SHADERS / f"{entry}.{suffix}").read_bytes()
            code = c.create_string_buffer(data)
            shader = api.SDL_CreateGPUShader(device, t.ShaderCreateInfo(
                code_size=len(data), code=c.addressof(code), entrypoint=entry.encode(), format=fmt,
                stage=stage_index, num_uniform_buffers=2 if stage_index == 0 else int(name == "street"),
                num_samplers=2 if stage_index == 1 and not corona else 0))
            resources.callback(api.SDL_ReleaseGPUShader, device, shader)
            if stage_index == 0:
                info.vertex_shader = shader
            else:
                info.fragment_shader = shader
        layout = t.VertexBufferDescription(slot=0, pitch=44)
        attrs = (t.VertexAttribute * 4)(*(t.VertexAttribute(location=i, format=fmt_, offset=offset)
                                         for i, (fmt_, offset) in enumerate(((mesh.FLOAT3, 0), (mesh.FLOAT3, 12),
                                                                              (mesh.FLOAT2, 24), (mesh.FLOAT3, 32)))))
        info.vertex_input_state = t.VertexInputState(c.pointer(layout), 1, attrs, len(attrs))
        info.rasterizer_state.enable_depth_clip = True
        info.depth_stencil_state = t.DepthStencilState(compare_op=2, enable_depth_test=True, enable_depth_write=not corona)
        target = t.ColorTargetDescription(format=color_format)
        if corona:
            # SDL_GPU_BLENDOP_ADD with ONE + ONE for light, ZERO + ONE for alpha.
            target.blend_state = t.ColorTargetBlendState(
                src_color_blendfactor=2, dst_color_blendfactor=2, color_blend_op=1,
                src_alpha_blendfactor=1, dst_alpha_blendfactor=2, alpha_blend_op=1, enable_blend=True)
        info.target_info = t.GraphicsPipelineTargetInfo(c.pointer(target), 1, mesh.D16_UNORM, True)
        return api.SDL_CreateGPUGraphicsPipeline(device, info)


@lru_cache(maxsize=8)
def _camera_uniform(aspect: float, pose: Matrix) -> c.Array[c.c_float]:
    # Orthonormal chase camera; clip HUD geometry separately using the engine's overlay projection.
    x, y, z = pose[12:15]
    view = (pose[0], pose[4], pose[8], 0, pose[1], pose[5], pose[9], 0, pose[2], pose[6], pose[10], 0,
            -(pose[0]*x + pose[1]*y + pose[2]*z), -(pose[4]*x + pose[5]*y + pose[6]*z),
            -(pose[8]*x + pose[9]*y + pose[10]*z), 1)
    focal = 1 / tan(radians(FIELD_OF_VIEW / 2))
    near, far = .17, 400.
    depth = far / (far - near)
    clip = (focal/aspect, 0, 0, 0, 0, focal, 0, 0, 0, 0, depth, 1, 0, 0, -near*depth, 0)
    return (c.c_float * 20)(*compose(clip, view), x, y, z, 1)


@lru_cache(maxsize=2048)
def _world_uniform(world: Matrix, tint: tuple[float, float, float], surface: Surface) -> c.Array[c.c_float]:
    return (c.c_float * 32)(*world, *_normal_columns(world), *tint, surface)


_IDENTITY: Matrix = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
# Matches the oblique street receiver projection in street.hlsl (sun = -.90, .91, -.44).
_PORT_SUN: Matrix = (1/76, 0, 0, 0, .90/(.91*76), .44/(.91*76), -1/60, 0,
                     0, 1/76, 0, 0, 0, 0, 55/60, 1)
_LIGHT_PLANES = _frustum(_PORT_SUN)


@dataclass(slots=True)
class _WorldDraw:
    obj: WorldObject
    buffers: _UploadedMesh
    texture: t.TextureSamplerBinding
    local_bounds: _Bounds
    local_pose: Matrix
    world: Matrix = ()
    bounds: _Bounds = field(init=False)
    uniform: c.Array[c.c_float] = field(init=False)

    def update(self, parent: Matrix) -> None:
        # Imported model nodes already carry their full world matrix.
        world = parent if self.local_pose is _IDENTITY else compose(parent, self.local_pose)
        if self.world != world:
            self.bounds = _world_bounds(world, self.local_bounds)
            self.uniform = _world_uniform(world, self.obj.tint, self.obj.surface)
            self.world = world


class PortRenderer(_GeometryScene):
    def __init__(self, api: sdl.SDL, device: h.Device, window: h.Window, resources: ExitStack,
                 *, scene: Scene, camera: Camera, assets: AssetDirectory) -> None:
        self._world_draws: list[_WorldDraw] = []
        self._casters: list[_WorldDraw] = []
        self._visible: list[_WorldDraw] = []
        self._coronas: list[_WorldDraw] = []
        self._footprints: list[tuple[WorldObject, Matrix]] = []
        super().__init__(api, device, window, resources, objects=(), manager=SceneManager(scene),
                         assets=assets, camera=camera)
        color_format = api.SDL_GetGPUSwapchainTextureFormat(device, window)
        self.street_pipeline = _pipeline(api, device, color_format, "street")
        resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, self.street_pipeline)
        self.corona_pipeline = _pipeline(api, device, color_format, "corona")
        resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, self.corona_pipeline)
        self._port_shadow = ShadowMap(api, device, window, resources, _SHADOW_SIZE)
        self._push_contacts = c.CFUNCTYPE(None, h.CommandBuffer, c.c_uint32, c.c_void_p, c.c_uint32)(
            ("SDL_PushGPUFragmentUniformData", cast(c.CDLL, api)))

    def _replace(self, objects: Sequence[_Drawable]) -> None:
        super()._replace(objects)
        # The engine owns GPU residency. Reuse metadata only while its exact upload
        # is live. HUD label edits can revise the scene without changing city draws.
        previous = {id(draw.obj): draw for draw in self._world_draws}
        boxes = {id(draw.buffers): draw.local_bounds for draw in self._world_draws}
        world_draws = []
        for obj, buffers, texture in self.draws[:self._world_count]:
            assert isinstance(obj, WorldObject)
            draw = previous.get(id(obj))
            if draw is None or draw.buffers is not buffers or draw.texture is not texture:
                bounds = boxes.get(id(buffers))
                if bounds is None:
                    bounds = boxes[id(buffers)] = buffers.bounds or mesh_bounds(obj.mesh)
                local = pose_matrix(obj.position, obj.pitch_degrees, obj.rotation_y_degrees, obj.roll_degrees, obj.scale)
                draw = _WorldDraw(obj, buffers, texture, bounds, _IDENTITY if local == _IDENTITY else local)
            world_draws.append(draw)
        self._world_draws = world_draws

    def _prepare_frame(self, aspect: float) -> None:
        self._camera_data = _camera_uniform(aspect, self.camera.matrix())
        planes = _frustum(tuple(self._camera_data[:16]))
        self._casters.clear()
        self._visible.clear()
        self._coronas.clear()
        self._footprints.clear()
        for draw in self._world_draws:
            obj = draw.obj
            pose = obj.transform
            if pose is not None and not pose.visible:
                continue
            parent = pose.matrix() if pose is not None else _IDENTITY
            draw.update(parent)
            if obj.casts_shadow and obj.surface != Surface.CORONA and _in_view(draw.bounds, _LIGHT_PLANES):
                self._casters.append(draw)
            if _in_view(draw.bounds, planes):
                (self._coronas if obj.surface == Surface.CORONA else self._visible).append(draw)
            if obj.footprint is not None and pose is not None:
                self._footprints.append((obj, parent))

    def _contacts(self) -> c.Array[c.c_float]:
        eye = self.camera.position
        nearby: list[tuple[float, tuple[float, ...], tuple[float, ...]]] = []
        for obj, m in self._footprints:
            assert obj.footprint is not None
            x, y, z = m[12:15]
            d2 = (x - eye.x)**2 + (z - eye.z)**2
            if d2 > 40.**2:
                continue
            w, length, strength = obj.footprint
            right, forward = (m[0], m[2]), (m[8], m[10])
            # Character torsos pivot at the waist. Tires and chassis are authored at ground.
            ground = y - (.88 if obj.surface == Surface.MATTE else 0.)
            nearby.append((d2, (x, z, ground, strength),
                           (right[0]/w, right[1]/w, forward[0]/length, forward[1]/length)))
        contacts = sorted(nearby, key=lambda a: a[0])[:16]
        data = (c.c_float * 132)(len(contacts))
        for i, (_, center, axes) in enumerate(contacts):
            data[4 + i*4:8 + i*4] = list(center)
            data[68 + i*4:72 + i*4] = list(axes)
        return data

    def depth_target(self, width: int, height: int) -> t.DepthStencilTargetInfo:
        depth = super().depth_target(width, height)
        self._prepare_frame(width / height)
        self._port_shadow.render(_PORT_SUN, ((d.buffers, d.texture, d.uniform) for d in self._casters))
        return depth

    def _draw_world(self, command: h.CommandBuffer, render_pass: h.RenderPass) -> None:
        api = self.api
        api.SDL_BindGPUGraphicsPipeline(render_pass, self.street_pipeline)
        texture_bound = None
        api.SDL_BindGPUFragmentSamplers(render_pass, 1, self._port_shadow.binding, 1)
        mesh_bound = None
        for draw in self._visible:
            buffers = draw.buffers
            if texture_bound is not draw.texture:
                api.SDL_BindGPUFragmentSamplers(render_pass, 0, draw.texture, 1)
                texture_bound = draw.texture
            if mesh_bound is not buffers:
                api.SDL_BindGPUVertexBuffers(render_pass, 0, buffers.vertices, 1)
                api.SDL_BindGPUIndexBuffer(render_pass, buffers.indices, 0)
                mesh_bound = buffers
            uniform = draw.uniform
            api.SDL_PushGPUVertexUniformData(command, 0, uniform, c.sizeof(uniform))
            api.SDL_DrawGPUIndexedPrimitives(render_pass, buffers.index_count, 1, 0, 0, 0)

    def draw(self, command: h.CommandBuffer, render_pass: h.RenderPass, aspect: float) -> None:
        api = self.api
        view = self._camera_data
        api.SDL_PushGPUVertexUniformData(command, 1, view, c.sizeof(view))
        contacts = self._contacts()
        self._push_contacts(command, 0, contacts, c.sizeof(contacts))
        self._draw_world(command, render_pass)
        if self._coronas:
            api.SDL_BindGPUGraphicsPipeline(render_pass, self.corona_pipeline)
            for draw in self._coronas:
                buffers = draw.buffers
                api.SDL_BindGPUVertexBuffers(render_pass, 0, buffers.vertices, 1)
                api.SDL_BindGPUIndexBuffer(render_pass, buffers.indices, 0)
                api.SDL_PushGPUVertexUniformData(command, 0, draw.uniform, c.sizeof(draw.uniform))
                api.SDL_DrawGPUIndexedPrimitives(render_pass, buffers.index_count, 1, 0, 0, 0)
        self._draw_sprites(command, render_pass)
        self._draw_overlays(command, render_pass)


def run_port(title: str, *, scene: Scene, camera: Camera, controls: Controls,
             on_update: Callable[[float], None], asset_dir: Path, audio: Audio | None,
             window_size: tuple[int, int], fullscreen: bool) -> None:
    assets = AssetDirectory(asset_dir)
    renderer = partial(PortRenderer, scene=scene, camera=camera, assets=assets)
    _run_window(title, renderer, controls, on_update, assets=assets, audio=audio,
                window_size=window_size, fullscreen=fullscreen)
