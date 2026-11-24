"""Travel between an authored gate and a procedurally generated platform."""

from concurrent.futures import Executor
from pathlib import Path

import engine
from engine.collision import Bounds, Wall
from engine.geometry import MeshData, Position
from engine.scene import SceneObject


class RegionCourse:
    def __init__(self, executor: Executor | None = None) -> None:
        self.level = engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(Path(__file__).parent / "assets"))
        self.opened = False
        self.tick = 0
        size = Bounds(width=5, height=5, depth=10)
        regions = [engine.Region(name="entry", center=Position(), bounds=size, source=Path("gate_region.json")),
                   engine.Region(name="yard", center=Position(x=14), bounds=size, source=self.platform)]
        self.streamer = engine.RegionStreamer(self.level, regions, enter_distance=2, leave_distance=4,
                        on_load=self.restore, on_unload=self.save, executor=executor, uploads_per_tick=1)
        self.level.scene.on_update = self.update
        self.level.scene.on_exit = self.streamer.close

    def platform(self) -> engine.RegionData:
        center = Position(x=14, z=4)
        deck = SceneObject(mesh=MeshData.box(width=4, height=1, depth=2), position=center)
        floor = Wall(center=center, bounds=Bounds(width=4, height=1, depth=2))
        return engine.RegionData((engine.RegionPlacement("deck", deck),), ((floor, 1),))

    def restore(self, group: engine.LoadedRegion) -> None:
        if group.name == "entry" and self.opened:
            self.raise_gate()

    def raise_gate(self) -> None:
        scene = self.level.scene
        gate = scene.get(scene.entity("entry/gate"))
        assert isinstance(gate, SceneObject) and gate.transform is not None
        gate.transform.position = Position(y=3, z=4)

    def save(self, group: engine.LoadedRegion) -> None:
        if group.name == "entry":
            gate = self.level.scene.get(group.entities["gate"])
            assert isinstance(gate, SceneObject) and gate.transform is not None
            self.opened = gate.transform.position.y == 3

    def update(self, seconds: float) -> None:
        self.tick += 1
        point = Position(x=14 if 40 <= self.tick % 120 < 80 else 0)
        self.level.camera.position = point
        self.streamer.update(point)
        if self.tick == 30 and "entry" in self.streamer.loaded:
            self.raise_gate()


if __name__ == "__main__":
    course = RegionCourse()
    engine.run("World regions", scene=course.level, fixed_step=engine.FixedStep(hz=64))
