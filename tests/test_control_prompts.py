from __future__ import annotations

import ctypes as c
from unittest import TestCase
from unittest.mock import Mock

import engine
from engine import _handles, sdl
from engine.control_glyphs import XBOX_FACE_COLORS
from engine.control_prompts import (
    ControlPrompt, PromptRow, StickPrompt, TriggerPrompt, binding_glyph, gamepad_button_label, prompt_font,
    prompt_line_height, prompt_lines,
)
from engine.input import Controls, GamepadButton as Pad, GamepadFamily, GamepadState, InputDevice, Key, _InputDevices
from engine.mechanic_bindings import MechanicBindings


class ControlPromptTests(TestCase):
    def setUp(self) -> None:
        self.api = Mock(spec_set=list(sdl.SDL.__annotations__))
        self.api.SDL_GetWindowFlags.return_value = sdl.WINDOW_INPUT_FOCUS
        self.api.SDL_OpenGamepad.side_effect = _handles.Gamepad
        self.api.SDL_GetGamepadType.side_effect = lambda gamepad: {1: 3, 2: 6, 3: 7}.get(gamepad.value, 0)
        self.api.SDL_GetGamepadButtonLabel.side_effect = lambda gamepad, button: {
            1: (1, 2, 3, 4), 2: (5, 6, 7, 8), 3: (2, 1, 4, 3),
        }.get(gamepad.value, (0, 0, 0, 0))[button]
        self.api.SDL_GetGamepadAxis.return_value = 0
        self.api.SDL_GetGamepads.return_value = None
        self.controls = Controls()

    def devices(self) -> _InputDevices:
        devices = _InputDevices(self.api, _handles.Window(1), self.controls)
        self.addCleanup(devices.close)
        return devices

    @staticmethod
    def event(devices: _InputDevices, kind: int, identity: int, button: Pad = Pad.SOUTH) -> None:
        event = sdl.Event(type=kind)
        event.gamepad_button.which = identity
        event.gamepad_button.button = button.value
        devices.handle(event)

    def test_startup_hotplug_switching_and_fallback(self) -> None:
        ids = (c.c_uint32 * 2)(1, 0)

        def enumerate_pads(count: c.c_int) -> c._Pointer[c.c_uint32]:
            count.value = 1
            return c.cast(ids, c.POINTER(c.c_uint32))

        self.api.SDL_GetGamepads.side_effect = enumerate_pads
        devices = self.devices()
        self.api.SDL_free.assert_called_once()
        self.assertTrue(self.controls.gamepad_connected)
        self.assertIs(self.controls.prompt_device, InputDevice.GAMEPAD)
        self.assertIs(self.controls.prompt_gamepad, self.controls.gamepads[1])
        self.event(devices, sdl.EVENT_GAMEPAD_ADDED, 1)
        self.api.SDL_OpenGamepad.assert_called_once_with(1)
        self.controls._press(Key.SPACE)
        self.assertIs(self.controls.prompt_device, InputDevice.KEYBOARD)
        self.api.SDL_GetGamepadAxis.return_value = 450
        devices.sample()
        devices.sample()
        self.assertIs(self.controls.prompt_device, InputDevice.KEYBOARD)
        self.event(devices, sdl.EVENT_GAMEPAD_BUTTON_DOWN, 1)
        self.assertIs(self.controls.prompt_device, InputDevice.GAMEPAD)
        self.event(devices, sdl.EVENT_GAMEPAD_ADDED, 2)
        self.assertIs(self.controls.prompt_gamepad, self.controls.gamepads[1])
        self.event(devices, sdl.EVENT_GAMEPAD_BUTTON_DOWN, 2)
        self.assertIs(self.controls.prompt_gamepad, self.controls.gamepads[2])
        mouse = sdl.Event(type=sdl.EVENT_MOUSE_MOTION)
        mouse.motion.xrel = 2
        devices.handle(mouse)
        self.assertIs(self.controls.prompt_device, InputDevice.GAMEPAD)
        self.event(devices, sdl.EVENT_GAMEPAD_REMOVED, 2)
        self.assertIs(self.controls.prompt_gamepad, self.controls.gamepads[1])
        self.event(devices, sdl.EVENT_GAMEPAD_REMOVED, 1)
        self.assertIs(self.controls.prompt_device, InputDevice.KEYBOARD)

    def test_face_symbols_follow_each_assigned_controller(self) -> None:
        devices = self.devices()
        for uid in range(1, 5):
            self.event(devices, sdl.EVENT_GAMEPAD_ADDED, uid)
        xbox, sony, nintendo, generic = self.controls.gamepads.values()
        self.assertEqual(xbox.family, GamepadFamily.XBOX)
        self.assertEqual(sony.family, GamepadFamily.PLAYSTATION)
        self.assertEqual(nintendo.family, GamepadFamily.NINTENDO)
        self.assertEqual(gamepad_button_label(Pad.SOUTH, xbox), "A")
        self.assertEqual(gamepad_button_label(Pad.SOUTH, sony), "Cross")
        self.assertEqual(gamepad_button_label(Pad.SOUTH, nintendo), "B")
        self.assertEqual(gamepad_button_label(Pad.SOUTH, generic), "Face Down")
        self.assertEqual(gamepad_button_label(Pad.LEFT_SHOULDER, sony), "L1")
        self.assertEqual(gamepad_button_label(Pad.BACK, sony), "Create")

        row = PromptRow(engine.Scene(), engine.ScreenLayout())
        prompt = (ControlPrompt("Confirm", Key.ENTER, Pad.SOUTH),)
        for gamepad in (xbox, sony, nintendo, generic):
            row.show(self.controls, prompt, gamepad=gamepad)
            glyph = binding_glyph(Pad.SOUTH, gamepad)
            self.assertEqual(row.label.text, glyph + " Confirm")
            self.assertTrue(row.label.font and glyph in row.label.font.glyphs)
            self.assertGreater(row.label.rectangle(960, 540)[2], 0)
        row.show(self.controls, prompt, gamepad=None)
        self.assertEqual(row.label.text, "[Enter] Confirm")
        self.assertIsNone(row.label.font)

    def test_family_fallback_covers_partial_controller_metadata(self) -> None:
        pad = GamepadState(GamepadFamily.PLAYSTATION)
        self.assertEqual(gamepad_button_label(Pad.WEST, pad), "Square")
        self.assertEqual(gamepad_button_label(Pad.NORTH, pad), "Triangle")

    def test_xbox_style_matches_standard_sdl_layout_and_neutral_families(self) -> None:
        buttons = (Pad.SOUTH, Pad.EAST, Pad.WEST, Pad.NORTH)
        xbox = GamepadState(GamepadFamily.XBOX)
        standard = GamepadState(button_labels=dict(zip(buttons, "ABXY", strict=True)))
        nintendo = GamepadState(GamepadFamily.NINTENDO)
        font = prompt_font()
        for button, face in zip(buttons, "ABXY", strict=True):
            with self.subTest(button=button):
                glyph = binding_glyph(button, xbox)
                self.assertEqual(glyph, binding_glyph(button, standard))
                region = font.glyphs[glyph]
                self.assertIn(glyph, font.untinted)
                self.assertEqual(font.advance(glyph), 12)
                texture = font.texture
                pixels = {tuple(texture.rgba[4 * (y * texture.width + x):4 * (y * texture.width + x) + 4])
                          for y in range(region.y, region.y + region.height)
                          for x in range(region.x, region.x + region.width)}
                self.assertIn((*XBOX_FACE_COLORS[face], 255), pixels)
                self.assertIn((22, 28, 35, 255), pixels)
                self.assertTrue(any(0 < alpha < 255 for _, _, _, alpha in pixels))
        self.assertNotEqual(binding_glyph(Pad.SOUTH, xbox), binding_glyph(Pad.EAST, nintendo))
        self.assertEqual(font.advance("A"), 8)
        self.assertLessEqual(font.texture.width, 4096)
        self.assertEqual(binding_glyph(Pad.START), "[Start]")
        sony = GamepadState(GamepadFamily.PLAYSTATION, {Pad.BACK: "Create"})
        self.assertEqual(binding_glyph(Pad.BACK, sony), "[Create]")

    def test_xbox_bumpers_view_menu_triggers_and_stick_prompts_are_icons(self) -> None:
        xbox = GamepadState(GamepadFamily.XBOX)
        controls = (Pad.LEFT_SHOULDER, Pad.RIGHT_SHOULDER, Pad.BACK, Pad.START, Pad.DPAD_UP,
                    Pad.LEFT_STICK, Pad.RIGHT_STICK, TriggerPrompt.LEFT, TriggerPrompt.RIGHT, StickPrompt.RIGHT_UP)
        pictures = tuple(binding_glyph(control, xbox) for control in controls)
        self.assertEqual(len(set(pictures)), len(controls))
        self.assertTrue(all(picture in prompt_font().untinted for picture in pictures))

    def test_bound_dodge_trigger_uses_the_controller_trigger_glyph(self) -> None:
        row = PromptRow(engine.Scene(), engine.ScreenLayout())
        for family, markings in ((GamepadFamily.XBOX, ("LT", "RT")), (GamepadFamily.PLAYSTATION, ("L2", "R2")),
                                 (GamepadFamily.NINTENDO, ("ZL", "ZR"))):
            pad = GamepadState(family)
            for button, hint, marking in zip((Pad.LEFT_TRIGGER, Pad.RIGHT_TRIGGER), TriggerPrompt, markings, strict=True):
                with self.subTest(family=family, button=button):
                    self.controls.mechanic_bindings = MechanicBindings.read({"dodge": {"gamepad": [button.name]}})
                    row.show(self.controls, [ControlPrompt.action("Dodge", self.controls, "dodge")], gamepad=pad)
                    glyph = binding_glyph(hint, pad)
                    self.assertEqual(gamepad_button_label(button, pad), marking)
                    self.assertIn(glyph, prompt_font().untinted)
                    self.assertEqual(row.label.text, glyph + " Dodge")

    def test_all_mapped_buttons_have_a_caption_or_glyph(self) -> None:
        for button in Pad:
            with self.subTest(button=button):
                self.assertTrue(gamepad_button_label(button))
                self.assertTrue(binding_glyph(button))
        self.assertEqual(binding_glyph(Pad.RIGHT_PADDLE2), "[R Paddle 2]")
        self.assertEqual(binding_glyph(Pad.TOUCHPAD), "[Touchpad]")
        self.assertEqual(binding_glyph(Pad.MISC6), "[Extra 6]")

    def test_configured_layout_and_monochrome_style_change_pictures_only(self) -> None:
        detected = GamepadState(GamepadFamily.PLAYSTATION, {Pad.SOUTH: "Cross"})
        detected._press(Pad.SOUTH)
        xbox = GamepadState(GamepadFamily.XBOX)
        nintendo = GamepadState(GamepadFamily.NINTENDO)
        self.assertEqual(gamepad_button_label(Pad.SOUTH, detected), "Cross")
        detected.prompt_family = GamepadFamily.XBOX
        self.assertEqual(gamepad_button_label(Pad.SOUTH, detected), "A")
        self.assertEqual(binding_glyph(Pad.SOUTH, detected), binding_glyph(Pad.SOUTH, xbox))
        detected.xbox_colored = False
        self.assertEqual(binding_glyph(Pad.SOUTH, detected), binding_glyph(Pad.EAST, nintendo))
        self.assertEqual(binding_glyph(Pad.START, detected), binding_glyph(Pad.START, xbox))
        self.assertTrue(detected.held(Pad.SOUTH))

    def test_prompt_wrapping_keeps_a_glyph_with_its_action(self) -> None:
        xbox = GamepadState(GamepadFamily.XBOX)
        prompts = (ControlPrompt("Jump", Key.SPACE, Pad.SOUTH), ControlPrompt("Evade", Key.Q, Pad.RIGHT_SHOULDER))
        lines = prompt_lines(self.controls, prompts, max_width_units=100, prefix="P1", gamepad=xbox)
        self.assertEqual(lines, ("P1   " + binding_glyph(Pad.SOUTH, xbox) + " Jump",
                                 binding_glyph(Pad.RIGHT_SHOULDER, xbox) + " Evade"))
        self.assertEqual(prompt_line_height("\n".join(lines)), 12)
        self.assertEqual(prompt_line_height("[Space] Jump"), 8)

    def test_remapping_updates_glyphs_without_reassigning_the_pad(self) -> None:
        devices = self.devices()
        self.event(devices, sdl.EVENT_GAMEPAD_ADDED, 1)
        pad = self.controls.gamepads[1]
        self.api.SDL_GetGamepadType.side_effect = None
        self.api.SDL_GetGamepadType.return_value = 6
        self.api.SDL_GetGamepadButtonLabel.side_effect = lambda _pad, button: 5 + button
        self.event(devices, sdl.EVENT_GAMEPAD_REMAPPED, 1)
        self.assertIs(self.controls.gamepads[1], pad)
        self.assertEqual(gamepad_button_label(Pad.SOUTH, pad), "Cross")
