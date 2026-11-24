"""Click the opposite landing, press Space to close the door, then click the isolated platform."""

from math import atan2, degrees
from pathlib import Path

import engine
from engine.collision import Bounds
from engine.geometry import Position, Scale, Transform
from engine.input import Controls, Key, MouseButton


COURSE = Path(__file__).with_name("levels") / "click_to_move.json"
WALKER = engine.NavigationProfile(name="walker", bounds=Bounds(width=.5, height=1.4, depth=.5), max_step_height=.2)
DOOR = Position(y=.8, z=-1)
DOOR_SIZE = Bounds(width=.35, height=1.6, depth=1.2)


def bake_course(level: engine.SceneFile) -> engine.NavigationMesh:
    mesh = level.bake_navigation(WALKER, layers=1)
    mesh.add_link("Door", center=DOOR, bounds=DOOR_SIZE)
    return mesh


class ClickCourse:
    def __init__(self, level: engine.SceneFile | None = None, *, controls: Controls | None = None,
                 mesh: engine.NavigationMesh | None = None) -> None:
        self.level = level or engine.load_scene(COURSE)
        self.controls = controls or Controls()
        self.mesh = mesh or bake_course(self.level)
        self.open = True
        door = self.level.scene.get(self.level.scene.entity("Door"))
        assert isinstance(door, engine.Model) and door.transform is not None
        self.door = door.transform
        self.open_position = self.door.position
        spawn = self.level.marker("Start").to_world(Position())
        self.body = engine.CharacterController(self.level.collision, position=spawn + Position(y=WALKER.bounds.height/2),
                                               bounds=WALKER.bounds, max_step_height=WALKER.max_step_height,
                                               max_slope_degrees=WALKER.max_slope_degrees)
        self.agent = engine.NavigationAgent(self.body, self.mesh, speed=3.5)
        self.pose = Transform(position=spawn)
        self.actor = self.level.scene.add(engine.Model("assets/walker.glb", transform=self.pose, scale=Scale(x=.72, y=.72, z=.72)),
                             name="Walker")
        self.walker = self.level.model("Walker")
        self.walker.play("Idle", loop=True)
        self.debug = engine.CollisionDebug(self.level.collision, layers=0, thickness=.035)
        self.show_surface = False
        self.caption = self.level.scene.add(engine.Text("Click a floor   Space: gate   Tab: navigation", inset_x=12, inset_y=12))
        self.level.scene.on_update = self.update

    def update(self, seconds: float) -> None:
        previous = self.body.feet_position
        status = self.agent.status
        if self.controls.pressed(Key.SPACE):
            self.open = not self.open
            self.door.position = self.open_position if self.open else DOOR
            self.mesh.set_link_enabled("Door", self.open)
        if self.controls.pressed(Key.TAB):
            self.show_surface = not self.show_surface
        if self.controls.pressed(MouseButton.LEFT) and self.controls.pointer is not None:
            hit = self.level.pick_at(self.controls.pointer)
            if hit is not None:
                self.agent.move_to(hit.position)
        self.agent.step(seconds)
        self.pose.position = self.body.feet_position
        delta = self.pose.position - previous
        if abs(delta.x) + abs(delta.z) > 1e-6:
            self.pose.rotation_y_degrees = degrees(atan2(delta.x, delta.z))
        if status != self.agent.status:
            clip = "Walk" if self.agent.status == engine.NavigationStatus.MOVING else "Idle"
            self.walker.crossfade(clip, seconds=.15, loop=True)
            self.level.scene.remove(self.caption)
            text = f"{self.agent.status.name}   Click a floor   Space: gate   Tab: navigation"
            self.caption = self.level.scene.add(engine.Text(text, inset_x=12, inset_y=12))
        self.debug.clear()
        if self.show_surface:
            self.debug.navigation(self.mesh, origin=self.pose.position)
        self.debug.path(p + Position(y=.12) for p in (self.pose.position, *self.agent.remaining_points))


def main() -> None:
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--inspect", action="store_true", help="edit the course and preview its rebaked routes")
    parser.add_argument("--save", type=Path, default=Path("click_to_move.edited.json"), help="working scene for the inspector")
    args = parser.parse_args()
    if args.inspect:
        from .inspector_workshop import InspectorWorkshop
        InspectorWorkshop(args.save).run()
    else:
        course = ClickCourse()
        engine.run("Click to move", scene=course.level, controls=course.controls,
                   debug=course.debug, fixed_step=engine.FixedStep(hz=64))


if __name__ == "__main__":
    main()
