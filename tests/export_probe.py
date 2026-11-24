"""Acceptance probe copied into a generated project by verify_project_export."""

import ctypes as c
from pathlib import Path
import sys
from unittest.mock import patch

import engine
from engine import _gpu_types as t
from engine.collision import Bounds
from engine.geometry import Position
from engine.native import COLLISION_LIBRARY
from engine.scene import _GeometryScene
from tests.gpu_readback import pixels


def _loaded_module(name: str) -> Path:
    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.GetModuleHandleW.argtypes = [c.c_wchar_p]
    kernel.GetModuleHandleW.restype = c.c_void_p
    kernel.GetModuleFileNameW.argtypes = [c.c_void_p, c.c_wchar_p, c.c_uint32]
    kernel.GetModuleFileNameW.restype = c.c_uint32
    handle = kernel.GetModuleHandleW(name)
    assert handle, name
    path = c.create_unicode_buffer(32768)
    assert 0 < kernel.GetModuleFileNameW(handle, path, len(path)) < len(path)
    return Path(path.value).resolve()


def verify() -> None:
    game = Path(__file__).resolve().parents[1]
    bundle = game.parent
    runtime = bundle / "runtime"
    assert Path.cwd() == game
    assert Path(sys.executable) == runtime / "python.exe"
    assert all(Path(p).is_relative_to(bundle) for p in sys.path), sys.path
    assert Path(engine.__file__).parent == runtime / "engine"
    level = engine.load_scene("levels/arrival.json")
    movement = level.collision.move_and_slide(Bounds(width=1, height=1, depth=1),
        at=Position(x=-6, y=-.25), displacement=Position(x=8))
    assert movement.contacts and abs(movement.position.x + 4.5) < .001, movement
    prepare = _GeometryScene.depth_target
    observed = 0

    def capture(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal observed
        depth = prepare(renderer, width, height)
        data, _ = pixels(renderer, width, height, depth)
        texture = level.assets.texture("surface.png").rgba
        assert len(texture) == 4
        rgba = tuple(texture)
        bgra = rgba[2], rgba[1], rgba[0], rgba[3]
        observed = sum(pixel in (rgba, bgra) for pixel in zip(*[iter(data)] * 4, strict=True))
        assert observed > 50, (rgba, observed)
        engine.request_quit()
        return depth

    with patch.object(_GeometryScene, "depth_target", capture):
        engine.run("Export acceptance", scene=level, window_size=(384, 256))
    for name in ("SDL3.dll", COLLISION_LIBRARY.name):
        assert _loaded_module(name) == runtime / "engine/.native" / name
    assert _loaded_module(f"python{sys.version_info.major}{sys.version_info.minor}.dll").parent == runtime
    print(f"{observed} pixels matched the packaged texture. Native collision stopped at x={movement.position.x:.4f}.")
