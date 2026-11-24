"""A looping emitter travels across the listener and out of earshot."""

from math import sin
from pathlib import Path

import engine
from engine.geometry import MeshData, Position, Transform
from engine.scene import SceneObject


class SoundCourse:
    def __init__(self) -> None:
        self.audio = engine.Audio()
        self.pose = Transform(position=Position(x=-4, z=3))
        self.voice: engine.SpatialVoice | None = None
        self.elapsed = 0.0
        obj = SceneObject(mesh=MeshData.cube(), transform=self.pose, position=Position())
        self.level = engine.SceneFile(scene=engine.Scene([obj], on_enter=self.enter, on_update=self.update),
                                      assets=engine.AssetDirectory(Path(__file__).parent / "assets"))

    def enter(self) -> None:
        self.voice = self.audio.play_at("selection.wav", self.pose, loop=True, max_distance=8)

    def update(self, seconds: float) -> None:
        self.elapsed += seconds
        self.pose.position = Position(x=10*sin(self.elapsed * 2), z=3)


if __name__ == "__main__":
    course = SoundCourse()
    engine.run("Spatial audio", scene=course.level, audio=course.audio)
