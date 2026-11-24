"""The shared 1.2 metre alluvial gravel and silt tile."""

from functools import cache
from pathlib import Path

from engine.assets import TextureData, load_png


@cache
def shore_texture() -> TextureData:
    return load_png(Path(__file__).with_name("assets") / "shore_gravel.png")
