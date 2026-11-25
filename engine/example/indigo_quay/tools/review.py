"""Capture the ferry walk with real engine inputs or compare it against a frozen game folder."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch


def select_game(base: Path | None) -> None:
    # Invoke as a script so the original and remade packages are never imported in
    # the same process. Both use the identical shared Python/SDL3 engine.
    root = Path(__file__).resolve().parents[4]
    sys.path.insert(0, str(root))
    if base:
        import engine.example

        src = base.resolve(strict=True)
        if src.name != "indigo_quay" or not (src / "game.py").exists():
            raise ValueError("Expected the preserved indigo_quay game package.")
        engine.example.__path__.insert(0, str(src.parent))


def capture_walk(args) -> None:
    from PIL import Image
    from review_route import ROUTE, FerryWalk

    import engine
    from engine import _mesh
    from engine.example.indigo_quay.__main__ import SIZES
    from engine.example.indigo_quay.game import IndigoQuay
    from engine.example.indigo_quay.renderer import QuayRenderer
    from engine.example.indigo_quay.sword import TICK
    from engine.input import Viewport
    from profiling.indigo_quay import ffmpeg_path
    from tests.gpu_readback import pixels

    size = SIZES[args.resolution]
    dest = args.output.resolve()
    dest.mkdir(exist_ok=True, parents=True)
    game = IndigoQuay(cinematic=args.quality == "cinematic", mute=True)
    route = FerryWalk()
    elapsed = 0
    pending: list[str] = []
    marks = {}
    movie = None
    written = 0
    movie_start = 210
    movie_end = None
    last_frame = -1
    native_viewport = Viewport(window_size=size, drawable_size=size)

    def update(dt):
        nonlocal elapsed
        if route.done:
            if not pending:
                engine.request_quit()
            return
        elapsed += 1
        if elapsed > 4800:
            raise RuntimeError(
                f"Route stopped at {ROUTE[route.index]} / {game.mission.player.position} / {game.mission.dialogue}"
            )
        frame, mark = route.step(game)
        frame.apply(game.controls)
        game.controls.viewport = native_viewport
        game.update(dt)
        if mark:
            pending.append(mark)

    game.scene.on_update = update
    prepare = QuayRenderer.depth_target

    def record(renderer, drawable_w, drawable_h):
        nonlocal movie, last_frame, written, movie_end
        capture_frame = (
            args.motion
            and elapsed >= movie_start
            and (movie_end is None or elapsed <= movie_end)
            and elapsed != last_frame
        )
        if not (capture_frame or pending):
            return prepare(renderer, drawable_w, drawable_h)
        # The OS can resize or snap the review window while it is running. Render
        # the requested native target for the readback, then restore the drawable.
        w, h = size
        depth = prepare(renderer, w, h)
        raw, stride = pixels(renderer, w, h, depth)
        fmt = renderer.api.SDL_GetGPUSwapchainTextureFormat(
            renderer.device, renderer.window
        )
        channels = "RGBA" if fmt == _mesh.RGBA8_UNORM else "BGRA"
        while pending:
            name = pending.pop(0)
            im = Image.frombytes("RGBA", (w, h), raw, "raw", channels, stride * 4)
            im.convert("RGB").save(dest / (name + ".jpg"), quality=94, subsampling=0)
            p, c = game.mission.player.position, game.camera
            marks[name] = {
                "tick": elapsed,
                "feet": [p.x, p.y, p.z],
                "camera": [
                    c.position.x,
                    c.position.y,
                    c.position.z,
                    c.rotation_y_degrees,
                    c.pitch_degrees,
                ],
                "clip": game.mission.player.clip,
                "dialogue": game.mission.dialogue,
                "speaker": game.mission.speaker,
            }
            print(
                f"Captured {name} at tick {elapsed}, feet ({p.x:.2f}, {p.z:.2f})",
                flush=True,
            )
            if name == "gate":
                movie_end = elapsed
        if capture_frame:
            if movie is None:
                cmd = [
                    ffmpeg_path(),
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    channels.lower(),
                    "-s",
                    f"{w}x{h}",
                    "-r",
                    "30",
                    "-i",
                    "-",
                    "-vf",
                    "scale=1280:720:flags=lanczos",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "2",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "18",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(dest / "walk.mp4"),
                ]
                movie = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            if stride != w:
                raw = b"".join(
                    raw[r * stride * 4 : r * stride * 4 + w * 4] for r in range(h)
                )
            movie.stdin.write(raw)
            written += 1
            last_frame = elapsed
        return (
            depth
            if size == (drawable_w, drawable_h)
            else prepare(renderer, drawable_w, drawable_h)
        )

    with ExitStack() as scope:
        from offscreen_review import hidden_framebuffer

        scope.enter_context(hidden_framebuffer(size))
        scope.enter_context(
            patch(
                "engine._runtime._timed_update", lambda frame: lambda: frame(2 * TICK)
            )
        )
        scope.enter_context(patch.object(QuayRenderer, "depth_target", record))
        try:
            game.run(size=size)
        finally:
            if movie:
                movie.stdin.close()
                if movie.wait() != 0:
                    raise RuntimeError("Walk encoder failed.")
    if set(marks) != {beat.name for beat in ROUTE}:
        raise RuntimeError(f"Incomplete walk: {marks.keys()}")
    summary = {
        "size": size,
        "backend": args.backend,
        "quality": args.quality,
        "review_route": marks,
        "movie_frames": written,
        "movie_fps": 30,
    }
    (dest / "walk.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf8"
    )
    print(f"Complete; movie duration {written / 30:.2f}s.", flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("walk", "landmarks", "details", "time"))
    cli.add_argument(
        "--game-dir",
        type=Path,
        help="Point to an untouched indigo_quay package for the before capture",
    )
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument(
        "--backend", default="vulkan", choices=("vulkan", "direct3d12", "metal")
    )
    cli.add_argument(
        "--quality", default="cinematic", choices=("cinematic", "performance")
    )
    cli.add_argument("--resolution", default="1080p", choices=("1080p", "1440p", "4k"))
    cli.add_argument(
        "--motion", action="store_true", help="also encode the continuous gate walk"
    )
    cli.add_argument("--only", nargs="+")
    args = cli.parse_args()
    os.environ["SDL_GPU_DRIVER"] = args.backend
    select_game(args.game_dir)
    if args.mode == "walk":
        capture_walk(args)
    else:
        from profiling.indigo_quay import MARKS, verify

        args.watercolor = "subtle"
        args.movie = None
        args.audio = False
        args.frames = 150
        if args.mode == "time":
            args.output = None
        from offscreen_review import hidden_framebuffer

        from engine.example.indigo_quay.__main__ import SIZES

        with hidden_framebuffer(SIZES[args.resolution]):
            if args.mode == "details":
                from detail_views import capture_details

                capture_details(args)
            elif args.mode == "landmarks":
                # Preserve the game's opening view before the ferry walk orbits
                # the camera, and keep both stills in the same output directory.
                with patch.dict(MARKS, {3: "spawn"}):
                    verify(args)
            else:
                verify(args)


if __name__ == "__main__":
    main()
