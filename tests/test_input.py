from unittest import TestCase

from engine import sdl
from engine.example.room import Action, ROOM_BINDINGS
from engine.input import ActionMap, Key


class ActionTests(TestCase):
    def setUp(self) -> None:
        self.actions = ActionMap(ROOM_BINDINGS)
        self.keyboard = self.actions.keyboard

    def send(self, event_type: int, key: Key = Key.SPACE, *, repeat: bool = False) -> None:
        event = sdl.Event()
        event.type = event_type
        event.keyboard.scancode = key
        event.keyboard.repeat = repeat
        self.keyboard._handle(event)

    def test_tap_survives_release_until_update_finishes(self) -> None:
        self.send(sdl.EVENT_KEY_DOWN)
        self.send(sdl.EVENT_KEY_UP)
        self.assertFalse(self.actions.held(Action.RESET))
        self.assertTrue(self.actions.pressed(Action.RESET))
        self.assertTrue(self.actions.pressed(Action.RESET))  # A second reader sees it too.
        self.keyboard._finish_frame()
        self.assertFalse(self.actions.pressed(Action.RESET))
        self.send(sdl.EVENT_KEY_DOWN)
        self.assertTrue(self.actions.pressed(Action.RESET))

    def test_repeat_and_second_binding_do_not_retrigger_active_action(self) -> None:
        self.send(sdl.EVENT_KEY_DOWN, Key.W)
        self.assertTrue(self.actions.pressed(Action.FORWARD))
        self.keyboard._finish_frame()
        self.send(sdl.EVENT_KEY_DOWN, Key.W, repeat=True)
        self.send(sdl.EVENT_KEY_DOWN, Key.W)
        self.send(sdl.EVENT_KEY_DOWN, Key.UP)
        self.send(sdl.EVENT_KEY_UP, Key.W)
        self.assertTrue(self.actions.held(Action.FORWARD))
        self.assertFalse(self.actions.pressed(Action.FORWARD))
        self.send(sdl.EVENT_KEY_UP, Key.UP)
        self.send(sdl.EVENT_KEY_DOWN, Key.UP)
        self.assertTrue(self.actions.pressed(Action.FORWARD))

    def test_focus_loss_discards_held_and_pending_presses(self) -> None:
        self.send(sdl.EVENT_KEY_DOWN, Key.W)
        self.send(sdl.EVENT_KEY_DOWN)
        self.send(sdl.EVENT_WINDOW_FOCUS_LOST)
        self.send(sdl.EVENT_KEY_DOWN, Key.UP)
        self.send(sdl.EVENT_WINDOW_FOCUS_GAINED)
        self.send(sdl.EVENT_KEY_DOWN, Key.W, repeat=True)
        self.assertFalse(self.actions.held(Action.FORWARD))
        self.assertFalse(self.actions.pressed(Action.RESET))
        self.send(sdl.EVENT_KEY_DOWN, Key.W)
        self.assertTrue(self.actions.pressed(Action.FORWARD))

    def test_game_can_replace_a_binding(self) -> None:
        self.actions = ActionMap({**ROOM_BINDINGS, Action.RESET: Key.R})
        self.keyboard = self.actions.keyboard
        self.send(sdl.EVENT_KEY_DOWN, Key.SPACE)
        self.assertFalse(self.actions.pressed(Action.RESET))
        self.send(sdl.EVENT_KEY_DOWN, Key.R)
        self.assertTrue(self.actions.pressed(Action.RESET))
