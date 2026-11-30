"""Studio-authored controllers in the two starter gameplay loops."""

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import engine
from engine.example.bellhop.main import Bellhop
from engine.example.depot.main import Depot
from engine.input import Key
from engine.rule_debug import RuleDebugger


class StarterAnimationTests(TestCase):
    def test_subset_of_movement_inputs_drives_both_starters_and_the_live_trace(self) -> None:
        templates = Path(__file__).resolve().parents[1] / "engine/example"
        graph = {"version": 1, "initial": "rest", "inputs": {"speed": "number"}, "events": [],
                 "states": {"rest": "idle", "moving": "walk"},
                 "transitions": [{"id": "motion", "from": "rest", "to": "moving",
                                  "conditions": [{"input": "speed", "op": ">", "value": 2}]}]}
        with TemporaryDirectory() as tmp:
            for starter, actor in (("bellhop", "courier"), ("depot", "player")):
                with self.subTest(starter=starter):
                    root = shutil.copytree(templates / starter, Path(tmp) / starter)
                    (root / "motion.json").write_text(json.dumps(graph), encoding="utf-8")
                    config = json.loads((root / "game.json").read_bytes())
                    row = next(r for r in config["levels"] if r["id"] == config["startLevel"])
                    room = root / row["path"]
                    doc = json.loads(room.read_bytes())
                    entity = next(n for n in doc["world2d"]["entities"] if n.get("name") == actor)
                    entity["animation_controller"] = "motion.json"
                    doc["version"] = 16
                    room.write_text(json.dumps(doc), encoding="utf-8")
                    with patch.object(RuleDebugger, "from_environment") as debugger:
                        game = (Bellhop if starter == "bellhop" else Depot)(root=root, resume=False,
                                                                           save_directory=root / "saves")
                        key = Key.RIGHT if starter == "bellhop" else Key.DOWN
                        engine.run_headless(scene=game.manager, controls=game.controls, ticks=8,
                                            inputs=lambda _: engine.InputFrame(held=frozenset([key])))
                        packets = [c.args[0] for c in debugger.return_value.send.call_args_list]
                    records = [p for p in packets if p["type"] == "animation"]
                    self.assertEqual([p["id"] for p in records], ["initial", "motion"])
                    self.assertEqual(records[-1]["room"], row["id"])
                    self.assertEqual(records[-1]["actor"], actor)
                    self.assertEqual(records[-1]["controller"], "motion.json")
                    self.assertGreater(records[-1]["inputs"]["speed"], 2)
                    self.assertEqual(records[-1]["to"], "moving")
                    self.assertIn("speed", records[-1]["reason"])
