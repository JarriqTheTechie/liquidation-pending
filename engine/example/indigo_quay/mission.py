"""A fixed-tick market defense, from the first ferry to the reopening of Aya's stall."""

from __future__ import annotations

from collections.abc import Callable
from copy import copy
from dataclasses import dataclass, field
from enum import Enum
from math import atan2, degrees, hypot

from engine.character import CharacterController
from engine.collision import Bounds, CollisionWorld
from engine.example.stormbell.duel_blades import Trace
from engine.example.stormbell.duel_moves import facing, swept_contact, world_socket
from engine.geometry import Position

from .crowd import Citizen, make_crowd, update_crowd
from .market_stories import ERRANDS
from .sword import CLIPS, LOOPS, STRIKES, TICK, traces


class Stage(str, Enum):
    LANDING = "landing"
    LANE = "lane"
    FIRST_FIGHT = "first_fight"
    CROSSING = "crossing"
    SECOND_FIGHT = "second_fight"
    SQUARE = "square"
    LAST_FIGHT = "last_fight"
    RETURN = "return"
    COMPLETE = "complete"
    DEFEAT = "defeat"


@dataclass(frozen=True, slots=True)
class Command:
    move_x: float = 0
    move_z: float = 0
    light: bool = False
    heavy: bool = False
    guard: bool = False
    parry: bool = False
    dodge: bool = False
    lock: bool = False
    cycle: bool = False
    interact: bool = False
    pause: bool = False
    retry: bool = False
    run: bool = False
    journal: bool = False


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    actor: str
    target: str
    position: Position


@dataclass(slots=True)
class Fighter:
    id: str
    model: str
    name: str
    body: CharacterController
    yaw: float
    hp: int
    max_hp: int
    max_posture: int
    height: float
    encounter: int
    posture: float = 0
    clip: str = "Idle"
    clip_time: float = 0
    action_id: int = 0
    engaged: bool = False
    visible: bool = True
    hits: set[str] = field(default_factory=set)
    cooldown: float = 0
    stagger: float = 0
    tempo: int = 0
    direction: Position = field(default_factory=lambda: Position(z=1))
    step_left: float = 0.3
    withdrawing: bool = False

    @property
    def position(self) -> Position:
        return self.body.feet_position

    @property
    def alive(self) -> bool:
        return self.hp > 0

    @property
    def free(self) -> bool:
        return self.clip in LOOPS

    def start(self, clip: str) -> None:
        self.clip = clip
        self.clip_time = 0
        self.action_id += 1
        self.hits.clear()


@dataclass(slots=True)
class _Checkpoint:
    stage: Stage
    feet: Position
    damage: int
    jobs: tuple[int, ...]
    crowd: list[Citizen]
    tracked: int


# Two of the crew withdraw toward the customs house and reappear there.
# Each stage owns its placement; the previous placement is hidden on retreat.
_CAST = (
    ("sedge_lane", "bandit_1", "Sedge", -1.4, 37.5, 64, 38, 1),
    ("hook_lane", "bandit_2", "Hook", 2.1, 39.2, 74, 48, 1),
    ("ash_bridge", "bandit_3", "Ash", -0.8, 69.1, 90, 47, 2),
    ("sedge_bridge", "bandit_1", "Sedge", 2.3, 72.5, 75, 42, 2),
    ("hook_square", "bandit_2", "Hook", -3.2, 103.7, 72, 46, 3),
    ("ash_square", "bandit_3", "Ash", 2.7, 105.0, 78, 50, 3),
    ("captain", "bandit_4", "Captain Sumi", 0.1, 109.0, 138, 67, 3),
)
_FIGHTS = {Stage.FIRST_FIGHT: 1, Stage.SECOND_FIGHT: 2, Stage.LAST_FIGHT: 3}
_ARENAS = {1: 37.0, 2: 69.0, 3: 105.0}
_REGROUP = {
    "sedge_lane": "sedge_bridge",
    "hook_lane": "hook_square",
    "ash_bridge": "ash_square",
}
_MAIN = {
    Stage.LANDING: "Follow the ferry road into Indigo Lane.",
    Stage.LANE: "Find Aya under the blue awning. Speak to her.",
    Stage.FIRST_FIGHT: "Protect Aya from the two collectors.",
    Stage.CROSSING: "Follow the crew toward the canal crossing.",
    Stage.SECOND_FIGHT: "Open a route across the bridge.",
    Stage.SQUARE: "Find the crew at the customs house.",
    Stage.LAST_FIGHT: "Disarm the crew and force Sumi to yield.",
    Stage.RETURN: "Walk back to Indigo Lane and speak to Aya.",
    Stage.COMPLETE: "The morning market is open.",
    Stage.DEFEAT: "Return to your last safe crossing.",
}


