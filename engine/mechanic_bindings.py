"""Default and project-authored inputs for the Studio mechanics catalog."""
import re

from dataclasses import dataclass
from functools import cache
from typing import Any

from .input import Button, DODGE_BUTTONS, GamepadButton as Pad, Key, MouseButton, SPRINT_BUTTONS


@dataclass(frozen=True, slots=True)
class Action:
    label: str
    buttons: tuple[Button, ...]


ACTIONS = {
    "move.left": Action("Move left", (Key.LEFT, Key.A, Pad.DPAD_LEFT)),
    "move.right": Action("Move right", (Key.RIGHT, Key.D, Pad.DPAD_RIGHT)),
    "move.up": Action("Move up", (Key.UP, Key.W, Pad.DPAD_UP)),
    "move.down": Action("Move down", (Key.DOWN, Key.S, Pad.DPAD_DOWN)),
    "jump": Action("Jump", (Key.SPACE, Key.UP, Key.W, Pad.SOUTH)),
    "sprint": Action("Sprint", SPRINT_BUTTONS),
    "dodge": Action("Dodge", DODGE_BUTTONS),
    "interact": Action("Interact", (Key.E, Pad.WEST)),
    "grab": Action("Grip crate", (Key.G, Pad.RIGHT_SHOULDER)),
    "carry": Action("Carry, drop or catch", (Key.C,)),
    "throw": Action("Throw object", (Key.V,)),
    "board": Action("Board or exit", (Key.Q,)),
    "ledge": Action("Grab ledge", (Key.Q,)),
    "zipline": Action("Ride or release zipline", (Key.Q,)),
    "grapple": Action("Grapple", (Key.Q, Pad.RIGHT_SHOULDER)),
    "storage.modifier": Action("Withdraw modifier", (Key.LEFT_SHIFT, Key.RIGHT_SHIFT, Pad.LEFT_SHOULDER)),
    "combat.melee": Action("Melee attack", (Key.J, Pad.LEFT_SHOULDER)),
    "combat.projectile": Action("Projectile attack", (Key.K, Pad.RIGHT_STICK)),
    "combat.guard": Action("Guard or parry", (Key.L,)),
    "stealth.quiet": Action("Quiet movement", (Key.B,)),
    "player.heal": Action("Heal", (Key.H,)),
    "player.equip": Action("Equip item", (Key.U,)),
    "fire": Action("Fire weapon", (Key.F, MouseButton.LEFT, Pad.RIGHT_SHOULDER)),
    "reload": Action("Reload weapon", (Key.R, Pad.NORTH)),
    "air-bloom": Action("Air Bloom", (Key.X, Pad.EAST)),
    "dialogue.up": Action("Previous dialogue choice", (Key.UP, Key.W, Pad.DPAD_UP)),
    "dialogue.down": Action("Next dialogue choice", (Key.DOWN, Key.S, Pad.DPAD_DOWN)),
    "dialogue.advance": Action("Advance dialogue", (Key.ENTER, Key.E, Key.SPACE, Pad.SOUTH)),
    "dialogue.dismiss": Action("Dismiss dialogue", (Key.ESCAPE, Pad.EAST)),
    "tactics.toggle": Action("Open or close tactics", (Key.TAB, Pad.BACK)),
    "tactics.left": Action("Tactics cursor left", (Key.LEFT, Pad.DPAD_LEFT)),
    "tactics.right": Action("Tactics cursor right", (Key.RIGHT, Pad.DPAD_RIGHT)),
    "tactics.up": Action("Tactics cursor up", (Key.UP, Pad.DPAD_UP)),
    "tactics.down": Action("Tactics cursor down", (Key.DOWN, Pad.DPAD_DOWN)),
    "tactics.undo": Action("Undo tactics move", (Key.BACKSPACE, Pad.EAST)),
    "tactics.strike": Action("Tactics strike", (Key.SPACE, Pad.SOUTH)),
    "tactics.commit": Action("Commit tactics turn", (Key.ENTER, Pad.WEST)),
    "tactics.select": Action("Point at tactics cell", (MouseButton.LEFT,)),
    "coop.join": Action("Player 2 join", (Key.KP_0, Pad.START)),
    "coop.left": Action("Player 2 move left", (Key.KP_4, Pad.DPAD_LEFT)),
    "coop.right": Action("Player 2 move right", (Key.KP_6, Pad.DPAD_RIGHT)),
    "coop.up": Action("Player 2 move up", (Key.KP_8, Pad.DPAD_UP)),
    "coop.down": Action("Player 2 move down", (Key.KP_2, Pad.DPAD_DOWN)),
    "coop.jump": Action("Player 2 jump", (Key.KP_5, Pad.SOUTH)),
    "coop.revive": Action("Player 2 revive", (Key.KP_ENTER, Pad.WEST)),
    "restart": Action("Restart run", (Key.R, Pad.START)),
    "quit": Action("Quit", (Key.ESCAPE,)),
    "pause": Action("Pause", (Key.P, Pad.NORTH)),
    "menu.up": Action("Previous menu item", (Key.UP, Pad.DPAD_UP)),
    "menu.down": Action("Next menu item", (Key.DOWN, Pad.DPAD_DOWN)),
    "menu.confirm": Action("Confirm menu item", (Key.ENTER, Pad.SOUTH)),
    "menu.cancel": Action("Back in menu", (Key.ESCAPE, Pad.WEST)),
}

