"""The subset of the SDL3 C ABI used by the window demo."""

from __future__ import annotations

from collections.abc import Callable
import ctypes as c
from ctypes.util import find_library
from functools import cache
from pathlib import Path
import sys
from typing import TYPE_CHECKING, Protocol, cast

from . import _gpu_types as gpu
from . import _handles as h

if TYPE_CHECKING:
    _GamepadIds = c._Pointer[c.c_uint32]
else:
    _GamepadIds = c.POINTER(c.c_uint32)


INIT_AUDIO = 0x10
INIT_VIDEO = 0x20
INIT_GAMEPAD = 0x2000
WINDOW_INPUT_FOCUS = 0x200
WINDOW_FULLSCREEN = 0x1
WINDOW_RESIZABLE = 0x20
WINDOW_MINIMIZED = 0x40
WINDOW_HIGH_PIXEL_DENSITY = 0x2000
EVENT_QUIT = 0x100
EVENT_WINDOW_MOUSE_LEAVE = 0x20D
EVENT_WINDOW_FOCUS_GAINED = 0x20E
EVENT_WINDOW_FOCUS_LOST = 0x20F
EVENT_WINDOW_CLOSE_REQUESTED = 0x210
EVENT_KEY_DOWN = 0x300
EVENT_KEY_UP = 0x301
EVENT_MOUSE_MOTION = 0x400
EVENT_MOUSE_BUTTON_DOWN = 0x401
EVENT_MOUSE_BUTTON_UP = 0x402
EVENT_GAMEPAD_AXIS_MOTION = 0x650
EVENT_GAMEPAD_BUTTON_DOWN = 0x651
EVENT_GAMEPAD_BUTTON_UP = 0x652
EVENT_GAMEPAD_ADDED = 0x653
EVENT_GAMEPAD_REMOVED = 0x654
EVENT_GAMEPAD_REMAPPED = 0x655


class AudioSpec(c.Structure):
    _fields_ = [("format", c.c_int), ("channels", c.c_int), ("freq", c.c_int)]


class SurfacePixels(c.Structure):
    """Public SDL_Surface fields through the pixel pointer."""

    _fields_ = [("flags", c.c_uint32), ("format", c.c_uint32), ("width", c.c_int),
                ("height", c.c_int), ("pitch", c.c_int), ("pixels", c.c_void_p)]


class RenderVertex(c.Structure):
    """Position, color and UV fields of SDL_Vertex."""

    _fields_ = [(name, c.c_float) for name in ("x", "y", "r", "g", "b", "a", "u", "v")]


class KeyboardEvent(c.Structure):
    _fields_ = [
        ("type", c.c_uint32), ("reserved", c.c_uint32), ("timestamp", c.c_uint64),
        ("window_id", c.c_uint32), ("which", c.c_uint32), ("scancode", c.c_int),
        ("key", c.c_uint32), ("mod", c.c_uint16), ("raw", c.c_uint16),
        ("down", c.c_bool), ("repeat", c.c_bool),
    ]


class MouseMotionEvent(c.Structure):
    _fields_ = [
        ("type", c.c_uint32), ("reserved", c.c_uint32), ("timestamp", c.c_uint64),
        ("window_id", c.c_uint32), ("which", c.c_uint32), ("state", c.c_uint32),
        ("x", c.c_float), ("y", c.c_float), ("xrel", c.c_float), ("yrel", c.c_float),
    ]


class MouseButtonEvent(c.Structure):
    _fields_ = [
        ("type", c.c_uint32), ("reserved", c.c_uint32), ("timestamp", c.c_uint64),
        ("window_id", c.c_uint32), ("which", c.c_uint32), ("button", c.c_uint8),
        ("down", c.c_bool), ("clicks", c.c_uint8), ("padding", c.c_uint8),
        ("x", c.c_float), ("y", c.c_float),
    ]


class GamepadDeviceEvent(c.Structure):
    _fields_ = [("type", c.c_uint32), ("reserved", c.c_uint32),
                ("timestamp", c.c_uint64), ("which", c.c_uint32)]


