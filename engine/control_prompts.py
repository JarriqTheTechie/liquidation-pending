"""Screen prompts that follow detected input and the game's action bindings."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from functools import cache
from typing import TYPE_CHECKING

from .assets import TextureData
from .control_glyphs import DIRECTIONS, GLYPHS, LINE_HEIGHT, SCALE, XBOX_FACE_COLORS, glyph_sheet
from .input import Button, Controls, GamepadButton, GamepadFamily, GamepadState, InputDevice, Key, MouseButton, StickSource
from .mesh_builder import AtlasRegion
from .ui import FontAtlas, Label, ScreenLayout, TextAlign, _default_font

if TYPE_CHECKING:
    from .scene import Scene


type KeyboardPrompt = Key | tuple[Key, ...] | str | None


class StickPrompt(Enum):
    LEFT_UP = "Left stick up"
    LEFT_DOWN = "Left stick down"
    LEFT_LEFT = "Left stick left"
    LEFT_RIGHT = "Left stick right"
    RIGHT_UP = "Right stick up"
    RIGHT_DOWN = "Right stick down"
    RIGHT_LEFT = "Right stick left"
    RIGHT_RIGHT = "Right stick right"


class TriggerPrompt(Enum):
    LEFT = "LT"
    RIGHT = "RT"


type GamepadPrompt = GamepadButton | tuple[GamepadButton, ...] | StickSource | StickPrompt | TriggerPrompt | str | None


@dataclass(frozen=True, slots=True)
class ControlPrompt:
    label: str
    keyboard: KeyboardPrompt
    gamepad: GamepadPrompt

    @classmethod
    def from_bindings(cls, label: str, bindings: Iterable[Button]) -> ControlPrompt:
        keys = tuple(bindings)
        keyboard: KeyboardPrompt = next((key for key in keys if isinstance(key, Key)), None)
        if keyboard is None:
            keyboard = next((f"{key.name.title()} mouse" for key in keys if isinstance(key, MouseButton)), None)
        return cls(label, keyboard,
                   next((key for key in keys if isinstance(key, GamepadButton)), None))

    @classmethod
    def action(cls, label: str, controls: Controls, action: str) -> ControlPrompt:
        return cls.from_bindings(label, controls.action_buttons(action))


class _Automatic(Enum):
    DEVICE = "automatic"


_FACE = (GamepadButton.SOUTH, GamepadButton.EAST, GamepadButton.WEST, GamepadButton.NORTH)
_FACE_CAPTIONS = {
    GamepadFamily.XBOX: ("A", "B", "X", "Y"),
    GamepadFamily.PLAYSTATION: ("Cross", "Circle", "Square", "Triangle"),
    GamepadFamily.NINTENDO: ("B", "A", "Y", "X"),
    GamepadFamily.GENERIC: tuple("Face " + direction for direction in DIRECTIONS),
}
_PAD_CAPTIONS = {
    GamepadButton.LEFT_STICK: "L3", GamepadButton.RIGHT_STICK: "R3",
    GamepadButton.START: "Start", GamepadButton.BACK: "Back",
    GamepadButton.LEFT_SHOULDER: "LB", GamepadButton.RIGHT_SHOULDER: "RB",
    GamepadButton.LEFT_TRIGGER: "LT", GamepadButton.RIGHT_TRIGGER: "RT",
    GamepadButton.DPAD_UP: "Up", GamepadButton.DPAD_DOWN: "Down",
    GamepadButton.DPAD_LEFT: "Left", GamepadButton.DPAD_RIGHT: "Right",
    GamepadButton.GUIDE: "Guide", GamepadButton.TOUCHPAD: "Touchpad",
    GamepadButton.LEFT_PADDLE1: "L Paddle 1", GamepadButton.RIGHT_PADDLE1: "R Paddle 1",
    GamepadButton.LEFT_PADDLE2: "L Paddle 2", GamepadButton.RIGHT_PADDLE2: "R Paddle 2",
    GamepadButton.MISC1: "Extra 1", GamepadButton.MISC2: "Extra 2", GamepadButton.MISC3: "Extra 3",
    GamepadButton.MISC4: "Extra 4", GamepadButton.MISC5: "Extra 5", GamepadButton.MISC6: "Extra 6",
}
_PAD_FAMILY_CAPTIONS = {
    GamepadFamily.XBOX: {GamepadButton.GUIDE: "Xbox"},
    GamepadFamily.PLAYSTATION: {
        GamepadButton.START: "Options", GamepadButton.BACK: "Share",
        GamepadButton.LEFT_SHOULDER: "L1", GamepadButton.RIGHT_SHOULDER: "R1",
        GamepadButton.LEFT_TRIGGER: "L2", GamepadButton.RIGHT_TRIGGER: "R2", GamepadButton.GUIDE: "PS",
    },
    GamepadFamily.NINTENDO: {
        GamepadButton.START: "+", GamepadButton.BACK: "-",
        GamepadButton.LEFT_SHOULDER: "L", GamepadButton.RIGHT_SHOULDER: "R",
        GamepadButton.LEFT_TRIGGER: "ZL", GamepadButton.RIGHT_TRIGGER: "ZR", GamepadButton.GUIDE: "Home",
        GamepadButton.LEFT_STICK: "L Stick", GamepadButton.RIGHT_STICK: "R Stick",
    },
    GamepadFamily.GENERIC: {
        GamepadButton.LEFT_SHOULDER: "L Shoulder", GamepadButton.RIGHT_SHOULDER: "R Shoulder",
    },
}
_KEY_CAPTIONS = {
    Key.ESCAPE: "Esc", Key.LEFT_SHIFT: "Shift", Key.RIGHT_SHIFT: "Shift",
    Key.LEFT_CTRL: "Ctrl", Key.RIGHT_CTRL: "Ctrl",
}
_CHARACTERS = {symbol: chr(0xE000 + index) for index, symbol in enumerate(GLYPHS)}
_GLYPHS = frozenset(_CHARACTERS.values())
_GLYPH_ADVANCES = {_CHARACTERS[symbol]: glyph.width for symbol, glyph in GLYPHS.items()}
_BUTTON_PICTURES = {
    GamepadButton.LEFT_STICK: "Left stick click",
    GamepadButton.RIGHT_STICK: "Right stick click",
}
_XBOX_BUTTON_PICTURES = {
    GamepadButton.LEFT_SHOULDER: "LB", GamepadButton.RIGHT_SHOULDER: "RB",
    GamepadButton.START: "Menu", GamepadButton.BACK: "View",
}
_COMMON_PICTURES = {"Options": "Menu"}
_TRIGGER_HINT_BUTTONS = {TriggerPrompt.LEFT: GamepadButton.LEFT_TRIGGER, TriggerPrompt.RIGHT: GamepadButton.RIGHT_TRIGGER}


def _family(gamepad: GamepadState | None) -> GamepadFamily:
    if gamepad is None:
        return GamepadFamily.GENERIC
    return gamepad.prompt_family or gamepad.family


def gamepad_button_label(button: GamepadButton, gamepad: GamepadState | None = None) -> str:
    family = _family(gamepad)
    if gamepad and gamepad.prompt_family is None and button in gamepad.button_labels:
        return gamepad.button_labels[button]
    if button in _FACE:
        return _FACE_CAPTIONS[family][_FACE.index(button)]
    return _PAD_FAMILY_CAPTIONS.get(family, {}).get(button, _PAD_CAPTIONS[button])


def _uses_xbox_style(gamepad: GamepadState | None) -> bool:
    if gamepad is None:
        return False
    family = _family(gamepad)
    if family is GamepadFamily.XBOX:
        return True
    if gamepad.prompt_family is not None or family is not GamepadFamily.GENERIC:
        return False
    return tuple(gamepad.button_labels.get(button) for button in _FACE) == _FACE_CAPTIONS[GamepadFamily.XBOX]


def binding_glyph(binding: Key | GamepadButton | StickSource | StickPrompt | TriggerPrompt | str,
                  gamepad: GamepadState | None = None) -> str:
    """Return an inline glyph or a readable keycap, for use with prompt_font()."""
    if isinstance(binding, TriggerPrompt):
        binding = _TRIGGER_HINT_BUTTONS[binding]
    if isinstance(binding, GamepadButton):
        label = gamepad_button_label(binding, gamepad)
        xbox_style = _uses_xbox_style(gamepad)
        if xbox_style and gamepad and gamepad.xbox_colored and label in XBOX_FACE_COLORS:
            return _CHARACTERS[f"Xbox {label}"]
        symbol = _BUTTON_PICTURES.get(binding, _COMMON_PICTURES.get(label, label))
        if xbox_style:
            symbol = _XBOX_BUTTON_PICTURES.get(binding, symbol)
        return _CHARACTERS.get(symbol, f"[{symbol}]")
    if isinstance(binding, StickSource):
        return _CHARACTERS[binding.value.title() + " stick"]
    if isinstance(binding, StickPrompt):
        return _CHARACTERS[binding.value]
    if isinstance(binding, Key):
        key = _KEY_CAPTIONS.get(binding, binding.name.removeprefix("DIGIT_").title())
        return f"[{key}]"
    return f"[{binding}]"


def _prompt_entries(controls: Controls, prompts: Iterable[ControlPrompt],
                    gamepad: GamepadState | None | _Automatic) -> list[str]:
    use_pad = controls.prompt_device is InputDevice.GAMEPAD if gamepad is _Automatic.DEVICE else gamepad is not None
    pad = controls.prompt_gamepad if gamepad is _Automatic.DEVICE else gamepad
    entries = []
    for prompt in prompts:
        binding = prompt.gamepad if use_pad and prompt.gamepad is not None else prompt.keyboard
        if binding is None:
            continue
        buttons = binding if isinstance(binding, tuple) else (binding,)
        glyphs = "/".join(binding_glyph(button, pad) for button in buttons)
        entries.append((glyphs + " " + prompt.label).rstrip())
    return entries


def prompt_text(controls: Controls, prompts: Iterable[ControlPrompt], *,
                gamepad: GamepadState | None | _Automatic = _Automatic.DEVICE) -> str:
    return "   ".join(_prompt_entries(controls, prompts, gamepad))


def prompt_line_height(text: str) -> int:
    """Logical atlas height for captions with this combination of glyphs."""
    return 8 if _GLYPHS.isdisjoint(text) else LINE_HEIGHT


def prompt_lines(controls: Controls, prompts: Iterable[ControlPrompt], *, max_width_units: float,
                 prefix: str = "", gamepad: GamepadState | None | _Automatic = _Automatic.DEVICE,
                 separator: str = "   ") -> tuple[str, ...]:
    """Wrap complete action prompts at a width measured in logical atlas pixels."""
    lines = []
    line = prefix.rstrip()
    for entry in _prompt_entries(controls, prompts, gamepad):
        proposed = f"{line}{separator}{entry}" if line else entry
        if line and sum(_GLYPH_ADVANCES.get(char, 8) for char in proposed) > max_width_units:
            lines.append(line)
            line = entry
        else:
            line = proposed
    if line:
        lines.append(line)
    return tuple(lines)


class PromptRow:
    """Place a line of controls alongside a scene's existing screen overlays."""

    def __init__(self, scene: Scene, layout: ScreenLayout) -> None:
        self.label = Label("", layout=layout, align=TextAlign.CENTER)
        scene.add(self.label)

    def show(self, controls: Controls, prompts: Iterable[ControlPrompt], *,
             gamepad: GamepadState | None | _Automatic = _Automatic.DEVICE) -> None:
        self.text(prompt_text(controls, prompts, gamepad=gamepad))

    def text(self, text: str) -> None:
        self.label.font = prompt_font() if not _GLYPHS.isdisjoint(text) else None
        self.label.text = text
        self.label.layout.visible = bool(text)


