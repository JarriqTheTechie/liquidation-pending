"""Shop fronts, hanging signs and awnings, drawn in local street-facing coordinates."""

from __future__ import annotations

import math
from itertools import pairwise
from random import Random

from engine.example.stormbell.source_assets.shrine_mesh import cross, normalized, sub

from .market_edges import worn_block
from .market_mesh import (
    BRASS,
    DARK,
    IVORY,
    JADE,
    NAVY,
    RED,
    RGB,
    WHITE,
    WOOD,
    MarketMesh,
    tint,
)

KINDS = ("fruit", "dye", "fish", "tea")
ACCENTS = (RED, NAVY, JADE, (223, 166, 69))
WALLS = ((250, 210, 154), (178, 187, 181), (206, 221, 204), (241, 211, 179))
ROOFS = ((116, 133, 148), (97, 118, 139), (153, 141, 136), (111, 149, 154))


def canopy(s: MarketMesh, kind: int, width: float = 7.0) -> None:
    accent = ((222, 94, 67), (64, 100, 133), (78, 150, 116), (228, 165, 78))[kind]
    stripes = 12 + kind % 2

    # The bows sag between their rods. Narrow stitched panel edges catch the sun.
    def edge(x: float, t: float) -> tuple[float, float, float]:
        u = x / width + 0.5
        sag = (0.27 + 0.08 * math.sin(2 * math.pi * u + kind * 0.52)) * math.sin(
            math.pi * t
        )
        crossfold = math.cos(u * math.tau * (3 if kind % 2 else 2) + kind * 0.61)
        pinned_front = 0.050 * math.sin(math.pi * u) * t
        return (
            x,
            4.13
            - 1.01 * t
            - 0.18 * t**5
            - sag
            - pinned_front
            + 0.065 * crossfold * math.sin(math.pi * t),
            0.16 + 3.12 * t + 0.060 * crossfold * t * t,
        )

    def normal(x: float, t: float) -> tuple[float, float, float]:
        return normalized(
            cross(
                sub(edge(x, t + 0.001), edge(x, t - 0.001)),
                sub(edge(x + 0.001, t), edge(x - 0.001, t)),
            )
        )

    for i in range(stripes):
        x0 = width * (i / stripes - 0.5)
        x1 = x0 + width / stripes
        paint = accent if (i + kind) % 2 else (252, 236, 197)
        for j in range(14):
            a, b = j / 14, (j + 1) / 14

            for k in range(3):
                aa = x0 + (x1 - x0) * k / 3
                bb = x0 + (x1 - x0) * (k + 1) / 3
                fold = math.sin((k + 0.5) * math.pi / 3)
                c = tint(paint, 0.89 + 0.09 * fold + 0.035 * a)
                coords = ((aa, a), (aa, b), (bb, b), (bb, a))
                s.face(
                    [edge(x, t) for x, t in coords],
                    "cloth",
                    c,
                    normals=[normal(x, t) for x, t in coords],
                )

        def hem(
            t: float, bottom: bool, x0: float = x0, x1: float = x1
        ) -> tuple[float, float, float]:
            x = x0 + (x1 - x0) * t
            _, y, z = edge(x, 1.0)
            curve = math.sin(math.pi * t) ** 0.72
            return (
                x,
                y - (0.112 + 0.219 * curve if bottom else 0),
                z + (0.055 + 0.054 * curve if bottom else 0),
            )

        for k in range(9):
            a, b = k / 9, (k + 1) / 9
            s.face(
                (hem(a, False), hem(b, False), hem(b, True), hem(a, True)),
                "cloth",
                tint(paint, 0.91 + 0.05 * math.sin(math.pi * a)),
            )
        p0 = hem(0.0, True)
        p1 = hem(0.18, True)
        s.limb(p0, p1, 0.009, 0.009, "cloth", tint(paint, 0.81), 4)
    for x in (-width * 0.47, 0.0, width * 0.47):
        s.limb((x, 2.18, 0.15), (x, 2.94, 3.28), 0.034, 0.022, "plain", (71, 83, 80), 7)
        s.limb(
            (x, 3.94, 0.12), (x, 2.94, 3.28), 0.027, 0.025, "plain", (107, 101, 79), 6
        )
    s.limb(
        (-width / 2, 2.94, 3.27),
        (width / 2, 2.94, 3.27),
        0.035,
        0.035,
        "plain",
        DARK,
        8,
    )


