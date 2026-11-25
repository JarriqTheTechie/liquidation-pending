"""Market fight animation windows and contact data sampled from the cast GLBs."""

import json
from functools import cache
from math import ceil
from pathlib import Path

from engine import AssetDirectory, Model, Scene
from engine.example.stormbell.duel_blades import Trace
from engine.example.stormbell.duel_moves import ClipTiming
from engine.geometry import Position

TICK = 1 / 60
CLIPS = {
    "Idle": ClipTiming(2.4),
    "Walk": ClipTiming(1.05),
    "Run": ClipTiming(0.76),
    "Work": ClipTiming(3.6),
    "Guard": ClipTiming(1.6),
    "Light1": ClipTiming(0.82, 0.31, 0.46),
    "Light2": ClipTiming(0.95, 0.36, 0.53),
    "Heavy": ClipTiming(1.38, 0.65, 0.87),
    "Parry": ClipTiming(0.63, 0.09, 0.25),
    "Dodge": ClipTiming(0.70, 0.09, 0.40),
    "Hit": ClipTiming(0.47),
    "Fall": ClipTiming(1.3),
    "Surrender": ClipTiming(2.1),
}
STRIKES = ("Light1", "Light2", "Heavy")
LOOPS = frozenset(("Idle", "Walk", "Run", "Work", "Guard"))
ASSETS = Path(__file__).parent / "assets"
TRACE_FILE = ASSETS / "sword_paths.json"


@cache
def traces() -> dict[tuple[str, str], Trace]:
    raw = json.loads(TRACE_FILE.read_text(encoding="utf8"))
    result = {}
    for model, moves in raw.items():
        for clip, samples in moves.items():
            spec = CLIPS[clip]
            poses = tuple(
                (Position(x=a, y=b, z=c), Position(x=d, y=e, z=f))
                for a, b, c, d, e, f in samples
            )
            result[model, clip] = Trace(spec.active_start, spec.active_end, poses)
    return result


def bake() -> None:
    assets = AssetDirectory(ASSETS)
    out: dict[str, dict[str, list[list[float]]]] = {}
    for model in ("ren", "bandit_1", "bandit_2", "bandit_3", "bandit_4"):
        scene = Scene()
        actor = scene.model(scene.add(Model(f"models/cast/{model}.glb")), assets)
        heel, point = actor.part("BladeBase"), actor.part("BladeTip")
        out[model] = {}
        for clip in STRIKES:
            spec = CLIPS[clip]
            play = actor.play(clip)
            if abs(play.duration - spec.duration) > 0.012:
                raise ValueError(
                    f"{model}/{clip}: expected {spec.duration}s, got {play.duration}s"
                )
            count = ceil((spec.active_end - spec.active_start) * 120)
            samples = []
            for i in range(count + 1):
                play.seek(
                    spec.active_start
                    + (spec.active_end - spec.active_start) * i / count
                )
                a, b = heel.to_world(Position()), point.to_world(Position())
                samples.append([round(v, 5) for v in (a.x, a.y, a.z, b.x, b.y, b.z)])
            out[model][clip] = samples
    TRACE_FILE.write_text(
        json.dumps(out, separators=(",", ":")) + "\n", encoding="utf8"
    )
    traces.cache_clear()


if __name__ == "__main__":
    bake()
