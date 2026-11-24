"""Run from the checkout with python -m tests.verify_motion on a Windows GPU machine."""

from itertools import count
import os
from unittest.mock import patch

import engine
from engine import sdl
from engine.example.motion_workshop import Workshop
from engine.geometry import Matrix, Position
from engine.input import InputFrame, Key, Stick


type Tick = tuple[Position, Matrix, Matrix, float, bool, bool, bool]


def replay(driver: str | None) -> list[Tick]:
    shop = Workshop()
    rate = engine.FixedStep(hz=8)
    states: list[Tick] = []
    frames = [InputFrame(held=frozenset({Key.A})), InputFrame(left_stick=Stick(y=-0.25)),
              InputFrame(held=frozenset({Key.C, Key.E, Key.SPACE})), InputFrame(),
              InputFrame(held=frozenset({Key.V, Key.TAB})), InputFrame(right_stick=Stick(x=-0.5)),
              InputFrame(held=frozenset({Key.C, Key.E, Key.DOWN})), InputFrame(held=frozenset({Key.R}))]
    frames += [InputFrame()] * 32  # Cross a loop boundary during reverse playback.

    def update(seconds: float) -> None:
        shop.update(seconds)
        states.append((shop.player.position, shop.platform.matrix(), shop.camera.matrix(), shop.animation.time,
                       shop.animation.playing, shop.debug.enabled, shop.camera.parent is shop.mount))
        if len(states) == len(frames):
            engine.request_quit()

    shop.scene.on_update = update
    if driver is None:
        engine.run_headless(scene=shop.scene, controls=shop.actions.controls, inputs=frames.__getitem__,
                            ticks=len(frames), fixed_step=rate)
    else:
        os.environ["SDL_GPU_DRIVER"] = driver
        snapshots = iter(frames)

        def supply_input(seconds: float) -> None:
            # A synthetic focus event keeps recorded inputs reproducible in background verification.
            shop.actions.controls._handle(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_GAINED))
            next(snapshots).apply(shop.actions.controls)

        with patch("engine._runtime.perf_counter", side_effect=count(0.0, 1/rate.hz)):
            engine.run("Motion replay", scene=shop.scene, camera=shop.camera, debug=shop.debug,
                       controls=shop.actions.controls, on_frame=supply_input, fixed_step=rate)
    return states


def main() -> None:
    expected = replay(None)
    assert len(expected) == 40
    assert expected[1][0].z < expected[0][0].z
    assert expected[2][1] == expected[3][1]
    assert expected[2][4:] == (False, False, True)
    assert expected[5][0].x < expected[4][0].x
    assert expected[6][4:] == (True, True, False)
    assert expected[6][3] > expected[1][3]  # Reversed through zero and wrapped.
    for driver in ("direct3d12", "vulkan"):
        assert replay(driver) == expected, driver
        print(f"{driver} matched all {len(expected)} headless movement, camera, overlay and animation states")


if __name__ == "__main__":
    main()
