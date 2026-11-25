"""Weathered cliff islands, windswept trees, offerings, banners, and the painted sky."""

from __future__ import annotations

import itertools
import math
import random

from .shrine_mesh import (
    CREAM,
    GOLD,
    INK,
    OCHRE,
    SLATE,
    WHITE,
    Point,
    Sculpture,
    offset,
    sub,
    tint,
)


def _ridge(s: Sculpture) -> None:
    """Cluster folded rock pinnacles under small summit copses."""
    rng = random.Random(671)
    for cx, cz, radius, base, top, slant in (
        (0, 0, 7.4, -20.0, 15.5, 2.1),
        (-5.6, 2.8, 4.9, -19.0, 9.7, -1.3),
        (5.9, 1.4, 4.8, -21.0, 10.3, 0.6),
        (-1.7, -4.7, 4.1, -19.0, 8.4, 0.8),
    ):
        sides = 16
        az = [(k + rng.uniform(-0.17, 0.17)) * math.tau / sides for k in range(sides)]
        spines = [rng.uniform(0.77, 1.13) for _ in az]
        layers = []
        for j, (t, rad) in enumerate(
            (
                (0, 1.32),
                (0.23, 1.12),
                (0.37, 0.89),
                (0.51, 0.94),
                (0.66, 0.70),
                (0.70, 0.69),
                (0.78, 0.49),
                (0.84, 0.46),
                (0.90, 0.29),
                (0.96, 0.19),
                (1, 0.105),
            )
        ):
            row = []
            for k, a in enumerate(az):
                rr = radius * spines[k] * rad * (1 + 0.055 * math.sin(j * 0.72 + k))
                bend = slant * t + math.sin(t * 5.0) * 0.34
                yy = (
                    base
                    + (top - base) * t
                    + (0.46 * math.cos(a * 3 + 0.7) + 0.34 * math.sin(a * 2))
                    * (0.6 + rad)
                )
                row.append(
                    (cx + bend + rr * math.cos(a), yy, cz + 0.8 * t + rr * math.sin(a))
                )
            layers.append(row)
        for j, (lo, hi) in enumerate(itertools.pairwise(layers)):
            for k, a in enumerate(az):
                n = (k + 1) % sides
                sun = 0.5 + 0.5 * math.cos(a + 1.9)
                split = 0.13 * max(0, math.cos(a * 5 + cx))
                val = 0.79 + 0.21 * sun - split
                if j in (5, 7):
                    val *= 0.89
                rocky = tint((223, 240, 249), val)
                moss = j >= 8 and (k * 5 + j) % 7 < 3
                mat = "flag" if moss else "stone"
                c = tint((171, 200, 177), val) if moss else rocky
                # Each fracture has metre-scaled texture detail up its flank.
                u = (0.181 * k + 0.11 * j) % 0.52
                v = (0.095 * j + 0.05 * k) % 0.52
                s.face(
                    (lo[k], hi[k], hi[n], lo[n]),
                    mat,
                    c,
                    (
                        (u, v + 0.44),
                        (u + 0.025, v),
                        (u + 0.42, v + 0.02),
                        (u + 0.40, v + 0.44),
                    ),
                )
        crown = (cx + slant - 0.34, top + 0.46, cz + 0.8)
        for k in range(sides):
            s.face(
                (layers[-1][k], crown, layers[-1][(k + 1) % sides]),
                "slate",
                (164, 194, 175),
            )
        # Distant island pines are genuinely small; their broken crowns interrupt the skyline.
        for k in range(5):
            a = k * 2.41
            off = rng.uniform(0.08, 0.78)
            tx = crown[0] + off * math.cos(a)
            tz = crown[2] + off * math.sin(a)
            ty = top - 0.30
            h = rng.uniform(0.62, 1.72)
            s.limb(
                (tx, ty, tz),
                (tx + h * 0.09, ty + h, tz),
                0.089,
                0.023,
                "plain",
                (76, 93, 102),
                5,
            )
            for tier in range(3):
                yy = ty + h * (0.44 + 0.22 * tier)
                rr = h * (0.30 - 0.064 * tier)
                s.vase(
                    tx + (0.08 * tier) * h,
                    tz,
                    [(yy, rr * 0.77), (yy + 0.06, rr), (yy + 0.22 * h, rr * 0.10)],
                    "plain",
                    (78, 105, 111),
                    6,
                    phase=tier * 0.62,
                )


