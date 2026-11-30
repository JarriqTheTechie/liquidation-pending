from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.example.sideview.main import ROOT, Sideview
from engine.input import Key
from engine.project import project_manifest
from engine.sideview_battle import Battle


def ticks(game: Sideview, count: int, keys: Callable[[int], tuple[Key, ...]] = lambda _: ()) -> None:
    engine.run_headless(scene=game.manager, controls=game.controls, ticks=count,
                        fixed_step=engine.FixedStep(hz=64),
                        inputs=lambda index: engine.InputFrame(held=frozenset(keys(index))))


class SideviewCombatTests(TestCase):
    def challenge(self, game: Sideview) -> Battle:
        game.controller.teleport(engine.Vec2(278, 206))
        ticks(game, 1, lambda _: (Key.E,))
        self.assertTrue(game.story_player.blocked)
        ticks(game, 1)
        ticks(game, 1, lambda _: (Key.ENTER,))
        ticks(game, 2)
        assert game.battle is not None
        self.assertEqual(game.battle.spec.id, "service-yard-spar")
        self.assertEqual(game.battle.room.id, "service-yard")
        self.assertEqual(game.battle.room.matching("oneway")[0].position.y, 232)
        self.assertEqual(game.battle.room.matching("oneway")[1].position.y, 176)
        return game.battle

    def test_challenge_victory_reveals_log_and_survives_checkpoint(self) -> None:
        def attacks(index: int) -> tuple[Key, ...]:
            if index % 32 == 0:
                return (Key.L,) if index < 128 else (Key.K,)
            return (Key.LEFT_SHIFT,)

        with TemporaryDirectory() as directory:
            save = Path(directory)
            game = Sideview(save_directory=save, resume=False)
            self.assertFalse(game.rules.visible("crew-log"))
            original_scene = game.scene
            battle = self.challenge(game)
            ticks(game, 800, attacks)
            self.assertEqual(battle.result, "player")
            self.assertIsNone(game.battle)
            self.assertIs(game.scene, original_scene)
            self.assertEqual(game.room.id, "platform")
            self.assertTrue(game.rules.runtime.state["variables"]["signals-earned"])
            self.assertTrue(game.rules.visible("crew-log"))
            self.assertEqual(game.story_player.near(engine.Vec2(330, 206)), "Read the crew log")

            restored = Sideview(save_directory=save)
            self.assertTrue(restored.rules.runtime.state["variables"]["signals-earned"])
            self.assertTrue(restored.rules.visible("crew-log"))
            self.assertEqual(restored.story_player.near(engine.Vec2(278, 206)), "Talk to Ivo")

    def test_defeat_returns_to_the_adventure_and_allows_retry(self) -> None:
        with TemporaryDirectory() as directory:
            game = Sideview(save_directory=Path(directory), resume=False)
            battle = self.challenge(game)
            ticks(game, 1600)
            self.assertEqual(battle.result, "rival")
            self.assertIsNone(game.battle)
            self.assertTrue(game.rules.runtime.state["variables"]["spar-lost"])
            self.assertFalse(game.rules.runtime.state["variables"]["signals-earned"])
            self.assertFalse(game.rules.visible("crew-log"))
            self.assertEqual(game.story_player.near(engine.Vec2(278, 206)), "Challenge Ivo")
            rematch = self.challenge(game)
            self.assertEqual(rematch.combat.player.health, rematch.spec.player.health)
            self.assertEqual(rematch.combat.rival.health, rematch.spec.rival.health)

    def test_battle_controller_reaches_both_catwalks(self) -> None:
        with TemporaryDirectory() as directory:
            game = Sideview(save_directory=Path(directory), resume=False)
            game.start_battle("service-yard-spar")
            assert game.battle is not None
            fighter = game.battle.combat.player
            fighter.controller.teleport(engine.Vec2(460, 264))
            ticks(game, 3)
            for platform_top in (232, 176):
                ticks(game, 51, lambda _: (Key.SPACE,))
                self.assertTrue(fighter.controller.grounded)
                self.assertAlmostEqual(fighter.position.y, platform_top - 24)
                ticks(game, 1)

    def test_export_manifest_contains_arena_and_sprites(self) -> None:
        manifest = project_manifest(ROOT)
        self.assertTrue(manifest.complete, manifest.describe(ROOT))
        paths = {item.path.relative_to(ROOT).as_posix() for item in manifest.files}
        self.assertTrue({"levels/service-yard.json", "art/service-yard.svg", "art/courier-spar.png",
                         "art/ivo-spar.png", "art/crew-log.svg"} <= paths)
