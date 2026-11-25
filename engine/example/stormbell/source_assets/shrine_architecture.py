"""Profiles and joinery for the lantern road, its gates, bridge, and bell court."""

from __future__ import annotations

import itertools
import math
import random

from .shrine_mesh import (
    GOLD,
    INK,
    OCHRE,
    SLATE,
    WHITE,
    Point,
    Sculpture,
    tint,
)

BRONZE = (179, 180, 151)
LACQUER = (249, 231, 226)
DARK = (65, 62, 68)


def roof(
    s: Sculpture,
    x: float,
    y: float,
    z: float,
    w: float,
    d: float,
    h: float,
    *,
    gilded: bool = True,
) -> None:
    """A tiled hip roof rises gently at the eave and kicks up at all four corners."""
    ridge = max(0.08, w / 2 - d * 0.40)

    def roofpoint(face: int, u: float, t: float) -> Point:
        ou = -1 + 2 * u
        if face in (0, 2):
            xx = ou * (w / 2 * (1 - t) + ridge * t)
            zz = (-1 if face == 0 else 1) * d / 2 * (1 - t)
            lift = 0.115 * h * abs(ou) ** 3.7 * (1 - t) ** 2
        else:
            xx = (-1 if face == 1 else 1) * (w / 2 * (1 - t) + ridge * t)
            zz = ou * d / 2 * (1 - t)
            lift = 0.115 * h * abs(ou) ** 3.7 * (1 - t) ** 2
        return x + xx, y + h * t**1.45 + lift, z + zz

    def lower(p: Point) -> Point:
        return p[0], p[1] - 0.13, p[2]

    for side in range(4):
        wide = side in (0, 2)
        cols = max(4, round((w if wide else d) / 0.85))
        for i in range(cols):
            a, b = i / cols, (i + 1) / cols
            for j in range(4):
                lo, hi = j / 4, (j + 1) / 4
                corners = [
                    roofpoint(side, a, lo),
                    roofpoint(side, b, lo),
                    roofpoint(side, b, hi),
                    roofpoint(side, a, hi),
                ]
                if side in (0, 3):
                    corners.reverse()
                s.face(
                    corners,
                    "roof",
                    tint((230, 235, 250), 0.93 + 0.06 * ((i * 7 + j) % 5) / 4),
                )
            e, e2 = roofpoint(side, a, 0), roofpoint(side, b, 0)
            s.face((e, e2, lower(e2), lower(e)), "plain", (61, 62, 84))
            s.limb(e, e2, 0.060, 0.060, "plain", (156, 151, 149), 6)
            # Individual raised kawara ribs and rounded eave end caps catch rim light.
            if i % 2 == 0 or w < 7:
                pts = [roofpoint(side, a, t) for t in (0, 0.28, 0.60, 0.96)]
                s.ribbon(pts, [0.065, 0.070, 0.058, 0.040], "plain", (91, 109, 133), 5)
            if i in (0, cols - 1) and gilded:
                p = roofpoint(side, a if i == 0 else b, 0)
                s.vase(
                    p[0],
                    p[2],
                    [(p[1] - 0.17, 0.055), (p[1] + 0.08, 0.10), (p[1] + 0.30, 0.026)],
                    "plain",
                    GOLD,
                    7,
                )
        p0, p1 = roofpoint(side, 0, 0.008), roofpoint(side, 1, 0.008)
        center = (x, y - 0.25, z)
        s.face((p0, p1, center), "plain", (57, 49, 55))
    s.limb(
        (x - ridge - 0.16, y + h + 0.04, z),
        (x + ridge + 0.16, y + h + 0.04, z),
        0.12,
        0.12,
        "plain",
        INK,
        8,
    )
    if gilded:
        for sign in (-1, 1):
            p = (x + sign * ridge, y + h, z)
            s.ribbon(
                [
                    p,
                    (p[0] + sign * 0.31, p[1] + 0.19, z),
                    (p[0] + sign * 0.46, p[1] + 0.58, z + 0.05),
                ],
                [0.15, 0.11, 0.025],
                "plain",
                GOLD,
                7,
            )


def foundation(
    s: Sculpture, x: float, z: float, w: float, d: float, y: float = 0
) -> None:
    s.box(x, y + 0.13, z, w + 0.45, 0.26, d + 0.45, "stone", (200, 210, 225))
    s.box(x, y + 0.37, z, w, 0.26, d, "stone", (153, 169, 192))
    s.box(x, y + 0.55, z, w + 0.16, 0.12, d + 0.16, "plain", (148, 156, 171))


