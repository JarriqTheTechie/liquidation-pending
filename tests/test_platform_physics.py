from json import loads, dumps
from math import sqrt
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall
from engine.geometry import MeshData, Position, Transform
from engine.raycast import Ray


CUBE = Bounds(width=1, height=1, depth=1)
FLOOR = Wall(center=Position(y=-.5), bounds=Bounds(width=30, height=1, depth=30), surface="wood")


class ContactTests(TestCase):
    def test_surface_and_resolved_speed_across_dock_and_rotating_platform(self) -> None:
        dock = Wall(center=Position(x=-2, y=-.25), bounds=Bounds(width=4, height=.5, depth=4), surface="wood")
        deck = BoxCollider(bounds=dock.bounds, transform=Transform(position=Position(x=2, y=-.25)), surface="metal")
        end = Wall(center=Position(x=3, y=1), bounds=Bounds(width=.2, height=2, depth=3))
        world = CollisionWorld([dock, end], colliders=[deck])
        body = engine.CharacterController(world, position=Position(x=-1, y=.9))

        def surface(expected: str) -> None:
            hit = world.raycast(Ray(origin=body.position, direction=Position(y=-1)))
            assert hit is not None
            self.assertEqual(hit.surface, expected)
            self.assertEqual(body.ground_surface, expected)

        surface("wood")
        for _ in range(40):
            deck.transform.position += Position(z=.001)
            body.step(.025, planar_velocity=Position(x=2))
        surface("metal")
        self.assertAlmostEqual(body.relative_planar_speed, 2.)
        previous = body.position
        deck.transform.rotation_y_degrees += 4
        deck.transform.position += Position(z=.1)
        body.step(.025)
        self.assertNotEqual(body.position, previous)
        self.assertAlmostEqual(body.relative_planar_speed, 0.)
        for _ in range(60):
            body.step(.025, planar_velocity=Position(x=2))
        self.assertAlmostEqual(body.relative_planar_speed, 0., places=5)
        body.step(.025, jump=True)
        self.assertIsNone(body.ground_surface)

    def test_speed_relative_to_deck_sliding_beneath_a_blocked_rider(self) -> None:
        deck = BoxCollider(bounds=Bounds(width=5, height=.2, depth=2), transform=Transform(), surface="metal")
        wall = Wall(center=Position(x=.5, y=1), bounds=Bounds(width=.4, height=2, depth=3))
        world = CollisionWorld([wall], colliders=[deck])
        rider = engine.CharacterController(world, position=Position(y=1.))
        deck.transform.position = Position(x=.1)
        rider.step(.1)
        self.assertAlmostEqual(rider.position.x, 0.)
        self.assertEqual(rider.ground_surface, "metal")
        self.assertAlmostEqual(rider.relative_planar_speed, 1.)

    def test_scene_version_surface_round_trip_and_mesh_hit(self) -> None:
        with TemporaryDirectory() as temp:
            path = Path(temp) / "test.json"
            world = CollisionWorld()
            level = engine.SceneFile(scene=engine.Scene(), collision=world, assets=engine.AssetDirectory(temp))
            engine.save_scene(path, level)
            self.assertEqual(loads(path.read_text())["version"], 1)
            world.register(FLOOR)
            world.register(BoxCollider(bounds=CUBE, transform=Transform(position=Position(x=3, y=.5)), surface="metal"))
            engine.save_scene(path, level)
            record = loads(path.read_text())
            self.assertEqual(record["version"], 11)
            loaded = engine.load_scene(path)
            for x, label in ((0, "wood"), (3, "metal")):
                hit = loaded.pick(Ray(origin=Position(x=x, y=3), direction=Position(y=-1)))
                assert hit is not None
                self.assertEqual(hit.surface, label)
            record["version"] = 9
            path.write_text(dumps(record))
            with self.assertRaisesRegex(ValueError, "scene format 11"):
                engine.load_scene(path)
        world = CollisionWorld()
        world.register_mesh(MeshData.cube(), surface="stone")
        mesh_hit = world.raycast(Ray(origin=Position(y=3), direction=Position(y=-1)))
        assert mesh_hit is not None
        self.assertEqual(mesh_hit.surface, "stone")


    def test_named_part_and_prefab_surfaces_survive_reload(self) -> None:
        assets = Path(__file__).resolve().parents[1] / "engine/example/levels/gates"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            prefab = loads((assets / "barrier.prefab.json").read_text())
            prefab["version"] = 5
            prefab["colliders"]["bar"]["surface"] = "steel"
            (root / "gate.json").write_text(dumps(prefab))
            copyfile(assets / "barrier.glb", root / "barrier.glb")
            level = engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(root))
            level.place_prefab("gate.json", name="gate")
            level.attach_mesh_collider("gate", "Bar", name="skin", surface="paint")
            level.attach_box("gate", "Bar", name="grip", bounds=CUBE, surface="rubber")
            scene_path = root / "scene.json"
            engine.save_scene(scene_path, level)
            self.assertEqual(loads(scene_path.read_text())["version"], 11)
            loaded = engine.load_scene(scene_path)
            loaded.assets.reload("barrier.glb")
            for name, label in (("bar", "steel"), ("skin", "paint"), ("grip", "rubber")):
                self.assertEqual(loaded.part_collider("gate", name).collider.surface, label)


