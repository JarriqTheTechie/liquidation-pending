import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase

import engine
from engine._runtime import _Loop
from engine.assets import TextureData
from engine.project import discover
from tests.test_asset_reload import png


REGION = engine.AtlasRegion(0, 0, 1, 1)
WHITE = TextureData(width=1, height=1, rgba=b"\xff"*4)


class TileTests(TestCase):
    def test_tile_polygon_has_its_own_outline_and_refreshes(self):
        shape=(engine.Vec2(0,0),engine.Vec2(8,8),engine.Vec2(0,8))
        tiles=[engine.Tile(REGION,"solid",collision_polygon=shape)]
        layer=engine.TileLayer(engine.TileSet(WHITE,8,8,tiles),[[0,1]])
        world=engine.Scene([layer]).collision2d
        self.assertTrue(world.point(engine.Vec2(9,6)))
        self.assertFalse(world.point(engine.Vec2(14,1)))
        layer.set_cell(1,0,0)
        self.assertFalse(world.point(engine.Vec2(9,6)))

    def test_sparse_tile_ids_reorder_and_stamp_roundtrip(self) -> None:
        with TemporaryDirectory() as temp:
            root=Path(temp)
            (root/"atlas.png").write_bytes(png(120))
            tiles=[engine.Tile(REGION,"solid",id=42),engine.Tile(REGION,id=3)]
            definition=engine.TileSet("atlas.png",8,8,tiles,atlas_margin=(1,2),atlas_spacing=(2,1),stamps={"gate":[[42,0,3]]})
            layer=engine.TileLayer(definition,[[3,42]])
            scene=engine.Scene([layer])
            self.assertFalse(scene.collision2d.point(engine.Vec2(3,3)))
            self.assertTrue(scene.collision2d.point(engine.Vec2(11,3)))
            level=root/"level.json"
            engine.save_scene(level,engine.SceneFile(scene=scene,assets=engine.AssetDirectory(root)))
            loaded=engine.load_scene(level).scene.objects[0].tileset
            self.assertEqual([t.id for t in loaded.tiles],[42,3])
            self.assertEqual(loaded.stamps,{"gate":[[42,0,3]]})
            self.assertEqual(tuple(loaded.atlas_spacing),(2,1))
            with self.assertRaisesRegex(ValueError,"unique"):
                engine.TileSet("atlas.png",8,8,[tiles[0],tiles[0]])

    def test_shared_tileset_controls_collision_and_export_dependencies(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "atlas.png").write_bytes(png(130))
            assets = engine.AssetDirectory(root)
            tile = engine.Tile(REGION, "empty")
            file = "tilesets/roofs.json"
            scene = engine.Scene([engine.TileLayer(engine.TileSet("atlas.png", 8, 8, [tile], source=file), [[1]])])
            level = root / "room.json"
            engine.save_scene(level, engine.SceneFile(scene=scene, assets=assets))
            definition = json.loads(level.read_text())["world2d"]["entities"][0]["tileset"]
            definition.update(version=1)
            definition["tiles"][0].update(collision="solid", terrain="roof", connections=10)
            (root / "tilesets").mkdir()
            (root / file).write_text(json.dumps(definition))
            loaded = engine.load_scene(level)
            assert loaded.scene.collision2d is not None
            self.assertEqual(len(loaded.scene.collision2d.point(engine.Vec2(4, 4))), 1)
            again = root / "again.json"
            engine.save_scene(again, loaded)
            layer = json.loads(again.read_text())["world2d"]["entities"][0]
            self.assertEqual(layer["tileset_source"], file)
            self.assertEqual(layer["tileset"]["tiles"][0]["connections"], 10)
            manifest = discover([level], project=root)
            exported = {entry.path for entry in manifest.files}
            self.assertTrue({root / file, root / "atlas.png", level} <= exported)

    def test_chunk_seam_edits_and_scene_lifetime(self) -> None:
        tiles = engine.TileSet(WHITE, 8, 8, [engine.Tile(REGION, "solid"), engine.Tile(REGION, "top")])
        layer = engine.TileLayer(tiles, [[1]*32, [1]*32])
        scene = engine.Scene([layer])
        world = scene.collision2d
        assert world is not None
        self.assertEqual(len(world.colliders), 2)  # One filled rectangle per chunk.
        neighbor = world.point(engine.Vec2(200, 6))[0]
        layer.set_cell(1, 0, 0)
        self.assertIs(world.point(engine.Vec2(200, 6))[0], neighbor)
        self.assertFalse(world.point(engine.Vec2(12, 4)))
        layer.set_cell(1, 0, 2)
        self.assertTrue(world.point(engine.Vec2(12, 4))[0].one_way)
        actor = scene.add_collider(scene.add(engine.Transform2D(position=engine.Vec2(90, -4))), engine.Box2D(6, 8))
        self.assertEqual(world.move_and_slide(actor, engine.Vec2(80, 4)), engine.Vec2(80, 0))
        scene.remove(layer)
        self.assertEqual(world.colliders, (actor,))
        layer.set_cell(2, 0, 0)
        self.assertEqual(world.colliders, (actor,))
        with self.assertRaisesRegex(ValueError, "Unknown tile"):
            layer.set_cell(0, 0, -1)
        with self.assertRaises(IndexError):
            layer.cell(-1, 0)

    def test_top_face_support_at_chunk_boundary_and_from_underneath(self) -> None:
        tiles = engine.TileSet(WHITE, 8, 8, [engine.Tile(REGION, "top")])
        scene = engine.Scene([engine.TileLayer(tiles, [[1]*32])])
        world = scene.collision2d
        assert world is not None
        # Center of circle lands exactly between two independent top-face strips.
        pose = engine.Transform2D(position=engine.Vec2(128, 20))
        mover = scene.add_collider(scene.add(pose), engine.Circle2D(3))
        self.assertEqual(world.move_and_slide(mover, engine.Vec2(0, -50)), engine.Vec2(0, -50))
        hit = world.sweep(mover, engine.Vec2(0, 1_000_000))
        assert hit is not None
        self.assertEqual((hit.distance, hit.normal), (27, engine.Vec2(0, -1)))
        self.assertEqual(world.move_and_slide(mover, engine.Vec2(0, 900)), engine.Vec2(0, 27))
        self.assertIsNotNone(world.sweep(mover, engine.Vec2(0, .05)))
        self.assertEqual(world.move_and_slide(mover, engine.Vec2(112, 0)), engine.Vec2(112, 0))
        pose.position = engine.Vec2(2, 3)
        self.assertIsNone(world.sweep(mover, engine.Vec2(0, 100)))
        self.assertIsNone(world.sweep(mover, engine.Vec2(-100, 0)))
        with self.assertRaisesRegex(ValueError, "solid box"):
            scene.add_collider(scene.add(engine.Transform2D()), engine.Circle2D(2), one_way=True)

    def test_clip_progresses_once_per_simulation_step(self) -> None:
        second = engine.AtlasRegion(1, 0, 1, 1)
        frames = [engine.SpriteFrame(REGION, .25), engine.SpriteFrame(second, .5)]
        sprite = engine.Sprite("atlas.png", clips={"run": engine.SpriteClip(frames), "end": engine.SpriteClip(frames, False)},
                               initial_clip="run")
        scene = engine.Scene([sprite, sprite])
        sim = engine.Simulation(paused=True)
        loop = _Loop(engine.SceneManager(scene), None, None, engine.FixedStep(hz=4), sim, Event())
        loop.frame(2)
        self.assertEqual(sprite.region, REGION)
        sim.step()
        loop.frame(0)
        self.assertEqual((sprite.region, sprite._time), (second, .25))
        sprite.play("run")
        self.assertEqual(sprite._time, .25)
        sim.step()
        loop.frame(0)
        self.assertEqual(sprite.region, second)
        sim.step()
        loop.frame(0)
        self.assertEqual(sprite.region, REGION)
        sprite.play("end")
        sprite.pause()
        sim.step()
        loop.frame(0)
        self.assertEqual(sprite.region, REGION)
        sprite.resume()
        for _ in range(4):
            sim.step()
            loop.frame(0)
        self.assertEqual((sprite.region, sprite.playing), (second, False))
        sprite.play("end", restart=True)
        self.assertEqual((sprite.region, sprite.playing), (REGION, True))
        loop.close()

    def test_versioned_round_trip_and_shared_atlas_discovery(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp)
            assets = engine.AssetDirectory(root)
            (root / "atlas.png").write_bytes(png(120))
            tiles = engine.TileSet("atlas.png", 16, 16, [engine.Tile(REGION, "top")])
            scene = engine.Scene()
            scene.add(engine.TileLayer(tiles, [[0, 1, 1]], layer=-2), name="roofs")
            clip = engine.SpriteClip([engine.SpriteFrame(REGION, .125)])
            hero = scene.add(engine.Sprite("atlas.png", clips={"idle": clip}, initial_clip="idle"), name="hero")
            scene.add_collider(hero, engine.Box2D(3, 3), one_way=True)
            path = root / "room.json"
            engine.save_scene(path, engine.SceneFile(scene=scene, assets=assets))
            doc = json.loads(path.read_text())
            self.assertEqual(doc["version"], 14)
            self.assertEqual(len(doc["world2d"]["colliders"]), 1)
            loaded = engine.load_scene(path, required_clips=[("hero", "idle")])
            assert loaded.scene.collision2d is not None
            self.assertEqual(len(loaded.scene.collision2d.colliders), 2)
            again = root / "copy.json"
            engine.save_scene(again, loaded)
            self.assertEqual(json.loads(again.read_text()), doc)
            manifest = discover([path], project=root)
            atlas = next(f for f in manifest.files if f.path.name == "atlas.png")
            self.assertEqual(len(atlas.references), 2)
            doc["version"] = 13
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "format 14"):
                engine.load_scene(path)
