from dataclasses import replace
from math import nan
from unittest import TestCase

from engine import (
    Box2D, CharacterController2D, Circle2D, CollisionWorld2D, Entity, MobilitySettings2D, PlatformerController2D,
    PlatformerSettings2D, PlatformMotion2D, TopDownController2D, TopDownSettings2D, Transform2D, Vec2,
)


STEP = 1 / 64


class CharacterTests(TestCase):
    def test_optional_sprint_and_dodge_use_direction_and_recovery(self) -> None:
        world = CollisionWorld2D()
        actor = world.add(Entity(), Transform2D(), Box2D(2, 2))
        body = TopDownController2D(world, actor, settings=TopDownSettings2D(speed=80., acceleration=10000.),
                                  mobility=MobilitySettings2D(sprint_multiplier=1.5, dodge_speed=240.,
                                                              dodge_duration=2 * STEP, dodge_cooldown=STEP))
        self.assertEqual(body.step(STEP, Vec2(1, 0), sprint=True).velocity, Vec2(120, 0))
        dodge = body.step(STEP, Vec2(0, -1), dodge_pressed=True)
        self.assertEqual(dodge.velocity, Vec2(0, -240))
        self.assertEqual(body.step(STEP, Vec2(1, 0), dodge_pressed=True).velocity, Vec2(0, -240))
        body.step(STEP, Vec2(-1, 0), dodge_pressed=True)
        self.assertIsNone(body.dodge_direction)
        self.assertEqual(body.step(STEP, dodge_pressed=True).velocity, Vec2(-240, 0))
        body.teleport(Vec2())
        self.assertEqual(body.step(STEP, dodge_pressed=True).velocity, Vec2(240, 0))

        platform_world = CollisionWorld2D()
        actor = platform_world.add(Entity(), Transform2D(), Box2D(2, 2))
        platform_world.add(Entity(), Transform2D(position=Vec2(0, 2)), Box2D(100, 2))
        platformer = PlatformerController2D(platform_world, actor, mobility=MobilitySettings2D(dodge_speed=240.))
        jump = platformer.step(STEP, horizontal=-1., jump_pressed=True, jump_held=True, dodge_pressed=True)
        self.assertEqual(jump.velocity.x, -240.)
        self.assertLess(jump.velocity.y, 0.)

    def test_slide_reports_floor_wall_ceiling_and_velocity(self) -> None:
        world = CollisionWorld2D()
        actor = world.add(Entity(), Transform2D(), Box2D(2, 2))
        world.add(Entity(), Transform2D(position=Vec2(1, 1)), Box2D(20, 20), sensor=True)
        floor = world.add(Entity(), Transform2D(position=Vec2(0, 6)), Box2D(60, 2))
        wall = world.add(Entity(), Transform2D(position=Vec2(6, 0)), Box2D(2, 60))
        ceiling = world.add(Entity(), Transform2D(position=Vec2(0, -6)), Box2D(60, 2))
        body = CharacterController2D(world, actor)
        landing = body.move(Vec2(20, 10), 1)
        self.assertEqual(landing.travel, Vec2(4, 4))
        self.assertEqual(landing.velocity, Vec2())
        self.assertEqual(tuple(h.collider for h in landing.contacts), (wall, floor))
        assert landing.wall and landing.floor
        self.assertEqual((landing.wall.normal, landing.floor.normal), (Vec2(-1, 0), Vec2(0, -1)))
        self.assertIs(body.support, floor)
        rising = body.move(Vec2(-1, -20), 1)
        self.assertAlmostEqual(rising.travel.x, -1)
        self.assertAlmostEqual(rising.travel.y, -8)
        self.assertEqual(rising.velocity, Vec2(-1, 0))
        self.assertIsNone(rising.support)
        assert rising.ceiling
        self.assertIs(rising.ceiling.collider, ceiling)

    def test_circle_rides_parented_moving_one_way_and_can_jump_through(self) -> None:
        world = CollisionWorld2D()
        actor = world.add(Entity(), Transform2D(), Circle2D(1))
        parent = Transform2D(position=Vec2(0, 2))
        platform = world.add(Entity(), Transform2D(parent=parent), Box2D(20, 2), one_way=True)
        body = CharacterController2D(world, actor)
        self.assertIs(body.support, platform)
        for position in (Vec2(2, 4), Vec2(4, -1), Vec2(-1, 2)):
            parent.position = position
            result = body.move(Vec2(), STEP)
            self.assertIs(result.support, platform)
            self.assertEqual(body.position, position - Vec2(0, 2))
            self.assertEqual(body.velocity, Vec2())
        body.teleport(Vec2(0, 9))
        self.assertIsNone(body.support)
        body.move(Vec2(0, -12), 1)
        self.assertEqual(body.position, Vec2(0, -3))
        self.assertIs(body.move(Vec2(0, 10), 1).support, platform)
        body.move(Vec2(0, -20), STEP)
        self.assertIsNone(body.support)
        parent.position = Vec2(70, 30)
        self.assertAlmostEqual(body.move(Vec2(), STEP).travel.x, 0)

    def test_carry_respects_obstructions_and_support_removal(self) -> None:
        world = CollisionWorld2D()
        actor = world.add(Entity(), Transform2D(), Box2D(2, 2))
        platform = world.add(Entity(), Transform2D(position=Vec2(0, 2)), Box2D(30, 2), one_way=True)
        wall = world.add(Entity(), Transform2D(position=Vec2(3, 0)), Box2D(2, 20))
        body = CharacterController2D(world, actor)
        platform.transform.position = Vec2(10, 2)
        result = body.move(Vec2(), STEP)
        self.assertEqual(result.travel, Vec2(1, 0))
        assert result.wall
        self.assertIs(result.wall.collider, wall)
        self.assertIs(result.support, platform)
        world.remove(platform)
        platform.transform.position = Vec2(100, 2)
        self.assertFalse(body.grounded)
        self.assertEqual(body.move(Vec2(), STEP).travel, Vec2())
        self.assertIsNone(body.support)

    def test_rising_platform_intercepts_two_airborne_riders_without_tunneling(self) -> None:
        world = CollisionWorld2D()
        lift = world.add(Entity(), Transform2D(position=Vec2(0, 5)), Box2D(40, 2), one_way=True)
        world.track_platform(lift)
        bodies = [CharacterController2D(world, world.add(Entity(), Transform2D(position=Vec2(x, 0)), Box2D(2, 2)))
                  for x in (-5, 5)]
        lift.transform.position = Vec2(0, -5)
        for body, vy in zip(bodies, (0., -2.), strict=True):
            result = body.move(Vec2(0, vy), 1)
            self.assertAlmostEqual(body.position.y, -7.)
            self.assertIs(result.support, lift)
            self.assertEqual(result.velocity, Vec2())
            self.assertEqual(body.move(Vec2(), 1).travel, Vec2())

    def test_one_way_moving_surface_leaves_a_faster_jumper_and_its_underside_open(self) -> None:
        world = CollisionWorld2D()
        lift = world.add(Entity(), Transform2D(position=Vec2(0, 5)), Box2D(40, 2), one_way=True)
        world.track_platform(lift)
        faster = CharacterController2D(world, world.add(Entity(), Transform2D(), Box2D(2, 2)))
        under = CharacterController2D(world, world.add(Entity(), Transform2D(position=Vec2(10, 8)), Circle2D(1)))
        lift.transform.position = Vec2(0, -5)
        for body in (faster, under):
            result = body.move(Vec2(0, -20), 1)
            self.assertEqual(result.travel, Vec2(0, -20))
            self.assertIsNone(result.support)

    def test_walk_off_and_teleport_discard_old_support(self) -> None:
        world = CollisionWorld2D()
        parent = Transform2D(scale=Vec2(2, 2))
        actor = world.add(Entity(), Transform2D(parent=parent), Box2D(1, 1))
        platform = world.add(Entity(), Transform2D(position=Vec2(0, 2)), Box2D(4, 2))
        body = CharacterController2D(world, actor)
        self.assertIsNone(body.move(Vec2(8, 0), 1).support)
        platform.transform.position = Vec2(0, 5)
        self.assertEqual(body.move(Vec2(), STEP).travel, Vec2())
        body.teleport(Vec2(0, 3))
        self.assertEqual(actor.transform.position, Vec2(0, 1.5))
        self.assertIs(body.support, platform)
        body.teleport(Vec2(30, 7))
        platform.transform.position = Vec2(50, 5)
        self.assertEqual(body.move(Vec2(), STEP).travel, Vec2())

    def test_platform_path_uses_distance_and_reverses_without_endpoint_drift(self) -> None:
        pose = Transform2D(position=Vec2(5, 6))
        path = PlatformMotion2D(pose, travel=Vec2(3, -4), speed=10)
        path.step(.25)
        self.assertEqual(pose.position, Vec2(6.5, 4))
        path.step(.25)
        self.assertEqual(pose.position, Vec2(8, 2))
        path.step(100.25)
        self.assertEqual(pose.position, Vec2(6.5, 4))
        path.reset()
        self.assertEqual(pose.position, Vec2(5, 6))

    def test_platformer_zero_grace_still_jumps_from_floor_and_release_cuts_height(self) -> None:
        world = CollisionWorld2D()
        actor = world.add(Entity(), Transform2D(), Circle2D(1))
        world.add(Entity(), Transform2D(position=Vec2(0, 2)), Box2D(30, 2))
        settings = PlatformerSettings2D(jump_buffer=0., coyote_time=0.)
        body = PlatformerController2D(world, actor, settings=settings)
        rise = body.step(STEP, horizontal=1, jump_pressed=True, jump_held=True)
        self.assertEqual(rise.velocity, Vec2(settings.acceleration * STEP, -settings.jump + settings.gravity * STEP))
        self.assertFalse(rise.grounded)
        short = body.step(STEP, horizontal=1)
        self.assertEqual(short.velocity.y, -settings.release_speed + settings.gravity * STEP)
        body.launch(Vec2(1, -295), position=Vec2(0, -20))
        self.assertLess(body.step(STEP).velocity.y, -settings.release_speed)
        body.teleport(Vec2(0, 0))
        self.assertTrue(body.grounded)
        self.assertEqual(body.velocity, Vec2())
        body.teleport(Vec2(100, -3))
        self.assertGreater(body.step(STEP, jump_pressed=True).velocity.y, 0)

    def test_zero_time_and_invalid_inputs_do_not_advance(self) -> None:
        world = CollisionWorld2D()
        actor = world.add(Entity(), Transform2D(), Circle2D(1))
        body = PlatformerController2D(world, actor)
        self.assertIs(body.step(0, jump_pressed=True), body.motion)
        for seconds in (-1., nan):
            with self.assertRaises(ValueError):
                body.step(seconds)
        with self.assertRaises(ValueError):
            body.step(STEP, horizontal=nan)
        self.assertEqual(body.position, Vec2())
        for invalid in ({"speed": 0.}, {"braking": nan}, {"release_speed": -1.}, {"coyote_time": -1.}):
            with self.assertRaises(ValueError):
                replace(body.settings, **invalid)
