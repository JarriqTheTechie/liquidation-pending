"""Artwork shared by the rooftop starter's checkpoint and the editor."""

from functools import cache

from .assets import TextureData
from .geometry import Color


INACTIVE_FLAG = Color(.7, .72, .77)


@cache
def bellhop_flag() -> TextureData:
    pixels = bytearray(22 * 38 * 4)
    for y in range(38):
        for x in range(22):
            color = ""
            if x in (2, 3, 4) and y >= 2:
                color = "593e39" if x == 2 else "d6ac6f"
            if 5 <= x <= 21 and 4 <= y <= 15 - (x - 5) // 2:
                color = "ed8153" if y < 8 - (x - 5) // 6 else "f4c569"
            if (x - 3)**2 + (y - 2)**2 <= 4:
                color = "fff1a8"
            if color:
                i = 4 * (22 * y + x)
                pixels[i:i+4] = bytes.fromhex(color + "ff")
    return TextureData(width=22, height=38, rgba=bytes(pixels))
