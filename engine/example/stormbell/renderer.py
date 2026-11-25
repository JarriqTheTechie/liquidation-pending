"""Cel-lit skinned characters and an ink silhouette over the native shrine scene."""

import ctypes as c
from array import array
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack
from dataclasses import replace
from functools import partial
from pathlib import Path

import engine
from engine import _gpu_types as t
from engine import _handles as h
from engine import _mesh as mesh
from engine import _visibility as visibility
from engine import gpu, sdl
from engine._runtime import _run_window
from engine.geometry import Matrix, MeshData, Position, compose
from engine.input import Controls
from engine.lighting import PointLight
from engine.scene import (
    SceneFile,
    SceneManager,
    _GeometryScene,
    _normal_columns,
    _UploadedMesh,
    _view_projection,
    _WorldPlacement,
)
from engine.shadows import ShadowMap

from .render_poses import FramePoses, SkinnedPlacement, share_rigs

type Instance = tuple[_WorldPlacement, MeshData, _UploadedMesh]
type Caster = tuple[_UploadedMesh, t.TextureSamplerBinding, c.Array[c.c_float]]

SHADERS = Path(__file__).with_name("shaders")
FORMATS = {
    "direct3d12": ("dxil", gpu.SHADER_FORMAT_DXIL),
    "vulkan": ("spv", gpu.SHADER_FORMAT_SPIRV),
    "metal": ("metal", gpu.SHADER_FORMAT_MSL),
}


def _character_pipeline(
    api: sdl.SDL, device: h.Device, window: h.Window, *, ink: bool, blend: bool = False
) -> h.Pipeline:
    extension, fmt = FORMATS[api.SDL_GetGPUDeviceDriver(device).decode()]
    entries = (
        ("ink_vertex", "ink_fragment") if ink else ("vertex_main", "anime_fragment")
    )
    info = t.GraphicsPipelineCreateInfo()
    with ExitStack() as temporary:
        for stage, name in enumerate(entries):
            data = (SHADERS / f"{name}.{extension}").read_bytes()
            code = c.create_string_buffer(data)
            shader = api.SDL_CreateGPUShader(
                device,
                t.ShaderCreateInfo(
                    code_size=len(data),
                    code=c.addressof(code),
                    entrypoint=name.encode(),
                    format=fmt,
                    stage=stage,
                    num_samplers=2 if stage and not ink else 0,
                    num_uniform_buffers=(0 if ink else 2)
                    if stage
                    else (2 if ink else 1),
                ),
            )
            temporary.callback(api.SDL_ReleaseGPUShader, device, shader)
            if stage == 0:
                info.vertex_shader = shader
            else:
                info.fragment_shader = shader
        layout = t.VertexBufferDescription(slot=0, pitch=80)
        attrs = (t.VertexAttribute * 7)(
            *(
                t.VertexAttribute(location=i, format=kind, offset=offset)
                for i, (kind, offset) in enumerate(
                    ((11, 0), (11, 12), (10, 24), (11, 32), (9, 44), (12, 48), (12, 64))
                )
            )
        )
        info.vertex_input_state = t.VertexInputState(
            c.pointer(layout), 1, attrs, len(attrs)
        )
        info.rasterizer_state.enable_depth_clip = True
        info.rasterizer_state.cull_mode = 1 if ink else 0
        info.depth_stencil_state = t.DepthStencilState(
            compare_op=2, enable_depth_test=True, enable_depth_write=not (ink or blend)
        )
        target = t.ColorTargetDescription(
            format=api.SDL_GetGPUSwapchainTextureFormat(device, window)
        )
        if blend:
            target.blend_state = t.ColorTargetBlendState(
                src_color_blendfactor=7,
                dst_color_blendfactor=8,
                color_blend_op=1,
                src_alpha_blendfactor=2,
                dst_alpha_blendfactor=8,
                alpha_blend_op=1,
                enable_blend=True,
            )
        info.target_info = t.GraphicsPipelineTargetInfo(
            c.pointer(target), 1, mesh.D16_UNORM, True
        )
        return api.SDL_CreateGPUGraphicsPipeline(device, info)


