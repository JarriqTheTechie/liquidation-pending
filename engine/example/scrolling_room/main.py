"""Walk through the depot with the arrow keys and click the striped door to change rooms."""

from math import hypot
from pathlib import Path
import sys

import engine
from engine.geometry import Color
from engine.input import Controls, Key, MouseButton


ROOM = Path(__file__).with_name("room.json")


class Depot:
    def __init__(self) -> None:
        self.controls = Controls()
        self.rooms = (engine.load_scene(ROOM), engine.load_scene(ROOM))
        self.manager = engine.SceneManager(self.rooms[0])
        self.visits = 0
        for number, room in enumerate(self.rooms):
            scene = room.scene
            scene.add(engine.Text(f"DEPOT {number + 1}   Arrows: walk   Click striped door: travel",
                                  inset_x=12, inset_y=12))
            floor = scene.get(scene.entity("floor"))
            assert isinstance(floor, engine.Sprite)
            if number:
                floor.tint = Color(.7, .88, 1.)
            scene.on_update = self.update

    def update(self, seconds: float) -> None:
        scene = self.manager.current
        world = scene.collision2d
        assert world is not None
        actor = scene.entity("player")
        player = scene.get(actor)
        assert isinstance(player, engine.Sprite)
        dx = int(self.controls.held(Key.RIGHT)) - int(self.controls.held(Key.LEFT))
        dy = int(self.controls.held(Key.DOWN)) - int(self.controls.held(Key.UP))
        if dx or dy:
            collider = next(c for c in world.colliders if c.entity is actor)
            world.move_and_slide(collider, engine.Vec2(dx, dy) * (100 * seconds / hypot(dx, dy)))
            if dx:
                player.flip_x = dx < 0
        camera = scene.camera2d
        width, height = scene.viewport.window_size
        camera.position = engine.Vec2(
            max(0., min(640 - width / camera.zoom, player.transform.position.x - width / (2 * camera.zoom))),
            max(0., min(240 - height / camera.zoom, player.transform.position.y - height / (2 * camera.zoom))),
        )
        pointer = self.controls.pointer_press or self.controls.pointer
        if self.controls.pressed(MouseButton.LEFT) and pointer is not None:
            point = camera.screen_to_world(pointer, scene.viewport)
            if any(c.entity is scene.entity("door") for c in world.point(point)):
                self.visits += 1
                self.manager.switch_to(self.rooms[self.visits % 2])


def main() -> None:
    depot = Depot()
    frames = 0

    def smoke(seconds: float) -> None:
        nonlocal frames
        frames += 1
        if frames == 4:
            engine.request_quit()

    engine.run("Scrolling depot", scene=depot.manager, controls=depot.controls, window_size=(800, 480),
               on_frame=smoke if "--smoke" in sys.argv else None)


if __name__ == "__main__":
    main()
