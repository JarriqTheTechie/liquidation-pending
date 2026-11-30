from math import sqrt
from threading import Event
from unittest import TestCase

from engine import (
    Box2D, Circle2D, CollisionWorld2D, Entity, FixedStep, Scene, SceneManager, Simulation,
    Transform2D, Vec2,
)
from engine._runtime import _Loop
from engine.collision2d import Shape2D


class GeometryTests(TestCase):
    def test_point_and_ray_use_composed_pose_including_reflection(self) -> None:
        world = CollisionWorld2D()
        parent = Transform2D(position=Vec2(40, 20), rotation_degrees=90, scale=Vec2(-2, 2))
        pose = Transform2D(position=Vec2(10, 0), parent=parent)
        bar = world.add(Entity(), pose, Box2D(6, 2), layer=2)
        self.assertEqual(world.point(Vec2(40, 5.99)), (bar,))
        self.assertEqual(world.point(Vec2(43, 2)), ())
        self.assertEqual(world.point(Vec2(40, 1), layers=1), ())
        hit = world.raycast(Vec2(30, 3), Vec2(4, 0))
        assert hit is not None
        self.assertIs(hit.entity, bar.entity)
        self.assertAlmostEqual(hit.distance, 8)
        self.assertAlmostEqual(hit.normal.x, -1)
        self.assertAlmostEqual(hit.normal.y, 0)
        self.assertIsNone(world.raycast(Vec2(30, 3), Vec2(4, 0), max_distance=7.99))
        parent.position = Vec2(0, 10)
        self.assertEqual(world.point(Vec2(40, 1)), ())
        self.assertEqual(world.point(Vec2(0, -10)), (bar,))

    def test_sweep_all_shape_pairs_stops_at_thin_or_round_target(self) -> None:
        shapes: tuple[Shape2D, ...] = (Box2D(2, 2), Circle2D(1))
        for shape in shapes:
            for target_shape in (Circle2D(.05), Box2D(.1, 50)):
                with self.subTest(moving=shape, target=target_shape):
                    w = CollisionWorld2D()
                    mover = w.add(Entity(), Transform2D(), shape)
                    target = w.add(Entity(), Transform2D(position=Vec2(300, 0)), target_shape)
                    self.assertIsNone(w.sweep(mover, Vec2(298, 0)))
                    hit = w.sweep(mover, Vec2(9_000, 0))
                    assert hit is not None
                    self.assertIs(hit.collider, target)
                    self.assertAlmostEqual(hit.distance, 298.95)
                    self.assertAlmostEqual(hit.normal.x, -1)
                    self.assertAlmostEqual(hit.normal.y, 0)
                    self.assertAlmostEqual(w.move_and_slide(mover, Vec2(9_000, 0)).x, 298.95)
                    self.assertEqual(w.move_and_slide(mover, Vec2(-8, 0)), Vec2(-8, 0))

    def test_rounded_corner_sweep_and_separation(self) -> None:
        w = CollisionWorld2D()
        mover = w.add(Entity(), Transform2D(position=Vec2(-5, -1.8)), Circle2D(1))
        box = w.add(Entity(), Transform2D(), Box2D(2, 2))
        hit = w.sweep(mover, Vec2(10, 0))
        assert hit is not None
        self.assertAlmostEqual(hit.distance, 3.4)
        self.assertAlmostEqual(hit.normal.x, -.6)
        self.assertAlmostEqual(hit.normal.y, -.8)
        mover.transform.position = Vec2(-1.8, -1.8)
        self.assertEqual(w.overlap(mover), ())
        mover.transform.position = Vec2(-1.6, -1.8)
        self.assertEqual(w.overlap(mover), (box,))
        mover.transform.position = Vec2(-5, -2)
        self.assertIsNone(w.sweep(mover, Vec2(10, 0)))

    def test_rotated_boxes_hit_actual_edge(self) -> None:
        w = CollisionWorld2D()
        mover = w.add(Entity(), Transform2D(position=Vec2(-10, 0)), Box2D(2, 2))
        target = w.add(Entity(), Transform2D(rotation_degrees=45), Box2D(4, 4))
        hit = w.sweep(mover, Vec2(20, 0))
        assert hit is not None
        self.assertIs(hit.collider, target)
        self.assertAlmostEqual(hit.distance, 9 - 2 * sqrt(2))
        self.assertAlmostEqual(hit.normal.x, -1)
        self.assertAlmostEqual(w.move_and_slide(mover, Vec2(20, 0)).y, 0)
        self.assertEqual(w.overlap(mover), (target,))

    def test_slide_preserves_world_space_motion_under_parent(self) -> None:
        w = CollisionWorld2D()
        parent = Transform2D(rotation_degrees=90, scale=Vec2(2, 2))
        mover = w.add(Entity(), Transform2D(parent=parent), Circle2D(1))
        w.add(Entity(), Transform2D(position=Vec2(7, 4)), Box2D(2, 100))
        actual = w.move_and_slide(mover, Vec2(15, 20))
        self.assertAlmostEqual(actual.x, 4)
        self.assertAlmostEqual(actual.y, 20)
        self.assertAlmostEqual(mover.transform.position.x, 10)
        self.assertAlmostEqual(mover.transform.position.y, -2)

    def test_slide_across_adjacent_solid_contacts(self) -> None:
        w = CollisionWorld2D()
        mover = w.add(Entity(), Transform2D(), Box2D(2, 2))
        for x in range(0, 12, 2):
            w.add(Entity(), Transform2D(position=Vec2(x, 2)), Box2D(2, 2))
        self.assertEqual(w.move_and_slide(mover, Vec2(10, 0)), Vec2(10, 0))

    def test_can_leave_initial_coincident_overlap(self) -> None:
        for moving in (Box2D(2, 2), Circle2D(1)):
            for target in (Box2D(2, 2), Circle2D(1)):
                w = CollisionWorld2D()
                actor = w.add(Entity(), Transform2D(), moving)
                wall = w.add(Entity(), Transform2D(), target)
                self.assertEqual(w.overlap(actor), (wall,))
                self.assertEqual(w.move_and_slide(actor, Vec2(-4, -3)), Vec2(-4, -3))
                self.assertEqual(w.overlap(actor), ())

    def test_stretched_and_sheared_colliders_report_invalid_geometry(self) -> None:
        w = CollisionWorld2D()
        parent = Transform2D(scale=Vec2(2, 1))
        with self.assertRaisesRegex(ValueError, "uniform"):
            w.add(Entity(), parent, Circle2D(1))
        self.assertEqual(w.colliders, ())
        pose = Transform2D(parent=parent)
        w.add(Entity(), pose, Box2D(10, 10))
        pose.rotation_degrees = 45
        with self.assertRaisesRegex(ValueError, "Sheared"):
            w.point(Vec2())

    def test_filters_and_sensor_event_lifetime(self) -> None:
        world = CollisionWorld2D()
        sensor = world.add(Entity(), Transform2D(), Box2D(8, 8), sensor=True, mask=2)
        actor = world.add(Entity(), Transform2D(position=Vec2(20, 0)), Circle2D(1), layer=2)
        ignored = world.add(Entity(), Transform2D(position=Vec2(20, 0)), Circle2D(1), layer=4, mask=0)
        self.assertIsNone(world.sweep(actor, Vec2(-30, 0)))
        sensed = world.sweep(actor, Vec2(-30, 0), include_sensors=True)
        assert sensed is not None
        self.assertIs(sensed.collider, sensor)
        self.assertEqual(world.step_sensors(), ())
        actor.transform.position = ignored.transform.position = Vec2()
        enter, = world.step_sensors()
        self.assertEqual((enter.sensor, enter.other, enter.entered), (sensor, actor, True))
        self.assertEqual(world.step_sensors(), ())
        actor.transform.position = Vec2(20, 0)
        exit_event, = world.step_sensors()
        self.assertEqual((exit_event.sensor, exit_event.other, exit_event.entered), (sensor, actor, False))
        world.remove(actor.entity)
        self.assertEqual(world.events, ())
        self.assertEqual(world.step_sensors(), ())