def shop(s: MarketMesh, kind: int) -> None:
    """One deep, open shop bay; the painting sits behind the real shelves and joinery."""
    width = 7.6
    crown = (6.95, 7.75, 6.6, 7.35)[kind]
    accent = ACCENTS[kind]
    wall = WALLS[kind]
    s.box(0, crown * 0.5, -2.45, width, crown, 4.2, "plaster", wall)
    for side in (-1, 1):
        xx = side * 3.8
        s.timber(xx, crown * 0.52, -2.46, 0.21, 0.31, 4.21, DARK)
        s.box(xx, 0.46, -2.45, 0.21, 0.92, 4.20, "stone", (195, 188, 171))
        for zz in (-4.36, -2.31, -0.49):
            s.timber(xx, crown / 2, zz, 0.22, crown, 0.16)
        for zz in (-3.42, -1.45):
            s.face(
                (
                    (xx + 0.13 * side, 4.43, zz - 0.57),
                    (xx + 0.13 * side, 5.91, zz - 0.57),
                    (xx + 0.13 * side, 5.91, zz + 0.57),
                    (xx + 0.13 * side, 4.43, zz + 0.57),
                ),
                "glass",
            )
            for k in (-1, 0, 1):
                s.timber(xx + 0.19 * side, 5.17, zz + k * 0.55, 0.07, 1.45, 0.065, DARK)
            s.timber(xx + 0.18 * side, 4.40, zz, 0.22, 0.11, 1.33, DARK)
        # End-gable lattice, rain spout and a painted merchant's broadside at street level.
        s.timber(xx, crown + 0.31, -2.36, 0.24, 0.075, 4.0)
        for j in range(7):
            zz = -3.68 + j * 0.38
            s.timber(xx, crown + 0.27, zz, 0.28, 0.33, 0.057, DARK)
        s.limb(
            (xx + 0.12 * side, crown - 0.08, -0.56),
            (xx + 0.12 * side, 0.57, -0.56),
            0.075,
            0.07,
            "plain",
            (126, 148, 139),
            10,
        )
        yy = 1.94
        zz = -2.25
        s.face(
            (
                (xx + 0.14 * side, yy - 1.01, zz - 0.70),
                (xx + 0.14 * side, yy + 1.01, zz - 0.70),
                (xx + 0.14 * side, yy + 1.01, zz + 0.70),
                (xx + 0.14 * side, yy - 1.01, zz + 0.70),
            ),
            KINDS[kind] + "_sign",
        )
    s.box(0, 0.16, -0.12, width, 0.32, 0.64, "stone", (207, 200, 172))
    # A single mortar bed supports the separate coping stones beneath the counter.
    s.box(0, 0.023, 0.45, width, 0.046, 0.68, "stone", (161, 158, 137))
    curb_rng = Random(266 + kind)
    sections = 5 + kind % 3
    cuts = (
        [-width / 2]
        + [
            -width / 2 + width * i / sections + curb_rng.uniform(-0.16, 0.16)
            for i in range(1, sections)
        ]
        + [width / 2]
    )
    for i, (left, right) in enumerate(pairwise(cuts)):
        worn_block(
            s,
            (left + right) / 2,
            0.45,
            right - left - 0.012,
            curb_rng.uniform(0.665, 0.696),
            0.035,
            curb_rng.uniform(0.078, 0.086),
            curb_rng,
            damp=(i + kind) % 3 == 0,
        )
    s.panel(0, 1.81, -0.30, width - 0.23, 3.1, KINDS[kind] + "_shop", WHITE)
    for x in (-3.73, -1.91, 1.88, 3.73):
        s.timber(x, 1.98, 0.11, 0.15, 3.96, 0.22, DARK)
        s.timber(x, 1.94, -0.22, 0.24, 3.70, 0.29, (190, 150, 118))
        s.box(x, 0.20, 0.13, 0.21, 0.36, 0.25, "stone", (167, 167, 157))
    # Display alcoves and a shaded opening behind the painted goods.
    for side in (-1, 1):
        s.timber(side * 3.64, 1.36, 0.03, 0.10, 2.55, 0.85)
        for y in (0.34, 1.10, 1.84):
            s.timber(side * 2.75, y, 0.20, 1.59, 0.07, 0.75, DARK)
        for k in range(5):
            xx = side * 2.76 + (k - 2) * 0.24
            if kind in (0, 3):
                h = 0.24 + 0.12 * math.sin(k * 2.7) ** 2
                s.vase(
                    xx,
                    0.27,
                    [
                        (1.13, 0.087),
                        (1.18, 0.104),
                        (1.13 + h, 0.078),
                        (1.17 + h, 0.064),
                    ],
                    "plain",
                    ((134, 157, 146), IVORY, (184, 113, 77))[k % 3],
                    9,
                )
            else:
                s.timber(
                    xx,
                    1.27,
                    0.29,
                    0.18,
                    0.22 + 0.065 * (k % 2),
                    0.23,
                    (148 + 11 * k, 125 + 6 * k, 96 + 5 * k),
                )
    # Deep cornice shadow and upper sash windows. The individual mullions project from glass.
    s.timber(0, 3.68, 0.04, width + 0.20, 0.25, 0.58, DARK)
    s.timber(0, 4.18, 0.02, width + 0.12, 0.20, 0.31)
    for x in (-3.62, -1.83, 0.0, 1.83, 3.62):
        s.timber(x, (crown + 4.05) / 2, -0.17, 0.12, crown - 4.05, 0.24)
    for j in range(3):
        wx = (j - 1) * 2.28
        h = crown - 5.22
        mid = 4.61 + h * 0.5
        s.timber(wx, mid, -0.16, 1.94, h + 0.20, 0.18, DARK)
        s.panel(
            wx,
            mid,
            -0.025,
            1.84,
            h,
            "glass",
            (239, 247, 244) if kind != 1 else (248, 234, 207),
        )
        for c in range(6):
            s.timber(wx - 0.89 + c * 0.356, mid, 0.021, 0.034, h, 0.05, (127, 101, 85))
        s.timber(wx, mid + 0.12, 0.028, 1.82, 0.046, 0.055, DARK)
        s.timber(wx, 4.54, 0.11, 2.0, 0.13, 0.42)
    # Low-pitched kawara plane with ridge, drip-edge ceramic ends and exposed underlying rafters.
    for side in (-1, 1):
        edge = -2.28 + side * 2.94
        s.face(
            (
                (-4.03, crown + 0.94, -2.28),
                (-4.03, crown - 0.07, edge),
                (4.03, crown - 0.07, edge),
                (4.03, crown + 0.94, -2.28),
            ),
            "tile",
            ROOFS[kind],
            ((0, 0), (0, 1), (1, 1), (1, 0)),
        )
        s.timber(0, crown - 0.13, edge, 8.16, 0.15, 0.19, (73, 79, 85))
        for j in range(19):
            x = -3.95 + j * 7.90 / 18
            s.limb(
                (x, crown - 0.045, edge - 0.075),
                (x, crown - 0.045, edge + 0.075),
                0.078,
                0.078,
                "plain",
                tint(ROOFS[kind], 0.90),
                8,
            )
    s.limb(
        (-4.10, crown + 1.03, -2.28),
        (4.10, crown + 1.03, -2.28),
        0.12,
        0.12,
        "plain",
        tint(ROOFS[kind], 0.80),
        12,
    )
    for x in (-3.35, 3.35):
        s.timber(x, 4.40, 0.11, 0.19, 0.17, 0.65)
    # The projecting enamel sign is legible from both directions along the street.
    sign_x = 2.98 if kind % 2 else -2.98
    s.timber(sign_x, 5.64, 0.66, 0.13, 0.14, 1.67, DARK)
    s.limb((sign_x, 5.67, 0.05), (sign_x, 5.12, 1.36), 0.029, 0.029, "plain", DARK, 6)
    z = 0.87
    # An open frame has no back plate fighting the woodblock prints at long range.
    for dz in (-0.49, 0.49):
        s.timber(sign_x, 4.91, z + dz, 0.12, 1.36, 0.062, DARK)
    for yy in (4.26, 5.56):
        s.timber(sign_x, yy, z, 0.12, 0.072, 1.03, DARK)
    for side in (-1, 1):
        xx = sign_x + side * 0.12
        quad = (
            (xx, 4.30, z + 0.45),
            (xx, 5.52, z + 0.45),
            (xx, 5.52, z - 0.45),
            (xx, 4.30, z - 0.45),
        )
        s.face(quad if side > 0 else quad[::-1], KINDS[kind] + "_sign")
    s.box(0, 4.09, 0.24, 3.60, 0.56, 0.11, "wood", (97, 83, 72))
    # Heraldic shop emblems interleave the painted characters and the timber joinery.
    for x in (-1.58, 1.58):
        s.box(x, 4.09, 0.305, 0.20, 0.32, 0.02, "cloth", accent)
    s.panel(0, 4.09, 0.43, 2.66, 0.45, KINDS[kind] + "_sign")
    if kind in (1, 3):
        for j in range(4):
            x = -1.02 + j * 0.54
            s.face(
                (
                    (x - 0.25, 3.65, 0.33),
                    (x + 0.25, 3.65, 0.33),
                    (x + 0.23, 2.97 + (0.10 if j == 1 else 0), 0.38),
                    (x - 0.26, 2.99, 0.37),
                ),
                "cloth",
                tint(accent, 0.90 + 0.04 * (j % 3)),
            )
            s.panel(x, 3.34, 0.393, 0.18, 0.23, KINDS[kind] + "_sign")
    if kind in (0, 2):
        # A dormer breaks the eave silhouette over the dye-shop's taller neighbor.
        x = -1.40 if kind == 0 else 1.85
        s.box(x, crown + 0.56, -1.25, 1.65, 1.12, 1.42, "plaster", wall)
        s.panel(x, crown + 0.70, -0.50, 1.24, 0.66, "glass")
        for k in range(4):
            s.timber(x - 0.59 + k * 0.39, crown + 0.70, -0.39, 0.048, 0.69, 0.067)
        for side in (-1, 1):
            s.face(
                (
                    (x + side * 1.01, crown + 1.07, -0.37),
                    (x + side * 1.01, crown + 1.07, -2.08),
                    (x, crown + 1.57, -2.08),
                    (x, crown + 1.57, -0.37),
                ),
                "tile",
                ROOFS[kind],
            )
            s.limb(
                (x, crown + 1.55, -0.35),
                (x + side * 1.01, crown + 1.06, -0.35),
                0.055,
                0.065,
                "wood",
                DARK,
            )
    else:
        for x in (-0.84, 0.84):
            s.timber(x, crown + 0.38, -1.93, 0.10, 0.80, 0.10)
        s.box(0, crown + 0.84, -1.91, 2.52, 0.65, 0.18, "wood", DARK)
        s.panel(0, crown + 0.84, -1.72, 2.34, 0.52, KINDS[kind] + "_sign")


