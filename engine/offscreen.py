"""Read back the current engine scene without relying on desktop capture or window focus."""
from contextlib import ExitStack
import ctypes as c
from typing import cast

from engine import _gpu_types as t, _handles as h, sdl
from engine.scene import _GeometryScene


def pixels(renderer: _GeometryScene, width: int, height: int, depth: t.DepthStencilTargetInfo,
           background: tuple[float, float, float, float] = (1, 1, 1, 1)) -> tuple[bytes, int]:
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
            renderer.prepare_camera(command, width, height, depth, background)
            colors = sdl.ColorTargetInfo(texture=image, clear_color=background, load_op=1, store_op=0)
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
        if not wait(device):
            raise RuntimeError("Waiting for GPU readback failed")
        address = api.SDL_MapGPUTransferBuffer(device, target, False)
        try:
            image_data = c.string_at(address, size)
        finally:
            api.SDL_UnmapGPUTransferBuffer(device, target)
    return image_data, stride
