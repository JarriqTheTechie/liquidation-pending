"""Smoke-test the same SDL window, input event and textured scene on a named GPU backend."""

from argparse import ArgumentParser
from collections.abc import Sequence
import ctypes as c
import os
from typing import cast
from unittest.mock import patch

import engine
from engine import _handles as h, sdl
from engine.input import Controls, Key
from tests.verify_models import replay


def verify(driver: str) -> None:
    controls = Controls()
    api = sdl.load()
    native = cast(c.CDLL, api)
    push = native.SDL_PushEvent
    push.argtypes, push.restype = [c.POINTER(sdl.Event)], c.c_bool
    properties = native.SDL_GetGPUDeviceProperties
    properties.argtypes, properties.restype = [h.Device], c.c_uint32
    string = native.SDL_GetStringProperty
    string.argtypes, string.restype = [c.c_uint32, c.c_char_p, c.c_char_p], c.c_char_p
    open_device = api.SDL_CreateGPUDevice
    presses: list[bool] = []

    def device(formats: int, debug: bool, name: bytes | None) -> h.Device:
        gpu = open_device(formats, debug, name)
        assert api.SDL_GetGPUDeviceDriver(gpu).decode() == driver
        gpu_name = string(properties(gpu), b"SDL.gpu.device.name", b"unknown")
        print(f"{driver} device: {gpu_name.decode(errors='replace')}", flush=True)
        return gpu

    def tick(seconds: float) -> None:
        presses.append(controls.pressed(Key.SPACE))
        if len(presses) == 1:
            focus = sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_GAINED)
            assert push(c.byref(focus))
            event = sdl.Event(type=sdl.EVENT_KEY_DOWN)
            event.keyboard.scancode = Key.SPACE
            event.keyboard.down = True
            assert push(c.byref(event))
        else:
            engine.request_quit()

    with patch.dict(os.environ, SDL_GPU_DRIVER=driver):
        with patch.object(api, "SDL_CreateGPUDevice", device):
            engine.run("Platform input smoke", controls=controls, on_update=tick)
        assert presses == [False, True], presses
        assert replay(driver) == replay(None)
    print(f"{driver} passed the window, SDL keyboard event and textured model/collision replay.")


def main(argv: Sequence[str] | None = None) -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--driver", required=True, choices=("direct3d12", "vulkan", "metal"))
    verify(parser.parse_args(argv).driver)


if __name__ == "__main__":
    main()
