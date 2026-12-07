"""Typed actions, relative mouse motion, and mapped controller sticks."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
import ctypes as c
from dataclasses import dataclass
from enum import Enum, IntEnum
from hashlib import blake2s
from math import hypot, isfinite
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple

from . import _handles as h, sdl
from .controller_settings import ControllerSettings

if TYPE_CHECKING:
    from .mechanic_bindings import MechanicBindings


class Key(IntEnum):
    A = 4
    B = 5
    C = 6
    D = 7
    E = 8
    F = 9
    G = 10
    H = 11
    I = 12
    J = 13
    K = 14
    L = 15
    M = 16
    N = 17
    O = 18
    P = 19
    Q = 20
    R = 21
    S = 22
    T = 23
    U = 24
    V = 25
    W = 26
    X = 27
    Y = 28
    Z = 29
    DIGIT_1 = 30
    DIGIT_2 = 31
    DIGIT_3 = 32
    DIGIT_4 = 33
    DIGIT_5 = 34
    DIGIT_6 = 35
    DIGIT_7 = 36
    DIGIT_8 = 37
    DIGIT_9 = 38
    DIGIT_0 = 39
    ENTER = 40
    ESCAPE = 41
    BACKSPACE = 42
    TAB = 43
    SPACE = 44
    MINUS = 45
    EQUALS = 46
    LEFT_BRACKET = 47
    RIGHT_BRACKET = 48
    BACKSLASH = 49
    SEMICOLON = 51
    APOSTROPHE = 52
    GRAVE = 53
    COMMA = 54
    PERIOD = 55
    SLASH = 56
    F1 = 58
    F2 = 59
    F3 = 60
    F4 = 61
    F5 = 62
    F6 = 63
    F7 = 64
    F8 = 65
    F9 = 66
    F10 = 67
    F11 = 68
    F12 = 69
    INSERT = 73
    HOME = 74
    PAGE_UP = 75
    DELETE = 76
    END = 77
    PAGE_DOWN = 78
    RIGHT = 79
    LEFT = 80
    DOWN = 81
    UP = 82
    KP_DIVIDE = 84
    KP_MULTIPLY = 85
    KP_MINUS = 86
    KP_PLUS = 87
    KP_ENTER = 88
    KP_1 = 89
    KP_2 = 90
    KP_3 = 91
    KP_4 = 92
    KP_5 = 93
    KP_6 = 94
    KP_7 = 95
    KP_8 = 96
    KP_9 = 97
    KP_0 = 98
    KP_PERIOD = 99
    LEFT_CTRL = 224
    LEFT_SHIFT = 225
    LEFT_ALT = 226
    RIGHT_CTRL = 228
    RIGHT_SHIFT = 229
    RIGHT_ALT = 230


class MouseButton(Enum):
    LEFT = 1
    RIGHT = 3


class GamepadButton(Enum):
    SOUTH = 0
    EAST = 1
    WEST = 2
    NORTH = 3
    BACK = 4
    GUIDE = 5
    START = 6
    LEFT_STICK = 7
    RIGHT_STICK = 8
    LEFT_SHOULDER = 9
    RIGHT_SHOULDER = 10
    # SDL exposes triggers as axes. Keep their logical button IDs outside SDL's button range.
    LEFT_TRIGGER = -1
    RIGHT_TRIGGER = -2
    DPAD_UP = 11
    DPAD_DOWN = 12
    DPAD_LEFT = 13
    DPAD_RIGHT = 14
    MISC1 = 15
    RIGHT_PADDLE1 = 16
    LEFT_PADDLE1 = 17
    RIGHT_PADDLE2 = 18
    LEFT_PADDLE2 = 19
    TOUCHPAD = 20
    MISC2 = 21
    MISC3 = 22
    MISC4 = 23
    MISC5 = 24
    MISC6 = 25


SPRINT_BUTTONS = (Key.LEFT_SHIFT, Key.RIGHT_SHIFT, GamepadButton.LEFT_STICK)
DODGE_BUTTONS = (Key.LEFT_CTRL, Key.RIGHT_CTRL, GamepadButton.BACK)


class InputDevice(Enum):
    KEYBOARD = "keyboard"
    MOUSE = "mouse"
    GAMEPAD = "gamepad"


class GamepadFamily(Enum):
    GENERIC = "generic"
    XBOX = "xbox"
    PLAYSTATION = "playstation"
    NINTENDO = "nintendo"


_GAMEPAD_FAMILIES = {
    2: GamepadFamily.XBOX, 3: GamepadFamily.XBOX,
    4: GamepadFamily.PLAYSTATION, 5: GamepadFamily.PLAYSTATION, 6: GamepadFamily.PLAYSTATION,
    7: GamepadFamily.NINTENDO, 8: GamepadFamily.NINTENDO, 9: GamepadFamily.NINTENDO, 10: GamepadFamily.NINTENDO,
}
_FACE_BUTTONS = (GamepadButton.SOUTH, GamepadButton.EAST, GamepadButton.WEST, GamepadButton.NORTH)
_BUTTON_LABELS = {1: "A", 2: "B", 3: "X", 4: "Y", 5: "Cross", 6: "Circle", 7: "Square", 8: "Triangle"}
_GAMEPAD_MENU_LABELS = {
    3: {GamepadButton.BACK: "View", GamepadButton.START: "Menu"},
    4: {GamepadButton.BACK: "Select", GamepadButton.START: "Start"},
    6: {GamepadButton.BACK: "Create"},
}


@dataclass(frozen=True, slots=True, kw_only=True)
class PointerPosition:
    """Window coordinates measured from the top left."""
    x: float
    y: float

    def __post_init__(self) -> None:
        if not (isfinite(self.x) and isfinite(self.y)):
            raise ValueError("Pointer coordinates must be finite")


@dataclass(frozen=True, slots=True, kw_only=True)
class Viewport:
    window_size: tuple[int, int] = (960, 540)
    drawable_size: tuple[int, int] | None = None

    def __post_init__(self) -> None:
        for size in (self.window_size, self.window_size if self.drawable_size is None else self.drawable_size):
            if len(size) != 2 or any(type(n) is not int or n <= 0 for n in size):
                raise ValueError("Viewport dimensions must be positive integers")

    @property
    def aspect(self) -> float:
        width, height = self.drawable_size or self.window_size
        return width / height


def _device(button: _ButtonID) -> InputDevice:
    if isinstance(button, GamepadButton):
        return InputDevice.GAMEPAD
    return InputDevice.MOUSE if isinstance(button, MouseButton) else InputDevice.KEYBOARD


class _Axis(IntEnum):
    LEFT_X = 0
    LEFT_Y = 1
    RIGHT_X = 2
    RIGHT_Y = 3
    LEFT_TRIGGER = 4
    RIGHT_TRIGGER = 5


_TRIGGER_BUTTONS: dict[int, GamepadButton] = {
    _Axis.LEFT_TRIGGER: GamepadButton.LEFT_TRIGGER,
    _Axis.RIGHT_TRIGGER: GamepadButton.RIGHT_TRIGGER,
}


def trigger_pressed(value: int, held: bool = False) -> bool:
    """Turn SDL's 0–32767 trigger travel into a button with separate press and release thresholds."""
    return value > 8192 if held else value >= 16384


