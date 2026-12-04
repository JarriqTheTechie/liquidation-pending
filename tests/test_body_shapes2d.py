import unittest

import engine
from engine import Box2D, Capsule2D, Circle2D, ConvexPolygon2D, DynamicBody2D, Polygon2D, Transform2D, Vec2


class BodyShapes(unittest.TestCase):
    def test_playtest_contact_overlay_names_shapes_and_live_contact_normals(self):
        from engine.physics_debug2d import ContactInspector

        scene = engine.Scene()
        player = scene.add(Transform2D(), name="Player")
        mover = scene.add_collider(player, Capsule2D(2, 6))
        scene.add_collider(scene.add(Transform2D(position=Vec2(10, 0)), name="Wall"), Box2D(4, 12))
        scene.add_collider(scene.add(Transform2D(position=Vec2(6, 0)), name="Area"), Circle2D(4), sensor=True)
        overlay = ContactInspector(scene, "Player")
        scene.collision2d.debug_contacts = {}
        scene.collision2d.move_and_slide(mover, Vec2(20, 0))
        overlay.draw()
        self.assertIn("Wall (-1.00, 0.00)", overlay.label.text.replace("-0.00", "0.00"))
        self.assertIn("Trigger Area", overlay.label.text)
        self.assertTrue(overlay.lines[0].visible)
        mover.transform.position = Vec2(-20, 0)
        scene.collision2d.debug_contacts = {}
        overlay.draw()
        self.assertIn("No contacts", overlay.label.text)
        self.assertTrue(any(not line.visible for line in overlay.lines))

    def test_sweeps_use_the_capsule_and_not_its_bounding_rectangle(self):
        scene = engine.Scene()
        capsule = scene.add_collider(scene.add(Transform2D()), Capsule2D(2, 10))
        world = scene.collision2d
        self.assertEqual(world.point(Vec2(1.8, 4.8)), ())
        self.assertEqual(world.point(Vec2(0, 4.8)), (capsule,))
        target = scene.add_collider(
            scene.add(Transform2D(position=Vec2(10, 0))),
            ConvexPolygon2D((Vec2(-1, -3), Vec2(1, -3), Vec2(1, 3), Vec2(-1, 3))),
        )
        hit = world.sweep(capsule, Vec2(20, 0))
        self.assertIs(hit.collider, target)
        self.assertAlmostEqual(hit.distance, 7.0)
        self.assertEqual(hit.normal, Vec2(-1, 0))

    def test_concave_boundary_preserves_empty_corner_and_validates_shape(self):
        scene = engine.Scene()
        shape = Polygon2D(tuple(Vec2(x, y) for x, y in [(0, 0), (8, 0), (8, 2), (2, 2), (2, 8), (0, 8)]))
        area = scene.add_collider(scene.add(Transform2D()), shape, sensor=True)
        world = scene.collision2d
        self.assertIn(area, world.point(Vec2(1, 6)))
        self.assertNotIn(area, world.point(Vec2(6, 6)))
        with self.assertRaises(ValueError):
            ConvexPolygon2D(shape.points)
        with self.assertRaises(ValueError):
            Polygon2D((Vec2(0, 0), Vec2(4, 4), Vec2(4, 0), Vec2(0, 4)))

    def test_relative_sweep_impulses_and_gravity(self):
        scene = engine.Scene()

        def ball(x, speed):
            pose = Transform2D(position=Vec2(x, 0))
            collider = scene.add_collider(scene.add(pose), Circle2D(1))
            body = DynamicBody2D(pose, gravity=Vec2(), velocity=Vec2(speed, 0), restitution=1)
            scene.collision2d.add_dynamic(collider, body)
            return body

        a, b = ball(0, 50), ball(20, -50)
        scene.collision2d.step_dynamics(0.2)
        self.assertEqual((a.velocity.x, b.velocity.x), (-50, 50))
        self.assertAlmostEqual(a.transform.position.x, 8.0)
        self.assertAlmostEqual(b.transform.position.x, 12.0)
        a.apply_force(Vec2(20, 0))
        scene.collision2d.step_dynamics(0.1)
        self.assertEqual(a.velocity.x, -48)
        scene.add_collider(scene.add(Transform2D(position=Vec2(0, 8))), Box2D(200, 2))
        a.velocity = Vec2()
        a.gravity = Vec2(0, 100)
        a.restitution = 0
        for _ in range(100):
            scene.collision2d.step_dynamics(0.01)
        self.assertAlmostEqual(a.transform.position.y, 6.0)
        self.assertAlmostEqual(a.velocity.y, 0.0)
