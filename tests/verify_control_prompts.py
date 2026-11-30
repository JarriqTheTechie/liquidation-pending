"""Exercise real SDL virtual pads and sample the resulting Direct3D 12 prompts."""

from collections.abc import Sequence
from argparse import ArgumentParser
import ctypes as c
from math import ceil, floor
from pathlib import Path
from struct import pack
from typing import cast
from unittest.mock import patch
from zlib import compress, crc32

import engine
from engine import _gpu_types as gpu, _handles as handles, sdl
from engine.control_prompts import ControlPrompt, PromptRow, gamepad_button_label
from engine.geometry import Color
from engine.input import Controls, GamepadButton, GamepadFamily, InputDevice, Key
from engine.scene import _GeometryScene
from tests.gpu_readback import pixels


class VirtualJoystickDesc(c.Structure):
    _fields_ = [
        ("version", c.c_uint32), ("type", c.c_uint16), ("padding", c.c_uint16),
        ("vendor_id", c.c_uint16), ("product_id", c.c_uint16), ("naxes", c.c_uint16),
        ("nbuttons", c.c_uint16), ("nballs", c.c_uint16), ("nhats", c.c_uint16),
        ("ntouchpads", c.c_uint16), ("nsensors", c.c_uint16), ("padding2", c.c_uint16 * 2),
        ("button_mask", c.c_uint32), ("axis_mask", c.c_uint32), ("name", c.c_char_p),
        ("touchpads", c.c_void_p), ("sensors", c.c_void_p), ("userdata", c.c_void_p),
        ("update", c.c_void_p), ("set_player_index", c.c_void_p), ("rumble", c.c_void_p),
        ("rumble_triggers", c.c_void_p), ("set_led", c.c_void_p), ("send_effect", c.c_void_p),
        ("set_sensors_enabled", c.c_void_p), ("cleanup", c.c_void_p),
    ]


class VirtualPad:
    def __init__(self, native: c.CDLL, style: bytes, vendor: int, product: int) -> None:
        self.native = native
        native.SDL_AttachVirtualJoystick.argtypes = [c.POINTER(VirtualJoystickDesc)]
        native.SDL_AttachVirtualJoystick.restype = c.c_uint32
        native.SDL_DetachVirtualJoystick.argtypes = [c.c_uint32]
        native.SDL_DetachVirtualJoystick.restype = c.c_bool
        native.SDL_OpenJoystick.argtypes = [c.c_uint32]
        native.SDL_OpenJoystick.restype = c.c_void_p
        native.SDL_CloseJoystick.argtypes = [c.c_void_p]
        native.SDL_CloseJoystick.restype = None
        native.SDL_SetGamepadMapping.argtypes = [c.c_uint32, c.c_char_p]
        native.SDL_SetGamepadMapping.restype = c.c_bool
        native.SDL_SetJoystickVirtualButton.argtypes = [c.c_void_p, c.c_int, c.c_bool]
        native.SDL_SetJoystickVirtualButton.restype = c.c_bool

        # Set a real SDL mapping so native family detection and position labels run normally.
        desc = VirtualJoystickDesc(version=c.sizeof(VirtualJoystickDesc), type=1, vendor_id=vendor,
                                   product_id=product, naxes=4, nbuttons=4, button_mask=15,
                                   axis_mask=15, name=b"Prompt QA " + style)
        self.identity = native.SDL_AttachVirtualJoystick(c.byref(desc))
        assert self.identity, native.SDL_GetError()
        mapping = (b"00000000000000000000000000000000,Prompt QA,a:b0,b:b1,x:b2,y:b3,"
                   b"leftx:a0,lefty:a1,rightx:a2,righty:a3,type:" + style + b",")
        assert native.SDL_SetGamepadMapping(self.identity, mapping), native.SDL_GetError()
        self.joystick = native.SDL_OpenJoystick(self.identity)
        assert self.joystick, native.SDL_GetError()

    def set_button(self, index: int, pressed: bool = True) -> None:
        assert self.native.SDL_SetJoystickVirtualButton(self.joystick, index, pressed), self.native.SDL_GetError()

    def close(self) -> None:
        self.native.SDL_CloseJoystick(self.joystick)
        assert self.native.SDL_DetachVirtualJoystick(self.identity), self.native.SDL_GetError()


FACES = (GamepadButton.SOUTH, GamepadButton.EAST, GamepadButton.WEST, GamepadButton.NORTH)
EXPECTED_XBOX_RGB = ((122, 219, 106), (255, 111, 123), (94, 183, 255), (255, 211, 97))
PALETTE_TINTS = (Color(1, .65, .25), Color(.36, .53, .78))
KEYS = (Key.J, Key.K, Key.L, Key.I)
PROMPTS = tuple(ControlPrompt("Use", key, pad) for key, pad in zip(KEYS, FACES, strict=True))

