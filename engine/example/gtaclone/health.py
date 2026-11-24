"""Shared hit points for characters and vehicles in the city simulation."""

from dataclasses import dataclass, field


@dataclass(slots=True)
class Health:
    value: float = field(default=100.0, init=False)

    def set(self, points: float) -> None:
        self.value = max(0., min(100., points))

    def apply_damage(self, points: float) -> None:
        self.set(self.value - max(0., points))

    def reset(self) -> None:
        self.value = 100.


@dataclass
class Damageable:
    vitals: Health = field(default_factory=Health, init=False)

    @property
    def health(self) -> float:
        return self.vitals.value

    @health.setter
    def health(self, points: float) -> None:
        self.vitals.set(points)
