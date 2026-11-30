"""Rig authoring data survives scene export and drives deterministic fixed-tick animation."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase

import engine
from engine.project import discover
from engine.rule_assets import load_rule_rooms
from engine.rules import diagnose, empty_rules
from tests.test_asset_reload import png


class CutoutTests(TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.asset = self.root / "iris.json"
        self.room = self.root / "room.json"
        self.room.write_text(json.dumps({"version": 15, "asset_root": ".", "world2d": {
            "art_profile": "hand-painted", "transforms": [{"position": {"x": 10, "y": 20}}, {}],
            "entities": [{"kind": "rig", "rig": "iris.json", "name": "iris", "transform": 0,
                          "initial_clip": "open", "sampling": "nearest"},
                         {"kind": "rig", "rig": "iris.json", "name": "second", "transform": 1}]}}))
        self.doc: dict[str, Any] = {"version": 1, "bones": [{"id": "leaf", "parent": "hinge",
            "position": {"x": 5, "y": 0}}, {"id": "hinge"}],
            "parts": [{"id": "leaf", "bone": "leaf", "texture": "paint.png", "layer": 1}],
            "clips": {"open": {"duration": 1, "loop": False, "tracks": {"hinge": [
                {"time": 0, "rotation_degrees": 350}, {"time": 1, "rotation_degrees": 10}]}},
                "rest": {"duration": .25, "loop": True, "tracks": {}}}}
        self.asset.write_text(json.dumps(self.doc))
        (self.root / "paint.png").write_bytes(png(10))

    def test_reusable_rig_pivots_playback_round_trip_and_manifest(self) -> None:
        level = engine.load_scene(self.room, required_clips=[("iris", "open")])
        scene = level.scene
        rig = scene.get(scene.entity("iris"))
        second = scene.get(scene.entity("second"))
        assert isinstance(rig, engine.CutoutRig) and isinstance(second, engine.CutoutRig)
        self.assertEqual(scene.art_profile, "hand-painted")
        self.assertEqual(rig.parts["leaf"].sampling, "nearest")
        events = []
        rig.on_clip_event = lambda event, clip, frame, marker: events.append(event)
        scene._advance_animations(.5)
        world = rig.parts["leaf"].transform.transform_point(engine.Vec2())
        self.assertAlmostEqual(world.x, 15)
        self.assertAlmostEqual(world.y, 20)
        self.assertEqual(second.bones["hinge"].rotation_degrees, 0)
        root_matrix = rig.transform.world_matrix()
        rig.flip_x = True
        self.assertAlmostEqual(rig.parts["leaf"].transform.transform_point(engine.Vec2()).x, 5)
        self.assertEqual(rig.transform.world_matrix(), root_matrix)
        rig.play("open")
        self.assertEqual(rig.time, .5)
        scene._advance_animations(.5)
        self.assertEqual(events, ["clip.finished"])
        self.assertFalse(rig.playing)
        rig.play("rest")
        self.assertEqual(rig.bones["hinge"].rotation_degrees, 0)
        scene._advance_animations(.5)
        self.assertEqual(events[-2:], ["clip.looped", "clip.looped"])
        rig.visible, rig.layer = False, -4
        self.assertFalse(rig.parts["leaf"].visible)
        self.assertEqual(rig.parts["leaf"].layer, -3)
        saved = self.root / "saved.json"
        engine.save_scene(saved, level)
        copy = engine.load_scene(saved).scene
        loaded = copy.get(copy.entity("iris"))
        assert isinstance(loaded, engine.CutoutRig)
        self.assertTrue(loaded.flip_x)
        self.assertEqual((copy.art_profile, loaded.visible, loaded.layer, loaded.clip_name),
                         ("hand-painted", False, -4, "open"))
        manifest = discover([saved], project=self.root)
        self.assertEqual({f.path.name for f in manifest.files}, {"paint.png", "iris.json", "saved.json"})
        (self.root / "paint.png").unlink()
        self.assertFalse(discover([saved], project=self.root).complete)

    def test_invalid_bones_and_timelines(self) -> None:
        for field, value, error in [
            ("bones", [{"id": "a", "parent": "b"}, {"id": "b", "parent": "a"}], "cycle"),
            ("parts", [{"id": "part", "bone": "missing", "texture": "leaf.png"}], "missing"),
            ("parts", [{"id": "part", "bone": "leaf", "texture": "../external.png"}], "relative"),
            ("clips", {"x": {"duration": 1, "tracks": {"leaf": [{"time": 1}, {"time": 0}]}}}, "increase")]:
            with self.subTest(field=field):
                self.asset.write_text(json.dumps({**self.doc, field: value}))
                with self.assertRaisesRegex(ValueError, error):
                    engine.load_scene(self.room)

    def test_project_rule_clip_references_resolve_against_the_rig_asset(self) -> None:
        rooms = load_rule_rooms(self.root, {"levels": [{"id": "garden", "path": "room.json"}]})
        sheet = empty_rules()
        action = {"type": "clip.play", "target": "garden/iris", "value": "open"}
        sheet["rules"] = [{"id": "animate", "name": "Animate", "when": {"event": "game.ready"},
                           "then": [action]}]
        self.assertFalse(diagnose(sheet, rooms))
        action["value"] = "deleted"
        self.assertTrue(any("Clip does not exist" in p["message"] for p in diagnose(sheet, rooms)))
