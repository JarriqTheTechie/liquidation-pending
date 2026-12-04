"""Screen-space drawables. Positions and sizes are measured in drawable pixels."""

from collections.abc import Mapping
from contextlib import ExitStack
import ctypes as c
from dataclasses import dataclass, field, replace
from enum import Enum
from functools import lru_cache
from math import cos, isfinite, radians, sin
from pathlib import Path
import sys
from types import MappingProxyType

from . import sdl
from .assets import TextureData
from .geometry import Color, Matrix, MeshData, WHITE
from .mesh_builder import AtlasRegion, MeshBuilder
from .material2d import Material2D


class Anchor(Enum):
    TOP_LEFT = (0, 0)
    TOP_RIGHT = (1, 0)
    BOTTOM_LEFT = (0, 1)
    BOTTOM_RIGHT = (1, 1)
    CENTER = (0.5, 0.5)


@dataclass(slots=True, kw_only=True)
class ScreenLayout:
    """Live placement. Positive offsets point inward at right/bottom anchors."""

    anchor: Anchor = Anchor.TOP_LEFT
    inset_x: float = 0
    inset_y: float = 0
    width: float | None = None
    height: float | None = None
    rotation_degrees: float = 0  # Counterclockwise around the element center.
    tint: Color = WHITE
    opacity: float = 1
    visible: bool = True
    reference_height: float | None = None
    fit: tuple[float, float] | None = None  # Fractions of the viewport to aspect-fit.

    def rectangle(self, width: int, height: int, natural: tuple[int, int]) -> tuple[float, float, float, float]:
        nw, nh = natural
        if self.reference_height is not None and not (isfinite(self.reference_height) and self.reference_height > 0):
            raise ValueError("reference_height must be finite and positive")
        scale = height / self.reference_height if self.reference_height is not None else 1.0
        w = self.width if self.width is not None else (self.height * nw / nh if self.height is not None else nw)
        h = self.height if self.height is not None else w * nh / nw
        if not (isfinite(w) and w >= 0 and isfinite(h) and h >= 0):
            raise ValueError("Screen dimensions must be finite and nonnegative")
        w, h = w * scale, h * scale
        if self.fit is not None and w and h:
            fw, fh = self.fit
            if not (0 < fw <= 1 and 0 < fh <= 1):
                raise ValueError("fit expects two fractions in (0, 1]")
            factor = min(width * fw / w, height * fh / h)
            w, h = w * factor, h * factor
        ax, ay = self.anchor.value
        return ((width - w) * ax + (-1 if ax == 1 else 1) * self.inset_x * scale,
                (height - h) * ay + (-1 if ay == 1 else 1) * self.inset_y * scale, w, h)


