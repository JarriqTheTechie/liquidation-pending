"""Render the same artwork used by a mechanic's default sprite for Studio previews."""

from base64 import b64encode
from collections.abc import Mapping
from math import cos, isfinite, radians, sin
from pathlib import Path
from struct import pack
from typing import Any
from xml.etree import ElementTree
from zlib import compress, crc32

from .assets import AssetDirectory, TextureData
from .vector import VectorArtwork
from .world2d import ArtProfile, Sprite, Vec2


def _png(texture: TextureData) -> str:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))

    stride = texture.width * 4
    pixels = b"".join(b"\0" + texture.rgba[i:i + stride] for i in range(0, len(texture.rgba), stride))
    header = pack(">IIBBBBB", texture.width, texture.height, 8, 6, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", compress(pixels)) + chunk(b"IEND", b"")
    return "data:image/png;base64," + b64encode(data).decode("ascii")


def _preview_document(sprite: Sprite, texture: TextureData | VectorArtwork, profile: ArtProfile) -> dict[str, float | str]:
    region = sprite.region
    if region is not None:
        region.uv_bounds(texture.width, texture.height)
    x, y = (region.x, region.y) if region else (0, 0)
    source_width, source_height = (region.width, region.height) if region else (texture.width, texture.height)
    size = sprite.size or Vec2(source_width, source_height)
    width, height = size.x, size.y
    if not all(isfinite(n) and 0 < n <= 16384 for n in (width, height)):
        raise ValueError("Built-in artwork needs a positive preview size")
    angle = sprite.transform.rotation_degrees
    c, s = abs(cos(radians(angle))), abs(sin(radians(angle)))
    outer_w, outer_h = width*c + height*s, width*s + height*c
    # A nested SVG crops atlas frames and applies the game's footprint, tint, and flip.
    if isinstance(texture, TextureData):
        if region is not None:
            stride = texture.width * 4
            length = source_width * 4
            offset = y * stride + x * 4
            cropped = b"".join(texture.rgba[start:start + length]
                               for start in range(offset, offset + source_height * stride, stride))
            texture = TextureData(width=source_width, height=source_height, rgba=cropped)
            x = y = 0
        nearest = sprite.sampling == "nearest" or sprite.sampling == "inherit" and profile == "pixel-art"
        sampling = ' image-rendering="pixelated"' if nearest else ""
        artwork = f'<image width="{texture.width}" height="{texture.height}" href="{_png(texture)}"{sampling}/>'
    else:
        svg = ElementTree.fromstring(texture.source)
        svg.set("width", str(texture.width))
        svg.set("height", str(texture.height))
        artwork = ElementTree.tostring(svg, encoding="unicode")
    r, g, b = sprite.tint
    document = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{outer_w:.6g}" height="{outer_h:.6g}" '
        f'viewBox="0 0 {outer_w:.6g} {outer_h:.6g}">'
        '<defs><filter id="studio-mechanic-preview-tint" color-interpolation-filters="sRGB">'
        f'<feColorMatrix values="{r} 0 0 0 0  0 {g} 0 0 0  0 0 {b} 0 0  0 0 0 {sprite.opacity} 0"/>'
        '</filter></defs>'
        f'<g transform="translate({outer_w / 2:.6g} {outer_h / 2:.6g}) rotate({angle:.6g}) '
        f'scale({-1 if sprite.flip_x else 1} {-1 if sprite.flip_y else 1})">'
        f'<svg x="{-width / 2:.6g}" y="{-height / 2:.6g}" width="{width:.6g}" height="{height:.6g}" '
        f'viewBox="{x} {y} {source_width} {source_height}" preserveAspectRatio="none" filter="url(#studio-mechanic-preview-tint)">'
        f'{artwork}</svg></g></svg>'
    )
    return {"url": "data:image/svg+xml;base64," + b64encode(document.encode()).decode("ascii"),
            "width": width, "height": height}


def preview_builtin(kind: str, slot: str, values: Mapping[str, Any], root: Path, level: str, *,
                    profile: ArtProfile = "pixel-art") -> dict[str, float | str] | None:
    from .actor_preview import actor_preview
    from .prop_preview import prop_preview
    from .stage_preview import stage_preview

    sprite = (prop_preview(kind, slot, values) or stage_preview(kind, slot, values)
              or actor_preview(kind, slot, values, root, level))
    if sprite is None:
        return None
    texture = sprite.texture
    if isinstance(texture, (str, Path)):
        texture = AssetDirectory(root).artwork(texture)
    return _preview_document(sprite, texture, profile)
