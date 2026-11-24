"""Prove an off-camera cutout casts its silhouette onto a visible lit receiver."""

from unittest.mock import patch

from engine import _gpu_types as t, sdl
from engine._runtime import request_quit
from engine.assets import TextureData
from engine.geometry import MeshData, Position, Transform
from engine.scene import Camera, DirectionalLight, Material, Orthographic, SceneObject, _GeometryScene, run
from engine.shadows import ShadowSettings
from tests.gpu_readback import pixels


def verify(driver: str, *, cutoff: float | None = None) -> None:
    api = sdl.load()
    create = api.SDL_CreateGPUDevice
    prepare = _GeometryScene.depth_target
    pose = Transform(position=Position(x=3.2, z=4))
    mask = TextureData(width=2, height=1, rgba=bytes((255, 255, 255, 120 if cutoff is not None else 0, 255, 255, 255, 255)))
    caster = SceneObject(mesh=MeshData.panel(width=2, height=2), texture=mask, position=Position(), transform=pose,
                         material=Material(alpha_cutoff=cutoff))
    wall = SceneObject(mesh=MeshData.panel(width=6, height=6), position=Position(z=6),
                       material=Material(lit=True, casts_shadow=False))
    frames: list[tuple[int, int]] = []

    def capture(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        assert api.SDL_GetGPUDeviceDriver(renderer.device).decode() == driver
        depth = prepare(renderer, width, height)
        data, stride = pixels(renderer, width, height, depth)
        # For this camera one viewport height spans four world units. The alpha
        # seam at world x=3.2 casts onto x=1.2 two meters behind the caster.
        def green(x: float) -> int:
            px = int(width / 2 + x * height / 4)
            return data[4 * (stride * (height // 2) + px) + 1]

        frames.append((green(.65), green(1.75)))
        if len(frames) == 1:
            pose.position = Position(x=7, z=4)
        else:
            request_quit()
        return depth

    camera = Camera(projection=Orthographic(view_height=4))
    light = DirectionalLight(direction=Position(x=1, z=-1), ambient=.16,
                             shadows=ShadowSettings(resolution=512, center=Position(z=5), width=12, height=8, depth=16))
    with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                      create(formats, debug, driver.encode())), patch.object(_GeometryScene, "depth_target", capture):
        run("Shadow silhouette check", objects=[wall, caster], light=light, camera=camera, window_size=(256, 256))
    (through_hole, shadow), (unshadowed, restored) = frames
    if cutoff is not None and cutoff < .47:
        assert abs(through_hole-shadow) <= 2 and unshadowed > shadow + 40, frames
    else:
        assert through_hole > shadow + 40 and abs(unshadowed-through_hole) <= 2, frames
    assert abs(restored-unshadowed) <= 2, frames
    print(f"{driver} cutout/lit {through_hole}, shaded {shadow}, moved caster {restored}")


if __name__ == "__main__":
    for backend in ("direct3d12", "vulkan"):
        verify(backend)