_HORIZONTAL = ("move.left", "move.right")
_VERTICAL = ("move.up", "move.down")
_ATTACKS = ("combat.melee", "combat.projectile")
_DIALOGUE = ("interact", "dialogue.up", "dialogue.down", "dialogue.advance", "dialogue.dismiss")
_INTERACTION_MECHANICS = (
    "collectible-gate", "key-door", "press-to-interact", "talk", "ordered-switches",
    "timed-switch", "simultaneous-switches",
    "use-inventory-item", "equipment-display", "shop-purchase", "item-trade",
    "feature-hold", "feature-charge", "feature-timing", "feature-resource", "feature-craft",
    "feature-build", "feature-loot", "shop", "barter", "production", "puzzle-switch",
    "puzzle-hinge", "puzzle-rope", "puzzle-bridge", "puzzle-swing", "puzzle-pulley",
    "puzzle-device", "puzzle-emitter", "puzzle-mirror",
)
_MECHANICS = {
    **dict.fromkeys(_INTERACTION_MECHANICS, ("interact",)),
    "top-down-movement": _HORIZONTAL + _VERTICAL,
    "platformer-movement": _HORIZONTAL + ("jump",),
    "sprint": ("sprint",),
    "dodge": ("dodge",),
    "unlock-sprint": ("sprint",),
    "unlock-dodge": ("dodge",),
    "push-pull": ("grab",) + _HORIZONTAL + _VERTICAL,
    "push-pull-feedback": ("grab",) + _HORIZONTAL + _VERTICAL,
    "carry-object": ("carry",),
    "throw-object": ("carry", "throw"),
    "stack-object": ("carry",),
    "slot-object": ("carry",),
    "break-object": ("carry", "throw"),
    "storage": ("interact", "storage.modifier"),
    "conversation": _DIALOGUE,
    "branching-conversation": _DIALOGUE,
    "dialogue-choice": _DIALOGUE,
    "waypoint-route": ("board", "jump") + _HORIZONTAL,
    "vehicle": ("board", "jump") + _HORIZONTAL,
    "elevator": ("board", "jump") + _HORIZONTAL,
    "ladder": _VERTICAL + ("jump", "board"),
    "ledge": ("ledge", "move.up", "jump"),
    "wall-traversal": _HORIZONTAL + ("jump",),
    "zipline": ("zipline", "jump"),
    "grapple": ("grapple",) + _HORIZONTAL + ("jump",),
    "melee": ("combat.melee",),
    "projectile": ("combat.projectile",),
    "cooldown": _ATTACKS,
    "knockback": _ATTACKS,
    "stamina": ("sprint",) + _ATTACKS,
    "guard": ("combat.guard",),
    "timed-parry": ("combat.guard",),
    "guard-break": ("combat.guard",),
    "healing": ("player.heal",),
    "equipment": ("player.equip",),
    "equipment-durability": ("player.equip",),
    "sight": ("stealth.quiet",),
    "hearing": ("stealth.quiet", "sprint") + _ATTACKS,
    "guard-search": ("stealth.quiet",),
    "call-help": ("stealth.quiet",),
    "tactics-board": tuple(action for action in ACTIONS if action.startswith("tactics.") and action != "tactics.select"),
    "local-coop": tuple(action for action in ACTIONS if action.startswith("coop.")) + ("interact",),
    "restart-run": ("restart",),
    "restart-feedback": ("restart",),
}

# Rule sheets have historically used these short names for movement actions.
RULE_INPUT_ALIASES = {direction: f"move.{direction}" for direction in ("left", "right", "up", "down")}


def _defaults(action: str, starter: str) -> tuple[Button, ...]:
    if action == "pause" and starter in ("sideview", "sideview-action"):
        return Key.P, Pad.START
    return ACTIONS[action].buttons


