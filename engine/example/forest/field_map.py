"""A north-up relief map, drawn from the same surveyed terrain as the walking surface."""

from itertools import pairwise
from math import cos, floor, radians, sin
from typing import TYPE_CHECKING

from engine.assets import TextureData
from engine.ui import Anchor, Image, ScreenLayout

from .expedition import MAP_CELL, Expedition, Place
from .layout import TRAIL

if TYPE_CHECKING:
    from .wilderness import World


_COLORS = {
    "shore": (129, 151, 120),
    "old_growth": (89, 121, 89),
    "storm_gap": (163, 159, 112),
    "upland": (144, 146, 114),
}


def field_map(
    world: "World",
    journal: Expedition,
    x: float,
    z: float,
    yaw: float,
    target: Place,
    places: list[Place],
    metres_across: int,
    *,
    center_on_target: bool = False,
) -> Image:
    width, height = 256, 176
    step = metres_across / width
    mx, mz = (target.x, target.z) if center_on_target else (x, z)
    left, north = mx - width * step / 2, mz + height * step / 2
    known = journal.revealed(mx, mz, metres_across / 2 + MAP_CELL)
    pixels = bytearray(width * height * 4)

    def dot(px: int, py: int, color: tuple[int, int, int]) -> None:
        if 0 <= px < width and 0 <= py < height:
            at = (py * width + px) * 4
            pixels[at : at + 4] = bytes((*color, 255))

    def project(wx: float, wz: float) -> tuple[int, int]:
        return round((wx - left) / step), round((north - wz) / step)

    def line(ax: int, ay: int, bx: int, by: int, col: tuple[int, int, int]) -> None:
        steps = max(abs(ax - bx), abs(ay - by), 1)
        for i in range(steps + 1):
            dot(
                ax + round((bx - ax) * i / steps),
                ay + round((by - ay) * i / steps),
                col,
            )

    # Sample 2x2 map pixels together. Unexplored cells never query the world generator.
    last_row: dict[int, int] = {}
    for py in range(0, height, 2):
        previous = None
        row: dict[int, int] = {}
        for px in range(0, width, 2):
            wx, wz = left + (px + 1) * step, north - (py + 1) * step
            cell = floor(wx / MAP_CELL), floor(wz / MAP_CELL)
            if cell not in known:
                color = (42, 53, 47) if px % 32 and py % 32 else (52, 63, 55)
                previous = None
            else:
                altitude = world.height_at(wx, wz)
                contour = floor(altitude / 3)
                r, g, b = _COLORS.get(world.habitat_at(wx, wz), (118, 139, 107))
                shade = (
                    -17
                    if (
                        (previous is not None and contour != previous)
                        or last_row.get(px, contour) != contour
                    )
                    else 0
                )
                color = (r + shade, g + shade, b + shade)
                if world.water_at(wx, wz) is not None:
                    color = (70, 134, 149)
                previous = row[px] = contour
            for iy in (py, py + 1):
                for ix in (px, px + 1):
                    dot(ix, iy, color)
        last_row = row
    for (ax, az), (bx, bz) in pairwise(TRAIL):
        count = max(1, round(max(abs(ax - bx), abs(az - bz)) / min(step, 1.0)))
        for k in range(count + 1):
            wx, wz = ax + (bx - ax) * k / count, az + (bz - az) * k / count
            if (floor(wx / MAP_CELL), floor(wz / MAP_CELL)) in known:
                dot(*project(wx, wz), (218, 187, 119))
    for place in places:
        sx, sy = project(place.x, place.z)
        if not (0 <= sx < width and 0 <= sy < height):
            continue
        ink = (255, 199, 86) if place.key == target.key else (231, 223, 175)
        for dx, dy in ((0, -3), (3, 0), (0, 3), (-3, 0)):
            line(sx + dx, sy + dy, sx - dy, sy + dx, ink)
    cx, cy = project(x, z)
    angle = radians(yaw)
    for side in (-1, 1):
        line(
            cx + round(6 * sin(angle)),
            cy - round(6 * cos(angle)),
            cx + round(3 * sin(angle + side * 2.35)),
            cy - round(3 * cos(angle + side * 2.35)),
            (255, 251, 227),
        )
    return Image(
        TextureData(width=width, height=height, rgba=bytes(pixels)),
        layout=ScreenLayout(anchor=Anchor.CENTER, inset_y=-12, fit=(0.62, 0.85 * height / width)),
    )
