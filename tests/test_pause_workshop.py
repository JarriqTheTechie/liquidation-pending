import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

import engine
from engine import _handles, sdl
from engine._runtime import _Loop
from engine.assets import TextureData
from engine.example.pause_workshop import Page, Play, Workshop
from engine.geometry import Color
from engine.input import AxisBinding, Controls, GamepadButton as Pad, InputDevice, Key, MouseButton, Stick, StickSource
from engine.input import InputFrame, PointerPosition, Viewport, _InputDevices
from engine.persistence import JSONValue
from engine.ui import _screen_uniform


class PauseWorkshopTests(TestCase):
    def test_native_hold_to_resume_only_a_fresh_press_jumps(self) -> None:
        with TemporaryDirectory() as tmp:
            course = Workshop(Path(tmp), engine.Audio().bus("Effects"), lambda: None)
            controls = course.controls
            api = Mock(spec_set=list(sdl.SDL.__annotations__))
            api.SDL_GetWindowFlags.return_value = sdl.WINDOW_INPUT_FOCUS
            api.SDL_OpenGamepad.return_value = _handles.Gamepad(1)
            api.SDL_GetGamepadAxis.return_value = 0
            devices = _InputDevices(api, _handles.Window(1), controls)
            self.addCleanup(devices.close)
            event = sdl.Event(type=sdl.EVENT_GAMEPAD_ADDED)
            event.gamepad.which = 2
            devices.handle(event)

            def button(kind: int, key: Pad) -> None:
                event = sdl.Event(type=kind)
                event.gamepad_button.which = 2
                event.gamepad_button.button = key.value
                devices.handle(event)

            loop = _Loop(engine.SceneManager(course.scene), None, controls, engine.FixedStep(hz=32),
                         course.simulation, Event(), course.frame)
            course.open(Page.PAUSED)
            button(sdl.EVENT_GAMEPAD_BUTTON_DOWN, Pad.SOUTH)
            loop.frame(1 / 32)
            self.assertEqual(course.contexts.current, Page.COURSE)
            self.assertFalse(course.play.held(Play.JUMP))
            self.assertTrue(controls.held(Pad.SOUTH))
            for _ in range(3):
                loop.frame(1 / 32)
            self.assertEqual(course.player.position.y, 0)
            button(sdl.EVENT_GAMEPAD_BUTTON_UP, Pad.SOUTH)
            button(sdl.EVENT_GAMEPAD_BUTTON_DOWN, Pad.SOUTH)
            loop.frame(1 / 32)
            self.assertGreater(course.player.position.y, 0)

    def test_pause_during_motion_change_setting_and_resume_with_mouse(self) -> None:
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            effects = engine.Audio().bus("Effects")
            preview = Mock()
            course = Workshop(directory, effects, preview)
            loop = _Loop(engine.SceneManager(course.scene), None, course.controls, engine.FixedStep(hz=4),
                         course.simulation, Event(), course.frame)

            def frame(*keys: Pad | MouseButton, point: PointerPosition | None = None) -> None:
                InputFrame(held=frozenset(keys), left_stick=Stick(1, 0), pointer=point,
                           active_device=InputDevice.MOUSE if point else InputDevice.GAMEPAD).apply(course.controls)
                loop.frame(0.25)

            frame()
            frame(Pad.START)
            frame(Pad.DPAD_DOWN)
            frame(Pad.SOUTH)
            self.assertEqual(course.contexts.current, Page.SETTINGS)
            frame()
            frame(Pad.SOUTH)
            self.assertEqual(effects.volume, 0.75)
            frame(Pad.EAST)
            self.assertEqual(course.contexts.current, Page.PAUSED)
            frame(MouseButton.LEFT, point=PointerPosition(x=480, y=215))
            self.assertFalse(course.simulation.paused)
            self.assertEqual(course.ticks, 1)
            frame()
            self.assertEqual((course.ticks, course.checkpoint_tick, course.player.position.x), (2, 1, 1.5))
            preview.assert_called_once_with()
            fresh = Workshop(directory, engine.Audio().bus("Effects"), lambda: None)
            self.assertEqual(fresh.effects.volume, 0.75)

    def test_focus_skips_disabled_and_uses_native_click_location_at_high_dpi(self) -> None:
        controls = Controls()
        controls.viewport = Viewport(window_size=(200, 120), drawable_size=(400, 240))
        calls: list[int] = []
        def button(i: int) -> engine.MenuButton:
            return engine.MenuButton(engine.ScreenLayout(inset_x=20, inset_y=i*60, width=100, height=40),
                                     lambda: calls.append(i), enabled=i != 1)
        buttons = [button(i) for i in range(3)]
        menu = engine.MenuFocus(buttons)
        controls.active_device = InputDevice.GAMEPAD
        menu.update(controls, following=True)
        self.assertIs(menu.focused, buttons[2])
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_GetWindowFlags.return_value = sdl.WINDOW_INPUT_FOCUS
        devices = _InputDevices(api, _handles.Window(1), controls)
        self.addCleanup(devices.close)
        press = sdl.Event(type=sdl.EVENT_MOUSE_BUTTON_DOWN)
        press.mouse_button.button = MouseButton.LEFT.value
        press.mouse_button.x, press.mouse_button.y = 20, 10
        devices.handle(press)
        move = sdl.Event(type=sdl.EVENT_MOUSE_MOTION)
        move.motion.x, move.motion.y = 150, 110
        devices.handle(move)
        for _ in range(2):
            with controls._draw_input():
                menu.update(controls, confirm=controls.pressed(Key.ENTER), click=controls.pressed(MouseButton.LEFT))
        self.assertEqual(calls, [0])
        controls._handle(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_LOST))
        menu.update(controls, confirm=True)
        self.assertIsNone(menu.focused)
        self.assertEqual(calls, [0])

    def test_atlas_and_default_label_reshape_at_right_inset_and_wrap(self) -> None:
        texture = TextureData(width=8, height=2, rgba=bytes([255])*64)
        atlas = engine.FontAtlas(texture, {ch: engine.AtlasRegion(i, 0, 1, 2) for i, ch in enumerate("910 HP")})
        for font in (None, atlas):
            label = engine.Label("9 HP", font=font, spacing=1, align=engine.TextAlign.RIGHT,
                                 layout=engine.ScreenLayout(anchor=engine.Anchor.TOP_RIGHT, inset_x=17))
            for text in ("9 HP", "100 HP"):
                label.text = text
                draws = label._drawables()
                self.assertEqual(len(draws), 1)
                self.assertEqual(len(draws[0].mesh.indices), len(text)*6)
                for w, h in ((960, 540), (700, 420)):
                    x, _, width, _ = label.rectangle(w, h)
                    self.assertEqual(x + width, w - 17)
            label.text = ""
            self.assertFalse(label._drawables())
        wrapped = engine.Label("100 HP", font=atlas, wrap_width=4, align=engine.TextAlign.RIGHT)
        self.assertEqual(wrapped.rectangle(50, 50), (0, 0, 4, 4))
        mesh = wrapped._drawables()[0].mesh
        self.assertEqual(mesh.vertices[-3].x, 0.5)

    def test_high_resolution_glyphs_share_layout_and_keep_their_own_color(self) -> None:
        texture = TextureData(width=72, height=36, rgba=bytes([255]) * (72 * 36 * 4))
        icon = "\ue000"
        atlas = engine.FontAtlas(texture, {"A": engine.AtlasRegion(0, 0, 24, 36),
                                 " ": engine.AtlasRegion(24, 0, 24, 36), icon: engine.AtlasRegion(48, 0, 24, 36)},
                                 scale=3, untinted=frozenset({icon}))
        layout = engine.ScreenLayout(tint=Color(0, 1, 0), opacity=.5)
        label = engine.Label("A" + icon, font=atlas, layout=layout)
        self.assertEqual(label.rectangle(320, 240), (0, 0, 16, 12))
        self.assertEqual(atlas.advance("A"), 8)
        text, glyph = label._drawables()
        self.assertEqual(text._natural, glyph._natural)
        self.assertEqual(tuple(_screen_uniform(text, 320, 240, texture)[-4:]), (0., 1., 0., .5))
        self.assertEqual(tuple(_screen_uniform(glyph, 320, 240, texture)[-4:]), (1., 1., 1., .5))

        layout.opacity = .25
        layout.inset_y = 10
        self.assertEqual(_screen_uniform(text, 320, 240, texture)[:16],
                         _screen_uniform(glyph, 320, 240, texture)[:16])
        self.assertEqual(_screen_uniform(glyph, 320, 240, texture)[-1], .25)
        label.text = "A " + icon
        label.wrap_width = 16
        self.assertEqual(label.rectangle(320, 240), (0, 10, 16, 24))

    def test_interrupted_slot_and_settings_writes_keep_last_completed_file(self) -> None:
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            old = engine.SaveSlots(directory, schema_version=1)
            old.save("dock", {"x": 7})
            def migrate(version: int, progress: JSONValue) -> JSONValue:
                assert version == 1 and isinstance(progress, dict)
                return {"checkpoint": progress["x"]}
            slots = engine.SaveSlots(directory, schema_version=2, migrate=migrate)
            self.assertEqual(slots.load("dock"), {"checkpoint": 7})
            course = Workshop(directory, engine.Audio().bus("Effects"), lambda: None)
            course.rebind()
            course.play.rebind_axis(Play.MOVE, AxisBinding(left=Key.LEFT, stick=StickSource.RIGHT))
            course.mute()
            course.volume()
            with patch("engine._storage.os.replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    slots.save("dock", {"checkpoint": 8})
                with self.assertRaises(OSError):
                    course.rebind()
            self.assertEqual(slots.load("dock"), {"checkpoint": 7})
            self.assertFalse(list(directory.glob("*.tmp")))
            fresh = Workshop(directory, engine.Audio().bus("Effects"), lambda: None)
            self.assertEqual(fresh.play.binding_label(Play.JUMP), "E")
            self.assertEqual(fresh.effects.volume, 0.75)
            self.assertTrue(fresh.effects.muted)
            self.assertEqual(fresh.play.axes[Play.MOVE].stick, StickSource.RIGHT)
            fresh.controls.active_device = InputDevice.GAMEPAD
            self.assertEqual(fresh.play.binding_label(Play.JUMP), "Gamepad West")
            with self.assertRaises(ValueError):
                slots.load("../other")

    def test_recorded_controller_course_in_fresh_process(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "course.json"
            course = Workshop(Path(tmp), engine.Audio().bus("Effects"), lambda: None)
            replay = engine.InputReplay(engine.FixedStep(hz=8))
            api = Mock(spec_set=list(sdl.SDL.__annotations__))
            api.SDL_GetWindowFlags.return_value = sdl.WINDOW_INPUT_FOCUS
            api.SDL_OpenGamepad.return_value = _handles.Gamepad(1)
            axes = [0] * 6
            api.SDL_GetGamepadAxis.side_effect = lambda pad, axis: axes[axis]
            devices = _InputDevices(api, _handles.Window(1), course.controls)
            self.addCleanup(devices.close)
            event = sdl.Event(type=sdl.EVENT_GAMEPAD_ADDED)
            event.gamepad.which = 2
            devices.handle(event)
            devices.sample()
            axes[0] = 32767
            def record(dt: float) -> None:
                devices.sample()
                kind = {3: sdl.EVENT_GAMEPAD_BUTTON_DOWN, 4: sdl.EVENT_GAMEPAD_BUTTON_UP}.get(course.ticks)
                if kind is not None:
                    event = sdl.Event(type=kind)
                    event.gamepad_button.which = 2
                    event.gamepad_button.button = Pad.SOUTH.value
                    devices.handle(event)
                replay.record(course.controls)
            engine.run_headless(scene=course.scene, ticks=6, on_update=record,
                                fixed_step=replay.fixed_step, controls=course.controls)
            replay.save(path)
            expected = [course.checkpoint_tick, course.player.position.x, course.player.position.y]
            self.assertEqual(expected[:2], [3, 2.25])
            self.assertGreater(course.player.position.y, 0)
            result = subprocess.run([sys.executable, "-m", "engine.example.pause_workshop", "--replay", str(path)],
                                    text=True, capture_output=True, cwd=Path(__file__).resolve().parents[1],
                                    timeout=30, check=True)
            report = json.loads(result.stdout)
            self.assertEqual(report, {"ticks": 6, "checkpoint_tick": expected[0],
                                      "position": [expected[1], expected[2], 0]})
            self.assertEqual(engine.InputReplay.load(path).frames, replay.frames)

