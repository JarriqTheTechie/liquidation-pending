"""Render the painted world to a native-sized image, resolve its edges, then draw type."""

import ctypes as c
from array import array
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack
from dataclasses import replace
from functools import partial
from itertools import chain, groupby
from math import radians, tan
from pathlib import Path

import engine
from engine import _gpu_types as t
from engine import _handles as h
from engine import _mesh as mesh
from engine import sdl
from engine._interpolation import _RenderPoses
from engine._runtime import _run_window
from engine.example.stormbell.render_poses import FramePoses, affine
from engine.example.stormbell.renderer import FORMATS, Caster, Instance, ShrineRenderer
from engine.geometry import Matrix, Position, Transform
from engine.input import Controls
from engine.lighting import PointLight
from engine.scene import (
    Material,
    Model,
    SceneFile,
    SceneManager,
    _GeometryScene,
    _WorldPlacement,
)
from engine.shadows import ShadowMap

from . import market

SHADERS = Path(__file__).with_name("shaders")


class QuaySamples(_RenderPoses):
    """Interpolate normally, composing each joint with the affine palette math used for its skin."""

    def matrix(self, node: Transform) -> Matrix:
        if type(node).matrix is not Transform.matrix:
            return node.matrix()
        key = id(node)
        result = self._world.get(key)
        if result is None:
            local = self._local(node)
            result = (
                local
                if node.parent is None
                else affine(self.matrix(node.parent), local)
            )
            self._world[key] = result
        return result


class AnimatedPoses(FramePoses):
    def __init__(self, samples: _RenderPoses) -> None:
        super().__init__()
        self.samples = samples

    def matrix(self, node: Transform) -> Matrix:
        return self.samples.matrix(node)


def make_pipeline(
    api: sdl.SDL, device: h.Device, window: h.Window, program: str
) -> h.Pipeline:
    ext, fmt = FORMATS[api.SDL_GetGPUDeviceDriver(device).decode()]
    stages, samplers, uniforms = {
        "screen": (("fullscreen", "finish"), 3, 1),
        "cast": (("vertex_main", "painted"), 4, 2),
        "cutout": (("cutout_vertex", "painted"), 4, 2),
        "town": (("town_vertex", "painted"), 4, 2),
        "instance": (("instance_vertex", "painted"), 4, 2),
        "wind_shadow": (("wind_shadow", "pigment_depth"), 1, 0),
    }[program]
    screen = program == "screen"
    info = t.GraphicsPipelineCreateInfo()
    with ExitStack() as cleanup:
        for i, entry in enumerate(stages):
            code = c.create_string_buffer((SHADERS / f"{entry}.{ext}").read_bytes())
            shader = api.SDL_CreateGPUShader(
                device,
                t.ShaderCreateInfo(
                    code_size=len(code) - 1,
                    code=c.addressof(code),
                    format=fmt,
                    stage=i,
                    entrypoint=entry.encode(),
                    num_samplers=samplers if i else 0,
                    num_uniform_buffers=uniforms
                    if i
                    else 0
                    if screen
                    else 3
                    if program in ("town", "instance")
                    else 2
                    if program == "wind_shadow"
                    else 1,
                ),
            )
            cleanup.callback(api.SDL_ReleaseGPUShader, device, shader)
            if i:
                info.fragment_shader = shader
            else:
                info.vertex_shader = shader
        if not screen:
            skin = program == "cast"
            extended = skin or program in ("cutout", "wind_shadow")
            instanced = program == "instance"
            layouts = (t.VertexBufferDescription * (1 + int(instanced)))(
                t.VertexBufferDescription(
                    slot=0, pitch=80 if skin else 48 if extended else 44
                ),
                *(
                    (t.VertexBufferDescription(slot=1, pitch=80, input_rate=1),)
                    if instanced
                    else ()
                ),
            )
            fields = (
                ((11, 0), (11, 12), (10, 24), (11, 32))
                + (((9, 44),) if extended else ())
                + (((12, 48), (12, 64)) if skin else ())
            )
            attributes = [
                t.VertexAttribute(location=i, format=k, offset=o)
                for i, (k, o) in enumerate(fields)
            ]
            if instanced:
                attributes.extend(
                    t.VertexAttribute(
                        location=4 + i, buffer_slot=1, format=12, offset=16 * i
                    )
                    for i in range(5)
                )
            attrs = (t.VertexAttribute * len(attributes))(*attributes)
            info.vertex_input_state = t.VertexInputState(
                layouts, len(layouts), attrs, len(attrs)
            )
        info.rasterizer_state.enable_depth_clip = True
        info.depth_stencil_state = t.DepthStencilState(
            compare_op=2, enable_depth_test=not screen, enable_depth_write=not screen
        )
        target = t.ColorTargetDescription(
            format=mesh.RGBA8_UNORM
            if program == "wind_shadow"
            else api.SDL_GetGPUSwapchainTextureFormat(device, window)
        )
        info.target_info = t.GraphicsPipelineTargetInfo(
            c.pointer(target), 1, mesh.D16_UNORM, True
        )
        return api.SDL_CreateGPUGraphicsPipeline(device, info)