def column(s: Sculpture, x: float, z: float, base: float, h: float, r: float) -> None:
    s.vase(
        x,
        z,
        [
            (base, r * 1.28),
            (base + 0.14, r * 1.38),
            (base + 0.25, r * 1.12),
            (base + 0.30, r),
        ],
        "stone",
        SLATE,
        10,
    )
    s.vase(
        x,
        z,
        [(base + 0.26, r), (base + h * 0.70, r * 0.93), (base + h, r * 0.91)],
        "lacquer",
        LACQUER,
        11,
    )
    for yy in (base + 0.43, base + h - 0.30):
        s.vase(x, z, [(yy, r * 1.045), (yy + 0.075, r * 1.045)], "bronze", GOLD, 11)
    for i, k in enumerate((1.42, 1.85, 2.25)):
        s.box(
            x,
            base + h - 0.25 + i * 0.115,
            z,
            r * 2 * k,
            0.115,
            r * 2 * k,
            "plain",
            (112, 60, 55) if i != 1 else OCHRE,
        )


def terrace(s: Sculpture) -> None:
    # Build the tread from fitted, irregular quadrilaterals with faint bevels and seams.
    rng = random.Random(752)
    s.box(0, -1.26, 0, 8, 2.03, 6, "stone", (121, 139, 163))
    for row in range(5):
        zz = -3 + row * 1.2
        edges = [-4.0]
        while edges[-1] < 3.10:
            edges.append(min(4.0, edges[-1] + rng.uniform(1.02, 2.0)))
        if edges[-1] < 4:
            edges.append(4.0)
        for left, right in itertools.pairwise(edges):
            if right - left < 0.06:
                continue
            left += 0.013
            right -= 0.013
            z0, z1 = zz + 0.011, zz + 1.188
            c = tint(WHITE, rng.uniform(0.84, 1.0))
            u0, v0 = rng.uniform(0.03, 0.32), rng.uniform(0.02, 0.21)
            u1, v1 = rng.uniform(0.74, 0.98), rng.uniform(0.69, 0.98)
            if (row + round(right * 11)) % 2:
                u0, u1 = u1, u0
            s.face(
                [
                    (left, -0.004, z0),
                    (left, -0.004, z1),
                    (right, -0.004, z1),
                    (right, -0.004, z0),
                ],
                "slate" if row % 3 else "flag",
                c,
                ((u0, v1), (u0, v0), (u1, v0), (u1, v1)),
            )
            if rng.random() < 0.36:
                # Narrow, irregular slate veins recessed into individual flagstones.
                x = (left + right) * 0.5
                a = rng.uniform(-0.33, 0.33)
                s.face(
                    (
                        (x, -0.002, z0),
                        (x + 0.018, -0.002, z0),
                        (x + a, -0.002, z0 + 0.45),
                    ),
                    "plain",
                    (85, 102, 121),
                )


def stair(s: Sculpture) -> None:
    rng = random.Random(71)
    for k in range(16):
        z = k * 0.75 + 0.375
        y = (k + 1) * 0.15
        s.box(0, y - 1.54, z, 9, 2.9, 0.75, "stone", (150, 164, 179))
        joints = [-4.5]
        while joints[-1] < 3.54:
            joints.append(min(4.5, joints[-1] + rng.uniform(1.3, 2.1)))
        if joints[-1] < 4.5:
            joints.append(4.5)
        for left, right in itertools.pairwise(joints):
            s.box(
                (left + right) / 2,
                y - 0.073,
                z,
                right - left - 0.012,
                0.146,
                0.748,
                "slate" if rng.random() > 0.35 else "flag",
                tint(WHITE, rng.uniform(0.83, 1)),
            )
        s.box(0, y - 0.058, z - 0.354, 9.02, 0.034, 0.048, "plain", (129, 142, 153))
        for xx in (-4.48, 4.48):
            s.box(xx, y + 0.075, z, 0.30, 0.15, 0.75, "stone", (138, 151, 165))
    for side in (-1, 1):
        x = side * 4.65
        s.limb((x, 0.36, 0), (x, 2.77, 12), 0.13, 0.13, "stone", SLATE, 4)


