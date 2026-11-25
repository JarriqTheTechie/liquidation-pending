"""Merchandise, handmade trays, price slips, fish and woven fruit baskets."""

from __future__ import annotations

import math
from random import Random

from .market_edges import worn_block
from .market_mesh import (
    BRASS,
    DARK,
    IVORY,
    JADE,
    NAVY,
    RED,
    RGB,
    WOOD,
    MarketMesh,
    tint,
)


def peach(
    s: MarketMesh, x: float, y: float, z: float, r: float, shade: RGB, leaf: bool
) -> None:
    s.oval(
        (x, y, z),
        (r, r * 0.93, r * 0.96),
        shade,
        sides=14,
        rings=8,
        crease=0.095,
        mat="fruit",
    )
    if leaf:
        s.limb(
            (x, y + 0.78 * r, z),
            (x + 0.17 * r, y + 1.13 * r, z + 0.05 * r),
            0.022,
            0.011,
            "wood",
            DARK,
            5,
        )
        s.face(
            (
                (x + 0.03 * r, y + 1.01 * r, z),
                (x + 0.68 * r, y + 1.21 * r, z - 0.16 * r),
                (x + 1.12 * r, y + 1.26 * r, z - 0.36 * r),
                (x + 0.54 * r, y + 0.99 * r, z - 0.43 * r),
            ),
            "plain",
            (88, 137, 68),
        )


def basket(s: MarketMesh, x: float, y: float, z: float, r: float) -> None:
    s.vase(
        x,
        z,
        [
            (y, 0.69 * r),
            (y + 0.07, 0.81 * r),
            (y + 0.22, 0.99 * r),
            (y + 0.265, 0.97 * r),
        ],
        "basket",
        (222, 186, 129),
        16,
    )
    for h, radius in ((0.06, 0.82), (0.21, 0.996), (0.265, 0.985)):
        s.vase(
            x,
            z,
            [(y + h - 0.015, r * radius), (y + h + 0.018, r * radius)],
            "basket",
            (179, 134, 85),
            16,
        )


def slip(s: MarketMesh, x: float, y: float, z: float, seed: int) -> None:
    s.limb((x, y - 0.14, z), (x, y + 0.10, z), 0.018, 0.016, "wood", DARK, 5)
    s.box(x, y + 0.105, z, 0.25, 0.17, 0.019, "cloth", IVORY)
    s.box(x - 0.095, y + 0.104, z + 0.012, 0.024, 0.13, 0.006, "plain", RED)
    for j in range(4):
        dx = x - 0.056 + j * 0.039
        s.box(
            dx,
            y + 0.115,
            z + 0.013,
            0.013,
            0.055 + 0.016 * ((seed + j) % 3),
            0.005,
            "plain",
            NAVY,
        )


def _fish(s: MarketMesh, x: float, y: float, z: float, sc: float, flip: int) -> None:
    s.oval(
        (x, y, z),
        (0.21 * sc, 0.104 * sc, 0.083 * sc),
        (123, 167, 175),
        sides=12,
        rings=5,
    )
    tail = x + flip * 0.18 * sc
    for side in (-1, 1):
        s.face(
            (
                (tail, y, z),
                (tail + flip * 0.12 * sc, y + 0.11 * side * sc, z),
                (tail + flip * 0.09 * sc, y, z + 0.025 * sc),
            ),
            "plain",
            (85, 139, 153),
        )
    head = x - flip * 0.142 * sc
    for j in (-1, 1):
        s.oval(
            (head, y + 0.026 * sc, z + j * 0.059 * sc),
            (0.024 * sc, 0.023 * sc, 0.018 * sc),
            NAVY,
            sides=7,
            rings=4,
        )
    s.face(
        (
            (x + 0.04 * sc, y + 0.08 * sc, z),
            (x - 0.02 * sc, y + 0.17 * sc, z),
            (x - 0.07 * sc, y + 0.08 * sc, z),
        ),
        "plain",
        (76, 124, 144),
    )