@dataclass(frozen=True, slots=True)
class Image:
    """A PNG asset or RGBA bitmap, optionally displaying a top-left pixel region."""

    texture: str | Path | TextureData
    material: str | Path | Material2D | None = field(default=None,kw_only=True)
    region: AtlasRegion | None = field(default=None, kw_only=True)
    layout: ScreenLayout = field(default_factory=ScreenLayout, kw_only=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class FilledRect:
    """A solid rectangle using the layout's dimensions, tint, and opacity."""

    layout: ScreenLayout = field(default_factory=ScreenLayout)


@dataclass(frozen=True, slots=True)
class ScreenMesh:
    """A custom overlay mesh in centered, Y-up units scaled by its pixel layout."""

    mesh: MeshData
    _natural: tuple[int, int] = field(default=(1, 1), kw_only=True)
    _untinted: bool = field(default=False, kw_only=True)
    texture: str | Path | TextureData | None = field(default=None, kw_only=True)
    layout: ScreenLayout = field(default_factory=ScreenLayout, kw_only=True)


@dataclass(frozen=True, slots=True)
class Text:
    text: str
    anchor: Anchor = Anchor.TOP_LEFT
    inset_x: int = 0
    inset_y: int = 0
    pixel_scale: int = 1
    color: Color = WHITE

    def __post_init__(self) -> None:
        if self.pixel_scale < 1 or type(self.pixel_scale) is not int:
            raise ValueError("pixel_scale must be a positive integer")
        if any(not 32 <= ord(ch) <= 126 for ch in self.text):
            raise ValueError("Text supports one line of printable ASCII")

    def rectangle(self, width: int, height: int) -> tuple[float, float, int, int]:
        w, h = len(self.text) * 8 * self.pixel_scale, 8 * self.pixel_scale
        ax, ay = self.anchor.value
        x = (width - w) * ax + (-self.inset_x if ax == 1 else self.inset_x)
        y = (height - h) * ay + (-self.inset_y if ay == 1 else self.inset_y)
        return x, y, w, h


class TextAlign(Enum):
    LEFT = 0.0
    CENTER = 0.5
    RIGHT = 1.0


@dataclass(frozen=True, slots=True, eq=False)
class FontAtlas:
    """Character regions in a project texture with an optional texture-to-layout scale."""

    texture: TextureData
    glyphs: Mapping[str, AtlasRegion]
    scale: int = field(default=1, kw_only=True)
    untinted: frozenset[str] = field(default_factory=frozenset, kw_only=True)

    def __post_init__(self) -> None:
        regions = dict(self.glyphs)
        if not regions or any(len(key) != 1 for key in regions):
            raise ValueError("Expected single characters in the font atlas")
        if type(self.scale) is not int or self.scale < 1:
            raise ValueError("Font atlas scale must be a positive integer")
        for region in regions.values():
            region.uv_bounds(self.texture.width, self.texture.height)
            if region.width % self.scale or region.height % self.scale:
                raise ValueError("Glyph dimensions must be divisible by the font atlas scale")
        untinted = frozenset(self.untinted)
        if untinted.difference(regions):
            raise ValueError("Untinted glyphs must exist in the font atlas")
        object.__setattr__(self, "glyphs", MappingProxyType(regions))
        object.__setattr__(self, "untinted", untinted)

    def advance(self, character: str) -> int:
        """Width of a glyph in layout pixels before letter spacing."""
        return self.glyphs[character].width // self.scale


@lru_cache(maxsize=1)
def _default_font() -> FontAtlas:
    characters = "".join(chr(i) for i in range(32, 127))
    return FontAtlas(rasterize(characters), {ch: AtlasRegion(i*8, 0, 8, 8) for i, ch in enumerate(characters)})


type _LabelKey = tuple[str, FontAtlas | None, int, TextAlign, int | None]


@dataclass(eq=False, slots=True)
class Label:
    """Mutable text in layout pixels. Wrap and align lines within wrap_width when supplied."""

    text: str
    font: FontAtlas | None = field(default=None, kw_only=True)
    spacing: int = field(default=0, kw_only=True)
    align: TextAlign = field(default=TextAlign.LEFT, kw_only=True)
    wrap_width: int | None = field(default=None, kw_only=True)
    layout: ScreenLayout = field(default_factory=ScreenLayout, kw_only=True)
    _cached: _LabelKey | None = field(default=None, init=False, repr=False)
    _meshes: tuple[MeshData, ...] = field(default=(), init=False, repr=False)
    _untinted_meshes: tuple[MeshData, ...] = field(default=(), init=False, repr=False)
    _size: tuple[int, int] = field(default=(1, 1), init=False, repr=False)

    def _key(self) -> _LabelKey:
        return self.text, self.font, self.spacing, self.align, self.wrap_width

    def _shape(self) -> None:
        key = self._key()
        if self._cached == key:
            return
        font = self.font or _default_font()
        glyphs = font.glyphs
        if self.wrap_width is not None and (type(self.wrap_width) is not int or self.wrap_width < 1):
            raise ValueError("Expected a positive integer wrap width")
        if type(self.spacing) is not int or min(g.width for g in glyphs.values()) // font.scale + self.spacing <= 0:
            raise ValueError("Glyph advances must be positive integers")
        missing = set(self.text).difference(glyphs, "\n")
        if missing:
            raise ValueError(f"Font has no glyph for {min(missing)!r}")

        def measure(line: str) -> int:
            return sum(font.advance(ch) for ch in line) + max(0, len(line)-1) * self.spacing

        lines: list[str] = []
        for paragraph in self.text.split("\n"):
            if self.wrap_width is None:
                lines.append(paragraph)
                continue
            line = ""
            used = 0
            for ch in paragraph:
                advance = font.advance(ch) + (self.spacing if line else 0)
                if line and used + advance > self.wrap_width:
                    if ch == " ":
                        lines.append(line.rstrip(" "))
                        line, used = "", 0
                        continue
                    space = line.rfind(" ")
                    if space > 0:
                        lines.append(line[:space].rstrip(" "))
                        line = line[space + 1:]
                    else:
                        lines.append(line)
                        line = ""
                    used = measure(line)
                    if line and used + self.spacing + font.advance(ch) > self.wrap_width:
                        lines.append(line)
                        line, used = "", 0
                    advance = font.advance(ch) + (self.spacing if line else 0)
                line += ch
                used += advance
            lines.append(line)

        widths = [measure(line) for line in lines]
        width = max(1, self.wrap_width or 0, *widths)
        line_height = max(g.height for g in glyphs.values()) // font.scale
        height = line_height * len(lines)
        builder = MeshBuilder()
        untinted_builder = MeshBuilder()
        for row, (line, length) in enumerate(zip(lines, widths)):
            x = (width - length) * self.align.value
            top = 0.5 - row * line_height / height
            for ch in line:
                glyph = glyphs[ch]
                advance = font.advance(ch)
                left, right = x / width - 0.5, (x + advance) / width - 0.5
                bottom = top - (glyph.height // font.scale) / height
                layer = untinted_builder if ch in font.untinted else builder
                layer.add_quad((left, top, 0), (right, top, 0), (right, bottom, 0), (left, bottom, 0),
                               region=glyph, texture_size=(font.texture.width, font.texture.height))
                x += advance + self.spacing
        self._size, self._meshes, self._cached = (width, height), builder.build(), key
        self._untinted_meshes = untinted_builder.build()

    def rectangle(self, width: int, height: int) -> tuple[float, float, float, float]:
        self._shape()
        return self.layout.rectangle(width, height, self._size)

    def _drawables(self) -> tuple[ScreenMesh, ...]:
        self._shape()
        texture = (self.font or _default_font()).texture
        return tuple(ScreenMesh(mesh, texture=texture, layout=self.layout, _natural=self._size, _untinted=untinted)
                     for meshes, untinted in ((self._meshes, False), (self._untinted_meshes, True)) for mesh in meshes)


type Overlay = Text | Image | FilledRect | ScreenMesh | Label


@lru_cache(maxsize=256)
def _region_panel(region: AtlasRegion, width: int, height: int) -> MeshData:
    left, top, right, bottom = region.uv_bounds(width, height)
    panel = MeshData.panel(width=1, height=1)
    return MeshData([replace(v, u=left + v.u * (right - left), v=top + v.v * (bottom - top))
                     for v in panel.vertices], panel.indices)


def _screen_uniform(item: Overlay, width: int, height: int, texture: TextureData | None) -> c.Array[c.c_float]:
    w: float
    h: float
    if isinstance(item, Text):
        x, y, w, h = item.rectangle(width, height)
        angle, tint, opacity = 0.0, item.color, 1.0
    else:
        natural = item._natural if isinstance(item, ScreenMesh) else (1, 1)
        if isinstance(item, Label):
            item._shape()
            natural = item._size
        if isinstance(item, Image):
            assert texture is not None
            natural = (item.region.width, item.region.height) if item.region else (texture.width, texture.height)
        x, y, w, h = item.layout.rectangle(width, height, natural)
        angle, tint, opacity = radians(item.layout.rotation_degrees), item.layout.tint, item.layout.opacity
        if isinstance(item, ScreenMesh) and item._untinted:
            tint = WHITE
        if not 0 <= opacity <= 1:
            raise ValueError("Screen opacity must be between zero and one")
    cosine, sine = cos(angle), sin(angle)
    clip: Matrix = (2*w*cosine/width, 2*w*sine/height, 0, 0,
                    -2*h*sine/width, 2*h*cosine/height, 0, 0,
                    0, 0, 1, 0, (2*x+w)/width-1, 1-(2*y+h)/height, 0, 1)
    return (c.c_float * 20)(*clip, *tint, opacity)


def rasterize(text: str) -> TextureData:
    api = sdl.load()
    width, height = 8 * len(text), 8
    rgba32 = 0x16762004 if sys.byteorder == "little" else 0x16462004
    with ExitStack() as resources:
        surface = api.SDL_CreateSurface(width, height, rgba32)
        resources.callback(api.SDL_DestroySurface, surface)
        renderer = api.SDL_CreateSoftwareRenderer(surface)
        resources.callback(api.SDL_DestroyRenderer, renderer)
        api.SDL_SetRenderDrawColor(renderer, 0, 0, 0, 0)
        api.SDL_RenderClear(renderer)
        api.SDL_SetRenderDrawColor(renderer, 255, 255, 255, 255)
        api.SDL_RenderDebugText(renderer, 0, 0, text.encode("ascii"))
        api.SDL_RenderPresent(renderer)
        view = c.cast(surface, c.POINTER(sdl.SurfacePixels)).contents
        pixels = b"".join(c.string_at(view.pixels + y * view.pitch, width * 4) for y in range(height))
    return TextureData(width=width, height=height, rgba=pixels)
