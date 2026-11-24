from math import sqrt
from unittest import TestCase

from engine.geometry import WHITE, Color, MeshData, Position, Scale, Transform, Vertex
from engine.mesh_builder import AtlasRegion, MeshBuilder


class MeshBuilderTests(TestCase):
    def test_atlas_quad_order_tint_and_snapshot(self) -> None:
        builder = MeshBuilder()
        corners = ((0., 1., 0.), (1., 1., 0.), (1., 0., 0.), (0., 0., 0.))
        tint = Color(.3, .5, .7)
        builder.add_quad(*corners, region=AtlasRegion(64, 16, 32, 32), texture_size=(128, 64), tint=tint)
        quad, = builder.build()
        self.assertEqual(quad.indices, [0, 1, 2, 0, 2, 3])
        self.assertEqual([(v.x, v.y, v.z) for v in quad.vertices], list(corners))
        self.assertEqual([(v.u, v.v) for v in quad.vertices], [(.5,.25), (.75,.25), (.75,.75), (.5,.75)])
        self.assertTrue(all(v.color == tint for v in quad.vertices))
        builder.add_mesh(quad)
        merged, = builder.build()
        self.assertEqual(merged.indices, [0,1,2,0,2,3,4,5,6,4,6,7])
        quad.indices.clear()
        self.assertEqual(builder.build()[0].indices, merged.indices)

    def test_bad_inputs_leave_builder_intact(self) -> None:
        builder = MeshBuilder()
        panel = MeshData.panel(width=2, height=2)
        builder.add_mesh(panel)
        for invalid in (MeshData(panel.vertices, [0, -1, 2]), MeshData(panel.vertices, [2, 9, 1]),
                        MeshData(panel.vertices, [0])):
            with self.assertRaises(ValueError):
                builder.add_mesh(invalid)
        with self.assertRaises(ValueError):
            builder.add_mesh(panel, region=AtlasRegion(0, 0, 32, 32), texture_size=(32, 16))
        with self.assertRaises(ValueError):
            builder.add_mesh(panel, region=AtlasRegion(0, 0, 1, 1))
        self.assertEqual(builder.build(), (panel,))
        empty = MeshBuilder()
        empty.add_mesh(MeshData([], []))
        self.assertEqual(empty.build(), ())

    def test_normals_and_placements_use_entire_parent_transform(self) -> None:
        # A plane whose normal has components on all three axes.
        normal = Position(x=1, y=1, z=1)
        mesh = MeshData([
            Vertex(x=0, y=0, color=WHITE, normal=normal),
            Vertex(x=1, y=-1, color=WHITE, normal=normal),
            Vertex(x=1, y=0, z=-1, color=WHITE, normal=normal),
        ], [0,1,2])
        parent = Transform(position=Position(x=3, y=2), rotation_y_degrees=30)
        local = Transform(scale=Scale(x=-2, y=1, z=3))
        local.reparent(parent)
        builder = MeshBuilder()
        builder.add_mesh(mesh, transform=local, tint=Color(.3, .4, .8))
        batch, = builder.build()
        a, b, c = (Position(x=v.x, y=v.y, z=v.z) for v in batch.vertices)
        self.assertEqual(b, local.to_world(Position(x=1, y=-1)))
        n = batch.vertices[0].normal
        assert n is not None
        self.assertAlmostEqual(n.length(), 1)
        self.assertAlmostEqual(n.dot(b - a), 0)
        self.assertAlmostEqual(n.dot(c - a), 0)
        self.assertLess(n.dot((b-a).cross(c-a)), 0)  # Negative determinant reverses winding.
        self.assertEqual(batch.vertices[0].color, Color(.3, .4, .8))

    def test_large_mesh_splits_between_triangles_preserving_smooth_normals(self) -> None:
        origin = Vertex(x=0, y=0, color=WHITE)
        vertices = [origin] * 65538
        vertices[1] = Vertex(x=1, y=0, color=WHITE)
        vertices[2] = Vertex(x=0, y=1, color=WHITE)
        vertices[-2:] = [vertices[2], Vertex(x=0, y=0, z=1, color=WHITE)]
        indices = [*range(65535), 0, 65534, 65535, 0, 65536, 65537]
        builder = MeshBuilder()
        builder.add_mesh(MeshData(vertices, indices))
        first, second = builder.build()
        self.assertEqual(len(first.vertices), 65536)
        self.assertEqual(first.indices, indices[:-3])
        self.assertEqual(second.indices, [0,1,2])
        self.assertEqual(second.vertices[0], first.vertices[0])
        n = second.vertices[0].normal
        assert n is not None
        self.assertAlmostEqual(n.x, 1 / sqrt(2))
        self.assertAlmostEqual(n.z, 1 / sqrt(2))
