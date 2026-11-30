"""Discrete drawn-pose timelines for authored combat moves."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from typing import Literal


COMBAT_HZ = 64
type Phase = Literal["startup", "active", "recovery"]
type Effect = Literal["spark", "dust", "slash"]
PHASES: tuple[Phase, ...] = ("startup", "active", "recovery")
EFFECTS: tuple[Effect, ...] = ("spark", "dust", "slash")


def _record(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise ValueError(f"{label}: expected an object")
    return value


def _integer(value: object, label: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{label}: expected an integer between {minimum} and {maximum}")
    return value


def _coordinate(value: object, label: str, *, size: bool = False) -> float:
    if not isinstance(value, (float, int)) or isinstance(value, bool) or abs(value) > 8192 or not isfinite(value) or (size and value <= 0):
        raise ValueError(f"{label}: enter a finite {'positive size' if size else 'coordinate'} within 8192 pixels")
    return float(value)


@dataclass(frozen=True, slots=True)
class TimelineBox:
    """Rectangle in fighter-local coordinates. Positive x points forward and y points down."""

    x: float
    y: float
    width: float
    height: float

    @classmethod
    def read(cls, raw: object, label: str) -> TimelineBox:
        row = _record(raw, label)
        if row.keys() != {"x", "y", "width", "height"}:
            raise ValueError(f"{label}: expected x, y, width, and height")
        return cls(_coordinate(row["x"], f"{label}.x"), _coordinate(row["y"], f"{label}.y"),
                   _coordinate(row["width"], f"{label}.width", size=True),
                   _coordinate(row["height"], f"{label}.height", size=True))


def _boxes(raw: object, label: str) -> tuple[TimelineBox, ...]:
    if not isinstance(raw, list) or len(raw) > 12:
        raise ValueError(f"{label}: choose up to 12 boxes")
    return tuple(TimelineBox.read(box, f"{label}[{index}]") for index, box in enumerate(raw))


@dataclass(frozen=True, slots=True)
class TimelineSegment:
    phase: Phase
    start_tick: int
    ticks: int
    pose: int
    hitboxes: tuple[TimelineBox, ...] = ()
    hurtboxes: tuple[TimelineBox, ...] | None = None
    effect: Effect | None = None
    sound: str = ""
    hitstop: int = 0

    @property
    def end_tick(self) -> int:
        return self.start_tick + self.ticks


@dataclass(frozen=True, slots=True)
class CombatTimeline:
    segments: tuple[TimelineSegment, ...]

    def phase_ticks(self, phase: Phase) -> int:
        return sum(segment.ticks for segment in self.segments if segment.phase == phase)

    @property
    def startup(self) -> float:
        return self.phase_ticks("startup") / COMBAT_HZ

    @property
    def active(self) -> float:
        return self.phase_ticks("active") / COMBAT_HZ

    @property
    def recovery(self) -> float:
        return self.phase_ticks("recovery") / COMBAT_HZ

    @property
    def ticks(self) -> int:
        return self.segments[-1].end_tick

    def at_tick(self, tick: int) -> TimelineSegment:
        return next((segment for segment in self.segments if tick < segment.end_tick), self.segments[-1])

    def at_seconds(self, elapsed: float) -> TimelineSegment:
        return self.at_tick(int(max(0., elapsed) * COMBAT_HZ))

    def crossed_seconds(self, before: float, after: float) -> Sequence[TimelineSegment]:
        """Return phases intersecting an elapsed-time span, with an exclusive right endpoint."""
        if after <= before:
            return ()
        start, end = before * COMBAT_HZ, after * COMBAT_HZ
        return tuple(segment for segment in self.segments if segment.start_tick < end and segment.end_tick > start)

    @classmethod
    def read(cls, value: object, identity: str) -> CombatTimeline:
        label = f"{identity}: timeline"
        if not isinstance(value, list) or not 1 <= len(value) <= 256:
            raise ValueError(f"{label}: choose 1 to 256 segments")
        segments: list[TimelineSegment] = []
        tick = previous = 0
        for index, raw in enumerate(value):
            row_label = f"{label}[{index}]"
            row = _record(raw, row_label)
            unknown = row.keys() - {"phase", "ticks", "pose", "hitboxes", "hurtboxes", "effect", "sound", "hitstop"}
            if unknown:
                raise ValueError(f"{row_label}: unknown field {min(unknown)!r}")
            phase = row.get("phase")
            if phase not in PHASES:
                raise ValueError(f"{row_label}: choose startup, active, or recovery")
            order = PHASES.index(phase)
            if order < previous:
                raise ValueError(f"{row_label}: place startup before active and recovery")
            previous = order
            effect = row.get("effect")
            if effect is not None and effect not in EFFECTS:
                raise ValueError(f"{row_label}: choose spark, dust, or slash")
            sound = row.get("sound", "")
            if not isinstance(sound, str):
                raise ValueError(f"{row_label}: choose a WAV sound path")
            segment = TimelineSegment(
                phase=phase, start_tick=tick, ticks=_integer(row.get("ticks"), f"{row_label}.ticks", 1, 512),
                pose=_integer(row.get("pose"), f"{row_label}.pose", 0, 4095),
                hitboxes=_boxes(row.get("hitboxes", []), f"{row_label}.hitboxes"),
                hurtboxes=_boxes(row["hurtboxes"], f"{row_label}.hurtboxes") if "hurtboxes" in row else None,
                effect=effect, sound=sound,
                hitstop=_integer(row.get("hitstop", 0), f"{row_label}.hitstop", 0, 60),
            )
            segments.append(segment)
            tick = segment.end_tick
        if tick > 4096:
            raise ValueError(f"{label}: total duration is limited to 4096 ticks")
        if not any(segment.phase == "active" for segment in segments):
            raise ValueError(f"{label}: include an active segment")
        return cls(tuple(segments))
