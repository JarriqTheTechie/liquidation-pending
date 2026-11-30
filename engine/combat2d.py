"""Data-authored, fixed-tick combat between two side-view fighters."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from math import ceil, isfinite
from types import MappingProxyType
from typing import Literal

from .character2d import PlatformerController2D
from .collision2d import Box2D, Circle2D, CollisionWorld2D
from .combat_timeline import COMBAT_HZ, CombatTimeline, TimelineBox, TimelineSegment
from .world2d import Vec2

type MoveKind = Literal["melee", "projectile", "throw"]
type Strike = Literal["light", "heavy"]
type Cancel = Literal["light", "heavy", "special"]
type GuardLevel = Literal["mid", "low", "high"]
type Winner = Literal["player", "rival", "draw"]

def _object(data: object, label: str) -> dict[str, object]:
    if not isinstance(data, dict) or any(not isinstance(key, str) for key in data):
        raise ValueError(f"{label} must be an object")
    return data


def _text(data: object, label: str) -> str:
    if not isinstance(data, str) or not data.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return data


def _number(data: object, label: str, minimum: float = 0., *, positive: bool = False) -> float:
    value = float("nan")
    if isinstance(data, (float, int)) and not isinstance(data, bool):
        try:
            value = float(data)
        except OverflowError:
            pass
    if isfinite(value) and value >= minimum and (not positive or value > 0):
        return value
    limit = "positive" if positive else f"at least {minimum:g}"
    raise ValueError(f"{label} must be finite and {limit}")


@dataclass(frozen=True, slots=True)
class MoveSpec:
    """An attack with seconds for timing and world pixels for its contact area."""

    id: str
    name: str
    kind: MoveKind = "melee"
    damage: float = 12.
    startup: float = .11
    active: float = .09
    recovery: float = .23
    reach: float = 48.
    height: float = 32.
    offset: float = 7.
    offset_y: float = 0.
    knockback: float = 155.
    stun: float = .19
    energy: float = 0.
    speed: float = 425.
    lifetime: float = .9
    clip: str = ""
    launch_y: float | None = None
    links: Mapping[Strike, str] = field(default_factory=dict)
    guard_level: GuardLevel = "mid"
    block_stun: float = .12
    meter_cost: float = 0.
    meter_gain: float = 10.
    cancels: Mapping[Cancel, str] = field(default_factory=dict)
    cancel_start: float | None = None
    cancel_end: float | None = None
    carry_momentum: bool = False
    timeline: CombatTimeline | None = None

    def __post_init__(self) -> None:
        _text(self.id, "Move ID")
        _text(self.name, f"{self.id}: name")
        if self.kind not in ("melee", "projectile", "throw"):
            raise ValueError(f"{self.id}: move kind must be melee, projectile or throw")
        if self.guard_level not in ("mid", "low", "high"):
            raise ValueError(f"{self.id}: guardLevel must be mid, low or high")
        if self.timeline is not None:
            if not self.clip:
                raise ValueError(f"{self.id}: a timeline requires an animation clip")
            object.__setattr__(self, "startup", self.timeline.startup)
            object.__setattr__(self, "active", self.timeline.active)
            object.__setattr__(self, "recovery", self.timeline.recovery)
        for name in ("damage", "startup", "recovery", "knockback", "stun", "energy", "block_stun", "meter_cost", "meter_gain"):
            _number(getattr(self, name), f"{self.id}: {name}")
        for name in ("active", "reach", "height", "speed", "lifetime"):
            _number(getattr(self, name), f"{self.id}: {name}", positive=True)
        _number(self.offset, f"{self.id}: offset", -float("inf"))
        _number(self.offset_y, f"{self.id}: offsetY", -float("inf"))
        _number(self.duration, f"{self.id}: duration", positive=True)
        if not isinstance(self.clip, str):
            raise ValueError(f"{self.id}: clip must be a string")
        if self.launch_y is not None:
            _number(self.launch_y, f"{self.id}: launchY")
        if self.cancel_start is not None:
            _number(self.cancel_start, f"{self.id}: cancelStart")
        if self.cancel_end is not None:
            _number(self.cancel_end, f"{self.id}: cancelEnd")
        early, late = self.cancel_window
        if not self.startup <= early <= late <= self.duration:
            raise ValueError(f"{self.id}: cancel window must be within the active and recovery phases")
        if type(self.carry_momentum) is not bool:
            raise ValueError(f"{self.id}: carryMomentum must be a boolean")
        for strike, move in self.links.items():
            if strike not in ("light", "heavy") or self.kind != "melee":
                raise ValueError(f"{self.id}: links must bind light or heavy on a melee move")
            _text(move, f"{self.id}: {strike} link")
        object.__setattr__(self, "links", MappingProxyType(dict(self.links)))
        for action, move in self.cancels.items():
            if action not in ("light", "heavy", "special"):
                raise ValueError(f"{self.id}: cancels must bind light, heavy or special")
            _text(move, f"{self.id}: {action} cancel")
        object.__setattr__(self, "cancels", MappingProxyType(dict(self.cancels)))

    @property
    def duration(self) -> float:
        return self.startup + self.active + self.recovery

    @property
    def cancel_window(self) -> tuple[float, float]:
        return (self.startup + self.active if self.cancel_start is None else self.cancel_start,
                self.duration if self.cancel_end is None else self.cancel_end)

    @classmethod
    def read(cls, identity: str, data: object) -> MoveSpec:
        row = _object(data, f"Move {identity!r}")
        kind = row.get("kind", "melee")
        if kind not in ("melee", "projectile", "throw"):
            raise ValueError(f"{identity}: move kind must be melee, projectile or throw")
        guard_level = row.get("guardLevel", "mid")
        if guard_level not in ("mid", "low", "high"):
            raise ValueError(f"{identity}: guardLevel must be mid, low or high")
        clip = row.get("clip", "")
        if not isinstance(clip, str):
            raise ValueError(f"{identity}: clip must be a string")
        numeric = {}
        fields = {
            "damage": "damage", "startup": "startup", "active": "active", "recovery": "recovery",
            "reach": "reach", "height": "height", "offset": "offset", "offsetY": "offset_y",
            "knockback": "knockback", "stun": "stun", "energy": "energy", "speed": "speed", "lifetime": "lifetime",
            "launchY": "launch_y", "blockStun": "block_stun", "meterCost": "meter_cost", "meterGain": "meter_gain",
            "cancelStart": "cancel_start", "cancelEnd": "cancel_end",
        }
        for key, name in fields.items():
            if key in row:
                numeric[name] = _number(row[key], f"{identity}: {key}", -float("inf") if key.startswith("offset") else 0.)
        raw_links = _object(row.get("links", {}), f"{identity}: links")
        if raw_links.keys() - {"light", "heavy"}:
            raise ValueError(f"{identity}: links must use light or heavy")
        links: dict[Strike, str] = {}
        for strike in ("light", "heavy"):
            if strike in raw_links:
                links[strike] = _text(raw_links[strike], f"{identity}: {strike} link")
        raw_cancels = _object(row.get("cancels", {}), f"{identity}: cancels")
        if raw_cancels.keys() - {"light", "heavy", "special"}:
            raise ValueError(f"{identity}: cancels must use light, heavy or special")
        cancels: dict[Cancel, str] = {}
        for strike_name in ("light", "heavy", "special"):
            if strike_name in raw_cancels:
                cancels[strike_name] = _text(raw_cancels[strike_name], f"{identity}: {strike_name} cancel")
        carry_momentum = row.get("carryMomentum", False)
        if type(carry_momentum) is not bool:
            raise ValueError(f"{identity}: carryMomentum must be a boolean")
        return cls(identity, _text(row.get("name", identity), f"{identity}: name"),
                   "throw" if kind == "throw" else "projectile" if kind == "projectile" else "melee",
                   clip=clip, links=links, guard_level=("low" if guard_level == "low" else "high" if guard_level == "high"
                                                      else "mid"), cancels=cancels, carry_momentum=carry_momentum,
                   timeline=CombatTimeline.read(row["timeline"], identity) if "timeline" in row else None, **numeric)


@dataclass(frozen=True, slots=True)
class FighterSpec:
    """A moveset shared by player- and AI-controlled fighters."""

    id: str
    name: str
    health: float = 100.
    energy: float = 100.
    energy_regen: float = 12.
    guard_scale: float = .2
    evade_time: float = .15
    evade_cooldown: float = .62
    moves: Mapping[str, MoveSpec] = field(default_factory=dict)
    combo: tuple[str, ...] = ()
    air: str = ""
    projectile: str = ""
    special: str = ""
    heavy: str = ""
    air_heavy: str = ""
    juggle_limit: int = 3
    throw: str = ""
    low: str = ""
    meter: float = 100.
    starting_meter: float = 0.

    def __post_init__(self) -> None:
        _text(self.id, "Fighter ID")
        _text(self.name, f"{self.id}: name")
        _number(self.health, f"{self.id}: health", positive=True)
        for name in ("energy", "energy_regen", "guard_scale", "evade_time", "evade_cooldown"):
            _number(getattr(self, name), f"{self.id}: {name}")
        if self.guard_scale > 1:
            raise ValueError(f"{self.id}: guardScale must be between 0 and 1")
        if self.evade_cooldown < self.evade_time:
            raise ValueError(f"{self.id}: evadeCooldown must cover the evade window")
        _number(self.meter, f"{self.id}: meter", positive=True)
        _number(self.starting_meter, f"{self.id}: startingMeter")
        if self.starting_meter > self.meter:
            raise ValueError(f"{self.id}: startingMeter cannot exceed meter")
        if any(key != move.id for key, move in self.moves.items()):
            raise ValueError(f"{self.id}: move IDs must match their keys")
        object.__setattr__(self, "moves", MappingProxyType(dict(self.moves)))
        links = tuple(move_id for move in self.moves.values() for move_id in move.links.values())
        melee = (*self.combo, self.air, self.heavy, self.air_heavy, self.low, *links)
        cancels = tuple(move_id for move in self.moves.values() for move_id in move.cancels.values())
        for move_id in (*melee, self.projectile, self.special, self.throw, *cancels):
            if move_id and move_id not in self.moves:
                raise ValueError(f"{self.id}: unknown move {move_id!r}")
        for move_id in melee:
            if move_id and self.moves[move_id].kind != "melee":
                raise ValueError(f"{self.id}: combo, air, heavy and linked moves must be melee")
        if type(self.juggle_limit) is not int or self.juggle_limit < 0:
            raise ValueError(f"{self.id}: juggleLimit must be a nonnegative integer")
        if self.projectile and self.moves[self.projectile].kind != "projectile":
            raise ValueError(f"{self.id}: projectile move must launch a projectile")
        if self.throw and self.moves[self.throw].kind != "throw":
            raise ValueError(f"{self.id}: throw slot must bind a throw")
        if any(not move_id for move_id in self.combo):
            raise ValueError(f"{self.id}: the combo contains a blank move ID")

    @classmethod
    def read(cls, identity: str, data: object) -> FighterSpec:
        row = _object(data, f"Fighter {identity!r}")
        moves = {key: MoveSpec.read(key, move) for key, move in
                 _object(row.get("moves", {}), f"{identity}: moves").items()}
        combo = row.get("combo", [])
        if not isinstance(combo, list):
            raise ValueError(f"{identity}: combo must be an array of move IDs")
        slots = {}
        for key, name in (("air", "air"), ("projectile", "projectile"), ("special", "special"),
                          ("heavy", "heavy"), ("airHeavy", "air_heavy"), ("throw", "throw"), ("low", "low")):
            value = row.get(key, "")
            if not isinstance(value, str):
                raise ValueError(f"{identity}: {key} must be a move ID")
            slots[name] = value
        fields = {
            "health": "health", "energy": "energy", "energyRegen": "energy_regen", "guardScale": "guard_scale",
            "evadeTime": "evade_time", "evadeCooldown": "evade_cooldown", "meter": "meter",
            "startingMeter": "starting_meter",
        }
        numeric = {name: _number(row[key], f"{identity}: {key}") for key, name in fields.items() if key in row}
        juggle_limit = row.get("juggleLimit", 3)
        if type(juggle_limit) is not int or juggle_limit < 0:
            raise ValueError(f"{identity}: juggleLimit must be a nonnegative integer")
        return cls(identity, _text(row.get("name", identity), f"{identity}: name"), moves=moves,
                   combo=tuple(_text(move, f"{identity}: combo move") for move in combo),
                   air=slots["air"], projectile=slots["projectile"], special=slots["special"],
                   heavy=slots["heavy"], air_heavy=slots["air_heavy"], juggle_limit=juggle_limit,
                   throw=slots["throw"], low=slots["low"], **numeric)


@dataclass(frozen=True, slots=True)
class CombatInput:
    """A single tick's inputs. Both strikes, projectile, special and evade are press edges."""

    horizontal: float = 0.
    jump_pressed: bool = False
    jump_held: bool = False
    attack: bool = False
    projectile: bool = False
    special: bool = False
    guard: bool = False
    evade: bool = False
    heavy: bool = False
    crouch: bool = False
    dash: bool = False
    throw: bool = False
    practice_move: str = ""


