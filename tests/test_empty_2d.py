import json
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.example.empty_2d.main import ROOT, RoomGame
from engine.input import Key
from engine.rule_catalog import action_catalog
from engine.rule_validation import empty_rules, room_objects
from engine.starters import starter_catalog, validate_project


class EmptyRoomTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = copytree(ROOT, Path(temp.name) / "project")
        self.room_file = self.root / "levels" / "room.json"

    def test_empty_room_runs_without_entities_and_is_separate_from_starter_picker(self):
        project = validate_project(self.root)
        self.assertEqual(project.art, {})
        self.assertEqual(project.start_level, "room")
        self.assertNotIn("empty-2d", [item["id"] for item in starter_catalog()])
        game = RoomGame(self.root, resume=False)
        engine.run_headless(scene=game.manager, controls=game.controls, ticks=16)
        self.assertEqual(game.scene.entities, ())
        self.assertIsNone(game.controller)
        self.assertEqual(room_objects({"room": json.loads(self.room_file.read_bytes())}, "empty-2d"), {})
        self.assertIn("sprite.fade", {row["id"] for row in action_catalog(starter="empty-2d")})

    def test_room_events_fire_in_a_room_without_a_player(self):
        rules = empty_rules()
        rules["rules"].append({"id": "welcome", "name": "Welcome", "when": {"event": "room.entered"},
                               "then": [{"type": "message.show", "value": "Room opened"}]})
        (self.root / "rules.json").write_text(json.dumps(rules), encoding="utf-8")
        config_file = self.root / "game.json"
        config = json.loads(config_file.read_bytes())
        config_file.write_text(json.dumps({**config, "rules": "rules.json"}), encoding="utf-8")
        game = RoomGame(self.root, resume=False)
        engine.run_headless(scene=game.manager, controls=game.controls, ticks=4)
        self.assertTrue(any(e["event"] == "room.entered" and e.get("matched") for e in game.rules.runtime.trace))

    def test_first_placed_sprite_can_become_the_player_without_a_spawn_or_clips(self):
        room = json.loads(self.room_file.read_bytes())
        room["world2d"] = {
            "transforms": [{"position": {"x": 28, "y": 40}}],
            "entities": [{"kind": "sprite", "name": "Danny", "transform": 0, "texture": "art/first.png",
                          "size": {"x": 16, "y": 16}, "motion": {"mode": "top-down", "input": "player"}}],
        }
        self.room_file.write_text(json.dumps(room), encoding="utf-8")
        (self.root / "art").mkdir(exist_ok=True)
        copyfile(ROOT.parent / "depot" / "art" / "crate.png", self.root / "art" / "first.png")
        validate_project(self.root)
        game = RoomGame(self.root, resume=False)
        self.assertEqual(game.rules.actor_id, "Danny")
        self.assertEqual(game.catalog_position(), engine.Vec2(28, 40))
        engine.run_headless(scene=game.manager, controls=game.controls, ticks=12,
                            inputs=lambda _: engine.InputFrame(held=frozenset({Key.RIGHT})))
        self.assertGreater(game.catalog_position().x, 28)
        self.assertEqual(game.catalog_position().y, 40)
        engine.run_headless(scene=game.manager, controls=game.controls, ticks=12,
                            inputs=lambda _: engine.InputFrame(held=frozenset({Key.UP})))
        self.assertLess(game.catalog_position().y, 40)

        config_file = self.root / "game.json"
        config = json.loads(config_file.read_bytes())
        platformer = json.loads((ROOT.parent / "bellhop" / "game.json").read_bytes())
        config.update(movementFamily="platformer", movementPresets={"Default": platformer["movementPresets"]["Bellhop"]})
        config_file.write_text(json.dumps(config), encoding="utf-8")
        room["world2d"]["entities"][0]["motion"]["mode"] = "platformer"
        room["objects"] = [{"id": "floor", "kind": "solid", "x": 0, "y": 56, "width": 160, "height": 16}]
        self.room_file.write_text(json.dumps(room), encoding="utf-8")
        game = RoomGame(self.root, resume=False)
        engine.run_headless(scene=game.manager, controls=game.controls, ticks=30)
        floor = game.catalog_position().y
        self.assertTrue(game.controller.grounded)
        engine.run_headless(scene=game.manager, controls=game.controls, ticks=8,
                            inputs=lambda _: engine.InputFrame(held=frozenset({Key.SPACE})))
        self.assertLess(game.catalog_position().y, floor)
        engine.run_headless(scene=game.manager, controls=game.controls, ticks=90)
        self.assertAlmostEqual(game.catalog_position().y, floor)
        self.assertTrue(game.controller.grounded)
