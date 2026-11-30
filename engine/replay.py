"""Portable, tick-indexed controller recordings for the fixed-step runners."""

from pathlib import Path

from ._runtime import FixedStep
from ._storage import JSONValue, boolean, items, mapping, number, read_json, version, write_json
from .input import Button, Controls, InputDevice, InputFrame, PointerPosition, Stick, Viewport
from .persistence import _binding, _button, _button_name


def _buttons_json(buttons: frozenset[Button]) -> list[str]:
    return sorted(_button_name(button) for button in buttons)


def _encode(frame: InputFrame) -> dict[str, object]:
    view = frame.viewport
    return {
        "held": _buttons_json(frame.held),
        "presses": None if frame.presses is None else
        [[_button_name(button), _buttons_json(before)] for button, before in frame.presses],
        "releases": None if frame.releases is None else
        [[_button_name(button), _buttons_json(after)] for button, after in frame.releases],
        "gamepad_connected": frame.gamepad_connected,
        "mouse_delta": [frame.mouse_delta_x, frame.mouse_delta_y],
        "left": frame.left_stick, "right": frame.right_stick,
        "pointer": [frame.pointer.x, frame.pointer.y] if frame.pointer else None,
        "pointer_press": [frame.pointer_press.x, frame.pointer_press.y] if frame.pointer_press else None,
        "viewport": {"window": view.window_size, "drawable": view.drawable_size} if view else None,
        "device": frame.active_device.value if frame.active_device else None,
        "focused": frame.focused, "captured": frame.mouse_captured, "pointer_aim": frame.pointer_aim,
    }


def _pair(value: JSONValue) -> tuple[float, float]:
    x, y = items(value)
    return number(x), number(y)


def _size(value: JSONValue) -> tuple[int, int]:
    width, height = items(value)
    if type(width) is not int or type(height) is not int:
        raise ValueError("Expected integer dimensions")
    return width, height


def _flag(value: JSONValue) -> bool | None:
    return None if value is None else boolean(value)


def _decode(value: JSONValue) -> InputFrame:
    data = mapping(value)
    def point(value: JSONValue) -> PointerPosition | None:
        if value is None:
            return None
        x, y = _pair(value)
        return PointerPosition(x=x, y=y)

    viewport = None
    if data["viewport"] is not None:
        view = mapping(data["viewport"])
        viewport = Viewport(window_size=_size(view["window"]),
                            drawable_size=None if view["drawable"] is None else _size(view["drawable"]))
    def transitions(value: JSONValue) -> tuple[tuple[Button, frozenset[Button]], ...] | None:
        if value is None:
            return None
        edges = []
        for edge in items(value):
            button, before = items(edge)
            edges.append((_button(button), frozenset(_binding(before))))
        return tuple(edges)
    device = data["device"]
    if device is not None and not isinstance(device, str):
        raise ValueError("Expected an input device name")
    dx, dy = _pair(data["mouse_delta"])
    return InputFrame(held=frozenset(_binding(data["held"])), presses=transitions(data["presses"]),
                      releases=transitions(data.get("releases")), gamepad_connected=_flag(data.get("gamepad_connected")),
                      left_stick=Stick(*_pair(data["left"])), right_stick=Stick(*_pair(data["right"])),
                      active_device=InputDevice(device) if device is not None else None,
                      mouse_delta_x=dx, mouse_delta_y=dy, pointer=point(data["pointer"]),
                      pointer_press=point(data.get("pointer_press")), viewport=viewport,
                      mouse_captured=_flag(data["captured"]), focused=_flag(data["focused"]),
                      pointer_aim=_flag(data["pointer_aim"]))


class InputReplay:
    """Call record once per simulation tick, then use frames as run_headless inputs."""

    def __init__(self, fixed_step: FixedStep = FixedStep()) -> None:
        self.fixed_step = fixed_step
        self.frames: list[InputFrame] = []

    def record(self, controls: Controls) -> None:
        self.frames.append(InputFrame.capture(controls))

    def save(self, path: str | Path) -> None:
        write_json(Path(path), {"version": 1, "hz": self.fixed_step.hz, "max_steps": self.fixed_step.max_steps,
                                "frames": [_encode(frame) for frame in self.frames]})

    @classmethod
    def load(cls, path: str | Path) -> "InputReplay":
        document = read_json(Path(path))
        if version(document) != 1:
            raise ValueError("Unsupported replay version")
        limit = document["max_steps"]
        if type(limit) is not int:
            raise ValueError("Expected an integer catch-up limit")
        replay = cls(FixedStep(hz=number(document["hz"]), max_steps=limit))
        replay.frames = [_decode(frame) for frame in items(document["frames"])]
        return replay

