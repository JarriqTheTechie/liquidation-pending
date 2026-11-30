"""Exercise the painted pilot's input and optionally capture its 1080p drawable."""

from argparse import ArgumentParser
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import engine
from engine.input import Key
from studio.demo_harlem_painted.main import PaintedHarlem, PLAY_SIZE, ROOT, STEP_HZ


PHASES = (
    ("idle", (), 16),
    ("walk", (Key.D,), 40),
    ("run", (Key.D, Key.LEFT_SHIFT), 40),
    ("aim", (Key.Q,), 32),
)


def phase(tick):
    for name, buttons, duration in PHASES:
        if tick < duration:
            return name, buttons, tick
        tick -= duration
    return None, (), 0


def verify(project):
    game = PaintedHarlem(project)
    seen = {name: set() for name, _, _ in PHASES}
    top_speed = {name: 0. for name, _, _ in PHASES}
    begin = game.controller.position
    ticks = sum(duration for _, _, duration in PHASES)

    def controls(tick):
        previous, _, elapsed = phase(tick - 1)
        if tick > 0 and elapsed >= 12 and game.player.clip_name == previous:
            seen[previous].add(game.player.region)
            top_speed[previous] = max(top_speed[previous], game.controller.velocity.x)
        _, held, _ = phase(tick)
        return engine.InputFrame(held=frozenset(held))

    engine.run_headless(scene=game.manager, controls=game.controls, ticks=ticks,
                        fixed_step=engine.FixedStep(hz=STEP_HZ), inputs=controls)
    assert all(seen.values()), f"Missing clips: {seen.keys() - {clip for clip, frames in seen.items() if frames}}"
    assert len(seen["walk"]) >= 3 and len(seen["run"]) >= 3, f"Movement poses did not advance: {seen}"
    assert top_speed["run"] > top_speed["walk"] * 1.6
    assert game.controller.grounded and game.controller.position.y == begin.y
    assert game.controller.position.x > begin.x + 100
    print("Harlem pilot passed idle, walk, run, aim, sprite animation and floor contact.")


def capture(project, output):
    import ctypes
    from ctypes import wintypes
    import os

    from PIL import ImageGrab

    title = "Painted Harlem | 1080p capture"
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
    user32.FindWindowW.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user32.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    user32.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
    output.mkdir(parents=True, exist_ok=True)

    class Capture(PaintedHarlem):
        tick = 0

        def _tick(self, seconds):
            name, buttons, _ = phase(self.tick)
            if name is None:
                engine.request_quit()
                return
            engine.InputFrame(held=frozenset(buttons)).apply(self.controls)
            super()._tick(seconds)
            self.tick += 1

    game = Capture(project)
    saved = set()

    def frame(_):
        name, _, elapsed = phase(game.tick)
        if name == "idle" or name is None or elapsed < 19 or name in saved:
            return
        if game.player.clip_name != name:
            return
        assert game.scene.viewport.drawable_size == PLAY_SIZE, game.scene.viewport.drawable_size
        window = user32.FindWindowW(None, title)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
        assert window and pid.value == os.getpid(), pid.value
        rect, origin = wintypes.RECT(), wintypes.POINT()
        assert user32.GetClientRect(window, ctypes.byref(rect))
        assert user32.ClientToScreen(window, ctypes.byref(origin))
        assert (rect.right, rect.bottom) == PLAY_SIZE
        bbox = origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom
        image = ImageGrab.grab(bbox, all_screens=True)
        assert image.size == PLAY_SIZE
        path = output / f"harlem-painted-{name}-1080p.png"
        image.save(path)
        saved.add(name)
        print(path, flush=True)

    engine.run(title, scene=game.manager, controls=game.controls, asset_dir=project,
               fixed_step=engine.FixedStep(hz=STEP_HZ), window_size=PLAY_SIZE,
               simulation=game.rules.simulation, on_frame=frame)
    assert saved == {"walk", "run", "aim"}, saved


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--capture", type=Path, help="capture walk, run and aim as native 1080p PNGs")
    args = parser.parse_args()
    verify(args.project.resolve())
    if args.capture:
        capture(args.project.resolve(), args.capture)