def customs(s: MarketMesh) -> None:
    """Waterfront clock house with an octagonal copper observation lantern."""
    s.box(0, 0.28, 0, 10.5, 0.56, 5.1, "stone", (202, 200, 180))
    s.box(0, 3.18, 0, 9.7, 5.9, 4.8, "plaster", (234, 224, 191))
    s.timber(0, 5.97, 0, 10.25, 0.24, 5.20, DARK)
    s.timber(0, 3.05, 2.42, 9.95, 0.27, 0.32, (157, 131, 105))
    s.timber(0, 0.81, 2.43, 10.06, 0.20, 0.25, (173, 155, 124))
    # Recessed double doors, transom, brass handles and the cast-iron entrance canopy.
    s.box(0, 1.67, 2.59, 1.95, 2.54, 0.32, "wood", DARK)
    s.panel(0, 2.78, 2.81, 1.70, 0.29, "glass")
    for side in (-1, 1):
        x = 0.439 * side
        s.box(x, 1.62, 2.80, 0.82, 2.00, 0.16, "wood", (132, 98, 77))
        s.panel(x, 1.94, 2.91, 0.64, 0.95, "glass")
        s.timber(x, 1.09, 2.94, 0.62, 0.41, 0.07, DARK)
        s.limb(
            (side * 0.11, 1.36, 3.02),
            (side * 0.11, 1.54, 3.02),
            0.030,
            0.03,
            "plain",
            BRASS,
            7,
        )
        s.limb(
            (side * 1.17, 0.1, 3.54),
            (side * 1.17, 3.10, 3.54),
            0.080,
            0.065,
            "plain",
            NAVY,
            8,
        )
        s.limb(
            (side * 1.17, 2.64, 3.54),
            (side * 1.17, 3.16, 2.98),
            0.036,
            0.043,
            "plain",
            BRASS,
            6,
        )
    s.face(
        (
            (-1.53, 3.26, 2.41),
            (-1.53, 3.03, 3.85),
            (1.53, 3.03, 3.85),
            (1.53, 3.26, 2.41),
        ),
        "tile",
        (113, 164, 154),
    )
    s.timber(0, 3.00, 3.86, 3.15, 0.17, 0.13, (83, 124, 120))
    for j in range(3):
        s.box(
            0,
            0.069 + j * 0.105,
            3.49 - j * 0.30,
            2.77,
            0.14 + j * 0.15,
            0.76,
            "stone",
            (217, 208, 175),
        )
    for x in (-4.68, -2.92, 0.0, 2.92, 4.68):
        s.timber(x, 2.98, 2.34, 0.15, 5.55, 0.29)
    for x in (-3.40, -1.78, 1.78, 3.40):
        for y in (1.55, 4.38):
            s.panel(x, y, 2.55, 1.22, 1.36, "glass")
            for offset in (-0.59, 0.0, 0.59):
                s.timber(x + offset, y, 2.64, 0.056, 1.45, 0.07, DARK)
            for offset in (-0.68, 0.0, 0.68):
                s.timber(x, y + offset, 2.64, 1.31, 0.064, 0.08, DARK)
    for side in (-1, 1):
        s.face(
            (
                (-5.5, 6.03, side * 2.85),
                (5.5, 6.03, side * 2.85),
                (4.45, 7.64, 0),
                (-4.45, 7.64, 0),
            ),
            "tile",
            (154, 173, 171),
        )
    s.box(0, 8.69, -0.04, 2.75, 2.92, 2.75, "plaster", (236, 217, 169))
    s.box(0, 8.35, -0.04, 2.92, 0.22, 2.92, "wood", DARK)
    for sy in (-1, 1):
        for sx in (-1, 1):
            s.timber(sx * 1.27, 9.18, sy * 1.28 - 0.04, 0.156, 1.65, 0.156, DARK)
    for j in range(4):
        a = math.tau * j / 4
        fx, fz = math.sin(a), math.cos(a)
        c = (fx * 1.52, 9.2, fz * 1.52 - 0.04)

        def cp(
            angle: float,
            r: float,
            relief: float = 0.0,
            c: tuple[float, float, float] = c,
            fx: float = fx,
            fz: float = fz,
        ) -> tuple[float, float, float]:
            return (
                c[0] + fx * relief + fz * r * math.cos(angle),
                c[1] + r * math.sin(angle),
                c[2] + fz * relief - fx * r * math.cos(angle),
            )

        for k in range(40):
            a = k * math.tau / 40
            b = (k + 1) * math.tau / 40
            s.face(
                (cp(a, 0.67), cp(b, 0.67), cp(b, 0.545), cp(a, 0.545)), "plain", BRASS
            )
        s.face([cp(k * math.tau / 40, 0.545) for k in range(40)], "plain", IVORY)
        c = (c[0] + fx * 0.078, c[1], c[2] + fz * 0.078)
        for k in range(12):
            angle = k * math.tau / 12
            s.limb(
                cp(angle, 0.44, 0.078),
                cp(angle, 0.51, 0.078),
                0.016,
                0.019,
                "plain",
                NAVY,
                5,
            )
        s.limb(c, cp(2.25, 0.32, 0.078), 0.04, 0.025, "plain", NAVY, 6)
        s.limb(c, cp(0.88, 0.43, 0.078), 0.032, 0.015, "plain", NAVY, 6)
    s.vase(
        0,
        -0.04,
        [
            (10.03, 2.10),
            (10.21, 1.95),
            (10.83, 1.17),
            (11.28, 0.78),
            (11.43, 0.28),
            (11.84, 0.15),
            (12.12, 0.075),
        ],
        "plain",
        (91, 154, 151),
        8,
        math.pi / 8,
    )
    s.oval((0, 12.16, -0.04), (0.13, 0.17, 0.13), BRASS)