def rock(s: Sculpture, distant: bool = False) -> None:
    if distant:
        _ridge(s)
        return
    rng = random.Random(441)
    sides = 19
    angles = [(i + rng.uniform(-0.16, 0.16)) * math.tau / sides for i in range(sides)]
    weights = [rng.uniform(0.76, 1.05) for _ in angles]
    profile = [
        (-25, 0.23),
        (-17, 0.54),
        (-10, 0.87),
        (-4.9, 1.06),
        (-1.6, 1.10),
        (-0.18, 0.98),
    ]
    radius = 7.5
    rings = []
    for j, (y, rad) in enumerate(profile):
        row = []
        for i, a in enumerate(angles):
            rr = rad * weights[i] * rng.uniform(0.95, 1.05)
            dy = 0 if j == len(profile) - 1 else rng.uniform(-1.0, 1.0)
            row.append(
                (
                    rr * radius * math.cos(a) + 0.06 * y,
                    y + dy,
                    rr * radius * math.sin(a),
                )
            )
        rings.append(row)
    for j, (low, hi) in enumerate(itertools.pairwise(rings)):
        for i in range(sides):
            k = (i + 1) % sides
            c = rng.choice(
                [(120, 151, 156), (153, 166, 171), (169, 169, 172), (124, 143, 155)]
            )
            mat = "stone"
            s.face((low[i], hi[i], hi[k]), mat, c)
            s.face((low[i], hi[k], low[k]), mat, tint(c, 0.95))
    top = rings[-1]
    center = (
        sum(v[0] for v in top) / sides,
        max(v[1] for v in top) + 0.01,
        sum(v[2] for v in top) / sides,
    )
    for i in range(sides):
        s.face(
            (top[i], center, top[(i + 1) % sides]),
            "stone",
            tint((105, 139, 119), rng.uniform(0.8, 1)),
        )


def foliage(
    s: Sculpture, a: Point, b: Point, width: float, typ: str, angle: float, tone: float
) -> None:
    """Bent double wedge: stalk occupies the bottom texel of the painted branch."""
    side = (math.cos(angle) * width, 0.11 * width, math.sin(angle) * width)
    mid = offset(a, sub(b, a), 0.54)
    left = offset(mid, side, -1.0)
    right = offset(mid, side, 1.0)
    a0, a1 = offset(a, side, -0.45), offset(a, side, 0.45)
    b0, b1 = offset(b, side, -0.79), offset(b, side, 0.79)
    color = tint(WHITE, tone)
    s.face((a0, left, right, a1), typ, color, ((0, 1), (0, 0.46), (1, 0.46), (1, 1)))
    s.face((left, b0, b1, right), typ, color, ((0, 0.46), (0, 0), (1, 0), (1, 0.46)))


