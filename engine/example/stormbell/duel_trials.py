"""Three inscriptions preserve the techniques of the shrine's former keepers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from engine.geometry import Position

if TYPE_CHECKING:
    from .duel import Fighter


@dataclass(frozen=True, slots=True)
class Votive:
    title: str
    location: Position
    inscription: str
    actor_index: int
    goals: tuple[tuple[str, str, int], ...]
    pattern: tuple[str, ...]


VOTIVES = (
    Votive(
        "The returning reed",
        Position(x=6.89, z=7.4),
        "A pilgrim tied one red cord here for every voice the storm took.",
        0,
        (
            ("finish", "Three-cut chains", 1),
            ("deflect", "Parries", 3),
            ("heavy", "Heavy strikes", 2),
            ("riposte", "Ripostes", 2),
        ),
        ("Attack1", "Attack2", "Attack1", "Attack3"),
    ),
    Votive(
        "Beyond the spear",
        Position(x=-6.89, z=35.6),
        "Two bells guarded the crossing. Hear the spear between sword strokes.",
        2,
        (
            ("evade", "Evades", 3),
            ("punish", "Recovery counters", 3),
            ("finish", "Third cuts", 1),
            ("riposte", "Ripostes", 1),
        ),
        ("Attack2", "Attack3", "Attack1", "Attack3"),
    ),
    Votive(
        "The hollow thunder",
        Position(x=-6.15, z=96.1),
        "The guardian heard the last bell alone. Give the mountain its voice.",
        3,
        (
            ("clear", "Circles escaped", 3),
            ("overhead", "Overhead parries", 2),
            ("heavy", "Heavy strikes", 2),
            ("riposte", "Ripostes", 2),
        ),
        ("AttackStorm", "Attack3", "Attack2", "Attack3", "AttackStorm", "Attack1"),
    ),
)


@dataclass(slots=True)
class Trial:
    votive: Votive
    original_player: Fighter
    original_opponent: Fighter
    successes: dict[str, int] = field(default_factory=dict)
    assessment: bool = False

    @property
    def title(self) -> str:
        return self.votive.title

    @property
    def progress(self) -> str:
        if self.assessment:
            return "Final form   Defeat the keeper's echo"
        for i, (key, label, need) in enumerate(self.votive.goals, 1):
            value = self.successes.get(key, 0)
            if value < need:
                return f"Form {i}/{len(self.votive.goals)}   {label} {value}/{need}"
        return "All forms mastered"

    @property
    def lesson(self) -> str:
        return next(
            (
                key
                for key, _, need in self.votive.goals
                if self.successes.get(key, 0) < need
            ),
            "",
        )

    @property
    def forms_complete(self) -> bool:
        return all(
            self.successes.get(key, 0) >= need for key, _, need in self.votive.goals
        )

    @property
    def hint(self) -> str:
        if self.assessment:
            return "Carry the four forms into a live duel. Interact to leave the training ring."
        for key, _, need in self.votive.goals:
            if self.successes.get(key, 0) < need:
                return {
                    "deflect": "Face the echo. Tap parry as the blade comes through.",
                    "riposte": "Pressure its guard. Strike at close range when its posture breaks.",
                    "evade": "Dodge sideways as the spear enters your space.",
                    "punish": "Step back in and cut while the spear is recovering.",
                    "finish": "Tap light after each impact to land the third cut of the chain.",
                    "heavy": "A heavy cut strains guard. Commit while the echo recovers.",
                    "clear": "Leave the marked circle before the lightning lands.",
                    "overhead": "Watch the high blade. Parry late in the descending cut.",
                }[key]
        return "Red cord earned."

    def credit(self, key: str) -> None:
        if key != self.lesson:
            return
        for name, _, need in self.votive.goals:
            if key == name:
                self.successes[key] = min(need, self.successes.get(key, 0) + 1)
                break
