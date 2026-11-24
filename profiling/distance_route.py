"""GPU readback and actual indexed submissions for the distance workshop camera replay."""
import argparse
from collections.abc import Callable
import json
import os
from math import ceil
from statistics import mean, median
from time import perf_counter
from unittest.mock import patch

import engine
from engine import _gpu_types as t, _handles as h, sdl
from engine.example import distance_workshop as workshop
from engine.scene import _GeometryScene
from tests.gpu_readback import pixels


def measure(reference: bool) -> dict[str, object]:
    camera = engine.Camera()
    api = sdl.load()
    original = api.SDL_DrawGPUIndexedPrimitives
    depth_target = _GeometryScene.depth_target
    draws: list[tuple[int, int]] = []
    counts: list[int] = []
    triangles: list[int] = []
    frames: list[bytes] = []

    def capture_draw(render_pass: h.RenderPass, indices: int, instances: int,
                     first: int, offset: int, base: int) -> None:
        draws.append((indices, instances))
        original(render_pass, indices, instances, first, offset, base)

    def capture(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        workshop.pose(camera, len(frames))
        depth = depth_target(renderer, width, height)
        draws.clear()
        data, stride = pixels(renderer, width, height, depth)
        counts.append(len(draws))
        triangles.append(sum(n*k//3 for n,k in draws))
        # Fixed central strip of the distant path, clear of signs, edges and trees.
        frames.append(bytes(data[4*(y*stride+x)+1] for y in range(94,100) for x in range(174,210)))
        if len(frames) == 24:
            engine.request_quit()
        return depth

    with patch.object(api, "SDL_DrawGPUIndexedPrimitives", capture_draw), patch.object(_GeometryScene, "depth_target", capture):
        engine.run("Distance replay", objects=workshop.course(reference=reference), camera=camera, window_size=(384,216))
    shimmer = mean(abs(a-b) for left,right in zip(frames,frames[1:]) for a,b in zip(left,right))
    return dict(driver=os.environ["SDL_GPU_DRIVER"], draw_counts=counts, triangles=triangles,
                mean_strip_green=round(mean(mean(frame) for frame in frames), 4),
                distant_pixel_mean_absolute_delta=round(shimmer, 4))


def timed(reference: bool) -> dict[str, object]:
    """Measure between frame submissions without readback or per-draw instrumentation."""
    from engine import gpu

    camera = engine.Camera()
    original = gpu.draw_frame
    last = 0.
    completed = 0
    intervals: list[float] = []

    def frame(api: sdl.SDL, device: h.Device, window: h.Window, scene: gpu.Scene | None,
              *, before_draw: Callable[[], None] | None = None,
              viewport: Callable[[int, int], None] | None = None) -> bool:
        nonlocal last, completed
        workshop.pose(camera, completed % 24)
        if original(api, device, window, scene, before_draw=before_draw, viewport=viewport):
            now = perf_counter()
            if completed >= 96:
                intervals.append(1000*(now-last))
            last = now
            completed += 1
            if len(intervals) == 600:
                engine.request_quit()
            return True
        return False

    with patch.object(gpu, "draw_frame", frame):
        engine.run("Distance timing", objects=workshop.course(reference=reference), camera=camera, window_size=(384,216))
    assert len(intervals) == 600
    ordered = sorted(intervals)
    return dict(driver=os.environ["SDL_GPU_DRIVER"], reference=reference, frames=len(intervals),
                median_ms=round(median(intervals), 3), p95_ms=round(ordered[ceil(.95*len(ordered))-1], 3),
                within_16_67_ms=sum(t <= 1000/60 for t in intervals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", action="store_true")
    parser.add_argument("--time", action="store_true")
    args = parser.parse_args()
    print(json.dumps((timed if args.time else measure)(args.reference)))