class RigidBodyTests(TestCase):
    def test_high_speed_elastic_collision_exchanges_momentum_by_mass(self) -> None:
        world = CollisionWorld()
        physics = engine.PhysicsWorld(world, gravity=Position())
        a = physics.add_box(CUBE, position=Position(x=-4), mass=2, restitution=1, friction=0)
        b = physics.add_box(CUBE, position=Position(), restitution=1, friction=0)
        a.apply_impulse(Position(x=120))
        physics.step(.1)
        self.assertAlmostEqual(a.velocity.x, 20)
        self.assertAlmostEqual(b.velocity.x, 80)
        self.assertAlmostEqual(a.transform.position.x, 0)
        self.assertAlmostEqual(b.transform.position.x, 4)
        self.assertFalse(a.collider.overlaps(CUBE, at=b.transform.position))
        physics.remove(b)
        self.assertNotIn(b.registration, world)
        world.remove(a.registration)
        pose = a.transform.position
        physics.step(1.)
        self.assertEqual(a.transform.position, pose)

    def test_friction_and_restitution_on_static_floor_and_mesh(self) -> None:
        world = CollisionWorld()
        world.register_mesh(MeshData.cube(), transform=Transform(position=Position(y=-.5)))
        physics = engine.PhysicsWorld(world)
        ball = physics.add_box(CUBE, position=Position(y=2), restitution=.7)
        ball.apply_impulse(Position(y=-10))
        physics.step(.2)
        self.assertGreater(ball.transform.position.y, .5)
        self.assertAlmostEqual(ball.velocity.y, (10 + 9.81*.2)*.7)
        for grip in (0., .5):
            world = CollisionWorld([FLOOR])
            physics = engine.PhysicsWorld(world)
            box = physics.add_box(CUBE, position=Position(y=.5), friction=grip)
            box.apply_impulse(Position(x=2))
            engine.run_headless(scene=engine.Scene(physics=physics), ticks=64)
            self.assertAlmostEqual(box.velocity.x, 2. if grip == 0 else 0.)
            self.assertAlmostEqual(box.transform.position.y, .5)

    def test_dynamic_crate_stays_queryable_and_out_of_static_level_data(self) -> None:
        floor = Wall(bounds=FLOOR.bounds, center=FLOOR.center)
        world = CollisionWorld([floor])
        physics = engine.PhysicsWorld(world)
        crate = physics.add_box(CUBE, position=Position(y=.5), surface="metal")
        self.assertTrue(crate.registration.dynamic)
        self.assertEqual([r.collider for r in world.registrations if not r.dynamic], [floor])
        ray = Ray(origin=Position(y=3), direction=Position(y=-1))
        hit = world.raycast(ray)
        assert hit is not None
        self.assertIs(hit.collider, crate.collider)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "level.json"
            level = engine.SceneFile(scene=engine.Scene(physics=physics), collision=world,
                                     assets=engine.AssetDirectory(directory))
            engine.save_scene(path, level)
            saved = loads(path.read_text())
            self.assertEqual(saved["version"], 1)
            self.assertEqual(len(saved["colliders"]), 1)
            reloaded = engine.load_scene(path)
            self.assertEqual(len(reloaded.collision.registrations), 1)
            floor_hit = reloaded.collision.raycast(ray)
            assert floor_hit is not None
            self.assertAlmostEqual(floor_hit.position.y, 0.)

    def test_loaded_stack_allows_an_independent_crate_to_move(self) -> None:
        physics = engine.PhysicsWorld(CollisionWorld([FLOOR]))
        lower = physics.add_box(CUBE, position=Position(y=.5))
        upper = physics.add_box(CUBE, position=Position(y=1.5), mass=40)
        sliding = physics.add_box(CUBE, position=Position(x=3, y=.5), friction=0.)
        sliding.apply_impulse(Position(z=1.))
        for _ in range(60):
            physics.step(1/60)
        self.assertAlmostEqual(lower.transform.position.y, .5)
        self.assertAlmostEqual(upper.transform.position.y, 1.5)
        self.assertAlmostEqual(sliding.transform.position.z, 1.)
        self.assertAlmostEqual(upper.velocity.y, 0.)

    def test_invalid_body_does_not_leave_a_registration(self) -> None:
        world = CollisionWorld([FLOOR])
        physics = engine.PhysicsWorld(world)
        for mass, friction, bounce in ((0, .5, 0), (1, -.1, 0), (1, .5, 1.1)):
            with self.assertRaises(ValueError):
                physics.add_box(CUBE, position=Position(y=2), mass=mass, friction=friction, restitution=bounce)
        with self.assertRaisesRegex(ValueError, "clear"):
            physics.add_box(CUBE, position=Position(y=-.5))
        self.assertEqual(len(world.registrations), 1)