@cache
def prompt_font() -> FontAtlas:
    """Raster atlas using the game's existing text face and original control symbols."""
    base = _default_font()
    source = base.texture
    sheet = glyph_sheet()
    width = max(source.width, sum(glyph.width + 1 for glyph in GLYPHS.values())) * SCALE
    height = LINE_HEIGHT * SCALE
    rgba = bytearray(width * height * 2 * 4)
    baseline_offset = ((LINE_HEIGHT - source.height) // 2) * SCALE
    for y in range(source.height):
        start = y * source.width * 4
        row = b"".join(source.rgba[offset:offset + 4] * SCALE for offset in range(start, start + source.width * 4, 4))
        for repeat in range(SCALE):
            offset = (baseline_offset + y * SCALE + repeat) * width * 4
            rgba[offset:offset + len(row)] = row
    regions = {char: AtlasRegion(region.x * SCALE, 0, region.width * SCALE, height)
               for char, region in base.glyphs.items()}
    left = 0
    for symbol, glyph in GLYPHS.items():
        physical_width = glyph.width * SCALE
        regions[_CHARACTERS[symbol]] = AtlasRegion(left, height, physical_width, height)
        row_length = physical_width * 4
        for y in range(height):
            offset = ((y + height) * width + left) * 4
            start = ((glyph.y * SCALE + y) * sheet.width + glyph.x * SCALE) * 4
            rgba[offset:offset + row_length] = sheet.rgba[start:start + row_length]
        left += physical_width + SCALE
    return FontAtlas(TextureData(width=width, height=height * 2, rgba=bytes(rgba)), regions, scale=SCALE, untinted=_GLYPHS)
