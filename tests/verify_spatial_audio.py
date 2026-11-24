from contextlib import ExitStack
from itertools import count
import os
from unittest.mock import patch

import engine
from engine import sdl
from engine.example.spatial_workshop import SoundCourse


def replay(backend: str | None) -> list[tuple[float, float]]:
    course = SoundCourse()
    trace: list[tuple[float, float]] = []
    rate = engine.FixedStep(hz=64)

    def record(seconds: float) -> None:
        course.audio._snapshot()
        assert course.voice is not None and course.voice.playing
        trace.append(course.voice._gains)
        if len(trace) == 128:
            engine.request_quit()

    with ExitStack() as resources:
        resources.enter_context(patch.dict(os.environ, SDL_AUDIO_DRIVER="dummy"))
        if backend is None:
            api = sdl.load()
            api.SDL_Init(sdl.INIT_AUDIO)
            resources.callback(api.SDL_Quit)
            course.audio._open(course.level.assets)
            resources.callback(course.audio._close)
            engine.run_headless(scene=course.level, fixed_step=rate, ticks=128, on_update=record)
        else:
            resources.enter_context(patch.dict(os.environ, SDL_GPU_DRIVER=backend))
            resources.enter_context(patch("engine._runtime.perf_counter", side_effect=count(0, 1/64)))
            engine.run(scene=course.level, audio=course.audio, fixed_step=rate, on_update=record)
    assert course.voice is not None and not course.voice.playing
    return trace


if __name__ == "__main__":
    expected = replay(None)
    assert (0.0, 0.0) in expected and any(l > r for l, r in expected) and any(r > l for l, r in expected)
    for driver in ("direct3d12", "vulkan"):
        assert replay(driver) == expected
        print(f"{driver} matched all {len(expected)} spatial audio ticks")
