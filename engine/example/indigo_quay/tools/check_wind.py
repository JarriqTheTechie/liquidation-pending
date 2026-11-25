"""Measure the awning paint, stationary supports and projected moving shadow in native frames."""

import argparse
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import engine
from engine import _mesh
from engine.assets import AssetDirectory, TextureData
from engine.example.indigo_quay import market
from engine.example.indigo_quay.renderer import QuayRenderer, run_window
from engine.example.indigo_quay.tools.offscreen_review import hidden_framebuffer
from engine.example.stormbell.game import look_at
from engine.geometry import MeshData, Position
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
from engine.shadows import ShadowSettings
from tests.gpu_readback import pixels


def check(backend: str, output: Path | None = None) -> None:
    os.environ["SDL_GPU_DRIVER"] = backend
    size = (960, 540)
    viewport = Viewport(window_size=size)
    scene = Scene()
    atlas = AssetDirectory(market.ASSETS)
    paint = atlas.texture("materials/market_atlas.png")
    obj = market._kit()._model("models/market/awning_fruit.glb").draws[0].mesh

    def cloth_face(vertices):
        return all(int(v.u * 4) + 4 * int(v.v * 4) == 13 for v in vertices)

    # In the complete canopy the pinned stretcher sits behind the cloth. Hang an
    # extra copy of its actual wooden faces just underneath, using the identical
    # awning deformation shader, so the readback can inspect the fixed support.
    exposed = Position(y=-0.9)
    indices = []
    for i in range(0, len(obj.indices), 3):
        face = obj.indices[i : i + 3]
        if not cloth_face([obj.vertices[n] for n in face]):
            indices.extend(face)
    beam = MeshData(obj.vertices, indices)
    scene.add(
        SceneObject(
            position=exposed,
            mesh=beam,
            texture=paint,
            material=Material(
                lit=True, casts_shadow=False, receives_shadow=False, sampling="mipmap"
            ),
        )
    )
    scene.add(
        SceneObject(
            mesh=obj,
            position=Position(),
            texture=paint,
            material=Material(
                lit=True, casts_shadow=True, receives_shadow=False, sampling="mipmap"
            ),
        )
    )
    floor = TextureData(width=1, height=1, rgba=bytes((220, 181, 128, 255)))
    scene.add(
        SceneObject(
            mesh=MeshData.box(width=24, height=0.2, depth=26),
            position=Position(y=-0.1),
            texture=floor,
            material=Material(lit=True, casts_shadow=False, receives_shadow=True),
        )
    )
    cam = Camera(projection=Perspective(vertical_fov_degrees=45, near=0.12, far=45))
    look_at(cam, Position(x=0.75, y=5.3, z=12.8), Position(x=0, y=1.4, z=3.6))
    level = SceneFile(scene=scene, camera=cam, assets=atlas)
    light = DirectionalLight(
        direction=Position(x=1.05, y=1, z=-1.3),
        ambient=0.55,
        shadows=ShadowSettings(resolution=2048, width=18, height=18, depth=45),
    )
    phases = (0.1, 1.69, 0.1)
    samples = []

    def screen(point, shadow=False):
        if shadow:
            point = point - light.direction.scaled(point.y / light.direction.y)
        projected = cam.project(point, viewport)
        assert projected is not None
        return projected.x, projected.y

    masks = {k: Image.new("L", size) for k in ("fabric", "wood", "floor")}
    brushes = {k: ImageDraw.Draw(v) for k, v in masks.items()}
    for i in range(0, len(obj.indices), 3):
        verts = [obj.vertices[n] for n in obj.indices[i : i + 3]]
        pts = [Position(x=v.x, y=v.y, z=v.z) for v in verts]
        cloth = cloth_face(verts)
        brushes["fabric" if cloth else "wood"].polygon(
            [screen(p) for p in pts], fill=255
        )
        if cloth:
            brushes["floor"].polygon([screen(p, True) for p in pts], fill=255)
        else:
            brushes["wood"].polygon([screen(p + exposed) for p in pts], fill=255)
    fabric = np.asarray(masks["fabric"].filter(ImageFilter.MaxFilter(7))) > 0
    solid = np.asarray(masks["wood"].filter(ImageFilter.MinFilter(3))) > 0
    fixed = solid & ~fabric
    cast = (
        (np.asarray(masks["floor"].filter(ImageFilter.MaxFilter(9))) > 0)
        & ~fabric
        & ~solid
    )
    prepare = QuayRenderer.depth_target

    def capture(renderer, w, h):
        renderer.wind_meshes[id(beam)] = renderer.wind_meshes[id(obj)]
        depth = prepare(renderer, w, h)
        raw, stride = pixels(renderer, w, h, depth)
        fmt = renderer.api.SDL_GetGPUSwapchainTextureFormat(
            renderer.device, renderer.window
        )
        image = Image.frombytes(
            "RGBA",
            size,
            raw,
            "raw",
            "RGBA" if fmt == _mesh.RGBA8_UNORM else "BGRA",
            stride * 4,
        ).convert("RGB")
        if output:
            output.mkdir(parents=True, exist_ok=True)
            image.save(output / f"{backend}-cloth-{len(samples)}.png")
        samples.append(np.array(image, dtype=np.int16))
        if len(samples) == 3:
            engine.request_quit()
        return depth

    with (
        patch.object(QuayRenderer, "depth_target", capture),
        hidden_framebuffer(size),
    ):
        run_window(
            level,
            Controls(),
            None,
            light,
            lambda: Position(y=1.6, z=3.1),
            cinematic=True,
            size=size,
            fullscreen=False,
            watercolor=False,
            wind_clock=lambda: phases[len(samples)],
        )
    changed = np.max(np.abs(samples[0] - samples[1]), axis=2) > 4
    pixels_fabric = np.count_nonzero(changed & fabric)
    pixels_shadow = np.count_nonzero(changed & cast)
    fixed_total = np.count_nonzero(fixed)
    fixed_changed = np.count_nonzero(changed & fixed)
    assert pixels_fabric > 100 and pixels_shadow > 25 and fixed_total > 50, (
        pixels_fabric,
        pixels_shadow,
        fixed_total,
    )
    assert fixed_changed < max(2, fixed_total * 0.01), (fixed_changed, fixed_total)
    assert np.array_equal(samples[0], samples[2]), "Frozen wind phase drifted."
    print(
        f"{backend}: {pixels_fabric} changing cloth pixels, {pixels_shadow} changing floor-shadow pixels; "
        f"{fixed_total - fixed_changed}/{fixed_total} pinned support interior pixels steady. Repeated phase is pixel-identical."
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--backend", choices=("vulkan", "direct3d12", "metal"), default="vulkan"
    )
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    check(args.backend, args.output)
