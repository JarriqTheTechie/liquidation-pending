from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.geometry import Color, Position, Transform
from engine.lighting import _lights


class LightTests(TestCase):
    def test_spotlights_aimed_away_leave_slots_for_influencing_lights(self) -> None:
        behind = Transform(position=Position(z=4))
        lamps: list[engine.PointLight] = [engine.SpotLight(transform=behind, intensity=20)] * 8
        lamps.append(engine.PointLight())
        count, *_ = _lights(lamps, (-.1, -.1, -.1, .1, .1, .1))
        self.assertEqual(count, 1)

    def test_overflow_and_authored_transform_round_trip(self) -> None:
        pose = Transform()
        lights = [engine.SpotLight(transform=pose, intensity=float(i), color=Color(1, 0, 0)) for i in range(10)]
        packed = _lights(lights, (-1, -1, -1, 1, 1, 1))
        self.assertEqual(packed[0], 8)
        self.assertEqual(packed[11::16], tuple(range(9, 1, -1)))
        with TemporaryDirectory() as directory:
            level = engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(directory), lights=list(lights))
            path = Path(directory) / "room.json"
            engine.save_scene(path, level)
            loaded = engine.load_scene(path)
            self.assertEqual(level.lights, loaded.lights)
            self.assertIs(loaded.lights[0].transform, loaded.lights[-1].transform)
