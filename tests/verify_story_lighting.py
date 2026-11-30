"""Verify world lighting and unchanged screen overlays with GPU readback."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import engine
from engine import _gpu_types as t, sdl
from engine.assets import TextureData
from engine.geometry import Color
from engine.scene import _GeometryScene
from tests.gpu_readback import pixels


def verify(backend: str) -> None:
    texture = TextureData(width=1, height=1, rgba=bytes((220, 220, 220, 255)))
    camera = engine.Camera2D()
    lights = engine.Lighting2D(Color(.2, .2, .2), (
        engine.PointLight2D(engine.Vec2(50, 60), 30, Color(0, 1, 0), .8),
        engine.PointLight2D(engine.Vec2(145, 60), 30, Color(0, 1, 0), .8),
    ))
    raster = engine.Sprite(texture, transform=engine.Transform2D(position=engine.Vec2(50, 60)), size=engine.Vec2(90, 90))
    vectors = engine.Sprite("panel.svg", transform=engine.Transform2D(position=engine.Vec2(145, 60)), size=engine.Vec2(90, 90))
    hud = engine.FilledRect(layout=engine.ScreenLayout(width=10, height=10, tint=Color(0, .8, 0)))
    scene = engine.Scene([raster, vectors, hud], camera2d=camera, lighting2d=lights)
    api = sdl.load()
    create, depth_target = api.SDL_CreateGPUDevice, _GeometryScene.depth_target
    frames = 0

    def read(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal frames
        depth = depth_target(renderer, width, height)
        data, stride = pixels(renderer, width, height, depth)

        def green(x: float, y: float) -> int:
            return data[4 * (int(y) * stride + int(x)) + 1]

        def world_green(x: float, y: float) -> int:
            point = camera.world_to_screen(engine.Vec2(x, y), scene.viewport)
            return green(point.x, point.y)

        for x in (50, 145):
            center, edge, dark = (world_green(x+offset, 60) for offset in (0, 15, 33))
            assert 195 < center <= 220 and 55 < edge < 105 and 40 <= dark <= 50, (backend, center, edge, dark)
        assert abs(green(5, 5) - 204) <= 1
        frames += 1
        if frames == 1:
            camera.position, camera.zoom = engine.Vec2(30, 32), 1.5
        else:
            engine.request_quit()
        return depth

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "panel.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="90" height="90">'
            '<rect width="90" height="90" fill="#dcdcdc"/></svg>', encoding="utf-8")
        with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                          create(formats, debug, backend.encode())), patch.object(_GeometryScene, "depth_target", read):
            engine.run("2D lighting verification", scene=scene, asset_dir=root, window_size=(320, 240))
    assert frames >= 2
    print(f"{backend} passed raster and vector lighting, camera movement, and unaffected HUD readback")


if __name__ == "__main__":
    for driver in ("direct3d12", "vulkan"):
        verify(driver)
