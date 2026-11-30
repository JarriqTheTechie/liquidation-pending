"""Load the original SVG controller drawings into logical atlas cells."""

from contextlib import ExitStack
import ctypes as c
from functools import cache
from pathlib import Path
from struct import iter_unpack
import sys

from . import sdl
from .assets import TextureData
from .mesh_builder import AtlasRegion
from .vector import parse_svg


LINE_HEIGHT = 12
SCALE = 3
_ATLAS_COLUMNS = 8
_CELL_WIDTH = 18
_CELL_HEIGHT = 14
_ART = Path(__file__).resolve().parent / "control_art" / "default.svg"

XBOX_FACE_COLORS = {
    "A": (122, 219, 106), "B": (255, 111, 123), "X": (94, 183, 255), "Y": (255, 211, 97),
}
DIRECTIONS = ("Down", "Right", "Left", "Up")

_SLOTS = (
    *((name, 12) for name in ("A", "B", "X", "Y", "Xbox A", "Xbox B", "Xbox X", "Xbox Y")),
    *((name, 12) for name in ("Cross", "Circle", "Square", "Triangle")),
    *((f"Face {direction}", 12) for direction in DIRECTIONS),
    *((direction, 13) for direction in DIRECTIONS),
    *((name, 14) for name in ("LB", "RB", "L1", "R1")),
    ("L", 12), ("R", 12),
    *((name, 14) for name in ("LT", "RT", "L2", "R2", "ZL", "ZR")),
    *((name, 12) for name in ("Menu", "View", "+", "-", "Left stick", "Right stick")),
    ("Left stick click", 16), ("Right stick click", 16),
    *((f"{side} stick {direction.lower()}", 16) for side in ("Left", "Right") for direction in DIRECTIONS),
)
GLYPHS = {name: AtlasRegion(index % _ATLAS_COLUMNS * _CELL_WIDTH + 1,
                            index // _ATLAS_COLUMNS * _CELL_HEIGHT + 1, width, LINE_HEIGHT)
          for index, (name, width) in enumerate(_SLOTS)}


@cache
def glyph_sheet() -> TextureData:
    """Tessellate and rasterize the shared SVG with the engine's native libraries."""
    art = parse_svg(_ART.read_bytes(), name="Controller glyphs")
    for region in GLYPHS.values():
        region.uv_bounds(art.width, art.height)
    width, height = art.width * SCALE, art.height * SCALE
    mesh = art.triangles(float(SCALE))
    vertices = (sdl.RenderVertex * (len(mesh) // 24))()
    for index, (x, y, red, green, blue, alpha) in enumerate(iter_unpack("=6f", mesh)):
        vertices[index] = sdl.RenderVertex(x * SCALE, y * SCALE, red, green, blue, alpha, 0., 0.)

    api = sdl.load()
    rgba32 = 0x16762004 if sys.byteorder == "little" else 0x16462004
    with ExitStack() as resources:
        surface = api.SDL_CreateSurface(width, height, rgba32)
        resources.callback(api.SDL_DestroySurface, surface)
        renderer = api.SDL_CreateSoftwareRenderer(surface)
        resources.callback(api.SDL_DestroyRenderer, renderer)
        api.SDL_SetRenderDrawColor(renderer, 0, 0, 0, 0)
        api.SDL_RenderClear(renderer)
        api.SDL_SetRenderDrawBlendMode(renderer, 1)  # SDL_BLENDMODE_BLEND
        api.SDL_RenderGeometry(renderer, None, vertices, len(vertices), None, 0)
        api.SDL_RenderPresent(renderer)
        view = c.cast(surface, c.POINTER(sdl.SurfacePixels)).contents
        pixels = bytearray().join(c.string_at(view.pixels + y * view.pitch, width * 4) for y in range(height))

    # SDL source-over onto a transparent surface leaves associated RGB in the atlas.
    # Unassociate it because the native HUD pipeline expects straight-alpha imagery.
    for index in range(0, len(pixels), 4):
        alpha = pixels[index + 3]
        if 0 < alpha < 255:
            for channel in range(index, index + 3):
                pixels[channel] = min(255, (pixels[channel] * 255 + alpha // 2) // alpha)
    return TextureData(width=width, height=height, rgba=bytes(pixels))
