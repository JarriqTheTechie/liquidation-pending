"""Native foot-of-curb check using depth contact only, with cast shadows disabled."""

import argparse
import os
from unittest.mock import patch

import numpy as np

import engine
from engine import _mesh
from engine.assets import AssetDirectory, TextureData
from engine.example.indigo_quay.market import ASSETS
from engine.example.indigo_quay.renderer import QuayRenderer, run_window
from engine.example.indigo_quay.tools.offscreen_review import hidden_framebuffer
from engine.example.stormbell.game import look_at
from engine.geometry import MeshData, Position, Transform
from engine.input import Controls, Viewport
from engine.scene import (
    Camera,
    DirectionalLight,
    Material,
    Perspective,
    Scene,
    SceneFile,
    SceneObject,
)
from tests.gpu_readback import pixels


def check(backend):
    os.environ["SDL_GPU_DRIVER"] = backend
    size = (720, 480)
    viewport = Viewport(window_size=size)
    matte = TextureData(width=1, height=1, rgba=bytes((210, 175, 132, 255)))
    surface = Material(lit=True, casts_shadow=False, receives_shadow=False)
    scene = Scene()
    ground = MeshData.box(width=8, height=0.16, depth=9)
    scene.add(
        SceneObject(
            mesh=ground, texture=matte, position=Position(y=-0.08), material=surface
        )
    )
    foot = Transform(position=Position(y=0.16))
    scene.add(
        SceneObject(
            mesh=MeshData.box(width=0.68, height=0.32, depth=0.36),
            texture=matte,
            position=Position(),
            transform=foot,
            material=surface,
        )
    )
    cam = Camera(projection=Perspective(vertical_fov_degrees=42, near=0.13, far=20))
    look_at(cam, Position(x=0.43, y=1.26, z=-2.25), Position(y=0.1))
    source = SceneFile(scene=scene, camera=cam, assets=AssetDirectory(ASSETS))
    prepare = QuayRenderer.depth_target
    images = []

    def sample(renderer, w, h):
        depth = prepare(renderer, w, h)
        data, stride = pixels(renderer, w, h, depth)
        rgb = np.frombuffer(data, dtype=np.uint8).reshape(h, stride, 4)[:, :w, :3]
        if (
            renderer.api.SDL_GetGPUSwapchainTextureFormat(
                renderer.device, renderer.window
            )
            != _mesh.RGBA8_UNORM
        ):
            rgb = rgb[:, :, ::-1]
        images.append(rgb.copy().astype(float))
        if len(images) == 1:
            foot.teleport(Position(x=3.12, y=0.16))
        else:
            engine.request_quit()
        return depth

    with hidden_framebuffer(size), patch.object(QuayRenderer, "depth_target", sample):
        run_window(
            source,
            Controls(),
            None,
            DirectionalLight(ambient=0.75),
            lambda: Position(),
            cinematic=True,
            size=size,
            fullscreen=False,
            watercolor=False,
        )

    def difference(zlist):
        changed = []
        for z in zlist:
            for x in np.linspace(-0.25, 0.25, 17):
                p = cam.project(Position(x=x, z=z), viewport)
                iy, ix = round(p.y), round(p.x)
                changed.append((images[1][iy, ix] - images[0][iy, ix]).mean())
        return np.array(changed)

    near = difference(np.linspace(-0.196, -0.225, 12))
    far = difference(np.linspace(-1, -0.87, 8))
    print(
        f"{backend}: ground at curb foot darkened by median {np.median(near):.2f}/255, "
        f"max {near.max():.2f}/255. Distant control max difference {max(abs(far)):.2f}/255."
    )
    assert (near > 1).sum() > 15 and np.max(np.abs(far)) < 1


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--backend", choices=("vulkan", "direct3d12", "metal"), default="vulkan"
    )
    check(cli.parse_args().backend)
