"""Bake attack sockets from shipped skinned GLBs and interpolate them at simulation time."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from math import ceil
from pathlib import Path

from engine import AssetDirectory, Model, Scene
from engine.geometry import Position

from .duel_moves import CLIPS, STRIKES

ROOT = Path(__file__).parent / "assets"
TABLE = ROOT / "blade_paths.json"


@dataclass(frozen=True, slots=True)
class Trace:
    start: float
    end: float
    poses: tuple[tuple[Position, Position], ...]

    def at(self, t: float) -> tuple[Position, Position]:
        f = max(0.0, min(1.0, (t - self.start) / (self.end - self.start))) * (
            len(self.poses) - 1
        )
        i = min(int(f), len(self.poses) - 2)
        a, b = self.poses[i]
        c, d = self.poses[i + 1]
        return a + (c - a).scaled(f - i), b + (d - b).scaled(f - i)


@cache
def traces() -> dict[tuple[str, str], Trace]:
    raw = json.loads(TABLE.read_text(encoding="utf8"))
    result = {}
    for model, clips in raw.items():
        for clip, points in clips.items():
            timing = CLIPS[clip]
            samples = tuple(
                (Position(x=p[0], y=p[1], z=p[2]), Position(x=p[3], y=p[4], z=p[5]))
                for p in points
            )
            result[model, clip] = Trace(timing.active_start, timing.active_end, samples)
    return result


def bake() -> None:
    assets = AssetDirectory(ROOT)
    result: dict[str, dict[str, list[list[float]]]] = {}
    for model in ("courier", "sentinel", "warden", "guardian"):
        scene = Scene()
        actor = scene.model(scene.add(Model(f"models/actors/{model}.glb")), assets)
        base, tip = actor.part("BladeBase"), actor.part("BladeTip")
        clips: dict[str, list[list[float]]] = {}
        for name in actor.clip_names:
            if name not in STRIKES or name == "AttackStorm":
                continue
            timing = CLIPS[name]
            actor.set_clip_events(name, timing.markers)
            playback = actor.play(name)
            if abs(playback.duration - timing.duration) > 0.01:
                raise ValueError(
                    f"{model}/{name} clip timing differs from the combat timeline"
                )
            count = ceil((timing.active_end - timing.active_start) * 120)
            points = []
            for i in range(count + 1):
                playback.seek(
                    timing.active_start
                    + (timing.active_end - timing.active_start) * i / count
                )
                a, b = base.to_world(Position()), tip.to_world(Position())
                points.append([round(v, 5) for v in (a.x, a.y, a.z, b.x, b.y, b.z)])
            clips[name] = points
        result[model] = clips
    TABLE.write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf8")
    traces.cache_clear()


if __name__ == "__main__":
    bake()
