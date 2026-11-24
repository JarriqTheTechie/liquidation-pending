"""Check that the Python SDL interface and the configured native handle types agree."""

import ctypes as c
import unittest
from typing import get_args, get_type_hints

from engine import _handles, sdl


class SDLSignatureTests(unittest.TestCase):
    def test_handle_types_match_the_loaded_library(self) -> None:
        api = sdl.load()
        handles = {value for value in vars(_handles).values()
                   if isinstance(value, type) and value.__module__ == _handles.__name__}
        for name, signature in get_type_hints(sdl.SDL).items():
            with self.subTest(function=name):
                function = getattr(api, name)
                inputs, result = get_args(signature)
                self.assertEqual(len(inputs), len(function.argtypes))
                for python_type, native_type in zip(inputs, function.argtypes):
                    # The swapchain acquisition writes a texture handle to an output slot.
                    if issubclass(native_type, c._Pointer):
                        native_type = native_type._type_
                    if python_type in handles or native_type in handles:
                        self.assertIs(python_type, native_type)
                if result in handles or function.restype in handles:
                    self.assertIs(result, function.restype)

    def test_device_cannot_be_passed_as_window(self) -> None:
        api = sdl.load()
        with self.assertRaises(c.ArgumentError):
            # Exercise the runtime check as an untyped Python caller would.
            getattr(api, "SDL_GetWindowFlags")(_handles.Device())
