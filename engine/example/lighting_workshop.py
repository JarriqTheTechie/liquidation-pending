"""Move a point light and a spotlight across an alpha-tested panel."""

from math import sin

import engine
from engine.assets import TextureData
from engine.geometry import Color, MeshData, Position, Transform
from engine.scene import SceneObject


class LightCourse:
    def __init__(self) -> None:
        self.lamp = Transform(position=Position(x=-1, z=3))
        self.spot = Transform(position=Position(x=1, z=2))
        wall = SceneObject(mesh=MeshData.panel(width=6, height=4), position=Position(z=5),
                           material=engine.Material(lit=True))
        fence = SceneObject(mesh=MeshData.panel(width=2, height=1), position=Position(y=1, z=4),
               material=engine.Material(alpha_cutoff=.6), texture=TextureData(width=4, height=1,
               rgba=bytes(channel for a in (32, 100, 180, 255) for channel in (100, 140, 190, a))))
        self.level = engine.SceneFile(scene=engine.Scene([wall, fence]), assets=engine.AssetDirectory("."),
              camera=engine.Camera(projection=engine.Orthographic(view_height=4)), lights=[
              engine.PointLight(transform=self.lamp, range=4, color=Color(.2, 1, .4)),
              engine.SpotLight(transform=self.spot, range=6, color=Color(1, .3, .2))])
        self.sun = engine.DirectionalLight(direction=Position(x=1, z=1), ambient=.1,
                          shadows=engine.ShadowSettings(center=Position(z=5), width=10, height=8, depth=12))
        self.time = 0.

    def update(self, seconds: float) -> None:
        self.time += seconds
        self.lamp.position = Position(x=2*sin(self.time), z=3)
        self.spot.rotation_y_degrees = 30*sin(self.time*1.5)


if __name__ == "__main__":
    course = LightCourse()
    engine.run("Masked materials and lights", scene=course.level, light=course.sun, on_update=course.update)
