from heapq import heappop, heappush
from math import floor, hypot
from unittest import TestCase

from engine.example.forest.layout import SPAWN, STATIONS
from engine.example.forest.terrain import height_at as original_height
from engine.example.forest.wilderness import (
    CHUNK,
    CORE,
    World,
    cell_triangles,
    creek_axis,
)
from engine.example.forest.wilderness_stream import _patches, _scatter, _terrain


class WatershedTests(TestCase):
    def test_twenty_seeds_have_a_level_lake_and_walkable_ford(self) -> None:
        locations = set()
        for seed in range(20):
            world = World(seed)
            basin = world.basin(0, 0)
            self.assertEqual(world.first_lake, World(seed).first_lake)
            locations.add(world.first_lake)
            self.assertIsNone(world.water_at(*world.first_shore))
            for cross in (-8, 0, 8):
                water = world.water_at(*basin.point(cross, 0))
                assert water
                self.assertEqual(water.kind, "lake")
                self.assertAlmostEqual(water.level, basin.elevation)
                self.assertGreater(water.depth, 1.0)
            ford = world.water_at(*world.first_ford)
            assert ford
            self.assertEqual(ford.kind, "stream")
            self.assertLess(ford.depth, 0.45)
            previous = basin.elevation
            for offset in range(4, 50, 4):
                along = basin.length + offset
                p = world.water_at(*basin.point(basin.bend(along), along))
                assert p
                self.assertGreaterEqual(p.level, previous)
                previous = p.level
            for station in STATIONS:
                self.assertIsNone(world.water_at(station.x, station.z))
                self.assertEqual(
                    world.height_at(station.x, station.z),
                    original_height(station.x, station.z),
                )
            self.assertTrue(self._reachable(world, SPAWN, world.first_shore), seed)
            self.assertTrue(
                self._reachable(world, world.first_shore, world.first_ford), seed
            )
        self.assertEqual(len(locations), 20)

    @staticmethod
    def _reachable(
        world: World, start: tuple[float, float], target: tuple[float, float]
    ) -> bool:
        # Walk a 3 m graph, checking the midpoint of each approach as well as
        # the endpoint against the actual 3D walking slope and shallow water.
        start_cell = tuple(round(a / 3) for a in start)
        first = (start_cell[0], start_cell[1])
        queue = [(0.0, 0.0, first)]
        best = {first: 0.0}
        while queue:
            _, travel, key = heappop(queue)
            if travel != best[key]:
                continue
            x, z = 3 * key[0], 3 * key[1]
            if hypot(target[0] - x, target[1] - z) < 4:
                return True
            if not -45 < x < 185 or not -85 < z < 85:
                continue
            h = world.height_at(x, z)
            for dx, dz in (
                (1, 0),
                (-1, 0),
                (0, 1),
                (0, -1),
                (1, 1),
                (1, -1),
                (-1, 1),
                (-1, -1),
            ):
                nk = key[0] + dx, key[1] + dz
                cost = 3 * hypot(dx, dz)
                new = travel + cost
                if new >= best.get(nk, float("inf")):
                    continue
                mx, mz = x + 1.5 * dx, z + 1.5 * dz
                ex, ez = x + 3 * dx, z + 3 * dz
                mid, end = world.height_at(mx, mz), world.height_at(ex, ez)
                if max(abs(mid - h), abs(end - mid)) > cost * 0.5 * 0.87:
                    continue
                if any(
                    (w := world.water_at(a, b)) is not None and w.depth > 0.55
                    for a, b in ((mx, mz), (ex, ez))
                ):
                    continue
                best[nk] = new
                heappush(queue, (new + hypot(target[0] - ex, target[1] - ez), new, nk))
        return False

    def test_chunk_boundaries_match_core_and_other_lods(self) -> None:
        w = World(73)
        for axis in (-CORE - 3, CORE):
            for i in range(-CORE, CORE, 3):
                for tri in (*cell_triangles(axis, i), *cell_triangles(i, axis)):
                    x = sum(p[0] for p in tri) / 3
                    z = sum(p[1] for p in tri) / 3
                    h = sum(w.node(*p).height for p in tri) / 3
                    self.assertAlmostEqual(w.height_at(x, z), h, places=7)
        for cx, cz in ((3, -1), (-4, -3), (2200, 1750)):
            a, _ = _terrain(w, cx, cz, 0)
            b, _ = _terrain(w, cx + 1, cz, 2)
            east = {(v.z, v.y) for v in a.vertices if v.x == CHUNK}
            west = {(v.z, v.y) for v in b.vertices if v.x == 0}
            self.assertEqual(east, west)

    def test_authored_creek_follows_the_bank_and_flows_downstream(self) -> None:
        w = World(11)
        previous = 100.0
        for z in range(9, -69, -3):
            x = creek_axis(z)
            water = w.water_at(x, z)
            assert water
            self.assertLessEqual(water.level, previous + 0.0001)
            self.assertLess(water.flow[1], 0.0)
            self.assertEqual(w.height_at(x, z), original_height(x, z))
            self.assertIsNone(w.water_at(x + 9, z))
            previous = water.level

    def test_shores_and_discoveries_regenerate_in_any_order(self) -> None:
        a, b = World(-331), World(-331)
        for rx, rz in ((-2, 1), (1, 1), (7, -6), (0, 0)):
            a.nearby_discoveries(rx * 384, rz * 384, 300)
        first = a.nearby_discoveries(0, 0, 220)
        self.assertEqual(first, b.nearby_discoveries(0, 0, 220))
        picked = {d.kind: d for d in first if d.key.startswith("0,0/")}
        self.assertEqual(set(picked), {"lake", "ford", "grove", "clearing", "outcrop"})
        for kind, biome in (
            ("grove", "old_growth"),
            ("clearing", "storm_gap"),
            ("outcrop", "upland"),
        ):
            d = picked[kind]
            self.assertEqual(a.habitat_at(d.x, d.z), biome)
            self.assertEqual(a.discovery_at(d.x, d.z), d)
        rx, rz = a.region(*a.first_shore)
        self.assertEqual((rx, rz), (0, 0))
        cx, cz = (floor(v / CHUNK) for v in a.first_lake)
        ground, water = _terrain(a, cx, cz, 0)
        self.assertTrue(water.indices)
        self.assertLess(max(ground.indices), 65536)
        for v in water.vertices:
            h = a.height_at(cx * CHUNK + v.x, cz * CHUNK + v.z)
            self.assertGreaterEqual(v.y - h, -1.0e-7)
            if v.color.red <= 1.0e-8:
                self.assertAlmostEqual(v.y, h, places=6)

    def test_discovery_stamps_match_their_terrain_and_waterline_plants_can_wade(
        self,
    ) -> None:
        world = World(73)
        nearby = world.nearby_discoveries(0, 0, 240)
        for site in (
            d
            for d in nearby
            if d.key.startswith("0,0/") and d.kind in ("grove", "clearing", "outcrop")
        ):
            cx, cz = floor(site.x / CHUNK), floor(site.z / CHUNK)
            plants = [
                p
                for iz in range(cz - 1, cz + 2)
                for ix in range(cx - 1, cx + 2)
                for p in _scatter(world, ix, iz)[0]
                if p.featured and hypot(p.x - site.x, p.z - site.z) < 13
            ]
            self.assertGreaterEqual(len(plants), 4)
            self.assertIn(
                {
                    "grove": "western_hemlock",
                    "clearing": "root_plate",
                    "outcrop": "granite_slab",
                }[site.kind],
                {p.name for p in plants},
            )
        x, z = world.first_shore
        cx, cz = floor(x / CHUNK), floor(z / CHUNK)
        pocket = [
            p
            for iz in range(cz - 1, cz + 2)
            for ix in range(cx - 1, cx + 2)
            for p in _patches(world, ix, iz)
            if hypot(p.x - x, p.z - z) < 12
        ]
        self.assertTrue({"rush", "cobbles", "sedge"} <= {p.name for p in pocket})
        self.assertGreater(len(pocket), 15)
        for p in pocket:
            water = world.water_at(p.x, p.z)
            if water is not None:
                self.assertLessEqual(water.depth, 0.37)