type RGB = tuple[int, int, int]


def _samples(data: bytes, stride: int, rect: tuple[float, float, float, float], blue_first: bool) -> set[RGB]:
    x, y, w, h = rect
    result: set[RGB] = set()
    for row in range(ceil(y), floor(y + h)):
        for column in range(ceil(x), floor(x + w)):
            index = 4 * (row * stride + column)
            r, g, b = data[index:index+3]
            result.add((b, g, r) if blue_first else (r, g, b))
    return result


def _contains(colors: set[RGB], expected: Sequence[int], *, tolerance: int = 4) -> bool:
    return any(all(abs(got - want) <= tolerance for got, want in zip(color, expected, strict=True)) for color in colors)


def _save_png(path: Path, data: bytes, width: int, height: int, stride: int, blue_first: bool) -> None:
    def chunk(name: bytes, value: bytes) -> bytes:
        return pack(">I", len(value)) + name + value + pack(">I", crc32(name + value))

    rows = []
    for y in range(height):
        rgba = data[y*stride*4:(y*stride+width)*4]
        if blue_first:
            converted = bytearray(rgba)
            converted[0::4], converted[2::4] = rgba[2::4], rgba[0::4]
            rgba = bytes(converted)
        rows.append(b"\x00" + rgba)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", pack(">2I5B", width, height, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", compress(b"".join(rows))) + chunk(b"IEND", b""))


