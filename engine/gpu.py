"""Clear and present a frame using SDL's cross-platform 3D GPU API."""

import ctypes as c
from collections.abc import Callable
from typing import Protocol

from . import _handles as h
from ._gpu_types import DepthStencilTargetInfo
from .sdl import ColorTargetInfo, SDL


SHADER_FORMAT_SPIRV = 1 << 1
SHADER_FORMAT_DXIL = 1 << 3
SHADER_FORMAT_MSL = 1 << 4
LOAD_OP_CLEAR = 1
STORE_OP_STORE = 0


class Scene(Protocol):
    def depth_target(self, width: int, height: int) -> DepthStencilTargetInfo: ...
    def draw(self, command: h.CommandBuffer, render_pass: h.RenderPass, aspect: float) -> None: ...


def draw_frame(sdl: SDL, device: h.Device, window: h.Window, scene: Scene | None = None, *,
               before_draw: Callable[[], None] | None = None,
               viewport: Callable[[int, int], None] | None = None) -> bool:
    """Return whether there was a drawable frame on which input could be observed."""
    texture = h.Texture()
    width = c.c_uint32()
    height = c.c_uint32()
    command = sdl.SDL_AcquireGPUCommandBuffer(device)
    try:
        sdl.SDL_WaitAndAcquireGPUSwapchainTexture(
            command, window, texture, width, height
        )
    except RuntimeError:
        sdl.SDL_CancelGPUCommandBuffer(command)
        raise

    # The swapchain can temporarily have no drawable image during a resize.
    try:
        if texture:
            if viewport is not None:
                viewport(width.value, height.value)
            if before_draw is not None:
                before_draw()
            target = ColorTargetInfo(
                texture=texture,
                clear_color=(0.08, 0.32, 0.36, 1.0),
                load_op=LOAD_OP_CLEAR,
                store_op=STORE_OP_STORE,
            )
            depth = scene.depth_target(width.value, height.value) if scene else None
            prepare = getattr(scene, "prepare_camera", None)
            if prepare:
                prepare(command, width.value, height.value, depth, (.08, .32, .36, 1.))
            render_pass = sdl.SDL_BeginGPURenderPass(command, target, 1, depth)
            try:
                if scene:
                    scene.draw(command, render_pass, width.value / height.value)
            finally:
                sdl.SDL_EndGPURenderPass(render_pass)
    finally:
        # After acquiring an image SDL requires submission, even for an empty frame.
        sdl.SDL_SubmitGPUCommandBuffer(command)
    return bool(texture)
