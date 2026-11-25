"""The same fixed-tick command vocabulary for mouse, keyboard and controller."""

from math import cos, hypot, radians, sin

from engine.input import Controls, GamepadButton, Key, MouseButton

from .duel import Command


def read_command(controls: Controls, camera_yaw: float) -> Command:
    """Turn camera-relative stick/WASD movement into a world-space footprint."""
    x = int(controls.held(Key.D)) - int(controls.held(Key.A))
    z = int(controls.held(Key.W)) - int(controls.held(Key.S))
    if x or z:
        length = hypot(x, z)
        lateral, forward = x / length, z / length
    else:
        lateral, forward = controls.left_stick
    angle = radians(camera_yaw)
    pressed = controls.pressed
    return Command(
        move_x=lateral * cos(angle) + forward * sin(angle),
        move_z=forward * cos(angle) - lateral * sin(angle),
        light=pressed(MouseButton.LEFT, GamepadButton.WEST),
        heavy=pressed(MouseButton.RIGHT, GamepadButton.NORTH),
        parry=pressed(Key.E, GamepadButton.EAST),
        dodge=pressed(Key.SPACE, GamepadButton.SOUTH),
        lock=pressed(Key.TAB, GamepadButton.DPAD_UP),
        cycle=pressed(Key.C, GamepadButton.DPAD_RIGHT),
        interact=pressed(Key.ENTER, GamepadButton.DPAD_DOWN),
        pause=pressed(Key.ESCAPE, GamepadButton.START),
        retry=pressed(Key.R),
    )
