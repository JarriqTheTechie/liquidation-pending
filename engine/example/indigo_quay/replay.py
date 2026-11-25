"""Replay the direct rescue or a visit to every counter using fixed-tick player inputs."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
from math import hypot

from engine.geometry import Position

from .market_stories import ERRANDS
from .mission import Command, Mission, Stage
from .sword import CLIPS, STRIKES, TICK


def _toward(a: Position, b: Position) -> tuple[float, float, float]:
    x, z = b.x - a.x, b.z - a.z
    d = hypot(x, z)
    return x / max(d, 0.001), z / max(d, 0.001), d


def _approach(
    game: Mission, point: Position, *, talk: bool, run: bool, strength: float = 1
) -> Command:
    x, z, d = _toward(game.player.position, point)
    if talk and d < 1.55:
        return Command(interact=True)
    return Command(move_x=x * strength, move_z=z * strength, run=run)


def demonstration(game: Mission) -> Command:
    """An input driver for reproducible media captures and the direct route."""
    if game.stage == Stage.DEFEAT:
        return Command(retry=True)
    if game.stage == Stage.COMPLETE:
        return Command()
    if game.dialogue:
        return Command(interact=True)
    if not game.in_combat:
        return _approach(
            game,
            game.destination,
            talk=game.stage in (Stage.LANE, Stage.RETURN),
            run=True,
        )
    p = game.player
    foes = sorted(
        (a for a in game.enemies if a.alive and a.engaged),
        key=lambda a: _toward(p.position, a.position)[2],
    )
    if not foes:
        return Command()
    target = next(
        (
            a
            for a in foes
            if a.stagger > 0.18 and _toward(p.position, a.position)[2] < 1.65
        ),
        next(
            (
                a
                for a in foes
                if a.clip in STRIKES
                and a.clip_time < CLIPS[a.clip].active_end
                and _toward(p.position, a.position)[2] < 1.95
            ),
            foes[0],
        ),
    )
    x, z, d = _toward(p.position, target.position)
    pursue = Command(
        move_x=x if d > 1.06 else 0,
        move_z=z if d > 1.06 else 0,
        lock=game.target is None,
        cycle=game.target is not None and game.target is not target,
    )
    if target.clip in STRIKES and target.clip_time < CLIPS[target.clip].active_end:
        window = CLIPS[target.clip].active_start
        return replace(
            pursue,
            guard=d < 1.7,
            parry=d < 1.75 and window - 0.075 <= target.clip_time <= window - 0.041,
        )
    if d > 1.52:
        return pursue
    punish = target.stagger > 0
    if game.stage == Stage.LAST_FIGHT:
        # In the square the two collectors can approach from opposite sides.
        # Keep the feet free to turn until one commits, then take one counter.
        return replace(
            pursue, guard=True, light=punish and (p.free or p.clip == "Parry")
        )
    combo = p.clip == "Light1" and p.clip_time >= CLIPS["Light1"].active_end + 0.08
    return replace(
        pursue,
        light=combo
        or punish
        and p.clip == "Parry"
        or p.free
        and (punish or target.clip != "Guard"),
        heavy=p.free and not punish and target.clip == "Guard",
    )


class FirstVisit:
    """An exploratory walk: every delivery, lines read at 200 words/min and full defense."""

    def __init__(self) -> None:
        self.text = ""
        self.advance_at = 0

    def __call__(self, game: Mission) -> Command:
        if game.dialogue:
            if game.dialogue != self.text:
                self.text = game.dialogue
                self.advance_at = game.ticks + round(
                    (0.35 + len(self.text.split()) * 0.30) / TICK
                )
            return Command(interact=game.ticks >= self.advance_at)
        self.text = ""
        if game.in_combat or game.stage in (Stage.DEFEAT, Stage.COMPLETE):
            return demonstration(game)
        # Deliveries fit naturally around each blockade. Carrying the cargo
        # down the center of the road keeps both bridge approaches in sight.
        available = {
            Stage.LANDING: ((0, 4), (1, 1)),
            Stage.CROSSING: ((1, 4), (2, 4)),
            Stage.SQUARE: ((3, 4),),
            Stage.RETURN: ((3, 4), (4, 4)),
        }.get(game.stage, ())
        for index, count in available:
            if game.jobs[index] < count:
                who = ERRANDS[index].stops[game.jobs[index]].person
                goal = game.vendor(who).position
                return _approach(game, goal, talk=True, run=False, strength=0.86)
        return _approach(
            game,
            game.destination,
            talk=game.stage in (Stage.LANE, Stage.RETURN),
            run=False,
            strength=0.86,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--first-visit",
        "--walkthrough",
        action="store_true",
        help="Read conversations and complete all five deliveries.",
    )
    args = parser.parse_args()
    game = Mission()
    inputs = FirstVisit() if args.first_visit else demonstration
    counts: Counter[str] = Counter()
    for tick in range(60 * 60 * 19):
        events = game.step(inputs(game))
        counts.update(e.kind for e in events)
        if any(e.kind in {"stage", "checkpoint", "favor", "captain"} for e in events):
            print(
                f"{tick * TICK:7.2f}s  {game.stage.value:14} HP {game.player.hp:3}  deliveries {game.jobs}",
                flush=True,
            )
        if game.stage == Stage.COMPLETE:
            print(
                f"{tick + 1} ticks, {(tick + 1) * TICK / 60:.2f} minutes. {dict(counts)}"
            )
            return
    raise RuntimeError(
        f"Replay stalled in {game.stage} at {game.player.position}, jobs {game.jobs}."
    )


if __name__ == "__main__":
    main()
