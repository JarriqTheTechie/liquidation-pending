from contextlib import ExitStack
from ctypes import c_uint32
from unittest import TestCase
from unittest.mock import Mock, patch

from engine import _gpu_types as t, _handles as h, sdl
from engine._interpolation import _RenderPoses
from engine.geometry import Position, Scale, Transform, _transform_point
from tests.verify_platform_physics import replay, verify


class RenderInterpolationTests(TestCase):
    def test_runtime_draws_platform_between_ticks_with_identical_crate_and_passenger_physics(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_GetGPUDeviceDriver.return_value = b"test"
        api.SDL_GetWindowFlags.return_value = 0
        api.SDL_PollEvent.return_value = False
        api.SDL_CreateGPUSampler.return_value = h.Sampler(1)
        api.SDL_CreateGPUTexture.return_value = h.Texture(2)

        def acquire(command: h.CommandBuffer, window: h.Window, image: h.Texture,
                    width: c_uint32, height: c_uint32) -> bool:
            image.value = 1
            width.value, height.value = 320, 180
            return True

        api.SDL_WaitAndAcquireGPUSwapchainTexture.side_effect = acquire
        with ExitStack() as stack:
            stack.enter_context(patch.object(sdl, "load", return_value=api))
            stack.enter_context(patch("engine.scene.mesh.upload_texture", return_value=h.Texture(1)))
            stack.enter_context(patch("engine.scene.mesh.create_pipeline", return_value=h.Pipeline(1)))
            stack.enter_context(patch("engine.scene.mesh.upload_buffer", return_value=t.BufferBinding()))
            expected = replay(None)
            for fps, enabled in ((30, False), (120, False), (120, True)):
                with self.subTest(fps=fps, interpolate=enabled):
                    verify(expected, replay(fps, enabled), intermediate=enabled)

    def test_hierarchy_shortest_rotation_scale_and_camera_teleport(self) -> None:
        history = _RenderPoses()
        mount = Transform(rotation_y_degrees=350)
        camera = Transform(position=Position(z=2))
        camera.reparent(mount)
        history.sources = lambda: [camera]
        history.capture()
        mount.rotation_y_degrees = 10
        mount.position = Position(x=2)
        mount.scale = Scale(z=2)
        history.blend(.5)
        display = _transform_point(history.matrix(camera), Position())
        self.assertAlmostEqual(display.x, 1.)
        self.assertAlmostEqual(display.z, 3.)
        self.assertNotEqual(camera.to_world(Position()), display)
        mount.teleport(Position(x=20))
        history.blend(0.)
        self.assertEqual(history.matrix(camera), camera.matrix())
