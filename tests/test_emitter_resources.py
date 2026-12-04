import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from engine.adventure_data import AdventureCampaign
from engine.adventure_view import AdventureView
from engine.assets import AssetDirectory
from engine.project import project_manifest
from engine.starters import StarterProject
from engine.world2d import Vec2


class SharedEmitterResources(unittest.TestCase):
    def test_rooms_and_campaigns_resolve_live_resource_and_export_its_texture(self):
        fixtures = Path(__file__).resolve().parents[1] / "engine/example"
        with TemporaryDirectory() as temp:
            for starter in ("depot", "adventure"):
                with self.subTest(starter=starter):
                    root = Path(temp) / starter
                    shutil.copytree(fixtures / starter, root)
                    resource = "emitters/sparks.emitter.json"
                    image = "art/emitter-only.png"
                    (root / "emitters").mkdir()
                    (root / "art").mkdir(exist_ok=True)
                    shutil.copyfile(fixtures / "depot/art/parcel.png", root / image)
                    definition = {
                        "version": 1,
                        "emitter": {"mode": "burst", "count": 5, "texture": image, "lifetime": 2},
                    }
                    (root / resource).write_text(json.dumps(definition))
                    placement = {
                        "name": "Gate sparks",
                        "resource": resource,
                        "position": {"x": 23, "y": 17},
                        "order": 7,
                    }
                    data_file = root / ("levels/dispatch.json" if starter == "depot" else "campaign.json")
                    doc = json.loads(data_file.read_bytes())
                    environment = doc["world2d"] if starter == "depot" else doc
                    environment["rendering"] = {"emitters": [placement]}
                    data_file.write_text(json.dumps(doc))

                    def read():
                        if starter == "depot":
                            level, _ = StarterProject.load(root).open("dispatch")
                            return level.scene.rendering2d
                        campaign = AdventureCampaign.load(root)
                        return AdventureView(
                            campaign,
                            AssetDirectory(root),
                            json.loads((root / "game.json").read_bytes()),
                            None,
                            resume=False,
                        ).scene.rendering2d

                    render = read()
                    self.assertEqual(render.document["emitters"], [placement])
                    (emitter,) = render.emitters
                    self.assertEqual(
                        (emitter.position, len(emitter.sprites), emitter.sprites[0].layer),
                        (Vec2(23, 17), 5, 7),
                    )
                    definition["emitter"]["count"] = 9
                    (root / resource).write_text(json.dumps(definition))
                    self.assertEqual(len(read().emitters[0].sprites), 9)
                    manifest = project_manifest(root)
                    self.assertTrue(manifest.complete)
                    files = {item.path.relative_to(root).as_posix() for item in manifest.files}
                    self.assertTrue({resource, image}.issubset(files))