def lantern(s: MarketMesh, x: float, y: float, z: float, r: float, shade: RGB) -> None:
    s.vase(
        x,
        z,
        [
            (y - r * 0.98, r * 0.47),
            (y - r * 0.79, r * 0.76),
            (y - r * 0.28, r),
            (y + r * 0.32, r),
            (y + r * 0.79, r * 0.78),
            (y + r * 0.99, r * 0.50),
        ],
        "cloth",
        shade,
        12,
    )
    for a, rr in ((-0.91, 0.58), (-0.57, 0.90), (0.57, 0.89), (0.9, 0.61)):
        s.vase(
            x,
            z,
            [(y + r * a - 0.011, r * rr), (y + r * a + 0.011, r * rr)],
            "plain",
            tint(shade, 0.70),
            12,
        )
    for a in (-1, 1):
        s.vase(
            x,
            z,
            [(y + a * r - 0.036, r * 0.56), (y + a * r + 0.036, r * 0.56)],
            "plain",
            DARK,
            12,
        )
    s.limb((x, y - r, z), (x, y - r - 0.17, z), 0.017, 0.018, "plain", RED)


def festoon(s: MarketMesh) -> None:
    # One aerial kit crosses the street end to end. Everything is well above the player.
    pts = []
    for i in range(23):
        x = -7.7 + 15.4 * i / 22
        pts.append((x, 6.8 - 1.35 * math.sin(math.pi * i / 22), -0.31 + 0.62 * i / 22))
    s.ribbon(pts, [0.022] * len(pts), "plain", (72, 73, 69), 5)
    for i in (2, 6, 10, 14, 18, 21):
        x, y, z = pts[i]
        s.limb((x, y, z), (x, y - 0.20, z), 0.012, 0.012, "plain", DARK, 5)
        lantern(
            s,
            x,
            y - 0.4,
            z,
            0.18 if i % 3 else 0.22,
            (248, 209, 142) if i % 3 else (222, 116, 94),
        )


