"""Broad-phase lookup for the shrine's long, narrow stair and bridge."""

from collections.abc import Iterable
from math import floor, isfinite

from engine.collision import (
    Bounds,
    ColliderRegistration,
    CollisionWorld,
    Hit,
    Solid,
    Wall,
)
from engine.geometry import Position


class ShrineCollisionWorld(CollisionWorld):
    """Skip distant scenery during local character and camera sweeps.

    Every hit still comes from the engine's sweep in original registration order.
    Only immutable walls present during construction enter the exclusion table.
    Additional or moving colliders remain eligible for every query.
    """

    _CELL = 8.0
    _HALO = 4.0

    def __init__(self, walls: Iterable[Wall]) -> None:
        super().__init__(walls)
        extents = [
            (
                entry,
                wall.center.z - wall.bounds.depth / 2,
                wall.center.z + wall.bounds.depth / 2,
            )
            for entry in self.registrations
            if isinstance(wall := entry.collider, Wall)
        ]
        first = floor(min((lo for _, lo, _ in extents), default=0) / self._CELL)
        last = floor(max((hi for _, _, hi in extents), default=0) / self._CELL)
        self._distant = {
            cell: frozenset(
                member
                for member, lo, hi in extents
                if hi < cell * self._CELL - self._HALO
                or lo > (cell + 1) * self._CELL + self._HALO
            )
            for cell in range(first, last + 1)
        }

    def sweep(
        self,
        bounds: Bounds,
        *,
        at: Position,
        displacement: Position,
        layers: int = -1,
        exclude: Solid | None = None,
        exclude_registrations: frozenset[ColliderRegistration] = frozenset(),
    ) -> Hit | None:
        # The center's cell has a four-meter halo on both sides. Large or
        # unusually long sweeps use the full engine query instead.
        middle = at.z + 0.5 * displacement.z
        if (
            isfinite(middle)
            and (bounds.depth + abs(displacement.z)) * 0.5 <= self._HALO
        ):
            distant = self._distant.get(floor(middle / self._CELL))
            if distant:
                exclude_registrations = (
                    distant | exclude_registrations
                    if exclude_registrations
                    else distant
                )
        return super().sweep(
            bounds,
            at=at,
            displacement=displacement,
            layers=layers,
            exclude=exclude,
            exclude_registrations=exclude_registrations,
        )
