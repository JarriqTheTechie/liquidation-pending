"""Manifest regressions for asset references outside the basic export smoke test."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engine.project import create_project, discover, project_manifest


class ProjectManifestTests(unittest.TestCase):
    def test_lod_references_use_asset_root_and_count_shared_mesh_once(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            assets = root / "models"
            assets.mkdir()
            (assets / "low.glb").write_bytes(b"shared")
            scene = root / "level.json"
            # The missing high and far models exercise discovery even in a partial project.
            alternates = [{"below_fraction": .2, "path": "low.glb"}, {"below_fraction": .05, "path": "far.glb"}]
            scene.write_text(json.dumps({"version": 12, "asset_root": "models", "models": [
                {"name": name, "path": "high.glb", "lods": alternates} for name in ("oak", "pine")
            ]}), encoding="utf-8")
            manifest = discover([scene], project=root)
            self.assertFalse(manifest.complete)
            self.assertEqual(manifest.size, scene.stat().st_size + 6)
            dependencies = {f.path.name: f for f in manifest.files}
            for name, index in (("low.glb", 0), ("far.glb", 1)):
                self.assertEqual(dependencies[name].references, tuple(
                    f"level.json -> placement '{tree}' -> lods[{index}]" for tree in ("oak", "pine")))
            self.assertIsNone(dependencies["far.glb"].size)

    def test_scene_version_checked_by_loader(self) -> None:
        with TemporaryDirectory() as temporary:
            scene = Path(temporary) / "future.json"
            scene.write_text('{"version": 999, "asset_root": ".", "models": []}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unsupported scene version 999"):
                discover([scene])

    def test_export_rejects_dependency_outside_project(self) -> None:
        with TemporaryDirectory() as temporary:
            project = Path(temporary) / "game"
            create_project(project)
            (project / "project.toml").write_text('scenes = ["level.json"]', encoding="utf-8")
            (project / "level.json").write_text('{"asset_root": "..", "models": []}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "outside project"):
                project_manifest(project)
