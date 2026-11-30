"""Read back the current engine scene without relying on desktop capture or window focus."""
from contextlib import ExitStack, contextmanager
from collections.abc import Iterator
from pathlib import Path
import struct
import zlib
from unittest.mock import patch

import engine
from engine import _mesh
import ctypes as c
from typing import cast

from engine import _gpu_types as t, _handles as h, sdl
from engine.scene import _GeometryScene


def pixels(renderer: _GeometryScene, width: int, height: int, depth: t.DepthStencilTargetInfo) -> tuple[bytes, int]:
    """Return four-channel pixels and row stride in pixels using the window's native color format."""
    api, device = renderer.api, renderer.device
    native = cast(c.CDLL, api)
    download = native.SDL_DownloadFromGPUTexture
    download.argtypes = [h.CopyPass, c.POINTER(t.TextureRegion), c.POINTER(t.TextureTransferInfo)]
    download.restype = None
    wait = native.SDL_WaitForGPUIdle
    wait.argtypes = [h.Device]
    wait.restype = c.c_bool
    with ExitStack() as release:
        fmt = api.SDL_GetGPUSwapchainTextureFormat(device, renderer.window)
        image = api.SDL_CreateGPUTexture(device, t.TextureCreateInfo(
            format=fmt, usage=2, width=width, height=height, layer_count_or_depth=1, num_levels=1))
        release.callback(api.SDL_ReleaseGPUTexture, device, image)
        stride = ((width + 63) // 64) * 64
        size = stride * height * 4
        target = api.SDL_CreateGPUTransferBuffer(device, t.TransferBufferCreateInfo(usage=1, size=size))
        release.callback(api.SDL_ReleaseGPUTransferBuffer, device, target)
        command = api.SDL_AcquireGPUCommandBuffer(device)
        try:
            colors = sdl.ColorTargetInfo(texture=image, clear_color=(1, 1, 1, 1), load_op=1, store_op=0)
            render = api.SDL_BeginGPURenderPass(command, colors, 1, depth)
            try:
                renderer.draw(command, render, width / height)
            finally:
                api.SDL_EndGPURenderPass(render)
            copy = api.SDL_BeginGPUCopyPass(command)
            try:
                download(copy, t.TextureRegion(texture=image, w=width, h=height, d=1),
                         t.TextureTransferInfo(transfer_buffer=target, pixels_per_row=stride, rows_per_layer=height))
            finally:
                api.SDL_EndGPUCopyPass(copy)
        finally:
            api.SDL_SubmitGPUCommandBuffer(command)
        assert wait(device)
        address = api.SDL_MapGPUTransferBuffer(device, target, False)
        try:
            image_data = c.string_at(address, size)
        finally:
            api.SDL_UnmapGPUTransferBuffer(device, target)
    return image_data, stride


def chunk(name: bytes, data: bytes) -> bytes:
    return struct.pack(">I",len(data)) + name + data + struct.pack(">I",zlib.crc32(name+data))


def compressed_frame(renderer: _GeometryScene, width: int, height: int, depth: t.DepthStencilTargetInfo) -> bytes:
    raw, stride = pixels(renderer,width,height,depth)
    rgba = renderer.api.SDL_GetGPUSwapchainTextureFormat(renderer.device,renderer.window) == _mesh.RGBA8_UNORM
    scanlines = bytearray()
    previous = bytes(width*4)
    for y in range(height):
        row = bytearray(raw[y*stride*4:(y*stride+width)*4])
        if not rgba:
            row[0::4], row[2::4] = row[2::4], row[0::4]
        # The PNG Up filter preserves detail while compressing the flat washes efficiently.
        scanlines.append(2)
        scanlines.extend(bytes((a-b)&255 for a,b in zip(row,previous)))
        previous=row
    return zlib.compress(scanlines,4)


@contextmanager
def capture_frame(path: Path, frame_number: int) -> Iterator[None]:
    """Save one actual GPU render, including the live HUD; no desktop access is required."""
    prepare = _GeometryScene.depth_target
    count = 0

    def draw(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal count
        depth = prepare(renderer, width, height)
        count += 1
        if count != frame_number:
            return depth
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,6,0,0,0))+
                         chunk(b"IDAT",compressed_frame(renderer,width,height,depth))+chunk(b"IEND",b""))
        engine.request_quit()
        return depth

    with patch.object(_GeometryScene, "depth_target", draw):
        yield
