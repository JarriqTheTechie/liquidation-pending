"""Replay a measured shrine ascent using ordinary movement, attacks and parries."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
from math import hypot

from engine.geometry import Position

from . import shrine
from .duel import TICK, Command, Fighter, Mission, Stage
from .duel_moves import CLIPS, STRIKES


def _toward(start: Position, end: Position) -> tuple[float, float, float]:
    dx, dz = end.x - start.x, end.z - start.z
    length = hypot(dx, dz)
    return dx / max(length, 0.001), dz / max(length, 0.001), length


def demonstration(mission: Mission) -> Command:
    """A reproducible player for native performance runs and headless acceptance."""
    p = mission.player
    if mission.stage in (Stage.OPENING, Stage.ENDING):
        return Command(interact=mission.phase_time >= 1.5)
    if mission.stage == Stage.BELL:
        x, z, d = _toward(p.position, shrine.BELL)
        return Command(move_x=x, move_z=z, interact=d < 3)
    if mission.stage in (Stage.DEFEAT, Stage.VICTORY):
        return Command()
    foes = sorted(
        (a for a in mission.enemies if a.engaged and a.alive),
        key=lambda a: _toward(p.position, a.position)[2],
    )
    if not foes:
        x, z, _ = _toward(p.position, shrine.BELL)
        return Command(move_x=x, move_z=z)
    close = foes[0]
    if close.clip == "Break":
        x, z, d = _toward(p.position, close.position)
        return Command(move_x=x, move_z=z, light=d < 1.40, lock=mission.target is None)
    for foe in foes:
        x, z, d = _toward(p.position, foe.position)
        if foe.clip in STRIKES:
            frame = CLIPS[foe.clip]
            if foe.clip == "AttackStorm" and foe.shock:
                sx, sz, dist = _toward(foe.shock, p.position)
                if dist < 2.95:
                    # Read the available floor: a fixed world-right sidestep
                    # can pin the player against the bridge or terrace railing.
                    if dist <= 0.05 or (
                        abs(p.position.x) > shrine.half_width(p.position.z) - 1.5
                        and sx * p.position.x > 0
                    ):
                        sx, sz = (-1.0 if p.position.x > 0 else 1.0), 0.0
                    return Command(
                        move_x=sx,
                        move_z=sz,
                        dodge=frame.active_start - 0.28
                        < foe.clip_time
                        < frame.active_start,
                    )
            if d < foe.spacing + 0.84 and foe.clip_time < frame.active_end:
                return Command(
                    move_x=x if d > 1.08 else 0,
                    move_z=z if d > 1.08 else 0,
                    parry=frame.active_start - 0.12
                    <= foe.clip_time
                    <= frame.active_start - 0.08,
                    lock=mission.target is None,
                    cycle=mission.target is not None and mission.target is not foe,
                )
    x, z, d = _toward(p.position, close.position)
    can_press = p.free or (
        p.clip in ("Light1", "Light2") and p.clip_time > CLIPS[p.clip].active_end + 0.07
    )
    # Season each punish according to the recovery available. The heavy is used
    # against idle guard or a long overhead; short recoveries get a quick cut.
    punish = (
        close.clip in ("Hit", "Break") or close.clip_time > CLIPS[close.clip].active_end
    )
    return Command(
        move_x=x if d > 1.03 else 0,
        move_z=z if d > 1.03 else 0,
        light=can_press and d < 1.46 and (punish or close.cooldown < 0.69),
        heavy=p.free and d < 1.39 and close.free and close.cooldown >= 0.69,
        lock=mission.target is None,
        cycle=mission.target is not None and mission.target is not close,
    )


class MeasuredWalk:
    """Walk the overlooks and duel with discrete taps and imperfect timing.

    This input profile is a repeatable pacing reference, not a human playtest.
    After a defeat it remembers the attacks it has already seen.
    """

    def __init__(self, *, practice: bool = True) -> None:
        self.practice = practice
        self.enter_trial = False
        self.route = [
            Position(x=6.2, z=7.4),
            Position(x=2, z=15),
            Position(x=-0.8, z=28),
            Position(x=-6.2, z=35.6),
            Position(x=0, z=46),
            Position(x=-3.6, z=55),
            Position(x=-1, z=65),
            Position(x=2.8, z=82),
            Position(x=-5.5, z=96.1),
            Position(x=0, z=104),
            Position(x=4, z=116),
            shrine.BELL,
        ]
        self.waypoint = 0
        self.intents: set[tuple[int, str, int]] = set()
        self.opponents: dict[str, Fighter] = {}
        self.last_attack = -1000
        self.attempts = 0
        self.guards = 0
        self.visited: set[int] = set()
        self.read_until = -1
        self.last_hp = 100
        self.releases: dict[tuple[str, str], float] = {}

    def __call__(self, game: Mission) -> Command:
        # Learn the actual point of contact of an unfamiliar animated attack.
        # This matters for the guardian's high sweep and delayed overhead.
        if game.player.hp < self.last_hp:
            for enemy in game.enemies:
                if enemy.clip in STRIKES and enemy.clip != "AttackStorm":
                    timing = CLIPS[enemy.clip]
                    if timing.active_start <= enemy.clip_time <= timing.active_end:
                        key = (enemy.model, enemy.clip)
                        prior = self.releases.get(key, timing.active_start)
                        self.releases[key] = prior + 0.44 * (enemy.clip_time - prior)
        self.last_hp = game.player.hp
        if game.stage == Stage.DEFEAT:
            if game.phase_time < 2:
                return Command()
            self.attempts += 1
            self.waypoint = 8 if game.checkpoint else 0
            return Command(retry=True)
        if game.stage in (Stage.OPENING, Stage.ENDING):
            return Command()
        p = game.player
        if game.trial and (
            not p.alive or not game.enemies[game.trial.votive.actor_index].alive
        ):
            return Command()
        foes = sorted(
            (f for f in game.enemies if f.engaged and f.alive),
            key=lambda f: _toward(p.position, f.position)[2],
        )
        if not foes:
            if game.ticks < self.read_until:
                return Command()
            if self.enter_trial:
                self.enter_trial = False
                return Command(interact=True)
            while self.waypoint < len(self.route) - 1:
                point = self.route[self.waypoint]
                if (
                    point.z >= p.position.z - 1.5
                    and _toward(p.position, point)[2] > 0.8
                ):
                    break
                if (
                    self.waypoint in (0, 3, 8)
                    and self.waypoint not in self.visited
                    and _toward(p.position, point)[2] < 1
                ):
                    self.visited.add(self.waypoint)
                    self.enter_trial = self.practice
                    self.read_until = game.ticks + int(4.5 / TICK)
                    return Command(interact=True)
                self.waypoint += 1
            x, z, d = _toward(p.position, self.route[self.waypoint])
            return Command(
                move_x=x * 0.40,
                move_z=z * 0.40,
                interact=game.stage == Stage.BELL and d < 2.6,
            )
        foe = foes[0]
        x, z, d = _toward(p.position, foe.position)
        move = Command(
            move_x=x * 0.38 if d > 1.06 else 0,
            move_z=z * 0.38 if d > 1.06 else 0,
            lock=game.target is None,
            cycle=game.target is not None and game.target is not foe,
        )
        threat = next(
            (
                e
                for e in foes
                if e.clip in STRIKES and e.clip_time < CLIPS[e.clip].active_end
            ),
            None,
        )
        if threat is not None:
            if self.opponents.get(threat.id) is not threat:
                self.opponents[threat.id] = threat
                self.intents = {sig for sig in self.intents if sig[1] != threat.id}
            timing = CLIPS[threat.clip]
            if threat.clip == "AttackStorm":
                return demonstration(game)
            signature = (self.attempts, threat.id, threat.action_id)
            # First sightings tend to draw an early parry; subsequent taps
            # land closer to the marked release, including occasional late ones.
            offsets = (0.46, 0.27, 0.17, 0.12, 0.08, 0.15, 0.11)
            early = (
                offsets[min(self.guards, 2)]
                if self.guards < 3
                else offsets[2 + self.guards % 5]
            )
            release = self.releases.get(
                (threat.model, threat.clip), timing.active_start
            )
            if (
                signature not in self.intents
                and threat.clip_time >= release - early
                and p.free
            ):
                self.intents.add(signature)
                self.guards += 1
                if game.trial and game.trial.lesson == "evade":
                    side = -1 if self.guards % 2 else 1
                    return Command(move_x=z * side, move_z=-x * side, dodge=True)
                return replace(move, parry=True)
            return move
        if foe.clip == "Break" and d < 1.4 and p.free:
            self.last_attack = game.ticks
            return replace(move, light=True)
        # Look for a visible recovery. Tap once during the opening and leave
        # enough room to watch the next tell. A second tap occasionally chains.
        recovery = foe.clip in STRIKES and foe.clip_time > CLIPS[foe.clip].active_end
        opening = foe.clip == "Hit" or (foe.free and foe.cooldown > 0.28) or recovery
        if d < 1.40 and opening and game.ticks - self.last_attack >= 47 and p.free:
            self.last_attack = game.ticks
            if game.trial and game.trial.lesson == "heavy":
                return replace(move, heavy=True)
            return replace(move, light=True)
        combo_lesson = game.trial and game.trial.lesson == "finish"
        if (
            p.clip in ("Light1", "Light2")
            and p.clip_time > CLIPS[p.clip].active_end + 0.08
            and (self.guards % 4 == 0 or combo_lesson)
            and game.ticks - self.last_attack > 22
        ):
            self.last_attack = game.ticks
            return replace(move, light=True)
        return move


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--walkthrough",
        action="store_true",
        help="walk scenic turns using measured, fallible single taps",
    )
    parser.add_argument(
        "--skip-trials",
        action="store_true",
        help="visit and read each rack without entering its practice duel",
    )
    args = parser.parse_args()
    game = Mission()
    player = (
        MeasuredWalk(practice=not args.skip_trials)
        if args.walkthrough
        else demonstration
    )
    counts: Counter[str] = Counter()
    prior = game.stage
    for _ in range(int(15 * 60 / TICK)):
        events = game.step(player(game))
        counts.update(event.kind for event in events)
        for event in events:
            if event.kind in ("trial_start", "trial_complete", "trial_leave"):
                print(
                    f"{game.ticks * TICK:6.1f}s   {event.kind:14s}   cords {len(game.completed_trials)}",
                    flush=True,
                )
        if game.stage != prior:
            print(
                f"{game.ticks * TICK:6.1f}s   {game.stage.value:10s}   courier {game.player.hp} HP"
            )
            prior = game.stage
        if game.stage == Stage.VICTORY or (
            not args.walkthrough and game.stage == Stage.DEFEAT
        ):
            break
    print("Events", dict(sorted(counts.items())))
    if game.stage != Stage.VICTORY:
        raise RuntimeError(
            f"Replay ended in {game.stage.value} at {game.player.position}"
        )


if __name__ == "__main__":
    main()
