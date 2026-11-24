from contextlib import ExitStack
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from engine import _gpu_types as t
from engine import _handles as h
from engine import _mesh as mesh
from engine.assets import AssetDirectory, TextureData
from engine.example.forest.renderer import _atlas_mips, _ForestRenderer
from engine.example.forest.trail_materials import cutout_levels, trail_texture
from engine.geometry import MeshData, Position, Transform
from engine.scene import (
    Camera,
    DirectionalLight,
    Material,
    Scene,
    SceneManager,
    SceneObject,
    _UploadedMesh,
)


class ForestRenderingTests(TestCase):
    def test_trail_cutouts_keep_coverage_through_nonsquare_and_odd_mips(self) -> None:
        for name in ("fir_spray", "sword_fern"):
            with self.subTest(name=name):
                image = trail_texture(name)
                levels = cutout_levels(name, image)
                self.assertIs(levels[0], image.rgba)
                self.assertEqual(
                    len(levels), max(image.width, image.height).bit_length()
                )
                coverage = sum(c >= 128 for c in image.rgba[3::4]) / (
                    image.width * image.height
                )
                for lod, pixels in enumerate(levels[1:], 1):
                    texels = max(1, image.width >> lod) * max(1, image.height >> lod)
                    self.assertEqual(len(pixels), 4 * texels)
                    self.assertLessEqual(
                        abs(sum(c >= 128 for c in pixels[3::4]) - coverage * texels), 1
                    )

    def test_camera_hidden_tree_keeps_its_cached_shadow_until_it_moves(self) -> None:
        api = Mock()
        api.SDL_CreateGPUSampler.return_value = h.Sampler(1)
        api.SDL_CreateGPUTexture.return_value = h.Texture(2)
        pose = Transform(visible=False)
        tree = SceneObject(
            position=Position(z=4),
            transform=pose,
            mesh=MeshData.cube(),
            material=Material(lit=True),
        )
        scene, camera = Scene([tree]), Camera()
        buffers = _UploadedMesh(t.BufferBinding(), t.BufferBinding(), 36)
        with ExitStack() as stack:
            stack.enter_context(
                patch.object(mesh, "create_pipeline", return_value=h.Pipeline(3))
            )
            stack.enter_context(
                patch.object(mesh, "upload_texture", return_value=h.Texture(4))
            )
            stack.enter_context(
                patch(
                    "engine.example.forest.renderer._pipeline",
                    return_value=h.Pipeline(5),
                )
            )
            stack.enter_context(
                patch.object(_ForestRenderer, "_upload_mesh", return_value=buffers)
            )
            renderer = _ForestRenderer(
                api,
                h.Device(1),
                h.Window(1),
                stack,
                manager=SceneManager(scene),
                camera=camera,
                assets=AssetDirectory(Path.cwd()),
                light=DirectionalLight(),
                canopy=[tree],
                ground=[],
                casters=[tree],
            )
            renderer.depth_target(1920, 1080)
            self.assertFalse(renderer._on_screen)
            self.assertEqual(api.SDL_DrawGPUIndexedPrimitives.call_count, 1)
            pose.visible = True
            camera.position = Position(x=1)
            scene.replace([tree])
            renderer.depth_target(1920, 1080)
            self.assertEqual(len(renderer._on_screen), 1)
            self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 1)
            pose.position = Position(x=2)
            renderer.depth_target(1920, 1080)
            self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 2)

    def test_atlas_mip_retains_cutout_area_and_opaque_bark_relief(self) -> None:
        size = 128
        pixels = bytearray()
        visible = 0
        for y in range(size):
            for x in range(size):
                pixels.extend((80, 40, 20, 150 + 100 * (x % 2)))
            for x in range(size):
                leaf = (x * 353 + y * 463 + x * y * 37) % 13 < 4
                visible += leaf
                pixels.extend((0, 200, 0, 255) if leaf else (250, 0, 250, 0))
        image = TextureData(width=size * 2, height=size, rgba=bytes(pixels))
        full, mip = _atlas_mips(image, 2)
        self.assertIs(full, image.rgba)
        bark = bytearray()
        leaves = bytearray()
        for start in range(0, len(mip), size * 4):
            bark.extend(mip[start : start + size * 2])
            leaves.extend(mip[start + size * 2 : start + size * 4])
        self.assertEqual(set(bark[3::4]), {200})
        self.assertEqual(set(bark[0::4]), {80})
        self.assertLessEqual(abs(sum(a >= 128 for a in leaves[3::4]) - visible / 4), 1)
        self.assertTrue(
            all(
                leaves[i] == 0 for i in range(0, len(leaves), 4) if leaves[i + 3] >= 128
            )
        )
