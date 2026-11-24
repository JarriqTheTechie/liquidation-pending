"""Aim at either gate with the mouse or the center reticle to raise or lower it."""

from enum import Enum, auto
from pathlib import Path

import engine
from engine.collision import Bounds, ColliderRegistration, Wall
from engine.geometry import Color, MeshData, Position
from engine.input import ActionMap, AxisBinding, GamepadButton, Key, MouseButton
from engine.scene import SceneObject


COURSE = Path(__file__).with_name("levels") / "gates.json"


class Action(Enum):
    TOGGLE = auto()
    AIM = auto()
    INSPECT = auto()
    WALL = auto()


class GateWorkshop:
    def __init__(self) -> None:
        self.level = engine.load_scene(COURSE, required_clips=[(name, "Open") for name in ("left_gate", "right_gate")])
        self.actions = ActionMap({
            Action.TOGGLE: (Key.E, MouseButton.LEFT, GamepadButton.SOUTH, Key.SPACE),
            Action.INSPECT: (Key.TAB, GamepadButton.WEST),
            Action.WALL: (Key.V, GamepadButton.NORTH),
        }, axes={Action.AIM: AxisBinding(left=Key.LEFT, right=Key.RIGHT, up=Key.UP, down=Key.DOWN)})
        self.focus = self.level.track_focus(self.actions.controls, max_distance=12)
        self.debug = engine.CollisionDebug(self.level.collision, enabled=False)
        self.debug.inspect(self.focus)
        self.raised: set[engine.Entity] = set()
        self.wall: ColliderRegistration | None = None
        self.wall_view: engine.Entity | None = None
        self.prompt = ""
        self._prompt_entity: engine.Entity | None = None
        self.focus.on_leave = lambda _: self._show_prompt("")
        self.level.scene.add(engine.Text("Mouse / arrows / left stick: aim    Tab / West: inspect    V / North: wall",
                                         inset_x=12, inset_y=12))
        self.level.scene.add(engine.Text("+", anchor=engine.Anchor.CENTER))
        self.level.scene.on_update = self.update

    def toggle_wall(self) -> None:
        if self.wall is not None and self.wall_view is not None:
            self.level.collision.remove(self.wall)
            self.level.scene.remove(self.wall_view)
            self.wall = self.wall_view = None
            return
        bounds = Bounds(width=7, height=3.6, depth=0.1)
        center = Position(y=1.6, z=-2)
        self.wall = self.level.collision.register(Wall(center=center, bounds=bounds))
        panel = MeshData.box(width=bounds.width, height=bounds.height, depth=bounds.depth)
        self.wall_view = self.level.scene.add(SceneObject(mesh=panel, position=center, tint=Color(0.4, 0.45, 0.5)))

    def update(self, seconds: float) -> None:
        if self.actions.pressed(Action.INSPECT):
            self.debug.enabled = not self.debug.enabled
        if self.actions.pressed(Action.WALL):
            self.toggle_wall()

        target = self.focus.current
        prompt = ""
        if target is not None and target.entity is not None and target.collider_name == "bar":
            entity = target.entity
            gate = self.level.scene.model(entity, self.level.assets)
            if self.actions.pressed(Action.TOGGLE):
                if gate.playback is None:
                    gate.play("Open")
                else:
                    gate.playback.reverse()
                if entity in self.raised:
                    self.raised.remove(entity)
                else:
                    self.raised.add(entity)
            verb = "Lower gate" if entity in self.raised else "Raise gate"
            prompt = f"[{self.actions.binding_label(Action.TOGGLE)}] {verb} ({entity.name})"
        self._show_prompt(prompt)

        aim = self.actions.axis(Action.AIM)
        camera = self.level.camera
        camera.position += Position(x=aim.x * 3 * seconds, y=aim.y * 3 * seconds)

    def _show_prompt(self, prompt: str) -> None:
        if prompt == self.prompt:
            return
        if self._prompt_entity is not None:
            self.level.scene.remove(self._prompt_entity)
        self.prompt = prompt
        self._prompt_entity = self.level.scene.add(engine.Text(prompt, inset_x=12, inset_y=32)) if prompt else None


def main() -> None:
    workshop = GateWorkshop()
    engine.run("Model picking workshop", scene=workshop.level, debug=workshop.debug, fixed_step=engine.FixedStep())


if __name__ == "__main__":
    main()
