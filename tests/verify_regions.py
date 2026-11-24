from itertools import count
import os
from unittest.mock import patch

import engine
from engine.example.region_workshop import RegionCourse
from tests.test_regions import Controlled


def replay(driver: str | None) -> list[tuple[str, ...]]:
    executor = Controlled()
    course = RegionCourse(executor)
    history: list[tuple[str, ...]] = []

    def tick(seconds: float) -> None:
        executor.finish()
        history.append(course.streamer.loaded)
        if len(history) == 100:
            engine.request_quit()

    rate = engine.FixedStep(hz=64)
    if driver is None:
        engine.run_headless(scene=course.level, ticks=100, fixed_step=rate, on_update=tick)
    else:
        with patch.dict(os.environ, SDL_GPU_DRIVER=driver), patch("engine._runtime.perf_counter", side_effect=count(0, 1/64)):
            engine.run(scene=course.level, fixed_step=rate, on_update=tick)
    assert course.opened and not course.level.scene.entities and not course.level.collision.registrations
    return history


if __name__ == "__main__":
    reference = replay(None)
    assert ("entry",) in reference and ("yard",) in reference
    for driver in ("direct3d12", "vulkan"):
        assert replay(driver) == reference
        print(f"{driver} matched all {len(reference)} region ticks")
