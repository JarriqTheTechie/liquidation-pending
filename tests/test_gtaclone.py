from pathlib import Path
from unittest import TestCase

from engine.example.gtaclone import city
from engine.example.gtaclone.driving import Vehicle, bearing, clamp, distance
from engine.example.gtaclone.engine_bridge import CustomPhysics, ModelInstance, Transform, Vec3, load_gltf_model
from engine.example.gtaclone.gameplay import Commands, Game, PlayerMode
from engine.example.gtaclone.generate_assets import MODEL_PACKS
from engine.example.gtaclone.port_renderer import Surface


def advance(game: Game, frames: int, commands: Commands | None = None) -> None:
    controls = commands or Commands()
    for _ in range(frames):
        game.update(1 / 60, controls)


class CityAssetTests(TestCase):
    def test_skyline_and_light_sources_use_their_world_materials(self) -> None:
        assets = Path(city.__file__).with_name("assets")
        district = ModelInstance(load_gltf_model(str(assets / "district.glb")), Transform(), "district")
        kinds = {obj.surface for obj in district.objects}
        self.assertTrue({Surface.SKYLINE, Surface.WATER, Surface.EMISSIVE, Surface.CORONA}.issubset(kinds))
        self.assertFalse(any(obj.casts_shadow for obj in district.objects if obj.surface == Surface.CORONA))
        car = ModelInstance(load_gltf_model(str(assets / "coupe.glb")), Transform(), "coupe")
        self.assertTrue({Surface.PAINT, Surface.GLASS, Surface.CHROME}.issubset({o.surface for o in car.objects}))
        self.assertEqual(sum(o.footprint is not None for o in car.objects), 1)

    def test_pedestrian_contact_height_tracks_raised_and_rotated_tiles(self) -> None:
        self.assertAlmostEqual(city.street_height(city.SPAWN.x, city.SPAWN.z), .10)
        for x, z in ((3.55, -16), (-16, 3.55)):
            self.assertAlmostEqual(city.street_height(x, z), .10)
        for x, z in ((1.45, -16), (-16, 1.45), (0, 0)):
            self.assertEqual(city.street_height(x, z), 0)

    def test_shipped_models_and_credits_match_the_offline_inputs(self) -> None:
        example = Path(city.__file__).parent
        source = example / "third_party"
        output = example / "assets"
        notices = (output / "ASSET_CREDITS.md").read_text(encoding="utf-8")
        for credit, names in MODEL_PACKS.items():
            self.assertIn((source / credit).read_text(encoding="utf-8").strip(), notices)
            for name in names:
                with self.subTest(model=name):
                    model = output / (name + ".glb")
                    self.assertEqual(model.read_bytes(), (source / "models" / model.name).read_bytes())
                    resource = load_gltf_model(str(model))
                    self.assertTrue(any(node.primitives for node in resource.nodes))

    def test_replacement_vehicles_have_animated_wheels_at_the_axles(self) -> None:
        assets = Path(city.__file__).with_name("assets")
        for name in ("car", "coupe", "van", "cruiser"):
            with self.subTest(model=name):
                nodes = {n.name: n for n in load_gltf_model(str(assets / (name + ".glb"))).nodes}
                for end in ("fl", "fr", "rl", "rr"):
                    wheel = nodes["wheel_" + end]
                    self.assertTrue(wheel.primitives)
                    x, y, z = wheel.rest[12:15]
                    self.assertGreater(x if end[1] == "r" else -x, 0)
                    self.assertGreater(z if end[0] == "f" else -z, 0)
                    self.assertAlmostEqual(y, .33, places=2)
                if name == "cruiser":
                    self.assertTrue(nodes["beacon_l"].primitives and nodes["beacon_r"].primitives)


