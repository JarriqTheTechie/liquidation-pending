"""Collision-backed picking and simulation-time target focus."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .collision import ColliderRegistration, Solid
from .geometry import Position

if TYPE_CHECKING:
    from .scene import Entity


@dataclass(frozen=True, slots=True)
class PickHit:
    registration: ColliderRegistration
    distance: float
    position: Position
    normal: Position
    entity: Entity | None = None
    part: str | None = None
    collider_name: str | None = None

    @property
    def surface(self) -> str | None:
        return self.collider.surface

    @property
    def collider(self) -> Solid:
        return self.registration.collider


class FocusTracker:
    """Track one ray. hit includes obstructions, current selects owned model parts."""

    def __init__(self, *, on_enter: Callable[[PickHit], None] | None = None,
                 on_leave: Callable[[PickHit], None] | None = None) -> None:
        self.on_enter = on_enter
        self.on_leave = on_leave
        self._hit: PickHit | None = None
        self._revision = 0

    @property
    def hit(self) -> PickHit | None:
        return self._hit

    @property
    def current(self) -> PickHit | None:
        return self._hit if self._hit is not None and self._hit.entity is not None else None

    def update(self, hit: PickHit | None) -> None:
        self._revision += 1
        revision = self._revision
        if hit is not None and not hit.registration._live:
            hit = None
        old = self._hit
        if old is not None and hit is not None and old.registration is hit.registration and old.entity is hit.entity:
            self._hit = hit
            return
        if old is not None:
            old.registration._trackers.discard(self)
            self._hit = None
            if old.entity is not None and self.on_leave is not None:
                self.on_leave(old)
        if hit is not None and hit.registration._live and self._revision == revision:
            self._hit = hit
            hit.registration._trackers.add(self)
            if hit.entity is not None and self.on_enter is not None:
                self.on_enter(hit)
