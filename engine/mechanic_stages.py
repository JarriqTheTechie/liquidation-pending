"""Shared geometry and validated fields for authored Studio mechanics."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from typing import Any

from .world2d import Vec2


@dataclass(frozen=True, slots=True)
class Stage:
    id: str
    kind: str
    position: Vec2
    size: Vec2
    fields: Mapping[str, Any]

    @property
    def center(self) -> Vec2:
        return self.position + self.size * .5

    def contains(self, point: Vec2) -> bool:
        return (self.position.x <= point.x < self.position.x + self.size.x
                and self.position.y <= point.y < self.position.y + self.size.y)

    def number(self, key: str, default: float, *, minimum: float = 0, maximum: float = 100000) -> float:
        value = self.fields.get(key, default)
        if type(value) not in (int, float) or not isfinite(value) or not minimum <= value <= maximum:
            raise ValueError(f"{self.id}: {key} must be from {minimum:g} to {maximum:g}")
        return float(value)

    def whole(self, key: str, default: int, *, minimum: int = 0, maximum: int = 100000) -> int:
        value = self.number(key, default, minimum=minimum, maximum=maximum)
        if value != int(value):
            raise ValueError(f"{self.id}: {key} must be a whole number")
        return int(value)

    def text(self, key: str, default: str) -> str:
        value = self.fields.get(key, default)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{self.id}: {key} must contain text")
        return value.strip()

    @classmethod
    def read(cls, mechanics: Mapping[str, object], room_size: Vec2, reserved: set[str]) -> tuple["Stage", ...]:
        rows = mechanics.get("stages", [])
        if not isinstance(rows, list):
            raise ValueError("mechanics.stages must be an array")
        used = set(reserved)
        stages = []
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Expected a room mechanic")
            identity, kind = row.get("id"), row.get("kind")
            if (not isinstance(identity, str) or not identity.strip() or "/" in identity
                    or identity in used or not isinstance(kind, str) or not kind):
                raise ValueError("Mechanics need unique local IDs and a kind")
            stage = cls(identity, kind, Vec2(), Vec2(), row)
            position = Vec2(stage.number("x", 0.), stage.number("y", 0.))
            size = Vec2(stage.number("width", 24., minimum=1), stage.number("height", 24., minimum=1))
            if position.x + size.x > room_size.x or position.y + size.y > room_size.y:
                raise ValueError(f"{identity}: fit the mechanic inside the room")
            stages.append(cls(identity, kind, position, size, row))
            used.add(identity)
        return tuple(stages)
