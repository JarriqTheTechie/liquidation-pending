"""Hand-shaped botanical cutouts and bark, stone and humus for Alderwatch."""

from __future__ import annotations

from functools import cache
from math import ceil, cos, exp, floor, hypot, pi, sin
from pathlib import Path
from random import Random
from struct import pack
from zlib import compress, crc32

from engine.assets import TextureData, load_png

type Point = tuple[float, float]
type RGB = tuple[int, int, int]

CELL = 128
_CLOSE_TILE = 512
_ATLAS_PATH = Path(__file__).with_name("assets") / "woodland-atlas.png"


def _tint(color: RGB, value: float) -> RGB:
    k = round(value)
    return (
        max(0, min(255, color[0] + k)),
        max(0, min(255, color[1] + k)),
        max(0, min(255, color[2] + k)),
    )


class _Tile:
    def __init__(self, transparent_color: RGB = (65, 89, 52), size: int = CELL) -> None:
        self.size = size
        self.rgba = bytearray(bytes((*transparent_color, 0)) * size**2)

    def pixel(self, x: int, y: int, rgb: RGB) -> None:
        if 0 <= x < self.size and 0 <= y < self.size:
            offset = 4 * (y * self.size + x)
            self.rgba[offset : offset + 4] = bytes((*rgb, 255))

    def polygon(self, points: tuple[Point, ...], rgb: RGB) -> None:
        """Fill between pairs of crossings at pixel centers, including clipped polygons."""
        if self.size != CELL:
            scale = self.size / CELL
            points = tuple((x * scale, y * scale) for x, y in points)
        color = bytes((*rgb, 255))
        top = max(0, ceil(min(y for _, y in points) - 0.5))
        bottom = min(self.size, ceil(max(y for _, y in points) - 0.5))
        for y in range(top, bottom):
            scan = y + 0.5
            intersections = sorted(
                x + (scan - z) * (b - x) / (c - z)
                for (x, z), (b, c) in zip(points, (*points[1:], points[0]), strict=True)
                if (z <= scan < c or c <= scan < z)
            )
            for left, right in zip(
                intersections[::2], intersections[1::2], strict=True
            ):
                start = max(0, ceil(left - 0.5))
                end = min(self.size, ceil(right - 0.5))
                if end > start:
                    offset = 4 * (self.size * y + start)
                    self.rgba[offset : offset + 4 * (end - start)] = color * (
                        end - start
                    )

    def stroke(self, a: Point, b: Point, base: float, tip: float, rgb: RGB) -> None:
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = hypot(dx, dy)
        if length < 0.01:
            return
        nx, ny = -dy / length, dx / length
        self.polygon(
            (
                (a[0] + nx * base, a[1] + ny * base),
                (b[0] + nx * tip, b[1] + ny * tip),
                (b[0] - nx * tip, b[1] - ny * tip),
                (a[0] - nx * base, a[1] - ny * base),
            ),
            rgb,
        )

    def leaf(
        self, root: Point, tip: Point, width: float, rgb: RGB, serrated: bool = False
    ) -> None:
        dx, dy = tip[0] - root[0], tip[1] - root[1]
        length = hypot(dx, dy)
        nx, ny = -dy / length, dx / length
        # The two sides of the folded blade have different albedo even in flat light.
        for side, shift in ((-1, -7), (1, 3)):
            rim: list[Point] = []
            divisions = 9 if serrated else 4
            for i in range(1, divisions):
                t = i / divisions
                w = width * sin(t * pi) ** 0.82 * (1.14 - 0.32 * t)
                if serrated and i % 2:
                    w *= 0.80
                rim.append(
                    (root[0] + dx * t + nx * w * side, root[1] + dy * t + ny * w * side)
                )
            self.polygon((root, *rim, tip), _tint(rgb, shift))
        self.stroke(
            root, (root[0] + dx * 0.83, root[1] + dy * 0.83), 0.48, 0.12, _tint(rgb, 15)
        )


class _Noise:
    """Seamless noise in tile coordinates; both dimensions repeat on integer UVs."""

    def __init__(self, rng: Random) -> None:
        self.grid = [[rng.uniform(-1, 1) for _ in range(256)] for _ in range(256)]

    def value(self, u: float, v: float, nx: int, ny: int) -> float:
        x, y = u * nx, v * ny
        ix, iy = floor(x), floor(y)
        a, b = x - ix, y - iy
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        lo, hi = self.grid[iy % ny], self.grid[(iy + 1) % ny]
        left, right = ix % nx, (ix + 1) % nx
        lower = lo[left] + (lo[right] - lo[left]) * a
        upper = hi[left] + (hi[right] - hi[left]) * a
        return lower + (upper - lower) * b


