"""Instant-hit weapons for side-view exploration rooms."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from math import atan2, degrees, hypot
from typing import Any, Literal

from .assets import TextureData
from .collision2d import Collider2D
from .combat2d import CombatBox, _segment_hit
from .cutout import CutoutRig
from .geometry import Color
from .input import Controls, GamepadButton, MouseButton
from .scene import Scene
from .ui import Anchor, Label, ScreenLayout
from .world2d import Sprite, Transform2D, Vec2

type PlayPath = Literal["near", "far"]
type Emit = Callable[..., None]

_WHITE = TextureData(width=1, height=1, rgba=b"\xff" * 4)


def _marker(*, pickup: bool) -> TextureData:
    """Small readable in-world markers for placements without authored art."""
    pixels = bytearray()
    for y in range(11):
        for x in range(11):
            if not x or not y or x == 10 or y == 10:
                color = (18, 31, 35, 255)
            elif pickup and y in range(3, 8) and x in (3, 5, 7):
                color = (240, 216, 148, 255)
            elif not pickup and (x - 5)**2 + (y - 5)**2 <= 5:
                color = (255, 202, 149, 255)
            else:
                color = (49, 110, 106, 255) if pickup else (151, 69, 53, 255)
            pixels.extend(color)
    return TextureData(width=11, height=11, rgba=bytes(pixels))


_TARGET = _marker(pickup=False)
_AMMO = _marker(pickup=True)


@dataclass(frozen=True, slots=True)
class WeaponSpec:
    id: str
    name: str
    damage: float
    range: float
    magazine: int
    reserve: int
    reload_seconds: float
    fire_interval: float


@dataclass(frozen=True, slots=True)
class TargetSpec:
    id: str
    position: Vec2
    size: Vec2
    health: float
    path: PlayPath | None = None
    entity: str | None = None

    @property
    def bounds(self) -> CombatBox:
        start = self.position - self.size * .5
        return CombatBox(start.x, start.y, self.size.x, self.size.y)


@dataclass(frozen=True, slots=True)
class PickupSpec:
    id: str
    position: Vec2
    amount: int
    radius: float
    path: PlayPath | None = None
    entity: str | None = None


@dataclass(frozen=True, slots=True)
class ShootingRoom:
    targets: tuple[TargetSpec, ...] = ()
    pickups: tuple[PickupSpec, ...] = ()


@dataclass(frozen=True, slots=True)
class ShooterProject:
    weapons: dict[str, WeaponSpec] = field(default_factory=dict)
    starting_weapon: str | None = None
    rooms: dict[str, ShootingRoom] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Shot:
    start: Vec2
    end: Vec2
    hit: str | None = None
    kind: Literal["miss", "wall", "target"] = "miss"


class Shooter:
    """Weapon state travels across rooms. Traces and visual bindings belong to the active room."""

    def __init__(self, project: ShooterProject) -> None:
        self.project = project
        self.weapon = project.weapons.get(project.starting_weapon) if project.starting_weapon else None
        self.room_id = ""
        self.room: ShootingRoom | None = None
        self.scene: Scene | None = None
        self.player: Collider2D | None = None
        self.last_shot: Shot | None = None
        self._hud: Label | None = None
        self._trace: Sprite | None = None
        self._sprites: dict[str, tuple[Sprite | CutoutRig, bool]] = {}
        self.health: dict[str, dict[str, float]] = {}
        self.collected: dict[str, set[str]] = {}
        self.reset()

    def reset(self) -> None:
        self.weapon = self.project.weapons.get(self.project.starting_weapon) if self.project.starting_weapon else None
        self.magazine = self.weapon.magazine if self.weapon else 0
        self.reserve = self.weapon.reserve if self.weapon else 0
        self.health.clear()
        self.collected.clear()
        self._clear_transients()

    def _clear_transients(self) -> None:
        self.reload_remaining = self.cooldown = self._trace_remaining = 0.
        self.last_shot = None

    def snapshot(self) -> dict[str, Any]:
        return {
            "weapon": self.weapon.id if self.weapon else None,
            "magazine": self.magazine,
            "reserve": self.reserve,
            "health": {room: dict(values) for room, values in self.health.items()},
            "collected": {room: sorted(values) for room, values in self.collected.items()},
        }

    def restore(self, saved: object) -> None:
        self.reset()
        if not isinstance(saved, dict):
            return
        weapon_id = saved.get("weapon")
        if isinstance(weapon_id, str) and weapon_id in self.project.weapons:
            self.weapon = self.project.weapons[weapon_id]
            self.magazine, self.reserve = self.weapon.magazine, self.weapon.reserve
        if self.weapon and weapon_id == self.weapon.id:
            magazine, reserve = saved.get("magazine"), saved.get("reserve")
            if type(magazine) is int and 0 <= magazine <= self.weapon.magazine:
                self.magazine = magazine
            if type(reserve) is int and reserve >= 0:
                self.reserve = reserve
        health, collected = saved.get("health"), saved.get("collected")
        for room_id, room in self.project.rooms.items():
            values = health.get(room_id) if isinstance(health, dict) else None
            if isinstance(values, dict):
                for target in room.targets:
                    value = values.get(target.id)
                    if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= target.health:
                        self.health.setdefault(room_id, {})[target.id] = float(value)
            items = collected.get(room_id) if isinstance(collected, dict) else None
            if isinstance(items, list):
                self.collected[room_id] = {pickup.id for pickup in room.pickups if pickup.id in items}

    def equip(self, weapon_id: str) -> None:
        """Replace the carried weapon with a fresh instance of the selected loadout."""
        self.weapon = self.project.weapons[weapon_id]
        self.magazine, self.reserve = self.weapon.magazine, self.weapon.reserve
        self._clear_transients()
        self._show_ammo()

    def open(self, room_id: str, scene: Scene, player: Collider2D, *,
             layers: Mapping[str, int] | None = None) -> None:
        self.room_id, self.room, self.scene, self.player = room_id, self.project.rooms.get(room_id), scene, player
        self._hud, self._trace = None, None
        self._sprites.clear()
        self._clear_transients()
        if self.room is None:
            return
        draw_layers = layers or {"near": 20, "far": 18}
        for target in self.room.targets:
            sprite = self._visual(target.entity, target.position, target.size, _TARGET,
                                  draw_layers[target.path or "near"])
            self._sprites[target.id] = sprite, sprite.visible
            sprite.visible = sprite.visible and self.target_health(target) > 0
        for pickup in self.room.pickups:
            sprite = self._visual(pickup.entity, pickup.position, Vec2(18, 18), _AMMO,
                                  draw_layers[pickup.path or "near"])
            self._sprites[pickup.id] = sprite, sprite.visible
            sprite.visible = sprite.visible and pickup.id not in self.collected.get(room_id, ())
        if self.weapon:
            self._hud = Label("", layout=ScreenLayout(anchor=Anchor.BOTTOM_RIGHT, inset_x=12, inset_y=8,
                                                       height=11, reference_height=360, tint=Color(1., .9, .73)))
            self._trace = Sprite(_WHITE, size=Vec2(1, 2), pivot=Vec2(0, .5), layer=max(draw_layers.values()) + 2,
                                 tint=Color(1., .8, .4), visible=False)
            scene.add(self._hud)
            scene.add(self._trace)
            self._show_ammo()

    def _visual(self, name: str | None, point: Vec2, size: Vec2, texture: TextureData,
                layer: int) -> Sprite | CutoutRig:
        assert self.scene is not None
        if name is not None:
            art = self.scene.get(self.scene.entity(name))
            if isinstance(art, (Sprite, CutoutRig)):
                parent = art.transform.parent
                art.transform.position = parent.inverse_transform_point(point) if parent else point
                return art
            raise ValueError(f"Expected a sprite or rig for {name!r}.")
        art = Sprite(texture, transform=Transform2D(position=point), size=size, layer=layer)
        self.scene.add(art)
        return art

    def _show_ammo(self) -> None:
        if self._hud:
            suffix = "   Reloading" if self.reload_remaining > 0 else ""
            self._hud.text = f"Ammo  {self.magazine} / {self.reserve}{suffix}"

    def target_health(self, target: TargetSpec) -> float:
        return self.health.get(self.room_id, {}).get(target.id, target.health)

    def pickup_near(self, position: Vec2, active_path: str) -> PickupSpec | None:
        if not self.weapon or self.room is None:
            return None
        collected = self.collected.get(self.room_id, ())
        return min(
            (item for item in self.room.pickups
             if item.id not in collected and item.path in (None, active_path)
             and hypot(item.position.x - position.x, item.position.y - position.y) <= item.radius),
            key=lambda item: hypot(item.position.x - position.x, item.position.y - position.y), default=None,
        )

    def collect(self, pickup: PickupSpec, emit: Emit) -> None:
        if not self.weapon or self.room is None or pickup not in self.room.pickups:
            return
        collected = self.collected.setdefault(self.room_id, set())
        if pickup.id in collected:
            return
        collected.add(pickup.id)
        self.reserve += pickup.amount
        self._sprites[pickup.id][0].visible = False
        self._show_ammo()
        emit("pickup.collected", pickup.id, item="ammo", amount=pickup.amount, actor="player")
        emit("ammunition.changed", "player", weapon=self.weapon.id, amount=pickup.amount)

    def step(self, seconds: float, controls: Controls, active_path: str, facing: int, emit: Emit) -> None:
        if not self.weapon or self.room is None:
            return
        self.cooldown = max(0., self.cooldown - seconds)
        if self._trace is not None and self._trace.visible:
            self._trace_remaining = max(0., self._trace_remaining - seconds)
            self._trace.visible = self._trace_remaining > 0
        if self.reload_remaining > 0:
            self.reload_remaining = max(0., self.reload_remaining - seconds)
            if self.reload_remaining == 0:
                amount = min(self.weapon.magazine - self.magazine, self.reserve)
                self.magazine += amount
                self.reserve -= amount
                self._show_ammo()
                emit("reload.completed", "player", weapon=self.weapon.id, amount=amount)
                emit("ammunition.changed", "player", weapon=self.weapon.id, amount=amount)
            return
        if (controls.action_pressed("reload") and self.reserve > 0
                and self.magazine < self.weapon.magazine):
            self.reload_remaining = self.weapon.reload_seconds
            self._show_ammo()
            emit("reload.started", "player", weapon=self.weapon.id, amount=0)
            return
        if self.cooldown > 0 or not controls.action_pressed("fire"):
            return
        self.cooldown = self.weapon.fire_interval
        if self.magazine == 0:
            emit("weapon.dry_fired", "player", weapon=self.weapon.id, amount=0)
            return
        self._fire(controls, active_path, facing, emit)

    def _direction(self, controls: Controls, origin: Vec2, facing: int) -> Vec2:
        assert self.scene is not None
        vec = Vec2(float(facing), 0.)
        bindings = controls.action_buttons("fire")
        if controls.pointer is not None and any(isinstance(button, MouseButton) and controls.pressed(button) for button in bindings):
            vec = self.scene.camera2d.screen_to_world(controls.pointer, self.scene.viewport) - origin
        elif any(isinstance(button, GamepadButton) and controls.pressed(button) for button in bindings):
            stick = controls.right_stick
            if hypot(stick.x, stick.y) > .05:
                vec = Vec2(stick.x, stick.y)
        length = hypot(vec.x, vec.y)
        return vec * (1 / length) if length else Vec2(float(facing), 0.)

    def _fire(self, controls: Controls, active_path: str, facing: int, emit: Emit) -> None:
        assert self.weapon is not None and self.room is not None and self.scene is not None and self.player is not None
        world = self.scene.collision2d
        assert world is not None
        origin = self.player.transform.transform_point(Vec2())
        direction = self._direction(controls, origin, facing)
        distance = self.weapon.range
        wall = world.raycast(origin, direction, max_distance=distance, include_sensors=False,
                             scope=active_path, exclude=self.player)
        if wall:
            distance = wall.distance
        target, hit_distance = None, distance
        travel = direction * self.weapon.range
        for candidate in self.room.targets:
            if candidate.path not in (None, active_path) or self.target_health(candidate) <= 0:
                continue
            bounds = candidate.bounds
            if candidate.entity:
                art = self._sprites[candidate.id][0]
                center = art.transform.transform_point(Vec2())
                bounds = CombatBox(center.x - candidate.size.x / 2, center.y - candidate.size.y / 2,
                                   candidate.size.x, candidate.size.y)
            entry = _segment_hit(origin.x, origin.y, travel, bounds)
            if entry is not None:
                at = entry * self.weapon.range
                if at < hit_distance or (at == hit_distance and target is None and wall is None):
                    target, hit_distance = candidate, at
        end = origin + direction * hit_distance
        wall_id = wall.entity.name if wall else None
        shot = Shot(origin, end, target.id if target else wall_id,
                    "target" if target else "wall" if wall else "miss")
        self.last_shot = shot
        self.magazine -= 1
        if self._trace:
            self._trace.transform.position = origin
            self._trace.transform.rotation_degrees = degrees(atan2(direction.y, direction.x))
            self._trace.size = Vec2(max(1., hit_distance), 2.)
            self._trace_remaining = .12
            self._trace.visible = True
        self._show_ammo()
        dealt = 0.
        if target:
            health = self.target_health(target)
            dealt = min(health, self.weapon.damage)
            self.health.setdefault(self.room_id, {})[target.id] = health - dealt
            if health == dealt:
                self._sprites[target.id][0].visible = False
        emit("weapon.fired", "player", weapon=self.weapon.id, amount=1,
             hit=shot.hit or "", result=shot.kind, x=end.x, y=end.y)
        emit("ammunition.changed", "player", weapon=self.weapon.id, amount=-1)
        if target:
            target_id, actor_id = f"{self.room_id}/{target.id}", f"{self.room_id}/player"
            emit("damage.dealt", "player", target=target_id, amount=dealt, attack=self.weapon.id, sourceActor=actor_id)
            emit("damage.received", target.id, target=target_id, amount=dealt, attack=self.weapon.id, sourceActor=actor_id)