def gate(s: Sculpture) -> None:
    for side in (-1, 1):
        s.limb(
            (side * 4.22, 0.04, 0),
            (side * 3.92, 7.05, 0),
            0.37,
            0.29,
            "lacquer",
            LACQUER,
            14,
        )
        s.vase(
            side * 4.22,
            0,
            [(0, 0.59), (0.15, 0.61), (0.29, 0.48), (0.62, 0.44)],
            "stone",
            (164, 178, 193),
            12,
        )
        s.vase(side * 4.17, 0, [(0.71, 0.375), (0.82, 0.38)], "bronze", GOLD, 12)
    s.box(0, 5.35, 0, 10.1, 0.30, 0.40, "lacquer", WHITE)
    s.box(0, 5.53, 0, 10.2, 0.07, 0.43, "plain", (228, 138, 87))
    profile = [
        (-5.65, 7.34),
        (-4.65, 7.11),
        (-2.6, 6.96),
        (0, 6.92),
        (2.6, 6.96),
        (4.65, 7.11),
        (5.65, 7.34),
    ]
    for (x, y), (xx, yy) in itertools.pairwise(profile):
        s.rings(
            [
                [
                    (x, y - 0.32, -0.32),
                    (x, y - 0.32, 0.32),
                    (xx, yy - 0.32, 0.32),
                    (xx, yy - 0.32, -0.32),
                ],
                [(x, y, -0.39), (x, y, 0.39), (xx, yy, 0.39), (xx, yy, -0.39)],
            ],
            "lacquer",
            LACQUER,
        )
        s.rings(
            [
                [(x, y, -0.46), (x, y, 0.46), (xx, yy, 0.46), (xx, yy, -0.46)],
                [
                    (x, y + 0.16, -0.50),
                    (x, y + 0.16, 0.50),
                    (xx, yy + 0.16, 0.50),
                    (xx, yy + 0.16, -0.50),
                ],
            ],
            "plain",
            INK,
        )
    s.box(0, 6.12, -0.36, 0.94, 1.56, 0.14, "bronze", GOLD)
    s.box(0, 6.12, -0.46, 0.77, 1.38, 0.08, "plain", (37, 64, 76))
    s.emblem(0, 6.13, -0.512, 0.285)


def bronze_lantern(s: Sculpture) -> None:
    s.vase(
        0,
        0,
        [
            (0, 0.59),
            (0.12, 0.58),
            (0.28, 0.43),
            (0.36, 0.42),
            (0.45, 0.32),
            (0.50, 0.27),
            (0.65, 0.21),
            (1.17, 0.18),
            (1.26, 0.32),
            (1.36, 0.29),
            (1.45, 0.54),
            (1.53, 0.58),
        ],
        "stone",
        (168, 180, 183),
        8,
    )
    s.vase(0, 0, [(1.55, 0.38), (2.09, 0.36)], "silk", (255, 228, 151), 8, math.pi / 8)
    for i in range(8):
        a = math.pi / 8 + i * math.tau / 8
        x, z = 0.38 * math.cos(a), 0.38 * math.sin(a)
        s.limb((x, 1.51, z), (x, 2.12, z), 0.035, 0.030, "plain", DARK, 5)
    s.vase(
        0,
        0,
        [
            (2.08, 0.42),
            (2.17, 0.64),
            (2.23, 0.59),
            (2.35, 0.36),
            (2.48, 0.17),
            (2.53, 0.22),
            (2.58, 0.12),
            (2.75, 0.04),
        ],
        "bronze",
        BRONZE,
        8,
        math.pi / 8,
    )
    for yy in (1.64, 1.99):
        s.vase(0, 0, [(yy, 0.389), (yy + 0.024, 0.389)], "plain", OCHRE, 8, math.pi / 8)


def bridge_deck(s: Sculpture) -> None:
    for x in (-4.65, -2.25, 0, 2.25, 4.65):
        s.box(x, -0.43, 0, 0.33, 0.62, 6, "bark", (153, 140, 149))
    for i in range(14):
        z = -3 + (i + 0.5) * 6 / 14
        s.box(
            0,
            -0.10,
            z,
            10.1,
            0.20,
            6 / 14 - 0.012,
            "deck",
            tint((254, 241, 236), 0.86 + 0.14 * (i * 7 % 11) / 10),
        )
        for x in (-4.64, 4.64):
            s.vase(x, z, [(0.001, 0.035), (0.008, 0.03)], "plain", INK, 6)
    for z in (-2.75, 2.75):
        s.box(0, -0.82, z, 10.64, 0.27, 0.34, "plain", (95, 66, 62))


