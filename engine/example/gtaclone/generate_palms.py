"""Bake a feather palm for the avenues and waterfront of Port Calder."""

from __future__ import annotations

from itertools import pairwise
from math import cos, pi, sin, tau
from pathlib import Path
from random import Random
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from .generate_assets import Color, Part, Point, Tile, bake_tiles, export_glb, toned
else:
    from importlib import import_module

    _kit = import_module("generate_assets")
    Part, Tile = _kit.Part, _kit.Tile
    bake_tiles, export_glb, toned = _kit.bake_tiles, _kit.export_glb, _kit.toned


TILES = ("bark", "leaf", "stem", "boot")
CELL = 64
HEIGHT = 5.65


def _trunk_center(y: float) -> Point:
    t = y / HEIGHT
    return 0.72 * t * t - 0.20 * t, y, 0.33 * t * t


def _trunk(palm: Part) -> Point:
    rng = Random(19)
    sides = 10
    base: list[Point] | None = None
    y = 0.0
    # Raised diagonal leaf scars break both the silhouette and the shaft shading.
    for i in range(27):
        t = i / 26
        radius = 0.146 + 0.048 * (1 - t) + 0.10 * (1 - t) ** 12
        if i > 22:
            radius += 0.07 * (i - 22) / 4
        step = HEIGHT / 26
        for offset, swell, value in ((0.0, 0.0, 12), (0.16 * step, 0.019, -7)):
            ring = []
            for side in range(sides):
                a = -tau * side / sides
                height = max(0.0, y + offset + (0.031 * sin(a + 0.6 * i) if i else 0.0))
                x, _, z = _trunk_center(height)
                r = radius + swell + 0.009 * cos(3 * a + 0.15 * i)
                ring.append((x + r * cos(a), height, z + r * sin(a)))
            if base is not None:
                for j in range(sides):
                    k = (j + 1) % sides
                    bark = toned((156, 135, 104), value + rng.randrange(-8, 9))
                    palm.face([ring[k], ring[j], base[j], base[k]], "bark", bark)
            base = ring
        y += step
    assert base is not None
    palm.face(base, "boot", (131, 128, 68))
    return _trunk_center(HEIGHT)


def _leaflet(
    palm: Part,
    root: Point,
    direction: float,
    side: int,
    length: float,
    width: float,
    drop: float,
    tint: Color,
) -> None:
    """A folded, tapered pinna with a midrib and an underside."""
    a = direction + side * (0.86 + 0.16 * length)
    dx, dz = cos(a), sin(a)
    x, y, z = root
    cx, cz = x + dx * 0.43 * length, z + dz * 0.43 * length
    mid_y = y + 0.042 - 0.19 * drop
    left = cx - dz * width, mid_y, cz + dx * width
    right = cx + dz * width, mid_y - 0.21 * width, cz - dx * width
    ridge = cx, mid_y + 0.47 * width, cz
    under = cx, mid_y - 0.31 * width, cz
    tip = x + dx * length, y - drop, z + dz * length
    folds = (
        (left, ridge, 0.03, 0.50, 0),
        (ridge, right, 0.50, 0.97, 11),
        (right, under, 0.97, 0.50, -7),
        (under, left, 0.50, 0.03, -12),
    )
    for first, second, v1, v2, shade in folds:
        color = toned(tint, shade)
        shoulder_a, shoulder_b = (0.43, v1), (0.43, v2)
        palm.face([root, first, second], "leaf", color, [(0.0, 0.5), shoulder_a, shoulder_b])
        palm.face([first, tip, second], "leaf", color, [shoulder_a, (1.0, 0.5), shoulder_b])


def _frond(
    palm: Part,
    crown: Point,
    angle: float,
    length: float,
    lift: float,
    droop: float,
    pairs: int,
    tint: Color,
    rng: Random,
) -> None:
    ox, oy, oz = crown
    twist = rng.uniform(-0.17, 0.17)

    def spine(t: float) -> Point:
        a = angle + twist * t
        return (
            ox + cos(a) * length * t,
            oy + lift * sin(pi * 0.74 * t) - droop * t * t,
            oz + sin(a) * length * t,
        )

    # A triangular, tapering rachis joins all leaflets along the arch.
    rings: list[list[Point]] = []
    for i in range(pairs + 2):
        t = i / (pairs + 1)
        x, y, z = spine(t)
        r = 0.007 + 0.057 * (1 - t) ** 1.45
        a = angle + twist * t
        rings.append(
            [(x - sin(a) * r, y, z + cos(a) * r), (x, y + r, z), (x + sin(a) * r, y, z - cos(a) * r)]
        )
    for one, two in pairwise(rings):
        for i in range(3):
            j = (i + 1) % 3
            palm.face([one[j], one[i], two[i], two[j]], "stem", (159, 159, 86))

    for i in range(pairs):
        for side in (-1, 1):
            t = 0.12 + 0.84 * (i + (0.16 if side < 0 else 0)) / pairs
            size = (0.31 + 0.66 * sin(pi * t) ** 0.62) * (0.94 + 0.13 * rng.random()) * (length / 2.7) ** 0.65
            width = (0.047 + 0.058 * sin(pi * t)) * min(1.0, length / 2.6)
            _leaflet(
                palm,
                spine(t),
                angle + twist * t,
                side,
                size,
                width,
                size * (0.19 + 0.44 * t + 0.14 * rng.random()),
                toned(tint, rng.randrange(-9, 10)),
            )


def _atlas() -> bytes:
    rng = Random(14)
    tiles = []
    for name in TILES:
        tile = Tile((255, 255, 255), 0, 0, CELL)
        for y in range(CELL):
            for x in range(CELL):
                if name == "bark":
                    fiber = sin(x * 0.81 + 0.38 * sin(0.14 * y)) + 0.5 * sin(x * 2.21 + 0.7 * sin(0.09 * y))
                    val = 225 + 13 * fiber + rng.randrange(-5, 6)
                elif name == "leaf":
                    val = 220 + 17 * sin(pi * y / 63) + 6 * cos(0.92 * y + 0.018 * x) + 8 * (x / 63)
                else:
                    val = 233 + 7 * sin(0.44 * x + 0.11 * y)
                channel = max(0, min(255, round(val)))
                tile.pixel(x, y, (channel, channel, channel))
        tiles.append(tile)
    return bake_tiles(tiles)


def generate(output: Path) -> None:
    palm = Part("waterfront_palm", tiles=TILES, tile_size=CELL)
    crown = _trunk(palm)
    rng = Random(61)
    # Stagger old, outward-drooping leaves and younger upright leaves in a spiral.
    for i in range(23):
        t = i / 22
        a = i * 2.399963 + rng.uniform(-0.13, 0.13)
        length = 3.05 - 1.62 * t + rng.uniform(-0.22, 0.22)
        lift = 0.68 + 1.11 * t + rng.uniform(-0.14, 0.14)
        drop = 2.28 - 1.65 * t + rng.uniform(-0.18, 0.18)
        stem = (crown[0] + 0.07 * cos(a), crown[1] - 0.33 + 0.34 * t, crown[2] + 0.07 * sin(a))
        tint = (int(76 + 38 * t), int(108 + 41 * t), int(49 + 13 * t))
        if i in (0, 3):
            tint = (134, 126, 72)
        _frond(palm, stem, a, length, lift, drop, round(13 - 5 * t), tint, rng)
    export_glb(output / "waterfront_palm.glb", [palm], _atlas(), image_name="palm_fibers")
