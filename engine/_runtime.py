"""Window and renderer lifecycle behind the public engine API."""

from __future__ import annotations

import ctypes as c
from contextlib import ExitStack, contextmanager
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from math import isfinite
from os import environ
from threading import Event, Lock
from time import perf_counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .scene import Scene, SceneFile, SceneManager

from . import gpu, sdl
from . import _handles as h
from ._interpolation import _RenderPoses
from .audio import Audio
from .actor_motion2d import step_actors
from .assets import AssetDirectory
from .input import Controls, Keyboard, Viewport, _InputDevices


_window_lock = Lock()
_active_quit: Event | None = None


def request_quit() -> None:
    """Finish the current frame and return from run(). Calling between runs has no effect."""
    active = _active_quit
    if active is not None:
        active.set()


@contextmanager
def _run_session() -> Iterator[Event]:
    # SDL_Quit releases process-wide state, so two loops cannot own it at once.
    global _active_quit
    quit_requested = Event()
    if not _window_lock.acquire(blocking=False):
        raise RuntimeError("An engine window is already running. Start the next run after it returns.")
    try:
        _active_quit = quit_requested
        yield quit_requested
    finally:
        _active_quit = None
        _window_lock.release()


@dataclass(frozen=True, slots=True, kw_only=True)
class FixedStep:
    """Run the update at a constant rate, with bounded catch-up after a pause."""
    hz: float = 64
    max_steps: int = 8
    interpolate: bool = False  # Display poses between fixed ticks, one simulation tick behind.

    def __post_init__(self) -> None:
        if not isfinite(self.hz) or self.hz <= 0 or type(self.max_steps) is not int or self.max_steps < 1:
            raise ValueError("Expected a positive finite rate and positive integer max_steps")


class _FixedClock:
    def __init__(self, config: FixedStep, update: Callable[[float], None], controls: Keyboard | None,
                 quit_requested: Event | None = None) -> None:
        self.step = 1 / config.hz
        self.limit = config.max_steps
        self.remaining = 0.0
        self.update = update
        self.controls = controls
        self.quit_requested = quit_requested

    def advance(self, elapsed: float) -> None:
        self.remaining += min(elapsed, self.step * self.limit)
        for _ in range(self.limit):
            if self.remaining < self.step or (self.quit_requested is not None and self.quit_requested.is_set()):
                break
            self.remaining -= self.step
            self.update(self.step)
            if self.controls is not None:
                self.controls._finish_frame()


class Simulation:
    """Control fixed simulation ticks from the game thread, including while paused."""

    def __init__(self, *, paused: bool = False) -> None:
        self._paused = paused
        self._epoch = 0
        self._steps = 0

    @property
    def paused(self) -> bool:
        return self._paused

    def pause(self) -> None:
        if not self._paused:
            self._paused = True
            self._epoch += 1

    def resume(self) -> None:
        if self._paused:
            self._paused = False
            self._steps = 0
            self._epoch += 1

    def step(self) -> None:
        """Queue one tick for a paused simulation."""
        if not self.paused:
            raise RuntimeError("Pause the simulation before single-stepping")
        self._steps += 1


