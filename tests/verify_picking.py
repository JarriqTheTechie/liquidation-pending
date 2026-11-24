"""Replay gate picking with the real input, focus, collider and inspector paths."""

from contextlib import ExitStack
from itertools import count
from math import cos, radians, sin
from unittest.mock import patch

import engine
from engine import _handles as h, sdl
from engine.example.model_workshop import Action, GateWorkshop
from engine.geometry import Position
from engine.input import GamepadButton, InputDevice, InputFrame, MouseButton, PointerPosition, Stick, Viewport
from engine.scene import _GeometryScene


def replay(driver: str | None) -> list[tuple[str, str, float, tuple[str, ...]]]:
    demo = GateWorkshop()
    level, controls = demo.level, demo.actions.controls
    level.camera.position = Position(x=-1.55, y=1.05, z=-6)
    left = level.model("left_gate")
    right = level.model("right_gate")
    demo.debug.enabled = True
    events: list[str] = []

    def record(kind: str, hit: engine.PickHit) -> None:
        assert hit.entity is not None
        events.append(f"{kind} {hit.entity.name}")

    demo.focus.on_enter = lambda hit: record("enter", hit)
    workshop_leave = demo.focus.on_leave
    def leave(hit: engine.PickHit) -> None:
        if workshop_leave:
            workshop_leave(hit)
        record("leave", hit)
    demo.focus.on_leave = leave
    states: list[tuple[str, str, float, tuple[str, ...]]] = []
    total = 32
    hz = 64
    frame_sizes: list[tuple[int, int]] = []

    def inputs(tick: int, view: Viewport) -> InputFrame:
        if tick < 2:
            return InputFrame(active_device=InputDevice.GAMEPAD, left_stick=Stick(x=0.5) if tick == 0 else Stick(),
                              viewport=view, focused=True)
        # Follow the world-space centre of the animated bar. This orthographic fixture has a 3.8 m view.
        angle = radians(72 * min(1, max(0, tick-3) / 32))
        x, y = 0.55 + cos(angle), 1.05 + sin(angle)
        camera = level.camera.position
        w, hgt = view.window_size
        point = PointerPosition(x=w*(0.5 + (x-camera.x)/(3.8*view.aspect)), y=hgt*(0.5 - (y-camera.y)/3.8))
        return InputFrame(pointer=point, viewport=view, active_device=InputDevice.MOUSE, focused=True,
                          held=frozenset({MouseButton.LEFT}) if tick == 3 else frozenset())

    def update(seconds: float) -> None:
        tick = len(states)
        if tick == 8:
            demo.actions.rebind(Action.TOGGLE, (MouseButton.RIGHT, GamepadButton.SOUTH))
        demo.update(seconds)
        text = demo.debug.inspection_text
        if tick < 2:
            assert demo.prompt == "[Gamepad South] Raise gate (left_gate)"
        elif tick < 19 or 23 <= tick <= 26:
            verb = "Raise" if tick < 3 else "Lower"
            button = "Left" if tick < 8 else "Right"
            assert demo.prompt == f"[{button} Mouse] {verb} gate (right_gate)", (tick, demo.prompt)
            assert "'right_gate' / 'Bar' / 'bar'" in text
        else:
            assert not demo.prompt
            assert ("Wall" in text) if tick < 23 else text == "Pick: clear"
        assert left.playback is None
        if tick >= 3:
            assert right.playback is not None and right.playback.time == (tick-3 if tick <= 26 else 23)/hz
        states.append((demo.prompt, text, right.part("Hinge").roll_degrees, tuple(events)))
        if tick in (18, 22):
            demo.toggle_wall()
        if tick == 26:
            level.scene.remove(level.scene.entity("right_gate"))
            assert demo.focus.hit is None and not demo.prompt
        if tick == total-1:
            engine.request_quit()

    level.scene.on_update = update
    step = engine.FixedStep(hz=hz)
    if driver is None:
        def feed_tick(tick: int) -> InputFrame:
            view = (Viewport() if tick < 12 else Viewport(window_size=(800, 450), drawable_size=(1600, 900)))
            return inputs(tick, view)
        engine.run_headless(scene=level, ticks=total, fixed_step=step, inputs=feed_tick)
    else:
        api = sdl.load()
        create, create_device = api.SDL_CreateWindow, api.SDL_CreateGPUDevice
        window: h.Window | None = None
        draw = _GeometryScene.draw

        def open_window(title: bytes, width: int, height: int, flags: int) -> h.Window:
            nonlocal window
            window = create(title, width, height, flags)
            return window

        def feed_frame(seconds: float) -> None:
            tick = len(states)
            frame_sizes.append(controls.viewport.window_size)
            inputs(tick, controls.viewport).apply(controls)
            if tick == 11:
                assert window is not None
                api.SDL_SetWindowSize(window, 800, 500)

        def check_draw(renderer: _GeometryScene, cmd: h.CommandBuffer, render_pass: h.RenderPass, aspect: float) -> None:
            assert renderer.api.SDL_GetGPUDeviceDriver(renderer.device).decode() == driver
            assert renderer._inspection_text == demo.debug.inspection_text
            assert any(isinstance(label, engine.Text) and label.text == renderer._inspection_text
                       for label in renderer.labels.values())
            assert abs(level.viewport.aspect - aspect) < 1e-10
            draw(renderer, cmd, render_pass, aspect)

        with ExitStack() as patches:
            patches.enter_context(patch.object(api, "SDL_CreateWindow", side_effect=open_window))
            patches.enter_context(patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                                               create_device(formats, debug, driver.encode())))
            patches.enter_context(patch("engine._runtime.perf_counter", side_effect=count(0.0, 1/hz)))
            patches.enter_context(patch.object(_GeometryScene, "draw", check_draw))
            engine.run("Picking replay", scene=level, fixed_step=step, debug=demo.debug, on_frame=feed_frame)
        assert frame_sizes[0] == (960, 540) and (800, 500) in frame_sizes[12:]
    assert len(states) == total and events == ["enter left_gate", "leave left_gate", "enter right_gate",
                                               "leave right_gate", "enter right_gate", "leave right_gate"]
    return states


if __name__ == "__main__":
    reference = replay(None)
    for backend in ("direct3d12", "vulkan"):
        assert replay(backend) == reference
        print(f"{backend} matched {len(reference)} headless ticks of focus, prompts, occlusion and animation after resize")