type Button = Key | MouseButton | GamepadButton
type Binding = Button | tuple[Button, ...]
type _ButtonID = int | MouseButton | GamepadButton


class Keyboard:
    def __init__(self) -> None:
        self._held: set[_ButtonID] = set()
        # The keys already held at each press distinguish a new action from
        # pressing its second binding (e.g. Up while W is still down).
        self._presses: list[tuple[_ButtonID, frozenset[_ButtonID]]] = []
        self._draw_presses: list[tuple[_ButtonID, frozenset[_ButtonID]]] = []
        self._releases: list[tuple[_ButtonID, frozenset[_ButtonID]]] = []
        self._draw_releases: list[tuple[_ButtonID, frozenset[_ButtonID]]] = []
        self._reading_draw = False
        self._focused = True

    @property
    def focused(self) -> bool:
        """Whether the game window currently receives player input."""
        return self._focused

    def held(self, *keys: Button) -> bool:
        """True while any of the given keys is held in the window."""
        return any(key in self._held for key in keys)

    def pressed(self, *keys: Button) -> bool:
        """True this update if the group changed from no keys held to any key held."""
        edges = self._draw_presses if self._reading_draw else self._presses
        return any(key in keys and previous.isdisjoint(keys) for key, previous in edges)

    def released(self, *keys: Button) -> bool:
        """True once when the last held binding in the group is released, including a quick tap."""
        edges = self._draw_releases if self._reading_draw else self._releases
        return any(key in keys and remaining.isdisjoint(keys) for key, remaining in edges)

    @contextmanager
    def _draw_input(self) -> Iterator[None]:
        self._reading_draw = True
        try:
            yield
        finally:
            self._reading_draw = False
            self._draw_presses.clear()
            self._draw_releases.clear()

    def _handle(self, event: sdl.Event) -> None:
        if event.type == sdl.EVENT_WINDOW_FOCUS_LOST:
            self._clear()
            self._focused = False
        elif event.type == sdl.EVENT_WINDOW_FOCUS_GAINED:
            self._focused = True
        elif event.type == sdl.EVENT_KEY_UP:
            self._release(event.keyboard.scancode)
        elif event.type == sdl.EVENT_KEY_DOWN and self._focused and not event.keyboard.repeat:
            self._press(event.keyboard.scancode)

    def _release(self, button: _ButtonID) -> None:
        if button in self._held:
            self._held.remove(button)
            edge = (button, frozenset(self._held))
            self._releases.append(edge)
            self._draw_releases.append(edge)

    def _press(self, button: _ButtonID) -> None:
        if self._focused and button not in self._held:
            edge = (button, frozenset(self._held))
            self._presses.append(edge)
            self._draw_presses.append(edge)
            self._held.add(button)

    def _finish_frame(self) -> None:
        self._presses.clear()
        self._draw_presses.clear()
        self._releases.clear()
        self._draw_releases.clear()

    def _clear(self) -> None:
        self._held.clear()
        self._finish_frame()
        self._focused = True


