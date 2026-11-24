"""Rock shoulders stay grounded and clear of the recorder walking route."""

import unittest
from math import floor, hypot, sqrt

from engine.example.forest.creek_bars import bars
from engine.example.forest.fieldstones import earth_reveal, field_layout, field_mesh
from engine.example.forest.layout import HOLLOW_FIR, RECORDER_POSITIONS
from engine.example.forest.terrain import trail_distance
from engine.example.forest.vegetation import trunk_obstacles
from engine.example.forest.wilderness import CHUNK, World


class FieldstoneTests(unittest.TestCase):
    def test_lake_foreground_uv_distortion_on_both_rock_tiers(self) -> None:
        world = World(73)
        shore_x, shore_z = world.first_shore
        cx, cz = floor((shore_x - 4) / CHUNK), floor((shore_z + 3) / CHUNK)
        self.assertEqual((cx, cz), (2, -1))
        layout = field_layout(world, cx, cz, (), ())
        for tier in (0, 1):
            mesh = field_mesh(world, cx, cz, layout, tier)
            assert mesh is not None
            vs = list(mesh.vertices)
            count = steep = 0
            worst = 1.0
            for k in range(0, len(mesh.indices), 3):
                a, b, c = (vs[i] for i in mesh.indices[k : k + 3])
                if (floor(a.u * 4), floor(a.v * 3)) not in ((2, 1), (1, 2)):
                    continue
                # Compare the physical and texture metrics on the same triangle.
                # Atlas cells are square; U/V span 4/3 cells across their dimensions.
                p = (b.x - a.x, b.y - a.y, b.z - a.z)
                q = (c.x - a.x, c.y - a.y, c.z - a.z)
                P = (4 * (b.u - a.u), 3 * (b.v - a.v))
                Q = (4 * (c.u - a.u), 3 * (c.v - a.v))
                g11 = sum(v * v for v in p)
                g22 = sum(v * v for v in q)
                g12 = sum(i * j for i, j in zip(p, q, strict=True))
                h11 = P[0] ** 2 + P[1] ** 2
                h22 = Q[0] ** 2 + Q[1] ** 2
                h12 = P[0] * Q[0] + P[1] * Q[1]
                det = g11 * g22 - g12 * g12
                self.assertGreater(det, 0)
                det_uv = (P[0] * Q[1] - P[1] * Q[0]) ** 2 / det
                self.assertGreater(det_uv, 1e-10)
                tr = (g22 * h11 + g11 * h22 - 2 * g12 * h12) / det
                max_stretch_sq = (tr + sqrt(max(0, tr * tr - 4 * det_uv))) * 0.5
                worst = max(worst, max_stretch_sq / sqrt(det_uv))
                if abs(p[2] * q[0] - p[0] * q[2]) < 0.4 * sqrt(det):
                    steep += 1
                count += 1
            self.assertGreater(count, 100)
            self.assertGreater(steep, 20)
            self.assertLess(
                worst, 1.75
            )  # Dominant-axis projection has a sqrt(3) bound.

    def test_authored_banks_contacts_and_collision_ownership(self) -> None:
        w = World(73)
        fields = {
            (i, j): field_layout(w, i, j, trunk_obstacles(), ())
            for i in (-1, 0)
            for j in (-1, 0)
        }
        stones = [s for group in fields.values() for s in group.stones]
        self.assertGreater(len(stones), 50)
        self.assertEqual(len({(s.x, s.z) for s in stones}), len(stones))
        self.assertGreater(sum(len(g.fungi) for g in fields.values()), 4)
        for (i, j), group in fields.items():
            for x, z, r in group.obstacles:
                self.assertEqual((floor(x / CHUNK), floor(z / CHUNK)), (i, j))
                self.assertGreater(trail_distance(x, z) - r, 1.6)
                self.assertGreater(hypot(x - HOLLOW_FIR[0], z - HOLLOW_FIR[1]) - r, 2.6)
                self.assertGreater(
                    min(hypot(x - xx, z - zz) - r for xx, zz in RECORDER_POSITIONS),
                    1.95,
                )
        near = field_mesh(w, -1, -1, fields[-1, -1])
        stand = field_mesh(w, -1, -1, fields[-1, -1], 1)
        assert near is not None and stand is not None
        vertices = list(near.vertices)
        heights = [v.y - w.height_at(v.x - CHUNK, v.z - CHUNK) for v in vertices]
        self.assertGreater(sum(v < -0.045 for v in heights), 50)
        self.assertGreater(max(heights), 0.55)
        self.assertLess(len(stand.indices), len(near.indices) // 3)
        self.assertLess(len(vertices), 56_000)
        self.assertLess(max(near.indices), len(vertices))
        # Each face samples its assigned atlas region even across fractured rock/moss edges.
        tiles = [(floor(v.u * 4), floor(v.v * 3)) for v in vertices]
        self.assertTrue({(2, 1), (1, 2), (0, 1), (2, 2)} <= set(tiles))
        self.assertNotIn((1, 1), tiles)  # No detached solid-green cap.
        crown = [
            v.v * 3 - 2
            for v, t, h in zip(vertices, tiles, heights, strict=True)
            if t == (1, 2) and h > 0.29
        ]
        self.assertLess(min(crown), 0.30)
        self.assertGreater(max(crown), 0.68)
        for a, b, c in zip(
            near.indices[::3], near.indices[1::3], near.indices[2::3], strict=True
        ):
            self.assertEqual(tiles[a], tiles[b])
            self.assertEqual(tiles[a], tiles[c])

    def test_seeded_backcountry_and_exposed_duff(self) -> None:
        a = World(73)
        b = World(73)
        field = field_layout(a, 14, -12, (), ())
        self.assertTrue(field.stones)
        self.assertEqual(field, field_layout(b, 14, -12, (), ()))
        self.assertNotEqual(field, field_layout(World(43), 14, -12, (), ()))
        for s in field.stones:
            self.assertIsNone(a.water_at(s.x, s.z))
        values = [
            earth_reveal(a, x / 2, z / 2)
            for x in range(-56, 14)
            for z in range(-83, -34)
        ]
        self.assertEqual(min(values), 0)
        self.assertGreater(max(values), 0.97)
        self.assertLess(sum(v > 0.9 for v in values), len(values) // 5)

    def test_riparian_sediment_and_grass_follow_existing_bends(self) -> None:
        world = World(73)
        deposits = [b for j in (-2, -1, 0) for b in bars(0, j)]
        self.assertEqual(len(deposits), 5)
        for bank in deposits:
            stones = bank.pebbles
            self.assertGreater(len(stones), 50)
            self.assertGreater(len(bank.plants), 12)
            distances = [
                y - world.height_at(x, z) for quad in bank.quads for x, y, z in quad
            ]
            self.assertLess(min(distances), 0)
            self.assertLess(max(distances), 0.082)
            self.assertGreater(max(distances), 0.05)
            for p in stones:
                water = world.water_at(p.x, p.z)
                self.assertTrue(water is None or water.depth <= 0.181)
                self.assertLess(p.height + p.deposit, 0.195)
            for plant in bank.plants:
                water = world.water_at(plant.x, plant.z)
                self.assertTrue(water is None or water.depth <= 0.161)
                self.assertAlmostEqual(
                    world.height_at(plant.x, plant.z) - plant.y, 0.022
                )
