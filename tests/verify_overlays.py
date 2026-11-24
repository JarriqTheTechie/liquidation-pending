"""Render the HUD to a readable GPU target using both Windows backends."""

from collections.abc import Sequence
from unittest.mock import patch
from pathlib import Path

import engine
from engine import _gpu_types as t, sdl
from engine.assets import TextureData
from engine.assets import AssetDirectory
from engine.example.fps2.gameplay import Game
from engine.example.fps2.hud import Hud as ClubHud
from engine.example.fps_example.gameplay import RangeGame
from engine.example.fps_example.hud import Hud as RangeHud
from engine.geometry import Color
from engine.mesh_builder import AtlasRegion
from engine.scene import _GeometryScene
from engine.ui import Anchor, FilledRect, Image, Label, ScreenLayout
from tests.gpu_readback import pixels


def verify(driver: str) -> None:
    api = sdl.load()
    original_depth = _GeometryScene.depth_target
    create = api.SDL_CreateGPUDevice
    checked = False

    def capture(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal checked
        depth = original_depth(renderer, width, height)
        device = renderer.device
        assert api.SDL_GetGPUDeviceDriver(device).decode() == driver
        image_data, stride = pixels(renderer, width, height, depth)
        center = 4 * ((height // 2) * stride + width // 2)
        pixel = image_data[center:center + 4]
        # Swapchains can be RGBA or BGRA. The test atlas uses the shared green channel.
        assert pixel[0] < 5 and 120 <= pixel[1] <= 135 and pixel[2] < 5, pixel
        assert image_data[center + 360:center + 364] == bytes((0, 0, 0, 255))
        assert image_data[:4] == bytes((255, 255, 255, 255))
        checked = True
        engine.request_quit()
        return depth

    # A wide cell avoids sampling the red neighbor under linear filtering.
    texture = TextureData(width=4, height=1, rgba=bytes((255, 0, 0, 255)) * 2 + bytes((0, 255, 0, 128)) * 2)
    background = FilledRect(layout=ScreenLayout(anchor=Anchor.CENTER, width=240, height=240, tint=Color(0, 0, 0)))
    sprite = Image(texture, region=AtlasRegion(2, 0, 2, 1),
                   layout=ScreenLayout(anchor=Anchor.CENTER, width=120, height=120))
    with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                      create(formats, debug, driver.encode())), patch.object(_GeometryScene, "depth_target", capture):
        engine.run("Overlay pixel check", objects=[background, sprite], window_size=(640, 360))
    assert checked
    print(f"{driver} preserved atlas selection, draw order, and half-alpha blending")


def verify_reticle(driver: str, name: str) -> None:
    assets = AssetDirectory(Path(__file__).resolve().parents[1] / "engine/example" / name / "assets")
    objects: Sequence[Image | Label]
    if name == "fps2":
        club = ClubHud(assets)
        club.update(Game())
        objects = club.objects
    else:
        bay = RangeHud(assets)
        bay.update(RangeGame(), feedback="idle")
        objects = bay.objects
    api = sdl.load()
    create = api.SDL_CreateGPUDevice
    original_depth = _GeometryScene.depth_target
    reference = b""
    sizes: set[tuple[int, int]] = set()
    draws = 0
    camera = engine.Camera()

    def capture(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal draws, reference
        draws += 1
        assert draws < 200, "Window did not deliver the requested resize"
        depth = original_depth(renderer, width, height)
        data, stride = pixels(renderer, width, height, depth)
        # Changing window width at constant height keeps logical pixels the same size.
        # Compare the actual artwork rather than assuming its center pixel is opaque.
        lines = [4 * (y * stride + width // 2 - 12) for y in range(height // 2 - 12, height // 2 + 12)]
        crop = b"".join(data[start:start + 96] for start in lines)
        assert any(crop[0::4]) or any(crop[1::4]) or any(crop[2::4]), "Missing reticle"
        if reference:
            # D3D/Vulkan interpolation can round by one at exact pixel boundaries.
            assert max(abs(a - b) for a, b in zip(reference, crop, strict=True)) <= 1, "Reticle shifted"
        else:
            reference = crop
        sizes.add((width, height))
        if draws == 1:
            camera.projection = engine.Perspective(vertical_fov_degrees=90)
            camera.rotation_y_degrees = 135
        elif draws == 2:
            api.SDL_SetWindowSize(renderer.window, 800, 360)
        elif (800, 360) in sizes:
            engine.request_quit()
        return depth

    black = FilledRect(layout=ScreenLayout(anchor=Anchor.CENTER, width=100, height=100, tint=Color(0, 0, 0)))
    with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                      create(formats, debug, driver.encode())), patch.object(_GeometryScene, "depth_target", capture):
        engine.run(f"{name} reticle check", objects=[black, *objects], camera=camera, window_size=(640, 360))
    assert sizes >= {(640, 360), (800, 360)}
    print(f"{driver} {name} retained its centered reticle through camera and window changes")


def verify_label(driver: str) -> None:
    api = sdl.load()
    create, original_depth = api.SDL_CreateGPUDevice, _GeometryScene.depth_target
    label = Label("9 HP", layout=ScreenLayout(anchor=Anchor.TOP_RIGHT, inset_x=17, inset_y=12,
                                              tint=Color(0, 0, 0)))
    right_margin: int | None = None
    first_width = frames = 0

    def capture(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal right_margin, first_width, frames
        frames += 1
        assert frames < 200, "Timed out waiting for resize"
        depth = original_depth(renderer, width, height)
        data, stride = pixels(renderer, width, height, depth)
        ink = [x for y in range(12, 20) for x in range(width - 90, width)
               if data[(y*stride+x)*4+1] < 64]
        assert ink, "Missing label"
        margin = width - 1 - max(ink)
        extent = max(ink) - min(ink)
        if right_margin is None:
            assert 17 <= margin < 25
            right_margin, first_width = margin, extent
            label.text = "100 HP"
        else:
            assert margin == right_margin and extent > first_width + 8
            if width == 800:
                engine.request_quit()
            else:
                api.SDL_SetWindowSize(renderer.window, 800, 360)
        return depth

    with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                      create(formats, debug, driver.encode())), patch.object(_GeometryScene, "depth_target", capture):
        engine.run("Mutable label check", objects=[label], window_size=(640, 360))
    print(f"{driver} preserved the right inset for 9 HP and 100 HP through resize")


if __name__ == "__main__":
    for backend in ("direct3d12", "vulkan"):
        verify(backend)
        verify_label(backend)
        for sample in ("fps_example", "fps2"):
            verify_reticle(backend, sample)
