import json
from pathlib import Path
from shutil import copyfile, copytree, ignore_patterns
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.assets import AssetDirectory, TextureData
from engine.coop_mechanics import CoopSpec, RoomCoop
from engine.example.bellhop.main import Bellhop
from engine.example.depot.main import Depot
from engine.example.lumenwake.main import Lumenwake
from engine.geometry import WHITE
from engine.input import Controls, Key
from engine.mesh_builder import AtlasRegion
from engine.room_mechanics import RoomCombat, RoomCombatSpec
from engine.world2d import Vec2


_EXAMPLES = Path(__file__).resolve().parents[1] / "engine" / "example"
_SVG = "lumenwake_orbital/art/seed.svg"
_PNG = "depot/art/parcel.png"


class CombatGraphicsTests(TestCase):
    def setUp(self) -> None:
        world = engine.CollisionWorld2D()
        self.scene = engine.Scene(collision2d=world)
        clip = engine.SpriteClip((engine.SpriteFrame(AtlasRegion(4, 0, 4, 4), .1),))
        self.player = engine.Sprite(TextureData(width=8, height=8, rgba=b"\xff" * 256),
                                    clips={"idle": clip}, initial_clip="idle", size=Vec2(26, 28))
        collider = self.scene.add_collider(self.scene.add(self.player, name="player"), engine.Box2D(10, 10), layer=1, mask=2)
        self.body = engine.TopDownController2D(world, collider)
        self.body.teleport(Vec2(100, 100))
        self.assets = AssetDirectory(_EXAMPLES)

    def test_selected_combat_art_resolves_with_authored_sizes_timing_and_collision(self) -> None:
        spec = RoomCombatSpec.read({"combat": {"meleeDamage": 1, "projectileDamage": 1, "cooldown": .05},
            "enemies": [{"id": "guard", "x": 80, "y": 100, "speed": 0},
                        {"id": "ally", "behavior": "escort", "x": 155, "y": 145, "destination": {"x": 238, "y": 145}},
                        {"id": "bound", "entity": "animated", "x": 60, "y": 180, "speed": 0}],
            "stages": [{"kind": "attack-telegraph", "id": "timing", "windup": .1, "active": .15}],
            "player": {"powerUps": [{"id": "boost", "x": 240, "y": 140, "duration": 1}]}})
        assert spec is not None
        bound = engine.Sprite(self.player.texture, clips=self.player.clips, initial_clip="idle", size=Vec2(32, 32))
        self.scene.add(bound, name="animated")
        warning_fallback = self.assets.texture(_PNG)
        game = RoomCombat(spec, self.scene, self.player, "player", Vec2(600, 300), top_down=True,
            emit=lambda *a, **kw: None, graphics={"guard": _SVG, "ally": _PNG, "bound": _SVG, "boost": _PNG,
                "@melee": _SVG, "@projectile": _PNG, "@warning": warning_fallback,
                "guard/warning": _SVG, "ally/destination": _SVG})
        guard, ally, bound_enemy = game.enemies
        self.assertIs(bound_enemy.art, bound)
        self.assertEqual(bound.clip_name, "idle")
        self.assertIs(bound.texture, self.player.texture)
        assert isinstance(guard.art, engine.Sprite) and isinstance(ally.art, engine.Sprite)
        assert guard.warning is not None and ally.marker is not None
        assert bound_enemy.warning is not None
        self.assertIs(bound_enemy.warning.texture, warning_fallback)
        for sprite, path in [(guard.art, _SVG), (ally.art, _PNG), (ally.marker, _SVG), (guard.warning, _SVG),
                             (game.power_art["boost"], _PNG), (game.swing, _SVG)]:
            self.assertEqual((sprite.texture, sprite.tint), (path, WHITE))
        self.assertIsInstance(self.scene._sprite_pixels(guard.art, self.assets), engine.VectorArtwork)
        self.assertIsInstance(self.scene._sprite_pixels(ally.art, self.assets), TextureData)
        self.assertEqual(guard.body.shape, engine.Box2D(20, 20))
        controls = Controls()
        engine.InputFrame(held=frozenset({Key.K})).apply(controls)
        game.step(.05, controls, self.body, Vec2(5, 5), facing="right", spawn=self.body.position)
        self.assertTrue(guard.warning.visible)
        self.assertEqual(guard.warning.size, Vec2(12, 10))
        self.assertEqual((game.shots[0].sprite.texture, game.shots[0].sprite.tint), (_PNG, WHITE))
        self.assertEqual(game.shots[0].damage, 1)
        engine.InputFrame(held=frozenset({Key.J})).apply(controls)
        game.step(.06, controls, self.body, Vec2(5, 5), facing="right", spawn=self.body.position)
        self.assertEqual((guard.warning.size, guard.warning.tint), (Vec2(16, 14), WHITE))
        self.assertTrue(game.swing.visible)
        self.assertEqual(game.health, 4)
        self.scene._preflight(self.assets)
        self.body.teleport(Vec2(240, 140))
        game.step(.3, controls, self.body, Vec2(5, 5), facing="right", spawn=self.body.position)
        self.assertFalse(game.power_art["boost"].visible)
        self.assertFalse(guard.warning.visible)

    def test_coop_override_uses_complete_standalone_art_and_original_body(self) -> None:
        spec = CoopSpec("coop", "shared", 8, .6, 46)
        artwork = self.assets.artwork(_SVG)
        coop = RoomCoop(spec, self.scene, self.body, self.player, 1, Vec2(600, 300), lambda *a, **kw: None,
                        joined=True, graphics={"@player-two": artwork})
        assert coop.second is not None
        self.assertEqual(coop.second.collider.shape, self.body.collider.shape)
        self.assertEqual((coop.art.texture, coop.art.size, coop.art.tint), (artwork, self.player.size, WHITE))
        self.assertIsNone(coop.art.region)
        self.assertFalse(coop.art.clips)
        self.assertTrue(coop.art.visible)
        self.assertEqual(self.player.clip_name, "idle")
        self.scene._preflight(self.assets)

    def test_coop_keeps_animated_player_clone_with_no_selection(self) -> None:
        coop = RoomCoop(CoopSpec("coop", "shared", 8, .6, 46), self.scene, self.body, self.player, 1, Vec2(600, 300),
                        lambda *a, **kw: None)
        self.assertIs(coop.art.texture, self.player.texture)
        self.assertEqual((coop.art.region, coop.art.clip_name), (self.player.region, "idle"))
        self.assertFalse(coop.art.visible)

    def test_checkpoint_art_resolves_from_the_project_and_activates_in_each_starter(self) -> None:
        for starter, level, runner in (("bellhop","rooftops",Bellhop), ("lumenwake","intake",Lumenwake), ("depot","dispatch",Depot)):
            with self.subTest(starter=starter), TemporaryDirectory() as tmp:
                root = Path(tmp)/"project"
                copytree(_EXAMPLES/starter, root, ignore=ignore_patterns("__pycache__"))
                copytree(_EXAMPLES/starter, root/"scene-assets", ignore=ignore_patterns("__pycache__", "*.py", "levels"))
                copyfile(_EXAMPLES/_SVG, root/"art"/"custom-checkpoint.svg")
                level_path = root/"levels"/(level+".json")
                doc = json.loads(level_path.read_bytes())
                checkpoint = next((item for item in doc["objects"] if item["kind"] == "checkpoint"), None)
                if checkpoint is None:
                    checkpoint = {"kind": "checkpoint", "id": "dispatch-flag", "x": 90, "y": 136}
                    doc["objects"].append(checkpoint)
                doc["asset_root"] = "../scene-assets"
                doc["mechanics"] = {"graphics": {checkpoint["id"]: "art/custom-checkpoint.svg"}}
                level_path.write_text(json.dumps(doc))
                run = runner(root=root, level_id=level, save_directory=Path(tmp)/"saves", resume=False)
                sprite = run.scene.get(run.scene.entity(checkpoint["id"]))
                assert isinstance(sprite, engine.Sprite)
                self.assertIsInstance(sprite.texture, engine.VectorArtwork)
                self.assertEqual((sprite.tint, sprite.opacity), (WHITE, .75))
                point = Vec2(checkpoint["x"], checkpoint["y"])
                if isinstance(run, Depot):
                    run.controller.teleport(point)
                else:
                    run.game.controller.teleport(point - Vec2(0, 16))
                engine.run_headless(scene=run.manager, controls=run.controls, ticks=3)
                self.assertEqual(sprite.opacity, 1.)
