"""Sun-warmed stonework, canal structures, boatbuilding and riverside botany."""

from __future__ import annotations

import itertools
import math
from random import Random

from engine.example.stormbell.source_assets.shrine_mesh import normalized

from .market_edges import branch, worn_block
from .market_mesh import (
    BRASS,
    DARK,
    IVORY,
    JADE,
    NAVY,
    RED,
    RGB,
    MarketMesh,
    Point,
    tint,
)


def paving(
    s: MarketMesh, joints: list[tuple[float, float, float, float]] | None = None
) -> None:
    rng = Random(931)
    # A darker joint bed sits under hand-cut raised stones. Every stone has a bevel band,
    # chipped corners, grounded side walls and a gently uneven top at walking grade.
    s.face(
        ((-8, -0.030, -4), (-8, -0.030, 4), (8, -0.030, 4), (8, -0.030, -4)),
        "plain",
        (153, 150, 136),
    )
    for j in range(14):
        za = -4 + 8 * j / 14
        zb = -4 + 8 * (j + 1) / 14
        x = -8.0
        while x < 7.999:
            right = min(8.0, x + rng.uniform(0.62, 1.32))
            if 8 - right < 0.25:
                right = 8.0
            l = x + 0.006
            r = right - 0.006
            t = za + 0.006
            b = zb - 0.006
            if joints is not None:
                joints.append((l, r, t, b))
            cs = [rng.uniform(0.018, 0.067) for _ in range(4)]
            outside = [
                (l + cs[0], t),
                (l, t + cs[0]),
                (l, b - cs[1]),
                (l + cs[1], b),
                (r - cs[2], b),
                (r, b - cs[2]),
                (r, t + cs[3]),
                (r - cs[3], t),
            ]
            cx = (l + r) / 2
            cz = (t + b) / 2
            h = rng.uniform(-0.002, 0.013)
            hue = rng.randrange(-9, 10)
            # The large road painting supplies the ochre. Reserve pale vertices so
            # sunlight and moving shadows can cross the whole width of every slab.
            base = (247 + hue // 2, 248 + hue // 2, 247 + hue // 2)
            inset = [
                (xx + (cx - xx) * 0.045, zz + (cz - zz) * 0.067) for xx, zz in outside
            ]

            uu = rng.random() * 0.25
            vv = rng.random() * 0.25

            def uv(
                xx: float,
                zz: float,
                uu: float = uu,
                vv: float = vv,
                l: float = l,
                r: float = r,
                t: float = t,
                b: float = b,
            ) -> tuple[float, float]:
                return (uu + 0.62 * (xx - l) / (r - l), vv + 0.62 * (zz - t) / (b - t))

            s.face(
                [(xx, h, zz) for xx, zz in inset],
                "limestone",
                uvs=[uv(xx, zz) for xx, zz in inset],
                color=base,
            )
            for k, (ax, az) in enumerate(outside):
                n = (k + 1) % 8
                bx, bz = outside[n]
                ix, iz = inset[k]
                jx, jz = inset[n]
                s.face(
                    ((ax, -0.030, az), (bx, -0.030, bz), (jx, h, jz), (ix, h, iz)),
                    "limestone",
                    tint(base, 0.94 + 0.046 * (0.5 + 0.5 * math.cos(k * 0.83))),
                )
            x = right
    for side in (-1, 1):
        x = side * 5.4
        for i in range(8):
            z = -3.5 + i
            s.box(x, 0.008, z, 0.15, 0.016, 0.95, "plain", (152, 145, 133))
            if i % 4 == 1:
                s.box(x, 0.017, z, 0.22, 0.020, 0.69, "plain", (112, 117, 110))
                for j in range(6):
                    s.box(
                        x,
                        0.032,
                        z - 0.26 + 0.102 * j,
                        0.19,
                        0.014,
                        0.027,
                        "plain",
                        (178, 174, 147),
                    )


def quay(s: MarketMesh) -> None:
    # Back is the water side. Crossing cables anchor to cast iron bollards.
    s.box(0, -0.96, 0, 8.12, 1.92, 0.59, "stone", (180, 180, 160))
    rng = Random(814)
    cuts = (-4.05, -2.81, -1.64, -0.27, 0.89, 2.11, 3.24, 4.05)
    for i, (left, right) in enumerate(itertools.pairwise(cuts)):
        worn_block(
            s,
            (left + right) * 0.5,
            0.014 * math.sin(i * 1.7),
            right - left - 0.018,
            0.77 + rng.uniform(-0.046, 0.031),
            -0.07,
            0.175 + rng.uniform(-0.012, 0.017),
            rng,
            damp=True,
        )
    for x in (-3.0, 1.0):
        s.vase(
            x,
            -0.07,
            [
                (0.13, 0.24),
                (0.23, 0.25),
                (0.33, 0.15),
                (0.64, 0.14),
                (0.72, 0.23),
                (0.79, 0.23),
            ],
            "plain",
            (89, 108, 106),
            10,
        )
        s.vase(x, -0.07, [(0.48, 0.154), (0.56, 0.159)], "plain", BRASS, 10)
        for n in range(2):
            pts = [
                (x + j / 4, 0.54 - 0.14 * math.sin(j * math.pi / 8), -0.07)
                for j in range(9)
            ]
            if n:
                pts = [(a + 2, b, c) for a, b, c in pts]
            s.ribbon(pts, [0.017] * len(pts), "plain", (129, 110, 85), 5)


def foundation(s: MarketMesh) -> None:
    s.box(0, -1.35, 0, 8.0, 2.68, 8.0, "stone", (162, 172, 157))
    s.box(0, -0.13, 0, 8.09, 0.26, 8.09, "stone", (199, 191, 169))


def berth(s: MarketMesh) -> None:
    """Luggage, coils of rope, water jars and a carved timber handcart on the ferry landing."""
    for x, y, z, w, h, d in (
        (0.15, 0.25, -0.29, 1.12, 0.50, 0.81),
        (0.00, 0.71, -0.29, 0.83, 0.43, 0.66),
        (-0.84, 0.22, 0.06, 0.67, 0.42, 0.70),
    ):
        s.box(x, y, z, w, h, d, "basket", (212, 176, 120))
        for xx in (-0.39, 0.39):
            s.timber(x + w * xx, y, z, 0.055, h + 0.033, d + 0.025, DARK)
    for x, z, r in ((0.94, -0.17, 0.29), (1.36, -0.37, 0.19), (-1.30, -0.43, 0.26)):
        s.vase(
            x,
            z,
            [
                (0.018, r * 0.64),
                (0.13, r * 0.90),
                (0.32, r),
                (0.45, r * 0.83),
                (0.49, r * 0.47),
                (0.53, r * 0.53),
            ],
            "glaze",
            (144, 172, 164),
            28,
        )
        s.vase(x, z, [(0.527, r * 0.38), (0.535, r * 0.38)], "plain", NAVY, 26)
    for i in range(3):
        rr = 0.28 + i * 0.058
        pts = [
            (
                1.06 + rr * math.cos(k * math.tau / 24),
                0.04 + 0.0014 * k,
                0.47 + rr * 0.69 * math.sin(k * math.tau / 24),
            )
            for k in range(25)
        ]
        s.ribbon(pts, [0.025] * 25, "basket", (157, 123, 80), 7)
    s.timber(-0.35, 0.42, 1.27, 0.68, 0.105, 1.11)
    for x in (-0.72, 0.02):
        for i in range(18):
            a = i * math.tau / 18
            b = (i + 1) * math.tau / 18
            p = (x, 0.28 + 0.27 * math.sin(a), 1.35 + 0.27 * math.cos(a))
            q = (x, 0.28 + 0.27 * math.sin(b), 1.35 + 0.27 * math.cos(b))
            s.limb(p, q, 0.029, 0.029, "plain", DARK, 6)
            if i % 3 == 0:
                s.limb((x, 0.28, 1.35), p, 0.019, 0.014, "wood", BRASS, 5)
        s.limb(
            (x, 0.36, 0.86), (x, 0.65, 2.38), 0.039, 0.033, "wood", (167, 128, 89), 8
        )
    basket_color = (218, 187, 137)
    s.vase(
        -0.36,
        1.2,
        [(0.49, 0.23), (0.63, 0.34), (0.85, 0.36), (0.90, 0.34)],
        "basket",
        basket_color,
        18,
    )


def suncloth(s: MarketMesh) -> None:
    # A suspended half-street tent. Its curved cover leaves a slice of sky down the lane.
    for i in range(15):
        a = i / 15
        b = (i + 1) / 15
        for j in range(8):
            l = j / 8
            r = (j + 1) / 8

            def vertex(x: float, z: float) -> Point:
                return (
                    -7.70 + 10.10 * x,
                    6.25
                    - 0.85 * x
                    - 0.70 * math.sin(x * math.pi)
                    - 0.31 * math.sin(z * math.pi),
                    -2.1 + 4.2 * z + 0.77 * x,
                )

            color = (229, 131, 91) if i in (1, 3, 4, 10, 11, 13) else (247, 228, 181)
            s.face(
                (vertex(a, l), vertex(a, r), vertex(b, r), vertex(b, l)),
                "cloth",
                tint(color, 0.86 + 0.12 * math.cos((i + 0.6) * 0.72)),
            )
    for z in (-2.1, 2.1):
        s.limb(
            (2.36, 5.40, z + 0.77),
            (7.85, 6.68, z + 1.41),
            0.027,
            0.028,
            "plain",
            DARK,
            7,
        )


def bridge(s: MarketMesh) -> None:
    z: float
    # A flat coping carries the walking surface. A voussoir arch spans the water below.
    for j in range(6):
        for i in range(5):
            x = -5.4 + 2.16 * i
            z = -6 + j * 2
            c = (246, 241, 216) if (i + j) % 3 else (239, 235, 211)
            s.face(
                ((x, 0, z), (x, 0, z + 2), (x + 2.16, 0, z + 2), (x + 2.16, 0, z)),
                "stone",
                c,
            )
    for side in (-1, 1):
        x = side * 5.47
        for i in range(24):
            a = -6 + 0.5 * i
            b = a + 0.5

            def underside(z: float) -> float:
                return -2.45 + 2.13 * math.sqrt(max(0.0, 1 - (z / 6) ** 2))

            s.face(
                (
                    (x, 0.06, a),
                    (x, 0.06, b),
                    (x, underside(b), b),
                    (x, underside(a), a),
                ),
                "stone",
                tint((198, 195, 176), 0.91 + 0.07 * (i % 3) / 2),
            )
        s.timber(x, 0.66, 0, 0.16, 0.15, 12.33, (171, 76, 60))
        s.timber(x, 0.30, 0, 0.12, 0.10, 12.24, (179, 87, 66))
        for j in range(9):
            z = -6 + 1.5 * j
            s.box(x, 0.43, z, 0.22, 0.86, 0.22, "wood", RED)
            s.box(x, 0.885, z, 0.28, 0.09, 0.28, "plain", NAVY)
            if j % 2 == 0:
                s.vase(
                    x,
                    z,
                    [(0.92, 0.107), (1.06, 0.096), (1.15, 0.017)],
                    "plain",
                    BRASS,
                    10,
                )


def canal(s: MarketMesh) -> None:
    z: float
    rng = Random(181)
    for j in range(5):
        for i in range(5):
            x = -12.5 + 5 * i
            z = -15 + 6 * j
            c = (204, 238, 223) if (i + j) % 2 else (195, 233, 223)
            s.face(
                ((x, 0, z), (x, 0, z + 6), (x + 5, 0, z + 6), (x + 5, 0, z)), "water", c
            )
    for i in range(135):
        x = rng.uniform(-12.2, 12.2)
        z = rng.uniform(-15, 15)
        length = rng.uniform(0.19, 1.49)
        w = rng.uniform(0.018, 0.079)
        y = 0.015 + i % 3 * 0.001
        c = ((193, 233, 222), (124, 209, 205), (98, 185, 188), (210, 232, 211))[i % 4]
        s.face(
            (
                (x - length * 0.5, y, z),
                (x - 0.17 * length, y, z + w),
                (x + 0.27 * length, y, z + w * 0.73),
                (x + length * 0.5, y, z + w * 0.24),
            ),
            "plain",
            c,
        )
    # The near eave and bank break into indigo/cedar reflected strokes. Keep the
    # middle of the channel open to the painted sky.
    for side in (-1, 1):
        for j in range(150):
            depth = rng.random() ** 1.55
            x = side * (12.4 - depth * 5.4)
            z = rng.uniform(-14.7, 14.7)
            w = rng.uniform(0.07, 0.46) * (1 - depth * 0.65)
            length = rng.uniform(0.21, 1.05)
            tone = (
                (71, 144, 152),
                (87, 151, 151),
                (86, 149, 156),
                (110, 158, 150),
                (102, 156, 153),
                (85, 144, 151),
            )[j % 6]
            y = 0.035 + 0.001 * (j % 5)
            s.face(
                (
                    (x - w, y, z - length),
                    (x + w * 0.70, y, z - length * 0.44),
                    (x + w, y, z),
                    (x + w * 0.24, y, z + length),
                    (x - w * 0.66, y, z + length * 0.33),
                ),
                "plain",
                tone,
            )


def ferry(s: MarketMesh) -> None:
    profile = (
        (-3.2, 0.05, 0.51),
        (-2.56, 0.64, 0.31),
        (-1.51, 0.96, 0.16),
        (0, 1.02, 0.12),
        (1.58, 0.93, 0.18),
        (2.63, 0.52, 0.37),
        (3.32, 0.025, 0.70),
    )
    for side in (-1, 1):
        for (z, w, y), (zz, ww, yy) in itertools.pairwise(profile):
            for j in range(4):
                a = j / 4
                b = (j + 1) / 4

                def row(
                    z: float, w: float, y: float, t: float, side: int = side
                ) -> Point:
                    return (side * w * (0.42 + 0.58 * t), y - 0.04 + t * 0.66, z)

                s.face(
                    (
                        row(z, w, y, a),
                        row(zz, ww, yy, a),
                        row(zz, ww, yy, b),
                        row(z, w, y, b),
                    ),
                    "wood",
                    ((118, 92, 71), (145, 103, 76), (153, 111, 78), (193, 146, 93))[j],
                )
            s.limb(
                row(z, w, y, 1),
                row(zz, ww, yy, 1),
                0.054,
                0.05,
                "plain",
                (207, 162, 99),
                8,
            )
            s.limb(
                row(z, w, y, 0.68),
                row(zz, ww, yy, 0.68),
                0.024,
                0.024,
                "plain",
                JADE,
                6,
            )
            s.face(
                (
                    (0, y + 0.23, z),
                    (side * w * 0.76, y + 0.23, z),
                    (side * ww * 0.76, yy + 0.23, zz),
                    (0, yy + 0.23, zz),
                ),
                "wood",
                (182, 142, 99),
            )
    for z in (-1.53, -0.20, 1.48):
        s.timber(0, 0.69, z, 1.77, 0.085, 0.33)
    for x in (-0.70, 0.70):
        for z in (-1.6, 0.85):
            s.limb((x, 0.68, z), (x * 0.92, 2.16, z), 0.043, 0.034, "wood", DARK, 7)
    for j in range(8):
        x0 = -0.89 + j * 0.2225
        x1 = x0 + 0.2225

        def canopy_y(x: float) -> float:
            return 2.10 + 0.22 * (1 - (x / 0.90) ** 2)

        s.face(
            (
                (x0, canopy_y(x0), -1.78),
                (x0, canopy_y(x0), 1.04),
                (x1, canopy_y(x1), 1.04),
                (x1, canopy_y(x1), -1.78),
            ),
            "cloth",
            IVORY if j % 2 else (75, 127, 149),
        )
    s.limb((-0.93, 0.24, -2.14), (0.65, 1.06, 1.36), 0.028, 0.043, "wood", DARK)
    s.limb(
        (-1.13, 0.15, -2.57), (-0.87, 0.26, -2.01), 0.083, 0.052, "wood", (188, 148, 97)
    )


def _sprig(
    s: MarketMesh,
    p: Point,
    width: float,
    height: float,
    yaw: float,
    mat: str,
    shade: RGB,
    crown: Point | None = None,
) -> None:
    # Folded painted leaf sprays keep an individual branch silhouette from every angle.
    x, y, z = p
    dx = math.cos(yaw) * width / 2
    dz = math.sin(yaw) * width / 2
    dy = height * 0.50
    center = crown or (x, y - height * 0.15, z - width * 0.43)

    def pt(t: float, h: float) -> Point:
        fold = (math.sin(math.pi * t) * 0.13 + 0.048 * (1 - h * h)) * width
        return (
            x + (t * 2 - 1) * dx - fold * math.sin(yaw),
            y + h * dy + 0.10 * t - 0.09 * width * abs(2 * t - 1),
            z + (t * 2 - 1) * dz + fold * math.cos(yaw),
        )

    for j in range(3):
        a, b = j / 3, (j + 1) / 3
        for low, high in ((-1.0, 0.0), (0.0, 1.0)):
            corners = [pt(a, low), pt(a, high), pt(b, high), pt(b, low)]
            # Transfer the crown's ellipsoid normals to every crossing patch.
            # Adjacent sheets thus turn as one painted mass under the same sun.
            normals = [
                normalized(
                    (
                        (xx - center[0]) / (width * width),
                        (yy - center[1]) / (height * height),
                        (zz - center[2]) / (width * width),
                    )
                )
                for xx, yy, zz in corners
            ]
            s.face(
                corners,
                mat,
                shade,
                (
                    (a, (1 - low) / 2),
                    (a, (1 - high) / 2),
                    (b, (1 - high) / 2),
                    (b, (1 - low) / 2),
                ),
                normals=normals,
            )


def willow(s: MarketMesh) -> None:
    rng = Random(292)
    branch(
        s,
        [
            (0, 0, 0),
            (0.03, 0.28, 0.04),
            (0.08, 1.36, 0.16),
            (-0.17, 2.62, 0.20),
            (-0.48, 3.84, 0.38),
        ],
        [0.37, 0.285, 0.224, 0.161, 0.095],
        (156, 133, 98),
        14,
    )
    for i in range(17):
        a = i * 2.39996
        rr = rng.uniform(1.15, 2.86)
        end = (rr * math.cos(a), rng.uniform(3.76, 5.80), rr * math.sin(a))
        mid = (end[0] * 0.6, 2.85 + 0.48 * (i % 3), end[2] * 0.63)
        branch(
            s,
            [(-0.14, 2.15 + 0.34 * (i % 4), 0.16), mid, end],
            [0.145, 0.087, 0.027],
            (154, 131, 98),
            10,
        )
        for j in range(3):
            xx = end[0] + rng.uniform(-0.70, 0.70)
            yy = end[1] + rng.uniform(-0.2, 0.5)
            zz = end[2] + rng.uniform(-0.69, 0.69)
            _sprig(
                s,
                (xx, yy, zz),
                rng.uniform(1.55, 2.35),
                rng.uniform(1.3, 2.1),
                a + j * 0.88,
                "green",
                (
                    224 + rng.randint(0, 29),
                    236 + rng.randint(0, 18),
                    212 + rng.randint(0, 23),
                ),
                (end[0] * 0.74, end[1] - 0.31, end[2] * 0.74),
            )
            if j == 1:
                _sprig(
                    s,
                    (xx + 0.07, yy - 0.13, zz - 0.08),
                    1.48,
                    1.31,
                    a + 2.37,
                    "green",
                    (236, 248, 217),
                    (end[0] * 0.74, end[1] - 0.31, end[2] * 0.74),
                )


def wisteria(s: MarketMesh) -> None:
    rng = Random(409)
    s.timber(0, 0.13, 0.44, 3.82, 0.22, 0.41)
    for j in range(13):
        x = -1.8 + j * 0.295
        _sprig(
            s,
            (x, rng.uniform(-0.39, -0.17), 0.57 + rng.uniform(-0.04, 0.20)),
            rng.uniform(0.56, 0.94),
            rng.uniform(0.99, 1.57),
            rng.uniform(-0.53, 0.53),
            "blossom",
            (251, 242, 236),
        )
