"""Replay the two model instances and check their submitted GPU resources on Windows."""

from itertools import count
from math import radians, sin
from unittest.mock import patch

import engine
from engine import _handles as h, sdl
from engine.example.model_workshop import GateWorkshop
from engine.geometry import Matrix, Position
from engine.raycast import Ray
from engine.collision import BoxCollider
from engine.input import InputFrame, Key
from engine.scene import _GeometryScene


def replay(driver: str | None) -> list[Matrix]:
    workshop = GateWorkshop()
    level = workshop.level
    # Center the camera on the hinge so the bar stays selectable through both swings.
    level.camera.position = Position(x=-2.55, y=1.05, z=-6)
    left, right = (level.model(name) for name in ("left_gate", "right_gate"))
    frame, other_frame = left.part("Frame"), right.part("Frame")
    bar, other_bar = left.part("Bar"), right.part("Bar")
    hinge = left.part("Hinge")
    stationary = (frame.matrix(), other_frame.matrix(), other_bar.matrix())
    states: list[Matrix] = []
    lanes = [Ray(origin=Position(x=x, y=1.05, z=-2), direction=Position(z=1)) for x in (-1.55, 1.55)]
    blocked: list[bool] = []
    right_entity = level.scene.entity("right_gate")
    remove_tick = 120
    rate = engine.FixedStep(hz=64)
    ticks = 128

    def inputs(tick: int) -> InputFrame:
        return InputFrame(held=frozenset({Key.SPACE})) if tick in (4, 20, 40, 84) else InputFrame()

    def update(seconds: float) -> None:
        workshop.update(seconds)
        assert stationary == (frame.matrix(), other_frame.matrix(), other_bar.matrix())
        if len(states) == remove_tick:
            level.scene.remove(right_entity)
        left_hit, right_hit = (level.collision.raycast(ray, max_distance=4) for ray in lanes)
        if len(states) < remove_tick:
            assert right_hit and isinstance(right_hit.collider, BoxCollider)
            assert right_hit.collider.transform.parent is other_bar
        else:
            assert right_hit is None
        if left_hit:
            assert isinstance(left_hit.collider, BoxCollider) and left_hit.collider.transform.parent is bar
        # The lane ray passes one metre from the pivot, at pivot height. Its local Y
        # distance to the bar's centre line is sin(angle) metres. The half-height is .095 m.
        assert (left_hit is not None) == (abs(sin(radians(hinge.roll_degrees))) <= 0.095)
        blocked.append(left_hit is not None)
        states.append(bar.matrix())
        if len(states) == ticks:
            engine.request_quit()

    level.scene.on_update = update
    if driver is None:
        engine.run_headless(scene=level, ticks=ticks, fixed_step=rate, controls=workshop.actions.controls, inputs=inputs)
    else:
        api = sdl.load()
        create_device = api.SDL_CreateGPUDevice
        draw = _GeometryScene.draw
        frames = 0

        def check_draw(renderer: _GeometryScene, cmd: h.CommandBuffer, render_pass: h.RenderPass, aspect: float) -> None:
            nonlocal frames
            assert renderer.api.SDL_GetGPUDeviceDriver(renderer.device).decode() == driver
            if frames < remove_tick:
                for first, second in zip(renderer.draws[:3], renderer.draws[3:6], strict=True):
                    assert first[1] is second[1] and first[2] is second[2]
                assert renderer.draws[3][0].transform is other_frame and renderer.draws[5][0].transform is other_bar
            else:
                assert renderer._world_count == 3  # The three left gate primitives.
            assert renderer.draws[0][0].transform is frame and renderer.draws[2][0].transform is bar
            assert renderer.draws[2][0].texture is not None
            draw(renderer, cmd, render_pass, aspect)
            frames += 1

        def feed_frame(seconds: float) -> None:
            workshop.actions.controls._handle(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_GAINED))
            inputs(len(states)).apply(workshop.actions.controls)

        with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                          create_device(formats, debug, driver.encode())), \
                patch("engine._runtime.perf_counter", side_effect=count(0.0, 1/rate.hz)), \
                patch.object(_GeometryScene, "draw", check_draw):
            engine.run("Model replay", scene=level, controls=workshop.actions.controls, fixed_step=rate, on_frame=feed_frame)
        assert frames == ticks
    assert len(states) == ticks and states[0] == states[-1]
    assert states[4] == states[36] and states[12] == states[28] and states[20] == states[56]
    assert states[72][13] > states[20][13] > states[0][13]
    assert states[72][13] > states[0][13] + 0.9
    assert blocked[4] and not blocked[20] and blocked[36] and not blocked[72] and blocked[-1]
    return states


if __name__ == "__main__":
    reference = replay(None)
    for backend in ("direct3d12", "vulkan"):
        assert replay(backend) == reference
        print(f"{backend} matched all {len(reference)} headless poses, checked lane collisions and removed the right gate on tick 120")
