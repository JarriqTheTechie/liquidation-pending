"""Standalone platform fighter match rules and device assignment."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import isclose

from .combat2d import CombatEvent, CombatInput, Winner
from .combat_timeline import COMBAT_HZ
from .controller_settings import ControllerSettings
from .input import Button, Controls, GamepadButton as Pad, GamepadState, Key
from .mechanic_bindings import DEFAULT_BINDINGS, MechanicBindings
from .sideview_battle import Battle, MatchSpec

type LocalDevices = Iterable[int] | Mapping[int, GamepadState]


def _identities(devices: LocalDevices) -> dict[int, str | None]:
    if isinstance(devices, Mapping):
        identities = Counter(state.identity for state in devices.values())
        return {device_id: state.identity if identities[state.identity] == 1 else None
                for device_id, state in devices.items()}
    return dict.fromkeys(devices)


def fighter_input(controls: Controls | GamepadState, *, keyboard: bool = True, gamepad: bool = True,
                  grounded: bool = False, bindings: MechanicBindings | None = None) -> CombatInput:
    """Read strike edges and held movement from a player's assigned input."""
    def held(keys: tuple[Key, ...], pad: Pad) -> bool:
        return (keyboard and controls.held(*keys)) or (gamepad and controls.held(pad))

    def pressed(keys: tuple[Key, ...], pad: Pad) -> bool:
        bindings = (*keys,) if keyboard else ()
        return controls.pressed(*bindings, pad) if gamepad else controls.pressed(*bindings)

    movement = bindings or (controls.mechanic_bindings if isinstance(controls, Controls) else DEFAULT_BINDINGS)

    def seat_buttons(action: str) -> tuple[Button, ...]:
        return tuple(button for button in movement.buttons(action) if (gamepad if isinstance(button, Pad) else keyboard))

    left = controls.held(*seat_buttons("move.left"))
    right = controls.held(*seat_buttons("move.right"))
    horizontal = int(right) - int(left) if left or right else controls.left_stick.x if gamepad else 0.
    jump = seat_buttons("jump")
    return CombatInput(
        horizontal=horizontal, jump_pressed=controls.pressed(*jump), jump_held=controls.held(*jump),
        attack=pressed((Key.J,), Pad.WEST), heavy=pressed((Key.K,), Pad.NORTH),
        projectile=pressed((Key.L,), Pad.DPAD_UP if grounded else Pad.DPAD_DOWN), special=pressed((Key.I,), Pad.EAST),
        guard=held((Key.LEFT_SHIFT, Key.RIGHT_SHIFT), Pad.LEFT_SHOULDER),
        evade=not grounded and pressed((Key.Q,), Pad.RIGHT_SHOULDER),
        crouch=grounded and (held((Key.S, Key.DOWN), Pad.DPAD_DOWN) or gamepad and controls.left_stick.y < -.6),
        dash=grounded and pressed((Key.Q,), Pad.RIGHT_SHOULDER),
        throw=grounded and pressed((Key.O,), Pad.LEFT_STICK),
    )


