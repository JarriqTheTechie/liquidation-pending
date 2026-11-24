from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from engine import FixedStep, sdl
from engine._runtime import _FixedClock
from engine.collision import Bounds, CollisionWorld, Wall
from engine.example.room import PLAYER_BOUNDS, Player
from engine.geometry import Position
from engine.input import Key, Keyboard


class CollisionTests(TestCase):
    def test_native_query(self) -> None:
        box = Bounds(width=2, height=2, depth=2)
        wall = Wall(center=Position(), bounds=box)
        self.assertFalse(CollisionWorld([]).would_collide(box, at=Position()))
        world = CollisionWorld([Wall(center=Position(x=20), bounds=box), wall])
        for name, center, expected in (
            ("gap", Position(x=2.01), False),
            ("face", Position(x=-2), False),
            ("edge", Position(x=2, y=2), False),
            ("corner", Position(x=2, y=2, z=2), False),
            ("small overlap", Position(z=1.999), True),
            ("overlap at identical centers", Position(), True),
            ("vertical gap", Position(y=3), False),
        ):
            with self.subTest(name=name):
                self.assertEqual(world.would_collide(box, at=center), expected)

    def test_invalid_bounds_and_position(self) -> None:
        for invalid in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(width=invalid), self.assertRaises(ValueError):
                Bounds(width=invalid, height=1, depth=1)
        with self.assertRaises(ValueError):
            CollisionWorld([]).would_collide(PLAYER_BOUNDS, at=Position(z=float("nan")))

    def test_missing_library_reports_path_and_build_command(self) -> None:
        with TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.dll"
            with patch("engine.collision.COLLISION_LIBRARY", missing), self.assertRaises(RuntimeError) as failure:
                CollisionWorld([])
            self.assertIn(str(missing), str(failure.exception))
            self.assertIn("python -m engine.native.build", str(failure.exception))

    def test_room_stops_then_slides_at_two_frame_rates(self) -> None:
        # The wall begins at z=3.5. A half-meter player can advance to z=3.25.
        world = CollisionWorld([Wall(center=Position(z=4), bounds=Bounds(width=9, height=1, depth=1))])
        for fps in (32, 128):
            with self.subTest(fps=fps):
                player = Player()
                sideways = 0
                clock = _FixedClock(FixedStep(), lambda dt: player.walk(world, dt, sideways=sideways, forward=1), None)
                for _ in range(2 * fps):
                    clock.advance(1 / fps)
                self.assertEqual(player.position, Position(z=3.25))
                sideways = 1
                for _ in range(fps):
                    clock.advance(1 / fps)
                self.assertAlmostEqual(player.position.x, 2 ** 0.5)
                self.assertEqual(player.position.z, 3.25)
                self.assertFalse(world.would_collide(PLAYER_BOUNDS, at=player.position))

    def test_long_frame_limits_travel(self) -> None:
        player = Player()
        world = CollisionWorld([])
        _FixedClock(FixedStep(), lambda dt: player.walk(world, dt, sideways=0, forward=1), None).advance(10)
        self.assertEqual(player.position, Position(z=0.25))

    def test_keyboard_releases_and_focus_changes(self) -> None:
        keyboard = Keyboard()
        event = sdl.Event()
        event.keyboard.scancode = Key.W
        event.type = sdl.EVENT_KEY_DOWN
        keyboard._handle(event)
        self.assertTrue(keyboard.held(Key.W))
        event.type = sdl.EVENT_KEY_UP
        keyboard._handle(event)
        self.assertFalse(keyboard.held(Key.W))
        event.type = sdl.EVENT_KEY_DOWN
        keyboard._handle(event)
        event.type = sdl.EVENT_WINDOW_FOCUS_LOST
        keyboard._handle(event)
        self.assertFalse(keyboard.held(Key.W))
