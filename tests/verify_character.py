"""Replay the character workshop headlessly and on both Windows GPU drivers."""

from dataclasses import dataclass
from itertools import count
import os
from unittest.mock import patch

import engine
from engine import sdl
from engine.example.character_workshop import CharacterWorkshop
from engine.geometry import Position
from engine.input import InputFrame, Key


@dataclass(frozen=True)
class Tick:
    position: Position
    grounded: bool
    normal: Position | None
    vertical_velocity: float
    support: str


def replay(driver: str | None) -> list[Tick]:
    workshop = CharacterWorkshop()
    states: list[Tick] = []
    rate = engine.FixedStep(hz=64)
    ticks = 160

    def inputs(tick: int) -> InputFrame:
        if tick == 28:
            return InputFrame(held=frozenset({Key.SPACE}))
        if 66 <= tick < 148:
            return InputFrame(held=frozenset({Key.D}))
        return InputFrame()

    support_names = {id(workshop.platform): "platform", id(workshop.floor): "floor", id(None): "air"}

    def update(seconds: float) -> None:
        workshop.update(seconds)
        body = workshop.controller
        assert workshop.body.position == body.position
        assert not workshop.world.would_collide(workshop.size, at=body.position)
        states.append(Tick(body.position, body.grounded, body.ground_normal, body.vertical_velocity,
                           support_names[id(body.support)]))
        if len(states) == ticks:
            engine.request_quit()

    workshop.scene.on_update = update
    if driver is None:
        engine.run_headless(scene=workshop.scene, controls=workshop.actions.controls, inputs=inputs,
                            fixed_step=rate, ticks=ticks)
    else:
        def feed_frame(seconds: float) -> None:
            workshop.actions.controls._handle(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_GAINED))
            inputs(len(states)).apply(workshop.actions.controls)

        with patch.dict(os.environ, SDL_GPU_DRIVER=driver), \
                patch("engine._runtime.perf_counter", side_effect=count(0.0, 1/rate.hz)):
            engine.run("Character workshop replay", scene=workshop.scene, camera=workshop.camera,
                       debug=workshop.debug, controls=workshop.actions.controls, fixed_step=rate, on_frame=feed_frame)
    return states


def verify_course(states: list[Tick]) -> None:
    assert len(states) == 160
    transitions = [s.support for i, s in enumerate(states) if i == 0 or s.support != states[i-1].support]
    assert transitions == ["air", "platform", "air", "platform", "air", "floor"], transitions
    assert states[0].vertical_velocity < 0
    assert all(s.grounded == (s.support != "air") for s in states)
    assert all((s.normal is not None and (s.normal - Position(y=1)).length() < 1e-12)
               if s.grounded else s.normal is None for s in states)
    assert abs(states[27].position.y - 2.7) < 1e-6 and states[28].vertical_velocity > 0
    # The beam underside is at 4.10 m. The 1.4 m tall box reverses near a center height of 3.40 m.
    turn = next(s for s in states[28:] if s.vertical_velocity < 0)
    assert 3.39 < turn.position.y <= 3.4 and max(s.position.y for s in states) <= 3.4
    assert states[65].support == "platform" and states[-1].support == "floor"
    assert states[-1].position.x > 5 and abs(states[-1].position.y - 0.7) < 1e-6


if __name__ == "__main__":
    reference = replay(None)
    verify_course(reference)
    for backend in ("direct3d12", "vulkan"):
        assert replay(backend) == reference, backend
        print(f"{backend} matched all {len(reference)} headless character ticks")