def _clamp(v: float) -> float:
    return max(0.0, min(1.0, v))


def _pine_bark() -> bytearray:
    """Calibrate the offline scan's diffuse RGB and measured displacement for the atlas."""
    # Pine Bark, Dimitrios Savva, CC0. The local input combines the 1K diffuse
    # and displacement maps at half resolution. https://polyhaven.com/a/pine_bark
    source = load_png(_ATLAS_PATH.with_name("pine-bark-source.png"))
    if (source.width, source.height) != (_CLOSE_TILE, _CLOSE_TILE):
        raise ValueError("Expected a 512x512 pine bark source tile")
    pixels = bytearray(source.rgba)
    for i in range(0, len(pixels), 4):
        r, g, b, h = pixels[i : i + 4]
        # Older exposed plates weather grey where the higher ridges shed their scales.
        weathering = 0.13 + 0.13 * h / 255
        grey = 0.30 * r + 0.58 * g + 0.12 * b
        pixels[i : i + 4] = bytes(
            (
                round(r + (grey - r) * weathering),
                round(g + (grey - g) * weathering),
                round(b + (grey - b) * weathering),
                146 + round(109 * h / 255),
            )
        )
    return pixels


def _birch_bark(rng: Random) -> bytearray:
    size = _CLOSE_TILE
    pixels = bytearray(size * size * 4)
    noise = _Noise(rng).value
    gx, gy = 15, 51
    centers = [
        [
            (0.10 + 0.80 * rng.random(), 0.12 + 0.76 * rng.random(), rng.random())
            for _ in range(gx)
        ]
        for _ in range(gy)
    ]
    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            broad = noise(u, v, 5, 5)
            wobble = noise(u, v, 12, 11)
            fleck = noise(u, v, 53, 49)
            grain = rng.uniform(-1.0, 1.0)
            wx = u + 0.022 * broad + 0.009 * wobble + 0.002 * fleck
            wy = v + 0.016 * noise(u + 0.17, v, 8, 6) + 0.003 * fleck
            a, b = wx * gx, wy * gy
            ix, iy = floor(a), floor(b)
            dx, dy = a - ix, b - iy
            cx, cy, tint = centers[iy % gy][ix % gx]
            # Lenticels taper at both ends, above a thin rim of lifted bark.
            length = (dx - cx) / (0.13 + 0.34 * tint)
            opening = max(0.0, 1.0 - length * length)
            offset = dy - cy - 0.075 * sin(4 * length) * opening
            mark = (0.20 + 0.80 * tint) * opening * exp(-abs(offset) * (13 + 7 * tint))
            rim = opening * exp(-abs(offset + 0.09) * 22)
            peeling = max(
                0.0, 1.0 - abs(sin(pi * (v * 6 + 0.04 * wobble + 0.12 * broad))) * 20
            )
            peeling *= _clamp(0.24 + broad + 0.5 * wobble)
            # Old lateral branches scar the white skin in small ragged chevrons.
            ku, kv = (wx * 3) % 1 - 0.5, (wy * 3) % 1 - 0.5
            bend = kv + 0.75 * abs(ku) - 0.15 + 0.075 * wobble
            scar = max(0.0, 1 - abs(ku) * 3.8) * exp(-17 * abs(bend))
            scar *= _clamp(0.82 + 0.52 * fleck + 0.28 * broad)
            height = _clamp(
                0.54
                - 0.44 * mark
                + 0.29 * rim
                + 0.18 * peeling
                + 0.05 * fleck
                + 0.23 * scar
            )
            freckle = 14 * broad + 8 * fleck + 4 * grain
            red = 206 + freckle - 136 * mark + 19 * rim - 69 * peeling - 106 * scar
            green = 196 + freckle - 128 * mark + 15 * rim - 66 * peeling - 104 * scar
            blue = 173 + freckle - 110 * mark + 11 * rim - 62 * peeling - 96 * scar
            i = 4 * (y * size + x)
            pixels[i : i + 4] = bytes(
                (
                    max(0, min(255, round(red))),
                    max(0, min(255, round(green))),
                    max(0, min(255, round(blue))),
                    146 + round(height * 109),
                )
            )
    return pixels


