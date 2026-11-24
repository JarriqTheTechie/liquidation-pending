from itertools import pairwise
from math import hypot
from unittest import TestCase

from engine.example.forest.layout import SPAWN, TRAIL
from engine.example.forest.terrain import (
    ground_objects,
    height_at,
    hollow_ground_objects,
    trail_distance,
)


class ForestTerrainTests(TestCase):
    def test_fern_hollow_replaces_terrain_faces_and_fades_at_shared_edges(self) -> None:
        hollow = hollow_ground_objects()
        self.assertTrue(hollow)
        hollow_ids = {id(obj) for obj in hollow}
        surface = {(v.x, v.z): v for obj in hollow for v in obj.mesh.vertices}
        faces = {
            tuple(sorted((verts[i].x, verts[i].z) for i in indices[j : j + 3]))
            for obj in hollow
            for verts, indices in (obj.mesh,)
            for j in range(0, len(indices), 3)
        }
        self.assertEqual(len(faces), sum(len(obj.mesh.indices) // 3 for obj in hollow))
        shared = 0
        for obj in ground_objects():
            if id(obj) in hollow_ids:
                continue
            verts, indices = obj.mesh
            for v in verts:
                edge = surface.get((v.x, v.z))
                if edge is not None:
                    self.assertEqual(
                        (edge.y, edge.normal, edge.u), (v.y, v.normal, 0.0)
                    )
                    shared += 1
            for j in range(0, len(indices), 3):
                a = verts[indices[j]]
                if (a.x, a.z) in surface:
                    face = tuple(
                        sorted((verts[i].x, verts[i].z) for i in indices[j : j + 3])
                    )
                    self.assertNotIn(face, faces)
        self.assertGreater(shared, 0)

    def test_walking_height_matches_rendered_triangle_interiors(self) -> None:
        for ground in ground_objects():
            vertices, indices = ground.mesh
            self.assertLess(max(indices), 65536)
            count = len(indices) // 3
            for triangle in range(0, count, max(1, count // 150)):
                a, b, c = (
                    vertices[k] for k in indices[triangle * 3 : triangle * 3 + 3]
                )
                x = 0.2 * a.x + 0.3 * b.x + 0.5 * c.x
                z = 0.2 * a.z + 0.3 * b.z + 0.5 * c.z
                self.assertAlmostEqual(
                    height_at(x, z), 0.2 * a.y + 0.3 * b.y + 0.5 * c.y
                )

    def test_lookout_climb_stays_walkable_along_every_trail_segment(self) -> None:
        climb = height_at(*TRAIL[-1]) - height_at(*SPAWN)
        self.assertTrue(12 < climb < 23, climb)
        for (ax, az), (bx, bz) in pairwise(TRAIL):
            distance = hypot(bx - ax, bz - az)
            previous = height_at(ax, az)
            for i in range(1, 41):
                x, z = ax + (bx - ax) * i / 40, az + (bz - az) * i / 40
                height = height_at(x, z)
                self.assertAlmostEqual(trail_distance(x, z), 0.0)
                self.assertLess(abs(height - previous) / (distance / 40), 0.5)
                previous = height
