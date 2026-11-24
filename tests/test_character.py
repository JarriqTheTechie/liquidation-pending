from math import cos, radians, sin, tan
from unittest import TestCase

from engine import CharacterController
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall
from engine.example.character_workshop import CharacterWorkshop
from engine.geometry import Position, Transform
from tests.verify_character import replay, verify_course


SIZE = Bounds(width=0.6, height=1.4, depth=0.6)
DT = 1 / 64


class CharacterTests(TestCase):
    def test_workshop_drop_head_bump_landing_and_ledge(self) -> None:
        verify_course(replay(None))

    def test_workshop_ramp_connects_lower_floor_to_moving_platform(self) -> None:
        workshop = CharacterWorkshop()
        body = CharacterController(workshop.world, position=Position(x=-8, y=0.7), bounds=workshop.size)
        walked_on_ramp = False
        for _ in range(160):
            workshop.animation.update(DT)
            body.step(DT, planar_velocity=Position(x=4))
            if body.support is workshop.platform:
                break
            if body.ground_normal and body.ground_normal.x < -0.3:
                walked_on_ramp = True
        self.assertTrue(walked_on_ramp)
        self.assertIs(body.support, workshop.platform)

    def test_jump_speed_and_gravity_are_project_settings(self) -> None:
        floor = Wall(center=Position(y=-0.5), bounds=Bounds(width=12, height=1, depth=12))
        world = CollisionWorld([floor])
        body = CharacterController(world, position=Position(y=0.7), bounds=SIZE, jump_speed=4, gravity=8)
        self.assertTrue(body.grounded)
        start = body.position
        body.step(0.25, jump=True)
        self.assertAlmostEqual(body.position.y - start.y, 0.75)
        self.assertEqual(body.vertical_velocity, 2)
        self.assertIsNone(body.ground_normal)
        body.step(0.25, jump=True)  # An airborne press cannot start a second jump.
        self.assertAlmostEqual(body.position.y - start.y, 1)
        self.assertEqual(body.vertical_velocity, 0)
        body.step(0.5)
        self.assertIs(body.support, floor)
        self.assertAlmostEqual(body.position.y, start.y)

    def test_walkable_ramp_up_and_down_past_the_snap_distance(self) -> None:
        angle = radians(30)
        ramp = BoxCollider(bounds=Bounds(width=30, height=0.2, depth=3), transform=Transform(roll_degrees=30))
        world = CollisionWorld(colliders=[ramp])
        start_y = SIZE.height/2 + SIZE.width/2*tan(angle) + 0.1/cos(angle)
        # Inclusive slope limit. Each downhill tick drops farther than the configured 1 cm snap.
        body = CharacterController(world, position=Position(y=start_y), bounds=SIZE, max_slope_degrees=30,
                                   ground_snap_distance=0.01)
        expected_normal = Position(x=-sin(angle), y=cos(angle))
        for speed in (3, -3):
            start = body.position
            for _ in range(12):
                body.step(1/32, planar_velocity=Position(x=speed))
                self.assertIs(body.support, ramp)
                self.assertEqual(body.vertical_velocity, 0)
                assert body.ground_normal is not None
                self.assertAlmostEqual(body.ground_normal.dot(expected_normal), 1)
                self.assertAlmostEqual(body.position.y, start_y + body.position.x*tan(angle), places=6)
                self.assertFalse(world.would_collide(SIZE, at=body.position))
            self.assertGreater(speed * (body.position.y - start.y), 0)

    def test_steep_face_does_not_become_ground_or_lift_horizontal_motion(self) -> None:
        ramp = BoxCollider(bounds=Bounds(width=12, height=0.2, depth=6), transform=Transform(roll_degrees=55))
        angle = radians(55)
        surface = 0.7 + 0.3*tan(angle) + 0.1/cos(angle)
        world = CollisionWorld(colliders=[ramp])
        body = CharacterController(world, position=Position(y=surface+1e-7), bounds=SIZE, max_slope_degrees=45)
        for _ in range(30):
            body.step(DT, planar_velocity=Position(x=3, z=1), jump=True)
            self.assertFalse(body.grounded)
            self.assertIsNone(body.ground_normal)
            self.assertLessEqual(body.position.y, surface+1e-6)
            self.assertFalse(world.would_collide(SIZE, at=body.position))
        self.assertLess(body.position.y, surface)
        self.assertGreater(body.position.z, 0.4)

    def test_translating_rotating_and_tilting_support_and_jump_release(self) -> None:
        parent = Transform()
        pose = Transform(position=Position(y=1.75))
        pose.reparent(parent)
        platform = BoxCollider(bounds=Bounds(width=4, height=0.5, depth=4), transform=pose)
        world = CollisionWorld(colliders=[platform])
        body = CharacterController(world, position=Position(x=1, y=2.7), bounds=SIZE)
        parent.position = Position(x=2, y=0.5)
        parent.rotation_y_degrees = 90
        body.step(DT)
        self.assertIs(body.support, platform)
        self.assertAlmostEqual(body.position.x, 2)
        self.assertAlmostEqual(body.position.y, 3.2, places=6)
        self.assertAlmostEqual(body.position.z, -1)
        pose.pitch_degrees = 15
        body.step(DT)
        self.assertIs(body.support, platform)
        assert body.ground_normal is not None
        self.assertAlmostEqual(body.ground_normal.y, cos(radians(15)))
        self.assertFalse(world.would_collide(SIZE, at=body.position))
        launch = body.step(DT, jump=True)
        self.assertIsNone(body.support)
        parent.position = Position(x=30)
        body.step(DT)
        self.assertEqual((body.position.x, body.position.z), (launch.x, launch.z))

    def test_platform_carry_sweeps_walls_and_releases_removed_support(self) -> None:
        pose = Transform()
        platform = BoxCollider(bounds=Bounds(width=20, height=1, depth=4), transform=pose)
        wall = Wall(center=Position(x=2, y=2), bounds=Bounds(width=0.02, height=4, depth=4))
        world = CollisionWorld([wall])
        registration = world.register(platform, layer=2)
        body = CharacterController(world, position=Position(y=1.2), bounds=SIZE)
        pose.position = Position(x=5)
        body.step(DT)
        self.assertAlmostEqual(body.position.x, 1.69)
        self.assertIs(body.support, platform)
        self.assertFalse(world.would_collide(SIZE, at=body.position))
        world.remove(registration)
        pose.position = Position(x=-50)
        last = body.position
        body.step(DT, jump=True)
        self.assertIsNone(body.support)
        self.assertEqual(body.position.x, last.x)
        self.assertLess(body.position.y, last.y)

    def test_walk_off_stops_platform_carry_immediately(self) -> None:
        pose = Transform()
        platform = BoxCollider(bounds=Bounds(width=2, height=0.5, depth=3), transform=pose)
        body = CharacterController(CollisionWorld(colliders=[platform]), position=Position(x=1, y=0.95), bounds=SIZE)
        self.assertIs(body.support, platform)
        edge = body.step(0.1, planar_velocity=Position(x=5))
        self.assertIsNone(body.support)
        self.assertLess(body.vertical_velocity, 0)
        pose.position = Position(z=10)
        pose.rotation_y_degrees = 90
        body.step(DT)
        self.assertEqual((edge.x, edge.z), (body.position.x, body.position.z))
        self.assertLess(body.position.y, edge.y)

    def test_ground_snap_bridges_small_steps_only_while_supported(self) -> None:
        top = Wall(center=Position(y=-0.5), bounds=Bounds(width=2, height=1, depth=4))
        lower = Wall(center=Position(x=3, y=-0.6), bounds=Bounds(width=4, height=1, depth=4))
        world = CollisionWorld([top, lower])
        for snap, should_land in ((0.12, True), (0.01, False)):
            body = CharacterController(world, bounds=SIZE, position=Position(x=1, y=0.7), ground_snap_distance=snap)
            body.step(0.1, planar_velocity=Position(x=4))
            self.assertEqual(body.grounded, should_land)
            if should_land:
                self.assertIs(body.support, lower)
        falling = CharacterController(world, bounds=SIZE, position=Position(x=3, y=0.65), ground_snap_distance=0.12)
        falling.step(DT)
        self.assertFalse(falling.grounded)
        self.assertLess(falling.vertical_velocity, 0)

    def test_long_jump_tick_sweeps_both_sides_of_apex(self) -> None:
        floor = Wall(center=Position(y=-0.5), bounds=Bounds(width=6, height=1, depth=6))
        ceiling = Wall(center=Position(y=1.62), bounds=Bounds(width=6, height=0.04, depth=6))
        body = CharacterController(CollisionWorld([floor, ceiling]), position=Position(y=0.7),
                                   bounds=SIZE, jump_speed=6, gravity=12)
        # The unobstructed jump would still be near its apex after this tick.
        body.step(0.5, jump=True)
        self.assertIs(body.support, floor)
        self.assertAlmostEqual(body.position.y, 0.7, places=6)

    def test_layers_zero_time_and_invalid_inputs(self) -> None:
        platform = Wall(center=Position(), bounds=Bounds(width=4, height=1, depth=4))
        world = CollisionWorld([platform])
        body = CharacterController(world, position=Position(y=1.2), bounds=SIZE, layers=2)
        self.assertFalse(body.grounded)
        p = body.position
        self.assertEqual(body.step(0, jump=True), p)
        with self.assertRaises(ValueError):
            body.step(-1)
        with self.assertRaises(ValueError):
            body.step(DT, planar_velocity=Position(y=1))
        with self.assertRaises(ValueError):
            CharacterController(world, position=p, max_slope_degrees=90)
        self.assertLess(body.step(DT).y, p.y)
