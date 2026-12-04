"""Translating rigid bodies driven by the 2D world's fixed simulation step."""

from dataclasses import dataclass, field
from math import isfinite
from .world2d import Transform2D, Vec2


@dataclass(slots=True)
class DynamicBody2D:
    transform: Transform2D
    mass: float = 1.0
    gravity: Vec2 = Vec2(0, 980)
    velocity: Vec2 = Vec2()
    restitution: float = 0.0
    friction: float = 0.4
    force: Vec2 = field(default=Vec2(), init=False)

    def __post_init__(self) -> None:
        if not isfinite(self.mass) or self.mass <= 0:
            raise ValueError("Body mass must be positive and finite")
        if not all(isfinite(v) and 0 <= v <= 1 for v in (self.restitution, self.friction)):
            raise ValueError("Restitution and friction must be between zero and one")

    def apply_impulse(self, impulse: Vec2) -> None:
        self.velocity = self.velocity + impulse * (1 / self.mass)

    def apply_force(self, force: Vec2) -> None:
        self.force = self.force + force

    def translate(self, travel: Vec2) -> None:
        pose = self.transform
        end = pose.transform_point(Vec2()) + travel
        pose.position = pose.parent.inverse_transform_point(end) if pose.parent else end
