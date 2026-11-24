from itertools import count
import os
from unittest.mock import patch

import engine
from engine.example.mesh_collision_workshop import MeshCourse
from engine.geometry import Position


def replay(driver: str | None) -> list[Position]:
    course = MeshCourse()
    poses: list[Position] = []

    def record(seconds: float) -> None:
        poses.append(course.body.position)
        if len(poses) == 200:
            engine.request_quit()

    rate = engine.FixedStep(hz=64)
    if driver is None:
        engine.run_headless(scene=course.scene, ticks=200, fixed_step=rate, on_update=record)
    else:
        with patch.dict(os.environ, SDL_GPU_DRIVER=driver), patch("engine._runtime.perf_counter", side_effect=count(0, 1/64)):
            engine.run(scene=course.scene, fixed_step=rate, on_update=record)
    return poses


if __name__ == "__main__":
    expected = replay(None)
    assert expected[-1].x >= 2
    for backend in ("direct3d12", "vulkan"):
        assert replay(backend) == expected
        print(f"{backend} matched all {len(expected)} ramp ticks")
