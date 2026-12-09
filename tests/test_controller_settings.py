from unittest import TestCase
from unittest.mock import Mock, patch

from engine import _handles, sdl
from engine.controller_monitor import _Device
from engine.controller_settings import ControllerSettings
from engine.input import Controls, GamepadButton, GamepadFamily, GamepadState, _describe_gamepad


class TestControllerSettings(TestCase):
    def test_launch_settings_apply_and_invalid_documents_use_defaults(self) -> None:
        document = '{"layout":"nintendo","xboxStyle":"monochrome","player1":"keyboard"}'
        with patch.dict('os.environ', STUDIO_CONTROLLER_SETTINGS=document):
            self.assertEqual(Controls().controller_settings, ControllerSettings('nintendo', 'monochrome', 'keyboard'))
        with patch.dict('os.environ', STUDIO_CONTROLLER_SETTINGS='{"player1":"keyboard","player2":"keyboard"}'):
            self.assertEqual(Controls().controller_settings, ControllerSettings())
        with self.assertRaisesRegex(ValueError, 'one player'):
            ControllerSettings(player1='a' * 32, player2='a' * 32)

    def test_physical_metadata_keeps_stable_identity_and_actual_button_labels(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_GetGamepadType.return_value = 1
        api.SDL_GetGamepadName.return_value = b'8BitDo Controller'
        api.SDL_GetGamepadSerial.return_value = b'physical-device'
        api.SDL_GetGamepadPath.return_value = b'path-on-this-connection'
        api.SDL_GetGamepadVendor.return_value = 0x2DC8
        api.SDL_GetGamepadProduct.return_value = 0x301B
        api.SDL_GetGamepadButtonLabel.side_effect = lambda _, button: button + 1
        first, second = GamepadState(), GamepadState()
        _describe_gamepad(api, _handles.Gamepad(41), first, ControllerSettings())
        api.SDL_GetGamepadPath.return_value = b'new-path'
        _describe_gamepad(api, _handles.Gamepad(42), second, ControllerSettings('playstation', 'monochrome'))
        self.assertEqual(first.identity, second.identity)
        self.assertRegex(first.identity or '', r'^[0-9a-f]{32}$')
        self.assertEqual(first.name, '8BitDo Controller')
        self.assertEqual(second.family, GamepadFamily.GENERIC)
        self.assertEqual(second.prompt_family, GamepadFamily.PLAYSTATION)
        self.assertFalse(second.xbox_colored)
        self.assertEqual(second.button_labels[GamepadButton.SOUTH], 'A')

    def test_monitor_keeps_quick_taps_visible_and_samples_sticks(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_GetGamepadAxis.side_effect = lambda _, axis: 32000 if axis in (0, 4) else 0
        api.SDL_GetGamepadButton.side_effect = lambda _, button: button == GamepadButton.SOUTH.value
        device = _Device(_handles.Gamepad(7), GamepadState(GamepadFamily.XBOX))
        live = device.sample(api, 7, 10.)
        self.assertEqual(live['buttons'], ['A', 'LT'])
        self.assertEqual(live['buttonIds'], ['LEFT_TRIGGER', 'SOUTH'])
        self.assertGreater(live['left']['x'], .9)
        api.SDL_GetGamepadAxis.side_effect = None
        api.SDL_GetGamepadAxis.return_value = 0
        api.SDL_GetGamepadButton.side_effect = None
        api.SDL_GetGamepadButton.return_value = False
        self.assertEqual(device.sample(api, 7, 10.1)['buttons'], ['A', 'LT'])
        self.assertEqual(device.sample(api, 7, 10.3)['buttons'], [])

    def test_monitor_uses_trigger_thresholds_and_controller_labels(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        axes = {4: 10000, 5: 16384}
        api.SDL_GetGamepadAxis.side_effect = lambda _, axis: axes.get(axis, 0)
        api.SDL_GetGamepadButton.side_effect = lambda _, button: button == GamepadButton.TOUCHPAD.value
        device = _Device(_handles.Gamepad(7), GamepadState(GamepadFamily.PLAYSTATION))
        first = device.sample(api, 7, 0.)['buttons']
        self.assertIn('R2', first)
        self.assertNotIn('L2', first)
        self.assertEqual(len(first), 2)
        axes.update({4: 16384, 5: 10000})
        held = device.sample(api, 7, 1.)['buttons']
        self.assertIn('L2', held)
        self.assertIn('R2', held)
        axes[5] = 8192
        device.sample(api, 7, 2.)
        self.assertNotIn('R2', device.sample(api, 7, 2.3)['buttons'])
        physical_ids = {entry.args[1] for entry in api.SDL_GetGamepadButton.call_args_list}
        self.assertTrue(all(0 <= button <= 25 for button in physical_ids))
        self.assertIn(GamepadButton.TOUCHPAD.value, physical_ids)
