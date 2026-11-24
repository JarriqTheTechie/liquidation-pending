from math import hypot
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from engine.assets import TextureData
from engine.example.forest.expedition import TRAILHEAD, Checkpoint, Expedition, Place
from engine.example.forest.field_map import field_map
from engine.example.forest.survey import WADING_DEPTH, Command, Survey
from engine.example.forest.weather import ForestWeather
from engine.example.forest.wilderness import World


class ExpeditionTests(TestCase):
    def test_old_checkpoint_inside_new_scenery_finds_nearby_walkable_ground(
        self,
    ) -> None:
        world = World(73)
        player = Survey(world=world)
        x, z = player.x, player.z
        player.set_stream_obstacles(((x, z, 1.1),))
        self.assertTrue(player.settle_checkpoint())
        self.assertGreater(hypot(x - player.x, z - player.z), 1.4)
        self.assertLess(hypot(x - player.x, z - player.z), 2.3)
        self.assertFalse(player.settle_checkpoint())
        self.assertEqual(player.distance_walked, 0.0)

    def test_resume_rainy_world_and_open_separate_seed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            store = Expedition.open(root)
            seed = store.seed
            world = World(seed)
            x, z = world.first_shore
            site = world.discovery_at(x, z)
            assert site is not None
            point = Place(site.key, site.name, x, z, site.kind)
            weather = ForestWeather(seed)
            for _ in range(2000):
                weather.update(0.5, x, z, world.height_at(x, z), water_proximity=1.0)
                if weather.rain > 0.45:
                    break
            self.assertGreater(weather.rain, 0.45)
            saved = Checkpoint(
                x, z, 26, 4, 189.6, 2, weather.clock, weather.wetness, point.key
            )
            try:
                store.explore(x, z)
                self.assertTrue(store.log(point))
                self.assertFalse(store.log(point))
                store.save(saved)
            finally:
                store.close()
            restored = Expedition.open(root)
            try:
                self.assertEqual((restored.seed, restored.restore()), (seed, saved))
                self.assertEqual(restored.destinations(), [TRAILHEAD, point])
                self.assertTrue(restored.revealed(x, z, 20))
                climate = ForestWeather(restored.seed)
                climate.clock = saved.clock
                climate.update(0, x, z, world.height_at(x, z), water_proximity=1.0)
                self.assertEqual(climate.rain, weather.rain)
            finally:
                restored.close()
            other = Expedition.open(root, seed ^ 7)
            try:
                self.assertIsNone(other.restore())
                self.assertEqual(other.destinations(), [TRAILHEAD])
            finally:
                other.close()
            reopened = Expedition.open(root, seed)
            try:
                self.assertEqual(reopened.restore(), saved)
            finally:
                reopened.close()

    def test_map_reveals_water_only_after_exploration(self) -> None:
        world = World(73)
        x, z = world.first_shore
        store = Expedition.open(seed=73)

        def pixels() -> bytes:
            image = field_map(
                world, store, x, z, 90, TRAILHEAD, [TRAILHEAD], 160
            ).texture
            assert isinstance(image, TextureData)
            return image.rgba

        blue = bytes((70, 134, 149, 255))
        try:
            self.assertNotIn(blue, pixels())
            store.explore(x, z)
            self.assertIn(blue, pixels())
        finally:
            store.close()

    def test_field_map_preserves_journal_margins_after_resize(self) -> None:
        world = World(73)
        store = Expedition.open(seed=73)
        try:
            image = field_map(
                world, store, *world.first_shore, 0, TRAILHEAD, [TRAILHEAD], 160
            )
        finally:
            store.close()
        assert isinstance(image.texture, TextureData)
        natural = image.texture.width, image.texture.height
        for width, height in ((1920, 1080), (600, 900)):
            with self.subTest(width=width, height=height):
                x, y, w, h = image.layout.rectangle(width, height, natural)
                self.assertAlmostEqual(w, min(width * 0.62, height * 0.85))
                self.assertAlmostEqual(h, w * natural[1] / natural[0])
                self.assertAlmostEqual(x + w / 2, width / 2)
                self.assertAlmostEqual(y + h / 2, height / 2 - 12)

    def test_approach_lake_stops_at_wading_depth_and_can_back_out(self) -> None:
        w = World(73)
        p = Survey(world=w)
        p.x, p.z = w.first_shore
        p.ground = w.height_at(p.x, p.z)
        from math import atan2, degrees

        lx, lz = w.first_lake
        p.yaw = degrees(atan2(lx - p.x, lz - p.z))
        for _ in range(240):
            p.update(0.06, Command(forward=1))
        self.assertTrue(p.deep_water)
        self.assertLessEqual(p.depth, WADING_DEPTH)
        self.assertGreater(p.depth, 0.25)
        x, z = p.x, p.z
        for _ in range(80):
            p.update(0.06, Command(forward=-1))
        self.assertGreater(hypot(x - p.x, z - p.z), 5)
        self.assertLess(p.depth, 0.1)
