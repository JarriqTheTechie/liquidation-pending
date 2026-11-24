"""Exercise the live room at two render rates on a desktop with Tk and SDL3."""

from collections.abc import Callable, Iterator
import ctypes as c
from dataclasses import dataclass
from math import dist, sqrt
from time import perf_counter, sleep
from tkinter import Tk
from unittest.mock import patch

from engine import _handles as h, gpu, sdl
from engine.collision import CollisionWorld
from engine.example import room
from engine.geometry import Position
from engine.input import Key


STEP_DISTANCE = room.WALK_SPEED * room.STEP_SECONDS
# The north wall's inside face is at Z=3.5 in the default scene.
WALL_CONTACT = 3.5 - room.PLAYER_BOUNDS.depth / 2


@dataclass
class Result:
    contact: Position
    end: Position
    measured_fps: float
    slide_seconds: float


def frames(count: int) -> Iterator[None]:
    for _ in range(count):
        yield


def measure(fps: int, other_window: Tk) -> Result:
    api = sdl.load()
    push = getattr(api, "SDL_PushEvent")
    push.argtypes, push.restype = [c.POINTER(sdl.Event)], c.c_bool
    raise_window = getattr(api, "SDL_RaiseWindow")
    raise_window.argtypes, raise_window.restype = [h.Window], c.c_bool

    def key_down(key: Key) -> None:
        event = sdl.Event(type=sdl.EVENT_KEY_DOWN)
        event.keyboard.scancode = key
        event.keyboard.down = True
        if not push(event):
            raise RuntimeError(f"Could not queue {key.name}: {api.SDL_GetError()!r}")

    walk = room.Player.walk
    draw_frame = gpu.draw_frame
    position = Position()
    slide_seconds = 0.0
    stopped: Position | None = None
    result: Result | None = None
    sequence: Iterator[None] | None = None
    first_submit = 0.0
    submitted = 0

    def observe(player: room.Player, world: CollisionWorld, seconds: float, *,
                sideways: float, forward: float) -> None:
        nonlocal position, slide_seconds
        walk(player, world, seconds, sideways=sideways, forward=forward)
        position = player.position
        assert not world.would_collide(room.PLAYER_BOUNDS, at=position), f"Entered a wall at {position}"
        if sideways == -1 and forward == 1:
            assert position.z == WALL_CONTACT, f"Lost wall contact during slide at {position}"
            slide_seconds += seconds
        if stopped is not None:
            assert sideways == forward == 0 and position == stopped, f"Stuck input at {position}"

    def focus_room(window: h.Window) -> Iterator[None]:
        if not raise_window(window):
            raise RuntimeError(f"Could not raise the room window: {api.SDL_GetError()!r}")
        deadline = perf_counter() + 1
        while not api.SDL_GetWindowFlags(window) & sdl.WINDOW_INPUT_FOCUS and perf_counter() < deadline:
            yield
        if not api.SDL_GetWindowFlags(window) & sdl.WINDOW_INPUT_FOCUS:
            print("Click the room title bar to give the replay keyboard focus.", flush=True)
            deadline = perf_counter() + 15
            while not api.SDL_GetWindowFlags(window) & sdl.WINDOW_INPUT_FOCUS:
                if perf_counter() > deadline:
                    raise RuntimeError("The desktop did not give the room keyboard focus")
                yield

    def focused_frames(window: h.Window, count: int) -> Iterator[None]:
        for _ in range(count):
            yield
            if not api.SDL_GetWindowFlags(window) & sdl.WINDOW_INPUT_FOCUS:
                raise RuntimeError("Desktop focus left the room during the timed input sequence")

    def replay(window: h.Window) -> Iterator[None]:
        nonlocal stopped, result, first_submit, submitted
        yield from focus_room(window)
        yield from frames(fps)  # Warm up the GPU and allow OS focus events to arrive.
        # A desktop can transfer focus during shader warmup. Establish the
        # starting condition again before queuing the first timed key.
        if not api.SDL_GetWindowFlags(window) & sdl.WINDOW_INPUT_FOCUS:
            yield from focus_room(window)
        # Time the input sequence from here, independently of startup and focus waits.
        start = first_submit = perf_counter()
        submitted = 0
        key_down(Key.W)
        yield from focused_frames(window, 2 * fps)
        contact = position
        assert contact == Position(z=WALL_CONTACT), f"Expected north wall contact, got {contact}"

        key_down(Key.A)
        yield from focused_frames(window, fps)
        measured_fps = 3 * fps / (perf_counter() - start)
        end = position
        assert abs(end.x + room.WALK_SPEED / sqrt(2)) <= STEP_DISTANCE, f"Unexpected slide distance: {end}"
        assert abs(measured_fps / fps - 1) < 0.05, f"Missed the {fps} FPS target: {measured_fps:.2f}"
        stopped = end

        # W and A are still down. Only the real OS focus change can clear them.
        other_window.deiconify()
        other_window.update()
        other_window.focus_force()
        other_window.update()
        yield from frames(fps // 2)
        assert other_window.focus_displayof() is not None, "Second window never received focus"
        assert not api.SDL_GetWindowFlags(window) & sdl.WINDOW_INPUT_FOCUS, "Room still has focus"
        yield from focus_room(window)
        other_window.withdraw()
        other_window.update()
        yield from frames(fps // 2)
        assert api.SDL_GetWindowFlags(window) & sdl.WINDOW_INPUT_FOCUS, "Room did not regain focus"
        stopped = None
        key_down(Key.D)
        yield from frames(fps // 4)
        assert position.x > end.x + 0.25 and position.z == end.z, "Fresh input failed after refocus"
        result = Result(contact, end, measured_fps, slide_seconds)
        if not push(sdl.Event(type=sdl.EVENT_QUIT)):
            raise RuntimeError("Could not queue the room's quit event")

    def paced_frame(api: sdl.SDL, device: h.Device, window: h.Window, scene: gpu.Scene | None, *,
                    before_draw: Callable[[], None] | None = None) -> bool:
        nonlocal sequence, first_submit, submitted
        drew = draw_frame(api, device, window, scene, before_draw=before_draw)
        if drew:
            if sequence is None:
                sequence = replay(window)
                first_submit = perf_counter()
            next(sequence, None)
            submitted += 1
            # Pace real frame submissions, leaving the engine's update clock untouched.
            sleep(max(0.0, first_submit + submitted / fps - perf_counter()))
        return drew

    with patch.object(room.Player, "walk", observe), patch.object(gpu, "draw_frame", paced_frame):
        room.main()
    if result is None:
        raise RuntimeError("Room closed before verification finished")
    print(f"{fps} FPS target, {result.measured_fps:.2f} measured, contact {result.contact}, "
          f"slide {result.slide_seconds:.4f} s, final {result.end}, focus loss and return passed", flush=True)
    return result


def main() -> None:
    if not __debug__:
        raise SystemExit("Run with assertions enabled to verify movement.")
    other_window = Tk()
    other_window.withdraw()
    other_window.title("Room input verification")
    try:
        slow = measure(30, other_window).end
        fast = measure(120, other_window).end
    finally:
        other_window.destroy()
    difference = dist((slow.x, slow.y, slow.z), (fast.x, fast.y, fast.z))
    assert difference <= STEP_DISTANCE, f"Final positions differ by {difference:.6f} m"
    print(f"Final difference {difference:.6f} m, one simulation step {STEP_DISTANCE:.6f} m")


if __name__ == "__main__":
    main()
