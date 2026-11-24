import ctypes as c
from contextlib import chdir
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import engine
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall, _check_abi, _load_queries
from engine.geometry import Color, Position, Scale, Transform
from engine.native import COLLISION_LIBRARY
from engine.raycast import Ray
from engine.scene import _view_projection


ASSETS = Path(__file__).resolve().parents[1] / "engine/example/cargo/assets"


class EngineDataTests(TestCase):
    def test_handle_identifies_one_placement_and_expires(self) -> None:
        a, b = engine.Scene(), engine.Scene()
        model = engine.Model("crate.glb")
        first, twin = a.add(model), a.add(model)
        foreign = b.add(model)
        a.remove(first)
        self.assertIs(a.get(twin), model)
        self.assertEqual(a.entities, (twin,))
        replacement = a.add(replace(model))
        for stale in (first, foreign):
            with self.assertRaises(KeyError):
                a.remove(stale)
        a.replace([model])
        with self.assertRaises(KeyError):
            a.get(replacement)
        self.assertIs(b.get(foreign), model)

    def test_dynamic_collision_layers(self) -> None:
        box = Bounds(width=1, height=1, depth=1)
        far = Wall(bounds=box, center=Position(z=6))
        world = CollisionWorld([far])
        pose = Transform(position=Position(z=3))
        near = BoxCollider(bounds=box, transform=pose)
        handle = world.register(near, layer=2)
        ray = Ray(origin=Position(), direction=Position(z=1))
        for mask, expected in ((-1, near), (1, far), (2, near), (3, near)):
            hit = world.raycast(ray, layers=mask)
            sweep = world.sweep(box, at=Position(), displacement=Position(z=8), layers=mask)
            assert hit is not None and sweep is not None
            self.assertIs(hit.collider, expected)
            self.assertIs(sweep.collider, expected)
        self.assertFalse(world.would_collide(box, at=pose.position, layers=1))
        self.assertTrue(world.would_collide(box, at=pose.position, layers=2))
        world.remove(handle)
        self.assertIsNone(world.raycast(ray, layers=2))
        self.assertFalse(world.would_collide(box, at=pose.position))
        with self.assertRaises(KeyError):
            world.remove(handle)

    def test_projection_size_depth_range_and_resize(self) -> None:
        for lens in (engine.Perspective(near=1, far=20, vertical_fov_degrees=60),
                     engine.Orthographic(near=1, far=20, view_height=5)):
            for width, height in ((960, 540), (700, 460)):
                m = _view_projection(width / height, engine.Camera().matrix(), lens)
                def pixels(z: float) -> float:
                    return m[0] * width / 2 / (m[11] * z + m[15])
                if isinstance(lens, engine.Perspective):
                    self.assertAlmostEqual(pixels(4), 2 * pixels(8))
                else:
                    self.assertAlmostEqual(pixels(4), pixels(8))
                    self.assertAlmostEqual(pixels(4), height / 5)
                for z, depth in ((lens.near, 0), (lens.far, 1)):
                    self.assertAlmostEqual((m[10]*z + m[14]) / (m[11]*z + m[15]), depth)
        with self.assertRaises(ValueError):
            engine.Perspective(near=2, far=2)
        with self.assertRaises(ValueError):
            engine.Orthographic(view_height=float("inf"))

    def test_versioned_round_trip_preserves_shared_transforms_and_project_paths(self) -> None:
        pose = Transform(position=Position(z=4), rotation_y_degrees=27, visible=False)
        camera = engine.Camera(pitch_degrees=11, projection=engine.Orthographic(view_height=8))
        model = engine.Model("crate.glb", texture="crate.png", transform=pose, scale=Scale(y=2),
                             position=Position(x=1), tint=Color(1, 0.5, 0.25), material=engine.Material(lit=True))
        scene = engine.Scene([model, replace(model, transform=camera)])
        world = CollisionWorld()
        box = Bounds(width=1, height=2, depth=3)
        world.register(BoxCollider(bounds=box, transform=pose), layer=4)
        world.register(Wall(center=Position(z=7), bounds=box))
        level = engine.SceneFile(scene=scene, camera=camera, collision=world, assets=engine.AssetDirectory(ASSETS))
        with TemporaryDirectory() as project, TemporaryDirectory() as unrelated, chdir(unrelated):
            path = Path(project) / "level.json"
            engine.save_scene(path, level)
            doc = json.loads(path.read_text())
            self.assertFalse(Path(doc["asset_root"]).is_absolute())
            read = engine.load_scene(path)
            self.assertEqual(read.assets.root, ASSETS)
            self.assertEqual(read.scene.objects, scene.objects)
            self.assertEqual(read.camera, camera)
            first, second = read.scene.objects
            assert isinstance(first, engine.Model) and isinstance(second, engine.Model)
            moving, wall = read.collision.registrations
            assert isinstance(moving.collider, BoxCollider)
            self.assertIs(moving.collider.transform, first.transform)
            self.assertIs(second.transform, read.camera)
            self.assertEqual((moving.layer, wall.collider), (4, world.registrations[1].collider))
            manager = engine.SceneManager(read.scene)
            path.write_text('{"version": 99}')
            with self.assertRaisesRegex(ValueError, "unsupported scene version 99"):
                manager.switch_to(engine.load_scene(path).scene)
            self.assertIs(manager.current, read.scene)

    def test_abi_and_incompatible_library(self) -> None:
        _check_abi(c.CDLL(COLLISION_LIBRARY))
        for wrong_version in (True, False):
            old = Mock()
            old.lp_abi_version.return_value = 1 if wrong_version else 3
            old.lp_abi_layout.return_value = 999
            with patch("engine.collision.c.CDLL", return_value=old), self.assertRaisesRegex(
                    RuntimeError, "python -m engine.native.build"):
                _load_queries(Path("incompatible.dll"))
            old.lp_cast_box.assert_not_called()
