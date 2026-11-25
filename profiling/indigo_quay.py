"""Capture native gameplay pixels and measure real frame intervals on the chosen GPU."""

from __future__ import annotations

import argparse
import os
import subprocess
import wave
from array import array
from collections import defaultdict
from collections.abc import Callable
from contextlib import ExitStack
from copy import copy
from importlib import import_module
from math import cos, radians, sin
from pathlib import Path
from shutil import which
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import engine
from engine import _gpu_types as t
from engine import _mesh
from engine.example.indigo_quay.__main__ import SIZES
from engine.example.indigo_quay.game import IndigoQuay
from engine.example.indigo_quay.market import ASSETS
from engine.example.indigo_quay.mission import Mission
from engine.example.indigo_quay.renderer import QuayRenderer
from engine.example.indigo_quay.replay import demonstration
from engine.example.indigo_quay.sword import TICK
from engine.example.stormbell.game import look_at
from engine.geometry import Position
from tests.gpu_readback import pixels

# These ordinary replay ticks include the first deflection on both the bridge
# and in Sumi's duel. The return shot looks up the lane from the damaged stall.
MARKS = {
    3: "landing",
    275: "ren",
    466: "lane",
    1324: "duel",
    2293: "crossing",
    4532: "captain",
    6320: "reopening",
    6525: "ending",
}
MOVIE_START = 170