class GamepadAxisEvent(c.Structure):
    _fields_ = [*GamepadDeviceEvent._fields_, ("axis", c.c_uint8), ("padding", c.c_uint8 * 3),
                ("value", c.c_int16), ("padding4", c.c_uint16)]


class GamepadButtonEvent(c.Structure):
    _fields_ = [*GamepadDeviceEvent._fields_, ("button", c.c_uint8), ("down", c.c_bool),
                ("padding1", c.c_uint8), ("padding2", c.c_uint8)]


class Event(c.Union):
    # SDL_Event is 128 bytes and contains 64-bit fields.
    _fields_ = [("type", c.c_uint32), ("keyboard", KeyboardEvent), ("motion", MouseMotionEvent),
                ("mouse_button", MouseButtonEvent), ("gamepad", GamepadDeviceEvent),
                ("gamepad_button", GamepadButtonEvent), ("gamepad_axis", GamepadAxisEvent),
                ("storage", c.c_uint64 * 16)]


class ColorTargetInfo(c.Structure):
    _fields_ = [
        ("texture", h.Texture),
        ("mip_level", c.c_uint32),
        ("layer_or_depth_plane", c.c_uint32),
        ("clear_color", c.c_float * 4),
        ("load_op", c.c_int),
        ("store_op", c.c_int),
        ("resolve_texture", h.Texture),
        ("resolve_mip_level", c.c_uint32),
        ("resolve_layer", c.c_uint32),
        ("cycle", c.c_bool),
        ("cycle_resolve_texture", c.c_bool),
        ("padding", c.c_uint8 * 2),
    ]


class GPUViewport(c.Structure):
    _fields_ = [(key, c.c_float) for key in ("x", "y", "w", "h", "min_depth", "max_depth")]


class GPURect(c.Structure):
    _fields_ = [(key, c.c_int) for key in ("x", "y", "w", "h")]


class _NamedFunction(Protocol):
    __name__: str