class StickSource(Enum):
    LEFT = "left"
    RIGHT = "right"


@dataclass(frozen=True, slots=True, kw_only=True)
class AxisBinding:
    """Four digital directions plus an optional analog stick. Defaults to WASD and the left stick."""
    left: Binding = Key.A
    right: Binding = Key.D
    down: Binding = Key.S
    up: Binding = Key.W
    stick: StickSource | None = StickSource.LEFT


def _buttons(binding: Binding) -> tuple[Button, ...]:
    return binding if isinstance(binding, tuple) else (binding,)


class ActionMap[ActionT: Enum]:
    """Read game-defined button actions and axes from a single live input device set."""

    def __init__(self, bindings: Mapping[ActionT, Binding] | None = None, *, controls: Controls | None = None,
                 axes: Mapping[ActionT, AxisBinding] | None = None) -> None:
        self._bindings = {action: _buttons(keys) for action, keys in (bindings or {}).items()}
        self._axes = dict(axes or {})
        self.controls = controls or Controls()
        self.keyboard = self.controls
        self._active: Callable[[], bool] | None = None

    @property
    def bindings(self) -> Mapping[ActionT, tuple[Button, ...]]:
        return MappingProxyType(self._bindings)

    @property
    def axes(self) -> Mapping[ActionT, AxisBinding]:
        return MappingProxyType(self._axes)

    def _reader(self) -> Keyboard | None:
        if self._active is None:
            return self.controls
        return self.controls._routed if self._active() else None

    def rebind(self, action: ActionT, binding: Binding) -> None:
        self._bindings[action] = _buttons(binding)

    def binding_label(self, action: ActionT) -> str:
        """First binding on the active device, falling back to the first configured binding."""
        keys = self._bindings[action]
        if not keys:
            return "Unbound"
        key = next((k for k in keys if _device(k) is self.controls.active_device), keys[0])
        name = key.name.title().replace("_", " ")
        if isinstance(key, GamepadButton):
            return "Gamepad " + name
        if isinstance(key, MouseButton):
            return name + " Mouse"
        return name

    def rebind_axis(self, action: ActionT, binding: AxisBinding) -> None:
        self._axes[action] = binding

    def axis(self, action: ActionT) -> Stick:
        binding = self._axes[action]
        reader = self._reader()
        if reader is None:
            return Stick()
        held = reader.held
        x = int(held(*_buttons(binding.right))) - int(held(*_buttons(binding.left)))
        y = int(held(*_buttons(binding.up))) - int(held(*_buttons(binding.down)))
        if x or y:
            length = hypot(x, y)
            return Stick(x / length, y / length)
        if binding.stick is StickSource.LEFT:
            return self.controls.left_stick
        if binding.stick is StickSource.RIGHT:
            return self.controls.right_stick
        return Stick()

    def held(self, action: ActionT) -> bool:
        reader = self._reader()
        return reader is not None and reader.held(*self._bindings[action])

    def pressed(self, action: ActionT) -> bool:
        reader = self._reader()
        return reader is not None and reader.pressed(*self._bindings[action])


class InputContexts[ContextT: Enum]:
    """Route actions from one Controls instance to one project-defined context at a time."""

    def __init__(self, controls: Controls, initial: ContextT) -> None:
        if controls._routed is not None:
            raise ValueError("These controls already have input contexts")
        self.controls = controls
        self._current = initial
        controls._routed = Keyboard()

    @property
    def current(self) -> ContextT:
        return self._current

    def switch(self, context: ContextT) -> None:
        if self._current != context:
            self._current = context
            assert self.controls._routed is not None
            self.controls._routed._clear()

    def actions[ActionT: Enum](self, context: ContextT, bindings: Mapping[ActionT, Binding], *,
                               axes: Mapping[ActionT, AxisBinding] | None = None) -> ActionMap[ActionT]:
        actions = ActionMap(bindings, controls=self.controls, axes=axes)
        actions._active = lambda: self._current == context
        return actions


class Stick(NamedTuple):
    """Normalized deflection. Positive X is right and positive Y is up."""

    x: float = 0
    y: float = 0


def _stick(raw_x: int, raw_y: int) -> Stick:
    x = raw_x / (32768 if raw_x < 0 else 32767)
    y = -raw_y / (32768 if raw_y < 0 else 32767)
    length = hypot(x, y)
    dead_zone = 0.18
    if length <= dead_zone:
        return Stick()
    magnitude = (min(length, 1.0) - dead_zone) / (1 - dead_zone)
    return Stick(x * magnitude / length, y * magnitude / length)