class MechanicBindings:
    def __init__(self, overrides: dict[str, tuple[Button, ...]], starter: str, axes=None):
        self._buttons = {action: overrides.get(action, _defaults(action, starter)) for action in ACTIONS}
        self.axes=dict(axes or {})
        self.project_actions = {name: buttons for name, buttons in overrides.items() if name.startswith("project.")}
        self._buttons.update(self.project_actions)

    def buttons(self, action: str) -> tuple[Button, ...]:
        return self._buttons[action]

    @classmethod
    def read(cls, value: object, starter: str = "") -> "MechanicBindings":
        if value is None:
            return default_bindings(starter)
        if not isinstance(value, dict):
            raise ValueError("Mechanic bindings must be an object")
        overrides: dict[str, tuple[Button, ...]] = {}
        axes={}
        for action, devices in value.items():
            custom = isinstance(action, str) and action.startswith("project.")
            if custom and not re.fullmatch(r"project\.[a-z][a-z0-9-]{0,63}", action):
                raise ValueError("Project action IDs use project. followed by a lowercase name, digits or hyphens")
            if not custom and action not in ACTIONS:
                continue  # Preserve projects authored by newer Studio versions.
            if not isinstance(devices, dict):
                raise ValueError(f"Mechanic binding {action} must be an object")
            defaults = () if custom else _defaults(action, starter)
            if "axis" in devices:
                axis=devices["axis"]
                if not isinstance(axis,dict) or axis.get("source") not in ("leftX","leftY","rightX","rightY"):
                    raise ValueError(f"Choose a valid controller stick axis for {action}")
                direction,deadzone=axis.get("direction",1),axis.get("deadzone",.2)
                if type(direction) is not int or direction not in (-1,1) or type(deadzone) not in (int,float) or not 0<=deadzone<1:
                    raise ValueError(f"Invalid axis direction or deadzone for {action}")
                axes[action]=axis["source"],direction,deadzone
            buttons: list[Button] = []
            for field, button_type in (("keys", Key), ("gamepad", Pad), ("mouse", MouseButton)):
                if field not in devices:
                    buttons.extend(button for button in defaults if isinstance(button, button_type))
                    continue
                ids = devices[field]
                if not isinstance(ids, list) or any(not isinstance(name, str) or name not in button_type.__members__ for name in ids):
                    raise ValueError(f"Mechanic binding {action} has invalid {field} buttons")
                buttons.extend(button_type[name] for name in dict.fromkeys(ids))
            overrides[action] = tuple(buttons)
        return cls(overrides, starter, axes)


@cache
def default_bindings(starter: str = "") -> MechanicBindings:
    return MechanicBindings({}, starter)


DEFAULT_BINDINGS = default_bindings()

_PAD_LABELS = {
    Pad.SOUTH: "South (A / Cross)", Pad.EAST: "East (B / Circle)",
    Pad.WEST: "West (X / Square)", Pad.NORTH: "North (Y / Triangle)",
    Pad.BACK: "Back / Select", Pad.START: "Start / Options",
    Pad.LEFT_STICK: "Left stick click (L3)", Pad.RIGHT_STICK: "Right stick click (R3)",
    Pad.LEFT_SHOULDER: "Left shoulder (LB / L1)", Pad.RIGHT_SHOULDER: "Right shoulder (RB / R1)",
    Pad.LEFT_TRIGGER: "Left trigger (LT / L2)", Pad.RIGHT_TRIGGER: "Right trigger (RT / R2)",
    Pad.GUIDE: "Guide / Home", Pad.TOUCHPAD: "Touchpad click",
    Pad.RIGHT_PADDLE1: "Right paddle 1", Pad.LEFT_PADDLE1: "Left paddle 1",
    Pad.RIGHT_PADDLE2: "Right paddle 2", Pad.LEFT_PADDLE2: "Left paddle 2",
    Pad.MISC1: "Extra button 1 (Share / Capture)", Pad.MISC2: "Extra button 2", Pad.MISC3: "Extra button 3",
    Pad.MISC4: "Extra button 4", Pad.MISC5: "Extra button 5", Pad.MISC6: "Extra button 6",
}
_KEY_LABELS = {Key.ESCAPE: "Esc", Key.LEFT_CTRL: "Left Ctrl", Key.RIGHT_CTRL: "Right Ctrl"}


def button_label(button: Button) -> str:
    if isinstance(button, Pad):
        return _PAD_LABELS.get(button, button.name.replace("DPAD_", "D-pad ").title().replace("D-Pad", "D-pad"))
    if isinstance(button, MouseButton):
        return f"{button.name.title()} mouse"
    if button.name.startswith("KP_"):
        return "Numpad " + button.name[3:].title()
    if button.name.startswith("DIGIT_"):
        return button.name[-1]
    return _KEY_LABELS.get(button, button.name.replace("_", " ").title())


def mechanic_binding_catalog(starter: str) -> dict[str, Any]:
    actions = []
    for identity, action in ACTIONS.items():
        if starter == "platformfighter" and identity not in (*_HORIZONTAL, "jump"):
            continue
        if identity == "tactics.select" or (identity in {"fire", "reload"} and starter != "sideview-action"):
            continue
        if identity == "air-bloom" and starter != "bellhop":
            continue
        buttons = _defaults(identity, starter)
        actions.append({"id": identity, "label": action.label,
                        "keys": [button.name for button in buttons if isinstance(button, Key)],
                        "mouse": [button.name for button in buttons if isinstance(button, MouseButton)],
                        "gamepad": [button.name for button in buttons if isinstance(button, Pad)]})
    available = {action["id"] for action in actions}
    by_mechanic = {mechanic: [action for action in ids if action in available] for mechanic, ids in _MECHANICS.items()}
    return {"actions": actions, "byMechanic": by_mechanic,
            "mouse": [{"id": button.name, "label": button_label(button)} for button in MouseButton],
            "keys": [{"id": key.name, "label": button_label(key)} for key in Key],
            "gamepad": [{"id": button.name, "label": button_label(button)} for button in Pad]}