class SDL(Protocol):
    """Python call signatures for the native functions configured in load()."""

    # At runtime CDLL resolves these symbols. ctypes implicitly passes structures
    # and output slots by reference when argtypes declares a pointer.
    SDL_GetError: Callable[[], bytes]
    SDL_SetMainReady: Callable[[], None]
    SDL_SetHint: Callable[[bytes, bytes], bool]
    SDL_Init: Callable[[int], bool]
    SDL_Quit: Callable[[], None]
    SDL_CreateWindow: Callable[[bytes, int, int, int], h.Window]
    SDL_RaiseWindow: Callable[[h.Window], bool]
    SDL_DestroyWindow: Callable[[h.Window], None]
    SDL_IOFromConstMem: Callable[[bytes, int], h.IOStream]
    SDL_LoadPNG_IO: Callable[[h.IOStream, bool], h.Surface]
    SDL_LoadPNG: Callable[[bytes], h.Surface]
    SDL_ConvertSurface: Callable[[h.Surface, int], h.Surface]
    SDL_DestroySurface: Callable[[h.Surface], None]
    SDL_LoadWAV: Callable[[bytes, AudioSpec, c.c_void_p, c.c_uint32], bool]
    SDL_free: Callable[[c.c_void_p], None]
    SDL_ConvertAudioSamples: Callable[[AudioSpec, c.c_void_p, int, AudioSpec, c.c_void_p, c.c_int], bool]
    SDL_OpenAudioDevice: Callable[[int, AudioSpec | None], int]
    SDL_CloseAudioDevice: Callable[[int], None]
    SDL_CreateAudioStream: Callable[[AudioSpec, AudioSpec], h.AudioStream]
    SDL_BindAudioStream: Callable[[int, h.AudioStream], bool]
    SDL_OpenAudioDeviceStream: Callable[[int, AudioSpec, None, None], h.AudioStream]
    SDL_PutAudioStreamData: Callable[[h.AudioStream, c.c_void_p, int], bool]
    SDL_GetAudioStreamQueued: Callable[[h.AudioStream], int]
    SDL_GetAudioStreamAvailable: Callable[[h.AudioStream], int]
    SDL_FlushAudioStream: Callable[[h.AudioStream], bool]
    SDL_SetAudioStreamGain: Callable[[h.AudioStream, float], bool]
    SDL_GetAudioStreamGain: Callable[[h.AudioStream], float]
    SDL_ResumeAudioStreamDevice: Callable[[h.AudioStream], bool]
    SDL_DestroyAudioStream: Callable[[h.AudioStream], None]
    SDL_CreateSurface: Callable[[int, int, int], h.Surface]
    SDL_CreateSoftwareRenderer: Callable[[h.Surface], h.Renderer]
    SDL_SetRenderDrawColor: Callable[[h.Renderer, int, int, int, int], bool]
    SDL_SetRenderDrawBlendMode: Callable[[h.Renderer, int], bool]
    SDL_RenderClear: Callable[[h.Renderer], bool]
    SDL_RenderDebugText: Callable[[h.Renderer, float, float, bytes], bool]
    SDL_RenderGeometry: Callable[[h.Renderer, None, c.Array[RenderVertex], int, None, int], bool]
    SDL_RenderPresent: Callable[[h.Renderer], bool]
    SDL_DestroyRenderer: Callable[[h.Renderer], None]
    SDL_SetWindowSize: Callable[[h.Window, int, int], bool]
    SDL_GetWindowSizeInPixels: Callable[[h.Window, c.c_int, c.c_int], bool]
    SDL_GetWindowSize: Callable[[h.Window, c.c_int, c.c_int], bool]
    SDL_GetWindowFlags: Callable[[h.Window], int]
    SDL_SetWindowRelativeMouseMode: Callable[[h.Window, bool], bool]
    SDL_GetGamepads: Callable[[c.c_int], _GamepadIds]
    SDL_OpenGamepad: Callable[[int], h.Gamepad]
    SDL_CloseGamepad: Callable[[h.Gamepad], None]
    SDL_GetGamepadAxis: Callable[[h.Gamepad, int], int]
    SDL_GetGamepadButton: Callable[[h.Gamepad, int], bool]
    SDL_GetGamepadName: Callable[[h.Gamepad], bytes | None]
    SDL_GetGamepadPath: Callable[[h.Gamepad], bytes | None]
    SDL_GetGamepadSerial: Callable[[h.Gamepad], bytes | None]
    SDL_GetGamepadVendor: Callable[[h.Gamepad], int]
    SDL_GetGamepadProduct: Callable[[h.Gamepad], int]
    SDL_GetGamepadType: Callable[[h.Gamepad], int]
    SDL_GetGamepadButtonLabel: Callable[[h.Gamepad, int], int]
    SDL_PollEvent: Callable[[Event], bool]
    SDL_PumpEvents: Callable[[], None]
    SDL_HasEvent: Callable[[int], bool]
    SDL_WaitEventTimeout: Callable[[Event | None, int], bool]
    SDL_CreateGPUDevice: Callable[[int, bool, bytes | None], h.Device]
    SDL_GetGPUDeviceDriver: Callable[[h.Device], bytes]
    SDL_DestroyGPUDevice: Callable[[h.Device], None]
    SDL_ClaimWindowForGPUDevice: Callable[[h.Device, h.Window], bool]
    SDL_ReleaseWindowFromGPUDevice: Callable[[h.Device, h.Window], None]
    SDL_AcquireGPUCommandBuffer: Callable[[h.Device], h.CommandBuffer]
    SDL_WaitAndAcquireGPUSwapchainTexture: Callable[[h.CommandBuffer, h.Window, h.Texture, c.c_uint32, c.c_uint32], bool]
    SDL_CancelGPUCommandBuffer: Callable[[h.CommandBuffer], bool]
    SDL_BeginGPURenderPass: Callable[[h.CommandBuffer, ColorTargetInfo, int, gpu.DepthStencilTargetInfo | None], h.RenderPass]
    SDL_EndGPURenderPass: Callable[[h.RenderPass], None]
    SDL_SubmitGPUCommandBuffer: Callable[[h.CommandBuffer], bool]
    SDL_GetGPUSwapchainTextureFormat: Callable[[h.Device, h.Window], int]
    SDL_CreateGPUShader: Callable[[h.Device, gpu.ShaderCreateInfo], h.Shader]
    SDL_ReleaseGPUShader: Callable[[h.Device, h.Shader], None]
    SDL_CreateGPUGraphicsPipeline: Callable[[h.Device, gpu.GraphicsPipelineCreateInfo], h.Pipeline]
    SDL_ReleaseGPUGraphicsPipeline: Callable[[h.Device, h.Pipeline], None]
    SDL_CreateGPUTexture: Callable[[h.Device, gpu.TextureCreateInfo], h.Texture]
    SDL_ReleaseGPUTexture: Callable[[h.Device, h.Texture], None]
    SDL_CreateGPUSampler: Callable[[h.Device, gpu.SamplerCreateInfo], h.Sampler]
    SDL_ReleaseGPUSampler: Callable[[h.Device, h.Sampler], None]
    SDL_CreateGPUBuffer: Callable[[h.Device, gpu.BufferCreateInfo], h.Buffer]
    SDL_ReleaseGPUBuffer: Callable[[h.Device, h.Buffer], None]
    SDL_CreateGPUTransferBuffer: Callable[[h.Device, gpu.TransferBufferCreateInfo], h.TransferBuffer]
    SDL_ReleaseGPUTransferBuffer: Callable[[h.Device, h.TransferBuffer], None]
    SDL_MapGPUTransferBuffer: Callable[[h.Device, h.TransferBuffer, bool], int]
    SDL_UnmapGPUTransferBuffer: Callable[[h.Device, h.TransferBuffer], None]
    SDL_BeginGPUCopyPass: Callable[[h.CommandBuffer], h.CopyPass]
    SDL_EndGPUCopyPass: Callable[[h.CopyPass], None]
    SDL_UploadToGPUBuffer: Callable[[h.CopyPass, gpu.TransferBufferLocation, gpu.BufferRegion, bool], None]
    SDL_GenerateMipmapsForGPUTexture: Callable[[h.CommandBuffer, h.Texture], None]
    SDL_UploadToGPUTexture: Callable[[h.CopyPass, gpu.TextureTransferInfo, gpu.TextureRegion, bool], None]
    SDL_CopyGPUTextureToTexture: Callable[[h.CopyPass, gpu.TextureLocation, gpu.TextureLocation, int, int, int, bool], None]
    SDL_BindGPUFragmentSamplers: Callable[[h.RenderPass, int, gpu.TextureSamplerBinding, int], None]
    SDL_BindGPUGraphicsPipeline: Callable[[h.RenderPass, h.Pipeline], None]
    SDL_SetGPUViewport: Callable[[h.RenderPass, GPUViewport], None]
    SDL_SetGPUScissor: Callable[[h.RenderPass, GPURect], None]
    SDL_BindGPUVertexBuffers: Callable[[h.RenderPass, int, gpu.BufferBinding, int], None]
    SDL_BindGPUIndexBuffer: Callable[[h.RenderPass, gpu.BufferBinding, int], None]
    SDL_PushGPUFragmentUniformData: Callable[[h.CommandBuffer, int, c.Array[c.c_float], int], None]
    SDL_PushGPUVertexUniformData: Callable[[h.CommandBuffer, int, c.Array[c.c_float], int], None]
    SDL_DrawGPUIndexedPrimitives: Callable[[h.RenderPass, int, int, int, int, int], None]
    SDL_DrawGPUPrimitives: Callable[[h.RenderPass, int, int, int, int], None]