class GamepadState(Keyboard):
    """Buttons and sticks from a single connected SDL gamepad."""

    def __init__(self, family: GamepadFamily = GamepadFamily.GENERIC,
                 button_labels: Mapping[GamepadButton, str] | None = None) -> None:
        super().__init__()
        self.family = family
        self.name = "Controller"
        self.identity: str | None = None
        self.prompt_family: GamepadFamily | None = None
        self.xbox_colored = True
        self.button_labels: Mapping[GamepadButton, str] = MappingProxyType(dict(button_labels or {}))
        self._blocked_triggers: set[GamepadButton] = set()
        self._left_neutral = self._right_neutral = False
        self._reset_sticks()

    def _clear(self) -> None:
        super()._clear()
        self._reset_sticks()

    def _reset_sticks(self) -> None:
        self.left_stick = self.right_stick = Stick()
        self._previous_sticks=(Stick(),Stick())
        self._motion_sticks = [Stick(), Stick()]

    def _finish_frame(self) -> None:
        super()._finish_frame()
        self._previous_sticks=(self.left_stick,self.right_stick)

    def _require_neutral(self) -> None:
        self._left_neutral = self._right_neutral = False
        self._reset_sticks()

    def _sample(self, left: Stick, right: Stick) -> float:
        if not self._left_neutral:
            self._left_neutral = left == Stick()
            left = Stick()
        if not self._right_neutral:
            self._right_neutral = right == Stick()
            right = Stick()
        self.left_stick, self.right_stick = left, right
        strength = 0.
        # Tiny changes may move the current player's actor, but should never claim shared input.
        for index, stick in enumerate((left, right)):
            previous = self._motion_sticks[index]
            if hypot(stick.x, stick.y) < .2:
                self._motion_sticks[index] = stick
            elif (change := hypot(stick.x - previous.x, stick.y - previous.y)) >= .1:
                self._motion_sticks[index] = stick
                strength = max(strength, change)
        return strength


class _SharedPad(Enum):
    DEFAULT = "shared"


