from unittest import TestCase
from unittest.mock import Mock

from engine import _handles, sdl
from engine.collision import Bounds, CollisionWorld, Wall
from engine.example.room import Action, Player, ROOM_BINDINGS
from engine.geometry import Position
from engine.input import ActionMap, Controls, GamepadButton, InputFrame, Key, MouseButton, Stick, _InputDevices
from engine.mechanic_bindings import MechanicBindings


class DeviceTests(TestCase):
    def setUp(self) -> None:
        self.api = Mock(spec_set=list(sdl.SDL.__annotations__))
        self.api.SDL_GetWindowFlags.return_value = sdl.WINDOW_INPUT_FOCUS
        self.api.SDL_OpenGamepad.side_effect = _handles.Gamepad
        self.axes = [0] * 6
        self.api.SDL_GetGamepadAxis.side_effect = lambda pad, axis: self.axes[axis]
        self.controls = Controls(mouse_look=True)
        self.window = _handles.Window(1)
        self.devices = _InputDevices(self.api, self.window, self.controls)
        self.addCleanup(self.devices.close)

    def send(self, event: sdl.Event) -> None:
        self.controls._handle(event)
        self.devices.handle(event)

    def device_event(self, kind: int, device_id: int, button: int = 0) -> None:
        event = sdl.Event(type=kind)
        event.gamepad_button.which = device_id
        event.gamepad_button.button = button
        self.send(event)

    def test_capture_turn_escape_and_focus(self) -> None:
        click = sdl.Event(type=sdl.EVENT_MOUSE_BUTTON_DOWN)
        click.mouse_button.button = MouseButton.LEFT.value
        motion = sdl.Event(type=sdl.EVENT_MOUSE_MOTION)
        motion.motion.xrel = 12
        motion.motion.yrel = -7
        self.send(motion)
        self.assertEqual((self.controls.mouse_delta_x, self.controls.mouse_delta_y), (0, 0))
        self.send(click)
        self.api.SDL_SetWindowRelativeMouseMode.assert_called_with(self.window, True)
        self.assertTrue(self.controls.pressed(MouseButton.LEFT))
        self.send(motion)
        self.send(motion)
        self.assertEqual((self.controls.mouse_delta_x, self.controls.mouse_delta_y), (24, -14))
        replay = Controls()
        InputFrame.capture(self.controls).apply(replay)
        self.assertEqual((replay.mouse_delta_x, replay.mouse_delta_y), (24, -14))
        self.controls._finish_frame()
        self.assertEqual((self.controls.mouse_delta_x, self.controls.mouse_delta_y), (0, 0))
        escape = sdl.Event(type=sdl.EVENT_KEY_DOWN)
        escape.keyboard.scancode = Key.ESCAPE
        self.send(escape)
        self.assertFalse(self.controls.mouse_captured)
        self.send(click)
        self.send(motion)
        self.send(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_LOST))
        self.assertEqual((self.controls.mouse_delta_x, self.controls.mouse_delta_y), (0, 0))
        self.api.SDL_SetWindowRelativeMouseMode.assert_called_with(self.window, False)
        self.send(click)
        self.send(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_GAINED))
        self.assertFalse(self.controls.mouse_captured)
        self.send(click)
        self.assertTrue(self.controls.mouse_captured)

    def test_pad_selection_buttons_and_unplug(self) -> None:
        actions = ActionMap(ROOM_BINDINGS, controls=self.controls)
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 1)
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 1)
        self.assertTrue(actions.pressed(Action.RESET))
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 2)
        self.assertIs(self.controls.active_gamepad, self.controls.gamepads[1])
        self.assertTrue(actions.held(Action.RESET))
        self.controls._finish_frame()
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 2)
        self.assertTrue(actions.pressed(Action.RESET))
        self.assertIs(self.controls.active_gamepad, self.controls.gamepads[2])
        self.controls._finish_frame()
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 2)
        self.assertFalse(actions.pressed(Action.RESET))
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_UP, 1)
        self.assertTrue(actions.held(Action.RESET))
        self.assertFalse(self.controls.released(GamepadButton.SOUTH))
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_UP, 2)
        self.assertTrue(self.controls.released(GamepadButton.SOUTH))
        self.device_event(sdl.EVENT_GAMEPAD_REMOVED, 2)
        self.assertFalse(actions.held(Action.RESET))
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 1)
        self.assertTrue(actions.pressed(Action.RESET))
        self.device_event(sdl.EVENT_GAMEPAD_REMOVED, 1)
        self.assertFalse(actions.pressed(Action.RESET))
        self.assertEqual(self.api.SDL_CloseGamepad.call_count, 2)

    def trigger_event(self, device: int, axis: int, value: int) -> None:
        self.axes[axis] = value
        event = sdl.Event(type=sdl.EVENT_GAMEPAD_AXIS_MOTION)
        event.gamepad_axis.which = device
        event.gamepad_axis.axis = axis
        event.gamepad_axis.value = value
        self.send(event)

    def test_rebound_dodge_distinguishes_trigger_travel_from_bumper_click(self) -> None:
        self.controls.mechanic_bindings = MechanicBindings.read({"dodge": {"gamepad": ["RIGHT_TRIGGER"]}})
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 1)
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 1, GamepadButton.RIGHT_SHOULDER.value)
        self.trigger_event(1, 4, 32767)
        self.trigger_event(1, 5, 16000)
        self.assertFalse(self.controls.action_pressed("dodge"))
        self.trigger_event(1, 5, 16384)
        self.assertTrue(self.controls.action_pressed("dodge"))
        self.controls._finish_frame()
        self.trigger_event(1, 5, 13000)
        self.devices.sample()
        self.assertTrue(self.controls.action_held("dodge"))
        self.assertFalse(self.controls.action_pressed("dodge"))
        self.trigger_event(1, 5, 8192)
        self.assertTrue(self.controls.action_released("dodge"))
        self.controls._finish_frame()
        self.trigger_event(1, 5, 32767)
        self.trigger_event(1, 5, 0)
        self.devices.sample()
        self.assertTrue(self.controls.action_pressed("dodge"))
        self.assertTrue(self.controls.action_released("dodge"))
        self.assertFalse(self.controls.action_held("dodge"))

    def test_trigger_held_during_connection_refocus_or_remap_needs_a_fresh_press(self) -> None:
        trigger = GamepadButton.LEFT_TRIGGER
        self.axes[4] = 32767
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 1)
        for event in (None, sdl.EVENT_WINDOW_FOCUS_GAINED, sdl.EVENT_GAMEPAD_REMAPPED):
            if event == sdl.EVENT_WINDOW_FOCUS_GAINED:
                self.send(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_LOST))
                self.send(sdl.Event(type=event))
            elif event is not None:
                self.device_event(event, 1)
            self.devices.sample()
            self.assertFalse(self.controls.held(trigger))
            self.axes[4] = 0
            self.devices.sample()
            self.axes[4] = 32767
            self.devices.sample()
            self.assertTrue(self.controls.pressed(trigger))
            self.controls._finish_frame()
        self.device_event(sdl.EVENT_GAMEPAD_REMOVED, 1)
        self.assertFalse(self.controls.held(trigger))

    def test_deliberate_stick_input_claims_shared_controls(self) -> None:
        axes = {1: [0] * 6, 2: [0] * 6}
        self.api.SDL_GetGamepadAxis.side_effect = lambda pad, axis: axes[pad.value][axis]
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 1)
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 2)
        first, second = self.controls.gamepads.values()
        self.devices.sample()
        axes[2][0] = 7000
        self.devices.sample()
        self.assertIs(self.controls.active_gamepad, first)
        axes[2][0] = 32767
        self.devices.sample()
        self.assertEqual(self.controls.left_stick, Stick(x=1))
        self.assertIs(self.controls.active_gamepad, second)
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 1)
        self.devices.sample()
        self.assertEqual(self.controls.left_stick, Stick())
        self.assertIs(self.controls.active_gamepad, first)
        self.devices.sample()
        self.assertIs(self.controls.active_gamepad, first)
        self.assertEqual(second.left_stick, Stick(x=1))

    def test_one_stick_can_move_while_other_waits_for_neutral(self) -> None:
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 1)
        self.axes[2] = 12000
        self.devices.sample()
        self.axes[0] = 32767
        self.devices.sample()
        self.assertEqual(self.controls.left_stick, Stick(x=1))
        self.assertEqual(self.controls.right_stick, Stick())

    def test_stick_dead_zone_and_refocus(self) -> None:
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 1)
        self.axes[:4] = [300, -500, 0, 0]
        self.devices.sample()
        self.assertEqual(self.controls.left_stick, Stick())
        self.axes[:4] = [0, -32768, 32767, 0]
        self.devices.sample()
        self.assertEqual(self.controls.left_stick, Stick(y=1))
        self.assertEqual(self.controls.right_stick, Stick(x=1))
        self.send(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_LOST))
        self.send(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_GAINED))
        self.devices.sample()
        self.assertEqual(self.controls.left_stick, Stick())
        self.assertEqual(self.controls.right_stick, Stick())
        self.axes[:4] = [0, 0, 0, 0]
        self.devices.sample()
        self.axes[0] = 16384
        self.devices.sample()
        self.assertGreater(self.controls.left_stick.x, 0)
        self.assertLess(self.controls.left_stick.x, 1)

    def test_local_pads_keep_independent_buttons_and_axis_samples(self) -> None:
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 1)
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 2)
        first, second = self.controls.gamepads.values()
        self.devices.sample()

        def axis_sample(pad: _handles.Gamepad, axis: int) -> int:
            if axis == 0:
                return -32768 if pad.value == 1 else 32767
            return 0

        self.api.SDL_GetGamepadAxis.side_effect = axis_sample
        self.devices.sample()
        self.assertEqual(first.left_stick, Stick(x=-1))
        self.assertEqual(second.left_stick, Stick(x=1))
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 1, GamepadButton.SOUTH.value)
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 2, GamepadButton.WEST.value)
        self.assertTrue(first.pressed(GamepadButton.SOUTH))
        self.assertFalse(second.pressed(GamepadButton.SOUTH))
        self.assertTrue(second.pressed(GamepadButton.WEST))
        self.controls._finish_frame()
        self.assertFalse(first.pressed(GamepadButton.SOUTH))
        self.assertTrue(first.held(GamepadButton.SOUTH))
        self.device_event(sdl.EVENT_GAMEPAD_REMOVED, 2)
        self.assertEqual(tuple(self.controls.gamepads), (1,))
        self.assertFalse(second.held(GamepadButton.WEST))
        self.assertTrue(first.held(GamepadButton.SOUTH))

    def test_walk_into_side_wall_after_quarter_turn(self) -> None:
        wall = Wall(center=Position(x=4), bounds=Bounds(width=1, height=1, depth=9))
        world = CollisionWorld([wall])
        player = Player(heading_degrees=90)
        for _ in range(128):
            player.walk(world, 1 / 64, sideways=0, forward=1)
        self.assertAlmostEqual(player.position.x, 3.25)
        self.assertAlmostEqual(player.position.z, 0)
        for _ in range(64):
            player.walk(world, 1 / 64, sideways=1, forward=1)
        self.assertAlmostEqual(player.position.x, 3.25)
        self.assertLess(player.position.z, -1)
