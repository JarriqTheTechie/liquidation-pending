from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.assets import _sampling
from engine.geometry import MeshData, Position
from engine.scene import SceneObject

LEVEL = Path(__file__).resolve().parents[1] / "engine/example/levels/landing.json"


class DistanceTests(TestCase):
    def test_glb_min_filters_keep_texel_and_mip_filters_independent(self) -> None:
        for code, texel, mip in ((9728,0,None),(9729,1,None),(9984,0,0),(9985,1,0),(9986,0,1),(9987,1,1)):
            spec = _sampling({"minFilter":code})
            self.assertEqual((spec.min_filter, spec.mip_filter), (texel,mip))
        source = _sampling({"wrapS":33648})
        obj = SceneObject(mesh=MeshData.cube(), position=Position(), _sampling=source,
                          material=engine.Material(sampling="sharp"))
        self.assertEqual(obj._sampler(), replace(source, min_filter=0, mag_filter=0, mip_filter=None))

    def test_lods_and_material_round_trip_display_fields(self) -> None:
        level = engine.load_scene(LEVEL)
        ent = next(e for e in level.scene.entities if isinstance(level.scene.get(e), engine.Model))
        model = level.scene.get(ent)
        assert isinstance(model, engine.Model)
        lods = (engine.ModelLOD(.15, "block.glb"),)
        material = engine.Material(blend=True, opacity=.3, sampling="sharp")
        level.scene.add(replace(model, lods=lods, material=material), name="glass")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.json"
            engine.save_scene(path, level)
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(doc["version"], 12)
            loaded = engine.load_scene(path)
            found = loaded.scene.get(loaded.scene.entity("glass"))
            assert isinstance(found, engine.Model)
            self.assertEqual((found.lods, found.material), (lods,material))
            doc["version"] = 9
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "scene format 12"):
                engine.load_scene(path)
            doc["version"] = 12
            doc["models"][-1]["lods"][0]["path"] = "missing-lod.glb"
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "missing-lod.glb"):
                engine.load_scene(path)

    def test_invalid_thresholds_and_blending(self) -> None:
        cube = MeshData.cube()
        for thresholds in ((0.,),(.1,.2),(.1,.1),(float("nan"),)):
            with self.assertRaisesRegex(ValueError, "thresholds"):
                SceneObject(mesh=cube, position=Position(), lods=tuple(engine.MeshLOD(x,cube) for x in thresholds))
        with self.assertRaises(ValueError):
            engine.Material(blend=True, alpha_cutoff=.5)
        with self.assertRaises(ValueError):
            engine.Material(blend=True, opacity=2)