@dataclass(frozen=True, slots=True)
class CombatEvent:
    name: str
    source: str
    target: str = ""
    move: str = ""
    amount: float = 0.
    position: Vec2 = Vec2()
    projectile: int = 0


@dataclass(frozen=True, slots=True)
class CombatBox:
    x: float
    y: float
    width: float
    height: float

    def overlaps(self, other: CombatBox) -> bool:
        return (self.x < other.x + other.width and other.x < self.x + self.width
                and self.y < other.y + other.height and other.y < self.y + self.height)


@dataclass(frozen=True, slots=True)
class ContactFrameData:
    move: str
    phase_frames: tuple[int, int, int]
    result: Literal["hit", "block"]
    advantage: int


@dataclass(slots=True)
class _Attack:
    move: MoveSpec
    combo_step: int = -1
    elapsed: float = 0.
    processed: bool = False
    connected: bool = False
    confirmed: bool = False
    buffered: tuple[str, int] | None = None
    cancel: str = ""
    segment: TimelineSegment | None = None


@dataclass(slots=True)
class Fighter:
    id: str
    controller: PlatformerController2D
    spec: FighterSpec
    facing: int = 1
    health: float = field(init=False)
    energy: float = field(init=False)
    meter: float = field(init=False)
    guarding: bool = field(init=False, default=False)
    crouching: bool = field(init=False, default=False)
    stunned: float = field(init=False, default=0.)
    block_stun: float = field(init=False, default=0.)
    evading: float = field(init=False, default=0.)
    dash_remaining: float = field(init=False, default=0.)
    juggle_hits: int | None = field(init=False, default=None)
    landing_recovery: float = field(init=False, default=0.)
    combo_hits: int = field(init=False, default=0)
    attack_serial: int = field(init=False, default=0)
    last_contact: ContactFrameData | None = field(init=False, default=None)
    _combo_time: float = field(init=False, default=0.)
    _evade_cooldown: float = field(init=False, default=0.)
    _attack: _Attack | None = field(init=False, default=None)
    _juggle_capped: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        _text(self.id, "Combat actor ID")
        if self.facing not in (-1, 1):
            raise ValueError("Facing must be -1 or 1")
        self.health = self.spec.health
        self.energy = self.spec.energy
        self.meter = self.spec.starting_meter

    @property
    def position(self) -> Vec2:
        return self.controller.position

    @property
    def move(self) -> MoveSpec | None:
        return self._attack.move if self._attack else None

    @property
    def attack_elapsed(self) -> float:
        return self._attack.elapsed if self._attack else 0.

    @property
    def pose_segment(self) -> TimelineSegment | None:
        if (attack := self._attack) and (timeline := attack.move.timeline):
            return attack.segment or timeline.at_seconds(attack.elapsed)
        return None

    @property
    def clip(self) -> str:
        if self.health <= 0:
            return "defeat"
        if self.stunned > 0:
            return "hit"
        if self.evading > 0:
            return "evade"
        if self._attack:
            move = self._attack.move
            return move.clip or ("throw" if move.kind == "projectile" else "attack")
        if self.guarding:
            return "crouch-guard" if self.crouching else "guard"
        if self.crouching and self.controller.grounded:
            return "crouch"
        if self.dash_remaining:
            return "dash"
        if not self.controller.grounded:
            return "jump"
        return "walk" if abs(self.controller.velocity.x) > 5 else "idle"

    @property
    def hurtbox(self) -> CombatBox:
        collider = self.controller.collider
        shape = collider.shape
        transform = collider.transform
        position = self.position
        if isinstance(shape, Box2D):
            x = transform.transform_point(Vec2(shape.width / 2, 0.)) - position
            y = transform.transform_point(Vec2(0., shape.height / 2)) - position
            half_x, half_y = abs(x.x) + abs(y.x), abs(x.y) + abs(y.y)
        elif isinstance(shape, Circle2D):
            x = transform.transform_point(Vec2(shape.radius, 0.)) - position
            y = transform.transform_point(Vec2(0., shape.radius)) - position
            half_x, half_y = (x.x ** 2 + y.x ** 2) ** .5, (x.y ** 2 + y.y ** 2) ** .5
        else:
            raise TypeError("Combat fighters need box or circle colliders")
        return CombatBox(position.x - half_x, position.y - half_y, 2 * half_x, 2 * half_y)

    def _melee_box(self, move: MoveSpec) -> CombatBox:
        center = self.position
        x = center.x + self.facing * move.offset
        return CombatBox(x if self.facing > 0 else x - move.reach,
                         center.y + move.offset_y - move.height / 2, move.reach, move.height)

    def _timeline_boxes(self, boxes: tuple[TimelineBox, ...]) -> tuple[CombatBox, ...]:
        center = self.position
        return tuple(CombatBox(center.x + (box.x if self.facing > 0 else -box.x - box.width),
                               center.y + box.y, box.width, box.height) for box in boxes)

    @property
    def hurtboxes(self) -> tuple[CombatBox, ...]:
        attack = self._attack
        if attack and (segment := self.pose_segment):
            boxes = segment.hurtboxes
            if boxes is not None:
                return self._timeline_boxes(boxes)
        base = self.hurtbox
        if self.crouching and self.controller.grounded:
            return (CombatBox(base.x, base.y + base.height * .33, base.width, base.height * .67),)
        return (base,)

    def _strike_boxes(self, move: MoveSpec, segment: TimelineSegment | None = None) -> tuple[CombatBox, ...]:
        return self._timeline_boxes(segment.hitboxes) if segment else (self._melee_box(move),)

    @property
    def active_hitboxes(self) -> tuple[CombatBox, ...]:
        attack = self._attack
        if attack and attack.move.kind != "projectile":
            move, elapsed = attack.move, attack.elapsed
            segment = self.pose_segment
            if segment:
                return self._strike_boxes(move, segment) if segment.phase == "active" else ()
            if move.startup <= elapsed < move.startup + move.active:
                return self._strike_boxes(move)
        return ()

    @property
    def active_hitbox(self) -> CombatBox | None:
        return next(iter(self.active_hitboxes), None)


