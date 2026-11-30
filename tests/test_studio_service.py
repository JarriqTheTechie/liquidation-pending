"""Studio validates editable platformer data before starting a playtest or export."""

import json
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
import unittest

from studio.service import run


TEMPLATE = Path(__file__).resolve().parents[1] / "engine" / "example" / "bellhop"


class StudioValidation(unittest.TestCase):
    def test_rule_cue_validation_matches_inspector_and_export_dependencies(self) -> None:
        from engine.project import project_manifest
        from engine.rules import empty_rules
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            copytree(TEMPLATE, root, dirs_exist_ok=True)
            config_path = root / "game.json"
            config = json.loads(config_path.read_bytes())
            config.update(rules="rules.json", rulesAdapter=1)
            config_path.write_text(json.dumps(config), encoding="utf-8")
            document = empty_rules()
            cue = "music/vault.wav"
            document["rules"].append({"id": "welcome", "name": "Welcome", "when": {"event": "game.ready"},
                                      "then": [{"type": "sound.play", "target": cue}]})
            (root / "rules.json").write_text(json.dumps(document), encoding="utf-8")
            view = run("rule-inspect", root, [])
            assert isinstance(view, dict)
            self.assertTrue(any(p["severity"] == "error" and cue in p["message"] for p in view["problems"]))
            with self.assertRaisesRegex(ValueError, "Missing project WAV"):
                run("validate", root, [])
            (root / "music").mkdir()
            copyfile(root / "sound/checkpoint.wav", root / cue)
            run("validate", root, [])
            self.assertIn(root / cue, {entry.path for entry in project_manifest(root).files})

    def test_catches_out_of_bounds_clip_even_when_another_clip_is_active(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            copytree(TEMPLATE, root, dirs_exist_ok=True)
            path = root / "levels" / "tower.json"
            scene = json.loads(path.read_text(encoding="utf-8"))
            courier = next(n for n in scene["world2d"]["entities"] if n["name"] == "courier")
            courier["clips"]["walk"]["frames"][-1]["region"]["x"] = 99999
            path.write_text(json.dumps(scene), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "tower"):
                run("validate", root, [])

    def test_blocks_level_reference_to_private_revision(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            copytree(TEMPLATE, root, dirs_exist_ok=True)
            path = root / "levels" / "tower.json"
            scene = json.loads(path.read_text(encoding="utf-8"))
            layer = next(n for n in scene["world2d"]["entities"] if n["kind"] == "tile_layer")
            texture = layer["tileset"]["texture"]
            folder = root / ".studio" / "revisions"
            folder.mkdir(parents=True)
            copyfile(root / texture, folder / "draft.png")
            layer["tileset"]["texture"] = ".studio/revisions/draft.png"
            path.write_text(json.dumps(scene), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "promoted"):
                run("validate", root, [])