class _Loop:
    """Shared lifecycle, input consumption and time advancement for both runners."""

    def __init__(self, manager: SceneManager | None, update: Callable[[float], None] | None,
                 controls: Keyboard | None, fixed: FixedStep | None, simulation: Simulation | None,
                 quit_requested: Event, on_frame: Callable[[float], None] | None = None,
                 render_poses: _RenderPoses | None = None) -> None:
        self.render_poses = render_poses
        self.viewport: Viewport | None = None
        self.manager = manager
        self.update = update
        self.controls = controls
        self.simulation = simulation or Simulation()
        self.epoch = self.simulation._epoch
        self.quit = quit_requested
        self.on_frame = on_frame
        self.active: Scene | None = None
        import os
        self.contact_actor=os.environ.get("STUDIO_PHYSICS_DEBUG_ACTOR","")
        self.contact_overlay=None
        self.selection: Scene | SceneFile | None = None
        self.clock = _FixedClock(fixed, self.tick, controls, quit_requested) if fixed else None

    def settle(self) -> None:
        if self.manager is None:
            return
        while self.selection is not self.manager._selection and not self.quit.is_set():
            self.close()
            if self.quit.is_set():
                break
            self.selection = self.manager._selection
            self.active = self.manager.current
            if self.viewport is not None:
                self.active.viewport = self.viewport
            if self.viewport is not None and self.manager.level is not None:
                self.manager.level.viewport = self.viewport
            if self.active.on_enter:
                self.active.on_enter()
        if (self.active is not None and self.clock is None
                and (self.active.physics is not None or self.active.collision2d is not None or self.active._animated or self.active.actor_motion)):
            self.clock = _FixedClock(FixedStep(), self.tick, self.controls, self.quit)

    def close(self) -> None:
        outgoing, self.active = self.active, None
        if self.manager is not None and self.selection is self.manager._selection and self.manager.level is not None:
            self.manager.level._clear_focus()
        self.selection = None
        if self.render_poses is not None:
            self.render_poses.clear()
        if outgoing is not None and outgoing.on_exit:
            outgoing.on_exit()
        if outgoing is not None and outgoing.collision2d is not None:
            outgoing.collision2d.reset_sensors()

    def tick(self, seconds: float) -> None:
        self.settle()
        previous, selection = self.active, self.selection
        if self.contact_actor and previous is not None and previous.collision2d is not None:
            from .physics_debug2d import ContactInspector
            if self.contact_overlay is None or self.contact_overlay.scene is not previous:
                self.contact_overlay=ContactInspector(previous,self.contact_actor)
            previous.collision2d.debug_contacts={}
        if self.render_poses is not None:
            self.render_poses.capture()
        if previous is not None:
            if isinstance(self.controls, Controls):
                previous.viewport = self.controls.viewport
            if previous.actor_motion:
                step_actors(previous, seconds, self.controls if isinstance(self.controls, Controls) else None)
            previous._advance_animations(seconds)
            if previous.physics is not None:
                previous.physics.step(seconds)
        if self.manager is not None and self.manager.level is not None:
            level = self.manager.level
            if isinstance(self.controls, Controls):
                level.viewport = self.controls.viewport
            level._sample_focus()
        if self.update:
            self.update(seconds)
        if (not self.quit.is_set() and previous is not None and self.manager is not None
                and selection is self.manager._selection and previous.on_update):
            previous.on_update(seconds)
        if (not self.quit.is_set() and previous is not None and self.manager is not None
                and selection is self.manager._selection and previous.collision2d is not None):
            previous.collision2d.step_dynamics(seconds)
            previous.collision2d.step_sensors()
            if self.contact_overlay is not None and self.contact_overlay.scene is previous:
                self.contact_overlay.draw()
        self.settle()
        if self.clock and (self.selection is not selection or self.simulation._epoch != self.epoch):
            self.clock.remaining = 0

    def frame(self, elapsed: float) -> None:
        if self.on_frame:
            if self.controls is None:
                self.on_frame(elapsed)
            else:
                with self.controls._draw_input():
                    self.on_frame(elapsed)
        self.settle()
        if self.quit.is_set():
            return
        if self.clock is None:
            self.tick(elapsed)
        else:
            if self.epoch != self.simulation._epoch:
                self.epoch = self.simulation._epoch
                self.clock.remaining = 0
                if self.render_poses is not None:
                    self.render_poses.clear()
                elapsed = 0
            if not self.simulation.paused:
                self.clock.advance(elapsed)
                if self.render_poses is not None:
                    self.render_poses.blend(1. if self.simulation.paused else self.clock.remaining / self.clock.step)
                return
            if self.simulation._steps:
                self.simulation._steps -= 1
                self.tick(self.clock.step)
            if self.render_poses is not None:
                self.render_poses.blend(1.)
        if self.controls:
            self.controls._finish_frame()


def _timed_update(update: Callable[[float], None]) -> Callable[[], None]:
    previous = perf_counter()

    def tick() -> None:
        nonlocal previous
        now = perf_counter()
        seconds = now - previous
        previous = now
        update(seconds)

    return tick


type SceneFactory = Callable[[sdl.SDL, h.Device, h.Window, ExitStack], gpu.Scene]


