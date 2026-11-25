"""Present to a full-size SDL GPU color target without opening a desktop review window."""

import ctypes as c
from contextlib import contextmanager
from unittest.mock import patch

from engine import _gpu_types as t
from engine import _handles as handles
from engine import sdl


@contextmanager
def hidden_framebuffer(size):
    color = None
    wait = None

    def submit(api, device, window, scene, *, before_draw=None, viewport=None):
        nonlocal color, wait
        w, h = size
        if color is None:
            fmt = api.SDL_GetGPUSwapchainTextureFormat(device, window)
            color = api.SDL_CreateGPUTexture(
                device,
                t.TextureCreateInfo(
                    format=fmt,
                    usage=2,
                    width=w,
                    height=h,
                    layer_count_or_depth=1,
                    num_levels=1,
                ),
            )
            scene._resources.callback(api.SDL_ReleaseGPUTexture, device, color)
            wait = api.SDL_WaitForGPUIdle
            wait.argtypes = [handles.Device]
            wait.restype = c.c_bool
        if viewport:
            viewport(w, h)
        if before_draw:
            before_draw()
        depth = scene.depth_target(w, h)
        command = api.SDL_AcquireGPUCommandBuffer(device)
        target = sdl.ColorTargetInfo(
            texture=color, clear_color=(0.08, 0.32, 0.36, 1), load_op=1, store_op=0
        )
        try:
            render = api.SDL_BeginGPURenderPass(command, target, 1, depth)
            try:
                scene.draw(command, render, w / h)
            finally:
                api.SDL_EndGPURenderPass(render)
        finally:
            api.SDL_SubmitGPUCommandBuffer(command)
        assert wait(device)
        return True

    # A hidden SDL window still supplies the GPU device's native format. Every
    # stage (animation, shadows, lit world, depth, resolve and HUD) then executes
    # once per frame; screenshot copying is only added for explicit captures.
    with (
        patch("engine.sdl.WINDOW_RESIZABLE", 8),
        patch("engine.gpu.draw_frame", submit),
    ):
        yield