class Controls(Keyboard):
    """Keyboard, mouse, and individual SDL pads with a default active pad."""

    def __init__(self, *, mouse_look: bool = False, controller_settings: ControllerSettings | None = None) -> None:
        super().__init__()
        from .mechanic_bindings import DEFAULT_BINDINGS
        self.mechanic_bindings: MechanicBindings = DEFAULT_BINDINGS
        self.controller_settings = controller_settings or ControllerSettings.from_studio()
        self._routed: Keyboard | None = None
        self._pointer_aim = False
        self._prompt_device: InputDevice | None = None
        self.active_device = InputDevice.KEYBOARD
        self.pointer: PointerPosition | None = None
        self.pointer_press: PointerPosition | None = None
        self.viewport = Viewport()
        self.mouse_look = mouse_look
        self.gamepad_connected = False
        self.mouse_captured = False
        self.mouse_delta_x = self.mouse_delta_y = 0.0
        self.left_stick = Stick()
        self.right_stick = Stick()
        self._device_sticks = (Stick(), Stick())
        self._previous_sticks=(Stick(),Stick())
        self._gamepads: dict[int, GamepadState] = {}
        self._shared_gamepad: int | None = None
        self.separate_players = False
        self.gamepads: Mapping[int, GamepadState] = MappingProxyType(self._gamepads)

    def action_buttons(self, action: str) -> tuple[Button, ...]:
        return self.mechanic_bindings.buttons(action)

    def _digital_action(self, state: str, action: str, pad: GamepadState | _SharedPad | None) -> bool:
        buttons = self.action_buttons(action)
        if pad is _SharedPad.DEFAULT:
            return bool(getattr(self, state)(*buttons))
        local = tuple(button for button in buttons if not isinstance(button, GamepadButton))
        mapped = tuple(button for button in buttons if isinstance(button, GamepadButton))
        return bool(getattr(self, state)(*local) or (pad is not None and getattr(pad, state)(*mapped)))

    def _axis_strength(self,action:str,pad:GamepadState | _SharedPad | None,previous:bool=False)->float:
        binding=self.mechanic_bindings.axes.get(action)
        if not binding or pad is None or not self.focused:return 0.
        source,direction,deadzone=binding
        device=self if pad is _SharedPad.DEFAULT else pad
        sticks=device._previous_sticks if previous else (device.left_stick,device.right_stick)
        stick=sticks[0 if source.startswith("left") else 1]
        value=(stick.x if source.endswith("X") else stick.y)*direction
        return min(1.,max(0.,(value-deadzone)/(1-deadzone)))

    def action_strength(self,action:str,*,pad:GamepadState | _SharedPad | None=_SharedPad.DEFAULT)->float:
        """Return the mapped action's current analog strength from zero to one."""
        return 1. if self._digital_action("held",action,pad) else self._axis_strength(action,pad)

    def _action_state(self,state:str,action:str,pad:GamepadState | _SharedPad | None)->bool:
        digital=self._digital_action(state,action,pad)
        if action not in self.mechanic_bindings.axes:return digital
        axis=self._axis_strength(action,pad)>0
        old_axis=self._axis_strength(action,pad,True)>0
        if state=="held":return digital or axis
        held=self._digital_action("held",action,pad)
        if state=="pressed":return (digital and not old_axis) or (axis and not old_axis and not held)
        return (digital and not axis) or (old_axis and not axis and not held)

    def action_held(self, action: str, *, pad: GamepadState | _SharedPad | None = _SharedPad.DEFAULT) -> bool:
        return self._action_state("held", action, pad)

    def action_pressed(self, action: str, *, pad: GamepadState | _SharedPad | None = _SharedPad.DEFAULT) -> bool:
        return self._action_state("pressed", action, pad)

    def action_released(self, action: str, *, pad: GamepadState | _SharedPad | None = _SharedPad.DEFAULT) -> bool:
        return self._action_state("released", action, pad)

    def action_label(self, action: str, device: InputDevice | None = None) -> str:
        from .control_prompts import gamepad_button_label
        from .mechanic_bindings import button_label
        device = device or self.prompt_device
        for button in self.action_buttons(action):
            if device is InputDevice.GAMEPAD and isinstance(button, GamepadButton):
                return gamepad_button_label(button, self.prompt_gamepad)
            if device is not InputDevice.GAMEPAD and isinstance(button, Key):
                return button_label(button)
        axis = self.mechanic_bindings.axes.get(action)
        if device is InputDevice.GAMEPAD and axis:
            source, direction, _ = axis
            stick = "Left" if source.startswith("left") else "Right"
            return f"{stick} stick {source[-1]}{'+' if direction > 0 else '-'}"
        if device is not InputDevice.GAMEPAD:
            mouse = next((b for b in self.action_buttons(action) if isinstance(b, MouseButton)), None)
            if mouse is not None:
                return button_label(mouse)
        return "Unbound"

    @property
    def active_device(self) -> InputDevice:
        return self._active_device

    @active_device.setter
    def active_device(self, device: InputDevice) -> None:
        self._active_device = device
        if device is not InputDevice.KEYBOARD:
            self._pointer_aim = device is InputDevice.MOUSE

    @property
    def aiming_with_pointer(self) -> bool:
        return self._pointer_aim and not self.mouse_captured

    @property
    def active_gamepad(self) -> GamepadState | None:
        """The pad supplying input to games that use a single shared controller."""
        return self._gamepads.get(self._shared_gamepad) if self._shared_gamepad is not None else None

    @property
    def prompt_device(self) -> InputDevice:
        """Detected pad until deliberate keyboard or mouse input selects key prompts."""
        if self.gamepad_connected and self._prompt_device in (None, InputDevice.GAMEPAD):
            return InputDevice.GAMEPAD
        return InputDevice.KEYBOARD

    @property
    def prompt_gamepad(self) -> GamepadState | None:
        if self.prompt_device is InputDevice.GAMEPAD:
            return self.active_gamepad or next(iter(self._gamepads.values()), None)
        return None

    def _press(self, button: _ButtonID) -> None:
        if self._focused and button not in self._held:
            self.active_device = _device(button)
            self._prompt_device = self.active_device
            if self._routed is not None:
                self._routed._press(button)
        super()._press(button)

    def _release(self, button: _ButtonID) -> None:
        super()._release(button)
        if self._routed is not None:
            self._routed._release(button)

    @contextmanager
    def _draw_input(self) -> Iterator[None]:
        with super()._draw_input(), ExitStack() as inputs:
            if self._routed is not None:
                inputs.enter_context(self._routed._draw_input())
            for pad in self._gamepads.values():
                inputs.enter_context(pad._draw_input())
            yield

    def _set_sticks(self, left: Stick, right: Stick) -> None:
        # A stationary stick may jitter while the player is using the mouse.
        prior_left, prior_right = self._device_sticks
        if left == Stick() and right == Stick():
            self._device_sticks = (left, right)
        elif max(hypot(left.x-prior_left.x, left.y-prior_left.y),
                 hypot(right.x-prior_right.x, right.y-prior_right.y)) >= 0.08:
            self._device_sticks = (left, right)
            self.active_device = InputDevice.GAMEPAD
            self._prompt_device = InputDevice.GAMEPAD
        self.left_stick, self.right_stick = left, right

    def _clear(self) -> None:
        super()._clear()
        if self._routed is not None:
            self._routed._clear()
        for pad in self._gamepads.values():
            pad._clear()
        self.mouse_delta_x = self.mouse_delta_y = 0.0
        self.active_device = InputDevice.KEYBOARD
        self.pointer = None
        self._pointer_aim = False
        self._set_sticks(Stick(), Stick())

    def _finish_frame(self) -> None:
        super()._finish_frame()
        self.pointer_press = None
        self._previous_sticks=(self.left_stick,self.right_stick)
        if self._routed is not None:
            self._routed._finish_frame()
        for pad in self._gamepads.values():
            pad._finish_frame()
        self.mouse_delta_x = self.mouse_delta_y = 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class InputFrame:
    """Device snapshot for a simulation tick. Held button transitions generate press edges."""

    held: frozenset[Button] = frozenset()
    mouse_delta_x: float = 0
    mouse_delta_y: float = 0
    left_stick: Stick = Stick()
    right_stick: Stick = Stick()

    pointer: PointerPosition | None = None
    pointer_press: PointerPosition | None = None
    viewport: Viewport | None = None
    active_device: InputDevice | None = None
    focused: bool | None = None
    mouse_captured: bool | None = None

    pointer_aim: bool | None = None
    presses: tuple[tuple[Button, frozenset[Button]], ...] | None = None
    releases: tuple[tuple[Button, frozenset[Button]], ...] | None = None
    gamepad_connected: bool | None = None

    @classmethod
    def capture(cls, controls: Controls) -> InputFrame:
        """Record the typed device state at a simulation tick."""
        def button(raw: _ButtonID) -> Button | None:
            if isinstance(raw, (MouseButton, GamepadButton)):
                return raw
            return Key(raw) if raw in Key._value2member_map_ else None

        held = frozenset(key for raw in controls._held if (key := button(raw)) is not None)
        edges = tuple((key, frozenset(b for raw in before if (b := button(raw)) is not None))
                      for raw_key, before in controls._presses if (key := button(raw_key)) is not None)
        releases = tuple((key, frozenset(b for raw in after if (b := button(raw)) is not None))
                         for raw_key, after in controls._releases if (key := button(raw_key)) is not None)
        return cls(held=held, presses=edges, releases=releases, gamepad_connected=controls.gamepad_connected,
                   mouse_delta_x=controls.mouse_delta_x, mouse_delta_y=controls.mouse_delta_y,
                   left_stick=controls.left_stick, right_stick=controls.right_stick,
                   pointer=controls.pointer, pointer_press=controls.pointer_press, viewport=controls.viewport, active_device=controls.active_device,
                   pointer_aim=controls._pointer_aim, focused=controls.focused, mouse_captured=controls.mouse_captured)

    def apply(self, controls: Keyboard) -> None:
        if isinstance(controls, Controls) and self.gamepad_connected is not None:
            controls.gamepad_connected = self.gamepad_connected
        if isinstance(controls, Controls) and self.viewport is not None:
            controls.viewport = self.viewport
        if self.focused is not None:
            if not self.focused:
                controls._clear()
                if isinstance(controls, Controls):
                    controls.mouse_captured = False
            controls._focused = self.focused
        if not controls.focused:
            return
        routed = controls._routed if isinstance(controls, Controls) else None
        # Recorded taps can begin and end between two ticks. Their ordered
        # snapshots also tell us which buttons survived a context switch.
        blocked = controls._held - routed._held if routed is not None else set()
        for released in controls._held - self.held:
            controls._release(released)
        for button in sorted(self.held, key=lambda b: (_device(b).value, b.value)):
            controls._press(button)
        if self.releases is not None:
            controls._releases[:] = self.releases
            controls._draw_releases[:] = self.releases
            if routed is not None:
                routed._releases[:] = [(button, remaining - blocked) for button, remaining in self.releases
                                       if button not in blocked]
                routed._draw_releases[:] = routed._releases
        if self.presses is not None:
            controls._presses[:] = self.presses
            controls._draw_presses[:] = self.presses
            if routed is not None:
                routed._presses.clear()
                for key, previous in self.presses:
                    blocked.intersection_update(previous)
                    blocked.discard(key)
                    routed._presses.append((key, previous - blocked))
                routed._draw_presses[:] = routed._presses
                routed._held.clear()
                routed._held.update(key for key in self.held if key not in blocked)
        if isinstance(controls, Controls):
            controls.mouse_delta_x = self.mouse_delta_x
            controls.mouse_delta_y = self.mouse_delta_y
            controls._set_sticks(self.left_stick, self.right_stick)
            if self.mouse_delta_x or self.mouse_delta_y or (self.pointer is not None and self.pointer != controls.pointer):
                controls.active_device = InputDevice.MOUSE
            controls.pointer = self.pointer
            controls.pointer_press = self.pointer_press
            if self.mouse_captured is not None:
                controls.mouse_captured = self.mouse_captured
            if self.active_device is not None:
                controls.active_device = self.active_device
                controls._prompt_device = self.active_device
            if self.pointer_aim is not None:
                controls._pointer_aim = self.pointer_aim


