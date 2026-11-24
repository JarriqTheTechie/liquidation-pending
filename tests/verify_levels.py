"""Replay the checkpoint course headlessly and through both Windows GPU backends."""

from dataclasses import dataclass
from itertools import count
from unittest.mock import patch

import engine
from engine import _handles as h, sdl
from engine.example.level_workshop import LEVELS, LevelWorkshop
from engine.collision import Wall, BoxCollider
from engine.geometry import Position
from engine.input import InputFrame, Key
from engine.scene import _GeometryScene


@dataclass(frozen=True)
class State:
    level: str
    position: Position
    grounded: bool


def inputs(tick: int) -> InputFrame:
    if tick == 0:
        return InputFrame(held=frozenset({Key.SPACE}))
    if 1 <= tick < 30:
        return InputFrame(held=frozenset({Key.W}))
    if 100 <= tick < 146 or 174 <= tick < 208:
        return InputFrame(held=frozenset({Key.D}))
    if 150 <= tick < 174:
        return InputFrame(held=frozenset({Key.A}))
    return InputFrame()


def replay(driver: str | None) -> list[State]:
    workshop = LevelWorkshop()
    source = workshop.stage.level
    workshop.destination = LEVELS / "missing-destination.json"
    states: list[State] = []
    crossings: list[tuple[str, int]] = []
    checkpoint = source.collision.trigger("checkpoint")

    def enter(event: engine.TriggerEvent) -> None:
        crossings.append(("enter", len(states)))
        workshop.checkpoint(event)

    checkpoint.on_enter = enter
    checkpoint.on_exit = lambda event: crossings.append(("exit", len(states)))
    rate = engine.FixedStep(hz=64)
    ticks = 212

    def record(seconds: float) -> None:
        stage = workshop.stage
        assert workshop.manager.collision is stage.level.collision
        states.append(State(stage.level.assets.root.name, stage.player.position, stage.player.grounded))
        if len(states) == 149:
            assert stage.level is source
            message = source.scene.get(stage.label)
            assert isinstance(message, engine.Text) and "FAILED" in message.text
            workshop.destination = LEVELS / "landing.json"
        if len(states) == ticks:
            engine.request_quit()

    if driver is None:
        engine.run_headless(scene=workshop.manager, ticks=ticks, controls=workshop.actions.controls,
                            fixed_step=rate, inputs=inputs, on_update=record)
    else:
        api = sdl.load()
        frames: dict[str, int] = {}
        draw = _GeometryScene.draw

        def check_draw(renderer: _GeometryScene, command: h.CommandBuffer, render_pass: h.RenderPass,
                       aspect: float) -> None:
            level = workshop.stage.level
            assert renderer.api.SDL_GetGPUDeviceDriver(renderer.device).decode() == driver
            assert renderer.active is level.scene and renderer.camera is level.camera
            assert renderer.assets is level.assets and workshop.manager.collision is level.collision
            assert renderer.draws[0][0].texture is level.assets.texture("surface.png")
            arrival = level is source
            expected = (64, 133, 187) if arrival else (166, 90, 57)
            assert level.assets.texture("surface.png").rgba == bytes([*expected, 255])
            probe = source.collision.registrations[0].collider
            assert isinstance(probe, (Wall, BoxCollider))
            assert level.collision.would_collide(probe.bounds, at=probe.center) == arrival
            frames.setdefault(level.assets.root.name, len(states))
            draw(renderer, command, render_pass, aspect)

        def feed_frame(seconds: float) -> None:
            workshop.actions.controls._handle(sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_GAINED))
            inputs(len(states)).apply(workshop.actions.controls)

        create_device = api.SDL_CreateGPUDevice
        with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                          create_device(formats, debug, driver.encode())), \
                patch("engine._runtime.perf_counter", side_effect=count(0.0, 1/rate.hz)), \
                patch.object(_GeometryScene, "draw", check_draw), \
                patch.object(api, "SDL_CreateWindow", wraps=api.SDL_CreateWindow) as windows:
            engine.run("Checkpoint replay", scene=workshop.manager, fixed_step=rate, controls=workshop.actions.controls,
                       on_update=record, on_frame=feed_frame)
        windows.assert_called_once()
        # The level changes during the scene update. The following tick first records its state.
        assert frames["landing"] == next(i for i, s in enumerate(states) if s.level == "landing")
    assert crossings == [("enter", 1), ("exit", 1)], crossings
    assert states[1].position.x > -1.2 and min(s.position.y for s in states) < -2.5
    assert any(s.grounded and s.position.x == 3 and s.position.y > 2.69 for s in states)
    assert states[-1].level == "landing" and states[-1].grounded
    return states


if __name__ == "__main__":
    reference = replay(None)
    for backend in ("direct3d12", "vulkan"):
        assert replay(backend) == reference
        print(f"{backend} matched all {len(reference)} headless ticks and switched levels in one window")
