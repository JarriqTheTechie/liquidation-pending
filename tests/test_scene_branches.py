import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engine.assets import AssetDirectory
from engine.scene_branches import expand_scene_branches


class ReusableScenes(unittest.TestCase):
    def test_nested_branches_keep_local_owners_and_mixed_scene_slots(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scenes").mkdir()
            leaf = {
                "version": 1,
                "world2d": {
                    "transforms": [{}, {"parent": 0, "position": {"x": 3, "y": 0}}],
                    "entities": [
                        {"kind": "transform", "name": "piece", "transform": 0},
                        {"kind": "transform", "name": "end", "transform": 1},
                    ],
                    "colliders": [{"entity": 1, "transform": 1, "shape": {"kind": "circle", "radius": 2}}],
                },
            }
            (root / "scenes/leaf.scene.json").write_text(json.dumps(leaf))
            outer = {
                "version": 1,
                "world2d": {
                    "transforms": [{}, {"parent": 0}],
                    "entities": [
                        {"kind": "transform", "name": "base", "transform": 0},
                        {
                            "kind": "scene_instance",
                            "name": "flag",
                            "scene_asset": "scenes/leaf.scene.json",
                            "transform": 1,
                        },
                    ],
                },
            }
            (root / "scenes/outer.scene.json").write_text(json.dumps(outer))
            room = {
                "transforms": [{}, {}],
                "entities": [
                    {
                        "kind": "scene_instance",
                        "name": "sign",
                        "scene_index": 0,
                        "transform": 1,
                        "scene_asset": "scenes/outer.scene.json",
                    },
                    {"kind": "transform", "name": "other", "scene_index": 2, "transform": 0},
                ],
            }
            room["entities"][0]["overrides"] = {"flag.end": {"visible": False, "layer": 7}}
            paths = []
            resolved = expand_scene_branches(
                room, AssetDirectory(root), model_count=1, dependency=paths.append
            )
            self.assertEqual(paths, ["scenes/outer.scene.json", "scenes/leaf.scene.json"])
            self.assertEqual(
                [(n["name"], n["scene_index"]) for n in resolved["entities"]],
                [("sign", 0), ("other", 2), ("sign.flag", 3), ("sign.flag.end", 4)],
            )
            self.assertEqual(resolved["colliders"][0]["entity"], 4)
            self.assertEqual(resolved["colliders"][0]["transform"], resolved["entities"][-1]["transform"])
            self.assertFalse(resolved["entities"][-1]["visible"])
            self.assertEqual(resolved["entities"][-1]["layer"], 7)
            self.assertNotIn(
                "layer", json.loads((root / "scenes/leaf.scene.json").read_text())["world2d"]["entities"][1]
            )
            self.assertEqual(room["entities"][0]["kind"], "scene_instance")
            outer["world2d"]["entities"][1]["scene_asset"] = "scenes/outer.scene.json"
            (root / "scenes/outer.scene.json").write_text(json.dumps(outer))
            with self.assertRaisesRegex(ValueError, "Recursive scene instance"):
                expand_scene_branches(room, AssetDirectory(root))
