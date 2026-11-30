"""2D scene authoring, validation and standalone project asset discovery."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest import TestCase

from engine.assets import AssetDirectory
from engine.collision2d import Box2D, Circle2D, CollisionWorld2D
from engine.geometry import Color
from engine.mesh_builder import AtlasRegion
from engine.project import discover
from engine.scene import Model, Scene, SceneFile
from engine.scene_file import load_scene, save_scene
from engine.validate_scene import main as validate
from engine.world2d import Camera2D, Sprite, Transform2D, Vec2
from tests.test_asset_reload import png


class SceneFile2DTests(TestCase):
    def test_saving_an_invalid_live_collider_preserves_the_previous_file(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "level.json"
            scene = Scene()
            pose = Transform2D()
            scene.add_collider(scene.add(pose), Circle2D(3))
            level = SceneFile(scene=scene, assets=AssetDirectory(tmp))
            save_scene(path, level)
            original = path.read_bytes()
            pose.scale = Vec2(1, 2)
            with self.assertRaisesRegex(ValueError, "uniform world scale"):
                save_scene(path, level)
            self.assertEqual(path.read_bytes(), original)

    def test_mixed_scene_round_trip_keeps_order_and_shared_poses(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "assets"
            assets.mkdir()
            (assets / "sheet.png").write_bytes(png(127))
            copyfile(Path(__file__).resolve().parents[1] / "engine/example/cargo/assets/crate.glb", assets / "crate.glb")
            world = CollisionWorld2D()
            scene = Scene(camera2d=Camera2D(position=Vec2(10, -5), zoom=2), collision2d=world)
            parent = Transform2D(position=Vec2(100, 25))
            pose = Transform2D(parent=parent, position=Vec2(2, 3), rotation_degrees=30, scale=Vec2(2, 2))
            sprite = Sprite("sheet.png", transform=pose, region=AtlasRegion(0, 0, 1, 1), size=Vec2(24, 12),
                            pivot=Vec2(.2, .7), flip_x=True, flip_y=True, visible=False,
                            layer=-3, opacity=.4, tint=Color(.8, .1, .3))
            player = scene.add(sprite, name="player")
            scene.add(Model("crate.glb"), name="crate")
            wall = scene.add(parent, name="wall")
            world.add(wall, parent, Box2D(20, 8), layer=2)
            world.add(player, Transform2D(parent=pose), Circle2D(4), sensor=True, mask=2)
            path = root / "mixed.json"
            save_scene(path, SceneFile(scene=scene, assets=AssetDirectory(assets)))
            self.assertEqual(json.loads(path.read_text())["version"], 13)
            loaded = load_scene(path, required_entities=["wall", "player", "crate"])
            self.assertEqual([e.name for e in loaded.scene.entities], ["player", "crate", "wall"])
            self.assertEqual(loaded.scene.camera2d, scene.camera2d)
            actual = loaded.scene.get(loaded.scene.entity("player"))
            assert isinstance(actual, Sprite) and loaded.scene.collision2d is not None
            self.assertEqual(actual.region, sprite.region)
            self.assertEqual(actual.transform.world_matrix(), pose.world_matrix())
            self.assertEqual((actual.size, actual.pivot, actual.flip_x, actual.flip_y, actual.visible, actual.layer,
                              actual.opacity, actual.tint), (sprite.size, sprite.pivot, True, True, False, -3, .4, sprite.tint))
            box, sensor = loaded.scene.collision2d.colliders
            self.assertIs(box.transform, actual.transform.parent)
            self.assertIs(box.entity, loaded.scene.entity("wall"))
            self.assertIs(sensor.entity, loaded.scene.entity("player"))
            self.assertIs(sensor.transform.parent, actual.transform)
            self.assertEqual((box.shape, sensor.shape, sensor.mask, sensor.sensor), (Box2D(20, 8), Circle2D(4), 2, True))
            second = root / "second.json"
            save_scene(second, loaded)
            self.assertEqual(json.loads(path.read_text()), json.loads(second.read_text()))

    def test_compact_scene_validation_and_manifest(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "atlas.png").write_bytes(png(42))
            scene = root / "room.json"
            sprite = {"kind": "sprite", "name": "hero", "texture": "atlas.png", "transform": 0}
            section = {"transforms": [{}], "entities": [sprite, {**sprite, "name": "door"}]}
            doc = {"version": 13, "asset_root": ".", "world2d": section}
            scene.write_text(json.dumps(doc))
            manifest = discover([scene], project=root)
            self.assertTrue(manifest.complete)
            image = next(f for f in manifest.files if f.path.name == "atlas.png")
            self.assertEqual(image.references, ("room.json -> sprite 'door'", "room.json -> sprite 'hero'"))
            with redirect_stdout(StringIO()):
                self.assertEqual(validate([str(scene), "--require-entity", "hero"]), 0)
            invalid: list[tuple[dict[str, object], str]] = [
                    ({"transforms": [{"parent": 0}]}, "cycle"),
                    ({"transforms": [{"parent": 3}]}, "reference"),
                    ({"entities": [{**sprite, "region": {"x": 0, "y": 0, "width": 2, "height": 1}}]}, "outside"),
                    ({"colliders": [{"entity": 2, "transform": 0, "shape": {"kind": "circle", "radius": 1}}]}, "reference"),
                    ({"colliders": [{"entity": 0, "transform": 0, "shape": {"kind": "circle", "radius": 0}}]}, "positive")]
            for change, message in invalid:
                with self.subTest(change=change):
                    scene.write_text(json.dumps({**doc, "world2d": {**section, **change}}))
                    with self.assertRaisesRegex(ValueError, message):
                        load_scene(scene)
            scene.write_text(json.dumps({**doc, "version": 12}))
            with redirect_stderr(StringIO()):
                self.assertEqual(validate([str(scene)]), 1)
            scene.write_text(json.dumps(doc))
            (root / "atlas.png").unlink()
            partial = discover([scene], project=root)
            self.assertFalse(partial.complete)
            self.assertEqual(next(f for f in partial.files if f.size is None).path, root / "atlas.png")