def arcade(s: MarketMesh) -> None:
    """A cast-iron merchants' arcade with curled spandrels and a double-sided enamel sign."""
    iron = (70, 97, 102)
    edge = (104, 132, 124)
    for side in (-1, 1):
        x = 6.33 * side
        s.vase(
            x,
            0.0,
            [
                (0, 0.33),
                (0.19, 0.34),
                (0.28, 0.245),
                (0.90, 0.22),
                (1.02, 0.18),
                (4.78, 0.113),
                (4.91, 0.186),
                (5.05, 0.155),
                (5.20, 0.24),
                (5.32, 0.17),
            ],
            "plain",
            iron,
            20,
        )
        for y in (0.18, 0.84, 4.82, 5.14):
            radius = 0.26 if y < 1 else 0.185
            s.vase(x, 0.0, [(y, radius), (y + 0.045, radius)], "plain", BRASS, 18)
        for j in range(2):
            rr = 0.49 - 0.13 * j
            pts = []
            for k in range(37):
                a = k / 36 * math.pi * 1.77
                r = rr * (1 - 0.74 * k / 36)
                pts.append(
                    (
                        x - side * (0.64 + j * 0.78 + r * math.sin(a)),
                        4.96 + j * 0.43 + r * math.cos(a),
                        0.01,
                    )
                )
            s.ribbon(pts, [0.028] * len(pts), "plain", edge, 8)
        lantern(s, x - side * 0.44, 3.79, 0.04, 0.265, (246, 195, 123))
        s.limb((x, 4.48, 0), (x - side * 0.44, 4.30, 0), 0.05, 0.029, "plain", iron, 8)
        s.limb(
            (x - side * 0.44, 4.31, 0),
            (x - side * 0.44, 4.05, 0),
            0.018,
            0.017,
            "plain",
            DARK,
            8,
        )
    for offset in (0.0, 0.30):
        pts = [
            (
                -6.32 + 12.64 * j / 42,
                4.99 + offset + 1.05 * math.sin(math.pi * j / 42),
                0.0,
            )
            for j in range(43)
        ]
        s.ribbon(pts, [0.059 if offset else 0.076] * len(pts), "plain", iron, 10)
    for k in range(17):
        x = -6.2 + 12.4 * k / 16
        y = 5.0 + 1.05 * math.sin(math.pi * k / 16)
        s.limb((x, y, 0), (x, y + 0.30, 0), 0.026, 0.026, "plain", edge, 7)
    for side in (-1, 1):
        x = side * 1.34
        s.limb((x, 6.0, 0), (x, 5.68, 0), 0.026, 0.023, "plain", BRASS, 7)
    for z in (-0.075, 0.075):
        points = (
            (-1.72, 4.98, z),
            (-1.83, 5.20, z),
            (-1.72, 5.69, z),
            (1.72, 5.69, z),
            (1.83, 5.20, z),
            (1.72, 4.98, z),
        )
        s.face(points if z > 0 else points[::-1], "plain", BRASS)
    s.panel(0, 5.335, 0.18, 3.30, 0.61, "gate_sign")
    s.face(
        (
            (-1.65, 5.03, -0.18),
            (-1.65, 5.64, -0.18),
            (1.65, 5.64, -0.18),
            (1.65, 5.03, -0.18),
        ),
        "gate_sign",
    )


def standard(s: MarketMesh, kind: int) -> None:
    s.limb((0, 0.03, 0), (0, 2.65, 0), 0.038, 0.028, "wood", WOOD, 7)
    s.limb((-0.07, 2.55, 0), (0.74, 2.55, 0), 0.024, 0.024, "wood", DARK, 7)
    for j in range(7):
        a = j / 7
        b = (j + 1) / 7

        def pos(u: float, v: float) -> tuple[float, float, float]:
            wave = math.sin(v * 6.3 + u * 2.1 + kind * 0.7)
            return (
                0.06 + 0.61 * u + v * (0.082 * wave + 0.027 * math.sin(v * 10)),
                2.51 - 1.52 * v - 0.071 * v * math.sin(math.pi * u),
                0.028 + v * (0.145 * wave + 0.080 * math.sin(math.pi * u)),
            )

        for column in range(3):
            u0, u1 = column / 3, (column + 1) / 3
            s.face(
                (pos(u0, a), pos(u1, a), pos(u1, b), pos(u0, b)),
                KINDS[kind] + "_sign",
                uvs=((u0, a), (u1, a), (u1, b), (u0, b)),
            )
    s.box(0, 0.075, 0, 0.36, 0.15, 0.38, "stone", (189, 194, 180))
