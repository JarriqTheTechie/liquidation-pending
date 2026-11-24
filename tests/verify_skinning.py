from contextlib import ExitStack
from itertools import count
import os
from unittest.mock import patch

import engine
from engine import _gpu_types as t, _visibility as visibility
from engine.example.skeletal_workshop import WalkerCourse
from engine.geometry import Position
from engine.scene import _GeometryScene, _view_projection
from tests.gpu_readback import pixels


def replay(driver: str | None) -> list[float]:
    course = WalkerCourse()
    trace: list[float] = []
    samples: list[bytes] = []

    def record(seconds: float) -> None:
        trace.append(course.left.part("LeftArm").roll_degrees)
        if len(trace) == 48:
            course.left.part("Body").position = Position(x=100)
        if len(trace) == 64:
            engine.request_quit()

    rate = engine.FixedStep(hz=64)
    if driver is None:
        engine.run_headless(scene=course.level, ticks=64, fixed_step=rate, on_update=record)
        return trace
    prepare = _GeometryScene.depth_target

    def capture(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        depth = prepare(renderer, width, height)
        if len(trace) in (1, 32):
            data, stride = pixels(renderer, width, height, depth)
            samples.append(data)
            # Both stages must include the updated palette; a stationary camera still invalidates its shadow map.
            caster = renderer._world_placements()[0]
            assert caster.palette and len(caster.palette) == 7
        if len(trace) == 49:
            item = renderer._world_placements()[0]
            planes = visibility.frustum(_view_projection(width/height, renderer.camera.matrix(), renderer.camera.projection))
            assert not visibility.visible(visibility.world_bounds(item.world, item.extents), planes)
            assert visibility.visible(item.bounds, planes)
        return depth

    with ExitStack() as resources:
        resources.enter_context(patch.dict(os.environ, SDL_GPU_DRIVER=driver))
        resources.enter_context(patch("engine._runtime.perf_counter", side_effect=count(0, 1/64)))
        resources.enter_context(patch.object(_GeometryScene, "depth_target", capture))
        engine.run(scene=course.level, light=course.sun, fixed_step=rate, on_update=record, window_size=(384, 256))
    assert len(samples) == 2
    # At the left edge only the walker's shadow reaches the wall. The body is one meter farther right.
    for start, end in ((0, 52), (60, 145)):
        changed = sum(samples[0][4*(y*384+x)+1] != samples[1][4*(y*384+x)+1]
                      for y in range(30, 232) for x in range(start, end))
        assert changed > 20, (driver, start, changed)
    return trace


if __name__ == "__main__":
    expected = replay(None)
    assert max(map(abs, expected)) > 40
    for backend in ("direct3d12", "vulkan"):
        assert replay(backend) == expected
        print(f"{backend} matched all {len(expected)} poses and changed the mesh and shadow pixels")
