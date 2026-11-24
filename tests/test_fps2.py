from unittest import TestCase
from unittest.mock import patch

from engine.collision import Bounds, Wall
from engine.example.fps2 import level
from engine.example.fps2.gameplay import ENEMY_HEALTH, Game
from engine.geometry import Position


class CombatTests(TestCase):
    def setUp(self) -> None:
        self.enterContext(patch.multiple(level, SPAWN=Position(y=1.5), SPAWN_YAW=0.0, WALLS=(),
                                         ENEMY_SPAWNS=(Position(z=6),), EXIT=Position(z=10)))

    def test_cover_blocks_both_sides_and_player_movement(self) -> None:
        wall = Wall(center=Position(y=1, z=3), bounds=Bounds(width=5, height=2, depth=0.4))
        with patch.object(level, "WALLS", (wall,)):
            game = Game()
            for _ in range(160):
                game.update(0.05, forward=1, fire=True)
            self.assertLess(game.position.z, 2.5)
            self.assertEqual(game.health, 100)
            self.assertEqual(game.enemies[0].health, ENEMY_HEALTH)

    def test_nearest_enemy_absorbs_shot_and_exit_unlocks_after_last_enemy(self) -> None:
        with patch.object(level, "ENEMY_SPAWNS", (Position(z=6), Position(z=4))):
            game = Game()
            game.update(0.01, fire=True)
            self.assertEqual([e.health for e in game.enemies], [60, 30])
            game.update(0.01, fire=True)
            self.assertEqual(game.enemies[1].health, 30)

        game = Game()
        game.position = Position(y=level.SPAWN.y, z=level.EXIT.z)
        game.update(0.01)
        self.assertEqual(game.state, "playing")
        game.reset()
        for _ in range(8):
            game.update(0.05, fire=True)
        self.assertEqual(game.remaining, 0)
        self.assertEqual(game.state, "playing")
        for _ in range(60):
            game.update(0.05, forward=1)
        self.assertEqual(game.state, "won")
        game.reset()
        self.assertEqual((game.remaining, game.position, game.state), (1, level.SPAWN, "playing"))

    def test_incoming_pulse_is_telegraphed_and_can_be_dodged(self) -> None:
        game = Game()
        for _ in range(100):
            game.update(0.05)
            if game.enemies[0].charge_time:
                break
        self.assertGreater(game.enemies[0].charge_time, 0)
        self.assertIsNone(game.enemies[0].pulse)
        for _ in range(35):
            game.update(0.05, sideways=1)
        self.assertEqual(game.health, 100)

    def test_pulses_damage_and_end_the_run(self) -> None:
        game = Game()
        for _ in range(1200):
            game.update(0.05)
            if game.state == "lost":
                break
        self.assertEqual((game.health, game.state), (0, "lost"))
        game.update(0.1, fire=True, forward=1)
        self.assertEqual(game.position, level.SPAWN)
        game.reset()
        self.assertEqual(game.health, 100)
        self.assertIsNone(game.enemies[0].pulse)