def _describe_gamepad(api: sdl.SDL, pad: h.Gamepad, state: GamepadState, settings: ControllerSettings) -> None:
    model = api.SDL_GetGamepadType(pad)
    state.family = _GAMEPAD_FAMILIES.get(model, GamepadFamily.GENERIC)
    state.prompt_family = None if settings.layout == "auto" else GamepadFamily(settings.layout)
    state.xbox_colored = settings.xbox_style == "colored"
    labels = dict(_GAMEPAD_MENU_LABELS.get(model, {}))
    for button in _FACE_BUTTONS:
        label = _BUTTON_LABELS.get(api.SDL_GetGamepadButtonLabel(pad, button.value))
        if label:
            labels[button] = label
    state.button_labels = MappingProxyType(labels)

    name = api.SDL_GetGamepadName(pad)
    state.name = name.decode("utf-8", errors="replace") if isinstance(name, bytes) and name else "Controller"
    serial = api.SDL_GetGamepadSerial(pad)
    path = api.SDL_GetGamepadPath(pad)
    if isinstance(serial, bytes) and serial:
        vendor, product = api.SDL_GetGamepadVendor(pad), api.SDL_GetGamepadProduct(pad)
        key = f"serial:{vendor:04x}:{product:04x}:".encode("ascii") + serial.lower()
    elif isinstance(path, bytes) and path:
        key = b"path:" + path.lower()
    else:
        state.identity = None
        return
    state.identity = blake2s(key, digest_size=16).hexdigest()