class TickTests(TestCase):
    def test_sensor_replay_at_different_render_rates(self) -> None:
        def replay(fps: int) -> tuple[Vec2, list[tuple[int, bool]]]:
            scene, world = Scene(), CollisionWorld2D()
            scene.collision2d = world
            actor = scene.add_collider(scene.add(Transform2D()), Circle2D(1))
            scene.add_collider(scene.add(Transform2D(position=Vec2(7, 0))), Box2D(2, 10), sensor=True)
            scene.add_collider(scene.add(Transform2D(position=Vec2(20, 0))), Box2D(2, 100))
            tick = 0
            events: list[tuple[int, bool]] = []

            def update(seconds: float) -> None:
                nonlocal tick
                events.extend((tick, e.entered) for e in world.events)
                tick += 1
                world.move_and_slide(actor, Vec2(64 * seconds, 16 * seconds))

            loop = _Loop(SceneManager(scene), update, None, None, None, Event())
            for _ in range(fps):
                loop.frame(1 / fps)
            self.assertEqual(tick, 64)
            loop.close()
            return actor.transform.position, events

        self.assertEqual(replay(32), replay(128))
        pos, events = replay(64)
        self.assertEqual(pos, Vec2(18, 16))
        self.assertEqual(events, [(5, True), (10, False)])

    def test_pause_step_remove_and_switch_clear_contacts(self) -> None:
        world = CollisionWorld2D()
        scene = Scene(collision2d=world)
        sensor = scene.add_collider(scene.add(Transform2D()), Box2D(2, 2), sensor=True)
        entity = scene.add(Transform2D())
        scene.add_collider(entity, Circle2D(1))
        manager = SceneManager(scene)
        sim = Simulation(paused=True)
        loop = _Loop(manager, None, None, FixedStep(hz=32), sim, Event())
        loop.frame(1)
        self.assertEqual(world.events, ())
        sim.step()
        loop.frame(0)
        self.assertEqual(len(world.events), 1)
        scene.remove(entity)
        self.assertEqual(world.colliders, (sensor,))
        self.assertEqual(world.events, ())
        scene.add_collider(scene.add(Transform2D()), Circle2D(1))
        sim.step()
        loop.frame(0)
        self.assertEqual(len(world.events), 1)
        manager.switch_to(Scene())
        loop.frame(0)
        self.assertEqual(world.events, ())
        loop.close()