def _bench(s: MarketMesh) -> None:
    bedding = Random(425)
    for x, z, w, d in (
        (-2.12, 0.61, 0.43, 0.32),
        (-1.78, 0.70, 0.26, 0.23),
        (0.84, -0.57, 0.35, 0.27),
        (1.16, -0.58, 0.25, 0.22),
        (2.26, 0.62, 0.36, 0.26),
    ):
        worn_block(
            s,
            x,
            z,
            w,
            d,
            -0.017,
            bedding.uniform(0.05, 0.073),
            bedding,
            damp=z < 0 or x < 0,
        )
    for x in (-2.25, -0.0, 2.25):
        for z in (-0.56, 0.54):
            s.timber(x, 0.42, z, 0.11, 0.84, 0.11, DARK)
    s.timber(0, 0.34, -0.04, 4.76, 0.075, 1.23)
    s.timber(0, 0.83, -0.04, 4.99, 0.145, 1.39, (197, 154, 105))
    for row in range(2):
        y = 0.55 + 0.12 * row
        s.timber(0, y, 0.57, 4.80, 0.112, 0.045)
    for x in (-2.25, -0.76, 0.75, 2.24):
        s.timber(x, 0.57, 0.608, 0.068, 0.42, 0.052, (142, 98, 67))
    s.timber(0, 1.075, -0.49, 4.91, 0.34, 0.46)
    for x in (-2.0, 1.7):
        s.box(x, 0.255, 0.08, 0.7, 0.36, 0.74, "basket", (196, 167, 119))
        for h in (0.12, 0.37):
            s.timber(x, h, 0.08, 0.75, 0.045, 0.79, DARK)


