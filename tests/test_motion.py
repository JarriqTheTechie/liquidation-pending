import json
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall
from engine.debug import CollisionDebug
from engine.geometry import Position, Scale, Transform
from engine.raycast import Ray


UNIT = Bounds(width=1, height=1, depth=1)


class MotionTests(TestCase):
    def test_move_slide_corner_and_thin_wall(self) -> None:
        side = Wall(center=Position(x=2), bounds=Bounds(width=0.02, height=4, depth=100))
        back = Wall(center=Position(z=5), bounds=Bounds(width=20, height=4, depth=0.2))
        world = CollisionWorld([side])
        slide = world.move_and_slide(UNIT, at=Position(), displacement=Position(x=500, z=4))
        self.assertAlmostEqual(slide.position.x, 1.49)
        self.assertAlmostEqual(slide.position.z, 4)
        self.assertFalse(world.would_collide(UNIT, at=slide.position))
        self.assertEqual([h.collider for h in slide.contacts], [side])
        world.register(back, layer=2)
        corner = world.move_and_slide(UNIT, at=Position(), displacement=Position(x=500, z=20))
        self.assertEqual([h.collider for h in corner.contacts], [side, back])
        self.assertAlmostEqual(corner.position.x, 1.49)
        self.assertAlmostEqual(corner.position.z, 4.4)
        self.assertFalse(world.would_collide(UNIT, at=corner.position))
        filtered = world.move_and_slide(UNIT, at=Position(), displacement=Position(z=100), layers=1)
        self.assertEqual(filtered.position, Position(z=100))
        inside = world.move_and_slide(UNIT, at=side.center, displacement=Position(x=9))
        self.assertEqual(inside.position, side.center)
        self.assertEqual(inside.contacts[0].normal, Position())

    def test_slide_along_an_oblique_face(self) -> None:
        pose = Transform(rotation_y_degrees=45)
        wall = BoxCollider(bounds=Bounds(width=0.1, height=3, depth=30), transform=pose)
        world = CollisionWorld(colliders=[wall])
        move = world.move_and_slide(UNIT, at=Position(x=-3), displacement=Position(x=6))
        self.assertEqual(len(move.contacts), 1)
        self.assertTrue(move.position.z > 1)
        self.assertAlmostEqual(move.position.x + move.position.z, 3)
        self.assertFalse(world.would_collide(UNIT, at=move.position))

    def test_debug_samples_moving_box_and_marks_the_contact_surface(self) -> None:
        pose = Transform(position=Position(x=4), rotation_y_degrees=35)
        collider = BoxCollider(bounds=UNIT, transform=pose)
        world = CollisionWorld(colliders=[collider])
        debug = CollisionDebug(world)
        start = tuple(debug.lines())
        self.assertEqual(len(start), 12)
        pose.position = Position(x=2, y=1)
        pose.rotation_y_degrees = 90
        pose.scale = Scale(x=2)
        edges = tuple(debug.lines())
        self.assertNotEqual(start, edges)
        self.assertEqual({p.z for line in edges for p in (line.start, line.end)}, {-1, 1})
        ray = Ray(origin=Position(y=1), direction=Position(x=1))
        hit = world.raycast(ray)
        assert hit
        self.assertAlmostEqual(hit.distance, 1.5)
        debug.ray(ray, length=9, hit=hit)
        self.assertEqual(tuple(debug.lines())[-1].start, hit.position)
        self.assertLess(tuple(debug.lines())[-1].end.x, hit.position.x)
        move = world.move_and_slide(UNIT, at=ray.origin, displacement=Position(x=5))
        self.assertAlmostEqual(move.position.x, 1)
        pose.position = Position(x=100)  # A retained trace still describes the original impact.
        debug.clear()
        debug.sweep(UNIT, at=ray.origin, displacement=move.displacement, hit=move.contacts[0])
        self.assertAlmostEqual(tuple(debug.lines())[-1].start.x, 1.5)
        debug.clear()
        debug.motion(move)
        self.assertAlmostEqual(tuple(debug.lines())[-1].start.x, 1.5)
        debug.enabled = False
        self.assertEqual(tuple(debug.lines()), ())
        debug.enabled = True
        debug.clear()
        self.assertEqual(len(tuple(debug.lines())), 12)

    def test_hierarchy_and_exact_reparent_under_scaled_ancestors(self) -> None:
        root = Transform(scale=Scale(x=-2, z=0.5))
        mount = Transform(position=Position(x=2), rotation_y_degrees=32)
        mount.reparent(root)
        camera = engine.Camera(position=Position(z=1), pitch_degrees=23, roll_degrees=17)
        camera.reparent(mount)
        p = camera.to_world(Position())
        root.position = Position(x=3)
        self.assertLess((camera.to_world(Position()) - (p + Position(x=3))).length(), 1e-12)
        before_rotation = camera.matrix()
        mount.rotation_y_degrees += 15
        self.assertNotEqual(before_rotation, camera.matrix())
        root.visible = False
        self.assertFalse(camera.world_visible)
        with self.assertRaisesRegex(ValueError, "ancestor"):
            root.reparent(camera)
        world = camera.matrix()
        camera.reparent(None, keep_world=True)
        self.assertTrue(camera.world_visible)
        root.position = Position(z=90)
        for actual, expected in zip(camera.matrix(), world):
            self.assertAlmostEqual(actual, expected)
        camera.reparent(root, keep_world=True)
        for actual, expected in zip(camera.matrix(), world):
            self.assertAlmostEqual(actual, expected)

    def test_sheared_collision_matches_wireframe_and_scene_round_trip(self) -> None:
        root = Transform(position=Position(x=2), scale=Scale(x=3))
        mount = Transform(rotation_y_degrees=45)
        mount.reparent(root)
        camera = engine.Camera(position=Position(z=-2))
        camera.reparent(mount)
        collider = BoxCollider(bounds=UNIT, transform=mount)
        world = CollisionWorld(colliders=[collider])
        face = mount.to_world(Position(x=0.5))
        normal = Position(x=1/sqrt(10), z=-3/sqrt(10))
        ray = Ray(origin=face+normal.scaled(2), direction=normal.scaled(-1))
        hit = world.raycast(ray)
        assert hit
        self.assertAlmostEqual(hit.distance, 2)
        self.assertAlmostEqual(hit.normal.dot(normal), 1)
        self.assertAlmostEqual(collider.distance_to(ray.origin), 2)
        small = Bounds(width=0.1, height=0.1, depth=0.1)
        reach = 0.05 * (abs(normal.x) + abs(normal.z))
        sweep = world.sweep(small, at=ray.origin, displacement=normal.scaled(-3))
        assert sweep
        self.assertAlmostEqual(sweep.distance, 2 - reach)
        self.assertFalse(world.would_collide(small, at=face + normal.scaled(reach + 0.001)))
        self.assertTrue(world.would_collide(small, at=face + normal.scaled(reach - 0.001)))
        vertices = {p for line in CollisionDebug(world).lines() for p in (line.start, line.end)}
        corner = mount.to_world(Position(x=0.5, y=0.5, z=-0.5))
        self.assertLess(min((p-corner).length() for p in vertices), 1e-12)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "level.json"
            engine.save_scene(path, engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(folder),
                                                      camera=camera, collision=world))
            self.assertEqual(json.loads(path.read_text())["version"], 2)
            loaded = engine.load_scene(path)
            other = loaded.collision.registrations[0].collider
            assert isinstance(other, BoxCollider)
            self.assertIs(loaded.camera.parent, other.transform)
            self.assertEqual(loaded.camera.matrix(), camera.matrix())
            self.assertEqual(other.transform.matrix(), mount.matrix())
            doc = json.loads(path.read_text())
            doc["camera"]["parent"] = 0
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "ancestor"):
                engine.load_scene(path)
