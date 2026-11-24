from unittest import TestCase

from engine.collision import Bounds, CollisionWorld
from engine.example.door import Door, DoorPlacement
from engine.geometry import MeshData, Position
from engine.scene import Camera, _object_uniform


class DoorTests(TestCase):
    def test_custom_mesh_and_collider_follow_one_hinge(self) -> None:
        art = MeshData.cube(side_length=2)
        door = Door(DoorPlacement(hinge=Position(z=8), mesh=art, mesh_center=Position(x=1),
                                  collider_bounds=Bounds(width=1, height=1, depth=0.125),
                                  collider_center=Position(x=0.5)))
        world = CollisionWorld([], colliders=[door.collider])
        probe = Bounds(width=0.125, height=0.125, depth=0.125)
        self.assertIs(door.object.mesh, art)
        self.assertIs(door.object.transform, door.collider.transform)
        self.assertEqual(_object_uniform(1, door.object, Camera())[15], 8)
        self.assertTrue(world.would_collide(probe, at=Position(x=0.75, z=8)))
        self.assertFalse(world.would_collide(probe, at=Position(x=1.5, z=8)))

        door.open()
        self.assertEqual(_object_uniform(1, door.object, Camera())[15], 7)
        door.transform.position = Position(z=4)
        self.assertEqual(_object_uniform(1, door.object, Camera())[15], 3)
        self.assertTrue(world.would_collide(probe, at=Position(z=3.25)))
        self.assertFalse(world.would_collide(probe, at=Position(z=7.25)))
        self.assertFalse(world.would_collide(probe, at=Position(x=0.125, z=3.25)))  # Touching.
        door.close()
        self.assertFalse(world.would_collide(probe, at=Position(z=3.25)))

    def test_oblique_leaf_leaves_empty_corners_clear(self) -> None:
        door = Door(DoorPlacement(hinge=Position(), size=Bounds(width=2, height=2, depth=0.125)))
        door.transform.rotation_y_degrees = 45
        probe = Bounds(width=0.1, height=0.1, depth=0.1)
        self.assertTrue(door.collider.overlaps(probe, at=Position(x=1, z=-1)))
        self.assertFalse(door.collider.overlaps(probe, at=Position(x=1, z=-0.1)))
        self.assertFalse(door.collider.overlaps(probe, at=Position(x=1, y=2, z=-1)))
