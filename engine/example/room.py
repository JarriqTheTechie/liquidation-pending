"""Explore with keyboard and mouse or a game controller."""

import argparse
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from enum import Enum, auto
from math import cos, hypot, radians, sin
from pathlib import Path

from engine import FixedStep
from engine.collision import Bounds, CollisionWorld
from engine.example.door import Door
from engine.example.room_scene import RoomFileError, load_room
from engine.geometry import Position
from engine.input import ActionMap, Binding, Controls, GamepadButton, Key
from engine.scene import Camera, show_scene

DEFAULT_SCENE = Path(__file__).with_name("room.json")
PLAYER_BOUNDS = Bounds(width=0.5, height=1, depth=0.5)
STEP_SECONDS = 1 / 64
WALK_SPEED = 2.0
EYE_HEIGHT = 0.55
MOUSE_DEGREES_PER_COUNT = 0.15
STICK_DEGREES_PER_SECOND = 150.0
INTERACTION_REACH = 1.25  # Meters from the player's center to the door panel.


class Action(Enum):
    FORWARD = auto()
    BACKWARD = auto()
    LEFT = auto()
    RIGHT = auto()
    RESET = auto()
    INTERACT = auto()


ROOM_BINDINGS: dict[Action, Binding] = {
    Action.FORWARD: (Key.W, Key.UP),
    Action.BACKWARD: (Key.S, Key.DOWN),
    Action.LEFT: (Key.A, Key.LEFT),
    Action.RIGHT: (Key.D, Key.RIGHT),
    Action.RESET: (Key.SPACE, GamepadButton.SOUTH),
    Action.INTERACT: (Key.E, GamepadButton.WEST),
}


@dataclass
class Player:
    position: Position = field(default_factory=Position)
    heading_degrees: float = 0
    _spawn: Position = field(init=False)

    def __post_init__(self) -> None:
        self._spawn = self.position

    def reset(self) -> None:
        self.position = self._spawn
        self.heading_degrees = 0

    def walk(self, world: CollisionWorld, seconds: float, *, sideways: float, forward: float) -> None:
        distance = WALK_SPEED * seconds / max(1.0, hypot(sideways, forward))
        heading = radians(self.heading_degrees)
        step_x = (sideways * cos(heading) + forward * sin(heading)) * distance
        step_z = (forward * cos(heading) - sideways * sin(heading)) * distance
        if step_x:
            next_x = replace(self.position, x=self.position.x + step_x)
            if not world.would_collide(PLAYER_BOUNDS, at=next_x):
                self.position = next_x
        if step_z:
            next_z = replace(self.position, z=self.position.z + step_z)
            if not world.would_collide(PLAYER_BOUNDS, at=next_z):
                self.position = next_z


def interact_with_nearest_door(doors: Iterable[Door], position: Position) -> None:
    nearest = min(doors, key=lambda door: door.collider.distance_to(position), default=None)
    if nearest is not None and nearest.collider.distance_to(position) <= INTERACTION_REACH:
        nearest.try_toggle(PLAYER_BOUNDS, at=position)


def main(scene_file: Path = DEFAULT_SCENE, *, asset_dir: Path = Path("assets")) -> None:
    scene = load_room(scene_file, asset_dir=asset_dir)
    layout = scene.build()
    world = layout.collision_world()
    if world.would_collide(PLAYER_BOUNDS, at=scene.player_start):
        raise RoomFileError(f"{scene_file.resolve()}: player_start overlaps a wall or door")
    player = Player(position=scene.player_start)
    camera = Camera(position=replace(player.position, y=player.position.y + EYE_HEIGHT))
    controls = Controls(mouse_look=True)
    actions = ActionMap(ROOM_BINDINGS, controls=controls)

    def update(seconds: float) -> None:
        if actions.pressed(Action.RESET):
            for door in layout.doors.values():
                door.close()
            player.reset()
        else:
            if actions.pressed(Action.INTERACT):
                interact_with_nearest_door(layout.doors.values(), player.position)
            mouse_turn = controls.mouse_delta_x * MOUSE_DEGREES_PER_COUNT
            stick_turn = controls.right_stick.x * STICK_DEGREES_PER_SECOND * min(seconds, 8 * STEP_SECONDS)
            player.heading_degrees = (player.heading_degrees + mouse_turn + stick_turn) % 360
            sideways = controls.left_stick.x + actions.held(Action.RIGHT) - actions.held(Action.LEFT)
            forward = controls.left_stick.y + actions.held(Action.FORWARD) - actions.held(Action.BACKWARD)
            player.walk(world, seconds, sideways=sideways, forward=forward)
        camera.position = replace(player.position, y=player.position.y + EYE_HEIGHT)
        camera.rotation_y_degrees = player.heading_degrees

    show_scene(layout.objects, camera=camera, controls=controls, on_update=update, fixed_step=FixedStep(hz=1 / STEP_SECONDS),
               title="Engine | WASD or left stick to walk | Click to look | E or west button for door")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, default=DEFAULT_SCENE, help="Path to a room JSON file")
    parser.add_argument("--asset-dir", type=Path, default=Path("assets"),
                        help="Model and texture directory, relative to the scene or absolute")
    args = parser.parse_args()
    try:
        main(args.scene, asset_dir=args.asset_dir)
    except (RuntimeError, RoomFileError) as error:
        raise SystemExit(str(error)) from error