def _floor_tile(kind: int, rng: Random) -> bytearray:
    size = _CLOSE_TILE
    noise = _Noise(rng).value
    tile = _Tile(size=size)
    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            clump = noise(u, v, 8, 8)
            grit = noise(u, v, 47, 43)
            grain = rng.uniform(-9, 9)
            if kind == 2:
                cover = _clamp(
                    (noise(u, v, 4, 4) + 0.65 * clump + 0.25 * grit - 0.09) * 2.7
                )
                base = (
                    round(130 - 11 * cover),
                    round(130 - 5 * cover),
                    round(122 - 43 * cover),
                )
                shade = 14 * clump + 12 * grit + grain + max(0.0, grit - 0.50) * 36
            else:
                base = (86, 72, 52)
                shade = 16 * clump + 14 * grit + 1.4 * grain
            tile.pixel(x, y, _tint(base, shade))
    if kind == 8:
        for _ in range(70):
            px, py = rng.uniform(-12, CELL), rng.uniform(-12, CELL)
            a = rng.random() * 2 * pi
            for j in range(rng.randrange(2, 5)):
                a += rng.uniform(-0.64, 0.64)
                length = rng.uniform(2.8, 7.5)
                end = px + length * cos(a), py + length * sin(a)
                tile.stroke((px, py), end, max(0.35, 1 - j * 0.18), 0.29, (66, 54, 40))
                tile.stroke(
                    (px, py - 0.5), (end[0], end[1] - 0.5), 0.39, 0.14, (109, 90, 62)
                )
                px, py = end
    return tile.rgba


def _axis(t: float, bend: float) -> Point:
    return (64 + bend * sin(pi * t) + 1.3 * sin(2 * pi * t), 125 - 121 * t)