class ShrineRenderer(_GeometryScene):
    def __init__(
        self,
        api: sdl.SDL,
        device: h.Device,
        window: h.Window,
        resources: ExitStack,
        *,
        level: SceneFile,
        manager: SceneManager,
        light: engine.DirectionalLight,
        cinematic: bool,
        focus: Callable[[], Position],
    ) -> None:
        self.focus = focus
        self.cinematic = cinematic
        self.poses = FramePoses()
        self.skin_draws: list[_WorldPlacement] = []
        self.shadow_center: Position | None = None
        self.static_buffers: dict[int, tuple[t.BufferBinding, dict[int, int]]] = {}
        self.static_uploads = resources.enter_context(ExitStack())
        self.static_casters: list[Caster] = []
        self.moving_casters: list[_WorldPlacement] = []
        self.caster_projection: Matrix = ()
        self.shadow_frame = -2
        self.moving_shadow: list[tuple[int, Matrix, tuple[Matrix, ...]]] | None = None
        super().__init__(
            api,
            device,
            window,
            resources,
            objects=(),
            manager=manager,
            assets=level.assets,
            camera=level.camera,
            light=light,
        )
        self._display_matrix = self.poses.matrix
        for blend in (False, True):
            pipeline = _character_pipeline(api, device, window, ink=False, blend=blend)
            resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, pipeline)
            self._surface_pipelines[True, blend] = pipeline
        self.ink = _character_pipeline(api, device, window, ink=True)
        resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, self.ink)

    def _world_placements(self) -> list[_WorldPlacement]:
        if self._placements is None:
            self.static_uploads.close()
            self.static_buffers.clear()
            self.caster_projection = ()
            placements = super()._world_placements()
            share_rigs(placements, self.poses)
            self.skin_draws = [
                item for item in placements if isinstance(item, SkinnedPlacement)
            ]
        return super()._world_placements()

    def _visible_groups(
        self, view: Matrix, local_lights: Sequence[PointLight]
    ) -> Iterator[list[Instance]]:
        for members in super()._visible_groups(view, local_lights):
            if len(members) > 1 and any(
                row[0].obj.transform is not None or row[0].buffers is not row[2]
                for row in members
            ):
                # Wind banners have moving transforms. Updating a tiny constant
                # buffer is cheaper than allocating and uploading a vertex buffer.
                for row in members:
                    yield [row]
            else:
                yield members

    def _draw_instances(
        self,
        command: h.CommandBuffer,
        render_pass: h.RenderPass,
        view: Matrix,
        items: list[Instance],
        slot: int,
    ) -> None:
        first, _, buffers = items[0]
        key = id(buffers)
        api = self.api
        if self._instance_pipeline is None:
            self._instance_pipeline = mesh.create_pipeline(
                api, self.device, self.window, program="instanced"
            )
            self._resources.callback(
                api.SDL_ReleaseGPUGraphicsPipeline, self.device, self._instance_pipeline
            )
        if key not in self.static_buffers:
            offsets: dict[int, int] = {}
            data = array("f")
            for placement in self._world_placements():
                if placement.buffers is buffers and placement.obj.transform is None:
                    offsets[id(placement)] = len(offsets)
                    data.extend(placement.local)
                    data.extend((*placement.obj.tint, 1.0))
            binding = mesh.upload_buffer(
                api,
                self.device,
                mesh.BUFFER_VERTEX,
                data.tobytes(),
                self.static_uploads,
            )
            self.static_buffers[key] = binding, offsets
        binding, offsets = self.static_buffers[key]
        direction = self.light.direction
        uniform = (c.c_float * 20)(
            *view,
            direction.x,
            direction.y,
            direction.z,
            self.light.ambient if first.obj.material.lit else 1.0,
        )
        api.SDL_BindGPUGraphicsPipeline(render_pass, self._instance_pipeline)
        api.SDL_BindGPUFragmentSamplers(render_pass, 0, first.texture, 1)
        api.SDL_BindGPUVertexBuffers(render_pass, 0, buffers.vertices, 1)
        api.SDL_BindGPUVertexBuffers(render_pass, 1, binding, 1)
        api.SDL_BindGPUIndexBuffer(render_pass, buffers.indices, 0)
        api.SDL_PushGPUVertexUniformData(command, 0, uniform, c.sizeof(uniform))
        # Submit the visible runs from the resident buffer. Frustum motion never
        # reallocates GPU storage or changes which instances reach the draw.
        start = previous = offsets[id(first)]
        for item, _, _ in items[1:]:
            offset = offsets[id(item)]
            if offset != previous + 1:
                api.SDL_DrawGPUIndexedPrimitives(
                    render_pass, buffers.index_count, previous - start + 1, 0, 0, start
                )
                start = offset
            previous = offset
        api.SDL_DrawGPUIndexedPrimitives(
            render_pass, buffers.index_count, previous - start + 1, 0, 0, start
        )

    def _caster(
        self,
        item: _WorldPlacement,
        skin_blocks: dict[tuple[int, float], c.Array[c.c_float]],
    ) -> Caster:
        obj = item.obj
        cutoff = obj.material.alpha_cutoff
        if not item.palette and cutoff is None:
            if item.packed_world is None:
                item.packed_world = (c.c_float * 16)(*item.world)
            return item.buffers, item.texture, item.packed_world
        alpha = 0.5 if cutoff is None else cutoff
        key = id(item.palette), alpha
        block = skin_blocks.get(key) if item.palette else None
        if block is None:
            values = (
                *item.world,
                alpha,
                0,
                0,
                0,
                *(v for joint in item.palette for v in joint),
            )
            block = (c.c_float * len(values))(*values)
            if item.palette:
                skin_blocks[key] = block
        buffers = self._surface_buffers(
            item.buffers, obj.mesh, self.meshes[id(obj.mesh)].owner, bool(item.palette)
        )
        return buffers, item.texture, block

    def _prepare_shadow(self, shadow: ShadowMap, projection: Matrix) -> None:
        placements = self._world_placements()
        # Performance holds the most recent shadow for one rendered frame. A new
        # scene or snapped light projection always needs an immediate fresh map.
        if (
            not self.cinematic
            and self.caster_projection == projection
            and self.moving_shadow is not None
            and self.poses.tick - self.shadow_frame < 2
        ):
            self.poses.frusta = self.poses.frusta[:1]
            return
        self.shadow_frame = self.poses.tick
        planes = visibility.frustum(projection)
        if self.caster_projection != projection:
            self.static_casters.clear()
            self.moving_casters.clear()
            self.moving_shadow = None
            for item in placements:
                if item.obj.material.blend or not item.obj.material.casts_shadow:
                    continue
                if item.obj.transform is not None:
                    self.moving_casters.append(item)
                else:
                    item.update_pose(self._display_matrix)
                    if visibility.visible(item.bounds, planes):
                        self.static_casters.append(self._caster(item, {}))
            self.caster_projection = projection

        moving = []
        for item in self.moving_casters:
            if item.obj.transform is not None and item.obj.transform.world_visible:
                item.update_pose(self._display_matrix)
                if visibility.visible(item.bounds, planes):
                    moving.append(item)
        state = [(id(item), item.world, item.palette) for item in moving]
        if state != self.moving_shadow:
            skin_blocks: dict[tuple[int, float], c.Array[c.c_float]] = {}
            shadow.render(
                projection,
                [
                    *self.static_casters,
                    *(self._caster(item, skin_blocks) for item in moving),
                ],
            )
            self.moving_shadow = state

    def depth_target(self, width: int, height: int) -> t.DepthStencilTargetInfo:
        self.poses.begin()
        settings = self.light.shadows
        if settings is not None:
            p = self.focus()
            center = Position(
                x=round(p.x / 2) * 2, y=round(p.y / 2) * 2 + 2, z=round(p.z / 2) * 2
            )
            if center != self.shadow_center:
                self.shadow_center = center
                self._stock_light_projection = replace(
                    settings, center=center
                ).projection(self.light.direction)
        camera_view = _view_projection(
            width / height, self.poses.matrix(self.camera), self.camera.projection
        )
        self.poses.frusta = (visibility.frustum(camera_view),)
        if self._stock_light_projection is not None:
            self.poses.frusta += (visibility.frustum(self._stock_light_projection),)
        return super().depth_target(width, height)

    def _draw_world_meshes(
        self, command: h.CommandBuffer, render_pass: h.RenderPass, aspect: float
    ) -> None:
        eye = self.camera.position
        film = (c.c_float * 4)(eye.x, eye.y, eye.z, float(self.cinematic))
        self.api.SDL_PushGPUFragmentUniformData(command, 1, film, c.sizeof(film))
        super()._draw_world_meshes(command, render_pass, aspect)
        width, height = self.size or (1920, 1080)
        view = _view_projection(aspect, self.camera.matrix(), self.camera.projection)
        pixels = height / 1080 * (1.25 if self.cinematic else 0.95)
        ink = (c.c_float * 24)(
            *view,
            2 * pixels / width,
            2 * pixels / height,
            width,
            height,
            eye.x,
            eye.y,
            eye.z,
            1.0,
        )
        planes = visibility.frustum(view)
        self.api.SDL_BindGPUGraphicsPipeline(render_pass, self.ink)
        self.api.SDL_PushGPUVertexUniformData(command, 1, ink, c.sizeof(ink))
        previous_palette: tuple[Matrix, ...] | None = None
        previous_tint = None
        for item in self.skin_draws:
            obj = item.obj
            if (
                not item.palette
                or obj.material.blend
                or (obj.transform and not obj.transform.world_visible)
            ):
                continue
            if not visibility.visible(item.bounds, planes):
                continue
            buffers = self._surface_buffers(
                item.buffers, obj.mesh, self.meshes[id(obj.mesh)].owner, True
            )
            if item.palette is not previous_palette or obj.tint != previous_tint:
                data = (
                    *compose(view, item.world),
                    *item.world,
                    *(0.0,) * 16,
                    *obj.tint,
                    0.0,
                    *_normal_columns(item.world),
                    *(0.0,) * 8,
                    *(v for pose in item.palette for v in pose),
                )
                block = (c.c_float * len(data))(*data)
                self.api.SDL_PushGPUVertexUniformData(
                    command, 0, block, c.sizeof(block)
                )
                previous_palette, previous_tint = item.palette, obj.tint
            self.api.SDL_BindGPUVertexBuffers(render_pass, 0, buffers.vertices, 1)
            self.api.SDL_BindGPUIndexBuffer(render_pass, buffers.indices, 0)
            self.api.SDL_DrawGPUIndexedPrimitives(
                render_pass, buffers.index_count, 1, 0, 0, 0
            )


def run_mission(
    level: SceneFile,
    controls: Controls,
    audio: engine.Audio | None,
    light: engine.DirectionalLight,
    focus: Callable[[], Position],
    *,
    cinematic: bool,
    fullscreen: bool,
    on_frame: Callable[[float], None] | None = None,
) -> None:
    manager = SceneManager(level)
    if audio is not None:
        audio._camera = level.camera
    create = partial(
        ShrineRenderer,
        level=level,
        manager=manager,
        light=light,
        focus=focus,
        cinematic=cinematic,
    )
    _run_window(
        "Stormbell | The Silent Summit",
        create,
        controls,
        None,
        fixed_step=engine.FixedStep(hz=60),
        audio=audio,
        assets=level.assets,
        manager=manager,
        on_frame=on_frame,
        window_size=(1920, 1080),
        fullscreen=fullscreen,
    )
