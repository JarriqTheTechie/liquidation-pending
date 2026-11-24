"""Distinct SDL pointer types with the native pointer size and calling convention."""

from ctypes import c_void_p


class Window(c_void_p):
    pass


class Renderer(c_void_p):
    pass


class AudioStream(c_void_p):
    pass


class Gamepad(c_void_p):
    pass


class Device(c_void_p):
    pass


class CommandBuffer(c_void_p):
    pass


class RenderPass(c_void_p):
    pass


class CopyPass(c_void_p):
    pass


class Shader(c_void_p):
    pass


class Pipeline(c_void_p):
    pass


class Texture(c_void_p):
    pass


class Sampler(c_void_p):
    pass


class IOStream(c_void_p):
    pass


class Surface(c_void_p):
    pass


class Buffer(c_void_p):
    pass


class TransferBuffer(c_void_p):
    pass