class QuayRenderer(ShrineRenderer):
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
        samples: _RenderPoses,
        watercolor: bool | Callable[[], bool] = True,
        wind_clock: Callable[[], float] = float,
    ) -> None:
        super().__init__(
            api,
            device,
            window,
            resources,
            level=level,
            manager=manager,
            light=light,
            cinematic=cinematic,
            focus=focus,
        )
        self.poses = AnimatedPoses(samples)
        self.watercolor = watercolor
        self.wind_clock = wind_clock
        self.wind_time = 0.0
        self.shadow_time = -1.0
        self.wind_casters: dict[int, c.Array[c.c_float]] = {}
        self.wind_meshes = {
            id(draw.mesh): kind
            for kind, names in (
                (1, ("awning_fruit", "awning_dye", "awning_fish", "awning_tea")),
                (2, ("suncloth",)),
                (3, ("standard_fruit", "standard_dye")),
            )
            for name in names
            for draw in market._kit()._model(f"models/market/{name}.glb").draws
        }
        if self._sun_map:
            caster = make_pipeline(api, device, window, "wind_shadow")
            resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, caster)
            self._sun_map._masked[False] = caster
        self.unlit = self.pipeline
        samples.sources = self._active_transforms
        self._display_matrix = self.poses.matrix
        for kind in ("cast", "cutout", "town", "instance"):
            program = make_pipeline(api, device, window, kind)
            resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, program)
            if kind in ("cast", "cutout"):
                self._surface_pipelines[kind == "cast", False] = program
            elif kind == "town":
                self.town = self._receiver = program
            else:
                self._instance_pipeline = program
        self.resolve = make_pipeline(api, device, window, "screen")
        resources.callback(api.SDL_ReleaseGPUGraphicsPipeline, device, self.resolve)
        self.triangle = mesh.upload_buffer(
            api, device, mesh.BUFFER_INDEX, array("H", [0, 1, 2]).tobytes(), resources
        )
        self.linear = api.SDL_CreateGPUSampler(
            device,
            t.SamplerCreateInfo(
                min_filter=1, mag_filter=1, address_mode_u=2, address_mode_v=2
            ),
        )
        resources.callback(api.SDL_ReleaseGPUSampler, device, self.linear)
        self.depth_sampler = api.SDL_CreateGPUSampler(
            device, t.SamplerCreateInfo(address_mode_u=2, address_mode_v=2)
        )
        resources.callback(api.SDL_ReleaseGPUSampler, device, self.depth_sampler)
        detail = api.SDL_CreateGPUSampler(
            device,
            t.SamplerCreateInfo(
                min_filter=1,
                mag_filter=1,
                mipmap_mode=1,
                max_lod=16,
                enable_anisotropy=True,
                max_anisotropy=8,
            ),
        )
        resources.callback(api.SDL_ReleaseGPUSampler, device, detail)
        self.paper = t.TextureSamplerBinding(
            texture=mesh.upload_texture(
                api,
                device,
                level.assets.texture("materials/watercolor_paper.png"),
                resources,
            ),
            sampler=detail,
        )
        self.stone_textures = (t.TextureSamplerBinding * 2)(
            *(
                t.TextureSamplerBinding(
                    texture=mesh.upload_texture(
                        api,
                        device,
                        level.assets.texture("materials/" + name + ".png"),
                        resources,
                    ),
                    sampler=detail,
                )
                for name in ("limestone", "limestone_relief")
            )
        )
        self.targets = resources.enter_context(ExitStack())
        self.color_size = (0, 0)
        self.binding = t.TextureSamplerBinding()
        self.role: dict[int, int] = {
            id(draw.mesh): role
            for name, role in (("paving", 7), ("canal", 8))
            for draw in market._kit()._model(f"models/market/{name}.glb").draws
        }
        for obj in level.scene.objects:
            if isinstance(obj, Model) and str(obj.path).startswith("models/cast/"):
                model = level.assets._model(obj.path)
                for draw in model.draws:
                    name = (model.layout[draw.node].name or "").lower()
                    self.role[id(draw.mesh)] = next(
                        (
                            i
                            for label, i in (
                                ("skin", 1),
                                ("face", 1),
                                ("hair", 2),
                                ("metal", 3),
                                ("blade", 3),
                                ("brocade", 4),
                            )
                            if label in name
                        ),
                        0,
                    )
        self.world_command = h.CommandBuffer()
        self._history_source: object = None
        self._history_roots: tuple[Transform, ...] = ()
        self._history_rigs: list[tuple[list[Transform], tuple[Transform, ...]]] = []

    def _active_transforms(self) -> Iterator[Transform]:
        if self._history_source is not self.draws:
            # Each costume part references the full skeleton. Capture each skeleton once per tick.
            roots: dict[int, Transform] = {}
            rigs: dict[
                tuple[int, ...], tuple[list[Transform], tuple[Transform, ...]]
            ] = {}
            for obj, _, _ in self.draws[: self._world_count]:
                if obj.transform is None:
                    continue
                roots[id(obj.transform)] = obj.transform
                if obj._joints:
                    nodes = tuple(node for node, _ in obj._joints)
                    key = tuple(map(id, nodes))
                    owners, _ = rigs.setdefault(key, ([], nodes))
                    owners.append(obj.transform)
            self._history_roots = tuple(roots.values())
            self._history_rigs = list(rigs.values())
            self._history_source = self.draws
        yield self.camera
        active = set()
        for root in self._history_roots:
            if root.world_visible:
                active.add(id(root))
                yield root
        for owners, nodes in self._history_rigs:
            if any(id(root) in active for root in owners):
                yield from nodes

    @staticmethod
    def _paint_group(row: Instance) -> int | tuple[int, int, Material]:
        item, _, base = row
        mat = item.obj.material
        # Only immobile opaque placements with the same material may index the resident transform buffer.
        if (
            item.obj.transform is not None
            or item.palette
            or mat.blend
            or mat.alpha_cutoff is not None
            or item.buffers is not base
            or not mat.lit
        ):
            return id(item)
        return id(item.buffers), id(item.texture), mat

    def _visible_groups(
        self, view: Matrix, local_lights: Sequence[PointLight]
    ) -> Iterator[list[Instance]]:
        last_paint = None
        last_wind = -1
        eye = self._display_matrix(self.camera)[12:15]
        shadow = self.light.shadows
        texel = 1 / shadow.resolution if shadow else 0.0
        rows = chain.from_iterable(super()._visible_groups(view, local_lights))
        for _, members in groupby(rows, self._paint_group):
            group = list(members)
            placement, _, _ = group[0]
            obj = placement.obj
            self.pipeline = self.town if obj.material.lit else self.unlit
            if obj.material.lit:
                wind = self.wind_meshes.get(id(obj.mesh), 0)
                if (
                    wind != last_wind
                    and not placement.palette
                    and obj.material.alpha_cutoff is None
                ):
                    wind_data = (c.c_float * 4)(wind, self.wind_time, 0, 0)
                    self.api.SDL_PushGPUVertexUniformData(
                        self.world_command, 2, wind_data, c.sizeof(wind_data)
                    )
                    last_wind = wind
                role = self.role.get(
                    id(obj.mesh), 6 if obj.material.alpha_cutoff is not None else 5
                )
                receive = bool(obj.material.receives_shadow and shadow)
                if (role, receive) != last_paint:
                    uniform = (c.c_float * 8)(
                        *eye, role, texel, self.cinematic, receive, 0
                    )
                    self.api.SDL_PushGPUFragmentUniformData(
                        self.world_command, 1, uniform, c.sizeof(uniform)
                    )
                    last_paint = role, receive
                if (
                    len(group) == 1
                    and not placement.palette
                    and obj.material.alpha_cutoff is None
                ):
                    if placement.packed_world is None:
                        placement.packed_world = (c.c_float * 16)(*placement.world)
                    block = placement.packed_world
                    self.api.SDL_PushGPUVertexUniformData(
                        self.world_command, 1, block, c.sizeof(block)
                    )
            yield group
        self.pipeline = self.unlit

    def _caster(
        self,
        item: _WorldPlacement,
        skin_blocks: dict[tuple[int, float], c.Array[c.c_float]],
    ) -> Caster:
        kind = self.wind_meshes.get(id(item.obj.mesh), 0)
        if not kind:
            return super()._caster(item, skin_blocks)
        # The alpha-tested layout carries the material key and common animation clock after the matrix.
        geometry = item.obj.mesh
        buffers = self._surface_buffers(
            item.buffers, geometry, self.meshes[id(geometry)].owner, False
        )
        params = (c.c_float * 20)(*item.world, 0.5, kind, self.wind_time, 0)
        self.wind_casters[id(item)] = params
        return buffers, item.texture, params

    def _prepare_shadow(self, shadow: ShadowMap, projection: Matrix) -> None:
        if self.caster_projection != projection:
            self.wind_casters.clear()
        if self.wind_time != self.shadow_time and (
            self.cinematic or self.poses.tick - self.shadow_frame >= 2
        ):
            for block in self.wind_casters.values():
                block[18] = self.wind_time
            self.moving_shadow = None
            self.shadow_time = self.wind_time
        super()._prepare_shadow(shadow, projection)

    def _draw_instances(
        self,
        command: h.CommandBuffer,
        render_pass: h.RenderPass,
        view: Matrix,
        items: list[Instance],
        slot: int,
    ) -> None:
        projection = self._stock_light_projection
        if projection is not None and self._sun_map is not None:
            self.api.SDL_BindGPUFragmentSamplers(
                render_pass, 1, self._sun_map.binding, 1
            )
            uniform = (c.c_float * 16)(*projection)
            self.api.SDL_PushGPUVertexUniformData(
                command, 1, uniform, c.sizeof(uniform)
            )
        super()._draw_instances(command, render_pass, view, items, slot)

    def depth_target(self, width: int, height: int) -> t.DepthStencilTargetInfo:
        self.wind_time = self.wind_clock()
        settings = self.light.shadows
        if settings is not None:
            p = self.focus()
            center = Position(
                x=round(p.x / 2) * 2, y=round(p.y / 2) * 2 + 2, z=round(p.z / 2) * 2
            )
            if center != self.shadow_center:
                # Keep the projected shadow grid locked to the paint when coverage follows Ren.
                projection = list(
                    replace(settings, center=center).projection(self.light.direction)
                )
                step = 2 / settings.resolution
                projection[12] = round(projection[12] / step) * step
                projection[13] = round(projection[13] / step) * step
                self._stock_light_projection = tuple(projection)
                self.shadow_center = center
        depth = super().depth_target(width, height)
        api = self.api
        if self.color_size != (width, height):
            fmt = api.SDL_GetGPUSwapchainTextureFormat(self.device, self.window)
            color = api.SDL_CreateGPUTexture(
                self.device,
                t.TextureCreateInfo(
                    format=fmt,
                    usage=3,
                    width=width,
                    height=height,
                    layer_count_or_depth=1,
                    num_levels=1,
                ),
            )
            self.targets.close()
            self.targets.callback(api.SDL_ReleaseGPUTexture, self.device, color)
            geometry_depth = api.SDL_CreateGPUTexture(
                self.device,
                t.TextureCreateInfo(
                    format=mesh.D16_UNORM,
                    usage=5,
                    width=width,
                    height=height,
                    layer_count_or_depth=1,
                    num_levels=1,
                ),
            )
            self.targets.callback(
                api.SDL_ReleaseGPUTexture, self.device, geometry_depth
            )
            self.geometry_depth = t.DepthStencilTargetInfo(
                texture=geometry_depth, clear_depth=1, load_op=1, store_op=0, cycle=True
            )
            self.depth_binding = t.TextureSamplerBinding(
                texture=geometry_depth, sampler=self.depth_sampler
            )
            self.color_size = (width, height)
            self.binding = t.TextureSamplerBinding(texture=color, sampler=self.linear)
        command = api.SDL_AcquireGPUCommandBuffer(self.device)
        self.world_command = command
        try:
            target = sdl.ColorTargetInfo(
                texture=self.binding.texture,
                clear_color=(0.52, 0.78, 0.90, 1),
                load_op=1,
                store_op=0,
                cycle=True,
            )
            render = api.SDL_BeginGPURenderPass(command, target, 1, self.geometry_depth)
            try:
                self.api.SDL_BindGPUFragmentSamplers(
                    render, 2, self.stone_textures[0], 2
                )
                if self._sun_map is not None:
                    self.api.SDL_BindGPUFragmentSamplers(
                        render, 1, self._sun_map.binding, 1
                    )
                _GeometryScene._draw_world_meshes(self, command, render, width / height)
            finally:
                api.SDL_EndGPURenderPass(render)
        except BaseException:
            api.SDL_CancelGPUCommandBuffer(command)
            raise
        api.SDL_SubmitGPUCommandBuffer(command)
        return depth

    def draw(
        self, command: h.CommandBuffer, render_pass: h.RenderPass, aspect: float
    ) -> None:
        w, hgt = self.color_size
        lens = self.camera.projection
        assert isinstance(lens, engine.Perspective)
        slope = tan(radians(lens.vertical_fov_degrees) * 0.5)
        wash = self.watercolor() if callable(self.watercolor) else self.watercolor
        pixel = (c.c_float * 8)(
            1 / w,
            1 / hgt,
            float(wash),
            hgt / 1080,
            lens.near,
            lens.far,
            slope * aspect,
            slope,
        )
        api = self.api
        api.SDL_BindGPUGraphicsPipeline(render_pass, self.resolve)
        api.SDL_BindGPUFragmentSamplers(render_pass, 0, self.binding, 1)
        api.SDL_BindGPUFragmentSamplers(render_pass, 1, self.depth_binding, 1)
        api.SDL_BindGPUFragmentSamplers(render_pass, 2, self.paper, 1)
        api.SDL_PushGPUFragmentUniformData(command, 0, pixel, c.sizeof(pixel))
        api.SDL_BindGPUIndexBuffer(render_pass, self.triangle, 0)
        api.SDL_DrawGPUIndexedPrimitives(render_pass, 3, 1, 0, 0, 0)
        self._draw_overlays(command, render_pass)


def run_window(
    level: SceneFile,
    controls: Controls,
    audio: engine.Audio | None,
    light: engine.DirectionalLight,
    focus: Callable[[], Position],
    *,
    cinematic: bool,
    size: tuple[int, int],
    fullscreen: bool,
    on_frame: Callable[[float], None] | None = None,
    watercolor: bool | Callable[[], bool] = True,
    wind_clock: Callable[[], float] = float,
) -> None:
    manager = SceneManager(level)
    samples = QuaySamples()
    if audio:
        audio._camera = level.camera
    factory = partial(
        QuayRenderer,
        level=level,
        manager=manager,
        light=light,
        cinematic=cinematic,
        focus=focus,
        samples=samples,
        watercolor=watercolor,
        wind_clock=wind_clock,
    )
    _run_window(
        "Indigo Quay",
        factory,
        controls,
        None,
        fixed_step=engine.FixedStep(hz=60, interpolate=True),
        audio=audio,
        assets=level.assets,
        manager=manager,
        on_frame=on_frame,
        window_size=size,
        fullscreen=fullscreen,
        render_poses=samples,
    )
