"""Measure a fixed Forest or Port Calder walk at the sample's native 1080p resolution."""

import argparse
from collections.abc import Callable
from statistics import mean, median
from time import perf_counter
from unittest.mock import patch

from engine import _handles as h, gpu, request_quit, sdl
from engine.example.forest.game import ForestGame
from engine.example.gtaclone.__main__ import Sandbox
from engine.input import InputFrame, Key
from engine.scene import _GeometryScene


def benchmark(sample: str, driver: str) -> None:
    api = sdl.load()
    create = api.SDL_CreateGPUDevice
    draw_frame = gpu.draw_frame
    intervals: list[float] = []
    counts: list[int] = []
    frame = 0
    last = 0.0

    def measured(api: sdl.SDL, device: h.Device, window: h.Window, scene: gpu.Scene, *,
                 before_draw: Callable[[], None] | None = None,
                 viewport: Callable[[int, int], None] | None = None) -> bool:
        nonlocal last, frame
        if not isinstance(scene, _GeometryScene):
            raise TypeError("Expected the sample's geometry renderer")
        draw = scene.api.SDL_DrawGPUIndexedPrimitives
        draws = 0

        def indexed(render_pass: h.RenderPass, indices: int, instances: int, first: int,
                    offset: int, base: int) -> None:
            nonlocal draws
            draws += 1
            draw(render_pass, indices, instances, first, offset, base)

        with patch.object(scene.api, "SDL_DrawGPUIndexedPrimitives", indexed):
            ok = draw_frame(api, device, window, scene, before_draw=before_draw, viewport=viewport)
        if ok:
            now = perf_counter()
            if frame >= 30:
                intervals.append((now - last) * 1000)
                counts.append(draws)
            last = now
            frame += 1
            if len(intervals) == 90:
                request_quit()
        return ok

    walk = InputFrame(focused=True, held=frozenset({Key.W}), mouse_delta_x=0.4)
    with (patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda fmt, debug, name:
                       create(fmt, debug, driver.encode())),
          patch.object(gpu, "draw_frame", measured)):
        if sample == "forest":
            forest = ForestGame(mute=True)
            update = forest.update

            def advance_forest(dt: float) -> None:
                walk.apply(forest.controls)
                update(1 / 60)

            with patch.object(forest, "update", advance_forest):
                forest.run()
        else:
            city = Sandbox()

            def advance_city(dt: float) -> None:
                city.scene.delta_time = 1 / 60
                walk.apply(city.inputs.controls)
                city.update(1 / 60)

            city.scene.run(city.inputs, city.ui, advance_city, fullscreen=False, mute=True)

    if len(intervals) != 90:
        raise RuntimeError("Route ended before all 90 frames were measured")
    within_60 = sum(ms <= 1000 / 60 for ms in intervals)
    within_30 = sum(ms <= 1000 / 30 for ms in intervals)
    print(f"{sample} {driver} | median {median(intervals):.2f} ms | p95 {sorted(intervals)[85]:.2f} ms"
          f" | {mean(counts):.1f} indexed draws/frame | {1000 / mean(intervals):.1f} avg FPS"
          f" | within 60 FPS budget {within_60}/{len(intervals)}"
          f" | within 30 FPS budget {within_30}/{len(intervals)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", choices=("forest", "gtaclone"))
    parser.add_argument("--driver", choices=("direct3d12", "vulkan"), default="direct3d12")
    args = parser.parse_args()
    benchmark(args.sample, args.driver)
