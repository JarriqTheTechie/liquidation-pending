from math import sqrt
from unittest import TestCase

from engine.collision import Bounds
from engine.geometry import Position
from engine.raycast import Ray


class RayTests(TestCase):
    def test_distance_is_in_meters_for_both_directions(self) -> None:
        box = Bounds(width=2, height=2, depth=2)
        for sign in (-1, 1):
            ray = Ray(origin=Position(), direction=Position(x=2 * sign, z=2 * sign))
            hit = ray.box_distance(box, at=Position(x=3 * sign, z=3 * sign))
            self.assertIsNotNone(hit)
            assert hit is not None
            self.assertAlmostEqual(hit, 2 * sqrt(2))

    def test_parallel_grazing_inside_and_behind(self) -> None:
        box = Bounds(width=2, height=2, depth=2)
        ray = Ray(origin=Position(), direction=Position(z=1))
        self.assertEqual(ray.box_distance(box, at=Position(x=1, y=1, z=3)), 2)
        self.assertIsNone(ray.box_distance(box, at=Position(y=1.01, z=3)))
        self.assertIsNone(ray.box_distance(box, at=Position(z=-3)))
        self.assertEqual(ray.box_distance(box, at=Position()), 0)

    def test_invalid_ray(self) -> None:
        for direction in (Position(), Position(x=float("nan")), Position(y=float("inf"))):
            with self.subTest(direction=direction), self.assertRaises(ValueError):
                Ray(origin=Position(), direction=direction)