def _needled_shoot(
    tile: _Tile,
    a: Point,
    b: Point,
    rng: Random,
    fir: bool,
    sunlit: float,
    *,
    terminal: bool = False,
) -> None:
    """Small shoots fan out from the woody bough, with individual flattened needles."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = hypot(dx, dy)
    tx, ty = dx / length, dy / length
    nx, ny = -ty, tx
    base = (78, 100, 70) if fir else (67, 99, 80)
    tile.stroke(a, b, 0.49, 0.10, (100, 86, 60))
    pairs = max(4, round(length * (1.05 if fir else 0.89)))
    needle = rng.uniform(2.0, 3.4) if terminal else rng.uniform(2.8, 4.4)
    for j in range(pairs):
        t = (j + 0.45) / pairs
        reach = needle * (1.04 - 0.52 * t) * (0.79 + 0.21 * sin(pi * t))
        for side in (-1, 1):
            u = t + rng.uniform(-0.18, 0.18) / pairs
            root = a[0] + dx * u, a[1] + dy * u
            out = rng.uniform(0.58, 1.18) * side * reach
            ahead = reach * rng.uniform(0.32, 0.72) + t * 0.67
            tip = root[0] + ahead * tx + out * nx, root[1] + ahead * ty + out * ny
            shift = (9 if side > 0 else -7) + 13 * t + sunlit + rng.uniform(-11, 9)
            color = _tint(base, shift)
            tile.stroke(root, tip, 0.32 if fir else 0.25, 0.055, color)
    tile.leaf(
        (b[0] - 0.6 * tx, b[1] - 0.6 * ty),
        (b[0] + 1.3 * tx, b[1] + 1.3 * ty),
        0.36,
        _tint(base, 29),
    )


def _conifer(tile: _Tile, fir: bool, rng: Random) -> None:
    bend = 4.8 if fir else -4.2
    previous = _axis(0.0, bend)
    for i in range(1, 17):
        tip = _axis(i / 16, bend)
        tile.stroke(previous, tip, 1.20 - i * 0.044, 1.16 - i * 0.045, (106, 87, 67))
        previous = tip
    for side in (-1, 1):
        count = 9 if fir else 10
        for i in range(count):
            t = (i + rng.uniform(0.3, 0.75)) / (count + 0.32)
            a = _axis(t, bend)
            span = (59 if fir else 55) * (1 - t) ** 0.64 * rng.uniform(0.77, 1.05)
            lift = (0.30 + 0.40 * t + rng.uniform(-0.06, 0.15)) * span
            center = a[0] + side * span * 0.44, a[1] - lift * 0.30
            end = a[0] + side * span, a[1] - lift
            sun = rng.uniform(-9.0, 11.0)
            _needled_shoot(tile, a, center, rng, fir, sun - 10)
            _needled_shoot(tile, center, end, rng, fir, sun)
            for j in range(max(2, round(span * 0.18))):
                u = (j + 0.56) / max(2, round(span * 0.18))
                root = a[0] + side * span * u, a[1] - lift * (0.50 * u + 0.50 * u * u)
                for fork in (-1, 1):
                    if fork < 0 and rng.random() < 0.24:
                        continue
                    length = (
                        (3.8 + span * 0.21)
                        * (0.79 + 0.25 * sin(pi * u))
                        * (1 - 0.49 * u)
                    )
                    extent = length * rng.uniform(0.62, 1.04)
                    tip = (
                        root[0] + side * length * (0.74 if fork < 0 else 0.56),
                        root[1] + fork * extent - 0.21 * length,
                    )
                    _needled_shoot(
                        tile, root, tip, rng, fir, sun + 7 * fork, terminal=True
                    )
    _needled_shoot(
        tile, _axis(0.91, bend), _axis(1.0, bend), rng, fir, 8.0, terminal=True
    )


def _broadleaf(tile: _Tile, rng: Random, herb: bool) -> None:
    bend = -6.0 if herb else 4.3
    base: RGB = (102, 130, 81) if herb else (130, 148, 86)
    stem: RGB = (104, 125, 68) if herb else (117, 104, 63)
    for i in range(12):
        tile.stroke(
            _axis(i / 12, bend),
            _axis((i + 1) / 12, bend),
            1.35 - i * 0.07,
            1.3 - i * 0.07,
            stem,
        )
    tiers = 5 if herb else 6
    for i in range(tiers):
        for side in (-1, 1):
            t = (i + 0.78 + (0.17 if side > 0 else 0)) / (tiers + 1)
            a = _axis(t, bend)
            reach = (43 - 22 * t) * rng.uniform(0.83, 1.08)
            rise = (18.5 - 6 * t) * rng.uniform(0.86, 1.06)
            b = (a[0] + side * reach, a[1] - rise)
            tile.stroke(a, b, 0.97, 0.31, stem)
            for j in range(3 if herb else 4):
                f = (j + 0.42) / 4
                root = (a[0] + side * reach * f, a[1] - rise * f)
                switch = 1 if j % 2 else -1
                length = rng.uniform(12.0, 17.5) * (1 - 0.23 * t)
                dx = side * length * (0.52 if switch > 0 else 0.80)
                dy = length * (-0.86 if switch > 0 else 0.54)
                tint = _tint(base, rng.randrange(-30, 16) + (9 if switch > 0 else 0))
                tile.leaf(
                    root,
                    (root[0] + dx, root[1] + dy),
                    length * (0.25 if herb else 0.36),
                    tint,
                    not herb,
                )
            tile.leaf(
                b,
                (b[0] + side * 11, b[1] - 7),
                3.8,
                _tint(base, rng.randrange(-10, 19)),
                not herb,
            )
            if herb and i > 1:
                for j in range(2):
                    x, y = b[0] - side * j * 5.5, b[1] - 2.2 * j
                    tile.stroke(
                        (x, y - 1.0), (x + side * 1.2, y + 2.3), 0.55, 0.35, stem
                    )
                    tile.polygon(
                        (
                            (x - 1.1, y + 1),
                            (x + 1.3, y + 0.7),
                            (x + 2.1, y + 4.7),
                            (x - 0.1, y + 4),
                            (x - 1.7, y + 4.9),
                        ),
                        _tint((202, 173, 167), rng.randrange(-12, 20)),
                    )
    tile.leaf(_axis(0.85, bend), _axis(1.0, bend), 5.0, _tint(base, 8))


def _fern(tile: _Tile, rng: Random) -> None:
    for i in range(15):
        tile.stroke(
            _axis(i / 15, -4.0),
            _axis((i + 1) / 15, -4.0),
            1.35 - i * 0.067,
            1.25 - i * 0.063,
            (132, 146, 71),
        )
    for i in range(13):
        for side in (-1, 1):
            t = (i + 1.1 + 0.18 * (side > 0)) / 15
            root = _axis(t, -4.0)
            reach = (
                54
                * (1 - t) ** 0.76
                * (0.8 + 0.32 * sin(pi * t))
                * rng.uniform(0.9, 1.04)
            )
            rise = 6.0 + 9.0 * (1 - t)
            tip = root[0] + side * reach, root[1] - rise
            color = _tint((82, 118, 76), rng.randrange(-13, 9))
            tile.stroke(root, tip, 1.0, 0.18, color)
            pairs = max(3, round(reach * 0.23))
            for j in range(pairs):
                f = 0.05 + 0.86 * j / pairs
                a = root[0] + side * reach * f, root[1] - rise * f
                for flank in (-1, 1):
                    length = (3.7 + 5.5 * sin(pi * f)) * (1 - 0.45 * t)
                    tile.leaf(
                        a,
                        (
                            a[0] + side * length * 0.90,
                            a[1] + length * (0.45 if flank < 0 else -0.7),
                        ),
                        max(0.7, length * 0.18),
                        _tint(color, (7 if flank > 0 else -6) + rng.randrange(-4, 6)),
                    )
    tile.leaf(_axis(0.88, -4.0), _axis(1.0, -4.0), 2.2, (116, 140, 88))


@cache
def treeline_atlas() -> TextureData:
    """Two grayscale half-crowns wrap around the radial branches of distant spruce."""
    image = bytearray(CELL * CELL * 8)
    for variant in range(2):
        rng = Random(812 + variant)
        tile = _Tile((161, 161, 161))
        for j in range(24):
            t = (j + 0.35) / 24
            y = 103 - 98 * t
            spread = (
                114
                * (1.0 - t) ** (0.71 + 0.09 * variant)
                * (0.75 + 0.25 * sin(min(1.0, t * 3.1) * pi / 2))
            )
            for _ in range(6):
                width = spread * rng.uniform(0.64, 1.10)
                base = y + rng.uniform(-2.7, 2.7)
                droop = width * rng.uniform(0.14, 0.31)
                shade = rng.randrange(145, 222)
                points = (
                    (1.0, base - 3.1),
                    (width * 0.37, base - 1.6),
                    (width * 0.72, base + 0.52 * droop),
                    (width, base + droop),
                    (width * 0.91, base + droop + 2.0),
                    (width * 0.79, base + droop + 2.7),
                    (width * 0.69, base + 0.89 * droop),
                    (width * 0.55, base + droop + 3.0),
                    (width * 0.43, base + 0.72 * droop),
                    (width * 0.28, base + 0.76 * droop),
                    (1.0, base + 3.6),
                )
                tile.polygon(points, (shade, shade, shade))
                for i in range(1, 10):
                    u = (i + rng.uniform(-0.2, 0.2)) / 10
                    start = (width * u, base + droop * u * u + 0.4)
                    end = (
                        start[0] + width * rng.uniform(0.025, 0.075),
                        start[1] + rng.uniform(1.5, 5.3),
                    )
                    tile.stroke(start, end, 0.83, 0.25, (shade, shade, shade))
        # A neutral texel for the central woody and opaque foliage geometry.
        for y in (125, 126, 127):
            for x in (0, 1, 2):
                tile.pixel(x, y, (255, 255, 255))
        for row in range(CELL):
            offset = 4 * CELL * (2 * row + variant)
            image[offset : offset + 4 * CELL] = tile.rgba[
                4 * CELL * row : 4 * CELL * (row + 1)
            ]
    return TextureData(width=2 * CELL, height=CELL, rgba=bytes(image))


@cache
def foliage_atlas() -> TextureData:
    """Shared 3 by 3 albedo, cutout and bark relief atlas."""
    return load_png(_ATLAS_PATH)


def bake_atlas() -> TextureData:
    size = _CLOSE_TILE
    width = 3 * size
    pixels = bytearray(width * width * 4)
    for i in range(9):
        rng = Random(34861 + 527 * i)
        if i == 0:
            cell = _pine_bark()
        elif i == 1:
            cell = _birch_bark(rng)
        elif i in (2, 8):
            cell = _floor_tile(i, rng)
        else:
            tile = _Tile(size=size)
            if i in (3, 4):
                _conifer(tile, i == 4, rng)
            elif i == 6:
                _fern(tile, rng)
            else:
                _broadleaf(tile, rng, i == 7)
            cell = tile.rgba
        for y in range(size):
            offset = 4 * ((size * (i // 3) + y) * width + size * (i % 3))
            pixels[offset : offset + 4 * size] = cell[4 * y * size : 4 * (y + 1) * size]
    return TextureData(width=width, height=width, rgba=bytes(pixels))


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        pack(">I", len(data))
        + kind
        + data
        + pack(">I", crc32(kind + data) & 0xFFFFFFFF)
    )


def main() -> None:
    atlas = bake_atlas()
    stride = atlas.width * 4
    raw = b"".join(
        b"\0" + atlas.rgba[start : start + stride]
        for start in range(0, len(atlas.rgba), stride)
    )
    header = pack(">IIBBBBB", atlas.width, atlas.height, 8, 6, 0, 0, 0)
    _ATLAS_PATH.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", compress(raw, 9))
        + _png_chunk(b"IEND", b"")
    )


if __name__ == "__main__":
    main()
