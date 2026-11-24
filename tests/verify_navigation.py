"""Replay the navigation workshop headlessly and on both Windows GPU drivers."""

from dataclasses import dataclass
from itertools import count
import os
from unittest.mock import patch

import engine
from engine import _gpu_types as t
from engine.example.navigation_workshop import NavigationCourse
from engine.geometry import Position
from engine.scene import _GeometryScene
from tests.gpu_readback import pixels


@dataclass(frozen=True)
class Tick:
    feet: Position
    status: engine.NavigationStatus
    route: tuple[str, ...]
    lines: int
    clip: str


def replay(driver: str | None) -> list[Tick]:
    course = NavigationCourse()
    history: list[Tick] = []
    rate = engine.FixedStep(hz=64)
    ticks = 610

    def record(seconds: float) -> None:
        course.update(seconds)
        route = course.agent.path
        player = course.walker.playback
        assert player
        history.append(Tick(course.body.feet_position, course.agent.status, route.waypoints if route else (),
                            len(tuple(course.debug.lines())), player.name))
        if len(history) == ticks:
            engine.request_quit()

    course.level.scene.on_update = record
    if driver is None:
        engine.run_headless(scene=course.level, ticks=ticks, fixed_step=rate)
    else:
        prepare = _GeometryScene.depth_target
        path_pixels = 0

        def capture(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
            nonlocal path_pixels
            depth = prepare(renderer, width, height)
            if history and "Crest" in history[-1].route and not path_pixels:
                visible, _ = pixels(renderer, width, height, depth)
                with patch.object(course.debug, "enabled", False):
                    plain, _ = pixels(renderer, width, height, depth)
                path_pixels = sum(a != b for a, b in zip(visible[1::4], plain[1::4], strict=True))
                assert path_pixels > 20, (driver, path_pixels)
            return depth

        with (patch.dict(os.environ, SDL_GPU_DRIVER=driver),
              patch("engine._runtime.perf_counter", side_effect=count(0., 1/64)),
              patch.object(_GeometryScene, "depth_target", capture)):
            engine.run("Navigation workshop replay", scene=course.level, debug=course.debug,
                       fixed_step=rate, window_size=(640, 360))
        assert path_pixels
    return history


def check(history: list[Tick]) -> None:
    assert history[0].route == ("Start", "Junction", "Exit")
    detour = next(i for i, tick in enumerate(history) if "Crest" in tick.route)
    turn = history[detour]
    assert turn.feet.x > .5 and turn.lines >= 4
    assert history[detour + 1].feet.x < turn.feet.x
    assert max(t.feet.y for t in history) >= 1.19
    arrived = next(t for t in history if t.status == engine.NavigationStatus.ARRIVED)
    assert (arrived.feet - Position(x=4, z=-1)).length() < .081
    stopped = [t for t in history if t.status == engine.NavigationStatus.UNREACHABLE]
    assert len(stopped) >= 60
    assert all(t == stopped[0] for t in stopped)
    assert stopped[0].lines == 0 and stopped[0].clip == "Idle" and stopped[-1] == history[-1]


if __name__ == "__main__":
    reference = replay(None)
    check(reference)
    for backend in ("direct3d12", "vulkan"):
        assert replay(backend) == reference, backend
        print(f"{backend} matched all {len(reference)} headless navigation ticks")