def _run_window(title: str, create_scene: SceneFactory | None = None, keyboard: Keyboard | None = None,
                on_update: Callable[[float], None] | None = None, *,
                audio: Audio | None = None, assets: AssetDirectory | None = None,
                fixed_step: FixedStep | None = None, manager: SceneManager | None = None,
                simulation: Simulation | None = None, on_frame: Callable[[float], None] | None = None,
                window_size: tuple[int, int] = (960, 540), fullscreen: bool = False,
                render_poses: _RenderPoses | None = None) -> None:
    if not isinstance(title, str):
        raise TypeError("window title must be a string")
    width, height = window_size
    if not all(type(n) is int and 0 < n <= 2**31 - 1 for n in (width, height)):
        raise ValueError("window_size must contain two positive 32-bit dimensions")
    with _run_session() as quit_requested, ExitStack() as resources:
        api = sdl.load()
        api.SDL_SetMainReady()
        if keyboard is not None:
            keyboard._clear()
            resources.callback(keyboard._clear)
        resources.callback(api.SDL_Quit)
        subsystems = sdl.INIT_VIDEO
        if isinstance(keyboard, Controls):
            subsystems |= sdl.INIT_GAMEPAD
        api.SDL_Init(subsystems)
        if audio is not None and assets is not None:
            try:
                api.SDL_Init(sdl.INIT_AUDIO)
            except RuntimeError as error:
                audio._open(assets, unavailable=error)
            else:
                audio._open(assets)
            resources.callback(audio._close)
        flags = sdl.WINDOW_RESIZABLE | sdl.WINDOW_HIGH_PIXEL_DENSITY
        if fullscreen:
            flags |= sdl.WINDOW_FULLSCREEN
        window = api.SDL_CreateWindow(title.encode("utf-8"), width, height, flags)
        resources.callback(api.SDL_DestroyWindow, window)
        if environ.get("STUDIO_FOCUS_PLAYTEST") == "1":
            api.SDL_RaiseWindow(window)
        devices = None
        if isinstance(keyboard, Controls):
            devices = _InputDevices(api, window, keyboard)
            resources.callback(devices.close)

        formats = gpu.SHADER_FORMAT_SPIRV | gpu.SHADER_FORMAT_DXIL | gpu.SHADER_FORMAT_MSL
        device = api.SDL_CreateGPUDevice(formats, False, None)
        resources.callback(api.SDL_DestroyGPUDevice, device)
        api.SDL_ClaimWindowForGPUDevice(device, window)
        resources.callback(api.SDL_ReleaseWindowFromGPUDevice, device, window)
        print("SDL GPU driver:", api.SDL_GetGPUDeviceDriver(device).decode(), flush=True)
        scene = create_scene(api, device, window, resources) if create_scene else None
        loop = _Loop(manager, on_update, keyboard, fixed_step, simulation, quit_requested, on_frame, render_poses)
        resources.callback(loop.close)

        def viewport(pixel_width: int, pixel_height: int) -> None:
            width, height = c.c_int(), c.c_int()
            api.SDL_GetWindowSize(window, width, height)
            if width.value > 0 and height.value > 0:
                loop.viewport = Viewport(window_size=(width.value, height.value), drawable_size=(pixel_width, pixel_height))
                if isinstance(keyboard, Controls):
                    keyboard.viewport = loop.viewport
                if manager is not None:
                    manager.current.viewport = loop.viewport
                if manager is not None and manager.level is not None:
                    manager.level.viewport = loop.viewport

        if manager is not None or devices is not None:
            pw, ph = c.c_int(), c.c_int()
            api.SDL_GetWindowSizeInPixels(window, pw, ph)
            if pw.value > 0 and ph.value > 0:
                viewport(pw.value, ph.value)
        loop.settle()
        def frame(elapsed: float) -> None:
            loop.frame(elapsed)
            if audio is not None:
                audio._snapshot()

        before_draw = _timed_update(frame)

        event = sdl.Event()
        while not quit_requested.is_set():
            while api.SDL_PollEvent(event):
                if event.type in (sdl.EVENT_QUIT, sdl.EVENT_WINDOW_CLOSE_REQUESTED):
                    return
                if keyboard is not None:
                    keyboard._handle(event)
                if devices is not None:
                    devices.handle(event)
                if event.type == sdl.EVENT_WINDOW_FOCUS_LOST and manager is not None and manager.level is not None:
                    manager.level._clear_focus()
            if api.SDL_GetWindowFlags(window) & sdl.WINDOW_MINIMIZED:
                api.SDL_WaitEventTimeout(None, 100)
            else:
                if devices is not None:
                    devices.sample()
                gpu.draw_frame(api, device, window, scene, before_draw=before_draw,
                               viewport=viewport if manager is not None or devices is not None else None)
