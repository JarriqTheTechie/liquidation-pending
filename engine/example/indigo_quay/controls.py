"""Camera-relative market exploration and a matching mouse/pad duel layout."""

from math import cos, hypot, radians, sin

from engine.input import Controls, GamepadButton, Key, MouseButton

from .mission import Command


def read_command(controls: Controls, camera_yaw: float) -> Command:
    x = int(controls.held(Key.D)) - int(controls.held(Key.A))
    z = int(controls.held(Key.W)) - int(controls.held(Key.S))
    if x or z:
        length = hypot(x, z)
        side, forward = x / length, z / length
        run = controls.held(Key.LEFT_CTRL, Key.RIGHT_CTRL)
    else:
        side, forward = controls.left_stick
        run = hypot(side, forward) > 0.92
    yaw = radians(camera_yaw)
    press = controls.pressed
    return Command(
        move_x=side * cos(yaw) + forward * sin(yaw),
        move_z=forward * cos(yaw) - side * sin(yaw),
        light=press(MouseButton.LEFT, GamepadButton.WEST),
        heavy=press(MouseButton.RIGHT, GamepadButton.NORTH),
        guard=controls.held(Key.E, GamepadButton.EAST),
        parry=press(Key.E, GamepadButton.EAST),
        dodge=press(Key.SPACE, GamepadButton.SOUTH),
        lock=press(Key.TAB, GamepadButton.DPAD_UP),
        cycle=press(Key.C, GamepadButton.DPAD_RIGHT),
        interact=press(Key.ENTER, GamepadButton.DPAD_DOWN),
        pause=press(Key.ESCAPE, GamepadButton.START),
        retry=press(Key.R),
        run=run,
        journal=press(Key.I, GamepadButton.DPAD_LEFT),
    )