def wares(s: MarketMesh, kind: int) -> None:
    rng = Random(541 + kind)
    _bench(s)
    if kind == 0:
        varieties: tuple[RGB, ...] = (
            (244, 172, 104),
            (238, 109, 89),
            (255, 184, 69),
            (147, 178, 80),
            (211, 74, 73),
            (126, 87, 139),
            (238, 158, 99),
            (242, 195, 63),
        )
        for row in range(2):
            for j in range(4):
                x = -1.86 + 1.24 * j
                z = 0.28 if row == 0 else -0.53
                y = 0.90 if row == 0 else 1.26
                basket(s, x, y, z, 0.50 if not row else 0.46)
                col = varieties[j + 4 * row]
                for k in range(9):
                    a = k * math.tau / 9 + 0.7 * row
                    peach(
                        s,
                        x + 0.33 * math.cos(a),
                        y + 0.28,
                        z + 0.29 * math.sin(a),
                        rng.uniform(0.112, 0.144),
                        tint(col, rng.uniform(0.90, 1.06)),
                        k % 3 == 0,
                    )
                for k in range(4):
                    a = k * math.pi / 2 + 0.4
                    peach(
                        s,
                        x + 0.17 * math.cos(a),
                        y + 0.405,
                        z + 0.14 * math.sin(a),
                        0.135,
                        tint(col, rng.uniform(0.91, 1.05)),
                        k % 2 == 0,
                    )
                peach(s, x, y + 0.52, z, 0.128, col, True)
                if not row:
                    slip(s, x + 0.35, y + 0.28, z + 0.29, j)
    elif kind == 2:
        for j in range(4):
            x = -1.82 + j * 1.22
            for y, z in ((0.935, 0.20), (1.28, -0.5)):
                s.box(x, y, z, 1.17, 0.06, 0.68, "plain", (174, 202, 197))
                for side in (-1, 1):
                    s.timber(x + side * 0.56, y + 0.05, z, 0.045, 0.13, 0.73)
                    s.timber(x, y + 0.05, z + side * 0.345, 1.14, 0.125, 0.046)
                for n in range(5):
                    xx = x + (0.21 if n % 2 else -0.21)
                    zz = z - 0.18 + (n // 2) * 0.17
                    _fish(
                        s,
                        xx,
                        y + 0.13,
                        zz,
                        0.96 + rng.uniform(-0.09, 0.08),
                        1 if j % 2 else -1,
                    )
            slip(s, x - 0.37, 1.06, 0.49, j)
    elif kind == 1:
        dyes = (NAVY, (135, 162, 173), RED, (227, 200, 151), (166, 101, 131), JADE)
        for j in range(7):
            x = -2.01 + j * 0.66
            for row in range(2):
                z = 0.16 - row * 0.57
                y = 1.02 + row * 0.34
                color = dyes[(j * 2 + row) % 6]
                s.limb(
                    (x - 0.25, y, z), (x + 0.25, y, z), 0.142, 0.142, "cloth", color, 16
                )
                for side in (-1, 1):
                    s.limb(
                        (x + side * 0.23, y, z),
                        (x + side * 0.26, y, z),
                        0.145,
                        0.145,
                        "plain",
                        tint(color, 0.72),
                        16,
                    )
                    s.limb(
                        (x + side * 0.261, y, z),
                        (x + side * 0.27, y, z),
                        0.068,
                        0.066,
                        "wood",
                        BRASS,
                        12,
                    )
                s.box(x, y - 0.07, z + 0.16, 0.41, 0.05, 0.36, "cloth", color)
                s.box(x - 0.11, y - 0.035, z + 0.23, 0.018, 0.018, 0.17, "cloth", IVORY)
    else:
        glazes = (
            JADE,
            (100, 142, 165),
            (235, 221, 188),
            NAVY,
            (190, 105, 85),
            (142, 168, 135),
        )
        for j in range(7):
            for row in range(3):
                x = -2.04 + j * 0.67 + rng.uniform(-0.03, 0.03)
                z = 0.39 - row * 0.37
                y = 0.91 if row < 2 else 1.25
                c = glazes[(j + row * 2) % 6]
                r = 0.125 + 0.019 * ((row + j) % 4)
                s.vase(
                    x,
                    z,
                    [
                        (y, r * 0.65),
                        (y + 0.04, r * 0.77),
                        (y + 0.18, r),
                        (y + 0.25, r * 0.92),
                        (y + 0.27, r * 0.79),
                    ],
                    "glaze",
                    c,
                    14,
                )
                for h in (0.061, 0.235):
                    s.vase(
                        x,
                        z,
                        [
                            (y + h, r * (0.82 if h < 0.1 else 0.96)),
                            (y + h + 0.015, r * (0.84 if h < 0.1 else 0.95)),
                        ],
                        "plain",
                        IVORY,
                        14,
                    )
                s.vase(
                    x,
                    z,
                    [(y + 0.268, r * 0.78), (y + 0.273, r * 0.78)],
                    "plain",
                    tint(c, 0.53),
                    14,
                )
            if j % 2 == 0:
                slip(s, x + 0.13, 0.98, 0.57, j)


def spill(s: MarketMesh) -> None:
    rng = Random(374)
    # An open, tilted slatted crate, a broken rail, and rolling fruit around the stall.
    s.timber(0.12, 0.04, 0.04, 1.1, 0.08, 0.71)
    for side in (-1, 1):
        for j in range(3):
            s.timber(0.12, 0.12 + j * 0.11, 0.04 + side * 0.36, 1.14, 0.084, 0.04)
        for end in (-1, 1):
            s.timber(
                0.12 + 0.53 * end, 0.22, 0.04 + side * 0.34, 0.06, 0.43, 0.07, DARK
            )
    s.limb((-0.28, 0.04, 0.36), (-1.6, 0.08, 0.81), 0.034, 0.061, "wood", WOOD)
    for j in range(22):
        x = rng.uniform(-1.75, 1.84)
        z = rng.uniform(-0.43, 1.52)
        r = rng.uniform(0.079, 0.12)
        peach(s, x, r, z, r, (239, rng.randint(116, 168), 82), j % 4 == 0)


def crates(s: MarketMesh) -> None:
    rng = Random(194)
    for i, (x, z, y, w, c) in enumerate(
        (
            (-0.47, -0.16, 0.0, 0.91, (232, 151, 77)),
            (0.40, -0.25, 0.0, 0.77, (165, 185, 87)),
            (-0.54, -0.30, 0.41, 0.57, (235, 175, 82)),
        )
    ):
        s.timber(x, y + 0.044, z, w, 0.088, 0.60)
        for side in (-1, 1):
            for j in range(3):
                s.timber(
                    x,
                    y + 0.10 + j * 0.115,
                    z + side * 0.31,
                    w + 0.024,
                    0.078,
                    0.041,
                    (197, 151, 103),
                )
                s.timber(
                    x + side * w * 0.50,
                    y + 0.10 + j * 0.115,
                    z,
                    0.041,
                    0.078,
                    0.62,
                    (175, 134, 93),
                )
            for end in (-1, 1):
                s.timber(
                    x + side * w * 0.44,
                    y + 0.20,
                    z + end * 0.27,
                    0.059,
                    0.40,
                    0.058,
                    DARK,
                )
        for k in range(9 if i < 2 else 7):
            xx = x + (k % 3 - 1) * w * 0.25
            zz = z + ((k // 3) - 1) * 0.173
            peach(
                s,
                xx,
                y + rng.uniform(0.34, 0.39),
                zz,
                0.112,
                tint(c, rng.uniform(0.88, 1.03)),
                k % 3 == 0,
            )
    for i in range(28):
        # Painted fallen leaves have a folded spine to catch the grazing sun.
        xx = rng.uniform(-1.4, 1.2)
        zz = rng.uniform(-0.20, 1.29)
        a = rng.uniform(0, math.tau)
        dx = 0.067 * math.cos(a)
        dz = 0.067 * math.sin(a)
        c = (170, 161, 86) if i % 3 else (220, 158, 119)
        s.face(
            (
                (xx - dx, 0.022, zz - dz),
                (xx + dz * 0.37, 0.031, zz - dx * 0.37),
                (xx + dx, 0.028, zz + dz),
            ),
            "plain",
            c,
        )
        s.face(
            (
                (xx - dx, 0.022, zz - dz),
                (xx + dx, 0.028, zz + dz),
                (xx - dz * 0.44, 0.017, zz + dx * 0.44),
            ),
            "plain",
            tint(c, 0.80),
        )