def rail(s: Sculpture) -> None:
    for z in (-2.94, 0, 2.94):
        s.box(0, 0.58, z, 0.25, 1.16, 0.25, "lacquer", WHITE)
        s.box(0, 1.17, z, 0.36, 0.09, 0.36, "plain", OCHRE)
        s.vase(0, z, [(1.19, 0.15), (1.26, 0.13), (1.30, 0.055)], "bronze", GOLD, 8)
    for y, w, h in ((0.26, 0.15, 0.13), (0.80, 0.14, 0.16), (1.06, 0.22, 0.11)):
        s.box(0, y, 0, w, h, 6, "lacquer", LACQUER)
    for i in range(8):
        z = -2.62 + i * 0.75
        s.box(0, 0.53, z, 0.09, 0.47, 0.10, "lacquer", tint(WHITE, 0.84))


def bridge_gallery(s: Sculpture) -> None:
    # A single six-metre covered bay, open to the sky at the central dueling span.
    for x in (-5.1, 5.1):
        for z in (-2.65, 2.65):
            column(s, x, z, 0, 4.6, 0.18)
            s.limb(
                (x, 3.25, z), (x * 0.77, 4.58, z), 0.105, 0.10, "lacquer", LACQUER, 4
            )
        s.box(x, 4.62, 0, 0.31, 0.35, 6.12, "lacquer", LACQUER)
    for z in (-2.6, 2.6):
        s.box(0, 4.78, z, 11.2, 0.21, 0.21, "plain", OCHRE)
    roof(s, 0, 4.85, 0, 12.0, 7.22, 2.08)


def bell_pavilion(s: Sculpture) -> None:
    for x in (-4.2, 4.2):
        for z in (-3.1, 3.1):
            column(s, x, z, 0, 5.35, 0.33)
            for side in (-1, 1):
                s.limb(
                    (x, 4.35, z),
                    (x + side * 0.88, 5.39, z),
                    0.14,
                    0.10,
                    "lacquer",
                    LACQUER,
                    4,
                )
        s.box(x, 5.5, 0, 0.40, 0.48, 7.72, "lacquer", WHITE)
    for z in (-3.1, 3.1):
        s.box(0, 5.55, z, 10.8, 0.54, 0.54, "lacquer", WHITE)
        s.box(0, 5.33, z - 0.025, 11.0, 0.072, 0.61, "bronze", GOLD)
    for i in range(9):
        s.box(-4.4 + i * 1.1, 5.79, 0, 0.18, 0.22, 8.54, "plain", (133, 85, 67))
    roof(s, 0, 5.85, 0, 13.2, 10.3, 3.28)
    s.box(0, 5.65, 0, 8.70, 0.55, 0.55, "bark", (139, 121, 112))


def bell(s: Sculpture) -> None:
    profile = [
        (0, 1.47),
        (0.08, 1.51),
        (0.16, 1.47),
        (0.21, 1.37),
        (0.29, 1.38),
        (0.38, 1.32),
        (0.85, 1.24),
        (1.65, 1.16),
        (2.16, 1.08),
        (2.41, 1.02),
        (2.56, 0.85),
        (2.66, 0.52),
        (2.70, 0.26),
    ]
    s.vase(0, 0, profile, "bronze", (155, 191, 161), 36)
    for y, r in ((0.36, 1.36), (0.57, 1.30), (1.37, 1.22), (2.23, 1.10), (2.39, 1.06)):
        s.vase(
            0,
            0,
            [(y - 0.025, r), (y + 0.022, r + 0.018), (y + 0.05, r - 0.008)],
            "plain",
            (175, 159, 118),
            36,
        )
    for i in range(12):
        a = math.tau * i / 12
        for j in range(3):
            y = 1.61 + j * 0.21
            r = 1.18 - j * 0.018
            p = (math.cos(a) * r, y, math.sin(a) * r)
            s.limb(
                p,
                (p[0] * 1.08, y, p[2] * 1.08),
                0.085,
                0.041,
                "bronze",
                (229, 193, 134),
                7,
            )
    s.emblem(0, 0.95, -1.28, 0.31, color=(244, 187, 103))
    for sign in (-1, 1):
        s.ribbon(
            [
                (0, 2.66, 0),
                (sign * 0.34, 2.78, 0),
                (sign * 0.45, 3.06, 0),
                (sign * 0.27, 3.28, 0),
                (0, 3.31, 0),
            ],
            [0.13, 0.12, 0.095, 0.10, 0.11],
            "bronze",
            GOLD,
            8,
        )
    s.limb((0, 3.25, 0), (0, 3.94, 0), 0.115, 0.11, "bark", (142, 126, 110), 8)