@cache
def load() -> SDL:
    if sys.platform == "win32":
        library = Path(__file__).resolve().parent / ".native" / "SDL3.dll"
    else:
        discovered = find_library("SDL3")
        if not discovered:
            raise RuntimeError("Install the SDL3 shared library for this platform")
        library = Path(discovered)
    try:
        sdl = c.CDLL(library)
    except OSError as error:
        raise RuntimeError(f"Could not load {library}. See the README setup instructions. {error}") from error

    def check[T](result: T, function: _NamedFunction, arguments: tuple[object, ...]) -> T:
        if not result:
            message = sdl.SDL_GetError().decode("utf-8", errors="replace")
            raise RuntimeError(f"{function.__name__} failed: {message}")
        return result

    def bind(name: str, result: type | None, *arguments: type, checked: bool = False) -> None:
        function = getattr(sdl, name)
        function.restype = result
        function.argtypes = arguments
        if checked:
            function.errcheck = check

    bind("SDL_GetError", c.c_char_p)
    bind("SDL_SetMainReady", None)
    bind("SDL_SetHint", c.c_bool, c.c_char_p, c.c_char_p)
    bind("SDL_Init", c.c_bool, c.c_uint32, checked=True)
    bind("SDL_Quit", None)
    bind("SDL_CreateWindow", h.Window, c.c_char_p, c.c_int, c.c_int, c.c_uint64, checked=True)
    bind("SDL_RaiseWindow", c.c_bool, h.Window)
    bind("SDL_DestroyWindow", None, h.Window)
    bind("SDL_IOFromConstMem", h.IOStream, c.c_char_p, c.c_size_t, checked=True)
    bind("SDL_LoadPNG_IO", h.Surface, h.IOStream, c.c_bool, checked=True)
    bind("SDL_LoadPNG", h.Surface, c.c_char_p, checked=True)
    bind("SDL_ConvertSurface", h.Surface, h.Surface, c.c_uint32, checked=True)
    bind("SDL_DestroySurface", None, h.Surface)
    bind("SDL_LoadWAV", c.c_bool, c.c_char_p, c.POINTER(AudioSpec), c.POINTER(c.c_void_p), c.POINTER(c.c_uint32), checked=True)
    bind("SDL_free", None, c.c_void_p)
    bind("SDL_ConvertAudioSamples", c.c_bool, c.POINTER(AudioSpec), c.c_void_p, c.c_int, c.POINTER(AudioSpec),
         c.POINTER(c.c_void_p), c.POINTER(c.c_int), checked=True)
    bind("SDL_OpenAudioDevice", c.c_uint32, c.c_uint32, c.POINTER(AudioSpec), checked=True)
    bind("SDL_CloseAudioDevice", None, c.c_uint32)
    bind("SDL_CreateAudioStream", h.AudioStream, c.POINTER(AudioSpec), c.POINTER(AudioSpec), checked=True)
    bind("SDL_BindAudioStream", c.c_bool, c.c_uint32, h.AudioStream, checked=True)
    bind("SDL_OpenAudioDeviceStream", h.AudioStream, c.c_uint32, c.POINTER(AudioSpec), c.c_void_p, c.c_void_p, checked=True)
    bind("SDL_PutAudioStreamData", c.c_bool, h.AudioStream, c.c_void_p, c.c_int, checked=True)
    bind("SDL_GetAudioStreamQueued", c.c_int, h.AudioStream)
    bind("SDL_GetAudioStreamAvailable", c.c_int, h.AudioStream)
    bind("SDL_FlushAudioStream", c.c_bool, h.AudioStream, checked=True)
    bind("SDL_SetAudioStreamGain", c.c_bool, h.AudioStream, c.c_float, checked=True)
    bind("SDL_GetAudioStreamGain", c.c_float, h.AudioStream)
    bind("SDL_ResumeAudioStreamDevice", c.c_bool, h.AudioStream, checked=True)
    bind("SDL_DestroyAudioStream", None, h.AudioStream)
    bind("SDL_CreateSurface", h.Surface, c.c_int, c.c_int, c.c_uint32, checked=True)
    bind("SDL_CreateSoftwareRenderer", h.Renderer, h.Surface, checked=True)
    bind("SDL_SetRenderDrawColor", c.c_bool, h.Renderer, *([c.c_uint8] * 4), checked=True)
    bind("SDL_SetRenderDrawBlendMode", c.c_bool, h.Renderer, c.c_uint32, checked=True)
    bind("SDL_RenderClear", c.c_bool, h.Renderer, checked=True)
    bind("SDL_RenderDebugText", c.c_bool, h.Renderer, c.c_float, c.c_float, c.c_char_p, checked=True)
    bind("SDL_RenderGeometry", c.c_bool, h.Renderer, c.c_void_p, c.POINTER(RenderVertex), c.c_int,
         c.POINTER(c.c_int), c.c_int, checked=True)
    bind("SDL_RenderPresent", c.c_bool, h.Renderer, checked=True)
    bind("SDL_DestroyRenderer", None, h.Renderer)
    bind("SDL_SetWindowSize", c.c_bool, h.Window, c.c_int, c.c_int, checked=True)
    bind("SDL_GetWindowSizeInPixels", c.c_bool, h.Window, c.POINTER(c.c_int), c.POINTER(c.c_int), checked=True)
    bind("SDL_GetWindowSize", c.c_bool, h.Window, c.POINTER(c.c_int), c.POINTER(c.c_int), checked=True)
    bind("SDL_GetWindowFlags", c.c_uint64, h.Window)
    bind("SDL_SetWindowRelativeMouseMode", c.c_bool, h.Window, c.c_bool, checked=True)
    bind("SDL_GetGamepads", _GamepadIds, c.POINTER(c.c_int))
    bind("SDL_OpenGamepad", h.Gamepad, c.c_uint32)
    bind("SDL_CloseGamepad", None, h.Gamepad)
    bind("SDL_GetGamepadAxis", c.c_int16, h.Gamepad, c.c_int)
    bind("SDL_GetGamepadButton", c.c_bool, h.Gamepad, c.c_int)
    bind("SDL_GetGamepadName", c.c_char_p, h.Gamepad)
    bind("SDL_GetGamepadPath", c.c_char_p, h.Gamepad)
    bind("SDL_GetGamepadSerial", c.c_char_p, h.Gamepad)
    bind("SDL_GetGamepadVendor", c.c_uint16, h.Gamepad)
    bind("SDL_GetGamepadProduct", c.c_uint16, h.Gamepad)
    bind("SDL_GetGamepadType", c.c_int, h.Gamepad)
    bind("SDL_GetGamepadButtonLabel", c.c_int, h.Gamepad, c.c_int)
    bind("SDL_PollEvent", c.c_bool, c.POINTER(Event))
    bind("SDL_PumpEvents", None)
    bind("SDL_HasEvent", c.c_bool, c.c_uint32)
    bind("SDL_WaitEventTimeout", c.c_bool, c.POINTER(Event), c.c_int32)
    bind("SDL_CreateGPUDevice", h.Device, c.c_uint32, c.c_bool, c.c_char_p, checked=True)
    bind("SDL_GetGPUDeviceDriver", c.c_char_p, h.Device, checked=True)
    bind("SDL_DestroyGPUDevice", None, h.Device)
    bind("SDL_ClaimWindowForGPUDevice", c.c_bool, h.Device, h.Window, checked=True)
    bind("SDL_ReleaseWindowFromGPUDevice", None, h.Device, h.Window)
    bind("SDL_AcquireGPUCommandBuffer", h.CommandBuffer, h.Device, checked=True)
    bind("SDL_WaitAndAcquireGPUSwapchainTexture", c.c_bool, h.CommandBuffer, h.Window,
         c.POINTER(h.Texture), c.POINTER(c.c_uint32), c.POINTER(c.c_uint32), checked=True)
    bind("SDL_CancelGPUCommandBuffer", c.c_bool, h.CommandBuffer)
    bind("SDL_BeginGPURenderPass", h.RenderPass, h.CommandBuffer, c.POINTER(ColorTargetInfo),
         c.c_uint32, c.POINTER(gpu.DepthStencilTargetInfo), checked=True)
    bind("SDL_EndGPURenderPass", None, h.RenderPass)
    bind("SDL_SubmitGPUCommandBuffer", c.c_bool, h.CommandBuffer, checked=True)
    bind("SDL_GetGPUSwapchainTextureFormat", c.c_int, h.Device, h.Window)
    bind("SDL_CreateGPUShader", h.Shader, h.Device, c.POINTER(gpu.ShaderCreateInfo), checked=True)
    bind("SDL_ReleaseGPUShader", None, h.Device, h.Shader)
    bind("SDL_CreateGPUGraphicsPipeline", h.Pipeline, h.Device, c.POINTER(gpu.GraphicsPipelineCreateInfo), checked=True)
    bind("SDL_ReleaseGPUGraphicsPipeline", None, h.Device, h.Pipeline)
    bind("SDL_CreateGPUTexture", h.Texture, h.Device, c.POINTER(gpu.TextureCreateInfo), checked=True)
    bind("SDL_ReleaseGPUTexture", None, h.Device, h.Texture)
    bind("SDL_CreateGPUSampler", h.Sampler, h.Device, c.POINTER(gpu.SamplerCreateInfo), checked=True)
    bind("SDL_ReleaseGPUSampler", None, h.Device, h.Sampler)
    bind("SDL_CreateGPUBuffer", h.Buffer, h.Device, c.POINTER(gpu.BufferCreateInfo), checked=True)
    bind("SDL_ReleaseGPUBuffer", None, h.Device, h.Buffer)
    bind("SDL_CreateGPUTransferBuffer", h.TransferBuffer, h.Device, c.POINTER(gpu.TransferBufferCreateInfo), checked=True)
    bind("SDL_ReleaseGPUTransferBuffer", None, h.Device, h.TransferBuffer)
    bind("SDL_MapGPUTransferBuffer", c.c_void_p, h.Device, h.TransferBuffer, c.c_bool, checked=True)
    bind("SDL_UnmapGPUTransferBuffer", None, h.Device, h.TransferBuffer)
    bind("SDL_BeginGPUCopyPass", h.CopyPass, h.CommandBuffer, checked=True)
    bind("SDL_EndGPUCopyPass", None, h.CopyPass)
    bind("SDL_UploadToGPUBuffer", None, h.CopyPass, c.POINTER(gpu.TransferBufferLocation),
         c.POINTER(gpu.BufferRegion), c.c_bool)
    bind("SDL_BindGPUGraphicsPipeline", None, h.RenderPass, h.Pipeline)
    bind("SDL_SetGPUViewport", None, h.RenderPass, c.POINTER(GPUViewport))
    bind("SDL_SetGPUScissor", None, h.RenderPass, c.POINTER(GPURect))
    bind("SDL_GenerateMipmapsForGPUTexture", None, h.CommandBuffer, h.Texture)
    bind("SDL_UploadToGPUTexture", None, h.CopyPass, c.POINTER(gpu.TextureTransferInfo), c.POINTER(gpu.TextureRegion), c.c_bool)
    bind("SDL_CopyGPUTextureToTexture", None, h.CopyPass, c.POINTER(gpu.TextureLocation), c.POINTER(gpu.TextureLocation),
         c.c_uint32, c.c_uint32, c.c_uint32, c.c_bool)
    bind("SDL_BindGPUFragmentSamplers", None, h.RenderPass, c.c_uint32, c.POINTER(gpu.TextureSamplerBinding), c.c_uint32)
    bind("SDL_BindGPUVertexBuffers", None, h.RenderPass, c.c_uint32, c.POINTER(gpu.BufferBinding), c.c_uint32)
    bind("SDL_BindGPUIndexBuffer", None, h.RenderPass, c.POINTER(gpu.BufferBinding), c.c_int)
    bind("SDL_PushGPUFragmentUniformData", None, h.CommandBuffer, c.c_uint32, c.c_void_p, c.c_uint32)
    bind("SDL_PushGPUVertexUniformData", None, h.CommandBuffer, c.c_uint32, c.c_void_p, c.c_uint32)
    bind("SDL_DrawGPUIndexedPrimitives", None, h.RenderPass, c.c_uint32, c.c_uint32, c.c_uint32, c.c_int32, c.c_uint32)
    bind("SDL_DrawGPUPrimitives", None, h.RenderPass, c.c_uint32, c.c_uint32, c.c_uint32, c.c_uint32)
    return cast(SDL, sdl)
