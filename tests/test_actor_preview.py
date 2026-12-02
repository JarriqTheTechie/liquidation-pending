from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.actor_preview import actor_preview
from engine.assets import TextureData
from engine.example.bellhop.main import Bellhop
from engine.example.lumenwake_orbital import materialize
from engine.geometry import Color
from engine.room_mechanics import RoomCombat, RoomCombatSpec
from engine.starters import StarterProject


_EXAMPLES = Path(__file__).resolve().parents[1] / "engine" / "example"


class ActorPreviewTests(TestCase):
    def test_combat_slots_match_spawned_actors_and_active_effects(self) -> None:
        spec = RoomCombatSpec.read({
            "combat": {"projectileDamage": 1},
            "enemies": [{"id": "guard", "x": 80, "y": 40},
                        {"id": "guide", "behavior": "escort", "x": 45, "y": 75, "destination": {"x": 95, "y": 70}}],
            "stages": [{"id": "warning", "kind": "attack-telegraph"}],
            "player": {"powerUps": [{"id": "orb", "x": 65, "y": 80, "duration": 1}]},
        })
        assert spec is not None
        scene = engine.Scene()
        player = engine.Sprite(TextureData(width=1, height=1, rgba=b"\xff" * 4))
        scene.add(player, name="player")
        room = RoomCombat(spec, scene, player, "player", engine.Vec2(200, 180), top_down=True, emit=lambda *a, **kw: None)
        room._strike(engine.Vec2(25, 25), None, True)
        guard, guide = room.enemies
        for kind, slot, actual in (
            ("enemy-guard", "graphic", guard.art), ("escort-npc", "graphic", guide.art),
            ("escort-npc", "destination", guide.marker), ("enemy-guard", "warning", guard.warning),
            ("attack-telegraph", "warning", guard.warning), ("power-up", "graphic", room.power_art["orb"]),
            ("melee", "melee", room.swing), ("projectile", "projectile", room.shots[0].sprite),
        ):
            with self.subTest(kind=kind, slot=slot):
                preview = actor_preview(kind, slot, {}, None, None)
                assert isinstance(actual, engine.Sprite) and preview is not None
                self.assertIs(preview.texture, actual.texture)
                self.assertEqual((preview.size, preview.tint, preview.opacity), (actual.size, actual.tint, actual.opacity))
                self.assertTrue(preview.visible)

    def test_coop_and_scene_bound_npcs_use_the_authored_frame(self) -> None:
        root = _EXAMPLES / "depot"
        scene = StarterProject.load(root)._scene("sorting")
        actor = scene.scene.get(scene.scene.entity("player"))
        assert isinstance(actor, engine.Sprite)
        for kind, slot, values, tint in (("local-coop", "player-two", {}, Color(.53, .87, 1.)),
                                      ("enemy-chase", "graphic", {"entity": "player"}, actor.tint)):
            preview = actor_preview(kind, slot, values, root, "sorting")
            assert preview is not None and isinstance(preview.texture, TextureData)
            pixels = scene.scene._sprite_pixels(actor, scene.assets)
            assert isinstance(pixels, TextureData)
            self.assertEqual(preview.texture.rgba, pixels.rgba)
            self.assertEqual((preview.region, preview.size, preview.tint), (actor.region, actor.size, tint))

    def test_checkpoints_and_rigged_player_use_their_starter_visuals(self) -> None:
        self.assertIsNone(actor_preview("checkpoint", "graphic", {}, _EXAMPLES / "depot", "sorting"))
        with TemporaryDirectory() as temp:
            run = Bellhop(root=_EXAMPLES / "bellhop", level_id="rooftops", save_directory=Path(temp), resume=False)
            flag = run.view.flags[0]
            preview = actor_preview("checkpoint", "graphic", {}, _EXAMPLES / "bellhop", "rooftops")
            assert preview is not None
            self.assertIs(preview.texture, flag.texture)
            self.assertEqual(preview.tint, flag.tint)
            orbital = materialize(Path(temp) / "orbital")
            preview = actor_preview("checkpoint", "graphic", {}, orbital, "intake")
            assert preview is not None
            self.assertEqual((preview.texture, preview.size), ("art/seed.svg", engine.Vec2(12, 16)))
            partner = actor_preview("local-coop", "player-two", {}, orbital, "intake")
            marker = actor_preview("local-coop", "player-two", {}, None, None)
            assert partner is not None and marker is not None
            self.assertIs(partner.texture, marker.texture)
