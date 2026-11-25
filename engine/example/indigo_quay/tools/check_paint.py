"""Native regression for ordinary, instanced, skinned and alpha-cutout receivers under one moving shadow."""

from __future__ import annotations

import argparse
import os
from collections.abc import Iterator, Sequence
from dataclasses import replace
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

import engine
from engine import _gpu_types as t
from engine import _mesh
from engine.assets import AssetDirectory, TextureData
from engine.example.indigo_quay import market
from engine.example.indigo_quay.renderer import QuayRenderer, run_window
from engine.example.stormbell.renderer import Instance
from engine.geometry import Color, Matrix, MeshData, Position, SkinWeights, Transform
from engine.input import Controls, Viewport
from engine.lighting import PointLight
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

SIZE = (768, 432)
CENTRES = (-2.5, -1.25, 0.0, 1.25, 2.5)
type Channels = tuple[float, ...]


def verify(backend: str, output: Path | None = None) -> None:
    os.environ["SDL_GPU_DRIVER"] = backend
    mat = Material(
        lit=True, casts_shadow=False, receives_shadow=True, sampling="mipmap"
    )
    patch_rgb = bytes((202, 167, 124, 255))
    opaque = TextureData(width=16, height=16, rgba=patch_rgb * 256)
    mask = TextureData(
        width=16,
        height=16,
        rgba=b"".join(
            patch_rgb if x < 11 or y < 11 else bytes((202, 167, 124, 0))
            for y in range(16)
            for x in range(16)
        ),
    )
    face = MeshData.panel(width=1.0, height=1.7)
    scene = Scene()
    for i, x in enumerate(CENTRES):
        pos = Position(x=x, z=3.0)
        if i == 3:
            root = Transform(position=pos)
            bone = Transform()
            bone.reparent(root)
            skin = SkinWeights((0, 0, 0, 0), (1.0, 0.0, 0.0, 0.0))
            rig = MeshData([replace(v, skin=skin) for v in face.vertices], face.indices)
            scene.add(
                SceneObject(
                    position=Position(),
                    transform=root,
                    mesh=rig,
                    texture=opaque,
                    material=mat,
                    _joints=((bone, Transform().matrix()),),
                )
            )
        elif i == 4:
            scene.add(
                SceneObject(
                    position=pos,
                    mesh=face,
                    texture=mask,
                    material=replace(mat, alpha_cutoff=0.5),
                )
            )
        else:
            # The unique geometry on the left takes the regular path. The middle two share an instance draw.
            geom = MeshData(list(face.vertices), list(face.indices)) if i == 0 else face
            scene.add(
                SceneObject(position=pos, mesh=geom, texture=opaque, material=mat)
            )
    blocker = Transform(position=Position(y=0.98, z=2.2))
    scene.add(
        SceneObject(
            position=Position(),
            transform=blocker,
            mesh=MeshData.panel(width=9, height=0.42),
            texture=opaque,
            material=Material(casts_shadow=True),
            tint=Color(0.2, 0.2, 0.2),
        )
    )
    lens = Perspective(vertical_fov_degrees=43, near=0.3, far=30)
    cam = Camera(position=Position(z=-3.2), projection=lens)
    world = SceneFile(scene=scene, camera=cam, assets=AssetDirectory(market.ASSETS))
    light = DirectionalLight(
        direction=Position(y=1, z=-1),
        ambient=0.77,
        shadows=ShadowSettings(resolution=1024, width=12, height=12, depth=30),
    )
    frames: list[tuple[list[Channels], list[Channels], Channels]] = []
    paths = set()
    original_groups = QuayRenderer._visible_groups

    def observed(
        renderer: QuayRenderer, view: Matrix, lamps: Sequence[PointLight]
    ) -> Iterator[list[Instance]]:
        for group in original_groups(renderer, view, lamps):
            obj = group[0][0].obj
            if obj.material.lit:
                route = (
                    "instanced"
                    if len(group) > 1
                    else "skinned"
                    if obj._joints
                    else "cutout"
                    if obj.material.alpha_cutoff is not None
                    else "ordinary"
                )
                paths.add(route)
            yield group

    original_depth = QuayRenderer.depth_target
    viewport = Viewport(window_size=SIZE)

    def capture(renderer: QuayRenderer, w: int, h: int) -> t.DepthStencilTargetInfo:
        depth = original_depth(renderer, w, h)
        data, stride = pixels(renderer, w, h, depth)
        order = (
            (0, 1, 2)
            if renderer.api.SDL_GetGPUSwapchainTextureFormat(
                renderer.device, renderer.window
            )
            == _mesh.RGBA8_UNORM
            else (2, 1, 0)
        )

        def sample(x: float, y: float) -> Channels:
            screen = cam.project(Position(x=x, y=y, z=3), viewport)
            assert screen is not None
            offsets = [
                ((round(screen.y) + j) * stride + round(screen.x) + i) * 4
                for i in range(-1, 2)
                for j in range(-1, 2)
            ]
            return tuple(
                sum(data[k + channel] for k in offsets) / len(offsets)
                for channel in order
            )

        if output:
            image = import_module("PIL.Image")

            pic = image.frombytes(
                "RGBA",
                (w, h),
                data,
                "raw",
                "RGBA" if order[0] == 0 else "BGRA",
                stride * 4,
            )
            output.mkdir(parents=True, exist_ok=True)
            pic.convert("RGB").save(output / f"{backend}-shadow-{len(frames)}.png")
        frames.append(
            (
                [sample(x, 0.18) for x in CENTRES],
                [sample(x, -0.45) for x in CENTRES],
                sample(CENTRES[-1] + 0.4, -0.67),
            )
        )
        if len(frames) == 1:
            blocker.teleport(Position(y=2.2, z=2.2))
        else:
            engine.request_quit()
        return depth

    with (
        patch.object(QuayRenderer, "_visible_groups", observed),
        patch.object(QuayRenderer, "depth_target", capture),
    ):
        run_window(
            world,
            Controls(),
            None,
            light,
            lambda: Position(z=3),
            cinematic=True,
            size=SIZE,
            fullscreen=False,
            watercolor=False,
        )
    assert paths == {"ordinary", "instanced", "skinned", "cutout"}, paths
    shades, suns, hole = frames[0]
    assert hole[2] > hole[0] + 32, ("Foliage cutout failed", hole)
    for i, (shade, sun) in enumerate(zip(shades, suns, strict=True)):
        lifted = frames[1][0][i]
        assert (
            sun[0] > shade[0] + 24 and shade[2] / shade[0] > sun[2] / sun[0] + 0.08
        ), ("Shadow lost hue", i, shade, sun)
        assert max(abs(a - b) for a, b in zip(sun, lifted, strict=True)) < 8, (
            "Moving shadow stuck",
            i,
            sun,
            lifted,
        )
        assert max(abs(a - b) for a, b in zip(shade, shades[0], strict=True)) < 8, (
            "Path mismatch",
            i,
            shade,
            shades[0],
        )
    print(
        f"{backend}: {sorted(paths)}, sun {suns[0]}, shade {shades[0]}, moving shadow and alpha hole passed."
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--backend", choices=("vulkan", "direct3d12", "metal"), default="vulkan"
    )
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    verify(args.backend, args.output)
