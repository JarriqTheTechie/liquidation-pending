"""Two placements share a rig. Only the left walker changes from idle to walk."""

from pathlib import Path

import engine
from engine.geometry import MeshData, Position
from engine.scene import SceneObject


class WalkerCourse:
    def __init__(self) -> None:
        scene = engine.Scene()
        self.level = engine.SceneFile(scene=scene, assets=engine.AssetDirectory(Path(__file__).parent / "assets"),
                    camera=engine.Camera(position=Position(y=1), projection=engine.Orthographic(view_height=3)))
        for name, x in (("left", -1), ("right", 1)):
            scene.add(engine.Model("walker.glb", position=Position(x=x, z=4)), name=name)
        self.left = self.level.model("left")
        self.right = self.level.model("right")
        for actor in (self.left, self.right):
            actor.play("Idle", loop=True)
        scene.add(SceneObject(mesh=MeshData.panel(width=10, height=7), position=Position(y=1, z=6),
                              material=engine.Material(lit=True, casts_shadow=False)))
        self.sun = engine.DirectionalLight(direction=Position(x=1, z=-2), ambient=.15,
                   shadows=engine.ShadowSettings(resolution=512, center=Position(z=5), width=10, height=8, depth=12))
        self.ticks = 0
        scene.on_update = self.update

    def update(self, seconds: float) -> None:
        self.ticks += 1
        if self.ticks % 128 == 16:
            self.left.crossfade("Walk", seconds=.25, loop=True)
        elif self.ticks % 128 == 96:
            self.left.crossfade("Idle", seconds=.25, loop=True)


if __name__ == "__main__":
    course = WalkerCourse()
    engine.run("Skeletal animation", scene=course.level, light=course.sun, fixed_step=engine.FixedStep(hz=64))
