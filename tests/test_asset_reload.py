from contextlib import ExitStack
import ctypes as c
from pathlib import Path
from shutil import copyfile
from struct import pack
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from zlib import compress, crc32

import engine
from engine import _gpu_types as t, _handles as h, _mesh, sdl
from engine.assets import AssetError
from engine.geometry import Position
from engine.scene import _GeometryScene


def png(red: int) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return pack(">I", len(data)) + tag + data + pack(">I", crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", compress(bytes([0, red, 0, 0, 255]))) + chunk(b"IEND", b""))


class AssetReloadTests(TestCase):
    def test_reload_updates_both_draws_and_rolls_back_decode_or_transfer_failure(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_CreateGPUSampler.return_value = h.Sampler(1)
        handles = [h.Texture(i) for i in range(10, 14)]
        api.SDL_CreateGPUTexture.side_effect = handles
        api.SDL_CreateGPUTransferBuffer.return_value = h.TransferBuffer(1)
        memory = c.create_string_buffer(4)
        api.SDL_MapGPUTransferBuffer.return_value = c.addressof(memory)
        device = h.Device(1)
        with TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            copyfile(Path(__file__).resolve().parents[1] / "engine/example/cargo/assets/crate.glb", root / "crate.glb")
            texture = root / "color.png"
            texture.write_bytes(png(63))
            assets = engine.AssetDirectory(root)
            assets.preload("crate.glb", "color.png")
            first = assets.texture("color.png")
            texture.unlink()
            items = [engine.Model("crate.glb", texture="color.png", position=Position(x=x)) for x in (-1, 1)]
            manager = engine.SceneManager(engine.Scene(items))
            resources.enter_context(patch.object(_mesh, "create_pipeline", return_value=h.Pipeline(1)))
            resources.enter_context(patch.object(_mesh, "upload_buffer", return_value=t.BufferBinding(buffer=h.Buffer(1))))
            renderer = _GeometryScene(api, device, h.Window(1), resources, camera=engine.Camera(), objects=(),
                                      manager=manager, assets=assets)
            renderer.depth_target(40, 40)
            self.assertIs(first, renderer.draws[0][0].texture)
            self.assertIs(renderer.draws[0][2], renderer.draws[1][2])

            texture.write_bytes(png(191))
            assets.reload("color.png")
            replacement = assets.texture("color.png")
            self.assertEqual(replacement.rgba, bytes([191, 0, 0, 255]))
            self.assertTrue(all(item.texture is replacement for item, _, _ in renderer.draws))
            self.assertIs(renderer.draws[0][2], renderer.draws[1][2])
            api.SDL_ReleaseGPUTexture.assert_called_once_with(device, handles[0])
            good_draws = renderer.draws

            texture.write_bytes(b"invalid")
            with self.assertRaises(AssetError):
                assets.reload("color.png")
            self.assertIs(assets.texture("color.png"), replacement)
            self.assertIs(renderer.draws, good_draws)

            texture.write_bytes(png(127))
            api.SDL_UploadToGPUTexture.side_effect = RuntimeError("copy failed")
            with self.assertRaisesRegex(RuntimeError, "copy failed"):
                assets.reload("color.png")
            self.assertIs(assets.texture("color.png"), replacement)
            self.assertIs(renderer.draws, good_draws)
            api.SDL_ReleaseGPUTexture.assert_called_with(device, handles[3])
            api.SDL_CancelGPUCommandBuffer.assert_called_once()
            self.assertEqual(api.SDL_ReleaseGPUTransferBuffer.call_count, 3)
        self.assertEqual(api.SDL_ReleaseGPUTexture.call_count, 4)
        self.assertIsNone(assets._refresh)
