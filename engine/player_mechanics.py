"""Authored health modifiers, timed effects and player resources for exploration rooms."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from math import hypot, isfinite, prod
from typing import Any

from .input import Controls
from .world2d import Vec2


def _record(value: object, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value


def _number(row: dict[str, Any], key: str, default: float, *, positive: bool = False,
            maximum: float | None = None) -> float:
    value = row.get(key, default)
    if (type(value) not in (float, int) or not isfinite(value) or value < 0 or
            positive and value == 0 or maximum is not None and value > maximum):
        raise ValueError(f"Player {key} has an invalid value")
    return float(value)


def _id(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or "/" in value:
        raise ValueError(f"{label} needs a nonempty local ID")
    return value


def _list(value: object, label: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be an array")
    return [_record(row, label) for row in value]


@dataclass(frozen=True, slots=True)
class Stamina:
    capacity: float
    regeneration: float
    attack_cost: float
    sprint_drain: float


@dataclass(frozen=True, slots=True)
class Shield:
    capacity: float
    regeneration: float
    recharge_delay: float


@dataclass(frozen=True, slots=True)
class Healing:
    amount: float
    cooldown: float


@dataclass(frozen=True, slots=True)
class Modifier:
    damage_multiplier: float = 1.
    damage_resistance: float = 0.

    @classmethod
    def read(cls, row: dict[str, Any]) -> "Modifier":
        return cls(_number(row, "damageMultiplier", 1.), _number(row, "damageResistance", 0., maximum=1.))


@dataclass(frozen=True, slots=True)
class PlayerEffect:
    id: str
    duration: float
    trigger: str
    modifier: Modifier
    damage: float
    healing: float
    position: Vec2 | None = None
    radius: float = 20.

    @classmethod
    def read(cls, row: dict[str, Any], *, pickup: bool = False) -> "PlayerEffect":
        trigger = "pickup" if pickup else row.get("trigger", "manual")
        if trigger not in ("hit", "manual", "pickup") or (trigger == "pickup" and not pickup):
            raise ValueError("Choose manual or hit for a player effect trigger")
        position = None
        if pickup:
            x, y = row.get("x"), row.get("y")
            if (not isinstance(x, (int, float)) or not isinstance(y, (int, float)) or
                    type(x) is bool or type(y) is bool or not isfinite(x) or not isfinite(y)):
                raise ValueError("A power-up needs finite x and y positions")
            position = Vec2(x, y)
        return cls(_id(row.get("id"), "Player effect"), _number(row, "duration", 5., positive=True),
                   trigger, Modifier.read(row), _number(row, "damagePerSecond", 0.),
                   _number(row, "healingPerSecond", 0.), position, _number(row, "radius", 20., positive=True))


@dataclass(frozen=True, slots=True)
class Equipment:
    id: str
    item: str
    slot: str
    modifier: Modifier
    durability: float | None

    @classmethod
    def read(cls, row: dict[str, Any]) -> "Equipment":
        identity = _id(row.get("id"), "Equipment")
        item, slot = row.get("item", identity), row.get("slot", "gear")
        return cls(identity, _id(item, "Inventory item"), _id(slot, "Equipment slot"), Modifier.read(row),
                   _number(row, "durability", 0., positive=True) if "durability" in row else None)


@dataclass(frozen=True, slots=True)
class PlayerMechanicsSpec:
    stamina: Stamina | None
    shield: Shield | None
    healing: Healing | None
    resistance: float
    effects: tuple[PlayerEffect, ...]
    power_ups: tuple[PlayerEffect, ...]
    equipment: tuple[Equipment, ...]

    @classmethod
    def read(cls, value: object) -> "PlayerMechanicsSpec":
        row = _record(value, "mechanics.player")
        stamina = shield = healing = None
        if "stamina" in row:
            resource = _record(row["stamina"], "Stamina")
            stamina = Stamina(_number(resource, "capacity", 100., positive=True),
                              _number(resource, "regeneration", 15.),
                              _number(resource, "attackCost", 8.), _number(resource, "sprintDrain", 0.))
        if "shield" in row:
            resource = _record(row["shield"], "Shield")
            shield = Shield(_number(resource, "capacity", 3., positive=True),
                            _number(resource, "regeneration", 1.), _number(resource, "rechargeDelay", 2.))
        if "healing" in row:
            resource = _record(row["healing"], "Healing")
            healing = Healing(_number(resource, "amount", 2., positive=True), _number(resource, "cooldown", 4.))
        effects = tuple(PlayerEffect.read(raw) for raw in _list(row.get("effects", []), "Effects"))
        power_ups = tuple(PlayerEffect.read(raw, pickup=True) for raw in _list(row.get("powerUps", []), "Power-ups"))
        equipment = tuple(Equipment.read(raw) for raw in _list(row.get("equipment", []), "Equipment"))
        ids = [effect.id for effect in (*effects, *power_ups)]
        if len(ids) != len(set(ids)) or len(equipment) != len({entry.id for entry in equipment}):
            raise ValueError("Player effect, power-up and equipment IDs must be unique")
        return cls(stamina, shield, healing, _number(row, "damageResistance", 0., maximum=1.),
                   effects, power_ups, equipment)


class PlayerMechanics:
    """State for a room's optional player resources and equipment."""

    def __init__(self, spec: PlayerMechanicsSpec, inventory: Callable[[str], int]) -> None:
        self.spec, self.inventory = spec, inventory
        self.effects = {effect.id: effect for effect in (*spec.effects, *spec.power_ups)}
        self.active: dict[str, float] = {}
        self.collected: set[str] = set()
        self.durability = {entry.id: entry.durability for entry in spec.equipment if entry.durability is not None}
        self.equipped: dict[str, str] = {}
        self.last_equipped = ""
        self.reset()

    def reset(self) -> None:
        self.stamina = self.spec.stamina.capacity if self.spec.stamina else 0.
        self.shield = self.spec.shield.capacity if self.spec.shield else 0.
        self.health_wait = self.shield_wait = 0.
        self.active.clear()

    def apply_effect(self, identity: str) -> bool:
        effect = self.effects.get(identity)
        if effect is None:
            return False
        self.active[identity] = effect.duration
        return True

    def collect(self, point: Vec2, enabled: Callable[[str], bool]) -> list[str]:
        collected: list[str] = []
        for effect in self.spec.power_ups:
            if effect.id in self.collected or effect.position is None or not enabled(effect.id):
                continue
            offset = point - effect.position
            if hypot(offset.x, offset.y) <= effect.radius:
                self.collected.add(effect.id)
                self.apply_effect(effect.id)
                collected.append(effect.id)
        return collected

    def restore_stamina(self, amount: float) -> float:
        before = self.stamina
        if self.spec.stamina:
            self.stamina = min(self.spec.stamina.capacity, before + amount)
        return self.stamina - before

    def restore_shield(self, amount: float) -> float:
        before = self.shield
        if self.spec.shield:
            self.shield = min(self.spec.shield.capacity, before + amount)
        return self.shield - before

    def _spend(self, cost: float) -> bool:
        if self.stamina < cost:
            return False
        self.stamina -= cost
        return True

    def allow_attack(self) -> bool:
        return self.spec.stamina is None or self._spend(self.spec.stamina.attack_cost)

    def allow_sprint(self, seconds: float) -> bool:
        return self.spec.stamina is None or self._spend(self.spec.stamina.sprint_drain * seconds)

    def _usable(self, entry: Equipment) -> bool:
        return self.inventory(entry.item) > 0 and self.durability.get(entry.id, 1.) > 0

    def cycle_equipment(self) -> None:
        choices = [entry for entry in self.spec.equipment if self._usable(entry)]
        if not choices:
            return
        last = next((index for index, entry in enumerate(choices) if entry.id == self.last_equipped), -1)
        entry = choices[(last + 1) % len(choices)]
        self.equipped[entry.slot] = self.last_equipped = entry.id

    def _equipped_gear(self) -> list[Equipment]:
        return [entry for entry in self.spec.equipment if self.equipped.get(entry.slot) == entry.id and self._usable(entry)]

    def _wear(self, gear: list[Equipment]) -> None:
        for entry in gear:
            if entry.id in self.durability:
                self.durability[entry.id] = max(0., self.durability[entry.id] - 1.)

    def attack_damage(self, amount: float) -> float:
        gear = [entry for entry in self._equipped_gear() if entry.modifier.damage_multiplier != 1.]
        result = amount * prod(entry.modifier.damage_multiplier for entry in gear)
        result *= prod(self.effects[key].modifier.damage_multiplier for key in self.active)
        self._wear(gear)
        return result

    def protection(self, amount: float, *, wear: bool = True) -> float:
        gear = [entry for entry in self._equipped_gear() if entry.modifier.damage_resistance]
        amount *= (1. - self.spec.resistance) * prod(1. - entry.modifier.damage_resistance for entry in gear)
        amount *= prod(1. - self.effects[key].modifier.damage_resistance for key in self.active)
        if wear:
            self._wear(gear)
        if self.spec.shield and amount > 0.:
            absorbed = min(self.shield, amount)
            self.shield -= absorbed
            self.shield_wait = self.spec.shield.recharge_delay
            amount -= absorbed
        return amount

    def step(self, seconds: float) -> tuple[float, float]:
        self.health_wait = max(0., self.health_wait - seconds)
        if self.spec.stamina:
            self.restore_stamina(self.spec.stamina.regeneration * seconds)
        if self.spec.shield:
            ready = max(0., seconds - self.shield_wait)
            self.shield_wait = max(0., self.shield_wait - seconds)
            self.restore_shield(self.spec.shield.regeneration * ready)
        damage = healing = 0.
        for key, duration in tuple(self.active.items()):
            elapsed = min(duration, seconds)
            damage += self.effects[key].damage * elapsed
            healing += self.effects[key].healing * elapsed
            if elapsed == duration:
                del self.active[key]
            else:
                self.active[key] -= elapsed
        return damage, healing

    def hud(self, controls: Controls | None = None) -> list[str]:
        parts = []
        if self.spec.stamina:
            parts.append(f"STA {self.stamina:.1f}/{self.spec.stamina.capacity:g}")
        if self.spec.shield:
            parts.append(f"Shield {self.shield:.1f}/{self.spec.shield.capacity:g}")
        if self.spec.healing:
            heal = f"{controls.action_label('player.heal')} heal" if controls else "Heal"
            parts.append(f"Heal {self.health_wait:.1f}s" if self.health_wait else heal)
        parts.extend(f"{key} {remaining:.1f}s" for key, remaining in self.active.items())
        if self.spec.equipment:
            gear = self._equipped_gear()
            equip = f"{controls.action_label('player.equip')} equip" if controls else "Equip"
            parts.append(equip if not gear else " / ".join(
                f"{entry.id} ({self.durability[entry.id]:g})" if entry.id in self.durability else entry.id for entry in gear))
        return parts

    def snapshot(self) -> dict[str, Any]:
        return {"stamina": self.stamina, "shield": self.shield, "shieldWait": self.shield_wait,
                "healWait": self.health_wait, "effects": dict(self.active), "collected": sorted(self.collected),
                "equipped": dict(self.equipped), "durability": dict(self.durability)}

    def restore(self, saved: Mapping[str, Any]) -> None:
        def bounded(key: str, current: float, limit: float) -> float:
            value = saved.get(key)
            if isinstance(value, (int, float)) and type(value) is not bool and isfinite(value):
                return min(limit, max(0., value))
            return current
        if self.spec.stamina:
            self.stamina = bounded("stamina", self.stamina, self.spec.stamina.capacity)
        if self.spec.shield:
            self.shield = bounded("shield", self.shield, self.spec.shield.capacity)
            self.shield_wait = bounded("shieldWait", 0., self.spec.shield.recharge_delay)
        if self.spec.healing:
            self.health_wait = bounded("healWait", 0., self.spec.healing.cooldown)
        effects, collected = saved.get("effects"), saved.get("collected")
        if isinstance(effects, dict):
            for key, duration in effects.items():
                if key in self.effects and type(duration) in (int, float) and isfinite(duration) and duration > 0.:
                    self.active[key] = min(duration, self.effects[key].duration)
        if isinstance(collected, list):
            self.collected.update(effect.id for effect in self.spec.power_ups if effect.id in collected)
        equipped, durability = saved.get("equipped"), saved.get("durability")
        for entry in self.spec.equipment:
            if isinstance(equipped, dict) and equipped.get(entry.slot) == entry.id:
                self.equipped[entry.slot] = self.last_equipped = entry.id
            if isinstance(durability, dict) and entry.durability is not None:
                value = durability.get(entry.id)
                if isinstance(value, (int, float)) and type(value) is not bool and isfinite(value):
                    self.durability[entry.id] = min(entry.durability, max(0., value))
