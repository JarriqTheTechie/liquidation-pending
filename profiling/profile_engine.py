"""Run a bounded windowed benchmark with python -m profiling.profile_engine SCENE."""

import argparse
from collections.abc import Callable, Sequence
from contextlib import ExitStack
import ctypes as c
from math import ceil
from statistics import mean, median
from time import perf_counter
from unittest.mock import patch

import engine
from engine import gpu, scene, sdl
from engine import _handles as h
from engine.example import room
from engine.geometry import MeshData, Position
from engine.input import Controls, Stick


class SampleComplete(Exception):
    """Leave the event loop after the last measured frame is submitted."""


def cube_grid(count: int) -> None:
    cube = MeshData.cube(side_length=0.2)
    side = ceil(count ** 0.5)
    objects = [
        scene.SceneObject(mesh=cube, position=Position(
            x=(i % side - (side - 1) / 2) * 0.24,
            y=(i // side - (side - 1) / 2) * 0.24, z=side * 0.32,
        ))
        for i in range(count)
    ]
    scene.show_scene(objects, title=f"Profile | {count} cubes")


def summarize(label: str, seconds: list[float]) -> None:
    ms = sorted(t * 1000 for t in seconds)
    print(f"{label:22} {mean(ms):8.3f} {median(ms):8.3f} "
          f"{ms[ceil(len(ms) * 0.95) - 1]:8.3f} {ms[ceil(len(ms) * 0.99) - 1]:8.3f}")


def benchmark(name: str, frames: int, warmup: int, cubes: int) -> None:
    api = sdl.load()
    completed = 0
    last_submit = 0.0
    interval: list[float] = []
    stages: dict[str, list[float]] = {}
    current: dict[str, float] = {}
    sizes: set[tuple[int, int]] = set()
    draw_frame = gpu.draw_frame
    acquire = api.SDL_WaitAndAcquireGPUSwapchainTexture
    draw_scene = scene._GeometryScene.draw

    def timed[T, **P](label: str, fn: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
        start = perf_counter()
        result = fn(*args, **kwargs)
        current[label] = current.get(label, 0.0) + (perf_counter() - start)
        return result

    def wait_for_image(command: h.CommandBuffer, window: h.Window, texture: h.Texture,
                       width: c.c_uint32, height: c.c_uint32) -> bool:
        result = timed("Acquire image", acquire, command, window, texture, width, height)
        if texture and completed >= warmup:
            sizes.add((width.value, height.value))
        return result

    def draw(renderer: scene._GeometryScene, command: h.CommandBuffer,
             render_pass: h.RenderPass, aspect: float) -> None:
        timed("Scene draw", draw_scene, renderer, command, render_pass, aspect)

    def moving_room(objects: Sequence[scene.SceneObject], *, controls: Controls, camera: scene.Camera,
                    on_update: Callable[[float], None], title: str, fixed_step: engine.FixedStep) -> None:
        def update(dt: float) -> None:
            controls.left_stick = Stick(0.25, 0.8)
            controls.right_stick = Stick(0.35, 0)
            timed("Room update", on_update, dt)

        scene.show_scene(objects, controls=controls, on_update=update, camera=camera, title=title, fixed_step=fixed_step)

    def measured_frame(api: sdl.SDL, device: h.Device, window: h.Window, geometry: gpu.Scene | None,
                       *, before_draw: Callable[[], None] | None = None,
                       viewport: Callable[[int, int], None] | None = None) -> bool:
        nonlocal completed, last_submit
        current.clear()
        if name == "room":
            current["Room update"] = 0.0  # A drawable frame may contain zero fixed steps.
        drawable = draw_frame(api, device, window, geometry, before_draw=before_draw, viewport=viewport)
        if drawable:
            now = perf_counter()
            if completed >= warmup:
                interval.append(now - last_submit)
                for label, elapsed in current.items():
                    stages.setdefault(label, []).append(elapsed)
            last_submit = now
            completed += 1
            if len(interval) == frames:
                raise SampleComplete
        return drawable

    with ExitStack() as patches:
        patches.enter_context(patch.object(sdl, "load", return_value=api))
        patches.enter_context(patch.object(api, "SDL_WaitAndAcquireGPUSwapchainTexture", wait_for_image))
        patches.enter_context(patch.object(scene._GeometryScene, "draw", draw))
        patches.enter_context(patch.object(room, "show_scene", moving_room))
        patches.enter_context(patch.object(gpu, "draw_frame", measured_frame))
        try:
            if name == "clear":
                engine.run(title="Profile | empty window")
            elif name == "room":
                room.main()
            else:
                cube_grid(cubes)
        except SampleComplete:
            pass
    if len(interval) != frames:
        raise SystemExit(f"Window closed after {len(interval)} of {frames} measured frames")
    workload = f"{cubes}-cube grid" if name == "grid" else name
    print(f"{workload} | {sorted(sizes)} pixels | {warmup} warmup + {frames} measured frames")
    print(f"Throughput: {1 / mean(interval):.1f} submitted frames/s")
    print(f"{'Elapsed ms':22} {'mean':>8} {'median':>8} {'p95':>8} {'p99':>8}")
    summarize("Frame interval", interval)
    for label, samples in stages.items():
        summarize(label, samples)
    print(f"Intervals over 60 FPS budget: {sum(t > 1 / 60 for t in interval)}/{frames}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=("clear", "room", "grid"))
    parser.add_argument("--frames", type=int, default=300)
    parser.add_argument("--warmup", type=int, default=60)
    parser.add_argument("--cubes", type=int, default=1024)
    args = parser.parse_args()
    if min(args.frames, args.warmup, args.cubes) < 1:
        parser.error("frames, warmup and cubes must be positive")
    benchmark(args.scene, args.frames, args.warmup, args.cubes)
