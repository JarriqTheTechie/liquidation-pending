from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.collision import Bounds, CollisionWorld
from engine.example.mesh_collision_workshop import MeshCourse
from engine.geometry import MeshData, Position, Transform
from engine.raycast import Ray


class MeshTests(TestCase):
    def test_thin_bridge_is_two_sided_and_snapshot_is_independent(self) -> None:
        world = CollisionWorld()
        pose = Transform(position=Position(y=3), pitch_degrees=90)
        handle = world.register_mesh(MeshData.panel(width=6, height=3), transform=pose, layer=2)
        pose.position = Position(y=-80)
        body = Bounds(width=1, height=1, depth=1)
        for start, dy, expected in ((1000, -2000, 3.5), (-1000, 2000, 2.5)):
            hit = world.sweep(body, at=Position(y=start), displacement=Position(y=dy))
            assert hit is not None
            self.assertAlmostEqual(hit.position.y, expected)
            self.assertLess(hit.normal.y * dy, 0)
        for y in (2.49, 3.51):
            self.assertIsNone(world.sweep(body, at=Position(x=-5, y=y), displacement=Position(x=10)))
        self.assertFalse(world.would_collide(body, at=Position(y=3.5)))
        self.assertEqual(world.overlap_all(body, at=Position(y=3)), (handle,))
        self.assertFalse(world.would_collide(body, at=Position(y=3), layers=1))
        world.remove(handle)
        self.assertFalse(world.would_collide(body, at=Position(y=3)))

    def test_ramp_walk_and_pick(self) -> None:
        course = MeshCourse()
        engine.run_headless(scene=course.scene, fixed_step=engine.FixedStep(hz=64), ticks=200)
        self.assertGreaterEqual(course.body.position.x, 2)
        self.assertTrue(course.body.grounded)
        hit = course.scene.pick(Ray(origin=course.body.position, direction=Position(y=-1)))
        assert hit is not None
        self.assertEqual(hit.normal, course.body.ground_normal)

    def test_named_reference_round_trip_reload_and_remove(self) -> None:
        course = Path(__file__).resolve().parents[1] / "engine/example/levels/gates.json"
        level = engine.load_scene(course)
        member = level.attach_mesh_collider("left_gate", "Bar", name="surface", layer=8)
        model = level.scene.get(level.scene.entity("left_gate"))
        assert isinstance(model, engine.Model)
        level.assets.reload(model.path)
        self.assertIs(member, level.part_collider("left_gate", "surface"))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "level.json"
            engine.save_scene(path, level)
            loaded = engine.load_scene(path)
            self.assertEqual(loaded.part_collider("left_gate", "surface").layer, 8)
        level.scene.remove(level.scene.entity("left_gate"))
        self.assertNotIn(member, level.collision)
