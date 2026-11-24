"""A walking character reroutes across a ramp when its shortcut closes."""

from math import atan2, degrees
from pathlib import Path

import engine
from engine.collision import Bounds, BoxCollider
from engine.geometry import WHITE, Color, MeshData, Position, Scale, Transform, Vertex
from engine.scene import SceneObject


COURSE = Path(__file__).with_name("levels") / "navigation.json"
SHORTCUT = ("Junction", "Exit")
RAMP_GATE = ("Junction", "Ramp entry")


def ramp_mesh() -> MeshData:
    vertices: list[Vertex] = []
    for x, height in ((-3., 0.), (0., 1.2), (3.25, 0.)):
        vertices.append(Vertex(x=x, y=height, z=1.65, color=WHITE))
        vertices.append(Vertex(x=x, y=height, z=3.35, color=WHITE))
    return MeshData(vertices, [0, 1, 2, 2, 1, 3, 2, 3, 4, 4, 3, 5])


class NavigationCourse:
    def __init__(self) -> None:
        self.level = engine.load_scene(COURSE)
        self._box(Bounds(width=13, height=.3, depth=7), Position(y=-.15, z=.8), Color(.24, .29, .33))
        ramp = ramp_mesh()
        self.level.collision.register_mesh(ramp)
        self.level.scene.add(SceneObject(mesh=ramp, position=Position(), tint=Color(.27, .64, .52)))
        self.shortcut_gate = self._box(Bounds(width=.2, height=1.2, depth=1.7),
                                       Position(x=2, y=2.5, z=-1), Color(.9, .35, .15))
        self.ramp_gate = self._box(Bounds(width=1.8, height=1.2, depth=.2),
                                    Position(x=-3, y=2.5, z=.8), Color(.9, .35, .15))
        spawn = self.level.marker("Start").to_world(Position())
        self.body = engine.CharacterController(self.level.collision, position=spawn + Position(y=.7),
                                               bounds=Bounds(width=.5, height=1.4, depth=.5))
        self.agent = engine.NavigationAgent(self.body, self.level.navigation, speed=3.5)
        self.pose = Transform(position=spawn)
        self.level.scene.add(engine.Model("walker.glb", transform=self.pose, scale=Scale(x=.72, y=.72, z=.72)),
                             name="walker")
        self.walker = self.level.model("walker")
        self.walker.play("Walk", loop=True)
        self.debug = engine.CollisionDebug(self.level.collision, layers=0, thickness=.06)
        self.returning = False
        self._return_delay = 0.
        self._caption = self.level.scene.add(engine.Text("Taking the shortcut", inset_x=12, inset_y=12))
        self.agent.move_to("Exit")
        self.level.scene.on_update = self.update

    def _box(self, size: Bounds, position: Position, color: Color) -> Transform:
        pose = Transform(position=position)
        self.level.collision.register(BoxCollider(bounds=size, transform=pose))
        mesh = MeshData.box(width=size.width, height=size.height, depth=size.depth)
        self.level.scene.add(SceneObject(mesh=mesh, transform=pose, position=Position(), tint=color))
        return pose

    def _message(self, text: str) -> None:
        self.level.scene.remove(self._caption)
        self._caption = self.level.scene.add(engine.Text(text, inset_x=12, inset_y=12))

    def _close_gate(self, pose: Transform, link: tuple[str, str]) -> None:
        pose.position = Position(x=pose.position.x, y=.6, z=pose.position.z)
        self.level.navigation.set_enabled(*link, False)

    def update(self, seconds: float) -> None:
        previous = self.body.feet_position
        if self.shortcut_gate.position.y > 1 and previous.x > .7:
            self._close_gate(self.shortcut_gate, SHORTCUT)
            self._message("Shortcut closed - taking the ramp")
        if self.returning and self.ramp_gate.position.y > 1 and previous.z > .45:
            self._close_gate(self.ramp_gate, RAMP_GATE)
            self._message("Both gates closed - start unreachable")
        self.agent.step(seconds)
        self.pose.position = self.body.feet_position
        delta = self.pose.position - previous
        if abs(delta.x) + abs(delta.z) > 1e-6:
            self.pose.rotation_y_degrees = degrees(atan2(delta.x, delta.z))
        if self.agent.status == engine.NavigationStatus.ARRIVED and not self.returning:
            if self._return_delay == 0:
                self._message("Exit reached")
            self._return_delay += seconds
            if self._return_delay >= 1:
                self.returning = True
                self.agent.move_to("Start")
                self._message("Returning to start")
        clip = "Walk" if self.agent.status == engine.NavigationStatus.MOVING else "Idle"
        player = self.walker.playback
        if player and player.name != clip:
            self.walker.crossfade(clip, seconds=.15, loop=True)
        self.debug.clear()
        self.debug.path(p + Position(y=.16) for p in (self.pose.position, *self.agent.remaining_points))


if __name__ == "__main__":
    course = NavigationCourse()
    engine.run("Waypoint navigation", scene=course.level, debug=course.debug, fixed_step=engine.FixedStep(hz=60))