def hall(s: Sculpture) -> None:
    foundation(s, 0, 0, 9.2, 5.7)
    s.box(0, 2.24, 0, 8.3, 3.25, 4.72, "plain", (216, 188, 153))
    for x in (-4.35, 0, 4.35):
        for z in (-2.73, 2.73):
            column(s, x, z, 0.57, 3.14, 0.17)
    for x in (-3.02, -1.55, 1.55, 3.02):
        s.box(x, 2.04, -2.49, 1.34, 2.12, 0.16, "shoji", (252, 246, 228))
    s.box(0, 1.56, -2.43, 1.18, 2, 0.14, "lacquer", LACQUER)
    for yy in (0.77, 3.34):
        s.box(0, yy, -2.48, 8.8, 0.13, 0.22, "bark", DARK)
    s.box(0, 0.56, -2.97, 9.74, 0.18, 1.47, "bark", (189, 154, 133))
    for x in (-4.19, 4.19):
        for z in (-1.32, 0, 1.32):
            s.box(x * 1.026, 2.14, z, 0.16, 1.73, 1.08, "shoji", (249, 239, 221))
    for x in (-3.5, -1.73, 0, 1.73, 3.5):
        s.box(x, 2.16, 2.40, 0.08, 2.7, 0.11, "plain", DARK)
    for yy in (0.94, 2.9):
        s.box(0, yy, 2.42, 8.46, 0.075, 0.10, "lacquer", WHITE)
    roof(s, 0, 3.83, 0, 11.7, 8.0, 2.35)


def pagoda(s: Sculpture) -> None:
    foundation(s, 0, 0, 7.5, 7.1)
    base = 0.6
    for tier in range(5):
        w = 8.7 - tier * 1.14
        h = 2.22 - tier * 0.13
        s.box(0, base + h * 0.5, 0, w * 0.59, h, w * 0.58, "silk", (201, 182, 173))
        for a in (-1, 1):
            for b in (-1, 1):
                column(
                    s, a * w * 0.31, b * w * 0.31, base, h, 0.11 + (4 - tier) * 0.013
                )
        for f in range(-2, 3):
            s.box(
                f * w * 0.117,
                base + h * 0.51,
                -w * 0.305,
                0.09,
                h * 0.89,
                0.11,
                "lacquer",
                WHITE,
            )
        roof(s, 0, base + h, 0, w, w * 0.97, 1.65 - tier * 0.20)
        base += h + 1.0 - tier * 0.09
    s.vase(
        0,
        0,
        [
            (base - 0.1, 0.31),
            (base + 0.3, 0.27),
            (base + 0.83, 0.14),
            (base + 2.55, 0.04),
        ],
        "bronze",
        GOLD,
        9,
    )
    for k in range(5):
        y = base + 0.62 + k * 0.27
        r = 0.38 - k * 0.048
        s.vase(0, 0, [(y, r), (y + 0.08, r * 0.82)], "plain", GOLD, 10)


def bridge_pier(s: Sculpture) -> None:
    for x in (-4.44, 4.44):
        for z in (-1.38, 1.38):
            s.limb(
                (x * 1.12, -14, z * 1.20),
                (x, -0.78, z),
                0.43,
                0.26,
                "lacquer",
                (151, 150, 160),
                8,
            )
        s.box(x, -1.27, 0, 0.68, 0.55, 4, "plain", DARK)
    for y in (-2.0, -5.05, -8.6):
        s.box(0, y, 0, 10.65, 0.33, 0.43, "lacquer", (194, 167, 164))
    for z in (-1.4, 1.4):
        for a in (-1, 1):
            s.limb(
                (a * 4.6, -7.25, z),
                (-a * 4.4, -1.35, z),
                0.14,
                0.14,
                "bark",
                (149, 133, 134),
                5,
            )
