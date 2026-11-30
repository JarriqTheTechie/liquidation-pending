from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.example.sideview_action.main import Sideview
from engine.input import Key
from tests.test_sideview_combat import ticks


class SideviewActionTests(TestCase):
    def test_harbor_trial_unlocks_the_signal_house_and_saves_the_result(self) -> None:
        with TemporaryDirectory() as directory:
            save = Path(directory)
            game = Sideview(save_directory=save, resume=False)
            game.controller.teleport(engine.Vec2(890, 206))
            ticks(game, 1, lambda _: (Key.E,))
            self.assertEqual(game.room.id, "platform")
            self.assertFalse(game.rules.runtime.is_unlocked("platform", "to-waiting"))

            game.controller.teleport(engine.Vec2(278, 206))
            ticks(game, 1)
            ticks(game, 1, lambda _: (Key.E,))
            ticks(game, 1)
            ticks(game, 1, lambda _: (Key.ENTER,))
            ticks(game, 2)
            battle = game.battle
            self.assertIsNotNone(battle)
            assert battle is not None
            self.assertEqual(battle.spec.id, "harbor-trial")

            def attacks(tick: int) -> tuple[Key, ...]:
                if tick % 32 == 0:
                    return (Key.L,) if tick < 128 else (Key.K,)
                return (Key.LEFT_SHIFT,)

            ticks(game, 800, attacks)
            self.assertEqual(battle.result, "player")
            self.assertIsNone(game.battle)
            restored = Sideview(save_directory=save)
            self.assertTrue(restored.rules.runtime.state["variables"]["signals-earned"])
            self.assertTrue(restored.rules.runtime.is_unlocked("platform", "to-waiting"))
            restored.controller.teleport(engine.Vec2(890, 206))
            ticks(restored, 1, lambda _: (Key.E,))
            self.assertEqual(restored.room.id, "waiting")
