"""Foot-scale surface relief regenerates at the same position on the walking mesh."""

import unittest
from math import floor, hypot

from engine.example.forest.forest_floor import survey_floor, woodland_weights
from engine.example.forest.ground_debris import CELL, debris_mesh
from engine.example.forest.layout import HOLLOW_FIR, RECORDER_POSITIONS
from engine.example.forest.vegetation import trunk_obstacles
from engine.example.forest.wilderness import World


class ForestDebrisTests(unittest.TestCase):
    def test_structural_roots_emerge_and_reenter_the_ground(self) -> None:
        from engine.example.forest.root_beds import root_bed

        world = World(73)
        x, z = HOLLOW_FIR
        x0, z0 = floor(x / CELL) * CELL, floor(z / CELL) * CELL
        mesh = root_bed(world, x0, z0, CELL, ((x, z, 0.7),))
        assert mesh is not None
        heights = [v.y - world.height_at(x0 + v.x, z0 + v.z) for v in mesh.vertices]
        self.assertGreater(max(heights), 0.10)
        self.assertLess(min(heights), -0.07)
        self.assertGreater(
            max(hypot(x0 + v.x - x, z0 + v.z - z) for v in mesh.vertices), 2.5
        )
        self.assertLess(max(v.color.blue for v in mesh.vertices), 1)
        adjacent = root_bed(world, x0 + CELL, z0, CELL, ((x, z, 0.7),))
        self.assertIsNone(adjacent)

    def test_authored_ground_meets_streamed_material_at_all_four_edges(self) -> None:
        from engine.example.forest.wilderness import CORE, STEP
        from engine.geometry import WHITE, MeshData, Position, Vertex
        from engine.scene import SceneObject

        world = World(73)
        points = [
            (x, z)
            for v in range(-CORE, CORE + 1, STEP)
            for x, z in ((v, -CORE), (v, CORE), (-CORE, v), (CORE, v))
        ]
        original = MeshData(
            [Vertex(x=x, y=world.height_at(x, z), z=z, color=WHITE) for x, z in points],
            [],
        )
        painted = survey_floor(
            world, [SceneObject(position=Position(), mesh=original)]
        )[0]
        for v in painted.mesh.vertices:
            assert v.normal is not None
            slope = hypot(v.normal.x, v.normal.z) / v.normal.y
            dry, moss = woodland_weights(world, v.x, v.z, slope)
            self.assertAlmostEqual(v.v, moss)
            self.assertAlmostEqual(v.color.red, 1 - dry)
            self.assertEqual(v.u, 1)

    def test_packed_relief_clearance_materials_and_budget(self) -> None:
        world = World(73)
        woods = trunk_obstacles()
        for cx, cz in ((-1, -2), (0, -3), (-1, 0), (6, -3), (-137, 96)):
            mesh = debris_mesh(world, cx, cz, woods)
            self.assertIsNotNone(mesh)
            assert mesh is not None
            heights = []
            materials = []
            for v in mesh.vertices:
                x, z = v.x + cx * CELL, v.z + cz * CELL
                heights.append(v.y - world.height_at(x, z))
                materials.append((floor(v.u * 4), floor(v.v * 3)))
                self.assertGreater(
                    min(hypot(x - xx, z - zz) for xx, zz in RECORDER_POSITIONS), 1.13
                )
                self.assertGreater(hypot(x - HOLLOW_FIR[0], z - HOLLOW_FIR[1]), 2.55)
            self.assertGreater(len(set(materials)), 4)
            for a, b, c in zip(
                mesh.indices[::3], mesh.indices[1::3], mesh.indices[2::3], strict=True
            ):
                self.assertEqual(materials[a], materials[b])
                self.assertEqual(materials[a], materials[c])
            self.assertGreater(min(heights), -0.008)
            self.assertGreater(max(heights), 0.045)
            self.assertLess(max(heights), 0.131)
            self.assertGreater(sum(h < 0 for h in heights), len(heights) // 4)
            self.assertLess(len(heights), 2660)
            self.assertLess(len(mesh.indices) // 3, 3500)

    def test_seed_reload_tree_ownership_and_submerged_bed(self) -> None:
        w = World(73)
        base = debris_mesh(w, 6, -3, ())
        assert base is not None
        next_cell_trunk = (7 * CELL + 0.04, -2.5 * CELL, 0.41)
        next_cell = debris_mesh(World(73), 6, -3, (next_cell_trunk,))
        assert next_cell is not None
        self.assertEqual(base.vertex_bytes(), next_cell.vertex_bytes())
        self.assertEqual(base.packed_indices, next_cell.packed_indices)
        owned = debris_mesh(w, 6, -3, ((6 * CELL + 2, -2.5 * CELL, 0.42),))
        changed_seed = debris_mesh(World(74), 6, -3, ())
        assert owned is not None and changed_seed is not None
        self.assertNotEqual(base.vertex_bytes(), owned.vertex_bytes())
        self.assertNotEqual(base.vertex_bytes(), changed_seed.vertex_bytes())
        self.assertIsNone(debris_mesh(w, 8, -3, ()))
