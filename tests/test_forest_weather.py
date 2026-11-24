from contextlib import ExitStack, nullcontext
from math import floor
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from engine import _gpu_types as t
from engine import _handles as h
from engine import _mesh as mesh
from engine._visibility import frustum
from engine.assets import AssetDirectory, TextureData
from engine.example.forest.layout import SUN_DIRECTION
from engine.example.forest.renderer import (
    _alpine_in_view,
    _ForestRenderer,
    _sun_projection,
)
from engine.example.forest.stream_buffers import StreamBuffers
from engine.example.forest.stream_mesh import PreparedMesh
from engine.example.forest.weather import ForestMaterial, ForestWeather
from engine.geometry import WHITE, MeshData, Position, Vertex
from engine.scene import (
    Camera,
    DirectionalLight,
    Scene,
    SceneManager,
    SceneObject,
    _UploadedMesh,
    _view_projection,
)
from engine.ui import Text


class WildernessWeatherTests(TestCase):
    def test_alpine_divide_uses_its_own_far_range_and_normal_side_planes(self) -> None:
        camera = Camera()
        planes = frustum(_view_projection(16 / 9, camera.matrix(), camera.projection))
        box = (-800.0, 0.0, 4900.0, 800.0, 1700.0, 6200.0)
        self.assertTrue(_alpine_in_view(box, planes, 0.0, 0.0))
        self.assertFalse(_alpine_in_view(box, planes, 0.0, 5000.0))
        self.assertFalse(_alpine_in_view(box, planes, 0.0, -16000.0))
        self.assertFalse(
            _alpine_in_view(
                (6000.0, 0.0, 0.0, 7000.0, 1500.0, 2000.0), planes, 0.0, 0.0
            )
        )

    def test_hud_and_distant_chunk_updates_keep_the_existing_local_shadow(self) -> None:
        api = Mock()
        api.SDL_CreateGPUSampler.return_value = h.Sampler(1)
        api.SDL_CreateGPUTexture.return_value = h.Texture(2)
        square = MeshData.cube()
        mat = ForestMaterial(kind="solid", casts=True)
        tree = SceneObject(mesh=square, position=Position(z=4), material=mat)
        far = SceneObject(mesh=square, position=Position(x=1200), material=mat)
        scene, camera = Scene([tree]), Camera()
        pixel = TextureData(width=1, height=1, rgba=bytes([255]) * 4)
        buffers = _UploadedMesh(t.BufferBinding(), t.BufferBinding(), 36)
        module = "engine.example.forest.renderer"
        with ExitStack() as stack:
            stack.enter_context(
                patch.object(mesh, "create_pipeline", return_value=h.Pipeline(3))
            )
            stack.enter_context(
                patch.object(mesh, "upload_texture", return_value=h.Texture(4))
            )
            stack.enter_context(
                patch(module + "._pipeline", return_value=h.Pipeline(5))
            )
            stack.enter_context(patch(module + ".load_png", return_value=pixel))
            stack.enter_context(patch(module + ".trail_detail", return_value=pixel))
            stack.enter_context(
                patch(
                    module + "._upload_mipped", return_value=t.TextureSamplerBinding()
                )
            )
            stack.enter_context(patch(module + "._rain_streaks", return_value=square))
            stack.enter_context(
                patch.object(_ForestRenderer, "_upload_mesh", return_value=buffers)
            )
            stack.enter_context(
                patch("engine.scene._GeometryScene._upload_mesh", return_value=buffers)
            )
            renderer = _ForestRenderer(
                api,
                h.Device(1),
                h.Window(1),
                stack,
                manager=SceneManager(scene),
                camera=camera,
                assets=AssetDirectory(Path.cwd()),
                light=DirectionalLight(),
                canopy=[],
                ground=[],
                casters=[],
                weather=ForestWeather(0),
            )
            renderer.depth_target(1920, 1080)
            self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 1)
            world = renderer._world
            scene.replace([tree, Text("Station")])
            renderer.depth_target(1920, 1080)
            self.assertIs(renderer._world, world)
            scene.replace([tree, far])
            renderer.depth_target(1920, 1080)
            self.assertFalse(renderer._shadow_dirty)
            self.assertEqual([d.obj for d in renderer._local_casters], [tree])
            self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 1)
            lake = SceneObject(
                mesh=square,
                position=Position(z=6),
                material=ForestMaterial(kind="water"),
            )
            scene.replace([tree, lake])
            renderer.depth_target(1920, 1080)
            self.assertEqual(renderer._frame[73], 1.0)
            self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 2)
            renderer.depth_target(1920, 1080)
            renderer.draw(h.CommandBuffer(1), h.RenderPass(2), 16 / 9)
            self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 2)
            self.assertIn(
                4,
                [
                    call.args[1]
                    for call in api.SDL_BindGPUFragmentSamplers.call_args_list
                ],
            )

    def test_valley_fog_stays_down_as_the_camera_climbs(self) -> None:
        weather = ForestWeather(5, "mist")
        weather.update(0.0, 0.0, 0.0, 7.0, valley_height=4.0)
        weather.update(60.0, 20.0, 70.0, 82.0, valley_height=4.0)
        self.assertEqual(weather.mist_height, 7.0)

    def test_seed_and_time_give_the_same_front_across_render_origins(self) -> None:
        a = ForestWeather(9317)
        b = ForestWeather(9317)
        b.origin = (1536.0, -768.0)
        samples = []
        for _ in range(180):
            for w in (a, b):
                w.update(1.0, 1499.0, -706.0, 32.0, water_proximity=0.8)
            samples.append(a.rain)
            self.assertEqual((a.cloud, a.rain, a.mist), (b.cloud, b.rain, b.mist))
        self.assertGreater(max(samples) - min(samples), 0.45)
        a.preset = "rain"
        a.update(60.0, 1499.0, -706.0, 32.0)
        self.assertGreater(a.wetness, 0.8)
        a.preset = "clear"
        a.update(1.0, 1499.0, -706.0, 32.0)
        self.assertEqual(a.rain, 0)
        self.assertGreater(a.wetness, 0.7)

    def test_absolute_shadow_texels_survive_a_floating_origin_change(self) -> None:
        site = Position(x=628.4, y=11.7, z=-126.1)
        anchor = Position(
            x=floor((site.x + 24) / 48) * 48.0,
            y=28.0,
            z=floor((site.z + 24) / 48) * 48.0,
        )
        light = SUN_DIRECTION.scaled(1 / SUN_DIRECTION.length())
        results = []
        for ox, oz in ((0.0, 0.0), (672.0, -144.0)):
            m = _sun_projection(light, anchor, origin=(ox, oz))
            results.append(
                tuple(
                    m[i] * (site.x - ox)
                    + m[i + 4] * site.y
                    + m[i + 8] * (site.z - oz)
                    + m[i + 12]
                    for i in range(3)
                )
            )
        for a, b in zip(*results, strict=True):
            self.assertAlmostEqual(a, b, places=11)

    def test_worker_geometry_uses_native_vertex_bytes_and_bounds(self) -> None:
        for normal in (None, Position(x=1, y=3)):
            mesh = MeshData(
                [
                    Vertex(x=x, y=y, z=0.0, color=WHITE, normal=normal)
                    for x, y in ((0.0, 0.0), (1.0, 1.0), (2.0, 0.0))
                ],
                [0, 1, 2],
            )
            packed = PreparedMesh.from_mesh(mesh)
            self.assertEqual(packed.vertex_bytes(), mesh.vertex_bytes())
            self.assertEqual(packed.bounds, (0.0, 0.0, 0.0, 2.0, 1.0, 0.0))
            self.assertEqual(len(packed.packed_indices), 6)
            lazy = PreparedMesh.from_packed(
                packed.vertex_bytes(), packed.indices, packed.bounds
            )
            self.assertEqual(lazy.vertices[-1].x, 2.0)
            self.assertEqual(lazy.vertices[::-1], list(reversed(lazy.vertices)))
            self.assertEqual(
                MeshData(list(lazy.vertices), lazy.indices).vertex_bytes(),
                lazy.vertex_bytes(),
            )
            with self.assertRaises(IndexError):
                _ = lazy.vertices[len(lazy.vertices)]

    def test_arriving_chunks_share_a_submission_and_unload_individually(self) -> None:
        renderer = _ForestRenderer.__new__(_ForestRenderer)
        api = Mock()
        api.SDL_CreateGPUBuffer.side_effect = [h.Buffer(n) for n in range(1, 5)]
        renderer.api, renderer.device = api, h.Device(1)
        renderer._stream_buffers = StreamBuffers(api, renderer.device)
        renderer.meshes, renderer._prepared_uploads = {}, {}
        one = PreparedMesh.from_mesh(MeshData.cube())
        two = PreparedMesh.from_mesh(MeshData.panel(width=2, height=2))
        a = SceneObject(mesh=one, position=Position())
        b = SceneObject(mesh=two, position=Position())
        with (
            ExitStack() as resident,
            patch.object(
                mesh,
                "_staged_copy",
                return_value=nullcontext((h.CopyPass(1), h.TransferBuffer(1))),
            ) as upload,
        ):
            with ExitStack() as staging:
                renderer._stage_chunks([a, b, a], staging)
                first = renderer._upload_mesh(one, resident)
                second = renderer._prepared_uploads[id(two)].value
                self.assertEqual(
                    first.vertices.buffer.value, second.vertices.buffer.value
                )
                self.assertEqual(second.vertices.offset, len(one.vertex_bytes()))
                self.assertEqual(second.indices.offset, len(one.packed_indices))
            upload.assert_called_once()
            self.assertEqual(api.SDL_UploadToGPUBuffer.call_count, 2)
            self.assertFalse(renderer._stream_buffers._available_bytes)
            resident.close()
            self.assertGreater(renderer._stream_buffers._available_bytes, 0)
            renderer._prepared_uploads.clear()
            with ExitStack() as staging:
                renderer._stage_chunks([b], staging)
                self.assertEqual(api.SDL_CreateGPUBuffer.call_count, 2)
                self.assertTrue(api.SDL_UploadToGPUBuffer.call_args.args[3])
        renderer._stream_buffers.close()
        self.assertEqual(api.SDL_ReleaseGPUBuffer.call_count, 2)
