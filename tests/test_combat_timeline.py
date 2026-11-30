import json
from pathlib import Path
from unittest import TestCase

import engine
from engine.combat2d import CombatInput
from engine.combat_timeline import COMBAT_HZ, CombatTimeline
from engine.platformfighter_game import FighterGame
from engine.project import project_manifest
from engine.rule_assets import load_rule_rooms
from engine.starters import RoomSession, StarterProject
from engine.story import Story
from engine.world2d import Vec2


ROOT = Path(__file__).resolve().parents[1] / "engine/example/grounded_fighter"


class TestCombatTimeline(TestCase):
    def test_ordered_single_tick_poses_and_bounds(self) -> None:
        rows = [{"phase": phase, "ticks": 1, "pose": pose} for pose, phase in enumerate(
            ("startup", "active", "recovery"))]
        timeline = CombatTimeline.read(rows, "strike")
        self.assertEqual(timeline.ticks, 3)
        self.assertEqual([timeline.at_seconds(tick / COMBAT_HZ).pose for tick in range(3)], [0, 1, 2])
        self.assertEqual([segment.pose for segment in timeline.crossed_seconds(1 / COMBAT_HZ, 2 / COMBAT_HZ)], [1])
        self.assertEqual(timeline.at_tick(0).hurtboxes, None)
        with self.assertRaisesRegex(ValueError, "before active"):
            CombatTimeline.read([rows[1], rows[0]], "strike")

    def test_authored_sample_registers_pose_and_contact_in_both_directions(self) -> None:
        for sign in (1, -1):
            with self.subTest(facing=sign):
                game = FighterGame(ROOT, "training")
                assert game.session is not None
                battle = game.session.battle
                player, rival = battle.combat.player, battle.combat.rival
                player.controller.teleport(Vec2(320, 280))
                rival.controller.teleport(Vec2(320 + sign * 36, 280))
                actor = battle.player_sprite
                assert isinstance(actor, engine.Sprite)
                for tick in range(8):
                    events = battle.step(1 / COMBAT_HZ, CombatInput(attack=tick == 0), rival_input=CombatInput())
                    if any(event.name == "damage.dealt" for event in events):
                        self.assertEqual(actor.frame_index, 1)
                        self.assertEqual(actor.flip_x, sign < 0)
                        self.assertEqual(actor.region, actor.clips["palm"].frames[1].region)
                        self.assertEqual(battle.combat.hitstop, 3 / COMBAT_HZ)
                        for _ in range(3):
                            battle.step(1 / COMBAT_HZ, CombatInput(), rival_input=CombatInput())
                            self.assertEqual(actor.frame_index, 1)
                        break
                else:
                    self.fail("The authored active pose did not land its hit")

    def test_timeline_sound_is_exported_and_bad_pose_is_rejected(self) -> None:
        project = StarterProject.load(ROOT)
        data = json.loads((ROOT / "story.json").read_bytes())
        config = json.loads((ROOT / "game.json").read_bytes())
        rules = json.loads((ROOT / "rules.json").read_bytes())
        manifest = project_manifest(ROOT)
        self.assertTrue(manifest.complete)
        self.assertIn(ROOT / "sound/palm.wav", [item.path for item in manifest.files])
        data["combat"]["fighters"]["tess"]["moves"]["palm"]["timeline"][1]["pose"] = 999
        with self.assertRaisesRegex(ValueError, "drawing outside player/palm"):
            Story.read(data, ROOT, RoomSession(project).courses, load_rule_rooms(ROOT, config), rules)
