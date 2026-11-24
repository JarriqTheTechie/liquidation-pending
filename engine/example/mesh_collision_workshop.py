"""A character crosses the diagonal seam of a two-triangle ramp."""

import engine
from engine.collision import Bounds, CollisionWorld
from engine.geometry import WHITE, Color, MeshData, Position, Transform, Vertex
from engine.scene import SceneObject


class MeshCourse:
    def __init__(self) -> None:
        ramp = MeshData([Vertex(x=x, y=x/4, z=z, color=WHITE)
                         for x, z in ((-4, -2), (-4, 2), (4, 2), (4, -2))], [0, 1, 2, 0, 2, 3])
        world = CollisionWorld()
        world.register_mesh(ramp)
        self.body = engine.CharacterController(world, position=Position(x=-2, y=2),
                                               bounds=Bounds(width=0.5, height=0.5, depth=0.5))
        pose = Transform(position=self.body.position)
        self.scene = engine.SceneFile(scene=engine.Scene([
            SceneObject(mesh=ramp, position=Position(), tint=Color(0.3, 0.7, 0.5)),
            SceneObject(mesh=MeshData.cube(side_length=0.5), position=Position(), transform=pose)
        ]), assets=engine.AssetDirectory("."), collision=world,
            camera=engine.Camera(position=Position(y=3, z=-9), pitch_degrees=-16))

        def update(seconds: float) -> None:
            velocity = Position(x=2) if self.body.grounded and self.body.position.x < 2 else Position()
            pose.position = self.body.step(seconds, planar_velocity=velocity)

        self.scene.scene.on_update = update


if __name__ == "__main__":
    engine.run("Static mesh collision", scene=MeshCourse().scene, fixed_step=engine.FixedStep(hz=64))
