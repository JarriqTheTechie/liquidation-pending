"""Texture sources shared by the playable Douglas-firs, sword ferns and trail."""

from functools import cache
from pathlib import Path

from engine.assets import TextureData, load_png

_SOURCES = Path(__file__).with_name("source_assets")
_CUTOUTS = {"fir_spray", "sword_fern"}
_SURFACES = {"fir_bark", "needle_duff", "moss_bank"}
_NAMES: dict[TextureData, str] = {}


@cache
def trail_texture(name: str) -> TextureData:
    if name in _CUTOUTS:
        path = _SOURCES / "textures" / f"{name}.png"
    elif name in _SURFACES:
        path = _SOURCES / "materials" / name / "basecolor.png"
    else:
        raise ValueError(f"Unknown trail material {name!r}")
    image = load_png(path)
    _NAMES[image] = name
    return image


def texture_name(image: TextureData | None) -> str | None:
    return _NAMES.get(image) if image is not None else None


def material_detail(directory: Path) -> TextureData:
    """Pack tangent normal XY, roughness and grayscale height for one GPU sample."""
    normal = load_png(directory / "normal_gl.png")
    roughness = load_png(directory / "roughness.png")
    height = load_png(directory / "height.png")
    if any(
        (p.width, p.height) != (normal.width, normal.height)
        for p in (roughness, height)
    ):
        raise ValueError(f"Inconsistent material dimensions in {directory}")
    packed = bytearray(normal.rgba)
    packed[2::4], packed[3::4] = roughness.rgba[::4], height.rgba[::4]
    return TextureData(width=normal.width, height=normal.height, rgba=bytes(packed))


def trail_detail(name: str) -> TextureData:
    return material_detail(_SOURCES / "materials" / name)


def cutout_levels(name: str, image: TextureData) -> tuple[bytes, ...]:
    """Read the coverage-preserving, premultiplied-color filtered mips."""
    return mip_sheet_levels(f"{name}_mips.png", image)


def mip_sheet_levels(filename: str, image: TextureData) -> tuple[bytes, ...]:
    sheet = load_png(_SOURCES.parent / "assets" / filename)
    w, h = image.width, image.height
    levels = [image.rgba]
    row = 0
    while max(w, h) > 1:
        w, h = max(1, w // 2), max(1, h // 2)
        if sheet.width < w or row + h > sheet.height:
            raise ValueError(f"{filename} mip sheet has the wrong dimensions")
        levels.append(
            b"".join(
                sheet.rgba[y * sheet.width * 4 : (y * sheet.width + w) * 4]
                for y in range(row, row + h)
            )
        )
        row += h
    if row != sheet.height:
        raise ValueError(f"{filename} mip sheet has extra rows")
    return tuple(levels)
