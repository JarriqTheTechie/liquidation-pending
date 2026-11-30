"""An authored controller has the same decision, events and clip clock for frames and bones."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase

import engine
from engine.project import discover
from tests.test_asset_reload import png


class ControllerTests(TestCase):
    def setUp(self) -> None:
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        (self.root / "body.png").write_bytes(png(128))
        self.file = self.root / "controller.json"
        self.room = self.root / "room.json"
        self.graph: dict[str, Any] = {
            "version": 1, "initial": "idle", "states": {"idle": "Idle", "walk": "Walk", "land": "Land"},
            "inputs": {"speed": "number"}, "events": ["landed"],
            "transitions": [
                {"id": "touch-down", "from": "*", "to": "land", "event": "landed", "restart": True},
                {"id": "land-end", "from": "land", "to": "idle", "finished": True},
                {"id": "start-walk", "from": "idle", "to": "walk",
                 "conditions": [{"input": "speed", "op": ">", "value": 0}]},
                {"id": "stop", "from": "walk", "to": "idle",
                 "conditions": [{"input": "speed", "op": "==", "value": 0}]},
            ]}
        self.file.write_text(json.dumps(self.graph))
        clips = self.graph["states"].values()
        rig = {"version": 1, "bones": [{"id": "root"}],
               "parts": [{"id": "body", "bone": "root", "texture": "body.png"}],
               "clips": {k: {"duration": .1, "loop": k != "Land", "tracks": {}} for k in clips}}
        (self.root / "rig.json").write_text(json.dumps(rig))
        frame = {"region": {"x": 0, "y": 0, "width": 1, "height": 1}, "seconds": .1}
        self.doc = {"version": 16, "asset_root": ".", "world2d": {"transforms": [{}, {}], "entities": [
            {"kind": "sprite", "name": "frames", "animation_controller": self.file.name, "transform": 0,
             "texture": "body.png", "clips": {k: {"frames": [frame], "loop": k != "Land"} for k in clips}},
            {"kind": "rig", "name": "bones", "animation_controller": self.file.name,
             "transform": 1, "rig": "rig.json"}]}}
        self.room.write_text(json.dumps(self.doc))

    def test_placement_instances_priority_restart_and_fixed_tick_clip_completion(self) -> None:
        level = engine.load_scene(self.room)
        for name in ("frames", "bones"):
            with self.subTest(name=name):
                actor = level.scene.get(level.scene.entity(name))
                assert isinstance(actor, (engine.Sprite, engine.CutoutRig))
                graph = actor.animation_controller
                assert graph is not None
                self.assertEqual((graph.tick, graph.state, graph.path), (0, "idle", Path("controller.json")))
                traces: list[dict[str, Any]] = []
                graph.on_transition = traces.append
                events: list[str] = []
                actor.on_clip_event = lambda event, *_: events.append(event)
                # Both triggers match: the first authored transition wins.
                graph.step({"speed": 2}, events=["landed"])
                self.assertEqual((graph.state, actor.clip_name), ("land", "Land"))
                self.assertEqual(traces[-1]["id"], "touch-down")
                self.assertIn("landed", traces[-1]["reason"])
                level.scene._advance_animations(.05)
                actor.pause()
                self.assertIsNone(graph.step())
                self.assertFalse(actor.clip_finished)
                actor.resume()
                graph.step(events=["landed"])
                self.assertIn("clip.interrupted", events)
                level.scene._advance_animations(.075)
                self.assertIsNone(graph.step())
                level.scene._advance_animations(.025)
                self.assertTrue(actor.clip_finished)
                graph.step()
                self.assertEqual(graph.state, "idle")
                self.assertTrue(traces[-1]["finished"])
                self.assertEqual(traces[-1]["events"], [])
                # The standing input persists. Another step is needed for the next edge.
                graph.step()
                self.assertEqual((graph.state, graph.tick, len(traces)), ("walk", 6, 4))
                self.assertEqual(traces[0]["inputs"]["speed"], 2)

    def test_preview_explains_holds_and_uses_the_runtime_decision(self) -> None:
        level = engine.load_scene(self.room)
        actor = level.scene.get(level.scene.entity("frames"))
        assert isinstance(actor, engine.Sprite) and actor.animation_controller is not None
        graph = actor.animation_controller
        for speed in (0, 1, -1, 0):
            preview = engine.preview_animation_transition(self.graph, actor.clips, graph.state, {"speed": speed})
            trace = graph.step({"speed": speed})
            self.assertEqual((preview["state"], preview["clip"]), (graph.state, actor.clip_name))
            self.assertEqual(preview["transition"], trace["id"] if trace else None)
            if trace:
                self.assertEqual(preview["reason"], trace["reason"])
            else:
                self.assertIn("speed", preview["reason"])
        snapshot = (graph.tick, graph.state, dict(graph.inputs))
        for values, pulses in [({"speed": True}, []), ({"bogus": 3}, []), ({"speed": .2}, ["unknown"])]:
            with self.subTest(values=values, pulses=pulses), self.assertRaises(ValueError):
                graph.step(values, pulses)
            self.assertEqual((graph.tick, graph.state, dict(graph.inputs)), snapshot)

    def test_asset_discovery_authoring_roundtrip_and_missing_paths(self) -> None:
        original = engine.load_scene(self.room)
        actor = original.scene.get(original.scene.entity("frames"))
        assert isinstance(actor, engine.Sprite) and actor.animation_controller is not None
        actor.animation_controller.step({"speed": 3})
        saved = self.root / "saved.json"
        engine.save_scene(saved, original)
        loaded = engine.load_scene(saved)
        restored = loaded.scene.get(loaded.scene.entity("frames"))
        assert isinstance(restored, engine.Sprite) and restored.animation_controller is not None
        self.assertEqual((restored.clip_name, restored.animation_controller.tick), ("Idle", 0))
        manifest = discover([self.room], project=self.root)
        self.assertTrue(manifest.complete)
        asset = next(entry for entry in manifest.files if entry.path == self.file)
        self.assertEqual(len(asset.references), 2)
        self.file.unlink()
        self.assertFalse(discover([self.room], project=self.root).complete)
        original_bytes = saved.read_bytes()
        with self.assertRaisesRegex(ValueError, "controller.json"):
            engine.save_scene(saved, original)
        self.assertEqual(saved.read_bytes(), original_bytes)
        with self.assertRaisesRegex(ValueError, "controller.json"):
            engine.load_scene(saved)

    def test_invalid_graph_references_and_comparisons(self) -> None:
        edge = {"id": "bad", "from": "*", "to": "land"}
        problems = [
            ({"initial": "missing"}, "initial state"),
            ({"states": {"idle": "deleted"}}, "missing clip"),
            ({"transitions": [edge, edge]}, "Duplicate transition"),
            ({"transitions": [{**edge, "from": "missing"}]}, "declared states"),
            ({"transitions": [{**edge, "event": "jumped"}]}, "unknown event"),
            ({"transitions": [{**edge, "finished": 1}]}, "boolean"),
            ({"transitions": [{**edge, "conditions": [{"input": "speed", "op": "==", "value": True}]}]}, "finite number"),
            ({"inputs": {"speed": "bool"}, "transitions": [{**edge, "conditions": [
                {"input": "speed", "op": "<", "value": True}]}]}, "comparison"),
        ]
        for change, error in problems:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, error):
                engine.validate_animation_controller(self.graph | change, ("Idle", "Walk", "Land"))
