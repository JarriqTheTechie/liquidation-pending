"""Build Port Calder's licensed models, procedural GLBs, textures and sound.

Run directly with Python 3.12+. Geometry below uses the engine's +Z forward.
The exporter reflects Z and reverses triangle winding for glTF's right-handed
coordinates. Each mesh child is translated to its own animation pivot.
"""

from __future__ import annotations

import argparse
import filecmp
import json
import math
import random
import struct
import zlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from importlib import import_module
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory

Point = tuple[float, float, float]
Color = tuple[int, int, int]
UV = tuple[float, float]
Surface = tuple[str, Color]
WHITE = (255, 255, 255)
CELL = 128
ROAD_PIXELS = 512
CLOTHING_TILES = ("front", "back", "sleeve", "denim_front", "denim_back", "hair", "leather", "knit", "plain")
TILES = (
    "straight",
    "intersection",
    "corner",
    "plain",
    "brick",
    "concrete",
    "glass",
    "store",
    "shutter",
    "office_sign",
    "shop_sign",
    "paint",
    "police",
    "upholstery",
    "tee",
    "house_sign",
)


def toned(rgb: Color, shift: int) -> Color:
    r, g, b = (max(0, min(255, c + shift)) for c in rgb)
    return r, g, b


class Tile:
    def __init__(self, background: Color, grain: int, seed: int, size: int = CELL):
        self.size = size
        if grain == 0:
            self.data = bytearray(bytes(background) * (size * size))
            return
        rng = random.Random(seed)
        self.data = bytearray()
        for _ in range(size * size):
            self.data.extend(toned(background, rng.randint(-grain, grain)))

    def pixel(self, x: int, y: int, color: Color) -> None:
        if 0 <= x < self.size and 0 <= y < self.size:
            i = (y * self.size + x) * 3
            self.data[i : i + 3] = bytes(color)

    def rect(self, x: int, y: int, w: int, h: int, color: Color) -> None:
        left, right = max(x, 0), min(x + w, self.size)
        if left >= right:
            return
        row = bytes(color) * (right - left)
        for yy in range(max(y, 0), min(y + h, self.size)):
            i = (yy * self.size + left) * 3
            self.data[i : i + len(row)] = row


# Three-pixel-wide hand-painted capitals for the signs and cruiser livery.
FONT = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789- ",
        (
            "2527755",
            "6565656",
            "7444447",
            "6555556",
            "7446447",
            "7446444",
            "7447557",
            "5557555",
            "7222227",
            "1111157",
            "5546455",
            "4444447",
            "5775555",
            "5577755",
            "7555557",
            "7557444",
            "7555571",
            "7557655",
            "7447117",
            "7222222",
            "5555557",
            "5555552",
            "5555775",
            "5552555",
            "5552222",
            "7112447",
            "7555557",
            "2622227",
            "7117447",
            "7117117",
            "5557111",
            "7447117",
            "7447557",
            "7111111",
            "7557557",
            "7557117",
            "0007000",
            "0000000",
        ),
    )
)


def lettering(tile: Tile, words: str, y: int, size: int, color: Color, row_height: int | None = None) -> None:
    height = row_height or size
    left = (CELL - (len(words) * 4 - 1) * size) // 2
    for j, letter in enumerate(words):
        for row, mask in enumerate(FONT[letter]):
            for x in range(3):
                if int(mask) & (4 >> x):
                    tile.rect(left + (4 * j + x) * size, y + row * height, size, height, color)


def road_curb_distance(kind: str, x: float, z: float) -> float:
    """Signed meters into the sidewalk, measured from its street-facing edge."""
    if kind == "straight":
        return abs(x) - 3.10
    if kind == "corner":
        return abs(math.hypot(4 - x, 4 - z) - 4) - 3.10
    if kind == "tee" and z < 0:
        return -z - 3.10
    a, b = abs(x), abs(z)
    if max(a, b) < 3.44:
        return .34 - math.hypot(3.44 - a, 3.44 - b)
    return min(a, b) - 3.10


