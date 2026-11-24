"""Cross a checkpoint, fall onto a respawn marker, then leave through the upper gate."""

from enum import Enum, auto
from pathlib import Path

import engine
from engine.collision import Bounds
from engine.geometry import Color, MeshData, Position, Scale, Transform
from engine.input import ActionMap, AxisBinding, GamepadButton, Key
from engine.scene import SceneObject


LEVELS = Path(__file__).with_name("levels")
PLAYER_TRIGGERS = 2
PLAYER_SIZE = Bounds(width=0.5, height=1.4, depth=0.5)


class Action(Enum):
    MOVE = auto()
    DASH = auto()


class Stage:
    def __init__(self, level: engine.SceneFile, instruction: str) -> None:
        self.level = level
        self.spawn = level.marker("player_start")
        self.body = Transform()
        self.respawn()
        level.scene.add(SceneObject(mesh=MeshData.cube(), transform=self.body, position=Position(),
                                    scale=Scale(x=PLAYER_SIZE.width, y=PLAYER_SIZE.height, z=PLAYER_SIZE.depth),
                                    tint=Color(red=1, green=0.85, blue=0.3)))
        self.label = level.scene.add(engine.Text(instruction, inset_x=12, inset_y=12))

    def message(self, text: str) -> None:
        self.level.scene.remove(self.label)
        self.label = self.level.scene.add(engine.Text(text, inset_x=12, inset_y=12))

    def respawn(self) -> None:
        self.player = engine.CharacterController(self.level.collision, bounds=PLAYER_SIZE,
                                                position=self.spawn.to_world(Position()), trigger_layers=PLAYER_TRIGGERS)
        self.body.position = self.player.position
        self.body.rotation_y_degrees = self.spawn.rotation_y_degrees


class LevelWorkshop:
    def __init__(self) -> None:
        self.actions = ActionMap({Action.DASH: (Key.SPACE, GamepadButton.SOUTH)}, axes={Action.MOVE: AxisBinding()})
        arrival = engine.load_scene(LEVELS / "arrival.json", required_markers=("player_start", "upper_landing"))
        self.stage = Stage(arrival, "WASD / STICK MOVE    SPACE / SOUTH DASH THROUGH THE GREEN GATE")
        self.manager = engine.SceneManager(arrival)
        self.destination = LEVELS / "landing.json"
        arrival.collision.trigger("checkpoint").on_enter = self.checkpoint
        arrival.collision.trigger("exit_gate").on_enter = self.exit_gate
        arrival.scene.on_update = self.update

    def checkpoint(self, event: engine.TriggerEvent) -> None:
        self.stage.spawn = self.stage.level.marker("upper_landing")
        self.stage.message("CHECKPOINT SAVED    WALK OFF THE PLATFORM TO RESPAWN ON THE UPPER LEDGE")

    def exit_gate(self, event: engine.TriggerEvent) -> None:
        try:
            level = engine.load_scene(self.destination, required_markers=("player_start",))
            destination = Stage(level, "SECOND LEVEL    WASD / STICK TO EXPLORE")
            level.scene.on_update = self.update
            self.manager.switch_to(level)
        except (ValueError, RuntimeError) as error:
            self.stage.message("LEVEL LOAD FAILED    LEAVE AND RE-ENTER THE GATE TO RETRY")
            print(error)
            return
        self.stage = destination

    def update(self, seconds: float) -> None:
        stage = self.stage
        move = self.actions.axis(Action.MOVE)
        direction = Position(x=move.x, z=move.y)
        velocity = direction.scaled(4)
        if self.actions.pressed(Action.DASH) and seconds > 0:
            direction = direction.scaled(1 / direction.length()) if direction.length() else Position(x=1)
            velocity = direction.scaled(2.5 / seconds)
        stage.body.position = stage.player.step(seconds, planar_velocity=velocity)
        if stage.body.position.y < -3:
            stage.respawn()
            if stage.spawn is stage.level.markers.get("upper_landing"):
                stage.message("UPPER LANDING    CROSS THE ORANGE GATE TO ENTER THE SECOND LEVEL")


def main() -> None:
    workshop = LevelWorkshop()
    engine.run("Checkpoint workshop", scene=workshop.manager, controls=workshop.actions.controls,
               fixed_step=engine.FixedStep())


if __name__ == "__main__":
    main()