class _InputDevices:
    """Own native devices and route the pad most recently used to shared controls."""

    def __init__(self, api: sdl.SDL, window: h.Window, controls: Controls) -> None:
        self.api = api
        self.window = window
        self.controls = controls
        self.pads: dict[int, h.Gamepad] = {}
        self._button_activity = False
        controls._focused = bool(api.SDL_GetWindowFlags(window) & sdl.WINDOW_INPUT_FOCUS)
        count = c.c_int()
        ids = api.SDL_GetGamepads(count)
        if isinstance(ids, c._Pointer) and ids:
            try:
                for index in range(count.value):
                    self._add_pad(ids[index])
            finally:
                api.SDL_free(c.cast(ids, c.c_void_p))

    def _add_pad(self, device_id: int) -> None:
        if device_id in self.pads:
            return
        pad = self.api.SDL_OpenGamepad(device_id)
        if not pad:
            return
        self.pads[device_id] = pad
        state = GamepadState()
        _describe_gamepad(self.api, pad, state, self.controls.controller_settings)
        self.controls._gamepads[device_id] = state
        self._reset_triggers(device_id)
        if not self.controls.gamepad_connected:
            self.controls.gamepad_connected = True
            self.controls._prompt_device = InputDevice.GAMEPAD
            self._select_pad(device_id)

    def _capture(self, enabled: bool) -> None:
        controls = self.controls
        if enabled != controls.mouse_captured:
            self.api.SDL_SetWindowRelativeMouseMode(self.window, enabled)
            controls.mouse_captured = enabled
            controls.mouse_delta_x = controls.mouse_delta_y = 0.0

    def _reset_pad(self) -> None:
        controls = self.controls
        controls._set_sticks(Stick(), Stick())
        for state in (controls, controls._routed):
            if state is not None:
                state._held.difference_update(GamepadButton)
                for edges in (state._presses, state._draw_presses, state._releases, state._draw_releases):
                    edges[:] = [edge for edge in edges if not isinstance(edge[0], GamepadButton)]

    def _select_pad(self, device_id: int | None) -> None:
        if self.controls.separate_players:
            pads = tuple(self.pads)
            device_id = pads[0] if len(pads) > 1 else None
        if device_id != self.controls._shared_gamepad:
            self._reset_pad()
            self.controls._shared_gamepad = device_id

    def _button(self, device_id: int, button: GamepadButton, down: bool) -> None:
        controls = self.controls
        state = controls._gamepads[device_id]
        if state.held(button) == down:
            return
        if down:
            self._select_pad(device_id)
            self._button_activity = True
            state._press(button)
            if device_id == controls._shared_gamepad:
                controls._press(button)
        else:
            state._release(button)
            if device_id == controls._shared_gamepad:
                controls._release(button)

    def _reset_triggers(self, device_id: int) -> None:
        # A trigger held through connection, remapping or refocus needs a fresh squeeze.
        state = self.controls._gamepads[device_id]
        state._blocked_triggers.clear()
        for axis, button in _TRIGGER_BUTTONS.items():
            self._button(device_id, button, False)
            if trigger_pressed(self.api.SDL_GetGamepadAxis(self.pads[device_id], axis), held=True):
                state._blocked_triggers.add(button)

    def _trigger(self, device_id: int, button: GamepadButton, value: int) -> None:
        state = self.controls._gamepads[device_id]
        if button in state._blocked_triggers:
            if not trigger_pressed(value, held=True):
                state._blocked_triggers.remove(button)
            return
        self._button(device_id, button, trigger_pressed(value, state.held(button)))

    def handle(self, event: sdl.Event) -> None:
        controls = self.controls
        kind = event.type
        if kind == sdl.EVENT_GAMEPAD_ADDED:
            self._add_pad(event.gamepad.which)
        elif kind == sdl.EVENT_GAMEPAD_REMOVED:
            device_id = event.gamepad.which
            if device_id in self.pads:
                self.api.SDL_CloseGamepad(self.pads.pop(device_id))
                controls._gamepads.pop(device_id)._clear()
                if device_id == controls._shared_gamepad:
                    self._select_pad(None)
                    self._button_activity = False
                    if controls.active_device is InputDevice.GAMEPAD:
                        controls.active_device = InputDevice.KEYBOARD
                controls.gamepad_connected = bool(self.pads)
        elif kind == sdl.EVENT_GAMEPAD_REMAPPED:
            device_id = event.gamepad.which
            if device_id in self.pads:
                _describe_gamepad(self.api, self.pads[device_id], controls._gamepads[device_id],
                                  controls.controller_settings)
                self._reset_triggers(device_id)
        elif kind == sdl.EVENT_WINDOW_FOCUS_GAINED:
            for device_id in self.pads:
                self._reset_triggers(device_id)
        elif kind == sdl.EVENT_WINDOW_FOCUS_LOST:
            self._capture(False)
            self._reset_pad()
            for state in controls._gamepads.values():
                state._require_neutral()
            self._button_activity = False
        elif kind == sdl.EVENT_KEY_DOWN and event.keyboard.scancode == Key.ESCAPE:
            self._capture(False)
        elif kind == sdl.EVENT_WINDOW_MOUSE_LEAVE:
            controls.pointer = None
        elif kind in (sdl.EVENT_MOUSE_BUTTON_DOWN, sdl.EVENT_MOUSE_BUTTON_UP):
            if controls.focused and not controls.mouse_captured:
                controls.pointer = PointerPosition(x=event.mouse_button.x, y=event.mouse_button.y)
            try:
                mouse = MouseButton(event.mouse_button.button)
            except ValueError:
                return
            if kind == sdl.EVENT_MOUSE_BUTTON_UP:
                controls._release(mouse)
            elif controls._focused:
                if mouse is MouseButton.LEFT and not controls.held(mouse):
                    controls.pointer_press = controls.pointer
                controls._press(mouse)
                if controls.mouse_look and mouse == MouseButton.LEFT:
                    self._capture(True)
        elif kind == sdl.EVENT_MOUSE_MOTION and controls.focused:
            moved = bool(event.motion.xrel or event.motion.yrel)
            if controls.mouse_captured:
                controls.mouse_delta_x += event.motion.xrel
                controls.mouse_delta_y += event.motion.yrel
            else:
                point = PointerPosition(x=event.motion.x, y=event.motion.y)
                moved = moved or point != controls.pointer
                controls.pointer = point
            if moved:
                controls.active_device = InputDevice.MOUSE
        elif kind == sdl.EVENT_GAMEPAD_AXIS_MOTION:
            motion = event.gamepad_axis
            trigger = _TRIGGER_BUTTONS.get(motion.axis)
            if trigger is not None and controls.focused and motion.which in self.pads:
                self._trigger(motion.which, trigger, motion.value)
        elif kind in (sdl.EVENT_GAMEPAD_BUTTON_DOWN, sdl.EVENT_GAMEPAD_BUTTON_UP):
            device_id = event.gamepad.which
            pad_state = controls._gamepads.get(device_id)
            if pad_state is None or not controls.focused:
                return
            try:
                button = GamepadButton(event.gamepad_button.button)
            except ValueError:
                return
            self._button(device_id, button, kind == sdl.EVENT_GAMEPAD_BUTTON_DOWN)

    def sample(self) -> None:
        if not self.controls.mouse_look:
            self._capture(False)
        if not self.pads or not self.controls._focused:
            return
        controls = self.controls
        axis = self.api.SDL_GetGamepadAxis
        candidate = controls._shared_gamepad
        best = 0.
        for device_id, pad in self.pads.items():
            for trigger_axis, button in _TRIGGER_BUTTONS.items():
                self._trigger(device_id, button, axis(pad, trigger_axis))
            left = _stick(axis(pad, _Axis.LEFT_X), axis(pad, _Axis.LEFT_Y))
            right = _stick(axis(pad, _Axis.RIGHT_X), axis(pad, _Axis.RIGHT_Y))
            strength = controls._gamepads[device_id]._sample(left, right)
            if strength and (strength > best or strength == best and device_id == controls._shared_gamepad):
                candidate, best = device_id, strength
        if not self._button_activity:
            self._select_pad(candidate)
        self._button_activity = False
        if owner := controls.active_gamepad:
            controls._set_sticks(owner.left_stick, owner.right_stick)

    def close(self) -> None:
        try:
            self._capture(False)
        finally:
            for pad in self.pads.values():
                self.api.SDL_CloseGamepad(pad)
            self.pads.clear()
            for state in self.controls._gamepads.values():
                state._clear()
            self.controls._gamepads.clear()
            self.controls.gamepad_connected = False
            self.controls._prompt_device = None
            self._select_pad(None)