class SplineAndCameraTests(TestCase):
    def test_distance_through_bends_for_platform_and_parented_camera(self) -> None:
        points = {"dock": Position(), "bend": Position(x=2, z=1), "bend2": Position(x=-2, z=3),
                  "far": Position(x=1, z=6)}
        path = engine.SplinePath(points)
        for name, point in points.items():
            self.assertEqual(path.sample(path.distance_at(name)), point)
        platform, camera = Transform(), engine.Camera()
        camera.reparent(Transform(position=Position(x=4, y=-3), rotation_y_degrees=90))
        followers = [engine.SplineFollower(path, target, speed=2) for target in (platform, camera)]
        previous = platform.position
        for _ in range(int(path.length/.01)):
            for follower in followers:
                follower.update(.005)
            self.assertAlmostEqual((camera.to_world(Position()) - platform.position).length(), 0.)
            self.assertAlmostEqual((platform.position-previous).length(), .01, delta=.00025)
            previous = platform.position
        followers[0].update(1)
        self.assertEqual(platform.position, points["far"])
        loop = engine.SplinePath(points, closed=True)
        self.assertEqual(loop.sample(loop.length), points["dock"])
        self.assertEqual(loop.sample(-.1), loop.sample(loop.length-.1))

    def test_chase_camera_corner_low_ceiling_immediate_pull_in_and_eased_return(self) -> None:
        width = Bounds(width=.2, height=4, depth=8)
        wall = Wall(center=Position(x=-2, y=1), bounds=width)
        back = Wall(center=Position(z=-2, y=1), bounds=Bounds(width=8, height=4, depth=.2))
        roof = Wall(center=Position(x=4, y=2), bounds=Bounds(width=3, height=.2, depth=6))
        world = CollisionWorld([wall, back, roof])
        target = Transform(position=Position(y=1))
        radius = .2
        camera = engine.ThirdPersonCamera(world, target, preferred_distance=4, direction=Position(x=-1, z=-1),
                                          radius=radius)
        box = Bounds(width=2*radius, height=2*radius, depth=2*radius)
        for _ in range(24):
            target.position += Position(x=-.05, z=-.05)
            camera.update(1/30)
            self.assertFalse(world.would_collide(box, at=camera.position))
        self.assertAlmostEqual(camera.distance, .5*sqrt(2), places=5)
        self.assertAlmostEqual(camera.forward().dot(target.position-camera.position), camera.distance)
        target.position = Position(x=4, y=1)
        camera.direction = Position(y=1)
        for _ in range(60):
            camera.update(.1)
        self.assertAlmostEqual(camera.position.y, 1.7, places=5)
        self.assertFalse(world.would_collide(box, at=camera.position))
        target.position = Position(x=8, y=1)
        camera.update(.05)
        self.assertGreater(camera.distance, .7)
        self.assertLess(camera.distance, 2.)
        for _ in range(60):
            camera.update(.1)
        self.assertAlmostEqual(camera.distance, 4.)
