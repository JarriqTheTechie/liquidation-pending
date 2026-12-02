import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.example.sideview_action.main import ROOT, Sideview
from engine.input import GamepadButton, Key, MouseButton, Stick
from engine.project import project_manifest


ROOM = "signal-workshop"


class SignalWorkshopTests(TestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.saves = Path(folder.name)
        self.game = Sideview(level_id=ROOM, save_directory=self.saves)

    def advance(self, count: int = 1, *held: Key | GamepadButton | MouseButton,
                pointer: engine.Vec2 | None = None) -> None:
        game = self.game
        point = game.scene.camera2d.world_to_screen(pointer, game.scene.viewport) if pointer else None
        frame = engine.InputFrame(held=frozenset(held), pointer=point)
        engine.run_headless(scene=game.manager, controls=game.controls, ticks=count, inputs=lambda _: frame,
                            fixed_step=engine.FixedStep(hz=64))

    def press(self, button: Key | GamepadButton | MouseButton, pointer: engine.Vec2 | None = None) -> None:
        self.advance()
        self.advance(1, button, pointer=pointer)

    def test_paths_cross_only_at_markers_and_preserve_depth_after_loading(self) -> None:
        game = self.game
        self.press(Key.E)
        self.assertIsNone(game.crossing)
        self.assertEqual(game.active_path, "near")
        game.controller.teleport(engine.Vec2(274, 258))
        self.press(GamepadButton.WEST)
        self.assertIsNotNone(game.crossing)
        self.advance(16, Key.RIGHT, Key.F)
        self.assertIsNotNone(game.crossing)
        self.assertEqual(game.shooter.magazine, 3)
        self.assertNotEqual(game.player.render_offset, engine.Vec2())
        self.advance(32, GamepadButton.WEST)
        self.assertIsNone(game.crossing)
        self.assertEqual(game.active_path, "far")
        self.assertAlmostEqual(game.controller.position.x, 330)
        self.assertAlmostEqual(game.controller.position.y, 187, delta=0.1)
        pier = game.scene.get(game.scene.entity("gantry-pier"))
        self.assertLess(game.player.layer, pier.layer)
        restored = Sideview(save_directory=self.saves)
        self.assertEqual(restored.room.id, ROOM)
        self.assertEqual(restored.active_path, "far")
        game.controller.teleport(engine.Vec2(583, 187))
        self.press(Key.E)
        self.advance(40)
        self.assertEqual(game.active_path, "near")
        self.assertAlmostEqual(game.controller.position.x, 635)
        self.assertGreater(game.player.layer, pier.layer)

    def test_reassigned_fire_aims_with_the_device_that_fired(self) -> None:
        root = copytree(ROOT, self.saves / "project")
        manifest = root / "game.json"
        config = json.loads(manifest.read_bytes())
        config["mechanicBindings"] = {"fire": {"keys": ["O"], "gamepad": ["EAST"]},
                                     "reload": {"keys": ["Y"]}, "move.right": {"keys": ["I"]}}
        manifest.write_text(json.dumps(config))
        self.game = Sideview(root, level_id=ROOM, save_directory=self.saves, resume=False)
        shooter = self.game.shooter
        target = engine.Vec2(485, 184)
        self.press(GamepadButton.RIGHT_SHOULDER)
        self.press(Key.F)
        self.assertEqual(shooter.magazine, 3)
        self.press(MouseButton.LEFT, target)
        self.assertLess(shooter.last_shot.end.y, shooter.last_shot.start.y)
        self.advance(18)
        self.advance(1, MouseButton.RIGHT, Key.O, pointer=target)
        self.assertAlmostEqual(shooter.last_shot.end.y, shooter.last_shot.start.y)
        self.advance(18)
        frame = engine.InputFrame(held=frozenset({GamepadButton.EAST}), right_stick=Stick(-1., 0.))
        engine.run_headless(scene=self.game.manager, controls=self.game.controls, ticks=1, inputs=lambda _: frame)
        self.assertLess(shooter.last_shot.end.x, shooter.last_shot.start.x)
        self.press(Key.R)
        self.assertEqual(shooter.reload_remaining, 0)
        self.press(Key.Y)
        self.assertGreater(shooter.reload_remaining, 0)
        start = self.game.controller.position.x
        self.advance(5, Key.RIGHT)
        self.assertEqual(self.game.controller.position.x, start)
        self.advance(5, Key.I)
        self.assertGreater(self.game.controller.position.x, start)
        for hint in ("[I] Right", "[O] Fire", "[Y] Reload"):
            self.assertIn(hint, self.game.prompt.text)

    def test_instant_shots_stop_at_the_nearest_target_or_wall_and_respect_depth(self) -> None:
        game = self.game
        shooter = game.shooter
        self.press(Key.F)
        self.assertEqual((shooter.last_shot.kind, shooter.last_shot.hit), ("target", "west-lamp"))
        self.assertFalse(game.scene.get(game.scene.entity("west-signal")).visible)
        self.assertEqual(shooter.magazine, 2)
        self.advance(18)
        self.press(GamepadButton.RIGHT_SHOULDER)
        self.assertEqual(shooter.last_shot.kind, "wall")
        self.assertAlmostEqual(shooter.last_shot.end.x, 441)
        self.assertTrue(game.scene.get(game.scene.entity("east-signal")).visible)
        self.advance(18)
        self.press(MouseButton.LEFT, engine.Vec2(485, 184))
        self.assertNotEqual(shooter.last_shot.hit, "loft-lamp")
        self.assertGreater(shooter.last_shot.start.y, shooter.last_shot.end.y)
        self.assertEqual(shooter.magazine, 0)
        self.advance(18)
        self.press(Key.F)
        self.assertEqual((shooter.magazine, shooter.reserve), (0, 6))
        self.press(Key.R)
        self.assertGreater(shooter.reload_remaining, 0)
        self.advance(60)
        self.assertEqual((shooter.magazine, shooter.reserve), (3, 3))
        game.controller.teleport(engine.Vec2(274, 258))
        self.press(Key.E)
        self.advance(40)
        self.press(Key.F)
        self.assertEqual(shooter.last_shot.hit, "loft-lamp")
        self.assertTrue(game.scene.get(game.scene.entity("loft-signal")).visible)
        self.advance(18)
        self.press(Key.F)
        self.assertFalse(game.scene.get(game.scene.entity("loft-signal")).visible)
        game.controller.teleport(engine.Vec2(413, 187))
        self.press(GamepadButton.WEST)
        self.assertEqual(shooter.reserve, 6)
        self.assertFalse(game.scene.get(game.scene.entity("cell-case")).visible)
        self.press(Key.E)
        self.assertEqual(shooter.reserve, 6)
        # Complete another crossing to save through the same checkpoint used during play.
        game.controller.teleport(engine.Vec2(583, 187))
        self.press(Key.E)
        self.advance(40)
        restored = Sideview(save_directory=self.saves)
        self.assertEqual(restored.shooter.magazine, 1)
        self.assertEqual(restored.shooter.reserve, 6)
        self.assertFalse(restored.scene.get(restored.scene.entity("loft-signal")).visible)
        self.assertFalse(restored.scene.get(restored.scene.entity("cell-case")).visible)

    def test_original_campaign_start_and_packaged_workshop_art(self) -> None:
        game = Sideview(save_directory=self.saves, resume=False)
        self.assertEqual(game.room.id, "platform")
        self.assertIsNone(game.shooter.room)
        manifest = project_manifest(ROOT)
        self.assertTrue(manifest.complete, manifest.describe(ROOT))
        assets = {entry.path.relative_to(ROOT).as_posix() for entry in manifest.files}
        self.assertTrue({"levels/signal-workshop.json", "art/gantry-pier.svg", "art/signal-workshop.svg",
                         "art/signal-target.svg", "art/signal-cells.svg"} <= assets)
