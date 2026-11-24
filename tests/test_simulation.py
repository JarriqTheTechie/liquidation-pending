from collections.abc import Callable
from ctypes import c_uint32
from itertools import accumulate, chain
from unittest import TestCase
from unittest.mock import Mock, patch

import engine
from engine import _handles as h, sdl
from engine.input import Controls, Key, Keyboard


class SimulationTests(TestCase):
    def coupled_scenes(self, keyboard: Keyboard, log: list[str]) -> engine.SceneManager:
        def tick_a(seconds: float) -> None:
            log.append(f"A {seconds} {keyboard.pressed(Key.W)}")
            if log.count("enter A") == 2:
                engine.request_quit()
            else:
                manager.switch_to(b)

        def tick_b(seconds: float) -> None:
            log.append(f"B {seconds} {keyboard.held(Key.W)}")
            manager.switch_to(a)

        a = engine.Scene(on_enter=lambda: log.append("enter A"), on_update=tick_a, on_exit=lambda: log.append("exit A"))
        b = engine.Scene(on_enter=lambda: log.append("enter B"), on_update=tick_b, on_exit=lambda: log.append("exit B"))
        manager = engine.SceneManager(a)
        return manager

    def window(self, intervals: list[float], run: Callable[[], None]) -> Mock:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_GetGPUDeviceDriver.return_value = b"test"
        api.SDL_GetWindowFlags.return_value = 0
        api.SDL_PollEvent.return_value = False

        def acquire(command: h.CommandBuffer, window: h.Window, image: h.Texture,
                    width: c_uint32, height: c_uint32) -> bool:
            image.value = 1
            width.value, height.value = 640, 480
            return True

        api.SDL_WaitAndAcquireGPUSwapchainTexture.side_effect = acquire
        with patch.object(sdl, "load", return_value=api), patch("engine.scene._GeometryScene", return_value=None), \
                patch("engine._runtime.perf_counter", side_effect=accumulate(chain([0.0], intervals))):
            run()
        api.SDL_CreateWindow.assert_called_once()
        api.SDL_DestroyWindow.assert_called_once()
        return api

    def test_switching_with_catchup_matches_three_headless_ticks(self) -> None:
        logs: list[list[str]] = []
        snapshots = [engine.InputFrame(held=frozenset({Key.W})), engine.InputFrame(held=frozenset({Key.W})),
                     engine.InputFrame()]
        fixed = engine.FixedStep(hz=4)
        for headless in (True, False):
            log: list[str] = []
            keyboard = Keyboard()
            manager = self.coupled_scenes(keyboard, log)

            def update(seconds: float) -> None:
                log.append("global")

            if headless:
                with patch.object(sdl, "load", side_effect=AssertionError("headless touched SDL")):
                    engine.run_headless(scene=manager, controls=keyboard, inputs=snapshots.__getitem__,
                                        ticks=8, fixed_step=fixed, on_update=update)
            else:
                frames = iter(snapshots)

                def frame(seconds: float) -> None:
                    next(frames).apply(keyboard)

                api = self.window([2, 2, 2], lambda: engine.run(scene=manager, controls=keyboard, fixed_step=fixed,
                                                               on_update=update, on_frame=frame))
                self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 3)
            logs.append(log)
        self.assertEqual(logs[0], logs[1])
        self.assertEqual(logs[0], ["enter A", "global", "A 0.25 True", "exit A", "enter B", "global",
                                   "B 0.25 True", "exit B", "enter A", "global", "A 0.25 False", "exit A"])

    def test_relative_motion_waits_for_tick_and_is_consumed_once(self) -> None:
        controls = Controls()
        frames = iter([True, False])
        deltas: list[tuple[float, float]] = []

        def frame(dt: float) -> None:
            if next(frames):
                engine.InputFrame(focused=True, mouse_delta_x=3, mouse_delta_y=-7).apply(controls)

        def tick(dt: float) -> None:
            deltas.append((controls.mouse_delta_x, controls.mouse_delta_y))
            if len(deltas) == 3:
                engine.request_quit()

        self.window([1/8, 5/8], lambda: engine.run(controls=controls, on_frame=frame, on_update=tick,
                                                   fixed_step=engine.FixedStep(hz=4)))
        self.assertEqual(deltas, [(3, -7), (0, 0), (0, 0)])

    def test_pause_step_resume_and_frame_input(self) -> None:
        simulation = engine.Simulation()
        keyboard = Keyboard()
        ticks: list[float] = []
        counts: list[int] = []
        frames = iter([set(), {Key.SPACE}, set(), set(), set(), {Key.SPACE}, {Key.SPACE}, set()])

        def frame(seconds: float) -> None:
            counts.append(len(ticks))
            engine.InputFrame(held=frozenset(next(frames))).apply(keyboard)
            if keyboard.pressed(Key.SPACE):
                if simulation.paused:
                    simulation.resume()
                else:
                    simulation.pause()
            if len(counts) == 4:
                simulation.step()
            if len(counts) == 8:
                engine.request_quit()

        api = self.window([0.25, 0.25, 30, 60, 60, 600, 0.25, 0.25], lambda: engine.run(
            simulation=simulation, fixed_step=engine.FixedStep(hz=4), controls=keyboard,
            on_frame=frame, on_update=ticks.append))
        self.assertEqual(counts, [0, 1, 1, 1, 2, 2, 2, 3])
        self.assertEqual(ticks, [0.25] * 3)
        self.assertFalse(simulation.paused)
        self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 8)

    def test_run_level_switch_and_exception_cleanup(self) -> None:
        log: list[str] = []
        first = engine.Scene(on_update=lambda dt: log.append("unexpected old tick"), on_exit=lambda: log.append("exit A"))
        second = engine.Scene(on_enter=lambda: log.append("enter B"), on_exit=lambda: log.append("exit B"))
        manager = engine.SceneManager(first)

        def update(dt: float) -> None:
            if manager.current is second:
                raise ValueError("update failed")
            manager.switch_to(second)

        with self.assertRaisesRegex(ValueError, "update failed"):
            engine.run_headless(scene=manager, ticks=2, on_update=update)
        self.assertEqual(log, ["exit A", "enter B", "exit B"])
        engine.run_headless(scene=second, ticks=0)
        self.assertEqual(log[-2:], ["enter B", "exit B"])