class CitySimulationTests(TestCase):
    def setUp(self) -> None:
        self.game = Game(CustomPhysics(city.SOLIDS), spawn=city.SPAWN, traffic_routes=city.TRAFFIC_ROUTES,
                         walk_routes=city.WALK_ROUTES)

    def test_use_parked_car_then_carjack_an_occupied_one_and_restart(self) -> None:
        game = self.game
        starter = game.vehicles[0]
        advance(game, 1, Commands(interact=True))
        self.assertEqual(game.player.mode, PlayerMode.ENTER)
        advance(game, 22)
        self.assertEqual(game.player.mode, PlayerMode.DRIVE)
        self.assertEqual(game.wanted, 0)
        advance(game, 1, Commands(interact=True))
        self.assertEqual(game.player.mode, PlayerMode.EXIT)
        advance(game, 22)
        self.assertIsNone(game.player.vehicle)
        self.assertEqual(starter.driver, "parked")
        self.assertGreater(distance(starter.position, game.player.position), 1)
        traffic = next(c for c in game.vehicles if c.driver == "traffic" and abs(c.speed) < 7)
        game.player.position = traffic.position
        advance(game, 1, Commands(interact=True))
        advance(game, 22)
        self.assertIs(game.player.vehicle, traffic)
        self.assertEqual(game.wanted, 1)
        self.assertTrue(any(car.driver == "police" for car in game.vehicles))
        game.reset()
        self.assertEqual((game.wanted, game.player.mode, game.player.position), (0, PlayerMode.WALK, city.SPAWN))
        self.assertFalse(any(car.driver == "police" for car in game.vehicles))

    def test_force_braking_reverse_handbrake_and_steering_lock(self) -> None:
        physics = CustomPhysics([])
        car = Vehicle(0, "sedan", Vec3(), 0, "player")
        for _ in range(300):
            car.move(physics, 1 / 60, 1, 0, False)
        self.assertGreater(car.speed, 10)
        initial = car.speed
        for _ in range(15):
            car.move(physics, 1 / 60, -1, 0, False)
        self.assertTrue(0 < car.speed < initial)
        for _ in range(180):
            car.move(physics, 1 / 60, -1, 0, False)
        self.assertLess(car.speed, -2)
        before = car.wheel_spin
        for _ in range(90):
            car.move(physics, 1 / 60, 0, 0, True)
        self.assertLess(abs(car.speed), 1)
        self.assertNotEqual(car.wheel_spin, before)
        angles = []
        for speed in (0, 16):
            turning = Vehicle(0, "sedan", Vec3(), 0, "player", velocity=Vec3(z=speed), speed=speed)
            for _ in range(22):
                turning.move(physics, 1 / 60, 0, 1, False)
            angles.append(turning.wheel_angle)
        self.assertGreater(angles[0], angles[1])

    def test_cover_blocks_shots_and_an_open_ray_hits(self) -> None:
        game = Game(CustomPhysics([(Vec3(0, 1, 4), Vec3(6, 2, .4))]), spawn=Vec3(),
                    traffic_routes=(), walk_routes=((Vec3(0, 0, 8), Vec3(4, 0, 8)),))
        target = game.pedestrians[0]
        target.position = Vec3(0, 0, 7)
        advance(game, 1, Commands(fire=True))
        self.assertEqual(target.health, 100)
        self.assertLess(game.shots[0].end.z, 4)
        self.assertEqual(game.wanted, 0)
        advance(game, 20)
        target.position = Vec3(.25, 0, 2)
        advance(game, 1, Commands(fire=True))
        self.assertIs(game.lock_target, target)
        self.assertLess(target.health, 100)
        self.assertEqual((game.player.ammo, target.state), (10, "flee"))

    def test_pitched_camera_aim_and_muzzle_cover(self) -> None:
        # The elevated shoulder camera sees the actor above this barrier.
        # A descending ray from the character's hand still clips the barrier.
        wall = Vec3(1, 1, 3), Vec3(2.6, 2, .4)
        game = Game(CustomPhysics([wall]), spawn=Vec3(), traffic_routes=(),
                    walk_routes=((Vec3(0, 0, 6), Vec3(5, 0, 6)),))
        target = game.pedestrians[0]
        eye = Vec3(0, 5, -2)
        target.position = Vec3(0, 0, 6)
        advance(game, 1, Commands(fire=True, aim_origin=eye, aim_direction=Vec3(0, 1, 1)))
        self.assertEqual(target.health, 100)
        self.assertIsNone(game.lock_target)
        self.assertGreater(game.shots[0].end.y, 15)
        advance(game, 20)
        target.position = Vec3(0, 0, 6)
        aim = target.position + Vec3(0, 1.15, 0) - eye
        advance(game, 1, Commands(fire=True, aim_origin=eye, aim_direction=aim))
        self.assertEqual(target.health, 100)
        self.assertLess(game.shots[0].end.z, 3)

    def test_melee_and_pistol_escalate_dispatch_to_three_cruisers(self) -> None:
        game = self.game
        p = game.player
        civilian = game.pedestrians[2]
        civilian.position = p.position + Vec3(0, 0, 1.2)
        advance(game, 1, Commands(melee=True))
        self.assertEqual((civilian.health, game.wanted, p.ammo), (55, 1, 12))
        for target in (civilian, civilian, game.pedestrians[4]):
            advance(game, 34)
            target.position = p.position + Vec3(0, 0, 3)
            advance(game, 1, Commands(fire=True))
        self.assertEqual((civilian.state, game.wanted), ("down", 3))
        advance(game, 420)
        cruisers = [c for c in game.vehicles if c.driver == "police"]
        self.assertEqual(len(cruisers), 3)
        self.assertEqual(sum(ped.kind == "officer" for ped in game.pedestrians), 3)
        self.assertTrue(any(distance(c.position, p.position) < 15 for c in cruisers))

    def test_drive_a_delivery_on_city_streets_and_advance_the_marker(self) -> None:
        game = self.game
        goal = game.destination
        car = game.vehicles[0]
        advance(game, 1, Commands(interact=True))
        waypoints = [Vec3(car.position.x, 0, -24), Vec3(8, 0, -24), goal]
        for _ in range(1200):
            if len(waypoints) > 1 and distance(car.position, waypoints[0]) < 3.5:
                waypoints.pop(0)
            turn = (bearing(car.position, waypoints[0]) - car.yaw + 180) % 360 - 180
            speed = 3.3 if abs(turn) > 30 else 6.5
            advance(game, 1, Commands(forward=clamp((speed - car.speed) * .5), sideways=clamp(turn / 23)))
            if game.deliveries:
                break
        self.assertEqual((game.cash, game.deliveries), (250, 1))
        self.assertNotEqual(game.destination, goal)