def _distance(a: Position, b: Position) -> float:
    return hypot(b.x - a.x, b.z - a.z)


def _unit(x: float, z: float) -> Position:
    size = hypot(x, z)
    return Position(x=x / max(size, 1e-8), z=z / max(size, 1e-8))


def _turn(actor: Fighter, direction: Position, rate: float = 720) -> None:
    if not direction.x and not direction.z:
        return
    wanted = degrees(atan2(direction.x, direction.z))
    delta = (wanted - actor.yaw + 180) % 360 - 180
    actor.yaw = (actor.yaw + max(-rate * TICK, min(rate * TICK, delta))) % 360


class Mission:
    def __init__(
        self,
        *,
        world: CollisionWorld | None = None,
        ground: Callable[[float, float], float] | None = None,
        blade_paths: dict[tuple[str, str], Trace] | None = None,
    ) -> None:
        if world is None or ground is None:
            from . import market

            world = world if world is not None else market.build_world()
            ground = ground if ground is not None else market.ground
        self.world = world
        self.ground = ground
        self._blades = blade_paths if blade_paths is not None else traces()
        self._reset()

    def _reset(self) -> None:
        self.player = self._make_hero(Position())
        self.enemies = self._make_crew()
        self.crowd = make_crowd(self.ground)
        self.stage = Stage.LANDING
        self.stage_time = 0.0
        self.ticks = 0
        self.damage = 0
        self.paused = False
        self.target: Fighter | None = None
        self.hitstop = 0
        self.jobs = [0] * len(ERRANDS)
        self.tracked = -1
        self._lines: tuple[str, ...] = ()
        self._line = 0
        self._talker = ""
        self._talk_action = ""
        self.speaker = ""
        self._events: list[Event] = []
        self._open: str | None = None
        self._buffer = ""
        self._buffer_time = 0.0
        self._previous_attacker = ""
        self._initiative = 0.6
        self._note = ""
        self._note_left = 0.0
        self._checkpoint = self._snapshot(Stage.LANDING, Position())

    def _body(self, x: float, z: float, height: float) -> CharacterController:
        return CharacterController(
            self.world,
            position=Position(x=x, y=self.ground(x, z) + height * 0.5 + 0.000001, z=z),
            bounds=Bounds(width=0.52, depth=0.52, height=height),
            max_step_height=0.25,
            ground_snap_distance=0.2,
            layers=1,
        )

    def _make_hero(self, feet: Position) -> Fighter:
        return Fighter(
            "ren",
            "ren",
            "Ren",
            self._body(feet.x, feet.z, 1.73),
            0,
            100,
            100,
            74,
            1.73,
            0,
        )

    def _make_crew(self) -> list[Fighter]:
        result = []
        for key, model, name, x, z, hp, po, group in _CAST:
            height = {
                "bandit_1": 1.68,
                "bandit_2": 1.77,
                "bandit_3": 1.83,
                "bandit_4": 1.88,
            }[model]
            result.append(
                Fighter(
                    key,
                    model,
                    name,
                    self._body(x, z, height),
                    185,
                    hp,
                    hp,
                    po,
                    height,
                    group,
                    visible=group == 1,
                )
            )
        return result

    def _snapshot(self, stage: Stage, feet: Position) -> _Checkpoint:
        return _Checkpoint(
            stage,
            feet,
            self.damage,
            tuple(self.jobs),
            [copy(p) for p in self.crowd],
            self.tracked,
        )

    def _save(self) -> None:
        self.player.hp = min(self.player.max_hp, max(self.player.hp + 25, 76))
        self.player.posture = 0
        self._checkpoint = self._snapshot(self.stage, self.player.position)
        self._emit("checkpoint", self.player)

    def _restore(self) -> None:
        saved = self._checkpoint
        self.player = self._make_hero(saved.feet)
        self.enemies = self._make_crew()
        self.crowd = [copy(p) for p in saved.crowd]
        self.damage, self.jobs, self.tracked = (
            saved.damage,
            list(saved.jobs),
            saved.tracked,
        )
        self.player.max_hp += 3 * sum(
            n == len(job.stops) for n, job in zip(self.jobs, ERRANDS)
        )
        self.player.hp = self.player.max_hp
        self._set_stage(saved.stage)
        self.target = None
        self._lines = ()
        self._talker = self.speaker = ""
        self._buffer = self._previous_attacker = ""
        self._buffer_time = self._note_left = 0
        self._open = None
        self.hitstop = 0
        self.paused = False
        future = (
            1
            if saved.stage in (Stage.LANDING, Stage.LANE)
            else 2
            if saved.stage == Stage.CROSSING
            else 3
        )
        for foe in self.enemies:
            foe.visible = foe.encounter == future
        self._emit("retry", self.player)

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

    @property
    def in_combat(self) -> bool:
        return self.stage in _FIGHTS

    @property
    def objective(self) -> str:
        return _MAIN[self.stage]

    @property
    def dialogue(self) -> str:
        return self._lines[self._line] if self._lines else ""

    @property
    def destination(self) -> Position:
        if self.stage in (Stage.LANE, Stage.RETURN, Stage.COMPLETE):
            return self.vendor("aya").position
        if self.in_combat:
            active = self._foes()
            if active:
                return (self.target or active[0]).position
        z = {Stage.LANDING: 22, Stage.CROSSING: 64, Stage.SQUARE: 99}.get(self.stage, 0)
        return Position(z=z, y=self.ground(0, z))

    def _foes(self) -> list[Fighter]:
        return [a for a in self.enemies if a.engaged and a.alive]

    def vendor(self, key: str) -> Citizen:
        return next(p for p in self.crowd if p.id == key)

    def _set_stage(self, stage: Stage) -> None:
        self.stage, self.stage_time = stage, 0.0
        self._emit("stage", self.player)

    def _interactions(self) -> list[tuple[float, str, str, str]]:
        if self.in_combat or self.stage in (Stage.DEFEAT, Stage.COMPLETE):
            return []
        candidates = []
        for i, job in enumerate(ERRANDS):
            idx = self.jobs[i]
            if idx == len(job.stops) or i == 4 and self.damage != 2:
                continue
            post = job.stops[idx]
            d = _distance(self.player.position, self.vendor(post.person).position)
            if d < 2.5:
                candidates.append(
                    (d - 0.15 * (idx > 0), f"job{i}", post.person, post.prompt)
                )
        if self.stage in (Stage.LANE, Stage.RETURN):
            d = _distance(self.player.position, self.vendor("aya").position)
            if d < 2.6:
                priority = -4.0 if self.stage == Stage.LANE else 0.1
                candidates.append(
                    (
                        d + priority,
                        "story",
                        "aya",
                        "Speak to Aya at the silk counter"
                        if self.stage == Stage.LANE
                        else "Thank Aya and finish your visit",
                    )
                )
        return sorted(candidates)

    @property
    def interaction_point(self) -> Position | None:
        items = self._interactions()
        return self.vendor(items[0][2]).position if items else None

    @property
    def hint(self) -> str:
        if self.dialogue:
            return "Continue"
        if self.in_combat:
            if self._open:
                return "Their guard is open. Step in and counter."
            if self._note_left:
                return self._note
            if self.target and self.target.clip == "Heavy":
                return "The long windup commits their feet. Move clear or deflect late."
            return "Face a cut to guard it. Deflect at contact to create an opening."
        items = self._interactions()
        if items:
            return items[0][3]
        if self._note_left:
            return self._note
        if self.tracked >= 0:
            job = ERRANDS[self.tracked]
            if self.jobs[self.tracked] < len(job.stops):
                return job.stops[self.jobs[self.tracked]].prompt + "."
        return (
            "Walk up to the stallholders to hear their stories."
            if self.stage in (Stage.LANDING, Stage.LANE)
            else ""
        )

    def _talk(self) -> None:
        if self._lines:
            self._line += 1
            if self._line < len(self._lines):
                return
            action = self._talk_action
            self._lines = ()
            self.speaker = self._talker = ""
            if action == "story":
                if self.stage == Stage.LANE:
                    self._checkpoint = self._snapshot(Stage.LANE, self.player.position)
                    self.damage = 1
                    self._begin_fight(Stage.FIRST_FIGHT)
                    self._emit("stall", self.player)
                elif self.stage == Stage.RETURN:
                    self._set_stage(Stage.COMPLETE)
                    self._emit("complete", self.player)
            else:
                i = int(action[3:])
                self.jobs[i] += 1
                self.tracked = i
                job = ERRANDS[i]
                if self.jobs[i] == len(job.stops):
                    self.player.max_hp += 3
                    self.player.hp = min(self.player.max_hp, self.player.hp + 14)
                    self._note = f"{job.title} complete. Vitality +3."
                    self._note_left = 5
                    self._emit("favor", self.player)
                self._checkpoint = self._snapshot(self.stage, self.player.position)
            return
        available = self._interactions()
        if not available:
            return
        _, action, key, _ = available[0]
        person = self.vendor(key)
        self._talker, self.speaker, self._talk_action = key, person.name, action
        self._line = 0
        if action == "story":
            self._lines = (
                (
                    "Ren! They want a second berth fee. That money buys lunch for six families.",
                    "I kept the receipt. Look, their captain signed it himself.",
                    "Please, keep them away from the blue roll. My mother's pattern is inside.",
                )
                if self.stage == Stage.LANE
                else (
                    "You came back. Everyone else did, too. Even Mio has her plums stacked up again.",
                    "The old counter has a scar. I think I'll leave it. The whole street held it together.",
                    "Your ferry will be here any minute, Ren. Take a peach for the crossing.",
                )
            )
        else:
            i = int(action[3:])
            self._lines = ERRANDS[i].stops[self.jobs[i]].lines
        delta = person.position - self.player.position
        self.player.yaw = degrees(atan2(delta.x, delta.z))
        if self.player.clip != "Idle":
            self.player.start("Idle")
        self._emit("interact", self.player, at=person.position)

    def _begin_fight(self, stage: Stage) -> None:
        self._set_stage(stage)
        group = _FIGHTS[stage]
        for i, a in enumerate(self.enemies):
            a.visible = a.engaged = a.encounter == group
            if a.withdrawing:
                successor = next(
                    (f for f in self.enemies if f.id == _REGROUP.get(a.id)), None
                )
                a.withdrawing = bool(successor and successor.encounter > group)
                a.visible = a.withdrawing
            if a.engaged:
                a.cooldown = 0.25 + i % 3 * 0.17
            if a.id == "captain" and a.engaged:
                a.engaged = False
                a.start("Guard")
        self._previous_attacker = ""
        self._initiative = 0.8
        self._open = None
        self.target = min(
            self._foes(), key=lambda f: _distance(self.player.position, f.position)
        )
        self._emit("encounter", self.target)

    def _end_fight(self) -> None:
        group = _FIGHTS[self.stage]
        self.target = None
        self._open = None
        for a in self.enemies:
            a.engaged = False
            if a.encounter == group and group < 3:
                a.withdrawing = True
            arriving = any(
                f.withdrawing and _REGROUP.get(f.id) == a.id for f in self.enemies
            )
            a.visible = (
                a.withdrawing
                or a.encounter == group + 1
                and not arriving
                or group == 3
                and a.encounter == 3
            )
        if group == 1:
            self._set_stage(Stage.CROSSING)
            self._save()
        elif group == 2:
            self._set_stage(Stage.SQUARE)
            self._save()
        else:
            self.damage = 2
            self._set_stage(Stage.RETURN)
            self._emit("surrender", self.enemies[-1])
            self._emit("stall", self.player)
        self.player.start("Idle")
        self._note = (
            "The collectors are falling back to the bridge."
            if group == 1
            else "The customs house is beyond the bridge."
            if group == 2
            else "Sumi lowers his hands. The shutters are opening."
        )
        self._note_left = 4.0

    def _move(self, f: Fighter, direction: Position, speed: float) -> None:
        vel = direction.scaled(speed)
        if f is self.player:
            z = f.position.z
            high = {Stage.LANDING: 25.0, Stage.LANE: 42.0}.get(self.stage, 120.0)
            low = -2.0
            if self.in_combat:
                center = _ARENAS[_FIGHTS[self.stage]]
                low, high = center - 10.5, center + 11.5
            vel = Position(
                x=vel.x, z=max((low - z) / TICK, min((high - z) / TICK, vel.z))
            )
        old = f.position
        f.body.step(TICK, planar_velocity=vel)
        f.step_left -= _distance(old, f.position)
        if f.step_left <= 0:
            self._emit("step", f)
            f.step_left = 0.85 if speed < 2.5 else 1.25

    def _make_space(self) -> None:
        fighters = [self.player, *self._foes()]
        for i, a in enumerate(fighters):
            for b in fighters[i + 1 :]:
                delta = b.position - a.position
                distance = hypot(delta.x, delta.z)
                if distance >= 0.70:
                    continue
                direction = (
                    _unit(delta.x, delta.z) if distance > 0.001 else facing(a.yaw)
                )
                push = direction.scaled((0.70 - distance) * 0.5 / TICK)
                a.body.step(TICK, planar_velocity=push.scaled(-1))
                b.body.step(TICK, planar_velocity=push)

    def _face_target(self, f: Fighter, target: Fighter) -> None:
        _turn(f, target.position - f.position)

    def _hero(self, cmd: Command) -> None:
        p = self.player
        foes = self._foes()
        if self.target and not self.target.alive:
            self.target = None
        if foes and (cmd.cycle or cmd.lock):
            ordered = sorted(foes, key=lambda a: _distance(p.position, a.position))
            if cmd.cycle and self.target in ordered:
                self.target = ordered[(ordered.index(self.target) + 1) % len(ordered)]
            else:
                self.target = None if self.target and not cmd.cycle else ordered[0]
        key = next(
            (
                name
                for name, down in (
                    ("Dodge", cmd.dodge),
                    ("Parry", cmd.parry),
                    ("Heavy", cmd.heavy),
                    ("Light1", cmd.light),
                )
                if down
            ),
            "",
        )
        if key:
            self._buffer = key
            self._buffer_time = 0.21
        else:
            self._buffer_time = max(0, self._buffer_time - TICK)
        step = _unit(cmd.move_x, cmd.move_z)
        amount = min(1.0, hypot(cmd.move_x, cmd.move_z))
        if self.target and p.free:
            self._face_target(p, self.target)
        combo = p.clip == "Light1" and p.clip_time >= CLIPS["Light1"].active_end + 0.08
        counter = (
            p.clip == "Parry" and self._open is not None and self._buffer in STRIKES
        )
        if (
            self._buffer_time > 0
            and not p.stagger
            and (p.free or counter or combo and self._buffer == "Light1")
        ):
            name = self._buffer
            self._buffer_time = 0
            if name == "Light1" and combo:
                name = "Light2"
            if name == "Dodge":
                p.direction = step if amount else facing(p.yaw).scaled(-1)
                self._emit("dodge", p)
            elif name in STRIKES:
                nearby = self.target or (
                    min(foes, key=lambda a: _distance(a.position, p.position))
                    if foes
                    else None
                )
                if nearby and _distance(nearby.position, p.position) < 1.9:
                    self._face_target(p, nearby)
            p.start(name)
        if not p.free or p.stagger:
            return
        guarding = cmd.guard
        if amount > 0.08:
            if self.target is None:
                _turn(p, step)
            sprint = cmd.run and not guarding
            speed = (
                0.83
                if guarding
                else 3.55
                if sprint
                else (1.95 if self.in_combat else 1.65)
            )
            self._move(p, step, speed * amount)
            clip = "Guard" if guarding else "Run" if sprint else "Walk"
        else:
            clip = "Guard" if guarding else "Idle"
        if clip != p.clip:
            p.start(clip)

    def _ai(self) -> None:
        foes = self._foes()
        if not foes:
            return
        self._initiative = max(0, self._initiative - TICK)
        player = self.player
        committed = any(a.clip in STRIKES for a in foes)
        eligible = [a for a in foes if a.cooldown <= 0 and a.free and not a.stagger]
        ordered = sorted(
            eligible,
            key=lambda a: (
                a.id == self._previous_attacker,
                _distance(a.position, player.position),
            ),
        )
        duelist = ordered[0] if ordered else None
        for i, a in enumerate(foes):
            if not a.free or a.stagger:
                continue
            d = _distance(a.position, player.position)
            direction = _unit(
                player.position.x - a.position.x, player.position.z - a.position.z
            )
            _turn(a, direction, 520)
            if a is duelist and not committed and d < 1.4 and self._initiative <= 0:
                pattern = {
                    "bandit_1": ("Light1", "Light2", "Heavy"),
                    "bandit_2": ("Heavy", "Light1", "Light2"),
                    "bandit_3": ("Light2", "Heavy", "Light1"),
                    "bandit_4": ("Light2", "Light1", "Heavy", "Light2", "Heavy"),
                }[a.model]
                a.start(pattern[a.tempo % len(pattern)])
                a.tempo += 1
                self._previous_attacker = a.id
                self._initiative = 0.72
                committed = True
                continue
            pressure = a is duelist and not committed
            # Off-turn fighters take flank stations, leaving a visible gap on the approach.
            reach = 1.08 if pressure else 2.05 + 0.22 * (i % 2)
            if d > reach + 0.18:
                if pressure:
                    v = direction
                else:
                    side = 1 if i % 2 == 0 else -1
                    v = _unit(
                        direction.x + side * 0.5 * direction.z,
                        direction.z - side * 0.5 * direction.x,
                    )
                self._move(a, v, 2.1 if pressure else 1.42)
                if a.clip != "Walk":
                    a.start("Walk")
            elif d < 0.65:
                self._move(a, direction.scaled(-1), 0.78)
            elif a.clip != "Guard":
                a.start("Guard")

    def _contact(self, attacker: Fighter, target: Fighter, point: Position) -> None:
        move = attacker.clip
        exposed = self._open == target.id or target.stagger > 0.01
        front = (
            facing(target.yaw).dot(
                _unit(
                    attacker.position.x - target.position.x,
                    attacker.position.z - target.position.z,
                )
            )
            > -0.15
        )
        if target.clip == "Dodge" and 0.09 <= target.clip_time <= 0.40:
            return
        if target.clip == "Parry" and 0.09 <= target.clip_time <= 0.25 and front:
            attacker.start("Hit")
            attacker.stagger = 0.83
            self._open = attacker.id
            self._initiative = 1.12
            attacker.posture = min(attacker.max_posture, attacker.posture + 22)
            self._emit("deflect", target, attacker, point)
            self.hitstop = 5
            return
        block = front and target.clip in ("Guard", "Parry") and not exposed
        if block:
            target.posture += 31 if move == "Heavy" else 16
            self._emit("guard", attacker, target, point)
            if target.posture < target.max_posture:
                self.hitstop = 2
                return
            self._emit("break", attacker, target, point)
            target.posture = 0
            self._open = target.id
            self._initiative = 1.02
        else:
            damage = (26 if move == "Heavy" else 17 if move == "Light2" else 14) + (
                10 if exposed else 0
            )
            if attacker is not self.player:
                damage = round(damage * 0.72)
            target.hp = max(0, target.hp - damage)
            self._emit("counter" if exposed else "impact", attacker, target, point)
            if exposed:
                self._open = None
        self.hitstop = 4 if move == "Heavy" or exposed else 2
        if not target.alive:
            if target is self.player:
                target.start("Fall")
                self._set_stage(Stage.DEFEAT)
                self._emit("defeat", target)
            else:
                target.start("Surrender" if target.encounter == 3 else "Fall")
                target.engaged = False
                self._emit("yield", target, attacker)
            return
        target.start("Hit")
        target.stagger = 0.89 if block else 0.31

    def _animate(self, f: Fighter) -> None:
        if f.withdrawing:
            # The same collector runs to the placement used in the next
            # encounter. Sedge leaves the quay through the square's east gate.
            next_foe = next(
                (a for a in self.enemies if a.id == _REGROUP.get(f.id)), None
            )
            goal = next_foe.position if next_foe else Position(x=6.5, z=94.0)
            if f.clip == "Fall" and f.clip_time < 0.52:
                f.clip_time += TICK
                return
            if f.clip == "Fall":
                f.start("Hit")
            if f.clip == "Hit" and f.clip_time < 0.26:
                f.clip_time += TICK
                return
            if _distance(f.position, goal) < 0.15:
                f.visible = f.withdrawing = False
                if next_foe:
                    next_foe.visible = True
                return
            if f.clip != "Run":
                f.start("Run")
            direction = _unit(goal.x - f.position.x, goal.z - f.position.z)
            _turn(f, direction, 590)
            self._move(f, direction, 4.6)
            f.clip_time = (f.clip_time + TICK) % CLIPS["Run"].duration
            return
        clip = f.clip
        spec = CLIPS[clip]
        old = f.clip_time
        new = old + TICK
        f.clip_time = new
        f.cooldown = max(0, f.cooldown - TICK)
        f.stagger = max(0, f.stagger - TICK)
        if self._open == f.id and f.stagger == 0:
            self._open = None
        if clip in LOOPS:
            f.clip_time %= spec.duration
            if f.free and f.cooldown == 0:
                f.posture = max(0, f.posture - 4 * TICK)
            return
        if not f.alive:
            f.clip_time = min(new, spec.duration)
            return
        if clip == "Dodge" and spec.active_start <= new <= spec.active_end:
            self._move(f, f.direction, 4.65)
        if clip in STRIKES:
            pos = f.position
            if spec.active_start - 0.10 <= new <= spec.active_start + 0.07:
                self._move(f, facing(f.yaw), 1.5 if clip == "Heavy" else 0.92)
            lo, hi = max(old, spec.active_start), min(new, spec.active_end)
            if lo <= hi:
                trace = self._blades[f.model, clip]
                a, b = trace.at(lo)
                c, d = trace.at(hi)
                prev = (world_socket(a, pos, f.yaw), world_socket(b, pos, f.yaw))
                curr = (
                    world_socket(c, f.position, f.yaw),
                    world_socket(d, f.position, f.yaw),
                )
                if old < spec.active_start <= new:
                    self._emit(
                        "swing", f, at=prev[0] + (prev[1] - prev[0]).scaled(0.63)
                    )
                targets = self._foes() if f is self.player else [self.player]
                for other in targets:
                    if (
                        other.id in f.hits
                        or not other.alive
                        or _distance(f.position, other.position) > 2.8
                    ):
                        continue
                    point = swept_contact(
                        prev, curr, other.position, other.height, 0.33
                    )
                    if point is not None:
                        f.hits.add(other.id)
                        self._contact(f, other, point)
                        if f.clip != clip:
                            break
        if f.clip == clip and new >= spec.duration and f.stagger <= 0:
            if clip in STRIKES and f is not self.player:
                f.cooldown = 0.76 if clip == "Heavy" else 0.53
            f.start("Idle")

    def _progress(self) -> None:
        z = self.player.position.z
        if self.stage == Stage.LANDING and z >= 21.8:
            self._set_stage(Stage.LANE)
        elif self.stage == Stage.CROSSING and z >= 62.5:
            self._begin_fight(Stage.SECOND_FIGHT)
        elif self.stage == Stage.SQUARE and z >= 98.0:
            self._begin_fight(Stage.LAST_FIGHT)
        elif self.stage == Stage.SQUARE and z >= 93 and self._checkpoint.feet.z < 93:
            self._save()
        elif self.in_combat and not self._foes():
            captain = self.enemies[-1]
            if self.stage == Stage.LAST_FIGHT:
                if captain.alive:
                    captain.engaged = True
                    self.target = captain
                    captain.start("Idle")
                    self._initiative = 0.40
                    self._emit("captain", captain)
                    return
                if captain.clip_time < 1.45:
                    return
            self._end_fight()

    def step(self, cmd: Command = Command()) -> tuple[Event, ...]:
        self._events.clear()
        if self.stage == Stage.DEFEAT and (cmd.retry or cmd.interact):
            self._restore()
            return tuple(self._events)
        if self.stage == Stage.COMPLETE and (cmd.retry or cmd.interact):
            self._reset()
            return ()
        if cmd.pause and self.stage not in (Stage.DEFEAT, Stage.COMPLETE):
            self.paused = not self.paused
            self._emit("pause" if self.paused else "resume", self.player)
            return tuple(self._events)
        if self.paused:
            return ()
        self.ticks += 1
        self.stage_time += TICK
        if self.stage in (Stage.DEFEAT, Stage.COMPLETE):
            if self.stage == Stage.DEFEAT:
                self._animate(self.player)
            return ()
        self._note_left = max(0, self._note_left - TICK)
        if self.hitstop:
            self.hitstop -= 1
            if cmd.light or cmd.heavy or cmd.dodge or cmd.parry:
                self._buffer = (
                    "Dodge"
                    if cmd.dodge
                    else "Parry"
                    if cmd.parry
                    else "Heavy"
                    if cmd.heavy
                    else "Light1"
                )
                self._buffer_time = 0.18
            return ()
        if cmd.journal:
            active = [
                i for i, j in enumerate(ERRANDS) if 0 < self.jobs[i] < len(j.stops)
            ]
            if active:
                self.tracked = (
                    active[(active.index(self.tracked) + 1) % len(active)]
                    if self.tracked in active
                    else active[0]
                )
        reading = bool(self._lines)
        if cmd.interact and not self.in_combat:
            self._talk()
        if not reading and not self._lines:
            self._hero(cmd)
            self._ai()
            if self.in_combat:
                self._make_space()
            self._animate(self.player)
            for f in self.enemies:
                if f.visible and self.player.alive:
                    self._animate(f)
            self._progress()
        else:
            self.player.clip_time = (self.player.clip_time + TICK) % CLIPS[
                "Idle"
            ].duration
        danger = _ARENAS.get(_FIGHTS.get(self.stage, 0))
        update_crowd(
            self.crowd,
            TICK,
            self.ground,
            self.player.position,
            danger,
            self.damage == 2,
            self._talker,
            self.damage,
        )
        return tuple(self._events)