def movie_audio(start: int, ticks: int, path: Path) -> None:
    """Mix the game's original stereo loops and time the Foley to actual contact events."""
    rate = 22050
    clips = {}
    for fn in (ASSETS / "audio").glob("*.wav"):
        with wave.open(str(fn), "rb") as src:
            if (src.getframerate(), src.getsampwidth(), src.getnchannels()) != (
                rate,
                2,
                2,
            ):
                raise ValueError(f"Unexpected audio format: {fn}")
            samples = array("h")
            samples.frombytes(src.readframes(src.getnframes()))
            clips[fn.stem] = samples
    frames = round(ticks * TICK * rate)
    mix = array("i", [0]) * (frames * 2)

    def add(
        name: str,
        begin: int,
        end: int,
        gain: float,
        *,
        loop: bool = False,
        offset: int = 0,
    ) -> None:
        clip = clips[name]
        stop = min(frames, end) if loop else min(frames, end, begin + len(clip) // 2)
        for i in range(max(0, begin), stop):
            src = ((i - begin + offset) * 2) % len(clip)
            mix[i * 2] += round(clip[src] * gain)
            mix[i * 2 + 1] += round(clip[src + 1] * gain)

    game = Mission()
    battle = False
    segment = 0
    offset = round(start * TICK * rate)
    for tick in range(1, start + ticks + 1):
        events = game.step(demonstration(game))
        if tick <= start:
            battle = game.in_combat
            continue
        at = round((tick - start - 1) * TICK * rate)
        if game.in_combat != battle:
            add(
                "steel" if battle else "ferry",
                segment,
                at,
                0.38,
                loop=True,
                offset=offset,
            )
            add(
                "market",
                segment,
                at,
                0.12 if battle else 0.36,
                loop=True,
                offset=offset,
            )
            segment, battle, offset = at, game.in_combat, 0
        for event in events:
            cue = {
                "step": "timber" if 63 < event.position.z < 77 else "step",
                "impact": "impact",
                "counter": "impact",
                "deflect": "ring",
                "guard": "ring",
                "break": "impact",
                "stall": "splinter",
                "swing": "swing",
            }.get(event.kind)
            if cue:
                distance = (event.position - game.player.position).length()
                gain = (0.27 if event.kind == "step" else 0.68) * max(
                    0, 1 - distance / 27
                )
                add(cue, at, frames, gain)
    add("steel" if battle else "ferry", segment, frames, 0.38, loop=True, offset=offset)
    add("market", segment, frames, 0.12 if battle else 0.36, loop=True, offset=offset)
    add("water", 0, frames, 0.24, loop=True, offset=round(start * TICK * rate))
    pcm = array("h", (max(-32768, min(32767, v)) for v in mix))
    with wave.open(str(path), "wb") as dest:
        dest.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        dest.writeframes(pcm.tobytes())


def ffmpeg_path() -> str:
    return which("ffmpeg") or str(import_module("imageio_ffmpeg").get_ffmpeg_exe())


def compare(args: argparse.Namespace) -> None:
    """Build a labeled side-by-side and native-scale detail from the same live pose."""
    name = args.only[0] if args.only else "lane"
    image = import_module("PIL.Image")
    draw = import_module("PIL.ImageDraw")
    font = import_module("PIL.ImageFont")
    face = font.load_default(size=27)
    pad, w = 20, 1190
    full_height = round(w * 9 / 16)
    board = image.new("RGB", (w * 2 + pad * 3, full_height + 330), (22, 31, 39))
    pen = draw.Draw(board)
    with TemporaryDirectory(prefix="indigo-watercolor-") as temp:
        for index, mode in enumerate(("off", "subtle")):
            opts = copy(args)
            opts.watercolor = mode
            opts.only = [name]
            opts.output = Path(temp) / mode
            verify(opts)
            x = pad + (w + pad) * index
            with image.open(opts.output / (name + ".jpg")) as shot:
                pen.text((x, 10), "Watercolor " + mode, font=face, fill=(246, 242, 229))
                board.paste(
                    shot.resize((w, full_height), image.Resampling.LANCZOS), (x, 54)
                )
                cx, cy = shot.width // 2, shot.height // 2
                crop = shot.crop((cx - w // 2, cy - 108, cx + w // 2, cy + 108))
                board.paste(crop, (x, full_height + 100))
                pen.text(
                    (x, full_height + 60),
                    "Native-scale detail",
                    font=face,
                    fill=(211, 211, 198),
                )
    args.comparison.parent.mkdir(parents=True, exist_ok=True)
    board.save(args.comparison, quality=94, subsampling=0, optimize=True)
    print(
        f"Saved {args.comparison} ({name}, identical simulation tick and native resolution).",
        flush=True,
    )


def verify(args: argparse.Namespace) -> None:
    os.environ["SDL_GPU_DRIVER"] = args.backend
    g = IndigoQuay(
        cinematic=args.quality == "cinematic",
        mute=not args.audio,
        watercolor=args.watercolor == "subtle",
    )
    m = g.mission
    elapsed, index = 0, 0
    stats: dict[str, list[float]] = defaultdict(list)
    shot = ""
    previous = 0.0
    target = SIZES[args.resolution]
    marks = {
        tick: name for tick, name in MARKS.items() if not args.only or name in args.only
    }
    movie_ticks = args.frames or 900
    if args.movie:
        windows = [(MOVIE_START + 1, MOVIE_START + movie_ticks, "walk")]
    elif args.output:
        windows = [(max(1, n - 16), n + 1, key) for n, key in marks.items()]
        args.output.mkdir(exist_ok=True, parents=True)
    else:
        count = args.frames or 150
        windows = [
            (375, 375 + 30 + count - 1, "market"),
            (770, 770 + 30 + count - 1, "duel"),
        ]

    def update(seconds: float) -> None:
        nonlocal elapsed, index, shot, previous
        start, end, key = windows[index]
        if elapsed >= end:
            index += 1
            if index == len(windows):
                engine.request_quit()
                return
            start, end, key = windows[index]
            previous = 0.0
        if elapsed < start - 1:
            while elapsed < start - 1:
                m.step(demonstration(m))
                elapsed += 1
            g.focus.teleport(m.player.position + Position(y=1.2))
            g.yaw = m.player.yaw
        now = perf_counter()
        if (
            previous
            and not args.output
            and not args.movie
            and elapsed + 1 >= start + 30
        ):
            stats[key].append((now - previous) * 1000)
        previous = now
        g.advance(demonstration(m))
        elapsed += 1
        if args.output:
            shot = marks.get(elapsed, "")
            if shot == "ren":
                p = m.player.position
                a = radians(m.player.yaw + 18)
                eye = p + Position(x=sin(a) * 1.28, y=1.56, z=cos(a) * 1.28)
                look_at(g.camera, eye, p + Position(y=1.42))
                g.camera.teleport(g.camera.position)
                g.hud.update(m, g.controls, g.camera, True)
            elif shot == "reopening":
                # The returner and repaired counter fall within the same frame.
                p = m.player.position
                look_at(
                    g.camera,
                    p + Position(x=3.4, y=2.05, z=3.8),
                    (p + Position(x=-4.8, z=38.4)).scaled(0.5) + Position(y=1.05),
                )
                g.camera.teleport(g.camera.position)
                g.hud.update(m, g.controls, g.camera, True)

    g.scene.on_update = update
    prepare = QuayRenderer.depth_target
    recorded = 0
    encoder: subprocess.Popen[bytes] | None = None
    seen: set[str] = set()

    def capture(renderer: QuayRenderer, w: int, h: int) -> t.DepthStencilTargetInfo:
        nonlocal recorded, encoder, shot
        need_movie = (
            args.movie
            and elapsed > MOVIE_START
            and (elapsed - MOVIE_START) // 2 > recorded
        )
        if not (need_movie or shot):
            if not args.output and not args.movie and (w, h) != target:
                raise ValueError(f"Expected {target} for benchmark, received {(w, h)}")
            return prepare(renderer, w, h)
        # An oversized window may be clamped to the desktop. Render all native
        # passes, overlays and the resolve to a separate target at the requested size.
        width, height = target
        depth = prepare(renderer, width, height)
        raw, stride = pixels(renderer, width, height, depth)
        fmt = renderer.api.SDL_GetGPUSwapchainTextureFormat(
            renderer.device, renderer.window
        )
        channels = "RGBA" if fmt == _mesh.RGBA8_UNORM else "BGRA"
        if args.movie:
            if encoder is None:
                args.movie.parent.mkdir(parents=True, exist_ok=True)
                encoder = subprocess.Popen(
                    [
                        ffmpeg_path(),
                        "-v",
                        "error",
                        "-y",
                        "-f",
                        "rawvideo",
                        "-pix_fmt",
                        channels.lower(),
                        "-s",
                        f"{width}x{height}",
                        "-r",
                        "30",
                        "-i",
                        "-",
                        "-i",
                        str(sound),
                        "-c:v",
                        "libx264",
                        "-crf",
                        "18",
                        "-preset",
                        "veryfast",
                        "-pix_fmt",
                        "yuv420p",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "160k",
                        "-shortest",
                        "-movflags",
                        "+faststart",
                        str(args.movie),
                    ],
                    stdin=subprocess.PIPE,
                )
            assert encoder.stdin is not None
            if stride != width:
                raw = b"".join(
                    raw[r * stride * 4 : r * stride * 4 + width * 4]
                    for r in range(height)
                )
            encoder.stdin.write(raw)
            recorded += 1
        else:
            module = import_module("PIL.Image")
            im = module.frombytes(
                "RGBA", (width, height), raw, "raw", channels, stride * 4
            )
            im.convert("RGB").save(
                args.output / (shot + ".jpg"), quality=92, subsampling=0, optimize=True
            )
            seen.add(shot)
            print(f"Captured {shot} {width}x{height} at tick {elapsed}", flush=True)
            shot = ""
        return depth if (w, h) == target else prepare(renderer, w, h)

    # Keep each rendered frame on a repeatable fixed-tick boundary. Stats above
    # use the process wall clock, including GPU presentation and frame pacing.
    def fixed_frame(frame: Callable[[float], None]) -> Callable[[], None]:
        return lambda: frame(TICK * (2 if args.movie else 1))

    with ExitStack() as stack:
        sound = (
            Path(stack.enter_context(TemporaryDirectory(prefix="indigo-capture-")))
            / "sound.wav"
        )
        if args.movie:
            movie_audio(MOVIE_START, movie_ticks, sound)
        stack.enter_context(patch("engine._runtime._timed_update", fixed_frame))
        stack.enter_context(patch.object(QuayRenderer, "depth_target", capture))
        try:
            g.run(size=target)
        finally:
            if encoder is not None:
                assert encoder.stdin is not None
                encoder.stdin.close()
                if encoder.wait() != 0:
                    raise RuntimeError("Video/audio encoding failed")
    if args.movie:
        if recorded != movie_ticks // 2:
            raise RuntimeError(
                f"Expected {movie_ticks // 2} video frames, got {recorded}"
            )
        print(
            f"Saved {args.movie} ({recorded} frames, {recorded / 30:.2f}s, stereo AAC)."
        )
    elif args.output and seen != set(marks.values()):
        raise RuntimeError(f"Missing native captures: {set(marks.values()) - seen}")
    for key, values in stats.items():
        if len(values) > 1:
            print(
                f"{args.backend} {args.quality} {target[0]}x{target[1]} {key}: {len(values)} frame intervals, "
                f"median {median(values):.2f} ms, p95 {quantiles(values, n=20, method='inclusive')[18]:.2f} ms",
                flush=True,
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--quality", choices=("performance", "cinematic"), default="cinematic"
    )
    p.add_argument("--watercolor", choices=("subtle", "off"), default="subtle")
    p.add_argument(
        "--backend", choices=("direct3d12", "vulkan", "metal"), default="vulkan"
    )
    p.add_argument("--resolution", choices=SIZES, default="1080p")
    p.add_argument(
        "--frames",
        type=int,
        help="Intervals per timing sample or number of simulation ticks in the movie.",
    )
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--output", type=Path)
    modes.add_argument("--movie", type=Path)
    modes.add_argument(
        "--comparison",
        type=Path,
        help="Compare the same native view with the watercolor filter disabled and enabled.",
    )
    p.add_argument("--only", nargs="+", choices=tuple(MARKS.values()))
    p.add_argument(
        "--audio",
        action="store_true",
        help="Also play audio on the live output device.",
    )
    args = p.parse_args()
    if args.frames is not None and (args.frames < 2 or args.movie and args.frames % 2):
        p.error(
            "Use at least two frames and an even number of simulation ticks for a movie."
        )
    if args.only and not (args.output or args.comparison):
        p.error("--only requires --output or --comparison")
    if args.comparison and args.only and len(args.only) != 1:
        p.error("Choose one pose for the side-by-side comparison.")
    if args.comparison:
        compare(args)
    else:
        verify(args)
