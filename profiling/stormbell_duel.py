"""Capture live 1080p Stormbell frames or time the bridge and guardian transition."""

import argparse
import os
from collections import defaultdict
from contextlib import ExitStack
from importlib import import_module
from itertools import count
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter
from unittest.mock import patch

import engine
from engine import _gpu_types as t
from engine import _mesh
from engine.example.stormbell.duel import TICK, Mission, Stage
from engine.example.stormbell.duel_replay import demonstration
from engine.example.stormbell.game import Stormbell, look_at
from engine.example.stormbell.renderer import ShrineRenderer
from engine.geometry import Position


def landmarks() -> dict[str, int]:
    game = Mission()
    frames = {"vista": 65}
    for tick in range(1, 54001):
        events = game.step(demonstration(game))
        for e in events:
            if e.kind == "deflect":
                frames.setdefault("parry", tick + 2)
            if e.kind == "shock" and "phase" in frames:
                frames.setdefault("lightning", tick + 4)
            if e.kind == "phase":
                frames["phase"] = tick
            if e.kind == "encounter" and e.actor == "bridge_sentinel":
                frames["bridge"] = tick
        if game.stage == Stage.VICTORY:
            frames["ending"] = tick - 30
            break
        if game.stage == Stage.DEFEAT:
            raise RuntimeError("Duel replay fell in battle")
    if any(k not in frames for k in ("parry", "bridge", "phase", "ending")):
        raise RuntimeError(f"Replay missed an encounter: {frames}")
    return frames


def verify(
    backend: str, quality: str, output: Path | None, *, audio: bool = False
) -> None:
    os.environ["SDL_GPU_DRIVER"] = backend
    marks = landmarks()
    g = Stormbell(cinematic=quality == "cinematic", mute=not audio)
    m = g.mission
    # Frame ranges are centered on actual events reached by the ordinary combat inputs.
    if output:
        output.mkdir(parents=True, exist_ok=True)
        shots = {
            marks["vista"]: "vista",
            180: "courier",
            marks["parry"]: "parry",
            marks["bridge"] + 65: "bridge",
            marks["phase"] + 55: "tempest",
            marks["lightning"]: "lightning",
            marks["ending"]: "bell",
            marks["ending"] + 32: "return",
        }
        windows = [(max(1, n - 30), n + 3, name) for n, name in sorted(shots.items())]
    else:
        shots = {}
        windows = [
            (marks["bridge"], marks["bridge"] + 360, "bridge"),
            (marks["phase"] - 150, marks["phase"] + 210, "guardian"),
        ]
    current = 0
    stats: dict[str, list[float]] = defaultdict(list)
    frame = 0
    last_clock = 0.0
    captured: set[str] = set()
    current_shot = ""

    def step(seconds: float) -> None:
        nonlocal current, frame, current_shot, last_clock
        start, end, label = windows[current]
        if frame >= end:
            current += 1
            if current == len(windows):
                engine.request_quit()
                return
            start, end, label = windows[current]
            last_clock = 0
        if frame < start - 1:
            while frame < start - 1:
                m.step(demonstration(m))
                frame += 1
            g.focus.teleport(m.player.position + Position(y=1.15))
            g.yaw = m.player.yaw
        now = perf_counter()
        if last_clock and frame >= start + 40:
            stats[label].append(1000 * (now - last_clock))
        last_clock = now
        g.advance(demonstration(m))
        frame += 1
        current_shot = shots.get(frame, current_shot)
        if current_shot == "courier":
            p = m.player.position
            g.hidden_hud = True
            look_at(g.camera, p + Position(x=1.0, y=1.63, z=1.44), p + Position(y=1.40))
            g.hud.update(m, g.controls, g.camera, hidden=True)
        elif current_shot == "tempest":
            p = m.guardian.position
            g.hidden_hud = False
            look_at(
                g.camera, p + Position(x=3.4, y=1.65, z=-2.55), p + Position(y=1.53)
            )
            g.hud.update(m, g.controls, g.camera)
        else:
            g.hidden_hud = False

    g.scene.on_update = step
    prepare = ShrineRenderer.depth_target

    def capture(renderer: ShrineRenderer, w: int, h: int) -> t.DepthStencilTargetInfo:
        nonlocal current_shot
        depth = prepare(renderer, w, h)
        if output and current_shot:
            image_module = import_module("PIL.Image")
            from tests.gpu_readback import pixels

            raw, stride = pixels(renderer, w, h, depth)
            fmt = renderer.api.SDL_GetGPUSwapchainTextureFormat(
                renderer.device, renderer.window
            )
            image = image_module.frombytes(
                "RGBA",
                (w, h),
                raw,
                "raw",
                "RGBA" if fmt == _mesh.RGBA8_UNORM else "BGRA",
                stride * 4,
            )
            image.convert("RGB").save(
                output / (current_shot + ".jpg"), quality=96, subsampling=0
            )
            captured.add(current_shot)
            print(
                f"Captured {current_shot} at simulation tick {frame} ({w}x{h}).",
                flush=True,
            )
            current_shot = ""
        return depth

    with ExitStack() as stack:
        stack.enter_context(
            patch("engine._runtime.perf_counter", side_effect=count(0, TICK))
        )
        if output:
            stack.enter_context(patch.object(ShrineRenderer, "depth_target", capture))
        g.run()
    if output and captured != set(shots.values()):
        raise RuntimeError(f"Missing native captures: {set(shots.values()) - captured}")
    if not output:
        for key, times in stats.items():
            print(
                f"{backend} {quality} {key}: {len(times)} frames, median {median(times):.2f} ms, "
                f"p95 {quantiles(times, n=20, method='inclusive')[18]:.2f} ms, worst {max(times):.2f} ms.",
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--backend", choices=("direct3d12", "vulkan"), default="direct3d12"
    )
    parser.add_argument(
        "--quality", choices=("performance", "cinematic"), default="performance"
    )
    parser.add_argument(
        "--capture-dir",
        type=Path,
        help="Capture eight gameplay moments instead of timing",
    )
    parser.add_argument(
        "--audio", action="store_true", help="Enable the native music and effects buses"
    )
    args = parser.parse_args()
    verify(args.backend, args.quality, args.capture_dir, audio=args.audio)
