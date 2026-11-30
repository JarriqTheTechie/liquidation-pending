from ctypes import c_uint32
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import engine
from engine import _handles as h, sdl
from engine.assets import AssetError
from engine.geometry import MeshData, Position, Transform
from engine.input import Key, Keyboard
from engine.scene import SceneObject


class GameEntryPointTests(TestCase):
    def test_audio_backend_failure_keeps_window_running(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_GetGPUDeviceDriver.return_value = b"test"
        audio = engine.Audio()

        def initialize(flags: int) -> bool:
            if flags == sdl.INIT_AUDIO:
                raise RuntimeError("audio driver unavailable")
            return True

        def quit_event(event: sdl.Event) -> bool:
            audio.play("cue.wav")
            event.type = sdl.EVENT_QUIT
            return True

        api.SDL_Init.side_effect = initialize
        api.SDL_PollEvent.side_effect = quit_event
        with patch.object(sdl, "load", return_value=api), self.assertWarnsRegex(RuntimeWarning, "audio driver unavailable"):
            engine.run(audio=audio)
        api.SDL_DestroyWindow.assert_called_once()
        api.SDL_OpenAudioDevice.assert_not_called()
        api.SDL_CreateAudioStream.assert_not_called()
        api.SDL_Quit.assert_called_once()

    def test_requested_quit_finishes_one_frame_and_allows_a_fresh_run(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_GetGPUDeviceDriver.return_value = b"test"
        api.SDL_GetWindowFlags.return_value = 0
        api.SDL_PollEvent.side_effect = [False, False]
        updates: list[float] = []

        def acquire(command: h.CommandBuffer, window: h.Window, image: h.Texture,
                    width: c_uint32, height: c_uint32) -> bool:
            image.value = 1
            width.value, height.value = 640, 480
            return True

        def quit_after_update(seconds: float) -> None:
            updates.append(seconds)
            engine.request_quit()
            engine.request_quit()

        api.SDL_WaitAndAcquireGPUSwapchainTexture.side_effect = acquire
        with patch.object(sdl, "load", return_value=api), patch("engine._runtime.perf_counter",
                                                               side_effect=[1.0, 1.25, 2.0, 2.25]):
            engine.request_quit()  # An idle request cannot close a future run.
            engine.run(on_update=quit_after_update, fixed_step=engine.FixedStep(hz=64))
            engine.run(on_update=quit_after_update)
        self.assertEqual(updates, [1 / 64, 0.25])
        self.assertEqual(api.SDL_EndGPURenderPass.call_count, 2)
        self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 2)
        self.assertEqual(api.SDL_DestroyWindow.call_count, 2)
        self.assertEqual(api.SDL_Quit.call_count, 2)

    def test_nested_run_preserves_outer_window_and_failure_allows_relaunch(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_GetGPUDeviceDriver.return_value = b"test"

        def poll(event: sdl.Event) -> bool:
            with self.assertRaisesRegex(RuntimeError, "already running"):
                engine.run()
            api.SDL_DestroyWindow.assert_not_called()
            raise ValueError("event loop failed")

        def close(event: sdl.Event) -> bool:
            event.type = sdl.EVENT_WINDOW_CLOSE_REQUESTED
            return True

        with patch.object(sdl, "load", return_value=api):
            api.SDL_PollEvent.side_effect = poll
            with self.assertRaisesRegex(ValueError, "event loop failed"):
                engine.run()
            api.SDL_DestroyWindow.assert_called_once()
            api.SDL_PollEvent.side_effect = close
            engine.run()
        self.assertEqual(api.SDL_Init.call_count, 2)
        self.assertEqual(api.SDL_Quit.call_count, 2)

    def test_input_then_update_then_render_on_drawable_frames(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_GetGPUDeviceDriver.return_value = b"test"
        api.SDL_GetWindowFlags.return_value = 0
        keyboard = Keyboard()
        # The first frame has input but no swapchain image. The next two are drawable.
        events = iter([sdl.EVENT_KEY_DOWN, None, None, None, sdl.EVENT_QUIT])
        images = iter([False, True, True])
        order: list[str] = []
        updates: list[tuple[float, bool, bool]] = []

        def poll(event: sdl.Event) -> bool:
            kind = next(events)
            if kind is None:
                return False
            event.type = kind
            event.keyboard.scancode = Key.RIGHT
            return True

        def acquire(command: h.CommandBuffer, window: h.Window, image: h.Texture,
                    width: c_uint32, height: c_uint32) -> bool:
            image.value = 1 if next(images) else None
            width.value, height.value = 640, 480
            return True

        def update(seconds: float) -> None:
            order.append("update")
            updates.append((seconds, keyboard.pressed(Key.RIGHT), keyboard.held(Key.RIGHT)))

        def begin_pass(*args: object) -> h.RenderPass:
            order.append("render")
            return h.RenderPass(1)

        api.SDL_PollEvent.side_effect = poll
        api.SDL_WaitAndAcquireGPUSwapchainTexture.side_effect = acquire
        api.SDL_BeginGPURenderPass.side_effect = begin_pass
        with patch.object(sdl, "load", return_value=api), patch("engine._runtime.perf_counter",
                                                               side_effect=[1.0, 1.25, 1.75]):
            engine.run("Test project", controls=keyboard, on_update=update,
                       window_size=(1920, 1080), fullscreen=True)
        api.SDL_CreateWindow.assert_called_once_with(
            b"Test project", 1920, 1080, sdl.WINDOW_RESIZABLE | sdl.WINDOW_HIGH_PIXEL_DENSITY | sdl.WINDOW_FULLSCREEN
        )
        self.assertEqual(order, ["update", "render", "update", "render"])
        self.assertEqual(updates, [(0.25, True, True), (0.5, False, True)])
        self.assertFalse(keyboard.held(Key.RIGHT))
        api.SDL_CreateGPUGraphicsPipeline.assert_not_called()
        api.SDL_DestroyWindow.assert_called_once()

    def test_project_root_loads_mixed_objects_in_order_from_another_working_directory(self) -> None:
        root = Path(__file__).resolve().parents[1] / "engine/example/cargo/assets"
        left = Transform(position=Position(x=-1, z=4))
        right = Transform(position=Position(x=1, z=4))
        cube = SceneObject(mesh=MeshData.cube(), position=Position(z=3))
        with TemporaryDirectory() as unrelated, chdir(unrelated), patch("engine.scene._run_window") as window, \
                patch("engine.scene._GeometryScene") as renderer:
            engine.run(objects=[engine.Model("crate.glb", texture="crate.png", transform=left), cube,
                                engine.Model("./crate.glb", texture="./crate.png", transform=right)],
                       asset_dir=root)
            factory = window.call_args.args[1]
            factory(Mock(), h.Device(), h.Window(), Mock())
        first, middle, second = renderer.call_args.kwargs["objects"]
        self.assertIs(middle, cube)
        self.assertIs(first.mesh, second.mesh)
        self.assertIsNotNone(first.texture)
        self.assertIs(first.texture, second.texture)
        self.assertIs(first.transform, left)
        self.assertIs(second.transform, right)

    def test_missing_or_outside_asset_fails_before_window_setup(self) -> None:
        with TemporaryDirectory() as directory, patch("engine.scene._run_window") as window:
            root = Path(directory)
            for name in ("missing.glb", "../outside.glb"):
                with self.subTest(name=name), self.assertRaises(AssetError) as failure:
                    engine.run(objects=[engine.Model(name)], asset_dir=root)
                self.assertIn(Path(name).name, str(failure.exception))
                self.assertIn(str(root), str(failure.exception))
            window.assert_not_called()
