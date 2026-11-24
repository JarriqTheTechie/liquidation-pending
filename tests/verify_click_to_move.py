"""Replay real floor clicks and a gate closure on the headless, D3D12 and Vulkan paths."""

from dataclasses import dataclass
from itertools import count
import os
from unittest.mock import patch

import engine
from engine import _handles as h
from engine.example.click_to_move import ClickCourse
from engine.geometry import Position, _inverse_affine, _transform_point
from engine.input import InputFrame, Key, MouseButton, PointerPosition, Viewport
from engine.scene import _GeometryScene


@dataclass(frozen=True)
class Tick:
    feet: Position
    status: engine.NavigationStatus
    route: tuple[Position, ...]


def replay(driver: str | None) -> list[Tick]:
    course = ClickCourse()
    history: list[Tick] = []
    rate = engine.FixedStep(hz=64)
    ticks = 340
    width, height = 640, 360

    def inputs(tick: int, view: Viewport) -> InputFrame:
        if tick == 26:
            return InputFrame(held=frozenset({Key.SPACE}), focused=True, viewport=view)
        if tick not in (0, 310):
            return InputFrame(focused=True, viewport=view)
        marker = course.level.marker("Exit" if tick == 0 else "Island")
        camera = course.level.camera
        assert isinstance(camera.projection, engine.Orthographic)
        p = _transform_point(_inverse_affine(camera.matrix()), marker.to_world(Position()))
        size = camera.projection.view_height
        w, hgt = view.window_size
        pointer = PointerPosition(x=w*(.5 + p.x/(size*view.aspect)), y=hgt*(.5 - p.y/size))
        assert 0 <= pointer.x < w and 0 <= pointer.y < hgt, pointer
        return InputFrame(pointer=pointer, held=frozenset({MouseButton.LEFT}), focused=True, viewport=view)

    def record(seconds: float) -> None:
        course.update(seconds)
        route = course.agent.path
        history.append(Tick(course.body.feet_position, course.agent.status, route.points if route else ()))
        if len(history) == ticks:
            engine.request_quit()

    course.level.scene.on_update = record
    if driver is None:
        view = Viewport(window_size=(width,height))
        engine.run_headless(scene=course.level, controls=course.controls, ticks=ticks, fixed_step=rate,
                            inputs=lambda tick: inputs(tick, view))
    else:
        draws = 0
        draw = _GeometryScene.draw

        def render(renderer: _GeometryScene, cmd: h.CommandBuffer, render_pass: h.RenderPass, aspect: float) -> None:
            nonlocal draws
            assert renderer.api.SDL_GetGPUDeviceDriver(renderer.device).decode() == driver
            draws += 1
            draw(renderer, cmd, render_pass, aspect)

        def feed(seconds: float) -> None:
            inputs(len(history), course.controls.viewport).apply(course.controls)

        with (patch.dict(os.environ, SDL_GPU_DRIVER=driver),
              patch("engine._runtime.perf_counter", side_effect=count(0., 1/64)),
              patch.object(_GeometryScene, "draw", render)):
            engine.run("Click-to-move replay", scene=course.level, controls=course.controls, on_frame=feed,
                       debug=course.debug, fixed_step=rate, window_size=(width,height))
        assert draws
    assert len(history) == ticks
    return history


def check(history: list[Tick]) -> None:
    first, detour = history[0], history[26]
    assert first.status == engine.NavigationStatus.MOVING and max(abs(p.z+1) for p in first.route) < .01
    assert -4 < detour.feet.x < -1 and any(p.y > .95 for p in detour.route)
    assert max(t.feet.y for t in history) > .95
    exit_tick = history[309]
    assert exit_tick.status == engine.NavigationStatus.ARRIVED
    assert (exit_tick.feet - Position(x=4,z=-1)).length() < .09
    assert all(t.status == engine.NavigationStatus.UNREACHABLE and t.feet == exit_tick.feet for t in history[310:])


if __name__ == "__main__":
    reference = replay(None)
    check(reference)
    print(f"Headless click-to-move replay passed {len(reference)} ticks", flush=True)
    for backend in ("direct3d12", "vulkan"):
        assert replay(backend) == reference, backend
        print(f"{backend} matched {len(reference)} headless ticks", flush=True)
