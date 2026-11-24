from unittest import TestCase
from unittest.mock import Mock

from engine import _handles, sdl
from engine.collision import Bounds, CollisionWorld, Wall
from engine.example.room import Action, Player, ROOM_BINDINGS
from engine.geometry import Position
from engine.input import ActionMap, Controls, InputFrame, Key, MouseButton, Stick, _InputDevices


class DeviceTests(TestCase):
    def setUp(self) -> None:
        self.api = Mock(spec_set=list(sdl.SDL.__annotations__))
        self.api.SDL_GetWindowFlags.return_value = sdl.WINDOW_INPUT_FOCUS
        self.api.SDL_OpenGamepad.side_effect = _handles.Gamepad
        self.axes = [0, 0, 0, 0]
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
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 2)
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 1)
        self.assertFalse(actions.held(Action.RESET))
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 2)
        self.assertTrue(actions.pressed(Action.RESET))
        self.controls._finish_frame()
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 2)
        self.assertFalse(actions.pressed(Action.RESET))
        self.device_event(sdl.EVENT_GAMEPAD_REMOVED, 2)
        self.assertFalse(actions.held(Action.RESET))
        self.device_event(sdl.EVENT_GAMEPAD_BUTTON_DOWN, 1)
        self.assertTrue(actions.pressed(Action.RESET))
        self.device_event(sdl.EVENT_GAMEPAD_REMOVED, 1)
        self.assertFalse(actions.pressed(Action.RESET))
        self.assertEqual(self.api.SDL_CloseGamepad.call_count, 2)

    def test_stick_dead_zone_and_refocus(self) -> None:
        self.device_event(sdl.EVENT_GAMEPAD_ADDED, 1)
        self.axes[:] = [300, -500, 0, 0]
        self.devices.sample()
        self.assertEqual(self.controls.left_stick, Stick())
        self.axes[:] = [0, -32768, 32767, 0]
        self.devices.sample()
        self.assertEqual(self.controls.left_stick, Stick(y=1))
        self.assertEqual(self.controls.right_stick, Stick(x=1))
        self.send(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_LOST))
        self.send(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_GAINED))
        self.devices.sample()
        self.assertEqual(self.controls.left_stick, Stick())
        self.assertEqual(self.controls.right_stick, Stick())
        self.axes[:] = [0, 0, 0, 0]
        self.devices.sample()
        self.axes[0] = 16384
        self.devices.sample()
        self.assertGreater(self.controls.left_stick.x, 0)
        self.assertLess(self.controls.left_stick.x, 1)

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