def road_tile(kind: str, seed: int, size: int = CELL) -> Tile:
    """Bake an eight-meter road surface. All lane and slab spacing is in meters."""
    tile = Tile((0, 0, 0), 0, seed, size)
    rng = random.Random(322 + seed)
    mottling = [[rng.uniform(-6, 6) for _ in range(17)] for _ in range(17)]
    for iy in range(size):
        z = 4 - 8 * (iy + .5) / size
        gy = iy * 16 / size
        j = int(gy)
        fy = gy - j
        for ix in range(size):
            x = 8 * (ix + .5) / size - 4
            gx = ix * 16 / size
            i = int(gx)
            fx = gx - i
            value = ((1 - fx) * ((1 - fy) * mottling[j][i] + fy * mottling[j + 1][i])
                     + fx * ((1 - fy) * mottling[j][i + 1] + fy * mottling[j + 1][i + 1]))
            grain = rng.randrange(-9, 10)
            chip = rng.random()
            curb = road_curb_distance(kind, x, z)
            transverse = z if abs(x) > abs(z) or kind == "straight" else x
            if curb >= 0:
                # Warm precast curb stones and sawn footway slabs with recessed joints.
                slab = (129, 125, 116)
                line_x = (x + 4) % 1.
                line_z = (z + 4) % 1.
                if curb < .26:
                    slab = (159, 150, 132)
                    if (transverse + 4) % 1. < .021:
                        value -= 42
                    if curb < .055:
                        value += 22
                elif curb < .285 or min(line_x, line_z) < .015:
                    value -= 24
                elif max(line_x, line_z) > .98:
                    value += 9
                if chip < .028:
                    value -= 13
                rgb = slab
            else:
                # The concrete drainage channel runs between asphalt and the curb.
                lane = abs(math.hypot(4 - x, 4 - z) - 4) if kind == "corner" else abs(x)
                if kind in ("tee", "intersection"):
                    lane = min(abs(z), abs(x)) if kind == "intersection" or z >= 0 else abs(z)
                rgb = (70, 68, 65)
                tracks = min(abs(lane - .72), abs(lane - 2.15))
                value -= max(0., 1 - tracks / .34) * 6
                if chip < .09:
                    value += 11
                if curb > -.23:
                    rgb = (107, 104, 94)
                    if curb < -.20 or (transverse + 4) % 1.6 < .020:
                        value -= 20
                # Two scuffed yellow lines with interruptions at crossings.
                paint = .068 < lane < .153
                crossing = False
                if kind in ("intersection", "tee"):
                    paint = False
                    crossing = ((abs(x) < 2.76 and 2.95 < abs(z) < 3.83 and
                                 (z > 0 or kind == "intersection") and (x + 3.15) % .78 < .36)
                                or (abs(z) < 2.76 and 2.95 < abs(x) < 3.83 and (z + 3.15) % .78 < .36))
                if (paint or crossing) and chip > .055:
                    rgb = (203, 158, 75) if paint else (193, 188, 168)
                    if chip < .23:
                        value -= 38
                if kind == "intersection":
                    lid = math.hypot(x + .87, z - .54)
                    if lid < .325:
                        rgb = (87, 79, 68) if lid < .293 else (45, 44, 40)
                        if lid < .27 and min((x + z) % .080, (z - x) % .080) < .014:
                            value += 27
                if kind == "straight" and -3.095 < x < -2.81 and .70 < z < 1.25:
                    rgb = (94, 89, 77)
                    if -3.06 < x < -2.844 and .74 < z < 1.21 and (z - .74) % .071 < .034:
                        rgb = (36, 37, 34)
            tile.pixel(ix, iy, toned(rgb, round(value + grain)))
    # Narrow tar repairs taper and branch. Keep them away from tile seams.
    for n in range(3):
        x = rng.randint(size // 4, size * 3 // 4)
        y = rng.randint(size // 6, size * 2 // 3)
        for _ in range(size // (5 + n * 3)):
            wx, wz = 8 * x / size - 4, 4 - 8 * y / size
            if road_curb_distance(kind, wx, wz) < -.26 and abs(wx) > .25:
                tile.pixel(x, y, (46, 45, 43))
            x += rng.choice((-1, 0, 0, 1))
            y += 1
    return tile


def window(tile: Tile, x: int, y: int, w: int, h: int, lit: bool) -> None:
    tile.rect(x - 2, y - 2, w + 4, h + 5, (74, 70, 67))
    tile.rect(x, y, w, h, (188, 148, 94) if lit else (69, 90, 98))
    tile.rect(x + 1, y + 2, w - 2, 2, (219, 177, 111) if lit else (112, 131, 136))
    tile.rect(x + w // 2 - 1, y, 2, h, (62, 69, 72))
    tile.rect(x, y + h // 2, w, 2, (57, 65, 66))
    tile.rect(x - 2, y + h, w + 4, 3, (180, 166, 142))


def make_tile(name: str, seed: int) -> Tile:
    if name in (*TILES[:3], "tee"):
        return road_tile(name, seed)
    if name in ("brick", "concrete", "store"):
        masonry = name == "brick"
        tile = Tile((157, 104, 86) if masonry else (163, 152, 131), 7, seed)
        if masonry:
            for row, y in enumerate(range(0, 128, 4)):
                tile.rect(0, y, 128, 1, (128, 89, 75))
                for x in range((row % 2) * 7, 128, 14):
                    tile.rect(x, y, 1, 4, (130, 90, 77))
        else:
            for x in range(0, 128, 32):
                tile.rect(x, 0, 1, 128, (125, 122, 109))
        count = 3 if name == "concrete" else 4
        for floor in range(count):
            y = floor * 128 // count + 6
            for j in range(4):
                window(tile, 5 + j * 32, y, 21, 125 // count - 12, (floor * 7 + j * 5 + seed) % 8 < 2)
            tile.rect(0, (floor + 1) * 128 // count - 2, 128, 2, (112, 106, 95))
        if name == "store":
            tile.rect(0, 79, 128, 49, (76, 97, 96))
            for x in (6, 50, 82):
                w = 35 if x != 50 else 23
                tile.rect(x, 84, w, 42, (42, 68, 74))
                tile.rect(x + 3, 88, w - 6, 10, (112, 146, 145))
                tile.rect(x, 107, w, 3, (205, 185, 150))
        return tile
    if name.endswith("_sign") or name == "police":
        face, ink, words, second = {
            "office_sign": ((42, 73, 78), (223, 206, 158), "ATLAS", "HOUSE"),
            "shop_sign": ((166, 76, 53), (255, 222, 158), "RIVET", "MOTORS"),
            "house_sign": ((79, 91, 80), (233, 207, 159), "HARBOR", "FLATS"),
            "police": ((219, 216, 197), (53, 70, 84), "POLICE", "DISTRICT 4"),
        }[name]
        tile = Tile(face, 3, seed)
        for y in (9, 115):
            tile.rect(5, y, 118, 3, ink)
        if name == "shop_sign":
            lettering(tile, words + " " + second, 31, 2, ink, 10)
        else:
            lettering(tile, words, 26, 4, ink, 6)
            lettering(tile, second, 80, 2, ink, 3)
        return tile
    bases = {
        "plain": ((252, 252, 252), 1),
        "paint": ((245, 243, 231), 3),
        "glass": ((77, 106, 122), 3),
        "shutter": ((119, 130, 127), 3),
        "upholstery": ((226, 222, 215), 5),
    }
    tile = Tile(*bases[name], seed)
    if name == "glass":
        for y in range(CELL):
            for x in range(CELL):
                v = (x + y // 3) % 90
                if v in range(14, 23) or v in range(29, 32):
                    tile.pixel(x, y, (112, 137, 146))
        tile.rect(0, 113, 128, 15, (61, 80, 91))
    elif name == "shutter":
        for y in range(5, 128, 7):
            tile.rect(0, y, 128, 2, (81, 91, 91))
            tile.rect(0, y - 1, 128, 1, (157, 165, 156))
    elif name == "upholstery":
        for x in range(0, 128, 10):
            tile.rect(x, 0, 1, 128, (205, 200, 193))
    elif name == "paint":
        for j in range(32):
            x, y = (j * 37) % 128, (j * 23) % 128
            tile.rect(x, y, 1 + j % 3, 1, toned(bases[name][0], -14))
    return tile


def clothing_tile(style: str, name: str) -> Tile:
    if name == "plain":
        return make_tile("plain", 47)
    if name in ("leather", "hair", "knit"):
        tile = Tile((236, 234, 230), 5, 64)
        for y in range(CELL):
            for x in range(CELL):
                wave = math.sin((x + y * .13 + 2.4 * math.sin(y * .075)) * 1.8)
                shade = int(21 * wave) if name == "hair" else -17 if name == "knit" and x % 4 < 2 else 0
                if shade:
                    tile.pixel(x, y, toned((232, 231, 228), shade))
        return tile
    if name.startswith("denim"):
        dye = {"player": (62, 82, 101), "civilian": (105, 91, 74), "officer": (49, 61, 75)}[style]
        tile = Tile(dye, 4, 17)
        for y in range(CELL):
            for x in range(CELL):
                faded = max(0., 1 - abs(x - 60) / 50)
                value = int(11 * faded + 2 * math.sin((x + y) * 1.8))
                # Wrinkles follow the knee, seat and ankle, where fabric compresses.
                for row, amplitude, slope in ((14, 8, .13), (53, 10, -.16), (62, 9, .11),
                                              (98, 9, -.17), (106, 7, .12)):
                    value += int(amplitude * max(0., 1 - abs(y - row - (x - 64) * slope) / 2.7) * faded)
                if min(x, 127 - x) < 4:
                    value -= 14
                tile.pixel(x, y, toned(dye, value))
        if name == "denim_back" and style != "officer":
            for x in range(31, 96):
                bottom = 25 + (32 - abs(x - 64)) // 5
                tile.rect(x, 11, 1, bottom - 11, toned(dye, -8))
                if x % 4 < 2:
                    tile.pixel(x, 11, toned(dye, 22))
                    tile.pixel(x, bottom, toned(dye, 21))
        return tile
    fabric = {"player": (114, 58, 48), "civilian": (153, 124, 81), "officer": (62, 79, 100)}[style]
    tile = Tile(fabric, 5, 23 + CLOTHING_TILES.index(name))
    seam = toned(fabric, -39)
    if style == "player":
        # A leather jacket with a contrast shoulder yoke, topstitching and metal zip.
        tile.rect(0, 0, 128, 25, (123, 68, 53))
        if name != "sleeve":
            for x in range(128):
                y = 22 + min(x, 127 - x) // 5
                tile.rect(x, 20, 1, y - 18, (123, 68, 53))
                tile.rect(x, y, 1, 2, toned(fabric, -23))
                if x % 6 < 4:
                    tile.rect(x, y + 2, 1, 1, (154, 101, 77))
        for x in (9, 116):
            tile.rect(x, 31, 2, 78, (139, 79, 63))
        if name == "front":
            for y in range(19, 105):
                width = max(3, 28 - (y - 19) // 2)
                dye = (152, 146, 129) if y < 25 + (27 - width) // 4 else (195, 183, 158)
                tile.rect(64 - width, y, width * 2, 1, dye)
                tile.rect(62 - width, y, 3, 1, seam)
                tile.rect(64 + width, y, 3, 1, (186, 180, 148))
            for x in (16, 85):
                tile.rect(x, 66, 26, 5, seam)
                tile.rect(x + 2, 66, 22, 1, (204, 142, 103))
        elif name == "back":
            for y in range(42, 94):
                tile.rect(20 + (y - 42) // 6, y, 2, 1, seam)
                tile.rect(106 - (y - 42) // 6, y, 2, 1, seam)
        tile.rect(0, 105, 128, 23, seam)
        for x in range(1, 128, 5):
            tile.rect(x, 106, 2, 22, toned(seam, 15))
    elif style == "civilian":
        # A striped knit pullover. The bands carry through to the sleeves.
        for y in range(0, 128, 37):
            tile.rect(0, y, 128, 10, (81, 112, 105))
            tile.rect(0, y + 10, 128, 3, (223, 211, 169))
            tile.rect(0, y + 18, 128, 3, (137, 98, 65))
            for x in range(0, 128, 9):
                tile.rect(x, y + 27, 2, 2, (211, 180, 124))
                tile.rect(x + 2, y + 29, 2, 2, (211, 180, 124))
        if name != "sleeve":
            for x in range(26, 102):
                y = 9 + (38 - abs(x - 64)) // (2 if name == "front" else 4)
                tile.rect(x, 0, 1, y, (110, 106, 77))
                tile.rect(x, y, 1, 6, (225, 207, 161))
    else:
        # Pressed blue patrol shirt with twin buttoned pockets and a district shield.
        tile.rect(0, 16, 128, 4, toned(fabric, 14))
        if name == "back":
            tile.rect(8, 22, 112, 34, (45, 62, 79))
            lettering(tile, "POLICE", 27, 4, (206, 213, 200))
        elif name == "front":
            tile.rect(62, 11, 4, 105, seam)
            for y in range(38, 119, 17):
                tile.rect(63, y, 3, 3, (174, 168, 151))
            for x in (14, 85):
                tile.rect(x, 51, 29, 28, seam)
                tile.rect(x + 2, 54, 25, 22, fabric)
                tile.rect(x - 1, 48, 31, 7, toned(fabric, 18))
                tile.rect(x + 13, 52, 3, 3, (195, 181, 142))
            tile.rect(93, 29, 13, 12, (230, 187, 100))
            tile.rect(95, 40, 9, 4, (195, 150, 75))
            tile.rect(98, 44, 3, 2, (233, 202, 130))
            for x in range(16, 64):
                y = 8 + (x - 16) // 2
                tile.rect(x, y, 1, 4, seam)
                tile.rect(127 - x, y, 1, 4, seam)
        else:
            for y in (29, 36):
                tile.rect(10, y, 108, 3, (173, 158, 118))
        tile.rect(0, 108, 128, 20, seam)
    # Blended directional folds keep the jacket readable under both sun and shade.
    for y in range(CELL):
        v = y / CELL
        for x in range(CELL):
            u = x / CELL
            fold = math.sin((7 * u + .5 * v + .13 * math.sin(v * 8)) * math.tau) * (2 + 4 * v)
            edge = -10 * (abs(2 * u - 1)**3) - 7 * max(0., (v - .82) * 5)
            offset = (y * CELL + x) * 3
            for c in range(3):
                tile.data[offset + c] = min(255, max(0, round(tile.data[offset + c] + fold + edge)))
    return tile


def bake_tiles(tiles: Sequence[Tile]) -> bytes:
    columns = math.isqrt(len(tiles))
    cell_size = tiles[0].size
    size = cell_size * columns
    pixels = bytearray(size * size * 3)
    for i, tile in enumerate(tiles):
        for row in range(cell_size):
            start = ((i // columns * cell_size + row) * size + i % columns * cell_size) * 3
            pixels[start : start + cell_size * 3] = tile.data[row * cell_size * 3 : (row + 1) * cell_size * 3]
    stride = size * 3
    filtered = b"".join(b"\0" + pixels[i : i + stride] for i in range(0, len(pixels), stride))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">2I5B", size, size, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(filtered, 9))
        + chunk(b"IEND", b"")
    )


@dataclass
class Part:
    name: str
    pivot: Point = (0, 0, 0)
    positions: list[Point] = field(default_factory=list)
    normals: list[Point] = field(default_factory=list)
    colors: list[tuple[int, int, int, int]] = field(default_factory=list)
    uvs: list[UV] = field(default_factory=list)
    indices: list[int] = field(default_factory=list)
    tiles: tuple[str, ...] = TILES
    tile_size: int = CELL

    def face(
        self, points: Sequence[Point], tile: str = "plain", color: Color = WHITE, uv: Sequence[UV] | None = None
    ) -> None:
        a, b, c = points[:3]
        ab, ac = [b[j] - a[j] for j in range(3)], [c[j] - a[j] for j in range(3)]
        nx, ny, nz = (
            ab[1] * ac[2] - ab[2] * ac[1],
            ab[2] * ac[0] - ab[0] * ac[2],
            ab[0] * ac[1] - ab[1] * ac[0],
        )
        length = math.hypot(nx, ny, nz)
        nx, ny, nz = nx / length, ny / length, nz / length
        if uv is None:
            uv = [(0, 0), (1, 0), (1, 1), (0, 1)] if len(points) == 4 else [(0.5, 0.5)] * len(points)
        columns = math.isqrt(len(self.tiles))
        size = self.tile_size * columns
        tile_index = self.tiles.index(tile)
        x0, y0 = self.tile_size * (tile_index % columns) + 1, self.tile_size * (tile_index // columns) + 1
        shade = min(1.0, 0.90 + ny * 0.1 - nx * 0.11 + nz * 0.04)
        red, green, blue = (round(channel * shade) for channel in color)
        tint = red, green, blue, 255
        start = len(self.positions)
        for (x, y, z), (u, v) in zip(points, uv, strict=True):
            self.positions.append((x, y, -z))
            self.normals.append((nx, ny, -nz))
            self.colors.append(tint)
            self.uvs.append(((x0 + u * (self.tile_size - 2)) / size, (y0 + v * (self.tile_size - 2)) / size))
        for i in range(1, len(points) - 1):
            self.indices.extend((start, start + i + 1, start + i))

    def shell(self, rings: Sequence[Sequence[Point]], sides: Sequence[Surface], cap: Surface) -> None:
        self.face(rings[0][::-1], *cap)
        for i, (one, two) in enumerate(pairwise(rings)):
            for j in range(len(one)):
                k = (j + 1) % len(one)
                self.face([two[k], two[j], one[j], one[k]], *sides[i])
        self.face(rings[-1], *cap)

    def box(
        self, center: Point, size: Point, color: Color, tile: str = "plain", front_tile: str | None = None
    ) -> None:
        x, y, z = center
        w, h, d = size
        bottom, top = [rim(x, y + dy, z, w, d) for dy in (-h / 2, h / 2)]
        self.face(bottom[::-1], tile, color)
        for j in range(4):
            k = (j + 1) % 4
            front = j == 1 and front_tile is not None
            self.face(
                [top[k], top[j], bottom[j], bottom[k]],
                front_tile if front_tile and front else tile,
                WHITE if front else color,
            )
        self.face(top, tile, color)

    def post(
        self,
        x: float,
        z: float,
        y0: float,
        y1: float,
        r0: float,
        r1: float,
        color: Color,
        sides: int = 8,
        top_x: float | None = None,
    ) -> None:
        rings = [
            [
                (cx + r * math.cos(-i * math.tau / sides), y, z + r * math.sin(-i * math.tau / sides))
                for i in range(sides)
            ]
            for cx, r, y in [(x, r0, y0), (x if top_x is None else top_x, r1, y1)]
        ]
        self.shell(rings, [("plain", color)], ("plain", color))

    def panel_z(
        self, x: float, y: float, z: float, w: float, h: float, tile: str, color: Color = WHITE
    ) -> None:
        self.face(
            [
                (x + w / 2, y + h / 2, z),
                (x - w / 2, y + h / 2, z),
                (x - w / 2, y - h / 2, z),
                (x + w / 2, y - h / 2, z),
            ],
            tile,
            color,
        )


def rim(x: float, y: float, z: float, w: float, d: float, bevel: float = 0) -> list[Point]:
    a, b = w / 2, d / 2
    corners = [(-a, -b), (-a, b), (a, b), (a, -b)]
    if bevel:
        corners = [
            (-a + bevel, -b),
            (-a, -b + bevel),
            (-a, b - bevel),
            (-a + bevel, b),
            (a - bevel, b),
            (a, b - bevel),
            (a, -b + bevel),
            (a - bevel, -b),
        ]
    return [(x + dx, y, z + dz) for dx, dz in corners]


def export_glb(path: Path, parts: list[Part], atlas: bytes, image_name: str = "city_atlas") -> None:
    binary = bytearray()
    views = []
    accessors = []
    meshes = []
    nodes: list[dict[str, object]] = [{"name": "root", "children": list(range(1, len(parts) + 1))}]

    def view(data: bytes, target: int | None = None) -> int:
        binary.extend(b"\0" * (-len(binary) % 4))
        entry = {"buffer": 0, "byteOffset": len(binary), "byteLength": len(data)}
        if target is not None:
            entry["target"] = target
        views.append(entry)
        binary.extend(data)
        return len(views) - 1

    def accessor(rows: Sequence[Sequence[float]], fmt: str, component: int, kind: str, **kwargs: object) -> int:
        pack = struct.Struct("<" + fmt).pack
        data = b"".join(pack(*row) for row in rows)
        acc = {
            "bufferView": view(data, 34963 if kind == "SCALAR" else 34962),
            "componentType": component,
            "count": len(rows),
            "type": kind,
            **kwargs,
        }
        accessors.append(acc)
        return len(accessors) - 1

    for part in parts:
        assert part.indices and len(part.positions) <= 65536
        pos = accessor(
            part.positions,
            "3f",
            5126,
            "VEC3",
            min=list(map(min, zip(*part.positions))),
            max=list(map(max, zip(*part.positions))),
        )
        norm = accessor(part.normals, "3f", 5126, "VEC3")
        uv = accessor(part.uvs, "2f", 5126, "VEC2")
        color = accessor(part.colors, "4B", 5121, "VEC4", normalized=True)
        idx = accessor([(i,) for i in part.indices], "H", 5123, "SCALAR")
        meshes.append(
            {
                "name": part.name,
                "primitives": [
                    {
                        "attributes": {"POSITION": pos, "NORMAL": norm, "TEXCOORD_0": uv, "COLOR_0": color},
                        "indices": idx,
                        "material": 0,
                    }
                ],
            }
        )
        x, y, z = part.pivot
        nodes.append({"name": part.name, "mesh": len(meshes) - 1, "translation": [x, y, -z]})
    image_view = view(atlas)
    doc = {
        "asset": {"version": "2.0", "generator": "Harbor District procedural art kit"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": nodes,
        "meshes": meshes,
        "bufferViews": views,
        "accessors": accessors,
        "buffers": [{"byteLength": len(binary)}],
        "images": [{"name": image_name, "mimeType": "image/png", "bufferView": image_view}],
        "samplers": [{"magFilter": 9728, "minFilter": 9729, "wrapS": 33071, "wrapT": 33071}],
        "textures": [{"sampler": 0, "source": 0}],
        "materials": [
            {
                "name": "Painted city atlas",
                "pbrMetallicRoughness": {
                    "metallicFactor": 0,
                    "roughnessFactor": 1,
                    "baseColorTexture": {"index": 0},
                },
            }
        ],
    }
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    binary.extend(b"\0" * (-len(binary) % 4))
    chunks = struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(binary), b"BIN\0") + binary
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, len(chunks) + 12) + chunks)


def make_road(kind: str) -> list[Part]:
    part = Part("pavement", tiles=(kind,), tile_size=ROAD_PIXELS)

    def textured(points: list[Point], color: Color = WHITE) -> None:
        part.face(points, kind, color, [((x + 4) / 8, (4 - z) / 8) for x, y, z in points])

    def sidewalk(lower: list[UV], upper: list[UV]) -> None:
        # Clockwise in XZ gives an upward-facing normal in the engine.
        if sum(x * upper[(i + 1) % len(upper)][1] - z * upper[(i + 1) % len(upper)][0]
               for i, (x, z) in enumerate(upper)) > 0:
            lower.reverse()
            upper.reverse()
        textured([(x, .10, z) for x, z in upper])
        for i, (x, z) in enumerate(lower):
            j = (i + 1) % len(lower)
            nx, nz = lower[j]
            # Tile ends and the internal edges of the curve strips have no exposed face.
            if abs(road_curb_distance(kind, (x + nx) / 2, (z + nz) / 2)) > .045:
                continue
            ax, az = upper[i]
            bx, bz = upper[j]
            textured([(nx, .055, nz), (x, .055, z), (x, 0, z), (nx, 0, nz)], (188, 181, 167))
            textured([(bx, .10, bz), (ax, .10, az), (x, .055, z), (nx, .055, nz)])

    textured([(-4, 0, -4), (-4, 0, 4), (4, 0, 4), (4, 0, -4)])
    if kind == "straight":
        def strip(edge: float, sign: int) -> list[UV]:
            return [(sign * edge, -4), (sign * edge, 4), (sign * 4., 4), (sign * 4., -4)]

        for sign in (-1, 1):
            sidewalk(strip(3.10, sign), strip(3.155, sign))
    elif kind in ("intersection", "tee"):
        def island(edge: float, sx: int, sz: int) -> list[UV]:
            radius = 3.44 - edge
            arc = [(3.44 - radius * math.cos(i * math.pi / 8), 3.44 - radius * math.sin(i * math.pi / 8))
                   for i in range(5)]
            return [(sx * x, sz * z) for x, z in [(4., 4.), (edge, 4.), *arc, (4., edge)]]

        for sx in (-1, 1):
            for sz in ((-1, 1) if kind == "intersection" else (1,)):
                sidewalk(island(3.10, sx, sz), island(3.155, sx, sz))
        if kind == "tee":
            sidewalk([(-4, -4), (-4, -3.10), (4, -3.10), (4, -4)],
                     [(-4, -4), (-4, -3.155), (4, -3.155), (4, -4)])
    else:
        def corner(radius: float, angle: float) -> UV:
            return (4 - radius * math.cos(angle), 4 - radius * math.sin(angle))

        for j in range(20):
            a, b = math.pi * j / 40, math.pi * (j + 1) / 40
            outer_a = corner(8 / max(math.cos(a), math.sin(a)), a)
            outer_b = corner(8 / max(math.cos(b), math.sin(b)), b)
            sidewalk([(4, 4), corner(.90, a), corner(.90, b)], [(4, 4), corner(.845, a), corner(.845, b)])
            sidewalk([corner(7.10, a), outer_a, outer_b, corner(7.10, b)],
                     [corner(7.155, a), outer_a, outer_b, corner(7.155, b)])
    return [part]


def make_building(style: str) -> list[Part]:
    house = Part("building")
    width, depth, height, facade, sign = {
        "brick": (6.7, 6.2, 7.6, "brick", "house_sign"),
        "concrete": (6.9, 6.3, 4.9, "store", "shop_sign"),
        "tower": (6.3, 6.1, 12.2, "concrete", "office_sign"),
    }[style]
    roof = (83, 87, 86)
    ledge = (185, 174, 150)
    house.shell([rim(0, y, 0, width, depth) for y in (0, height)], [(facade, WHITE)], ("plain", roof))
    house.box((0, 0.09, 0), (width + 0.14, 0.18, depth + 0.14), (134, 129, 117))
    house.box((0, height - 0.12, 0), (width + 0.18, 0.24, depth + 0.18), ledge)
    house.box((0, height + 0.12, 0), (width - 0.20, 0.25, depth - 0.2), roof)
    front = depth / 2
    if style == "concrete":
        # Raised storefront lettering and a corrugated repair bay.
        house.box((0, 3.2, front + 0.1), (width * 0.83, 0.78, 0.22), (102, 71, 59), front_tile=sign)
        house.panel_z(-1.9, 1.32, front + 0.03, 1.88, 2.34, "shutter")
        for i in range(9):
            house.box(
                (-0.35 + i * 0.36, 2.65, front + 0.27),
                (0.36, 0.15, 0.52),
                (194, 102, 76) if i % 2 == 0 else (223, 203, 168),
            )
        house.box((-1.6, height + 0.61, -1.1), (1.8, 1.0, 1.25), (145, 151, 138), "shutter")
        for x in (0.9, 1.8):
            house.post(x, -0.9, height + 0.22, height + 0.85, 0.27, 0.21, (157, 153, 136))
    elif style == "brick":
        # Three fire-escape landings; open horizontal rails preserve the silhouette.
        for index in range(3):
            level = 2.25 + 1.79 * index
            house.box((-1.5, level, front + 0.33), (1.95, 0.12, 0.72), (67, 76, 74))
            house.box((-1.5, level + 0.55, front + 0.65), (1.95, 0.08, 0.07), (75, 82, 76))
            for x in (-2.42, -1.55, -0.58):
                house.box((x, level + 0.28, front + 0.65), (0.055, 0.55, 0.07), (68, 75, 70))
        house.box((1.3, 2.7, front + 0.10), (2.0, 0.57, 0.25), (170, 157, 128), front_tile=sign)
        for x in (-1.85, 1.65):
            house.box((x, height + 0.63, -1.35), (0.58, 1.23, 0.62), (134, 91, 76))
            house.box((x, height + 1.24, -1.35), (0.71, 0.13, 0.73), (169, 146, 117))
    else:
        for level in (3.6, 7.7):
            house.box((0, level, 0), (width + 0.09, 0.20, depth + 0.09), ledge)
        house.box((0, height + 0.68, -0.32), (3.05, 1.0, 2.50), (144, 145, 130), "shutter")
        house.box((0, height + 1.22, -0.32), (3.20, 0.15, 2.62), ledge)
        house.post(0.55, -0.4, height + 1.28, height + 3.1, 0.07, 0.025, (112, 120, 119))
        house.box((1.6, 3.2, front + 0.10), (2.0, 1.0, 0.25), (91, 108, 104), front_tile=sign)
    if style != "concrete":
        x = 1.3 if style == "brick" else 0
        house.box((x, 1.14, front + 0.075), (1.45, 2.22, 0.16), (72, 73, 69), front_tile="glass")
        house.box((x, 2.29, front + 0.26), (1.85, 0.15, 0.54), ledge)
    return [house]


def wheel(part_name: str, x: float, z: float) -> Part:
    part = Part(part_name, (x, 0.34, z))
    rubber = (47, 47, 46)
    alloy = (177, 182, 170)
    hub = (104, 111, 111)

    def ring(side: float, radius: float) -> list[Point]:
        return [
            (side, radius * math.cos(math.tau * i / 12), radius * math.sin(math.tau * i / 12))
            for i in range(12)
        ]

    rings = [ring(side, r) for side, r in [(-0.125, 0.29), (-0.09, 0.34), (0.09, 0.34), (0.125, 0.29)]]
    # Each radial band owns its triangles, so a distant wheel has no overlapping caps.
    for a, b in pairwise(rings):
        for i in range(12):
            k = (i + 1) % 12
            part.face([b[k], b[i], a[i], a[k]], color=rubber)
    side = 0.125 if x > 0 else -0.125
    inner, outer, wall = ring(side, 0.088), ring(side, 0.205), ring(side, 0.29)
    direction = 1 if x > 0 else -1
    part.face(ring(-side, 0.29)[::-direction], color=rubber)
    for i in range(12):
        k = (i + 1) % 12
        part.face([outer[i], wall[i], wall[k], outer[k]][::direction], color=rubber)
        pts = [inner[i], outer[i], outer[k], inner[k]]
        part.face(pts[::direction], color=hub if i % 3 == 0 else alloy)
    part.face(inner[::direction], color=(188, 176, 139))
    return part


def make_vehicle(style: str) -> list[Part]:
    body = Part("body")
    paint = {"car": (167, 88, 65), "cruiser": (53, 73, 80), "coupe": (94, 147, 143), "van": (213, 185, 125)}[
        style
    ]
    trim = (62, 69, 68)
    chrome = (164, 171, 162)
    chassis = [
        rim(0, y, 0, w, d, b)
        for y, w, d, b in [
            (0.30, 1.62, 3.89, 0.22),
            (0.43, 1.80, 4.10, 0.20),
            (0.68, 1.83, 4.06, 0.18),
            (0.78, 1.73, 3.91, 0.19),
        ]
    ]
    body.shell(chassis, [("plain", trim), ("paint", paint), ("paint", paint)], ("paint", paint))
    van = style == "van"
    roof_y = 1.88 if van else (1.27 if style == "coupe" else 1.42)
    cab_bottom = rim(0, 0.78, -0.30 if van else -0.13, 1.66, 3.22 if van else 2.48)
    cab_top = rim(0, roof_y, -0.49 if van else -0.16, 1.55 if van else 1.31, 2.72 if van else 1.39)
    # Tessellate the frame and glazing together to avoid coplanar overlays.
    def pane(points: list[Point], u: float, v: float) -> Point:
        top, bottom = (points[0], points[1]), (points[3], points[2])
        x, y, z = (
            (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v for a, b, c, d in zip(*top, *bottom)
        )
        return x, y, z

    for i in range(4):
        j = (i + 1) % 4
        pts = [cab_top[j], cab_top[i], cab_bottom[i], cab_bottom[j]]
        bounds = [(0.045, 0.955)] if i % 2 else [(0.055, 0.46), (0.53, 0.945)]
        if van and i in (0, 2):
            bounds = [(0.035, 0.35)] if i == 0 else [(0.65, 0.965)]
        cuts = [0.0, *[u for interval in bounds for u in interval], 1.0]
        for left, right in pairwise(cuts):
            for top, bottom in ((0.0, 0.10), (0.10, 0.86), (0.86, 1.0)):
                glass = top == 0.10 and (left, right) in bounds
                body.face(
                    [pane(pts, left, top), pane(pts, right, top), pane(pts, right, bottom), pane(pts, left, bottom)],
                    "glass" if glass else "paint",
                    WHITE if glass else paint,
                )
    body.face(cab_top, "paint", paint)
    rear, front = -2.06, 2.06
    body.box((0, 0.39, front), (1.66, 0.15, 0.11), chrome)
    body.box((0, 0.39, rear), (1.65, 0.15, 0.11), chrome)
    body.box((0, 0.60, front - 0.02), (0.69, 0.145, 0.10), trim, "shutter")
    body.box((0, 0.49, rear), (0.40, 0.15, 0.065), (219, 197, 136))
    for s in (-1, 1):
        body.box((s * 0.63, 0.62, front - 0.03), (0.36, 0.16, 0.095), (239, 218, 162))
        body.box((s * 0.70, 0.63, rear + 0.016), (0.30, 0.13, 0.08), (190, 80, 60))
        body.box((s * 0.938, 0.87, 0.59), (0.18, 0.12, 0.20), paint)
        for z in (-0.67, 0.32):
            body.box((s * 0.907, 0.70, z), (0.032, 0.045, 0.21), chrome)
        if style == "cruiser":
            # A compact cream door panel and visibly contrasting roof lights.
            sign_z = 0.01
            points = [
                (s * 0.928, 0.71, sign_z + s * 0.74),
                (s * 0.928, 0.71, sign_z - s * 0.74),
                (s * 0.928, 0.36, sign_z - s * 0.74),
                (s * 0.928, 0.36, sign_z + s * 0.74),
            ]
            body.face([points[1], points[0], points[3], points[2]], "police")
    parts = [body]
    if style == "cruiser":
        body.box((0, roof_y + 0.045, -0.08), (1.10, 0.08, 0.24), trim)
        body.box((0, roof_y + 0.13, -0.08), (0.33, 0.13, 0.21), (210, 201, 174))
        for name, x, color in [("beacon_l", -0.36, (245, 74, 60)), ("beacon_r", 0.36, (77, 158, 241))]:
            beacon = Part(name, (x, roof_y + 0.13, -0.08))
            beacon.box((0, 0, 0), (0.33, 0.13, 0.21), color)
            parts.append(beacon)
    elif van:
        for z in (-1.27, 0.39):
            body.box((0, roof_y + 0.07, z), (1.60, 0.12, 0.095), trim)
    return parts + [
        wheel(f"wheel_{axle}{side}", x, z)
        for axle, z in (("f", 1.28), ("r", -1.28))
        for side, x in (("l", -0.87), ("r", 0.87))
    ]


def oval(x: float, y: float, z: float, w: float, d: float, shape: float = 1., n: int = 16) -> list[Point]:
    """Horizontal cross-section. A smaller exponent gives fabric a rounded rectangular profile."""
    ring = []
    for i in range(n):
        a = i * math.tau / n
        sx, cz = math.sin(a), math.cos(a)
        ring.append((x + math.copysign(abs(sx) ** shape, sx) * w / 2, y,
                     z + math.copysign(abs(cz) ** shape, cz) * d / 2))
    return ring


def loft(part: Part, rings: Sequence[list[Point]], color: Color, finish: str = "plain") -> None:
    """Skin a stack of body sections, interpolating normals across each curved surface."""
    count = len(rings[0])
    ys = [p[1] for ring in rings for p in ring]
    bottom, height = min(ys), max(ys) - min(ys)
    xs = [p[0] for ring in rings for p in ring]
    left, width = min(xs), max(xs) - min(xs)
    shade_color = WHITE if finish in ("coat", "sleeve", "denim") else color
    normals: list[list[Point]] = []
    for i, ring in enumerate(rings):
        row = []
        below, above = rings[max(0, i - 1)], rings[min(len(rings) - 1, i + 1)]
        for j in range(count):
            ax, ay, az = (u - v for u, v in zip(ring[(j + 1) % count], ring[(j - 1) % count]))
            bx, by, bz = (u - v for u, v in zip(above[j], below[j]))
            nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
            length = math.hypot(nx, ny, nz) or 1.
            row.append((nx / length, ny / length, nz / length))
        normals.append(row)
    part.face(rings[0][::-1], color=color)
    for i in range(len(rings) - 1):
        for j in range(count):
            k = (j + 1) % count
            corners = [(i + 1, k), (i + 1, j), (i, j), (i, k)]
            pts = [rings[r][t] for r, t in corners]
            angle = (j + .5) * math.tau / count
            if finish == "coat":
                tile = ("front" if math.cos(angle) > .32 else "back" if math.cos(angle) < -.32 else "sleeve")
            elif finish == "denim":
                tile = "denim_front" if math.cos(angle) >= 0 else "denim_back"
            else:
                tile = finish
            if tile in ("front", "back", "denim_front", "denim_back"):
                us = [(x - left) / width for x, y, z in pts]
                if tile in ("front", "denim_front"):
                    us = [1 - u for u in us]
            else:
                us = [(j + 1) / count, j / count, j / count, (j + 1) / count]
            uvs = [(u, 1 - (p[1] - bottom) / height) for u, p in zip(us, pts)]
            index = len(part.positions)
            part.face(pts, tile, shade_color, uvs)
            for offset, (r, t) in enumerate(corners):
                nx, ny, nz = normals[r][t]
                part.normals[index + offset] = (nx, ny, -nz)
                shade = .94 + .035 * ny - .025 * nx
                red, green, blue = shade_color
                part.colors[index + offset] = (round(red * shade), round(green * shade), round(blue * shade), 255)
    part.face(rings[-1], color=color)


def oval_detail(part: Part, center: Point, size: Point, color: Color, finish: str = "plain") -> None:
    """Rounded volume for a lip, ear, thumb, or clothing detail."""
    x, y, z = center
    w, h, d = size
    loft(part, [oval(x, y + dy * h, z, w * r, d * r, n=10)
                for dy, r in ((-.5, .22), (-.30, .80), (0, 1.), (.33, .75), (.5, .20))], color, finish)


def make_person(style: str) -> list[Part]:
    player, officer = style == "player", style == "officer"
    skin, hair, coat, pants = {
        "player": ((183, 130, 99), (54, 41, 35), (120, 66, 50), (68, 84, 101)),
        "civilian": ((148, 99, 77), (57, 42, 36), (156, 126, 79), (103, 89, 74)),
        "officer": ((203, 158, 122), (78, 58, 42), (62, 79, 100), (50, 61, 74)),
    }[style]
    torso = Part("torso", (0, .87, 0), tiles=CLOTHING_TILES)
    # The jacket narrows below the ribs and rolls over the shoulder into the collar.
    width_scale = .94 if style == "civilian" else 1.
    torso_rings = [oval(0, y, z, w * width_scale, d, .78) for y, z, w, d in (
        (-.025, -.006, .349, .224), (.010, -.003, .384, .250), (.071, -.012, .372, .247),
        (.136, -.009, .342, .230), (.237, -.009, .388, .258), (.350, .002, .444, .285),
        (.423, .009, .474, .280), (.463, -.006, .494, .251), (.494, -.012, .462, .218),
        (.529, -.009, .356, .193), (.552, -.006, .265, .178), (.577, 0, .177, .157))]
    loft(torso, torso_rings, coat, "coat")
    collar = [oval(0, y, -.003, w, d, .84) for y, w, d in ((.532, .226, .191), (.553, .224, .185), (.586, .163, .15))]
    if not officer:
        # A knit collar stands higher at the back and opens toward the throat.
        collar[-1] = [(x, y - .035 * max(0., z / .075), z) for x, y, z in collar[-1]]
    loft(torso, collar, toned(coat, -26), "knit")
    waist = [oval(0, y, -.007, w, d, .8) for y, w, d in ((-.043, .348, .215), (-.025, .363, .232), (.013, .371, .244))]
    loft(torso, waist, (61, 55, 46) if officer else toned(coat, -25), "knit")
    if officer:
        torso.box((0, -.008, .122), (.062, .039, .017), (158, 154, 135))
        for hip_side in (-1, 1):
            oval_detail(torso, (hip_side * .169, -.003, -.016), (.071, .105, .109), (49, 50, 50), "leather")
    elif player:
        # A courier sling follows the jacket around the shoulder and across the back.
        strap_back = [(-.135, .545, -.015), (-.147, .512, -.094), (-.126, .427, -.132),
                      (-.087, .34, -.147), (-.037, .245, -.145), (.029, .14, -.136),
                      (.085, .070, -.135), (.103, .042, -.161)]
        strap_front = [(-.135, .545, -.015), (-.139, .535, .060), (-.129, .485, .097),
                       (-.106, .420, .143), (-.060, .330, .149), (0, .220, .128),
                       (.079, .095, .115), (.132, .030, .095), (.187, -.023, .012)]
        for path in (strap_back, strap_front):
            for p, q in pairwise(path):
                x, y, z = p
                xx, yy, zz = q
                ribbon = [(x - .018, y, z), (x + .018, y, z), (xx + .018, yy, zz), (xx - .018, yy, zz)]
                torso.face(ribbon if path is strap_back else ribbon[::-1], "leather", (68, 66, 54))
        torso.box((-.052, .272, -.153), (.046, .037, .012), (149, 136, 108))
        bag = [oval(.112, y, -.111, w, d, .42, n=12) for y, w, d in
               ((-.118, .173, .078), (-.096, .203, .095), (.043, .204, .094), (.064, .178, .08))]
        loft(torso, bag, (69, 82, 73), "leather")
        torso.box((.112, .020, -.16), (.168, .075, .012), (80, 95, 81), "leather")
        torso.box((.112, -.009, -.170), (.027, .027, .014), (157, 145, 116))
    head = Part("head", (0, 1.45, 0), tiles=CLOTHING_TILES)
    loft(head, [oval(0, y, z, w, d) for y, z, w, d in ((-.040, -.010, .128, .130), (.030, -.003, .130, .132),
                                                (.074, .014, .141, .143), (.104, .020, .119, .115))], skin)
    # The jaw narrows toward a projected chin; the brow sits forward of the temples.
    face_profile = ((.071, .039, .076, .098), (.083, .027, .133, .143), (.108, .014, .169, .173),
             (.143, .008, .194, .197), (.178, .007, .212, .207), (.203, .005, .212, .200),
             (.221, .003, .217, .215), (.254, -.002, .222, .220), (.290, -.010, .195, .201),
             (.315, -.014, .138, .148), (.327, -.016, .080, .082))
    face = [oval(0, y, z, w, d, .84) for y, z, w, d in face_profile]
    loft(head, face, skin)
    for sign in (-1, 1):
        oval_detail(head, (sign * .105, .170, -.008), (.037, .064, .045), toned(skin, -6))
        oval_detail(head, (sign * .119, .170, -.007), (.011, .037, .023), toned(skin, -30))
        oval_detail(head, (sign * .046, .195, .104), (.050, .013, .010), (196, 175, 151))
        oval_detail(head, (sign * .046, .196, .110), (.017, .012, .005), (65, 56, 47))
        oval_detail(head, (sign * .047, .210, .105), (.057, .010, .009), hair)
    nose = [oval(0, y, z, w, d, n=10) for y, z, w, d in
            ((.152, .108, .034, .017), (.161, .122, .045, .032), (.171, .128, .030, .028), (.208, .106, .020, .016))]
    loft(head, nose, toned(skin, 2))
    oval_detail(head, (0, .128, .110), (.065, .008, .009), toned(skin, -30))
    oval_detail(head, (0, .120, .109), (.049, .010, .009), toned(skin, -8))
    # A sloping hairline covers the nape behind the ears. The crown sweeps off-center.
    hair_rings: list[list[Point]] = []
    for rise, thickness in ((0., .002), (.014, .006), (.034, .010)):
        hairline = []
        for i in range(24):
            angle = i * math.tau / 24
            sin_a, cos_a = math.sin(angle), math.cos(angle)
            y = .116 + .119 * ((1 + cos_a) * .5) ** 1.25 + .007 * math.sin(i * .8) + rise
            lower_face, upper_face = next((a, b) for a, b in pairwise(face_profile) if a[0] <= y <= b[0])
            t = (y - lower_face[0]) / (upper_face[0] - lower_face[0])
            z, width, depth = (a + (b - a) * t for a, b in zip(lower_face[1:], upper_face[1:]))
            hairline.append((math.copysign(abs(sin_a) ** .84, sin_a) * (width / 2 + thickness), y,
                             z + math.copysign(abs(cos_a) ** .84, cos_a) * (depth / 2 + thickness)))
        hair_rings.append(hairline)
    loft(head, hair_rings[:2], toned(hair, 18), "hair")
    hair_rings = [*hair_rings[1:], oval(0, .275, -.008, .230, .229, .86, n=24),
                  oval(.007, .306, -.009, .216, .201, .90, n=24),
                  oval(.014, .330, -.010, .163, .154, n=24), oval(.018, .341, -.008, .088, .093, n=24)]
    loft(head, hair_rings, hair, "hair")
    for sign in (-1, 1):
        oval_detail(head, (sign * .103, .197, .040), (.021, .052, .028), hair, "hair")
    if officer:
        cap = [oval(0, y, z, w, d, .83) for y, z, w, d in ((.260, 0, .230, .237), (.277, .005, .245, .24),
               (.293, .002, .263, .251), (.321, .004, .244, .230), (.346, .006, .184, .173))]
        loft(head, cap, coat, "leather")
        loft(head, [oval(0, .259, .106, .234, .135, .82), oval(0, .269, .103, .235, .139, .82)], (48, 51, 52), "leather")
        oval_detail(head, (0, .291, .127), (.034, .035, .008), (188, 166, 110))
    elif style == "civilian":
        oval_detail(head, (0, .226, -.137), (.138, .130, .111), toned(hair, -5), "hair")
        oval_detail(head, (0, .242, -.107), (.106, .074, .062), (106, 73, 53), "knit")
    else:
        loft(head, [oval(-.018, y, z, w, d, n=12) for y, z, w, d in
                   ((.242, .077, .118, .061), (.262, .077, .162, .083), (.288, .063, .165, .087),
                    (.314, .041, .139, .070), (.329, .022, .091, .058))], toned(hair, 5), "hair")

    parts = [torso, head]
    for sign, side in ((-1, "l"), (1, "r")):
        arm = Part("arm_" + side, (sign * .249, 1.373, 0), tiles=CLOTHING_TILES)
        sleeve = [oval(sign * x, y, z, w, d, .87) for x, y, z, w, d in (
            (.022, -.477, .043, .101, .103), (.027, -.451, .042, .114, .114), (.031, -.420, .036, .128, .126),
            (.034, -.358, .016, .118, .124), (.039, -.279, -.021, .140, .142),
            (.036, -.241, -.023, .129, .135), (.030, -.187, -.019, .143, .158),
            (.014, -.116, -.013, .154, .170), (-.008, -.053, -.008, .165, .175),
            (-.024, -.011, -.006, .159, .166), (-.043, .013, -.005, .119, .133), (-.057, .026, -.008, .081, .090))]
        loft(arm, sleeve, coat, "sleeve")
        loft(arm, [oval(sign * .022, y, .042, w, d, .8) for y, w, d in
                  ((-.491, .097, .097), (-.483, .105, .105), (-.449, .112, .112))], toned(coat, -28), "knit")
        fist = [oval(sign * x, y, z, w, d, .83) for x, y, z, w, d in
                ((.015, -.617, .061, .058, .076), (.017, -.601, .058, .087, .101),
                 (.021, -.554, .051, .101, .119), (.022, -.515, .046, .094, .108), (.022, -.477, .044, .077, .083))]
        loft(arm, fist, skin)
        oval_detail(arm, (-sign * .019, -.551, .080), (.042, .075, .057), toned(skin, -4))
        leg = Part("leg_" + side, (sign * .105, .87, 0), tiles=CLOTHING_TILES)
        jeans = [oval(sign * x, y, z, w, d, .85) for x, y, z, w, d in (
            (.014, -.760, -.012, .133, .153), (.014, -.733, -.009, .158, .167), (.008, -.699, -.005, .144, .148),
            (.007, -.642, -.010, .133, .144), (.006, -.547, -.012, .148, .173), (.002, -.466, .005, .150, .184),
            (.002, -.429, .016, .158, .192), (.001, -.397, .024, .152, .179), (.002, -.352, .025, .157, .182),
            (.004, -.271, .015, .170, .201), (.005, -.177, -.002, .188, .227), (.004, -.085, -.009, .202, .244),
            (.001, -.022, -.009, .183, .235), (0, .020, -.003, .168, .211))]
        loft(leg, jeans, pants, "denim")
        # Separate welt, outsole, heel counter, tongue and three lace bridges.
        sole = (179, 169, 143) if player else (85, 77, 66) if officer else (145, 137, 114)
        shoe = (77, 68, 58) if player else (49, 53, 53) if officer else (125, 94, 66)
        foot = [oval(sign * .014, y, z, w, d, .70) for y, z, w, d in
                ((-.870, .044, .143, .272), (-.861, .048, .169, .286), (-.835, .049, .171, .290),
                 (-.826, .048, .165, .282))]
        loft(leg, foot, sole, "knit")
        upper = [oval(sign * .014, y, z, w, d, .77) for y, z, w, d in
                 ((-.834, .049, .165, .283), (-.806, .050, .169, .279), (-.784, .040, .154, .252),
                  (-.763, .014, .138, .202), (-.715, -.019, .122, .149))]
        loft(leg, upper, shoe, "leather")
        if not officer:
            leg.box((sign * .014, -.776, -.085), (.071, .061, .019), toned(shoe, 22), "leather")
            for j in range(3):
                oval_detail(leg, (sign * .014, -.739 - j * .014, .087 + j * .017),
                            (.084 - j * .007, .010, .014), sole)
        parts.extend([arm, leg])
    return parts


def make_lamp() -> list[Part]:
    lamp = Part("fixture")
    iron = (80, 95, 93)
    lamp.post(0, 0, 0, 0.17, 0.32, 0.28, (129, 133, 122))
    lamp.post(0, 0, 0.16, 0.69, 0.21, 0.135, iron)
    lamp.post(0, 0, 0.64, 4.8, 0.105, 0.067, iron)
    lamp.post(0, 0, 4.78, 5.12, 0.073, 0.068, iron, top_x=0.26)
    lamp.box((0.54, 5.09, 0), (0.67, 0.11, 0.13), iron)
    lamp.box((0.98, 5.045, 0), (0.55, 0.15, 0.36), (96, 102, 96))
    lamp.box((0.98, 4.96, 0), (0.47, 0.046, 0.28), (255, 218, 157))
    return [lamp]


def make_hydrant() -> list[Part]:
    prop = Part("casting")
    iron = (169, 80, 57)
    prop.post(0, 0, 0, 0.09, 0.216, 0.216, (121, 104, 82))
    prop.post(0, 0, 0.08, 0.54, 0.146, 0.163, iron)
    prop.post(0, 0, 0.52, 0.61, 0.191, 0.183, (198, 111, 68))
    prop.post(0, 0, 0.59, 0.753, 0.171, 0.083, iron)
    prop.post(0, 0, 0.74, 0.801, 0.071, 0.060, (199, 148, 87), 6)
    prop.box((0, 0.35, 0.052), (0.45, 0.16, 0.19), iron)
    for x in (-0.23, 0.23):
        prop.box((x, 0.35, 0.052), (0.060, 0.195, 0.216), (212, 167, 98))
    return [prop]


def make_pistol() -> list[Part]:
    # Original fictional sidearm. Origin is the grip for attachment to the hand.
    prop = Part("frame")
    prop.shell(
        [
            rim(0, y, z, w, d, 0.01)
            for y, z, w, d in [
                (-0.081, -0.017, 0.053, 0.067),
                (0.003, -0.001, 0.057, 0.072),
                (0.047, 0, 0.054, 0.066),
            ]
        ],
        [("upholstery", (96, 81, 69))] * 2,
        ("plain", (68, 68, 65)),
    )
    prop.box((0, 0.055, 0.066), (0.066, 0.056, 0.202), (84, 94, 94))
    prop.box((0, 0.088, 0.070), (0.060, 0.032, 0.208), (127, 138, 135), "paint")
    prop.box((0, 0.109, 0.147), (0.015, 0.011, 0.027), (196, 157, 101))
    return [prop]


def make_planting_bed() -> list[Part]:
    bed = Part("planting_bed")
    bottom = rim(0, -.05, 0, 4.9, 3.1, .32)
    curb = rim(0, .11, 0, 4.9, 3.1, .32)
    soil = rim(0, .08, 0, 4.58, 2.78, .28)
    for i in range(len(curb)):
        j = (i + 1) % len(curb)
        bed.face([curb[j], curb[i], bottom[i], bottom[j]], color=(154, 144, 127))
        bed.face([curb[i], curb[j], soil[j], soil[i]], color=(185, 173, 147))
    bed.face(soil, color=(82, 68, 56))
    return [bed]


# These are the offline inputs for a complete game build. Keep their credits
# with exported copies, including when --output points outside the example.
MODEL_PACKS = {
    "CITY.md": ("building_brick", "building_concrete", "building_tower", "building_pizzeria",
                "building_diner", "streetlamp"),
    "VEHICLES.md": ("car", "coupe", "van", "cruiser"),
    "PARK.md": ("street_tree", "park_shrub"),
    "QUAY.md": ("cargo_container", "dumpster"),
}


def generate(output: Path) -> None:
    sources = Path(__file__).with_name("third_party")
    bundled = sources.is_dir() or Path(__file__).with_name("city.py").is_file()
    inputs = {}
    credits = []
    if bundled:
        for credit, names in MODEL_PACKS.items():
            credits.append((sources / credit).read_text(encoding="utf-8").strip())
            for name in names:
                inputs[name] = (sources / "models" / (name + ".glb")).read_bytes()

    output.mkdir(parents=True, exist_ok=True)
    atlas = bake_tiles([make_tile(name, i) for i, name in enumerate(TILES)])
    (output / "city_atlas.png").write_bytes(atlas)
    models = {"road_" + kind: make_road(kind) for kind in ("straight", "intersection", "corner", "tee")}
    models.update(hydrant=make_hydrant(), pistol=make_pistol())
    if bundled:
        models["planting_bed"] = make_planting_bed()
        palm_module = import_module(".generate_palms", __package__) if __package__ else import_module("generate_palms")
        palm_module.generate(output)
        for name, data in inputs.items():
            (output / (name + ".glb")).write_bytes(data)
        notice = ("# Port Calder asset credits\n\n"
                  "These credits accompany the GLBs in this directory. Paths beginning with "
                  "`models/` refer to the rebuild inputs in the example's `third_party/` directory.")
        (output / "ASSET_CREDITS.md").write_bytes(("\n\n".join([notice, *credits]) + "\n").encode("utf-8"))
    else:
        # The original procedural kit also works when this script is used alone.
        models.update({"building_" + kind: make_building(kind) for kind in ("brick", "concrete", "tower")})
        models.update({kind: make_vehicle(kind) for kind in ("car", "coupe", "van", "cruiser")})
        models["streetlamp"] = make_lamp()
    for name, parts in models.items():
        if name.startswith("road_"):
            kind = name.removeprefix("road_")
            surface = bake_tiles([road_tile(kind, TILES.index(kind), ROAD_PIXELS)])
            export_glb(output / (name + ".glb"), parts, surface, image_name=name + "_surface")
        else:
            export_glb(output / (name + ".glb"), parts, atlas)
    people = ("player", "civilian", "officer")
    for name in people:
        clothing = bake_tiles([clothing_tile(name, tile) for tile in CLOTHING_TILES])
        image_name = name + "_outfit"
        (output / (image_name + ".png")).write_bytes(clothing)
        export_glb(output / (name + ".glb"), make_person(name), clothing, image_name=image_name)


def build_all(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    # The game may still be reading the previous build. Swap individual finished
    # files only after all generators succeed, keeping partially written GLBs out of play.
    with TemporaryDirectory(dir=output.parent) as staging:
        work = Path(staging)
        generate(work)
        for sibling, function in (("generate_district", "generate"), ("generate_hud", "generate_hud_type")):
            if Path(__file__).with_name(sibling + ".py").is_file():
                prefix = "." if __package__ else ""
                getattr(import_module(prefix + sibling, package=__package__), function)(work)
        for source in work.rglob("*"):
            if source.is_file():
                target = output / source.relative_to(work)
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.is_file() or not filecmp.cmp(source, target, shallow=False):
                    source.replace(target)
    print(f"Built Port Calder assets in {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("assets"))
    build_all(parser.parse_args().output)
