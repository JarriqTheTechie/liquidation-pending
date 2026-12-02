"""Perception and memory for room-authored 2D characters."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .world2d import Vec2


@dataclass(frozen=True, slots=True)
class PerceptionSpec:
    sight_range: float
    hearing_range: float
    notice_seconds: float
    search_seconds: float
    help_range: float
    return_to_post: bool


@dataclass(slots=True)
class PerceptionState:
    mode: str = "idle"
    suspicion: float = 0.
    last_known: Vec2 | None = None
    search_left: float = 0.
    sees: bool = False
    hears: bool = False

    def change_mode(self, mode: str, actor: str, emit: Callable[..., None]) -> None:
        if self.mode != mode:
            previous, self.mode = self.mode, mode
            emit("behavior.changed", actor, actor=actor, previous=previous, value=mode)

    def observe(self, spec: PerceptionSpec, seconds: float, actor: str, player: str, position: Vec2,
                *, sees: bool, hears: bool, quiet: bool, thresholds: tuple[float, ...],
                emit: Callable[..., None]) -> bool:
        """Advance the meter and return True once when this observer positively detects the player."""
        if self.sees != sees:
            emit("sight.gained" if sees else "sight.lost", actor, actor=actor, target=player)
        if hears and not self.hears:
            emit("ai.heard_noise", actor, actor=actor)
        self.sees, self.hears = sees, hears
        observed = sees or hears
        previous = self.suspicion
        if observed:
            self.last_known = position
            self.search_left = spec.search_seconds
            rate = (0.5 if quiet else 1.) if sees else .65
        else:
            rate = -.75
        self.suspicion = max(0., min(100., previous + rate * seconds * 100. / spec.notice_seconds))
        for threshold in thresholds:
            if previous < threshold <= self.suspicion or previous > threshold >= self.suspicion:
                emit("suspicion.crossed", actor, actor=actor, previous=previous, value=self.suspicion,
                     threshold=threshold, direction="up" if self.suspicion > previous else "down")
        if self.mode != "alert" and observed and self.suspicion >= 100.:
            self.change_mode("alert", actor, emit)
            emit("ai.target_acquired", actor, actor=actor, target=player)
            return True
        if hears and self.mode in ("idle", "return") and spec.search_seconds:
            self.change_mode("search", actor, emit)
        if self.mode == "alert" and not observed:
            emit("ai.target_lost", actor, actor=actor, target=player)
            self.change_mode("search", actor, emit)
        if self.mode == "search" and not observed:
            self.search_left = max(0., self.search_left - seconds)
            if self.search_left == 0:
                self.last_known = None
                self.change_mode("return" if spec.return_to_post else "idle", actor, emit)
        return False

    def assist(self, spec: PerceptionSpec, position: Vec2, actor: str, emit: Callable[..., None]) -> None:
        if self.mode == "alert" or spec.search_seconds == 0:
            return
        if not (self.sees or self.hears):
            self.last_known = position
        self.search_left = spec.search_seconds
        self.change_mode("search", actor, emit)
