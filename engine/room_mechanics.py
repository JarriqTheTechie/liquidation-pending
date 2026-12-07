"""Optional combat encounters in ordinary 2D exploration rooms."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cache
from math import atan2, degrees, hypot, isfinite
from typing import Any

from .assets import TextureData
from .character2d import CharacterController2D
from .collision2d import Box2D, Collider2D, CollisionWorld2D
from .combat2d import CombatBox, _segment_hit
from .combat_timeline import Effect
from .cutout import CutoutRig
from .geometry import Color, WHITE
from .input import Controls
from .perception_mechanics import PerceptionSpec, PerceptionState
from .player_mechanics import PlayerMechanics, PlayerMechanicsSpec
from .scene import Scene
from .ui import Anchor, Label, ScreenLayout
from .vector import VectorArtwork
from .world2d import Sprite, Transform2D, Vec2


_SIZE = 20.
_REACH = 38.
_SHOT_SPEED = 260.
_SHOT_RANGE = 320.


def _object(value: object, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value


def _number(row: dict[str, Any], name: str, default: float, *, positive: bool = False) -> float:
    value = row.get(name, default)
    if (type(value) not in (int, float) or not isfinite(value) or value < 0 or positive and value == 0):
        raise ValueError(f"{name} must be a finite {'positive' if positive else 'nonnegative'} number")
    return float(value)


def _point(row: dict[str, Any], name: str) -> Vec2:
    if any(type(row.get(axis)) not in (int, float) or not isfinite(row[axis]) for axis in ("x", "y")):
        raise ValueError(f"{name}: supply finite center coordinates x and y")
    return Vec2(row["x"], row["y"])


def _perception(row: dict[str, Any]) -> PerceptionSpec | None:
    if "perception" not in row:
        return None
    settings = _object(row["perception"], "perception")
    home = settings.get("returnToPost", True)
    if type(home) is not bool:
        raise ValueError("returnToPost must be a boolean")
    return PerceptionSpec(_number(settings, "sightRange", 140), _number(settings, "hearingRange", 72),
                          _number(settings, "noticeSeconds", .7, positive=True),
                          _number(settings, "searchSeconds", 3), _number(settings, "helpRange", 0), home)


@dataclass(frozen=True, slots=True)
class EnemySpec:
    id: str
    behavior: str
    position: Vec2
    entity: str | None
    path: str | None
    health: float
    speed: float
    radius: float
    damage: float
    perception: PerceptionSpec | None = None
    follow_distance: float = 32.
    destination: Vec2 | None = None
    arrival_radius: float = 20.

    @property
    def friendly(self) -> bool:
        return self.behavior in ("follow", "escort")


@dataclass(frozen=True, slots=True)
class GuardSpec:
    reduction: float
    parry_window: float
    capacity: float
    regeneration: float
    break_duration: float


@dataclass(frozen=True, slots=True)
class Telegraph:
    windup: float
    active: float
    recovery: float
    reach: float


@dataclass(frozen=True, slots=True)
class RoomCombatSpec:
    health: float
    melee_damage: float
    projectile_damage: float
    cooldown: float
    knockback: float
    respawn_delay: float
    enemies: tuple[EnemySpec, ...]
    waves: int
    wave_delay: float
    player: PlayerMechanicsSpec | None = None
    guard: GuardSpec | None = None
    telegraph: Telegraph | None = None

    @classmethod
    def read(cls, mechanics: object) -> RoomCombatSpec | None:
        obj = _object(mechanics, "mechanics")
        difficulty = _object(obj.get("difficulty", {}), "mechanics.difficulty")
        health_factor = _number(difficulty, "enemyHealth", 1, positive=True)
        speed_factor = _number(difficulty, "enemySpeed", 1)
        damage_factor = _number(difficulty, "enemyDamage", 1)
        stages: dict[str, dict[str, Any]] = {}
        placements = obj.get("stages", [])
        if not isinstance(placements, list):
            raise ValueError("mechanics.stages must be an array")
        for stage in placements:
            if isinstance(stage, dict) and stage.get("kind") in ("guard", "timed-parry", "guard-break", "attack-telegraph"):
                kind = stage["kind"]
                if kind in stages:
                    raise ValueError(f"Place only one {kind} setting per room")
                stages[kind] = stage
        if not stages and not any(name in obj for name in ("combat", "enemies", "waves", "player")):
            return None
        guard = None
        if set(stages) & {"guard", "timed-parry", "guard-break"}:
            settings = {**stages.get("guard", {}), **stages.get("timed-parry", {}), **stages.get("guard-break", {})}
            guard = GuardSpec(_number(settings, "reduction", 1), _number(settings, "parryWindow", .16),
                              _number(settings, "guardCapacity", 3, positive=True), _number(settings, "guardRecovery", 1),
                              _number(settings, "breakDuration", .8, positive=True))
            if guard.reduction > 1:
                raise ValueError("Guard reduction must be between zero and one")
        telegraph = None
        if attack := stages.get("attack-telegraph"):
            telegraph = Telegraph(_number(attack, "windup", .45), _number(attack, "active", .12, positive=True),
                                  _number(attack, "recovery", .6), _number(attack, "reach", 32, positive=True))
        combat = _object(obj.get("combat", {}), "mechanics.combat")
        waves = _object(obj.get("waves", {}), "mechanics.waves")
        rows = obj.get("enemies", [])
        if not isinstance(rows, list):
            raise ValueError("mechanics.enemies must be an array")
        enemies = []
        ids: set[str] = set()
        bindings: set[str] = set()
        for index, raw in enumerate(rows):
            row = _object(raw, f"mechanics.enemies[{index}]")
            name, behavior, entity, path = row.get("id"), row.get("behavior", "patrol"), row.get("entity"), row.get("path")
            if not isinstance(name, str) or not name.strip() or "/" in name or name in ids:
                raise ValueError("Each mechanics enemy needs a unique local ID")
            if behavior not in ("patrol", "chase", "flee", "guard", "follow", "escort"):
                raise ValueError(f"{name}: choose patrol, chase, flee, guard, follow, or escort")
            if entity is not None:
                if not isinstance(entity, str) or not entity or entity in bindings:
                    raise ValueError(f"{name}: choose a distinct enemy sprite or rig")
                bindings.add(entity)
            if path not in (None, "near", "far"):
                raise ValueError(f"{name}: path must be near or far")
            friendly = behavior in ("follow", "escort")
            perception = _perception(row)
            if friendly and perception is not None:
                raise ValueError(f"{name}: perception requires a hostile behavior")
            destination = None
            if behavior == "escort":
                destination = _point(_object(row.get("destination"), f"{name}.destination"), f"{name}.destination")
            ids.add(name)
            health = _number(row, "health", 3, positive=True) * (1 if friendly else health_factor)
            speed = _number(row, "speed", 40) * (1 if friendly else speed_factor)
            damage = _number(row, "damage", 1) * (0 if friendly else damage_factor)
            if not all(isfinite(v) for v in (health, speed, damage)) or health <= 0:
                raise ValueError(f"{name}: difficulty produces out-of-range health, speed or damage")
            enemies.append(EnemySpec(name, behavior, _point(row, name), entity, path, health, speed,
                _number(row, "range", 72, positive=True), damage, perception, _number(row, "followDistance", 32),
                destination, _number(row, "arrivalRadius", 20, positive=True)))
        count = waves.get("count", 1)
        if type(count) is not int or count < 1:
            raise ValueError("Wave count must be a positive integer")
        if waves and not any(not enemy.friendly for enemy in enemies):
            raise ValueError("A wave requires at least one hostile enemy")
        return cls(_number(combat, "health", 5, positive=True), _number(combat, "meleeDamage", 0),
                   _number(combat, "projectileDamage", 0), _number(combat, "cooldown", .32, positive=True),
                   _number(combat, "knockback", 0), _number(combat, "respawnDelay", .65), tuple(enemies),
                   count, _number(waves, "delay", 1),
                   player=PlayerMechanicsSpec.read(obj["player"]) if "player" in obj else None,
                   guard=guard, telegraph=telegraph)

    def validate_scene(self, scene: Scene, player: str) -> None:
        named = {e.name: scene.get(e) for e in scene.entities if e.name is not None}
        for enemy in self.enemies:
            if enemy.id == player or enemy.entity == player:
                raise ValueError(f"{enemy.id}: the player cannot also be a mechanics enemy")
            if enemy.entity is not None and not isinstance(named.get(enemy.entity), (Sprite, CutoutRig)):
                raise ValueError(f"{enemy.id}: missing enemy sprite or rig {enemy.entity!r}")
            if enemy.id in named and enemy.entity != enemy.id:
                raise ValueError(f"{enemy.id}: an entity already has this name. Bind it or choose a different enemy ID")


@cache
def _enemy_art(*, friendly: bool = False) -> TextureData:
    palette = {".": (0,0,0,0), "#": (34,31,44,255), "o": (219,101,81,255),
               "x": (153,59,67,255), "*": (255,230,148,255)}
    if friendly:
        palette.update(o=(74,188,169,255), x=(48,133,130,255))
    rows = ("..#.....#..","..o#...#o..",".##ooooo##.","#ooooooooo#",
            "#o##ooo##o#","#o**ooo**o#",".#xxxxxxx#.","..#xxxxx#..",
            ".##.###.##.",".x#.....#x.")
    return TextureData(width=len(rows[0]), height=len(rows), rgba=bytes(channel for row in rows for c in row for channel in palette[c]))


_WARNING_TINT = Color(1., .81, .18)
_EFFECTS: dict[str, tuple[Effect, Vec2, Color]] = {
    "power-up": ("spark", Vec2(20, 20), Color(.5, 1., .67)),
    "melee": ("slash", Vec2(_REACH, 20), Color(1., .84, .4)),
    "projectile": ("spark", Vec2(13, 7), Color(1., .79, .35)),
    "warning": ("spark", Vec2(12, 10), _WARNING_TINT),
    "destination": ("spark", Vec2(16, 16), Color(.45, .9, 1.)),
}


def combat_sprite(role: str, *, layer: int = 0, visible: bool = True, position: Vec2 = Vec2()) -> Sprite:
    """Build the normal room actor or effect at its gameplay footprint."""
    if role in ("enemy", "companion"):
        return Sprite(_enemy_art(friendly=role == "companion"), size=Vec2(_SIZE, _SIZE), layer=layer,
                      visible=visible, transform=Transform2D(position=position))
    from .combat_presentation import _ARTWORK
    art, size, tint = _EFFECTS[role]
    return Sprite(_ARTWORK[art], size=size, tint=tint, layer=layer, visible=visible,
                  transform=Transform2D(position=position))


@dataclass(slots=True)
class RoomEnemy:
    spec: EnemySpec
    art: Sprite | CutoutRig
    body: Collider2D
    health: float
    initially_visible: bool
    direction: int = 1
    vertical_speed: float = 0.
    flash: float = 0.
    senses: PerceptionState = field(default_factory=PerceptionState)
    joined: bool = False
    escorted: bool = False
    marker: Sprite | None = None
    attack_time: float | None = None
    attack_hit: bool = False
    warning: Sprite | None = None
    custom_warning: bool = False

    @property
    def position(self) -> Vec2:
        return self.body.transform.position


@dataclass(slots=True)
class _Shot:
    id: str
    sprite: Sprite
    direction: Vec2
    damage: float
    remaining: float = _SHOT_RANGE
    path: str | None = None


class RoomCombat:
    """Combat state for one room visit. Step once after the player controller moves."""

    def __init__(self, spec: RoomCombatSpec, scene: Scene, player: Sprite | CutoutRig, player_id: str,
                 size: Vec2, *, top_down: bool, emit: Callable[..., None],
                 saved: Mapping[str, Any] | None = None, enabled: Callable[[str], bool] = lambda _: True,
                 visible: Callable[[str], bool] = lambda _: True,
                 health_changed: Callable[[str, float, float], None] | None = None,
                 inventory: Callable[[str], int] = lambda _: 0, suspicion_thresholds: tuple[float, ...] = (),
                 graphics: Mapping[str, str | TextureData | VectorArtwork] | None = None) -> None:
        self.spec, self.scene, self.player, self.player_id = spec, scene, player, player_id
        self.graphics = dict(graphics or {})
        self.world = scene.collision2d if scene.collision2d is not None else CollisionWorld2D()
        scene.collision2d = self.world
        self.size, self.top_down, self.emit = size, top_down, emit
        self.enabled, self.visible, self.health_changed = enabled, visible, health_changed
        self.player_systems = PlayerMechanics(spec.player, inventory) if spec.player is not None else None
        self.health = spec.health
        self.guard_strength = spec.guard.capacity if spec.guard else 0.
        self.guard_lock = self.parry_left = 0.
        self.guarding = self.guard_held = False
        self.cooldown = self.invulnerability = self.respawn = self.wave_wait = self.swing_time = 0.
        self.dead = self.cleared = self.started = False
        self.wave = 1
        self.shots: list[_Shot] = []
        self.shot_count = 0
        self.direction = Vec2(1, 0)
        self.enemies: list[RoomEnemy] = []
        self._active_path: str | None = None
        self._attack_noise = False
        self.suspicion_thresholds = tuple(sorted({50., 100., *suspicion_thresholds}))
        self.power_art: dict[str, Sprite] = {}
        for pickup in spec.player.power_ups if spec.player else ():
            if pickup.position is None:
                continue
            sprite = combat_sprite("power-up", layer=player.layer + 1, position=pickup.position)
            self._apply_graphic(pickup.id, sprite)
            self.power_art[pickup.id] = sprite
            scene.add(sprite, name=pickup.id)
        self.swing = combat_sprite("melee", layer=player.layer + 2, visible=False)
        self._apply_graphic("@melee", self.swing)
        scene.add(self.swing)
        self.hud = Label("", layout=ScreenLayout(anchor=Anchor.TOP_RIGHT, inset_x=12, inset_y=46,
                         height=10, reference_height=360, tint=Color(1., .93, .78), fit=(.9, .055)))
        self.health_labels = [row for row in scene.rendering2d.hud_labels if row.binding == "health"] if scene.rendering2d else []
        scene.add(self.hud)
        self.resources_hud = None
        if self.player_systems is not None:
            self.resources_hud = Label("", layout=ScreenLayout(anchor=Anchor.TOP_RIGHT, inset_x=12, inset_y=61,
                                       height=10, reference_height=360, tint=Color(.8, 1., .89), fit=(.9, .055)))
            scene.add(self.resources_hud)
        for enemy in spec.enemies:
            if enemy.entity:
                drawable = scene.get(scene.entity(enemy.entity))
                if not isinstance(drawable, (Sprite, CutoutRig)):
                    raise ValueError(f"{enemy.entity} must be an animated rig or sprite")
                art = drawable
            else:
                art = combat_sprite("companion" if enemy.friendly else "enemy", layer=player.layer)
                self._apply_graphic(enemy.id, art)
                scene.add(art, name=enemy.id)
            pose = Transform2D(position=enemy.position)
            handle = scene.add(pose)
            body = self.world.add(handle, pose, Box2D(_SIZE, _SIZE), layer=1, mask=2)
            self.world.set_scope(handle, enemy.path)
            npc = RoomEnemy(enemy, art, body, enemy.health, art.visible)
            if spec.telegraph and not enemy.friendly:
                npc.warning = combat_sprite("warning", layer=art.layer + 1, visible=False)
                key = enemy.id + "/warning"
                npc.custom_warning = self._apply_graphic(key if key in self.graphics else "@warning", npc.warning)
                scene.add(npc.warning)
            if enemy.destination is not None:
                npc.marker = combat_sprite("destination", layer=player.layer + 1, position=enemy.destination)
                self._apply_graphic(enemy.id + "/destination", npc.marker)
                scene.add(npc.marker)
            self.enemies.append(npc)
        self.hostiles = [enemy for enemy in self.enemies if not enemy.spec.friendly]
        self.observers = [(enemy, enemy.spec.perception) for enemy in self.hostiles if enemy.spec.perception is not None]
        if saved:
            self._restore(saved)
        self._draw()

    def _apply_graphic(self, key: str, sprite: Sprite) -> bool:
        if artwork := self.graphics.get(key):
            sprite.texture = artwork
            sprite.tint = WHITE
            return True
        return False

    def snapshot(self) -> dict[str, Any]:
        result = {"health": self.health if not self.dead else self.spec.health, "wave": self.wave,
                  "enemyHealth": {e.spec.id: e.health for e in self.enemies}}
        companions = {e.spec.id: {"x": e.position.x, "y": e.position.y, "escorted": e.escorted}
                      for e in self.enemies if e.spec.friendly and e.joined}
        if companions:
            result["companions"] = companions
        if self.spec.guard and not self.dead:
            result["guard"] = [self.guard_strength, self.guard_lock]
        if self.player_systems is not None:
            result["playerSystems"] = self.player_systems.snapshot()
        return result

    def _restore(self, saved: Mapping[str, Any]) -> None:
        wave = saved.get("wave")
        if type(wave) is int and 1 <= wave <= self.spec.waves:
            self.wave = wave
        health = saved.get("health")
        if isinstance(health, (int, float)) and not isinstance(health, bool) and isfinite(health) and health > 0:
            self.health = min(self.spec.health, health)
        statuses = saved.get("enemyHealth")
        if isinstance(statuses, dict):
            for enemy in self.enemies:
                value = statuses.get(enemy.spec.id)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value):
                    enemy.health = min(enemy.spec.health, max(0., value))
        player = saved.get("playerSystems")
        if self.player_systems is not None and isinstance(player, dict):
            self.player_systems.restore(player)
        guard = saved.get("guard")
        if (self.spec.guard and isinstance(guard, list) and len(guard) == 2
                and all(isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v) and v >= 0 for v in guard)):
            self.guard_strength = min(self.spec.guard.capacity, guard[0])
            self.guard_lock = min(self.spec.guard.break_duration, guard[1])
        companions = saved.get("companions")
        if isinstance(companions, dict):
            for enemy in self.enemies:
                item = companions.get(enemy.spec.id)
                if enemy.spec.friendly and isinstance(item, dict):
                    try:
                        enemy.body.transform.position = _point(item, enemy.spec.id)
                    except ValueError:
                        continue
                    enemy.joined = True
                    enemy.escorted = enemy.spec.destination is not None and item.get("escorted") is True
        self.cleared = bool(self.hostiles) and not any(e.health for e in self.hostiles)

    def heal(self, amount: float) -> float:
        if self.dead or not isfinite(amount) or amount <= 0.:
            return 0.
        before = self.health
        self.health = min(self.spec.health, self.health + amount)
        if self.health_changed and self.health != before:
            self.health_changed(self.player_id, before, self.health)
        return self.health - before

    def restore_stamina(self, amount: float) -> float:
        if self.player_systems is not None and not self.dead and isfinite(amount) and amount > 0.:
            return self.player_systems.restore_stamina(amount)
        return 0.

    def restore_shield(self, amount: float) -> float:
        if self.player_systems is not None and not self.dead and isfinite(amount) and amount > 0.:
            return self.player_systems.restore_shield(amount)
        return 0.

    def apply_effect(self, identity: str) -> bool:
        return self.player_systems is not None and not self.dead and self.player_systems.apply_effect(identity)

    def allow_sprint(self, seconds: float) -> bool:
        return not self.dead and (self.player_systems is None or self.player_systems.allow_sprint(seconds))

    def _hurt(self, incoming: float, attack: str, *, source: str = "") -> None:
        if self.player_systems is not None:
            incoming = self.player_systems.protection(incoming, wear=bool(source))
        before = self.health
        amount = min(before, incoming)
        self.health -= amount
        if source:
            data = dict(target=self.player_id, amount=amount, attack=attack, sourceActor=source)
            self.emit("damage.dealt", source, **data)
            self.emit("damage.received", self.player_id, **data)
        if self.health_changed and amount:
            self.health_changed(self.player_id, before, self.health)
        if self.health == 0:
            self.dead, self.respawn = True, self.spec.respawn_delay
            self.player.visible = False
            self.emit("player.defeated", self.player_id, reason="combat")

    def _player_tick(self, seconds: float, controls: Controls, point: Vec2) -> None:
        systems = self.player_systems
        if systems is None:
            return
        damage, healing = systems.step(seconds)
        if damage:
            self._hurt(damage, "status")
        if self.dead:
            return
        if healing:
            self.heal(healing)
        spec = systems.spec.healing
        if spec and controls.action_pressed("player.heal") and not systems.health_wait and self.heal(spec.amount):
            systems.health_wait = spec.cooldown
        if controls.action_pressed("player.equip"):
            systems.cycle_equipment()
        for identity in systems.collect(point, self.enabled):
            self.emit("power_up.collected", identity, actor=self.player_id)

    def _draw(self, controls: Controls | None = None) -> None:
        for enemy in self.enemies:
            parent = enemy.art.transform.parent
            enemy.art.transform.position = parent.inverse_transform_point(enemy.position) if parent else enemy.position
            enemy.art.visible = (enemy.initially_visible and self.visible(enemy.spec.id) and enemy.health > 0
                                 and (enemy.flash <= 0 or int(enemy.flash * 40) % 2 == 0))
            if enemy.marker is not None:
                enemy.marker.visible = (not enemy.escorted and self.enabled(enemy.spec.id)
                                        and self.visible(enemy.spec.id) and enemy.spec.path in (None, self._active_path))
            if enemy.warning is not None and self.spec.telegraph:
                attack = self.spec.telegraph
                elapsed = enemy.attack_time
                enemy.warning.visible = (elapsed is not None and elapsed < attack.windup + attack.active
                                         and enemy.art.visible and self.enabled(enemy.spec.id)
                                         and enemy.spec.path in (None, self._active_path))
                enemy.warning.transform.position = enemy.position + Vec2(0, -17)
                active = elapsed is not None and elapsed >= attack.windup
                if enemy.custom_warning:
                    enemy.warning.size = Vec2(16, 14) if active else Vec2(12, 10)
                else:
                    enemy.warning.tint = Color(1., .22, .18) if active else _WARNING_TINT
        health = f"{self.health:g}/{self.spec.health:g}"
        for row in self.health_labels:
            row.display(health)
        parts = [] if self.health_labels else [f"HP {health}"]
        if self.hostiles:
            parts.append(f"Wave {self.wave}/{self.spec.waves}" if self.spec.waves > 1 else
                         f"Enemies {sum(e.health > 0 for e in self.hostiles)}")
        detection = max((e.senses.suspicion for e, _ in self.observers if e.health
                         and self.enabled(e.spec.id) and e.spec.path in (None, self._active_path)), default=None)
        if detection is not None:
            parts.append(f"Detection {int(detection)}%")
            if controls:
                parts.append(f"{controls.action_label('stealth.quiet')} quiet")
        if self.spec.guard:
            prompt = f"{controls.action_label('combat.guard')} " if controls else ""
            parts.append("Guard broken" if self.guard_lock > 0 else f"{prompt}guard {self.guard_strength:.1f}/{self.spec.guard.capacity:g}")
        if self.dead:
            parts.append("Respawning")
        elif controls:
            if self.spec.melee_damage:
                parts.append(f"{controls.action_label('combat.melee')} strike")
            if self.spec.projectile_damage:
                parts.append(f"{controls.action_label('combat.projectile')} fire")
        if self.player_systems is not None:
            for identity, sprite in self.power_art.items():
                sprite.visible = identity not in self.player_systems.collected and self.visible(identity)
            if self.resources_hud:
                self.resources_hud.text = "" if self.dead else "   ".join(self.player_systems.hud(controls))
        self.hud.text = "   ".join(parts)

    def _sight(self, start: Vec2, end: Vec2, path: str | None) -> bool:
        delta = end - start
        distance = hypot(delta.x, delta.y)
        return not distance or self.world.raycast(start, delta, max_distance=distance, layers=2,
                                                  scope=path, include_sensors=False) is None

    def _perceive(self, seconds: float, controls: Controls, body: CharacterController2D, path: str | None) -> None:
        if not self.observers:
            return
        quiet = controls.action_held("stealth.quiet")
        pace = hypot(body.velocity.x, body.velocity.y if self.top_down else 0.)
        noise = 1. if self._attack_noise else min(1., pace / 100.) * (.2 if quiet else 1.)
        callers = []
        for enemy, spec in self.observers:
            if not enemy.health or not self.enabled(enemy.spec.id):
                continue
            active = enemy.spec.path in (None, path)
            delta = body.position - enemy.position
            distance = hypot(delta.x, delta.y)
            sight = spec.sight_range * (.55 if quiet else 1.)
            sees = active and sight > 0 and distance <= sight and self._sight(enemy.position, body.position, path)
            hears = active and noise > 0 and spec.hearing_range > 0 and distance <= spec.hearing_range * noise
            if enemy.senses.observe(spec, seconds, enemy.spec.id, self.player_id, body.position, sees=sees,
                                    hears=hears, quiet=quiet, thresholds=self.suspicion_thresholds,
                                    emit=self.emit) and spec.help_range:
                callers.append((enemy, spec.help_range))
        for caller, radius in callers:
            self.emit("ai.help_called", caller.spec.id, actor=caller.spec.id, target=self.player_id)
            for other, other_spec in self.observers:
                if (other is caller or not other.health or not self.enabled(other.spec.id)
                        or other.spec.path not in (None, path)):
                    continue
                delta = caller.position - other.position
                if hypot(delta.x, delta.y) <= radius:
                    other.senses.assist(other_spec, body.position, other.spec.id, self.emit)

    def _toward(self, delta: Vec2, step: float, gap: float = 0.) -> Vec2:
        if not self.top_down:
            delta = Vec2(delta.x, 0)
        length = hypot(delta.x, delta.y)
        if length <= gap or step <= 0:
            return Vec2()
        return delta * (min(1., (length - gap) / step) / length)

    def _companion_direction(self, enemy: RoomEnemy, player: Vec2, step: float) -> Vec2:
        spec = enemy.spec
        delta = player - enemy.position
        if not enemy.joined and hypot(delta.x, delta.y) <= spec.radius:
            enemy.joined = True
            enemy.senses.change_mode("follow", spec.id, self.emit)
        if not enemy.joined or enemy.escorted:
            return Vec2()
        if spec.destination is not None:
            to_goal = spec.destination - player
            if hypot(to_goal.x, to_goal.y) <= spec.arrival_radius + spec.follow_distance:
                return self._toward(spec.destination - enemy.position, step)
        return self._toward(delta, step, spec.follow_distance)

    def _escort_arrival(self, enemy: RoomEnemy, player: Vec2) -> None:
        spec = enemy.spec
        if enemy.escorted or not enemy.joined or spec.destination is None:
            return
        remaining = spec.destination - enemy.position
        nearby = spec.destination - player
        if hypot(remaining.x, remaining.y) <= spec.arrival_radius and hypot(nearby.x, nearby.y) <= spec.arrival_radius + spec.follow_distance:
            enemy.escorted = True
            enemy.senses.change_mode("arrived", spec.id, self.emit)
            self.emit("escort.completed", spec.id, actor=spec.id, target=self.player_id)

    def _step_up(self, body: Collider2D, horizontal: float) -> Vec2:
        """Try the untraveled part of a grounded stride on a step up to half the NPC's height."""
        floor = self.world.sweep(body, Vec2(0, .1))
        if floor is None or floor.normal.y >= -.5:
            return Vec2()
        lift = _SIZE * .5
        ceiling = self.world.sweep(body, Vec2(0, -lift))
        if ceiling:
            lift = ceiling.distance
        if lift <= .001:
            return Vec2()
        pose = body.transform
        origin = pose.position
        rise = Vec2(0, -lift)
        step = Vec2()
        try:
            pose.position = origin + rise
            across = Vec2(horizontal, 0)
            wall = self.world.sweep(body, across)
            if wall and wall.distance < abs(horizontal):
                return step
            pose.position = origin + rise + across
            landing = self.world.sweep(body, Vec2(0, lift))
            if landing and landing.normal.y < -.5 and landing.distance < lift - .001:
                step = Vec2(horizontal, landing.distance - lift)
            return step
        finally:
            pose.position = origin + step

    def _move_enemy(self, enemy: RoomEnemy, player: Vec2, seconds: float) -> None:
        spec, point = enemy.spec, enemy.position
        delta, home = player - point, spec.position - point
        if not self.top_down:
            delta, home = Vec2(delta.x, 0), Vec2(home.x, 0)
        distance = hypot(delta.x, delta.y)
        direction = Vec2()
        step = spec.speed * seconds
        mode = enemy.senses.mode
        if spec.friendly:
            direction = self._companion_direction(enemy, player, step)
        elif spec.perception is not None and mode == "return":
            if hypot(home.x, home.y) <= .01:
                enemy.senses.change_mode("idle", spec.id, self.emit)
            else:
                direction = self._toward(home, step)
        elif spec.perception is not None and mode in ("search", "alert") and enemy.senses.last_known is not None:
            target = enemy.senses.last_known - point
            if spec.behavior == "flee" and mode == "alert":
                target = target * -1
            direction = self._toward(target, step)
        elif spec.behavior == "patrol":
            if enemy.direction * (point.x - spec.position.x) >= spec.radius:
                enemy.direction *= -1
            direction = Vec2(enemy.direction, 0)
        elif spec.perception is None:
            delta_to_player = player - spec.position
            if spec.behavior == "guard" and hypot(delta_to_player.x, delta_to_player.y) > spec.radius:
                delta = home
            elif distance > spec.radius or not self._sight(point, player, spec.path):
                delta = home if spec.behavior == "guard" else Vec2()
            elif spec.behavior == "flee":
                delta = delta * -1 if distance else Vec2(enemy.direction, 0)
            length = hypot(delta.x, delta.y)
            if length:
                direction = delta * (1 / length)
                if spec.behavior != "flee" and length < spec.speed * seconds:
                    direction = delta * (1 / (spec.speed * seconds))
        if not self.top_down:
            enemy.vertical_speed = min(360., enemy.vertical_speed + 550. * seconds)
        if enemy.attack_time is not None:
            direction = Vec2()
        displacement = direction * (spec.speed * seconds) + Vec2(0, enemy.vertical_speed * seconds)
        travel = self.world.move_and_slide(enemy.body, displacement)
        remaining_x = displacement.x - travel.x
        if not self.top_down and (spec.friendly or spec.perception) and abs(remaining_x) > .001:
            travel = travel + self._step_up(enemy.body, remaining_x)
        if abs(travel.y - displacement.y) > .0001:
            enemy.vertical_speed = 0.
        if spec.behavior == "patrol" and abs(travel.x - displacement.x) > .0001:
            enemy.direction *= -1
        if travel.x:
            enemy.art.flip_x = travel.x < 0
        planar = hypot(travel.x, travel.y if self.top_down else 0.)
        moving = planar > .001
        controller = enemy.art.animation_controller
        if controller is not None and seconds > 0:
            inputs = {"speed": planar / seconds, "grounded": self.top_down or enemy.vertical_speed == 0.,
                      "verticalSpeed": enemy.vertical_speed}
            controller.step({key: value for key, value in inputs.items() if key in controller.inputs})
        elif (clip := "walk" if moving else "idle") in enemy.art.clips:
            enemy.art.play(clip)
        if enemy.position.y > self.size.y + _SIZE:
            enemy.body.transform.position = spec.position
            enemy.vertical_speed = 0.
        pos = enemy.position
        bounded = Vec2(max(0., min(self.size.x, pos.x)), max(0., min(self.size.y, pos.y)) if self.top_down else pos.y)
        if bounded != pos:
            enemy.body.transform.position = bounded
            if spec.behavior == "patrol":
                enemy.direction *= -1
        if spec.destination is not None:
            self._escort_arrival(enemy, player)

    def _strike(self, origin: Vec2, path: str | None, projectile: bool) -> None:
        damage = self.spec.projectile_damage if projectile else self.spec.melee_damage
        if self.player_systems is not None:
            if not self.player_systems.allow_attack():
                return
            damage = self.player_systems.attack_damage(damage)
        move = "projectile" if projectile else "melee"
        self._attack_noise = True
        self.cooldown = self.spec.cooldown
        self.emit("attack.started", self.player_id, target=self.player_id, amount=0, attack=move, sourceActor=self.player_id)
        angle = degrees(atan2(self.direction.y, self.direction.x))
        if projectile:
            self.shot_count += 1
            sprite = combat_sprite("projectile", layer=self.player.layer + 2, position=origin)
            sprite.transform.rotation_degrees = angle
            self._apply_graphic("@projectile", sprite)
            self.scene.add(sprite)
            shot = _Shot(f"shot-{self.shot_count}", sprite, self.direction, damage, path=path)
            self.shots.append(shot)
            self.emit("projectile.spawned", self.player_id, projectile=shot.id, owner=self.player_id)
            return
        self.swing.transform.position = origin + self.direction * (_REACH * .5)
        self.swing.transform.rotation_degrees = angle
        self.swing.visible, self.swing_time = True, .13
        hit = False
        for enemy in self.hostiles:
            delta = enemy.position - origin
            forward = delta.x * self.direction.x + delta.y * self.direction.y
            lateral = abs(delta.x * self.direction.y - delta.y * self.direction.x)
            if (enemy.health and self.enabled(enemy.spec.id) and enemy.spec.path in (None, path) and -2 <= forward <= _REACH + _SIZE / 2
                    and lateral <= 12 + _SIZE / 2 and self._sight(origin, enemy.position, path)):
                self._damage_enemy(enemy, damage, move, self.direction)
                hit = True
        if not hit:
            self.emit("attack.missed", self.player_id, target=self.player_id, amount=0, attack=move, sourceActor=self.player_id)

    def _damage_enemy(self, enemy: RoomEnemy, damage: float, move: str, direction: Vec2) -> None:
        target = enemy.spec.id
        amount = min(enemy.health, damage)
        enemy.health -= amount
        enemy.flash = .14
        data = dict(target=target, amount=amount, attack=move, sourceActor=self.player_id)
        self.emit("attack.hit", self.player_id, **data)
        self.emit("damage.dealt", self.player_id, **data)
        self.emit("damage.received", target, **data)
        if self.health_changed:
            self.health_changed(target, enemy.health + amount, enemy.health)
        if self.spec.knockback:
            self.world.move_and_slide(enemy.body, direction * self.spec.knockback)
        if not enemy.health:
            self.emit("actor.defeated", target, target=target, amount=amount)
            self.emit("enemy.defeated", target, actor=self.player_id)

    def _projectiles(self, seconds: float) -> None:
        for shot in tuple(self.shots):
            start = shot.sprite.transform.position
            distance = min(shot.remaining, _SHOT_SPEED * seconds)
            travel = shot.direction * distance
            wall = self.world.raycast(start, shot.direction, max_distance=distance, layers=2,
                                      scope=shot.path, include_sensors=False)
            nearest = wall.distance if wall else distance
            target = None
            for enemy in self.hostiles:
                if not enemy.health or not self.enabled(enemy.spec.id) or enemy.spec.path not in (None, shot.path):
                    continue
                point = enemy.position
                fraction = _segment_hit(start.x, start.y, travel, CombatBox(point.x-_SIZE/2, point.y-_SIZE/2, _SIZE, _SIZE))
                if fraction is not None and (fraction * distance < nearest or (fraction * distance == nearest and not wall and target is None)):
                    target, nearest = enemy, fraction * distance
            shot.sprite.transform.position = start + shot.direction * nearest
            shot.remaining -= distance
            if target:
                self._damage_enemy(target, shot.damage, "projectile", shot.direction)
                self.emit("projectile.hit", self.player_id, projectile=shot.id, owner=self.player_id, target=target.spec.id)
            if target or wall or shot.remaining <= 0:
                if not target:
                    self.emit("projectile.expired", self.player_id, projectile=shot.id, owner=self.player_id)
                self.scene.remove(shot.sprite)
                self.shots.remove(shot)

    def _update_guard(self, seconds: float, controls: Controls) -> None:
        spec = self.spec.guard
        if spec is None:
            return
        held = controls.action_held("combat.guard")
        locked = self.guard_lock > 0
        self.guard_lock = max(0., self.guard_lock - seconds)
        if locked and not self.guard_lock:
            self.guard_strength = spec.capacity
        self.guarding = held and self.guard_lock == 0
        if not self.guarding:
            self.parry_left = 0.
        if self.guarding and not self.guard_held:
            self.parry_left = spec.parry_window
        if not held and not self.guard_lock:
            self.guard_strength = min(spec.capacity, self.guard_strength + spec.regeneration * seconds)
        self.guard_held = held

    def _defend(self, enemy: RoomEnemy, move: str, impact_time: float) -> float:
        incoming = enemy.spec.damage
        spec = self.spec.guard
        if not spec or not self.guarding:
            return incoming
        fields = dict(target=self.player_id, attack=move, sourceActor=enemy.spec.id)
        if self.parry_left > impact_time:
            self.parry_left = 0.
            self.emit("damage.parried", self.player_id, amount=incoming, **fields)
            return 0.
        absorbed = min(self.guard_strength, incoming * spec.reduction)
        if absorbed:
            self.guard_strength -= absorbed
            self.emit("damage.blocked", self.player_id, amount=absorbed, **fields)
        if self.guard_strength == 0:
            self.guarding, self.guard_lock = False, spec.break_duration
            self.emit("guard.broken", self.player_id, target=self.player_id, amount=absorbed)
        return incoming - absorbed

    def _attack_window(self, enemy: RoomEnemy, seconds: float, in_range: bool, vulnerable: bool,
                       recovered: list[RoomEnemy]) -> float | None:
        attack = self.spec.telegraph
        if attack is None:
            return 0. if in_range and vulnerable else None
        fields = dict(target=self.player_id, attack="telegraph", sourceActor=enemy.spec.id)
        if enemy.attack_time is None:
            if not in_range:
                return None
            enemy.attack_time, enemy.attack_hit = 0., False
            self.emit("attack.started", enemy.spec.id, amount=0., **fields)
        before = enemy.attack_time
        elapsed = before + seconds
        close = attack.windup + attack.active
        hits = in_range and vulnerable and not enemy.attack_hit and elapsed >= attack.windup and before < close
        if hits:
            enemy.attack_hit = True
            self.emit("attack.hit", enemy.spec.id, amount=enemy.spec.damage, **fields)
        if before < close <= elapsed and not enemy.attack_hit:
            self.emit("attack.missed", enemy.spec.id, amount=0., **fields)
        if elapsed >= close + attack.recovery:
            enemy.attack_time = None
            recovered.append(enemy)
        else:
            enemy.attack_time = elapsed
        return max(0., attack.windup - before) if hits else None

    def step(self, seconds: float, controls: Controls, body: CharacterController2D, half: Vec2, *,
             facing: str, spawn: Vec2, path: str | None = None) -> None:
        self._active_path = path
        self._attack_noise = False
        if not self.started:
            self.started = True
            if self.hostiles and not self.cleared:
                self.emit("wave.started", id=str(self.wave))
        self.swing_time = max(0., self.swing_time - seconds)
        self.swing.visible = self.swing_time > 0
        self.cooldown = max(0., self.cooldown - seconds)
        self.invulnerability = max(0., self.invulnerability - seconds)
        if self.dead:
            self.respawn -= seconds
            body.teleport(spawn)
            if self.respawn <= 0:
                self.health, self.dead, self.invulnerability = self.spec.health, False, 1.
                if self.spec.guard:
                    self.guard_strength = self.spec.guard.capacity
                    self.guard_lock = self.parry_left = 0.
                    self.guarding = self.guard_held = False
                self.player.visible = True
                if self.player_systems is not None:
                    self.player_systems.reset()
                if self.health_changed:
                    self.health_changed(self.player_id, 0., self.health)
                self.emit("player.respawned", self.player_id)
            self._draw(controls)
            return
        self._player_tick(seconds, controls, body.position)
        if self.dead:
            self._draw(controls)
            return
        if self.top_down:
            velocity = body.velocity
            length = hypot(velocity.x, velocity.y)
            if length > 1:
                self.direction = velocity * (1 / length)
        else:
            self.direction = Vec2(-1 if facing == "left" else 1, 0)
        self._update_guard(seconds, controls)
        if self.cooldown == 0 and not self.guarding:
            if self.spec.melee_damage and controls.action_held("combat.melee"):
                self._strike(body.position, path, False)
            elif self.spec.projectile_damage and controls.action_held("combat.projectile"):
                self._strike(body.position, path, True)
        self._projectiles(seconds)
        self._perceive(seconds, controls, body, path)
        recovered: list[RoomEnemy] = []
        for enemy in self.enemies:
            if not enemy.health or not self.enabled(enemy.spec.id) or enemy.spec.path not in (None, path):
                continue
            self._move_enemy(enemy, body.position, seconds)
            enemy.flash = max(0., enemy.flash - seconds)
            if enemy.spec.friendly or not enemy.spec.damage:
                continue
            delta = body.position - enemy.position
            reach = self.spec.telegraph.reach if self.spec.telegraph else _SIZE / 2
            close = (abs(delta.x) <= half.x + reach and abs(delta.y) <= half.y + (reach if self.top_down else _SIZE / 2)
                     and (not enemy.spec.perception or enemy.senses.mode == "alert")
                     and self._sight(enemy.position, body.position, path))
            impact_time = self._attack_window(enemy, seconds, close, not self.invulnerability and body.dodge_direction is None,
                                              recovered)
            if impact_time is None:
                continue
            move = "telegraph" if self.spec.telegraph else "contact"
            damage = self._defend(enemy, move, impact_time)
            if not self.spec.telegraph:
                self.invulnerability = .75
            if not damage:
                continue
            self._hurt(damage, move, source=enemy.spec.id)
            if self.player_systems is not None and not self.dead:
                for effect in self.player_systems.spec.effects:
                    if effect.trigger == "hit":
                        self.player_systems.apply_effect(effect.id)
            if self.spec.knockback:
                length = hypot(delta.x, delta.y) if self.top_down else abs(delta.x)
                push = (delta if self.top_down else Vec2(delta.x, 0)) * (1 / length) if length else self.direction * -1
                self.world.move_and_slide(body.collider, push * self.spec.knockback)
            if self.dead:
                break
        for attacker in recovered:
            self.emit("attack.recovered", attacker.spec.id, target=self.player_id, amount=0.,
                      attack="telegraph", sourceActor=attacker.spec.id)
        self.parry_left = max(0., self.parry_left - seconds)
        if self.hostiles and not self.cleared and not any(enemy.health for enemy in self.hostiles):
            self.cleared, self.wave_wait = True, self.spec.wave_delay
            self.emit("wave.cleared", id=str(self.wave))
            if self.wave == self.spec.waves:
                self.emit("encounter.cleared", id="room-combat")
        elif self.cleared and self.wave < self.spec.waves:
            self.wave_wait -= seconds
            if self.wave_wait <= 0:
                self.wave += 1
                self.cleared = False
                for enemy in self.hostiles:
                    enemy.health, enemy.vertical_speed, enemy.flash = enemy.spec.health, 0., 0.
                    enemy.senses = PerceptionState()
                    enemy.attack_time, enemy.attack_hit = None, False
                    enemy.body.transform.position = enemy.spec.position
                    enemy.direction = 1
                self.emit("wave.started", id=str(self.wave))
        self._draw(controls)