def verify(capture: Path | None = None) -> None:
    api = sdl.load()
    native = cast(c.CDLL, api)
    native.SDL_PushEvent.argtypes = [c.POINTER(sdl.Event)]
    native.SDL_PushEvent.restype = c.c_bool
    native.SDL_GetWindowID.argtypes = [handles.Window]
    native.SDL_GetWindowID.restype = c.c_uint32
    native.SDL_SetHint.argtypes = [c.c_char_p, c.c_char_p]
    native.SDL_SetHint.restype = c.c_bool
    # Isolate the probe from other Windows pads and let SDL produce virtual events even if another QA window gets focus.
    for hint in (b"SDL_XINPUT_ENABLED", b"SDL_JOYSTICK_WGI", b"SDL_JOYSTICK_RAWINPUT", b"SDL_JOYSTICK_HIDAPI"):
        assert native.SDL_SetHint(hint, b"0")
    assert native.SDL_SetHint(b"SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", b"1")
    controls = Controls()
    scene = engine.Scene(camera2d=engine.Camera2D())
    scene.add(engine.FilledRect(layout=engine.ScreenLayout(width=640, height=240, tint=Color(.12, .12, .12),
                                                          reference_height=240)))
    calibration = engine.FilledRect(layout=engine.ScreenLayout(inset_x=12, inset_y=210, width=9, height=9,
                                                              tint=Color(1, 0, 0), reference_height=240))
    scene.add(calibration)
    rows = [[PromptRow(scene, engine.ScreenLayout(inset_x=18 + 154*index, inset_y=30 + 84*row,
             height=36, reference_height=240, tint=tint)) for index in range(4)]
            for row, tint in enumerate(PALETTE_TINTS)]
    create_window, create_device = api.SDL_CreateWindow, api.SDL_CreateGPUDevice
    depth_target = _GeometryScene.depth_target
    startup: VirtualPad | None = None
    nintendo: VirtualPad | None = None
    window = handles.Window()
    phase, pending = "startup Xbox", 0
    nintendo_input_sent = False

    def open_window(title: bytes, width: int, height: int, options: int) -> handles.Window:
        nonlocal window, startup
        window = create_window(title, width, height, options)
        api.SDL_RaiseWindow(window)
        startup = VirtualPad(native, b"xboxone", 0x045E, 0x02DD)
        return window

    def gpu_device(formats: int, debug: bool, _driver: bytes | None) -> handles.Device:
        # The engine has already enumerated startup devices. Its event loop has yet to poll.
        assert startup is not None and startup.identity in controls.gamepads, "Startup pad required a hotplug event"
        assert controls.gamepads[startup.identity].family is GamepadFamily.XBOX
        return create_device(formats, debug, b"direct3d12")

    def on_frame(_: float) -> None:
        for row, tint in zip(rows, PALETTE_TINTS, strict=True):
            for element, prompt in zip(row, PROMPTS, strict=True):
                element.label.layout.tint = Color(1, 1, 1) if phase == "hotplug Nintendo" else tint
                element.show(controls, [prompt])

    def push_key(key: Key) -> None:
        event = sdl.Event(type=sdl.EVENT_KEY_DOWN)
        event.keyboard.window_id = native.SDL_GetWindowID(window)
        event.keyboard.scancode = key.value
        event.keyboard.down = True
        assert native.SDL_PushEvent(c.byref(event)), native.SDL_GetError()

    def keep_focus() -> None:
        if not controls.focused:
            event = sdl.Event(type=sdl.EVENT_WINDOW_FOCUS_GAINED)
            assert native.SDL_PushEvent(c.byref(event)), native.SDL_GetError()

    def read(renderer: _GeometryScene, width: int, height: int) -> gpu.DepthStencilTargetInfo:
        nonlocal phase, pending, nintendo, nintendo_input_sent
        depth = depth_target(renderer, width, height)
        pending += 1
        assert pending <= 100, f"No input transition to {phase}: {controls.prompt_device}, {tuple(controls.gamepads)}, focused={controls.focused}"
        keep_focus()
        assert startup is not None
        target = nintendo if phase == "hotplug Nintendo" else startup
        want_keyboard = phase == "keyboard with Xbox connected"
        if phase == "Xbox detach":
            if startup.identity in controls.gamepads:
                return depth
            if not controls.gamepads:
                assert controls.prompt_device is InputDevice.KEYBOARD
                assert rows[0][0].label.text == "[J] Use"
        elif want_keyboard:
            if controls.prompt_device is not InputDevice.KEYBOARD:
                return depth
            assert rows[0][0].label.text == "[J] Use"
            assert rows[0][0].label.font is None
        else:
            pad = controls.prompt_gamepad
            if target is None or pad is not controls.gamepads.get(target.identity) or pad is None:
                if phase == "startup Xbox" and pending == 1:
                    # Let the virtual pad claim prompts when another physical pad is present.
                    startup.set_button(0)
                if nintendo is not None and nintendo.identity in controls.gamepads and not nintendo_input_sent:
                    nintendo.set_button(0)
                    nintendo_input_sent = True
                return depth
            switch = phase == "hotplug Nintendo"
            assert pad.family is (GamepadFamily.NINTENDO if switch else GamepadFamily.XBOX)
            labels = tuple(gamepad_button_label(face, pad) for face in FACES)
            assert labels == (("B", "A", "Y", "X") if switch else ("A", "B", "X", "Y")), labels

            data, stride = pixels(renderer, width, height, depth)
            reference = _samples(data, stride, calibration.layout.rectangle(width, height, (1, 1)), False)
            assert (255, 0, 0) in reference or (0, 0, 255) in reference, reference
            blue_first = (0, 0, 255) in reference
            for row, tint in zip(rows, PALETTE_TINTS, strict=True):
                for element, expected in zip(row, EXPECTED_XBOX_RGB, strict=True):
                    font = element.label.font
                    assert font is not None
                    glyph, caption = element.label.text[0], element.label.text[1:]
                    assert ord(glyph) >= 0xE000
                    x, y, w, h = element.label.rectangle(width, height)
                    advance = font.advance(glyph)
                    glyph_w = w * advance / (advance + sum(font.advance(ch) for ch in caption))
                    glyph_pixels = _samples(data, stride, (x, y, glyph_w, h), blue_first)
                    if switch:
                        assert _contains(glyph_pixels, (239, 243, 247)), "Missing neutral Nintendo marking"
                        assert all(max(rgb)-min(rgb) <= 16 for rgb in glyph_pixels), glyph_pixels
                    else:
                        assert _contains(glyph_pixels, expected), (expected, glyph_pixels)
                        caption_pixels = _samples(data, stride, (x+glyph_w, y, w-glyph_w, h), blue_first)
                        assert _contains(caption_pixels, [round(value*255) for value in tint]), caption_pixels
            if capture is not None and phase == "startup Xbox":
                _save_png(capture, data, width, ceil(height * 170 / 240), stride, blue_first)
        pending = 0

        if phase == "startup Xbox":
            push_key(Key.J)
            phase = "keyboard with Xbox connected"
        elif phase == "keyboard with Xbox connected":
            startup.set_button(1)
            phase = "Xbox button from SDL"
        elif phase == "Xbox button from SDL":
            startup.close()
            phase = "Xbox detach"
        elif phase == "Xbox detach":
            nintendo = VirtualPad(native, b"switchpro", 0x057E, 0x2009)
            phase = "hotplug Nintendo"
        else:
            assert nintendo is not None
            nintendo.close()
            phase = "complete"
            engine.request_quit()
        return depth

    with patch.object(api, "SDL_CreateWindow", side_effect=open_window), \
         patch.object(api, "SDL_CreateGPUDevice", side_effect=gpu_device), \
         patch.object(_GeometryScene, "depth_target", read):
        engine.run("Controller prompt verification", scene=scene, controls=controls, on_frame=on_frame,
                   window_size=(640, 240))
    assert phase == "complete", phase
    print("SDL virtual Xbox/Nintendo and Direct3D 12 prompt readback passed.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="Write an optional PNG of the native Xbox prompt probe.")
    verify(parser.parse_args().capture)
