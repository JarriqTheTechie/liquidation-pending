"""Deterministic sword duels and the three encounters on the Stormbell ascent."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from math import atan2, degrees, hypot, sin

from engine.character import CharacterController
from engine.collision import Bounds, CollisionWorld
from engine.geometry import Position

from . import shrine
from .duel_blades import Trace, traces
from .duel_moves import (
    CLIPS,
    GROUND_RADIUS,
    LOCOMOTION,
    STRIKES,
    facing,
    swept_contact,
    world_socket,
)
from .duel_trials import VOTIVES, Trial, Votive

TICK = 1 / 60
_FORWARD = Position(z=1)


class Stage(str, Enum):
    OPENING = "opening"
    ASCENT = "ascent"
    BRIDGE = "bridge"
    APPROACH = "approach"
    BOSS = "boss"
    BELL = "bell"
    ENDING = "ending"
    VICTORY = "victory"
    DEFEAT = "defeat"


@dataclass(frozen=True, slots=True)
class Command:
    move_x: float = 0
    move_z: float = 0
    light: bool = False
    heavy: bool = False
    parry: bool = False
    dodge: bool = False
    lock: bool = False
    cycle: bool = False
    interact: bool = False
    pause: bool = False
    retry: bool = False


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    actor: str
    target: str
    position: Position


_STATS = {
    # Health, posture threshold, height, hurt capsule radius, spacing in a duel.
    "courier": (100, 85, 1.71, 0.30, 1.22),
    "sentinel": (105, 71, 1.78, 0.32, 1.16),
    "warden": (123, 87, 1.90, 0.34, 1.60),
    "guardian": (395, 125, 2.49, 0.48, 1.62),
}


@dataclass(slots=True)
class Fighter:
    id: str
    model: str
    body: CharacterController
    yaw: float
    hp: int
    max_hp: int
    max_posture: int
    height: float
    radius: float
    spacing: float
    posture: float = 0
    clip: str = "Idle"
    clip_time: float = 0
    action_id: int = 0
    phase: int = 1
    engaged: bool = False
    hits: set[str] = field(default_factory=set)
    cooldown: float = 0.7
    injury_lock: float = 0
    chain: int = 0
    direction: Position = _FORWARD
    shock: Position | None = None
    next_step: float = 0.24
    dodge_origin: Position | None = None
    dodged: set[str] = field(default_factory=set)

    @property
    def position(self) -> Position:
        return self.body.feet_position

    @property
    def alive(self) -> bool:
        return self.hp > 0

    @property
    def visible(self) -> bool:
        return self.alive or self.clip_time < CLIPS["Fall"].duration + 0.9

    @property
    def free(self) -> bool:
        return self.clip in LOCOMOTION

    def start(self, clip: str) -> None:
        self.clip = clip
        self.clip_time = 0
        self.action_id += 1
        self.hits.clear()
        self.dodged.clear()
        self.shock = None


def _horizontal(a: Position, b: Position) -> tuple[float, Position]:
    x, z = b.x - a.x, b.z - a.z
    d = hypot(x, z)
    return d, Position(x=x / d, z=z / d) if d > 1e-8 else Position()


def _yaw(direction: Position) -> float:
    return degrees(atan2(direction.x, direction.z))


def _turn(actor: Fighter, towards: Position, rate: float = 640) -> None:
    if towards == Position():
        return
    delta = (_yaw(towards) - actor.yaw + 180) % 360 - 180
    actor.yaw = (actor.yaw + min(rate * TICK, max(-rate * TICK, delta))) % 360


class Mission:
    """The runtime and replays submit the same world-relative command at 60 Hz."""

    def __init__(
        self,
        *,
        world: CollisionWorld | None = None,
        blade_paths: dict[tuple[str, str], Trace] | None = None,
    ) -> None:
        self.world = world if world is not None else shrine.build_world()
        self._blades = blade_paths if blade_paths is not None else traces()
        self.player = self._fighter("courier", "courier", shrine.SPAWN, 0)
        self.enemies = [
            self._fighter("stair_sentinel", "sentinel", shrine.SENTINEL, 180),
            self._fighter("bridge_sentinel", "sentinel", shrine.BRIDGE_BLADE, 180),
            self._fighter("warden", "warden", shrine.BRIDGE_SPEAR, 180),
            self._fighter("guardian", "guardian", shrine.GUARDIAN, 180),
        ]
        self.stage = Stage.OPENING
        self.phase_time = 0.0
        self.ticks = 0
        self.checkpoint = False
        self.paused = False
        self.target: Fighter | None = None
        self._buffer = ""
        self._buffer_left = 0.0
        self._events: list[Event] = []
        self.hitstop = 0
        self._held_action = ""
        self._seen: set[str] = set()
        self.inscription = ""
        self._reading_left = 0.0
        self._read_rack: Votive | None = None
        self.trial: Trial | None = None
        self.completed_trials: set[str] = set()

    def _fighter(self, name: str, model: str, feet: Position, yaw: float) -> Fighter:
        hp, posture, height, radius, spacing = _STATS[model]
        controller = CharacterController(
            self.world,
            position=feet + Position(y=height / 2 + 0.00001),
            bounds=Bounds(width=radius * 1.6, height=height, depth=radius * 1.6),
            max_step_height=0.28,
            ground_snap_distance=0.23,
            layers=1,
        )
        return Fighter(
            name, model, controller, yaw, hp, hp, posture, height, radius, spacing
        )

    @property
    def guardian(self) -> Fighter:
        return self.enemies[-1]

    @property
    def shock_center(self) -> Position | None:
        return self.guardian.shock if self.guardian.clip == "AttackStorm" else None

    @property
    def shock_progress(self) -> float:
        return (
            min(1.0, self.guardian.clip_time / CLIPS["AttackStorm"].active_start)
            if self.shock_center
            else 0.0
        )

    @property
    def objective(self) -> str:
        if self.trial:
            return self.trial.progress
        return {
            Stage.OPENING: "Return the bell clapper to the summit.",
            Stage.ASCENT: "Climb the lantern stair and defeat the sentinel.",
            Stage.BRIDGE: "Cross the covered bridge and defeat its two wardens.",
            Stage.APPROACH: "Reach the shrine seal, then enter the bell court.",
            Stage.BOSS: "Break the guardian's guard and reclaim the bell court.",
            Stage.BELL: "Approach the bell and return its clapper.",
            Stage.ENDING: "The storm bell sounds.",
            Stage.VICTORY: "The shrine has found its voice.",
            Stage.DEFEAT: "Retry from the last shrine seal.",
        }[self.stage]

    @property
    def hint(self) -> str:
        """Situational instruction for the current opponent, expressed in action names."""
        if self.trial:
            return self.trial.hint
        if self._reading_left > 0:
            return self.inscription
        rack = self._votive()
        if rack is not None:
            return f"{rack.title} · Interact for a votive trial."
        if self.stage in (
            Stage.ASCENT,
            Stage.BRIDGE,
            Stage.APPROACH,
        ) and not any(e.engaged and e.alive for e in self.enemies):
            feet = self.player.position
            rack = next(
                (
                    v
                    for v in VOTIVES
                    if v.title not in self.completed_trials
                    and hypot(v.location.x - feet.x, v.location.z - feet.z) < 10
                ),
                None,
            )
            if rack:
                side = "east" if rack.location.x > 0 else "west"
                return f"Optional sword training: approach the votive rack on the {side} parapet."
        if self.stage == Stage.BELL:
            return "Return the clapper at the base of the bronze bell."
        if self.stage == Stage.APPROACH:
            return (
                "Cross the split-circle seal to restore health."
                if not self.checkpoint
                else "Checkpoint lit. The bell court lies ahead."
            )
        foes = self._foes(12)
        if not foes:
            return (
                "Move toward the bell above the rooftops."
                if self.stage == Stage.ASCENT
                else ""
            )
        if any(e.clip == "Break" for e in foes):
            return "Posture broken! Close in and strike for a riposte."
        if self.shock_center is not None:
            return "Ground strike. Dodge sideways beyond the marked circle."
        foe = self.target or foes[0]
        if foe.clip in STRIKES and foe.clip_time < CLIPS[foe.clip].active_start:
            if foe.clip == "Attack3":
                return "Raised blade. Wait for the overhead, then punish its recovery."
            if foe.clip == "Attack2":
                return "Delayed cut. Parry as the weapon starts to move."
            return "Watch the weapon shoulder. Parry as the cut comes through."
        if self.stage == Stage.BRIDGE and len(foes) > 1:
            return "Cycle targets to keep the spear warden in view."
        if foe.posture >= foe.max_posture * 0.55:
            return "Their guard is strained. A heavy strike can break it."
        if "deflect" not in self._seen:
            return "Lock on and face the sentinel. Tap parry just before contact."
        if "riposte" not in self._seen:
            return "Parries and heavy strikes build posture. Follow a break with a light attack."
        return "Follow a light cut with another after contact to chain up to three."

    def _votive(self) -> Votive | None:
        if self.stage not in (Stage.ASCENT, Stage.BRIDGE, Stage.APPROACH) or any(
            e.engaged and e.alive for e in self.enemies
        ):
            return None
        p = self.player.position
        return next(
            (
                entry
                for entry in VOTIVES
                if hypot(p.x - entry.location.x, p.z - entry.location.z) < 1.95
            ),
            None,
        )

    def _emit(
        self,
        kind: str,
        actor: Fighter,
        target: Fighter | None = None,
        at: Position | None = None,
    ) -> None:
        self._events.append(
            Event(kind, actor.id, target.id if target else "", at or actor.position)
        )
        if kind in ("deflect", "riposte"):
            self._seen.add(kind)
        if self.trial and actor is self.player:
            self.trial.credit(kind)

    def _start_trial(self, rack: Votive) -> None:
        original = self.enemies[rack.actor_index]
        self.trial = Trial(rack, self.player, original)
        self._set_practice_pair(self.trial)
        self._emit("trial_start", self.enemies[rack.actor_index])

    def _set_practice_pair(self, trial: Trial) -> None:
        rack, original = trial.votive, trial.original_opponent

        def ring(z: float) -> Position:
            return Position(y=shrine.ground(0, z), z=z)

        self.player = self._fighter(
            "courier", "courier", ring(rack.location.z - 3.25), 0
        )
        echo = self._fighter(
            original.id, original.model, ring(rack.location.z + 0.45), 180
        )
        echo.engaged = True
        echo.phase = 2 if echo.model == "guardian" and not trial.assessment else 1
        self.enemies[rack.actor_index] = echo
        self.target = echo
        self._reading_left = self._buffer_left = 0.0
        self.hitstop = 0

    def _leave_trial(self, completed: bool) -> None:
        trial = self.trial
        if trial is None:
            return
        self.trial = None
        self.player = trial.original_player
        self.enemies[trial.votive.actor_index] = trial.original_opponent
        self.target = None
        self.hitstop = 0
        self._buffer_left = 0.0
        if completed and trial.title not in self.completed_trials:
            self.completed_trials.add(trial.title)
            self.player.max_hp += 6
            self.player.hp += 6
            self.inscription = f"{trial.title} mastered. Red cord earned: vitality +6."
        else:
            self.inscription = "The echo bows and fades."
        self._read_rack = None
        self._reading_left = 4.0
        self._emit("trial_complete" if completed else "trial_leave", self.player)

    def _stage(self, stage: Stage) -> None:
        self.stage, self.phase_time = stage, 0
        self._emit(stage.value, self.player)

    def _restore(self) -> None:
        checkpoint = self.checkpoint
        rematch = self.stage == Stage.VICTORY
        restart = Mission(world=self.world, blade_paths=self._blades)
        self.player, self.enemies = restart.player, restart.enemies
        self.target, self._buffer, self._buffer_left = None, "", 0.0
        self.hitstop, self._held_action = 0, ""
        self._reading_left = 0
        self._read_rack = None
        self.paused = False
        if checkpoint:
            spawn = shrine.CHECKPOINT + Position(z=0.4)
            if rematch:
                spawn = Position(
                    x=0,
                    y=shrine.ground(0, shrine.GUARDIAN.z - 8),
                    z=shrine.GUARDIAN.z - 8,
                )
            self.player = self._fighter("courier", "courier", spawn, 0)
            for dead in self.enemies[:-1]:
                dead.hp = 0
                dead.start("Fall")
                dead.clip_time = 4
            self._stage(Stage.BOSS if rematch else Stage.APPROACH)
            if rematch:
                self.guardian.engaged = True
                self._emit("encounter", self.guardian)
        else:
            self._stage(Stage.ASCENT)
        self.player.max_hp += 6 * len(self.completed_trials)
        self.player.hp = self.player.max_hp
        self._emit("retry", self.player)

    def _foes(self, radius: float) -> list[Fighter]:
        return sorted(
            (
                e
                for e in self.enemies
                if e.alive
                and e.engaged
                and _horizontal(self.player.position, e.position)[0] <= radius
            ),
            key=lambda e: (_horizontal(self.player.position, e.position)[0], e.id),
        )

    def _lock(self, cmd: Command) -> None:
        foes = self._foes(17)
        if self.target is not None and self.target not in foes:
            self.target = foes[0] if foes else None
        if cmd.lock:
            self.target = None if self.target else (foes[0] if foes else None)
        if cmd.cycle and foes:
            self.target = (
                foes[(foes.index(self.target) + 1) % len(foes)]
                if self.target in foes
                else foes[0]
            )

    def _progress(self, cmd: Command) -> None:
        p = self.player.position
        sentinel, blade, spear, boss = self.enemies
        if self.stage == Stage.ASCENT:
            if p.z >= shrine.SENTINEL.z - 9 and not sentinel.engaged:
                sentinel.engaged = True
                self._emit("encounter", sentinel)
            if not sentinel.alive:
                self._stage(Stage.BRIDGE)
        elif self.stage == Stage.BRIDGE:
            if p.z >= shrine.BRIDGE_BLADE.z - 10 and not blade.engaged:
                blade.engaged = spear.engaged = True
                spear.cooldown = 1.4
                self._emit("encounter", blade)
            if not (blade.alive or spear.alive):
                self._stage(Stage.APPROACH)
        elif self.stage == Stage.APPROACH:
            if not self.checkpoint and p.z >= shrine.CHECKPOINT.z - 0.8:
                self.checkpoint = True
                self.player.hp = self.player.max_hp
                self.player.posture = 0
                self._emit("checkpoint", self.player)
            if p.z >= shrine.GUARDIAN.z - 12:
                self._stage(Stage.BOSS)
                boss.engaged = True
                boss.cooldown = 1.1
                self._emit("encounter", boss)
        elif self.stage == Stage.BOSS and not boss.alive:
            self.target = None
            self._stage(Stage.BELL)
        elif (
            self.stage == Stage.BELL
            and cmd.interact
            and _horizontal(p, shrine.BELL)[0] < 4.2
        ):
            self.player.start("Victory")
            self._stage(Stage.ENDING)
            self._emit("bell_ring", self.player, at=shrine.BELL)

    def _move(self, actor: Fighter, velocity: Position) -> None:
        if actor is self.player:
            gate = {
                Stage.ASCENT: shrine.SENTINEL.z + 8,
                Stage.BRIDGE: shrine.BRIDGE_SPEAR.z + 12,
            }.get(self.stage)
            if gate is not None:
                velocity = Position(
                    x=velocity.x,
                    z=min(velocity.z, max(0.0, (gate - actor.position.z) / TICK)),
                )
        # Characters are soft obstacles to each other, even during a dodge.
        others = self.enemies if actor is self.player else [self.player, *self.enemies]
        for other in others:
            if (
                other is actor
                or not other.alive
                or (other is not self.player and not other.engaged)
            ):
                continue
            dist, direction = _horizontal(actor.position, other.position)
            min_dist = actor.radius + other.radius + 0.08
            if dist < min_dist + velocity.length() * TICK:
                towards = velocity.dot(direction)
                allowed = max(0.0, (dist - min_dist) / TICK)
                if towards > allowed:
                    velocity = velocity - direction.scaled(towards - allowed)
        if velocity != Position() or not actor.body.grounded:
            actor.body.step(TICK, planar_velocity=velocity)

    def _locomotion(self, actor: Fighter, velocity: Position) -> None:
        speed = velocity.length()
        idle = "IdleStorm" if actor.model == "guardian" and actor.phase == 2 else "Idle"
        clip = idle if speed < 0.12 else "Walk" if speed < 2.65 else "Run"
        if actor.clip != clip:
            actor.start(clip)
        self._move(actor, velocity)
        if speed > 0.12:
            actor.next_step -= TICK
            if actor.next_step <= 0:
                self._emit("step", actor)
                actor.next_step = 0.34 if clip == "Run" else 0.48

    def _start_attack(self, actor: Fighter, name: str, enemy: Fighter | None) -> None:
        if enemy is not None:
            _, direction = _horizontal(actor.position, enemy.position)
            if direction != Position():
                actor.yaw = _yaw(direction)
        actor.start(name)
        if name == "AttackStorm":
            actor.shock = self.player.position
        self._emit("tell" if actor is not self.player else "windup", actor, enemy)

    def _hero(self, cmd: Command) -> None:
        p = self.player
        movement = Position(x=cmd.move_x, z=cmd.move_z)
        mag = movement.length()
        if mag > 1:
            movement = movement.scaled(1 / mag)
        attack = (
            "Dodge"
            if cmd.dodge
            else "Parry"
            if cmd.parry
            else "Heavy"
            if cmd.heavy
            else "Light1"
            if cmd.light
            else ""
        )
        if attack:
            self._buffer = attack
            self._buffer_left = 0.22
        else:
            self._buffer_left = max(0.0, self._buffer_left - TICK)
        choice = self._buffer if self._buffer_left > 0 else ""
        can_chain = (
            p.clip in ("Light1", "Light2")
            and p.clip_time >= CLIPS[p.clip].active_end + 0.075
        )
        can_evade = (
            p.clip == "Light3"
            and p.clip_time >= CLIPS[p.clip].active_end + 0.16
            and choice in ("Parry", "Dodge")
        )
        if choice and (p.free or can_chain or can_evade):
            foes = self._foes(3.0)
            enemy = self.target
            if enemy is None and foes:
                enemy = next(
                    (
                        e
                        for e in foes
                        if facing(p.yaw).dot(_horizontal(p.position, e.position)[1])
                        >= -0.1
                    ),
                    None,
                )
            if choice in ("Heavy", "Light1"):
                if (
                    enemy
                    and enemy.clip == "Break"
                    and _horizontal(p.position, enemy.position)[0] <= 2.0
                ):
                    choice = "Riposte"
                elif choice == "Light1" and can_chain and p.clip != "Light3":
                    choice = "Light2" if p.clip == "Light1" else "Light3"
                self._start_attack(p, choice, enemy)
            else:
                if choice == "Dodge":
                    p.dodge_origin = p.position
                    p.direction = (
                        movement.scaled(1 / movement.length())
                        if movement.length() > 0.1
                        else facing(p.yaw).scaled(-1)
                    )
                elif enemy:
                    _turn(p, _horizontal(p.position, enemy.position)[1], 10800)
                p.start(choice)
                self._emit(choice.lower(), p)
            self._buffer_left = 0.0
        if p.free:
            if self.target:
                _turn(p, _horizontal(p.position, self.target.position)[1])
            elif movement.length() > 0.05:
                _turn(p, movement)
            self._locomotion(p, movement.scaled(3.05 if self.target else 3.85))

    def _ai(self, actor: Fighter) -> None:
        if not actor.free or not actor.engaged or not actor.alive:
            return
        dist, direct = _horizontal(actor.position, self.player.position)
        _turn(actor, direct, 310)
        actor.cooldown = max(0.0, actor.cooldown - TICK)
        partner = next(
            (
                e
                for e in self.enemies
                if e is not actor
                and e.engaged
                and e.alive
                and e.clip in STRIKES
                and e.clip_time < CLIPS[e.clip].active_end + 0.10
            ),
            None,
        )
        if dist > actor.spacing + 0.12:
            speed = min(3.40 if dist > 4 else 2.25, (dist - actor.spacing) / TICK)
            # Flank around the other bridge fighter to keep both tells in view.
            advance = direct
            for other in self.enemies:
                if other is actor or not other.engaged or not other.alive:
                    continue
                separation, side = _horizontal(other.position, actor.position)
                if 0 < separation < 1.65:
                    advance = advance + side.scaled((1.65 - separation) * 0.9)
            self._locomotion(actor, advance.scaled(speed / max(1.0, advance.length())))
            return
        if actor.cooldown == 0 and partner is None:
            pattern: tuple[str, ...]
            if self.trial and not self.trial.assessment:
                pattern = self.trial.votive.pattern
            elif actor.model == "guardian":
                pattern = (
                    ("Attack1", "Attack2", "Attack3", "Attack1", "Attack3")
                    if actor.phase == 1
                    else ("Attack2", "AttackStorm", "Attack1", "Attack3", "AttackStorm")
                )
            else:
                pattern = (
                    ("Attack2", "Attack1", "Attack3")
                    if actor.model == "warden"
                    else ("Attack1", "Attack2", "Attack1", "Attack3")
                )
            name = pattern[actor.chain % len(pattern)]
            actor.chain += 1
            self._start_attack(actor, name, self.player)
        else:
            side = Position(x=direct.z, z=-direct.x)
            speed = 0.47 * sin(
                actor.chain * 2.3 + (0.9 if actor.model == "warden" else -0.8)
            )
            self._locomotion(actor, side.scaled(speed) if dist > 0.95 else Position())

    def _hurt(self, attacker: Fighter, target: Fighter, contact: Position) -> None:
        move = STRIKES[attacker.clip]
        _, towards = _horizontal(target.position, attacker.position)
        front = facing(target.yaw).dot(towards) > -0.08
        timed = CLIPS[target.clip]
        protected = timed.active_start <= target.clip_time <= timed.active_end
        if target.clip == "Dodge" and protected:
            if target.id not in attacker.dodged:
                self._emit("evade", target, attacker, contact)
                attacker.dodged.add(target.id)
            return
        if (
            target.clip == "Parry"
            and protected
            and front
            and attacker.clip != "AttackStorm"
        ):
            attacker.posture = min(attacker.max_posture, attacker.posture + 34)
            attacker.injury_lock = 3.2
            self.hitstop = 4
            self._emit("deflect", target, attacker, contact)
            if self.trial and attacker.clip == "Attack3":
                self.trial.credit("overhead")
            if attacker.posture >= attacker.max_posture:
                attacker.start("Break")
                self._emit("break", attacker, target)
            else:
                attacker.start("Hit")
                attacker.cooldown = 0.46
            return
        if target.clip == "Phase" or (
            target.clip == "Riposte" and target is self.player
        ):
            return
        braced = (
            target.model in ("warden", "guardian")
            and target.clip in ("Attack2", "Attack3")
            and target.clip_time < CLIPS[target.clip].active_start * 0.65
        )
        guard = (
            target is not self.player
            and (target.free or braced)
            and front
            and attacker.clip != "Riposte"
        )
        amount = max(2, move.damage // 4) if guard else move.damage
        if self.trial and not self.trial.assessment:
            target.hp = max(1, target.hp - amount)
        elif target.model == "guardian" and target.phase == 1:
            target.hp = max(target.max_hp // 2, target.hp - amount)
        else:
            target.hp = max(0, target.hp - amount)
        target.posture = min(target.max_posture, target.posture + move.posture)
        target.injury_lock = 3.2
        if target.clip == "Parry" and not protected:
            self._emit("missed_parry", target, attacker, contact)
        self._emit("guard" if guard else "impact", attacker, target, contact)
        if self.trial and attacker is self.player:
            if attacker.clip == "Light3":
                self.trial.credit("finish")
            if attacker.clip == "Heavy":
                self.trial.credit("heavy")
            if (
                target.clip in STRIKES
                and target.clip_time >= CLIPS[target.clip].active_end
                or target.free
                and target.cooldown > 0.15
                and target.chain > 0
            ):
                self.trial.credit("punish")
        self.hitstop = max(
            self.hitstop, 4 if attacker.clip in ("Riposte", "Heavy", "Attack3") else 2
        )
        if target.hp == 0:
            target.start("Fall")
            self._emit("fall", target, attacker)
            if target is self.player and self.trial is None:
                self._stage(Stage.DEFEAT)
            return
        if (
            target.model == "guardian"
            and target.phase == 1
            and target.hp <= target.max_hp // 2
        ):
            target.phase = 2
            target.posture = 0
            target.chain = 0
            target.start("Phase")
            self._emit("phase", target)
        elif attacker.clip == "Riposte":
            target.posture = 0
            target.start("Hit")
            self._emit("riposte", attacker, target, contact)
        elif target.posture >= target.max_posture and target.clip != "Break":
            target.start("Break")
            self._emit("break", target, attacker, contact)
        elif target is self.player:
            target.start("Hit")
        elif target.clip in LOCOMOTION and not guard:
            target.start("Hit")
            target.cooldown = 0.23

    def _strike(
        self, actor: Fighter, start_pos: Position, old: float, new: float
    ) -> None:
        name = actor.clip
        timing = CLIPS[name]
        a, b = max(old, timing.active_start), min(new, timing.active_end)
        if b < a:
            return
        targets = self.enemies if actor is self.player else [self.player]
        if name != "AttackStorm":
            trace = self._blades[actor.model, name]
            start = trace.at(a)
            end = trace.at(b)
            span = max(1e-8, new - old)
            start_at = start_pos + (actor.position - start_pos).scaled((a - old) / span)
            end_at = start_pos + (actor.position - start_pos).scaled((b - old) / span)
            previous = (
                world_socket(start[0], start_at, actor.yaw),
                world_socket(start[1], start_at, actor.yaw),
            )
            current = (
                world_socket(end[0], end_at, actor.yaw),
                world_socket(end[1], end_at, actor.yaw),
            )
            if old < timing.active_start <= new:
                blade = previous[0] + (previous[1] - previous[0]).scaled(0.58)
                self._emit("swing", actor, at=blade)
        elif old < timing.active_start <= new:
            self._emit("shock", actor, at=actor.shock)
        for target in targets:
            if (
                not target.alive
                or target.id in actor.hits
                or (target is not self.player and not target.engaged)
            ):
                continue
            if name == "AttackStorm":
                center = actor.shock
                if (
                    center is None
                    or _horizontal(center, target.position)[0]
                    > GROUND_RADIUS + target.radius
                ):
                    if center is not None and old < timing.active_start <= new:
                        self._emit("clear", target, actor)
                    continue
                contact = target.position + Position(y=0.3)
            else:
                result = swept_contact(
                    previous, current, target.position, target.height, target.radius
                )
                if result is None:
                    if (
                        target.id not in actor.dodged
                        and target.clip == "Dodge"
                        and target.dodge_origin is not None
                        and swept_contact(
                            previous,
                            current,
                            target.dodge_origin,
                            target.height,
                            target.radius,
                        )
                        is not None
                    ):
                        self._emit("evade", target, actor)
                        actor.dodged.add(target.id)
                    continue
                contact = result
            actor.hits.add(target.id)
            self._hurt(actor, target, contact)
            if actor.clip != name:
                return

    def _animate(self, actor: Fighter) -> None:
        name = actor.clip
        old = actor.clip_time
        new = old + TICK
        timing = CLIPS[name]
        actor.clip_time = new
        actor.injury_lock = max(0.0, actor.injury_lock - TICK)
        if actor.injury_lock == 0 and actor.free:
            actor.posture = max(0.0, actor.posture - 4 * TICK)
        if not actor.alive:
            return
        if name in LOCOMOTION:
            actor.clip_time %= timing.duration
            return
        start = actor.position
        if name == "Dodge":
            if timing.active_start <= new <= timing.active_end + 0.06:
                self._move(actor, actor.direction.scaled(6.8))
        elif name in STRIKES:
            lunge = STRIKES[name].lunge
            if timing.active_start - 0.09 <= new <= timing.active_end and lunge:
                self._move(
                    actor,
                    facing(actor.yaw).scaled(
                        lunge / (timing.active_end - timing.active_start + 0.09)
                    ),
                )
            self._strike(actor, start, old, new)
        if actor.clip == name and new >= timing.duration:
            if name == "Break":
                actor.posture = 0
            if name in STRIKES:
                # A missed overhead commits the feet. In storm form the guardian
                # can answer a sweeping cut with a quick second beat.
                recovery = {
                    "Attack1": 0.64,
                    "Attack2": 0.82,
                    "Attack3": 1.28,
                    "AttackStorm": 1.12,
                }.get(name, 0.75)
                if actor.model == "guardian" and actor.phase == 2 and name == "Attack2":
                    recovery = 0.30
                actor.cooldown = recovery
            actor.start("IdleStorm" if actor.phase == 2 else "Idle")

    def _play_tick(self, command: Command) -> None:
        self._reading_left = max(0.0, self._reading_left - TICK)
        if command.interact:
            if self.trial:
                self._leave_trial(False)
                return
            rack = self._votive()
            if rack is not None:
                if self._read_rack is rack and self._reading_left > 0:
                    self._start_trial(rack)
                    return
                self._read_rack = rack
                self.inscription = rack.inscription + "  Interact again to train."
                self._reading_left = 9
                self._emit("inscription", self.player)
        if self.trial is None:
            self._progress(command)
        elif self.trial.assessment:
            echo = self.enemies[self.trial.votive.actor_index]
            if not echo.alive or not self.player.alive:
                fallen = echo if not echo.alive else self.player
                self._animate(fallen)
                if fallen.clip_time >= CLIPS["Fall"].duration:
                    if fallen is echo:
                        self._leave_trial(True)
                    else:
                        self._set_practice_pair(self.trial)
                        self._emit("training_retry", self.player)
                return
        if self.stage == Stage.ENDING:
            return
        self._lock(command)
        self._hero(command)
        for foe in self.enemies:
            self._ai(foe)
        self._animate(self.player)
        for foe in self.enemies:
            if not self.player.alive:
                break
            self._animate(foe)
        if self.trial and not self.trial.assessment and self.trial.forms_complete:
            self.trial.assessment = True
            self._set_practice_pair(self.trial)
            self._emit("assessment", self.player)
        elif self.player.alive and self.trial is None:
            self._progress(Command())

    def step(self, command: Command = Command()) -> tuple[Event, ...]:
        self._events.clear()
        if command.pause and self.stage not in (Stage.VICTORY, Stage.DEFEAT):
            self.paused = not self.paused
            self._emit("pause" if self.paused else "resume", self.player)
            return tuple(self._events)
        if self.paused:
            return ()
        self.ticks += 1
        if self.hitstop and self.stage != Stage.DEFEAT:
            self.hitstop -= 1
            for action in ("dodge", "parry", "heavy", "light"):
                if getattr(command, action):
                    self._held_action = action
                    break
            return ()
        if self._held_action:
            if not (command.dodge or command.parry or command.heavy or command.light):
                command = replace(command, **{self._held_action: True})
            self._held_action = ""
        self.phase_time += TICK
        if self.stage == Stage.OPENING:
            if command.interact or self.phase_time >= 6:
                self._stage(Stage.ASCENT)
        elif self.stage in (Stage.VICTORY, Stage.DEFEAT):
            if command.interact or command.retry:
                self._restore()
            elif self.stage == Stage.DEFEAT:
                self._animate(self.player)
        elif self.stage == Stage.ENDING:
            self.player.clip_time = min(CLIPS["Victory"].duration, self.phase_time)
            if self.phase_time >= 4.0 or command.interact:
                self._stage(Stage.VICTORY)
        else:
            self._play_tick(command)
        return tuple(self._events)
