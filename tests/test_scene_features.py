from contextlib import ExitStack
from dataclasses import replace
from struct import unpack_from
from unittest import TestCase
from unittest.mock import Mock, patch

import engine
from engine import _gpu_types as t, _handles as h, _mesh, sdl
from engine._runtime import _FixedClock
from engine.assets import AssetDirectory, TextureData
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall
from engine.geometry import MeshData, Position, Scale, Transform
from engine.input import Keyboard, Key
from engine.raycast import Ray
from engine.scene import SceneObject, _GeometryScene, _object_uniform


class SceneFeatureTests(TestCase):
    def test_camera_attachment_under_pitch_yaw_and_roll(self) -> None:
        camera = engine.Camera(position=Position(x=5, y=2), rotation_y_degrees=127, pitch_degrees=37, roll_degrees=-20)
        local = Position(x=1, y=0.25, z=3)
        cube = SceneObject(position=local, mesh=MeshData.cube(), transform=camera, scale=Scale(x=2))
        attached = _object_uniform(1, cube, camera)
        expected = _object_uniform(1, replace(cube, transform=None), engine.Camera())
        for actual, reference in zip(attached[:16], expected[:16]):
            self.assertAlmostEqual(actual, reference, places=6)
        camera.pitch_degrees = -90
        self.assertEqual(camera.forward(), Position(y=-1))
        camera.pitch_degrees = 90
        self.assertEqual(camera.forward(), Position(y=1))

    def test_one_shot_survives_zero_steps_and_is_delivered_only_once(self) -> None:
        keys = Keyboard()
        ticks: list[tuple[float, bool, bool]] = []
        def tick(dt: float) -> None:
            ticks.append((dt, keys.pressed(Key.E), keys.held(Key.E)))
        clock = _FixedClock(engine.FixedStep(hz=8), tick, keys)
        keys._press(Key.E)
        clock.advance(1/16)
        self.assertEqual(ticks, [])
        clock.advance(5/16)
        self.assertEqual(ticks, [(1/8, True, True), (1/8, False, True), (1/8, False, True)])

    def test_native_ray_and_sweep_return_nearest_live_collider(self) -> None:
        unit = Bounds(width=1, height=1, depth=1)
        stop = Wall(center=Position(x=2), bounds=Bounds(width=0.02, height=2, depth=2))
        pose = Transform(position=Position(x=6), pitch_degrees=25, roll_degrees=45, scale=Scale(x=2))
        moving = BoxCollider(bounds=unit, transform=pose)
        world = CollisionWorld([stop], colliders=[moving])
        ray = Ray(origin=Position(), direction=Position(x=1))
        contact = world.sweep(unit, at=Position(), displacement=Position(x=100))
        assert contact is not None
        self.assertIs(contact.collider, stop)
        self.assertAlmostEqual(contact.distance, 1.49)
        self.assertEqual(contact.normal, Position(x=-1))
        self.assertIsNone(world.sweep(unit, at=contact.position, displacement=Position(x=-1)))
        hit = world.raycast(ray)
        assert hit is not None
        self.assertIs(hit.collider, stop)
        self.assertAlmostEqual(hit.distance, 1.99)
        self.assertIsNone(world.raycast(ray, max_distance=1))
        pose.position = Position(x=1.25)
        closer = world.raycast(ray)
        assert closer is not None
        self.assertIs(closer.collider, moving)
        self.assertLess(closer.distance, 1.25)
        self.assertAlmostEqual(moving.distance_to(closer.position), 0)
        overlap = world.sweep(unit, at=pose.position, displacement=Position())
        assert overlap is not None
        self.assertEqual(overlap.distance, 0)

    def test_shared_gpu_buffers_and_texture_survive_until_last_user(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_CreateGPUSampler.return_value = h.Sampler(1)
        api.SDL_CreateGPUTexture.return_value = h.Texture(2)
        image = TextureData(width=1, height=1, rgba=bytes([255]*4))
        first = SceneObject(position=Position(), mesh=MeshData.cube(), texture=image)
        second = replace(first, position=Position(x=1))
        active = engine.Scene([first, second])
        manager = engine.SceneManager(active)

        def upload_buffer(api: sdl.SDL, device: h.Device, usage: int, data: bytes, owner: ExitStack) -> t.BufferBinding:
            buffer = h.Buffer(usage)
            owner.callback(api.SDL_ReleaseGPUBuffer, device, buffer)
            return t.BufferBinding(buffer=buffer)

        def upload_texture(api: sdl.SDL, device: h.Device, pixels: TextureData, owner: ExitStack) -> h.Texture:
            texture = h.Texture(3)
            owner.callback(api.SDL_ReleaseGPUTexture, device, texture)
            return texture

        with ExitStack() as resources:
            resources.enter_context(patch.object(_mesh, "create_pipeline", return_value=h.Pipeline(1)))
            uploads = resources.enter_context(patch.object(_mesh, "upload_buffer", side_effect=upload_buffer))
            images = resources.enter_context(patch.object(_mesh, "upload_texture", side_effect=upload_texture))
            renderer = _GeometryScene(api, h.Device(1), h.Window(1), resources, objects=(), camera=engine.Camera(),
                                      assets=AssetDirectory("."), manager=manager)
            renderer.depth_target(960, 540)
            active.remove(first)
            renderer.depth_target(960, 540)
            self.assertEqual(len(renderer.draws), 1)
            self.assertEqual(uploads.call_count, 2)
            self.assertEqual(images.call_count, 1)
            api.SDL_ReleaseGPUBuffer.assert_not_called()
            api.SDL_ReleaseGPUTexture.assert_not_called()
            manager.switch_to(engine.Scene())
            renderer.depth_target(960, 540)
            self.assertEqual(len(renderer.draws), 0)
            self.assertEqual(api.SDL_ReleaseGPUBuffer.call_count, 2)
            api.SDL_ReleaseGPUTexture.assert_called_once()
            manager.switch_to(active)
            renderer.depth_target(960, 540)
            self.assertEqual(uploads.call_count, 4)
            self.assertEqual(images.call_count, 2)
        self.assertEqual(api.SDL_ReleaseGPUBuffer.call_count, 4)

    def test_generated_normals_and_pixel_anchoring(self) -> None:
        panel = MeshData.panel(width=2, height=1)
        packed = panel.vertex_bytes()
        for i in range(4):
            self.assertEqual(unpack_from("<3f", packed, i * 44 + 32), (0, 0, -1))
        label = engine.Text("EDGE", anchor=engine.Anchor.BOTTOM_RIGHT, pixel_scale=2, inset_x=12, inset_y=8)
        for width, height in ((960, 540), (700, 460)):
            x, y, w, h = label.rectangle(width, height)
            self.assertEqual((w, h), (64, 16))
            self.assertEqual((width - x - w, height - y - h), (12, 8))

    def test_audio_submission_failure_releases_new_stream_and_keeps_old_playback(self) -> None:
        audio = engine.Audio()
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        first, second = h.AudioStream(10), h.AudioStream(11)
        api.SDL_OpenAudioDevice.return_value = 5
        api.SDL_CreateAudioStream.side_effect = [first, second]
        with patch.object(sdl, "load", return_value=api):
            audio._open(AssetDirectory("."))
            audio.play("first.wav")
            api.SDL_PutAudioStreamData.side_effect = RuntimeError("upload failed")
            with self.assertRaisesRegex(RuntimeError, "upload failed"):
                audio.play("second.wav")
            api.SDL_DestroyAudioStream.assert_called_once_with(second)
            self.assertEqual(api.SDL_free.call_count, 2)
            audio._close()
            audio.stop()
            self.assertEqual(api.SDL_DestroyAudioStream.call_count, 2)
            api.SDL_DestroyAudioStream.assert_called_with(first)
            api.SDL_BindAudioStream.assert_called_once_with(5, first)
            api.SDL_CloseAudioDevice.assert_called_once_with(5)