@dataclass(slots=True)
class Projectile:
    id: int
    position: Vec2
    facing: int
    owner: str
    move: MoveSpec
    remaining: float
    hitstop: int = 0
    attack_serial: int = 0


@dataclass(frozen=True, slots=True)
class _Impact:
    source: Fighter
    target: Fighter
    move: MoveSpec
    facing: int
    position: Vec2
    projectile: int = 0
    hitstop: int = 0
    attack_serial: int = 0


def _segment_hit(x: float, y: float, travel: Vec2, box: CombatBox) -> float | None:
    """Return the first fraction of the segment inside an axis-aligned box."""
    start, end = 0., 1.
    for origin, delta, lower, upper in ((x, travel.x, box.x, box.x + box.width),
                                        (y, travel.y, box.y, box.y + box.height)):
        if delta == 0:
            if not lower <= origin <= upper:
                return None
            continue
        entry, exit = (lower - origin) / delta, (upper - origin) / delta
        start, end = max(start, min(entry, exit)), min(end, max(entry, exit))
        if start > end:
            return None
    return start


class ArenaCombat:
    """Simulate one duel using the scene's existing platformer bodies and solid terrain."""

    def __init__(self, player: Fighter, rival: Fighter, world: CollisionWorld2D, *,
                 ai: bool = True, terrain_layers: int = 2, platform_fighter: bool = False,
                 grounded: bool = False) -> None:
        if player.id == rival.id or player.controller.collider is rival.controller.collider:
            raise ValueError("An arena needs two distinct fighters")
        if player.controller.world is not world or rival.controller.world is not world:
            raise ValueError("Both fighters must use the arena's collision world")
        self.player, self.rival, self.world = player, rival, world
        self.ai = ai
        self.platform_fighter = platform_fighter
        self.grounded = grounded
        self.terrain_layers = terrain_layers
        self.winner: Winner | None = None
        self.projectiles: list[Projectile] = []
        self._next_projectile = 1
        self._reaction = 0.
        self._ai_turn = 0
        self._ai_guard = 0.
        self._events: list[CombatEvent] = []
        self.hitstop = 0.
        self.advanced = 0.

    def reset_fallen(self, fighter: Fighter, position: Vec2) -> None:
        fighter.controller.teleport(position)
        fighter.guarding = fighter.crouching = False
        fighter.stunned = fighter.evading = fighter.landing_recovery = fighter.block_stun = fighter.dash_remaining = 0.
        fighter.juggle_hits = None
        fighter._juggle_capped = False
        fighter._attack = None

    def reset_round(self, player_position: Vec2, rival_position: Vec2) -> None:
        self.winner = None
        self.projectiles.clear()
        self.hitstop = self._reaction = self._ai_guard = 0.
        self.advanced = 0.
        self._ai_turn = 0
        for fighter, position in ((self.player, player_position), (self.rival, rival_position)):
            self.reset_fallen(fighter, position)
            fighter.health, fighter.energy = fighter.spec.health, fighter.spec.energy
            fighter.combo_hits = 0
            fighter._combo_time = fighter._evade_cooldown = 0.
            fighter.last_contact = None
        self.player.facing = 1 if self.player.position.x <= self.rival.position.x else -1
        self.rival.facing = -self.player.facing

    def _emit(self, name: str, source: Fighter, target: Fighter | None = None, move: MoveSpec | None = None,
              *, position: Vec2 | None = None, amount: float = 0., projectile: int = 0) -> None:
        self._events.append(CombatEvent(name, source.id, target.id if target else "", move.id if move else "",
                                        amount, source.position if position is None else position, projectile))

    def _wall_distance(self, origin: Vec2, facing: int, distance: float) -> float | None:
        if distance <= 0 or not self.terrain_layers:
            return None
        hit = self.world.raycast(origin, Vec2(facing, 0.), max_distance=distance,
                                 layers=self.terrain_layers, include_sensors=False)
        return hit.distance if hit else None

    def _separate_fighters(self, previous: dict[str, Vec2]) -> None:
        left, right = self.player, self.rival
        if previous[left.id].x > previous[right.id].x:
            left, right = right, left
        first, second = left.hurtbox, right.hurtbox
        if first.y >= second.y + second.height or second.y >= first.y + first.height:
            return
        gap = first.x + first.width - second.x
        if gap <= 0.:
            return
        left_move = left.controller._separate_horizontally(-gap / 2)
        right_move = right.controller._separate_horizontally(gap + left_move)
        left.controller._separate_horizontally(min(0., -gap - left_move + right_move))

    def _start(self, fighter: Fighter, move_id: str, combo_step: int = -1) -> bool:
        if not move_id:
            return False
        move = fighter.spec.moves[move_id]
        if fighter.energy < move.energy or (self.grounded and fighter.meter < move.meter_cost):
            return False
        fighter.energy -= move.energy
        if self.grounded:
            fighter.meter -= move.meter_cost
        fighter.guarding = False
        fighter._attack = _Attack(move, combo_step)
        fighter.attack_serial += 1
        self._emit("attack.started", fighter, move=move)
        return True

    def _interrupt(self, fighter: Fighter, source: Fighter) -> None:
        if attack := fighter._attack:
            fighter._attack = None
            self._emit("attack.interrupted", fighter, source, attack.move)

    def _opening_move(self, fighter: Fighter, controls: CombatInput) -> tuple[str, int]:
        spec = fighter.spec
        if controls.practice_move in spec.moves:
            return controls.practice_move, spec.combo.index(controls.practice_move) if controls.practice_move in spec.combo else -1
        on_floor = fighter.controller.grounded
        if self.grounded and controls.throw and on_floor and spec.throw:
            return spec.throw, -1
        if controls.special:
            return spec.special, -1
        if controls.projectile:
            return spec.projectile, -1
        if controls.heavy and (spec.heavy or (not on_floor and spec.air_heavy)):
            return spec.heavy if on_floor else spec.air_heavy or spec.heavy, -1
        if controls.attack:
            if self.grounded and fighter.crouching and spec.low:
                return spec.low, -1
            if not on_floor and spec.air:
                return spec.air, -1
            if spec.combo:
                return spec.combo[0], 0
        return "", -1

    def _prepare(self, fighter: Fighter, opponent: Fighter, controls: CombatInput, seconds: float,
                 previous: dict[str, Vec2]) -> None:
        spec = fighter.spec
        fighter.stunned = max(0., fighter.stunned - seconds)
        fighter.evading = max(0., fighter.evading - seconds)
        fighter.dash_remaining = max(0., fighter.dash_remaining - seconds)
        fighter.block_stun = max(0., fighter.block_stun - seconds)
        fighter.landing_recovery = max(0., fighter.landing_recovery - seconds)
        fighter._evade_cooldown = max(0., fighter._evade_cooldown - seconds)
        fighter._combo_time = max(0., fighter._combo_time - seconds)
        if not fighter._combo_time:
            fighter.combo_hits = 0
        fighter.energy = min(spec.energy, fighter.energy + spec.energy_regen * seconds)
        fighter.guarding = fighter.block_stun > 0.
        locked = (fighter.stunned > 0 or fighter.evading > 0 or fighter.juggle_hits is not None
                  or fighter.landing_recovery > 0 or fighter.dash_remaining > 0 or fighter.block_stun > 0)
        if fighter.dash_remaining and fighter._attack is None and fighter.controller.grounded:
            move_id, combo_step = self._opening_move(fighter, controls)
            if move_id and spec.moves[move_id].carry_momentum and self._start(fighter, move_id, combo_step):
                fighter.dash_remaining = 0.
        if not locked and fighter._attack is None:
            difference = (previous[opponent.id].x - previous[fighter.id].x if self.grounded
                          else opponent.position.x - fighter.position.x)
            if difference:
                fighter.facing = 1 if difference > 0 else -1
            on_floor = fighter.controller.grounded
            if self.grounded:
                fighter.crouching = controls.crouch and on_floor
            if self.grounded and (controls.dash or controls.evade) and on_floor:
                axis = controls.horizontal or fighter.facing
                backwards = axis * fighter.facing < 0
                fighter.dash_remaining = .16 if backwards else .12
                speed = fighter.controller.settings.speed * (1.65 if backwards else 2.)
                fighter.controller.launch(Vec2(speed if axis > 0 else -speed, 0.))
                self._emit("actor.backstep" if backwards else "actor.dashed", fighter)
            elif not self.grounded and controls.evade and spec.evade_time > 0 and fighter._evade_cooldown == 0:
                fighter.evading = spec.evade_time
                fighter._evade_cooldown = spec.evade_cooldown
                axis = controls.horizontal or -fighter.facing
                speed = fighter.controller.settings.speed * 1.35
                fighter.controller.launch(Vec2(speed if axis > 0 else -speed, fighter.controller.velocity.y))
            elif (opening := self._opening_move(fighter, controls))[0]:
                self._start(fighter, *opening)
            elif (controls.guard and (not self.grounded or on_floor) or
                  self.grounded and on_floor and controls.horizontal * fighter.facing < -.25):
                fighter.guarding = True
        elif not locked and (attack := fighter._attack):
            strike: Cancel | None = ("special" if self.grounded and controls.special else "heavy" if controls.heavy
                                     else "light" if controls.attack else None)
            if strike is not None:
                early, late = attack.move.cancel_window
                buffer_start = attack.move.startup if attack.move.cancel_start is None else early
                if self.grounded and attack.elapsed < late and attack.elapsed + seconds >= buffer_start:
                    attack.cancel = attack.move.cancels.get(strike, "")
                if strike != "special":
                    if linked := attack.move.links.get(strike):
                        attack.buffered = (linked, -1)
                    elif strike == "light" and 0 <= attack.combo_step < len(spec.combo) - 1:
                        step = attack.combo_step + 1
                        attack.buffered = (spec.combo[step], step)
        if locked or fighter.evading > 0 or fighter.dash_remaining > 0:
            controller = fighter.controller
            velocity = controller.velocity
            gravity = controller.settings.gravity
            horizontal = max(0., abs(velocity.x) - controller.settings.air_acceleration * seconds * .3)
            controller.move(Vec2(horizontal if velocity.x >= 0 else -horizontal,
                                 min(controller.settings.max_fall_speed, velocity.y + gravity * seconds)), seconds)
            if fighter.juggle_hits is not None and controller.grounded:
                if fighter._juggle_capped:
                    fighter.landing_recovery = .24
                fighter.juggle_hits = None
                fighter._juggle_capped = False
            return
        if self.grounded and fighter.controller.grounded and (move := fighter.move) and not move.carry_momentum:
            fighter.controller.move(Vec2(0., fighter.controller.settings.gravity * seconds), seconds)
            return
        free = (fighter._attack is None and (not fighter.guarding or (self.grounded and not controls.guard))
                and not fighter.crouching)
        fighter.controller.step(seconds, horizontal=controls.horizontal if free else 0.,
                                jump_pressed=free and controls.jump_pressed, jump_held=controls.jump_held)

    def _advance_attack(self, source: Fighter, target: Fighter, before: float, impacts: list[_Impact],
                        spawn_times: dict[int, float]) -> None:
        attack = source._attack
        if attack is None:
            return
        move = attack.move
        active_segments: tuple[TimelineSegment | None, ...]
        if timeline := move.timeline:
            active_segments = tuple(segment for segment in timeline.crossed_seconds(before, attack.elapsed)
                                    if segment.phase == "active")
        else:
            active_segments = (None,) if attack.elapsed >= move.startup and before < move.startup + move.active else ()
        for segment in active_segments:
            if move.kind == "projectile" and not attack.processed:
                attack.processed = True
                shot = Projectile(self._next_projectile,
                                  source.position + Vec2(source.facing * move.offset, move.offset_y),
                                  source.facing, source.id, move, move.lifetime, segment.hitstop if segment else 0,
                                  source.attack_serial)
                self._next_projectile += 1
                self.projectiles.append(shot)
                spawn_times[shot.id] = max(0., attack.elapsed - max(move.startup, before))
                self._emit("projectile.spawned", source, target, move, position=shot.position, projectile=shot.id)
                attack.segment = segment
            elif move.kind != "projectile" and not attack.connected:
                if move.kind == "throw" and (not self.grounded or not source.controller.grounded
                                             or not target.controller.grounded or target.stunned > 0
                                             or target.block_stun > 0):
                    continue
                strike = next((hitbox for hitbox in source._strike_boxes(move, segment)
                               if any(hitbox.overlaps(hurtbox) for hurtbox in target.hurtboxes)), None)
                if strike is None:
                    continue
                y = strike.y + strike.height / 2
                difference = target.position.x - source.position.x
                if self._wall_distance(Vec2(source.position.x, y), 1 if difference > 0 else -1, abs(difference)) is None:
                    attack.connected = True
                    attack.segment = segment
                    impacts.append(_Impact(source, target, move, source.facing, target.position,
                                           hitstop=segment.hitstop if segment else 0, attack_serial=source.attack_serial))
        if attack.elapsed >= move.startup + move.active and move.kind != "projectile" and not attack.processed:
            attack.processed = True
            if not attack.connected:
                self._emit("attack.missed", source, target, move)

    def _finish_attack(self, source: Fighter, *, finalizing_timeline: bool = False) -> None:
        attack = source._attack
        if attack is None:
            return
        early, late = attack.move.cancel_window
        if not self.hitstop and attack.cancel and attack.confirmed and early <= attack.elapsed <= late:
            if self._start(source, attack.cancel):
                self._emit("attack.canceled", source, move=attack.move)
                return
            attack.cancel = ""
        if attack.elapsed + 1e-12 < attack.move.duration:
            return
        if attack.move.timeline and not finalizing_timeline:
            return
        self._emit("attack.recovered", source, move=attack.move)
        source._attack = None
        if attack.buffered and source.health > 0:
            self._start(source, *attack.buffered)

    def _advance_projectiles(self, seconds: float, previous: dict[str, Vec2], impacts: list[_Impact],
                             spawn_times: dict[int, float]) -> None:
        survivors = []
        for shot in self.projectiles:
            source, target = ((self.player, self.rival) if shot.owner == self.player.id else (self.rival, self.player))
            duration = min(spawn_times.get(shot.id, seconds), shot.remaining)
            move, radius = shot.move, shot.move.height / 2
            travel = Vec2(move.speed * duration * shot.facing, 0.)
            center = shot.position
            if shot.id in spawn_times:
                target_travel = Vec2()
            else:
                target_travel = target.position - previous[target.id]
            boxes = (CombatBox(body.x - radius - target_travel.x, body.y - radius - target_travel.y,
                              body.width + 2 * radius, body.height + 2 * radius) for body in target.hurtboxes)
            fraction = min((entry for box in boxes
                            if (entry := _segment_hit(center.x, center.y, travel - target_travel, box)) is not None),
                           default=None) if duration else None
            walls = (self._wall_distance(center + Vec2(0., dy), shot.facing, abs(travel.x))
                     for dy in (-radius, 0., radius))
            wall = min((distance for distance in walls if distance is not None), default=None)
            if fraction is not None and (wall is None or abs(travel.x) * fraction < wall):
                shot.position += travel * fraction
                self._emit("projectile.hit", source, target, move, position=shot.position, projectile=shot.id)
                impacts.append(_Impact(source, target, move, shot.facing, shot.position, shot.id, shot.hitstop,
                                       shot.attack_serial))
            elif wall is not None or duration >= shot.remaining:
                shot.position += Vec2(wall * shot.facing, 0.) if wall is not None else travel
                self._emit("projectile.expired", source, move=move, position=shot.position, projectile=shot.id)
                self._emit("attack.missed", source, target, move, position=shot.position, projectile=shot.id)
            else:
                shot.remaining -= duration
                shot.position += travel
                survivors.append(shot)
        self.projectiles[:] = survivors

    def _impact(self, impact: _Impact) -> None:
        source, target, move = impact.source, impact.target, impact.move
        position, projectile = impact.position, impact.projectile
        if target.health <= 0:
            return
        if target._juggle_capped or target.landing_recovery > 0:
            self._emit("juggle.denied", source, target, move, position=position)
            return
        if target.evading > 0:
            target.energy = min(target.spec.energy, target.energy + target.spec.energy * .1)
            if projectile == 0 and source.health > 0:
                self._interrupt(source, target)
                source.stunned = max(source.stunned, .26)
            self._emit("damage.parried", target, source, move, position=position, amount=move.damage,
                       projectile=projectile)
            return
        guarded = target.guarding and impact.facing == -target.facing and move.kind != "throw"
        if self.grounded:
            guarded = guarded and (move.guard_level == "mid" or (move.guard_level == "low") == target.crouching)
            source.meter = min(source.spec.meter, source.meter + move.meter_gain * (.5 if guarded else 1.))
            if move.kind == "throw":
                self._emit("throw.connected", source, target, move, position=position)
            if guarded:
                target.block_stun = max(target.block_stun, move.block_stun)
        self.hitstop = max(self.hitstop, impact.hitstop / COMBAT_HZ)
        attack = source._attack if source.attack_serial == impact.attack_serial else None
        if attack and attack.move is move:
            attack.confirmed = True
        remaining = max(0., move.duration - attack.elapsed) if attack else 0.
        stun = move.block_stun if guarded else move.stun
        if self.grounded:
            source.last_contact = ContactFrameData(
                move.name, (ceil(move.startup * COMBAT_HZ), ceil(move.active * COMBAT_HZ), ceil(move.recovery * COMBAT_HZ)),
                "block" if guarded else "hit", ceil(stun * COMBAT_HZ) - ceil(remaining * COMBAT_HZ),
            )
        amount = min(target.health, move.damage * (target.spec.guard_scale if guarded else 1.))
        if guarded:
            denied = move.damage * (1. - target.spec.guard_scale)
            self._emit("damage.blocked", target, source, move, position=position, amount=denied, projectile=projectile)
        target.health = max(0., target.health - amount)
        self._emit("attack.hit", source, target, move, position=position, amount=amount, projectile=projectile)
        if amount:
            self._emit("damage.dealt", source, target, move, position=position, amount=amount, projectile=projectile)
            self._emit("damage.received", target, source, move, position=position, amount=amount, projectile=projectile)
        if not guarded:
            if amount:
                continued = target.stunned > 0 or target.juggle_hits is not None
                source.combo_hits = (source.combo_hits if continued else 0) + 1
                source._combo_time = .9
            self._interrupt(target, source)
            target.guarding = False
            target.block_stun = target.dash_remaining = 0.
            target.stunned = max(target.stunned, move.stun)
            if target.juggle_hits is not None:
                target.juggle_hits += 1
                if target.juggle_hits >= source.spec.juggle_limit:
                    target._juggle_capped = True
                    vertical = max(target.controller.velocity.y, 90.)
                elif move.launch_y:
                    vertical = -move.launch_y
                else:
                    vertical = min(target.controller.velocity.y, -95.)
                target.controller.launch(Vec2(move.knockback * impact.facing, vertical))
            elif move.launch_y:
                target.juggle_hits = 0
                target._juggle_capped = source.spec.juggle_limit == 0
                target.controller.launch(Vec2(move.knockback * impact.facing, -move.launch_y))
                self._emit("actor.launched", source, target, move, position=position)
            elif move.knockback:
                vertical = (target.controller.velocity.y if self.platform_fighter or move.launch_y == 0
                            else -min(move.knockback * .32, 120.))
                target.controller.launch(Vec2(move.knockback * impact.facing, vertical))
        if target.health == 0:
            self._emit("actor.defeated", target, source, move, position=position, amount=amount, projectile=projectile)

    def _ai_input(self, seconds: float) -> CombatInput:
        self._reaction = max(0., self._reaction - seconds)
        self._ai_guard = max(0., self._ai_guard - seconds)
        rival, player = self.rival, self.player
        difference = player.position - rival.position
        distance = abs(difference.x)
        toward = 1. if difference.x > 0 else -1.
        combo = rival.spec.combo
        reach = rival.spec.moves[combo[0]].reach if combo else 35.
        close = distance <= reach + 12 and abs(difference.y) < 36
        horizontal = toward if distance > max(15., reach * .72) or difference.y < -28 else 0.
        if rival._attack is not None:
            connected = close and rival._attack.elapsed >= rival._attack.move.startup
            heavy = connected and "heavy" in rival._attack.move.links
            return CombatInput(attack=connected and not heavy, heavy=heavy, jump_held=True)
        if self._ai_guard > 0:
            return CombatInput(guard=True)
        if self._reaction > 0 or rival.stunned or rival.evading:
            return CombatInput(horizontal, jump_held=True)
        self._ai_turn += 1
        self._reaction = .24
        if player._attack is not None and close and self._ai_turn % 4 == 0:
            self._ai_guard = .15
            return CombatInput(guard=True)
        if difference.y < -30 and rival.controller.grounded:
            return CombatInput(toward, jump_pressed=True, jump_held=True)
        if close:
            special = rival.spec.moves.get(rival.spec.special)
            if (special and rival.energy >= special.energy and self._ai_turn % 5 == 0
                    and (not self.grounded or rival.meter >= special.meter_cost)):
                return CombatInput(special=True)
            if self.grounded and rival.spec.throw and player.guarding and self._ai_turn % 2 == 0:
                return CombatInput(throw=True)
            if self.grounded and rival.spec.low and self._ai_turn % 4 == 0:
                return CombatInput(crouch=True, attack=True)
            if rival.spec.heavy and self._ai_turn % 3 == 0:
                return CombatInput(toward, heavy=True, jump_held=True)
            return CombatInput(toward, attack=True, jump_held=True)
        if rival.spec.projectile and distance < 280 and abs(difference.y) < 20 and self._ai_turn % 3 == 0:
            return CombatInput(projectile=True)
        return CombatInput(horizontal, jump_held=True)

    def step(self, seconds: float, player_input: CombatInput, rival_input: CombatInput | None = None) -> tuple[CombatEvent, ...]:
        """Advance one tick and return committed combat events in order."""
        _number(seconds, "Combat seconds")
        self.advanced = 0.
        if not seconds or self.winner is not None:
            return ()
        if self.hitstop:
            freeze = min(self.hitstop, seconds)
            self.hitstop = max(0., self.hitstop - freeze)
            seconds -= freeze
            if not seconds:
                return ()
        self.advanced = seconds
        _number(player_input.horizontal, "Player movement", -float("inf"))
        controls = rival_input if rival_input is not None else (self._ai_input(seconds) if self.ai else CombatInput())
        _number(controls.horizontal, "Rival movement", -float("inf"))
        self._events = []
        fighters = ((self.player, self.rival, player_input), (self.rival, self.player, controls))
        previous = {source.id: source.position for source, _, _ in fighters}
        impacts: list[_Impact] = []
        spawn_times: dict[int, float] = {}
        for source, _, _ in fighters:
            if (attack := source._attack) and attack.move.timeline and attack.elapsed >= attack.move.duration:
                self._finish_attack(source, finalizing_timeline=True)
        for source, target, command in fighters:
            self._prepare(source, target, command, seconds, previous)
        if self.grounded:
            self._separate_fighters(previous)
        times: dict[str, float] = {}
        for source, _, _ in fighters:
            if attack := source._attack:
                times[source.id] = attack.elapsed
                timeline = attack.move.timeline
                attack.segment = timeline.at_seconds(attack.elapsed) if timeline else None
                attack.elapsed += seconds
        for source, target, _ in fighters:
            self._advance_attack(source, target, times.get(source.id, 0.), impacts, spawn_times)
        self._advance_projectiles(seconds, previous, impacts, spawn_times)
        for impact in impacts:
            self._impact(impact)
        player_lost, rival_lost = self.player.health <= 0., self.rival.health <= 0.
        if player_lost or rival_lost:
            self.winner = "draw" if player_lost and rival_lost else "rival" if player_lost else "player"
            self.projectiles.clear()
        else:
            for source, _, _ in fighters:
                self._finish_attack(source)
        return tuple(self._events)
