"""Project-styled buttons and keyboard, pointer and controller focus order."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import cos, radians, sin

from .input import Controls, InputDevice
from .ui import ScreenLayout


@dataclass(eq=False, slots=True)
class MenuButton:
    """Share layout with a project-drawn panel. Width and height define its hit area."""

    layout: ScreenLayout
    activate: Callable[[], None]
    enabled: bool = True

    def _hit(self, px: float, py: float, width: int, height: int) -> bool:
        x, y, w, h = self.layout.rectangle(width, height, (1, 1))
        dx, dy = px - x - w / 2, py - y - h / 2
        angle = radians(self.layout.rotation_degrees)
        local_x = cos(angle) * dx - sin(angle) * dy + w / 2
        local_y = sin(angle) * dx + cos(angle) * dy + h / 2
        return 0 <= local_x < w and 0 <= local_y < h


class MenuFocus:
    """Call once per menu frame with press edges from the active menu action map."""

    def __init__(self, buttons: Sequence[MenuButton]) -> None:
        self.buttons = tuple(buttons)
        self.focused: MenuButton | None = None
        self.reset()

    def reset(self) -> None:
        self.focused = next((b for b in self.buttons if b.enabled and b.layout.visible), None)

    def update(self, controls: Controls, *, previous: bool = False, following: bool = False,
               confirm: bool = False, click: bool = False) -> None:
        if not controls.focused:
            self.focused = None
            return
        available = [b for b in self.buttons if b.enabled and b.layout.visible]
        if not available:
            self.focused = None
            return
        if click or (controls.active_device is InputDevice.MOUSE and not (previous or following or confirm)):
            point = (controls.pointer_press or controls.pointer) if click else controls.pointer
            self.focused = None
            if point is not None and not controls.mouse_captured:
                ww, wh = controls.viewport.window_size
                w, h = controls.viewport.drawable_size or (ww, wh)
                self.focused = next((b for b in reversed(available)
                                     if b._hit(point.x * w / ww, point.y * h / wh, w, h)), None)
            activate = click
        else:
            direction = int(following) - int(previous)
            if self.focused in available:
                self.focused = available[(available.index(self.focused) + direction) % len(available)]
            else:
                self.focused = available[-1 if direction < 0 else 0]
            activate = confirm
        if activate and self.focused is not None:
            self.focused.activate()