def tree(s: Sculpture, style: str) -> None:
    split = style == "cedar"
    maple = style == "maple"
    rng = random.Random({"cedar": 81, "pine": 903, "maple": 327}[style])
    height = 8.5 if split else 6.2 if maple else 5.8
    lean = -1.95 if split else 0.87 if maple else 1.43

    def trunk(t: float) -> Point:
        return (
            lean * t**1.35 + 0.32 * math.sin(t * 5.5),
            height * t,
            0.54 * math.sin(t * 4.4 + 0.4) * t,
        )

    h = [0, 0.13, 0.32, 0.51, 0.69, 0.85, 1.0]
    s.ribbon(
        [trunk(t) for t in h],
        [
            0.72 * (1 - t) ** 0.77 + 0.045 if split else 0.38 * (1 - t) ** 0.83 + 0.028
            for t in h
        ],
        "bark",
        (205, 191, 173),
        10,
    )
    for i in range(8 if split else 5):
        a = i * math.tau / (8 if split else 5) + rng.uniform(-0.3, 0.3)
        span = rng.uniform(0.97, 2.05) if split else rng.uniform(0.64, 1.16)
        s.ribbon(
            [
                trunk(0.10),
                (math.cos(a) * span * 0.6, 0.23, math.sin(a) * span * 0.6),
                (math.cos(a + 0.17) * span, -0.13, math.sin(a + 0.17) * span),
            ],
            [0.29 if split else 0.17, 0.16, 0.033],
            "bark",
            (192, 176, 153),
        )
    if split:
        s.ribbon(
            [
                trunk(0.32),
                (0.72, 4.27, 0.19),
                (1.47, 5.86, -0.21),
                (1.18, 7.46, -0.52),
                (1.38, 8.9, -0.78),
            ],
            [0.52, 0.40, 0.28, 0.18, 0.02],
            "bark",
            (200, 185, 165),
            10,
        )
        for i in range(6):
            p = trunk(0.81 + rng.random() * 0.09)
            s.limb(
                p,
                (
                    p[0] + rng.uniform(-0.28, 0.24),
                    p[1] + rng.uniform(0.7, 1.42),
                    p[2] + rng.uniform(-0.25, 0.25),
                ),
                0.11,
                0.012,
                "plain",
                (196, 168, 129),
                5,
            )
    for j in range(13 if maple else 12):
        q = (j + 0.42) / (13 if maple else 12)
        t = 0.25 + 0.69 * q
        a = j * 2.40 + rng.uniform(-0.38, 0.38)
        length = (1.5 + 2.6 * (1 - q) ** 0.7) * (1.08 if split else 0.88)
        if split and j % 4 == 1:
            length *= 0.6
        p = trunk(t)
        dx, dz = math.cos(a), math.sin(a)
        elbow = (
            p[0] + dx * length * 0.36,
            p[1] + length * (0.28 if maple else -0.05),
            p[2] + dz * length * 0.36,
        )
        knuckle = (
            p[0] + dx * length * 0.76,
            p[1] + length * (0.42 if maple else 0.07),
            p[2] + dz * length * 0.76,
        )
        tip = (
            p[0] + dx * length,
            p[1] + length * (0.65 if maple else 0.27),
            p[2] + dz * length,
        )
        r = 0.10 + 0.095 * (1 - q)
        s.ribbon(
            [p, elbow, knuckle, tip],
            [r, r * 0.72, r * 0.32, 0.011],
            "bark",
            (190, 177, 163),
            7,
        )
        for k in range(4):
            side = -1 if k % 2 else 1
            ang = a + side * (0.46 + 0.65 * (k // 2))
            start = knuckle if k < 2 else elbow
            span = (
                (0.78 if maple else 1.14) * rng.uniform(0.81, 1.19) * (1.12 - 0.29 * q)
            )
            end = (
                start[0] + math.cos(ang) * span,
                start[1] + span * (0.68 if maple else 0.36),
                start[2] + math.sin(ang) * span,
            )
            s.limb(
                start, end, 0.058 if split else 0.041, 0.011, "bark", (177, 159, 140), 5
            )
            for kk in range(3):
                ang2 = ang + (kk - 1) * 0.62
                xx, zz = math.cos(ang2), math.sin(ang2)
                root = (end[0] - 0.28 * xx, end[1] - 0.24, end[2] - 0.28 * zz)
                size = (0.91 if maple else 1.08) * rng.uniform(0.83, 1.14)
                dest = (
                    root[0] + xx * size,
                    root[1] + size * (0.86 if kk == 1 else 0.51),
                    root[2] + zz * size,
                )
                foliage(
                    s,
                    root,
                    dest,
                    size * (0.57 if maple else 0.66),
                    "maple" if maple else "pine",
                    ang2 + math.pi / 2,
                    rng.uniform(0.85, 1.0),
                )
    if maple:
        for _ in range(61):
            theta = rng.random() * math.tau
            rr = 0.48 + 3.7 * rng.random() ** 0.76
            x, z = rr * math.cos(theta), rr * math.sin(theta)
            leaf_radius = rng.uniform(0.028, 0.080)
            ang = rng.random() * math.tau
            y = rng.uniform(0.011, 0.021)
            pts = [(x, y + 0.013, z)]
            for j in range(11):
                a = ang + j * math.tau / 11
                length = leaf_radius * (1 if j % 2 == 0 else 0.37)
                pts.append(
                    (x + math.cos(a) * length, y, z + math.sin(a) * length * 0.77)
                )
            leaf_color = rng.choice(
                ((195, 86, 51), (223, 126, 63), (153, 63, 52), (192, 107, 57))
            )
            for j in range(11):
                s.face((pts[0], pts[1 + (j + 1) % 11], pts[j + 1]), "plain", leaf_color)


def banner(s: Sculpture) -> None:
    s.vase(0, 0, [(0, 0.28), (0.13, 0.28), (0.22, 0.20)], "stone", SLATE, 8)
    s.limb((0, 0.18, 0), (0, 4.13, 0), 0.085, 0.045, "bark", (168, 144, 112), 8)
    s.limb((-0.12, 3.74, 0), (1.18, 3.74, 0), 0.058, 0.043, "bronze", GOLD, 8)
    s.vase(0, 0, [(3.88, 0.11), (4.04, 0.10), (4.29, 0.02)], "plain", GOLD, 7)

    def p(u: float, v: float) -> Point:
        return (
            0.10 + u * 0.98 + 0.19 * v * v,
            3.68 - v * 2.40 + 0.16 * v**3 * (0.4 + math.sin(6 * u)),
            0.12 * math.sin(5.4 * v + u) + 0.41 * v * v,
        )

    for i in range(4):
        for j in range(8):
            a, b = i / 4, (i + 1) / 4
            lo, hi = j / 8, (j + 1) / 8
            pts = (p(a, lo), p(b, lo), p(b, hi), p(a, hi))
            col = (99, 133, 161) if j > 0 else (245, 191, 111)
            s.face(pts, "silk", col, ((a, lo), (b, lo), (b, hi), (a, hi)))
    # Enamel rings sewn on both faces of the fluttering cloth.
    x, y, z = p(0.5, 0.31)
    s.emblem(x, y, z - 0.12, 0.26, color=GOLD)
    s.emblem(x, y, z + 0.09, 0.26, color=GOLD)


def rope(s: Sculpture) -> None:
    def pos(t: float) -> Point:
        return (
            t * 7.8 - 3.9,
            -0.66 * math.sin(math.pi * t),
            0.04 * math.sin(4 * math.pi * t),
        )

    for strand in range(3):
        rings = []
        for i in range(111):
            t = i / 110
            x, y, z = pos(t)
            phase = t * math.tau * 11 + strand * math.tau / 3
            size = 0.052 + 0.025 * math.sin(t * math.pi) ** 2
            y += size * 0.83 * math.sin(phase)
            z += size * 0.83 * math.cos(phase)
            rings.append(
                [
                    (
                        x,
                        y + size * math.sin(j * math.tau / 5),
                        z + size * math.cos(j * math.tau / 5),
                    )
                    for j in range(5)
                ]
            )
        s.rings(
            rings, "plain", ((182, 152, 109), (205, 175, 123), (160, 131, 91))[strand]
        )
    for i in range(9):
        x, y, z = pos(0.07 + i * 0.107)
        s.limb((x, y, z), (x + 0.02, y - 0.17, z), 0.027, 0.021, "plain", OCHRE, 5)
        if i % 2:
            s.ribbon(
                [
                    (x, y - 0.16, z),
                    (x - 0.025, y - 0.43, z + 0.04),
                    (x + 0.03, y - 0.65, z + 0.03),
                ],
                [0.045, 0.095, 0.063],
                "silk",
                (216, 169, 93),
                7,
            )
        else:
            for j in range(3):
                s.box(
                    x + j * 0.061,
                    y - 0.20 - j * 0.112,
                    z + j * 0.016,
                    0.145,
                    0.17,
                    0.021,
                    "silk",
                    (255, 248, 221),
                )


def altar(s: Sculpture) -> None:
    for x in (-0.76, 0.76):
        for z in (-0.34, 0.34):
            s.box(x, 0.46, z, 0.12, 0.92, 0.12, "lacquer", WHITE)
    for y in (0.27, 0.93):
        s.box(0, y, 0, 1.96, 0.095, 0.96, "lacquer", WHITE)
    s.box(0, 0.996, 0, 2.03, 0.035, 1.02, "plain", OCHRE)
    for x in (-0.66, 0.66):
        s.vase(
            x,
            0,
            [
                (1, 0.09),
                (1.04, 0.14),
                (1.20, 0.13),
                (1.28, 0.085),
                (1.35, 0.06),
                (1.40, 0.07),
            ],
            "plain",
            (215, 222, 212),
            11,
        )
    s.vase(
        0,
        0,
        [(1.00, 0.15), (1.07, 0.22), (1.24, 0.27), (1.28, 0.29)],
        "bronze",
        GOLD,
        12,
    )
    for x in (-0.05, 0.04, 0.09):
        s.limb(
            (x, 1.26, 0),
            (x + 0.08, 1.72, 0.035),
            0.010,
            0.008,
            "plain",
            (110, 82, 60),
            4,
        )


def stones(s: Sculpture) -> None:
    for x, z, sz, yaw in (
        (-0.63, 0.28, 0.76, 0.1),
        (0.08, -0.25, 1, 0.26),
        (0.73, 0.3, 0.62, 0.4),
    ):
        s.vase(
            x,
            z,
            [
                (0, 0.46 * sz),
                (0.15 * sz, 0.46 * sz),
                (0.21 * sz, 0.34 * sz),
                (0.31 * sz, 0.29 * sz),
                (1.07 * sz, 0.28 * sz),
                (1.23 * sz, 0.20 * sz),
                (1.31 * sz, 0.04 * sz),
            ],
            "stone",
            (176, 185, 189),
            8,
            yaw,
        )
        for i in range(3):
            s.box(
                x + 0.02 * (i % 2),
                (0.61 + i * 0.13) * sz,
                z - 0.26 * sz,
                0.075 * sz,
                0.043 * sz,
                0.016,
                "plain",
                (57, 78, 92),
            )


def crest(s: Sculpture) -> None:
    def ring(ro: float, ri: float, color: tuple[int, int, int], y: float) -> None:
        for i in range(72):
            a, b = math.tau * i / 72, math.tau * (i + 1) / 72
            s.face(
                [
                    (math.cos(i) * r, y, math.sin(i) * r)
                    for i, r in ((a, ro), (a, ri), (b, ri), (b, ro))
                ],
                "plain",
                color,
            )

    ring(4.3, 4.23, (171, 148, 107), 0.008)
    ring(4.10, 4.065, (143, 142, 133), 0.01)
    s.emblem(0, 0.012, 0, 1.75, color=(153, 151, 128), horizontal=True)
    for i in range(16):
        a = math.tau * i / 16
        s.face(
            [
                (math.cos(a + t) * r, 0.014, math.sin(a + t) * r)
                for t, r in ((-0.033, 4.0), (0, 3.70), (0.033, 4.0))
            ],
            "plain",
            (177, 155, 109),
        )


def lanterns(s: Sculpture) -> None:
    for i, (x, y, z) in enumerate(
        ((-0.80, -0.44, 0), (0, 0, 0.05), (0.82, -0.24, -0.04))
    ):
        s.limb((x, 0.81, 0), (x, y + 0.44, z), 0.019, 0.013, "bark", INK, 5)
        profile = [
            (y - 0.40, 0.12),
            (y - 0.34, 0.21),
            (y - 0.17, 0.265),
            (y + 0.15, 0.27),
            (y + 0.32, 0.21),
            (y + 0.38, 0.12),
        ]
        s.vase(x, z, profile, "silk", CREAM if i != 1 else (255, 169, 109), 12)
        for j in range(5):
            yy = y - 0.26 + j * 0.13
            r = 0.266 if j in (1, 2, 3) else 0.235
            s.vase(x, z, [(yy, r), (yy + 0.013, r)], "plain", (176, 128, 91), 12)
        s.vase(x, z, [(y - 0.47, 0.065), (y - 0.41, 0.14)], "bronze", GOLD, 8)
        s.limb(
            (x, y - 0.45, z),
            (x + 0.045, y - 0.69, z),
            0.025,
            0.034,
            "plain",
            (163, 58, 50),
            5,
        )


def votive(s: Sculpture) -> None:
    rng = random.Random(82)
    for x in (-1.08, 1.08):
        s.vase(x, 0, [(0, 0.20), (0.10, 0.21), (0.24, 0.14)], "stone", SLATE, 8)
        s.box(x, 1.17, 0, 0.15, 2.15, 0.15, "lacquer", WHITE)
    for row in range(3):
        y = 0.68 + row * 0.45
        s.limb(
            (-1.05, y + 0.30, 0), (1.05, y + 0.30, 0), 0.035, 0.035, "plain", OCHRE, 5
        )
        for i in range(6):
            z = rng.uniform(-0.1, 0.06)
            x = -0.81 + i * 0.33 + rng.uniform(-0.03, 0.03)
            s.limb(
                (x, y + 0.30, 0),
                (x - 0.03, y + 0.17, z),
                0.014,
                0.013,
                "plain",
                (168, 61, 49),
                4,
            )
            s.face(
                [
                    (x - 0.12, y + 0.12, z),
                    (x, y + 0.20, z),
                    (x + 0.12, y + 0.13, z),
                    (x + 0.13, y - 0.055, z),
                    (x - 0.13, y - 0.055, z),
                ],
                "plain",
                tint(CREAM, rng.uniform(0.76, 1)),
            )
            s.box(x, y + 0.05, z - 0.01, 0.077, 0.021, 0.016, "plain", (133, 94, 71))
    s.box(0, 2.15, 0, 2.67, 0.15, 0.59, "roof", (185, 195, 209))


def clouds(s: Sculpture) -> None:
    # Soft bands intersect with the cloud levels in the panorama, retaining genuine
    # parallax around the nearest floating islands as the player crosses the bridge.
    rng = random.Random(127)
    for i in range(8):
        x, z = rng.uniform(-12, 12), rng.uniform(-3.5, 3.5)
        reach = rng.uniform(8, 19)
        depth = rng.uniform(2.3, 5.0)
        for k in range(14):
            a, b = k * math.tau / 14, (k + 1) * math.tau / 14
            c0 = (x, 1.12 + i * 0.38, z)
            edge = []
            for aa in (a, b):
                rad = 1 + 0.09 * math.sin(aa * 4 + i)
                edge.append(
                    (
                        x + math.cos(aa) * reach * rad,
                        i * 0.39 + 0.15 * math.sin(aa * 2),
                        z + math.sin(aa) * depth * rad,
                    )
                )
            s.face(
                (edge[0], c0, edge[1]),
                "plain",
                colors=((132, 155, 178), (209, 211, 211), (154, 173, 190)),
            )


def panorama(s: Sculpture) -> None:
    segments = 64

    def pt(a: float, phi: float) -> Point:
        rad = 345 * math.cos(phi)
        return math.sin(a) * rad, 345 * math.sin(phi), math.cos(a) * rad

    for i in range(segments):
        a = -math.pi + math.tau * i / segments
        b = a + math.tau / segments

        # Mirror at the edge of each half-cylinder, away from the play axis.
        def u(angle: float) -> float:
            q = (angle / math.pi + 0.5) % 2
            return q if q < 1 else 2 - q

        for j in range(24):
            lo = math.radians(-89.98 + 179.96 * j / 24)
            hi = math.radians(-89.98 + 179.96 * (j + 1) / 24)
            v0 = 0.5 - lo / math.pi
            v1 = 0.5 - hi / math.pi
            s.face(
                (pt(a, lo), pt(a, hi), pt(b, hi), pt(b, lo)),
                "sky",
                uvs=((u(a), v0), (u(a), v1), (u(b), v1), (u(b), v0)),
            )
