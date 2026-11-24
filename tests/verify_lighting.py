from itertools import count
import os
from unittest.mock import patch

import engine
from engine import _gpu_types as t, sdl
from engine.assets import TextureData
from engine.example.lighting_workshop import LightCourse
from engine.geometry import Color, MeshData, Position
from engine.scene import SceneObject
from engine.scene import _GeometryScene
from tests.gpu_readback import pixels
from tests.verify_shadows import verify as silhouette


def verify(driver: str) -> None:
    course = LightCourse()
    api = sdl.load()
    prepare, create = _GeometryScene.depth_target, api.SDL_CreateGPUDevice
    frames: list[tuple[int, int]] = []

    def read(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        depth = prepare(renderer, width, height)
        data, stride = pixels(renderer, width, height, depth)
        frames.append(tuple_sample(data, stride, width, height))
        if len(frames) == 1:
            course.lamp.position = Position(x=1, z=3)
            course.spot.rotation_y_degrees = -30
        elif len(frames) == 2:
            course.lamp.position = Position(x=20, z=3)
            course.spot.rotation_y_degrees = 90
        else:
            engine.request_quit()
        return depth

    with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name: create(formats, debug, driver.encode())), patch.object(_GeometryScene, "depth_target", read):
        engine.run("Light readback", scene=course.level, light=course.sun, window_size=(256, 256))
    assert frames[0][0] > frames[1][0] + 10 and frames[1][1] > frames[0][1] + 10, frames
    assert min(frames[1]) > max(frames[2]), frames
    print(driver, frames)


def tuple_sample(data: bytes, stride: int, width: int, height: int) -> tuple[int, int]:
    def green(x: int) -> int:
        return data[4*((height//2)*stride + width//2 + x*height//4)+1]
    return green(-1), green(1)


def mask_color(driver: str, threshold: float) -> int:
    panel = SceneObject(mesh=MeshData.panel(width=2, height=2), tint=Color(0, .2, 0), position=Position(z=3),
                        material=engine.Material(alpha_cutoff=threshold),
                        texture=TextureData(width=1, height=1, rgba=bytes((255,255,255,120))))
    result = []
    prepare = _GeometryScene.depth_target

    def read(renderer: _GeometryScene, w: int, h: int) -> t.DepthStencilTargetInfo:
        depth = prepare(renderer, w, h)
        data, stride = pixels(renderer, w, h, depth)
        result.append(data[4*((h//2)*stride+w//2)+1])
        engine.request_quit()
        return depth

    with patch.dict(os.environ, SDL_GPU_DRIVER=driver), patch.object(_GeometryScene, "depth_target", read):
        engine.run(objects=[panel], window_size=(128,128))
    return result[0]


def replay(driver: str | None) -> list[tuple[Position, float]]:
    course = LightCourse()
    history: list[tuple[Position, float]] = []
    rate = engine.FixedStep(hz=64)

    def tick(seconds: float) -> None:
        course.update(seconds)
        history.append((course.lamp.position, course.spot.rotation_y_degrees))
        if len(history) == 32:
            engine.request_quit()

    if driver is None:
        engine.run_headless(scene=course.level, ticks=32, fixed_step=rate, on_update=tick)
    else:
        with patch.dict(os.environ, SDL_GPU_DRIVER=driver), patch("engine._runtime.perf_counter", side_effect=count(0, 1/64)):
            engine.run(scene=course.level, fixed_step=rate, on_update=tick, light=course.sun)
    return history


if __name__ == "__main__":
    reference = replay(None)
    for backend in ("direct3d12", "vulkan"):
        assert replay(backend) == reference
        assert mask_color(backend, .3) + 80 < mask_color(backend, .7)
        verify(backend)
        silhouette(backend, cutoff=.3)
        silhouette(backend, cutoff=.7)