@dataclass(slots=True)
class LocalSeats:
    """Keep connected players in place when a replacement controller joins."""

    first: int | None
    second: int | None
    paused: bool = False
    settings: ControllerSettings | None = None

    @classmethod
    def start(cls, devices: LocalDevices, *, settings: ControllerSettings | None = None) -> LocalSeats | None:
        pads = _identities(devices)
        if settings is None or settings.player1 == settings.player2 == "auto":
            connected = tuple(pads)
            if len(connected) >= 2:
                return cls(connected[0], connected[1])
            return cls(None, connected[0]) if connected else None

        choices = (settings.player1, settings.player2)
        seats: list[int | None] = [None, None]
        claimed: set[int] = set()
        for index, choice in enumerate(choices):
            if choice in ("keyboard", "auto"):
                continue
            device = next((key for key, identity in pads.items() if identity == choice and key not in claimed), None)
            if device is None:
                return None
            seats[index] = device
            claimed.add(device)
        for index, choice in enumerate(choices):
            if choice == "auto":
                seats[index] = next((key for key in pads if key not in claimed), None)
        if seats == [None, None]:
            return None
        return cls(seats[0], seats[1], settings=settings)

    def check(self, devices: LocalDevices, *, confirm: bool = False) -> bool:
        pads = _identities(devices)
        choices = (self.settings.player1, self.settings.player2) if self.settings else ("auto", "auto")
        seats = [self.first, self.second]
        missing = [index for index, device in enumerate(seats) if device is not None and (
            device not in pads or choices[index] != "auto" and pads[device] != choices[index])]
        self.paused |= bool(missing)
        if not self.paused:
            return True
        if not confirm:
            return False
        claimed = {device for index, device in enumerate(seats) if device is not None and index not in missing}
        for index in sorted(missing, key=lambda index: choices[index] == "auto"):
            choice = choices[index]
            device = next((key for key, identity in pads.items()
                           if key not in claimed and (choice == "auto" or identity == choice)), None)
            if device is None:
                return False
            seats[index] = device
            claimed.add(device)
        self.first, self.second = seats
        self.paused = False
        return True

    def inputs(self, controls: Controls, *, grounded: bool = False) -> tuple[CombatInput, CombatInput]:
        def input_for(device: int | None) -> CombatInput:
            if device is None:
                return fighter_input(controls, gamepad=False, grounded=grounded)
            return fighter_input(controls.gamepads[device], keyboard=False, grounded=grounded,
                                 bindings=controls.mechanic_bindings)

        return input_for(self.first), input_for(self.second)


class MatchSession:
    """Advance a duel with authored round rules or a pausable training dummy."""

    def __init__(self, battle: Battle, spec: MatchSpec) -> None:
        self.battle = battle
        self.spec = spec
        self.round_seconds = spec.seconds if spec.mode != "training" and spec.seconds else None
        self.remaining = self.round_seconds
        self.timed_out = False
        self.combo_best = 0
        self.round_number = 1
        self.round_wins = {"player": 0, "rival": 0}
        self.intermission = 0.
        self.result: Winner | None = None
        self.training_paused = False
        self.training_frame = 0

    def toggle_training_pause(self) -> None:
        if self.spec.mode == "training":
            self.training_paused = not self.training_paused
            self.battle.pause_art(self.training_paused)

    def step(self, seconds: float, player: CombatInput, rival: CombatInput | None = None, *,
             frame_advance: bool = False) -> tuple[CombatEvent, ...]:
        if self.result or not seconds and not frame_advance:
            return ()
        if self.intermission:
            self.intermission = max(0., self.intermission - seconds)
            if not self.intermission:
                self.battle.reset_round()
                self.timed_out = False
                self.round_number += 1
                self.remaining = self.round_seconds
            return ()
        combat = self.battle.combat
        if self.spec.mode == "training":
            if self.training_paused and not frame_advance:
                return ()
            if frame_advance:
                seconds = 1 / COMBAT_HZ
            self.training_frame += 1
            jumping = self.spec.dummy == "jump"
            rival = CombatInput(guard=self.spec.dummy in ("guard", "crouch-guard"),
                                crouch=self.spec.dummy == "crouch-guard", jump_held=jumping,
                                jump_pressed=jumping and combat.rival.controller.grounded)
        elif self.spec.mode == "local" and rival is None:
            return ()
        elapsed = min(seconds, self.remaining) if self.remaining is not None else seconds
        events = self.battle.step(elapsed, player, rival_input=rival)
        if self.training_paused:
            self.battle.pause_art(True, advance=combat.advanced)
        self.combo_best = max(self.combo_best, combat.player.combo_hits)
        if self.remaining is not None:
            self.remaining = max(0., self.remaining - combat.advanced)
            if self.remaining <= 1e-9 and not self.battle.result:
                self.remaining = 0.
                self.timed_out = True
                first = combat.player.health / combat.player.spec.health
                second = combat.rival.health / combat.rival.spec.health
                timeout_winner: Winner = ("draw" if isclose(first, second, rel_tol=1e-9)
                                          else "player" if first > second else "rival")
                self.battle.finish(timeout_winner)
        if winner := combat.winner:
            if winner != "draw":
                self.round_wins[winner] += 1
            if (self.spec.mode == "training" or self.spec.rounds_to_win == 1
                    or winner != "draw" and self.round_wins[winner] >= self.spec.rounds_to_win):
                self.result = winner
            else:
                self.intermission = 1.15
        return events
