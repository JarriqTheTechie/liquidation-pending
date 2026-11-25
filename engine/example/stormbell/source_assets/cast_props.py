"""Stormbell's six carried props, modeled in the same local space as the hand sockets."""

from math import cos, sin, tau

from .cast_mesh import Surface, V, add, color, mix

GOLD = color("c69753")
LIGHT_GOLD = color("efcf81")
INK = color("22202b")
RED = color("ab322e")
TEAL = color("52abb1")
WEAPON_LENGTH = {
    "courier_sword": 1.025,
    "sentinel_blade": 0.98,
    "warden_spear": 1.48,
    "guardian_blade": 1.31,
}
EQUIPMENT = {
    "courier": "courier_sword",
    "sentinel": "sentinel_blade",
    "warden": "warden_spear",
    "guardian": "guardian_blade",
}


def hoop(
    m: Surface,
    center: V,
    rx: float,
    ry: float,
    radius: float,
    tint: V,
    joint: str,
    start: float = 0.0,
    end: float = tau,
) -> None:
    m.cord(
        [
            add(center, (rx * cos(a), ry * sin(a), 0))
            for a in (start + (end - start) * i / 30 for i in range(31))
        ],
        radius,
        tint,
        joint,
        n=6,
    )


def _blade(m: Surface, kind: str) -> None:
    joint = "Hand.R"
    length = WEAPON_LENGTH[kind]
    massive = kind == "guardian_blade"
    spear = kind == "warden_spear"
    guard = 1.04 if spear else 0.115
    if spear:
        m.sweep(
            [(0, 0, z) for z in (-0.76, -0.72, 0.85, 0.99, 1.04)],
            [0.019, 0.024, 0.021, 0.019, 0.030],
            [0.019, 0.024, 0.021, 0.019, 0.030],
            INK,
            joint,
        )
        for z in (-0.70, -0.63, -0.28, 0.39, 0.84, 0.90, 0.97):
            m.sweep(
                [(0, 0, z), (0, 0, z + 0.022)],
                [0.025, 0.025],
                [0.025, 0.025],
                GOLD,
                joint,
                n=12,
            )
        for side in (-1, 1):
            m.sweep(
                [
                    (0, 0, 1.01),
                    (0.044 * side, 0.018, 1.07),
                    (0.085 * side, 0.02, 1.105),
                    (0.115 * side, 0.018, 1.20),
                ],
                [0.015, 0.021, 0.018, 0.001],
                [0.01, 0.013, 0.009, 0.001],
                LIGHT_GOLD,
                joint,
                n=6,
            )
    else:
        h = 0.038 if massive else 0.023
        m.sweep(
            [(0, 0, z) for z in (-0.16, -0.145, -0.10, 0.06, 0.115)],
            [h * 0.8, h, h, h * 0.95, h],
            [h * 0.7, h * 0.82, h * 0.84, h * 0.81, h * 0.83],
            color("ded2b0"),
            joint,
            n=12,
        )
        for sign in (-1, 1):
            points = []
            for i in range(81):
                t = i / 80
                a = t * tau * 5.3 * sign
                points.append(
                    (h * 1.02 * cos(a), h * 0.87 * sin(a), -0.147 + 0.257 * t)
                )
            m.cord(points, h * 0.22, INK if not massive else RED, joint, n=5)
        for z in (-0.162, 0.092):
            m.sweep(
                [(0, 0, z), (0, 0, z + 0.015)],
                [h * 1.08, h * 1.10],
                [h * 0.9, h * 0.9],
                GOLD,
                joint,
                n=12,
            )
        g = 0.107 if massive else 0.074
        hoop(m, (0, 0, 0.110), g, g * 0.76, 0.009, LIGHT_GOLD, joint, 0.12, tau - 0.12)
        for k in range(4):
            a = k * tau / 4 + 0.38
            m.cord(
                [
                    (h * 0.6 * cos(a), h * 0.6 * sin(a), 0.109),
                    (g * 0.52 * cos(a + 0.42), g * 0.40 * sin(a + 0.42), 0.109),
                    (g * 0.94 * cos(a), g * 0.70 * sin(a), 0.109),
                ],
                0.010 if massive else 0.006,
                GOLD,
                joint,
            )
        m.sweep(
            [(0, 0, 0.105), (0, 0, 0.140), (0, 0, 0.173)],
            [h * 1.3, h * 1.4, h * 1.32],
            [h * 0.58, h * 0.65, h * 0.48],
            LIGHT_GOLD,
            joint,
            n=8,
        )
    stations = (0, 0.12, 0.50, 0.78, 0.91, 1.0)
    width = 0.055 if spear else 0.059 if massive else 0.028
    rim = [
        color(x) for x in ("e5f2f3", "c6dfea", "677d99", "f7e9bd", "55677a", "adc2ce")
    ]
    rows = []
    for t in stations:
        w = width * (
            (0.44 + 1.10 * sin(t * 3.14159) ** 0.74) if spear else (1.08 - 0.33 * t)
        )
        if t == 1:
            w = 0.001
        cx = 0.0 if spear else -0.072 * t * t * (1.38 if massive else 1.0)
        z = guard + 0.021 + (length - guard - 0.021) * t
        rows.append(
            [
                (cx + w * x, w * y, z)
                for x, y in (
                    (1, 0),
                    (0.43, 0.21),
                    (-0.41, 0.19),
                    (-1, 0.012),
                    (-0.41, -0.19),
                    (0.43, -0.21),
                )
            ]
        )
    # The closed section is CCW viewed from the tip, forward along +Z.
    m.shape(rows, rim[0], joint, tones=rim)
    if massive:
        for side in (-1, 1):
            p = [
                (-0.012 - 0.058 * t * t, side * 0.013, guard + (length - guard) * t)
                for t in (0.10, 0.24, 0.30, 0.48, 0.72, 0.90)
            ]
            p[2] = add(p[2], (0.019, 0, 0))
            m.cord(p, 0.004, TEAL, joint, n=4)


def prop(name: str) -> Surface:
    m = Surface()
    if name in WEAPON_LENGTH:
        _blade(m, name)
    elif name == "scabbard":
        points = [(-0.070 * t * t, 0, 1.03 * t) for t in (0, 0.08, 0.46, 0.80, 1)]
        m.sweep(
            points,
            [0.033, 0.035, 0.031, 0.028, 0.013],
            [0.021, 0.023, 0.021, 0.017, 0.013],
            color("332b32"),
            "Hips",
            n=12,
        )
        for t in (0.014, 0.084, 0.21, 0.24, 0.33, 0.89, 0.96):
            p = (-0.07 * t * t, 0, 1.03 * t)
            m.sweep(
                [p, add(p, (0, 0, 0.013))],
                [0.035 * (1 - 0.22 * t)] * 2,
                [0.023 * (1 - 0.16 * t)] * 2,
                GOLD,
                "Hips",
            )
        for j in range(4):
            m.cord(
                [
                    (-0.007, -0.022, 0.11 + j * 0.022),
                    (0.031, 0, 0.12 + j * 0.022),
                    (0, 0.023, 0.13 + j * 0.022),
                    (-0.033, 0, 0.14 + j * 0.022),
                ],
                0.006,
                RED,
                "Hips",
            )
    elif name == "bell_clapper":
        m.loft(
            [
                (0, y, 0, r, r * 0.93)
                for y, r in (
                    (0, 0.012),
                    (0.018, 0.057),
                    (0.065, 0.084),
                    (0.12, 0.081),
                    (0.168, 0.043),
                    (0.20, 0.026),
                    (0.30, 0.022),
                    (0.32, 0.036),
                    (0.35, 0.027),
                )
            ],
            GOLD,
            "Hand.R",
        )
        for y, r in ((0.040, 0.078), (0.144, 0.065), (0.193, 0.034), (0.31, 0.037)):
            m.loft([(0, y, 0, r, r), (0, y + 0.009, 0, r, r)], LIGHT_GOLD, "Hand.R")
        hoop(m, (0, 0.38, 0), 0.033, 0.042, 0.009, INK, "Hand.R")
        for s in (-1, 1):
            a = (s * 0.022, 0.36, -0.007)
            b = (s * 0.063, 0.255, -0.01)
            m.sweep(
                [a, mix(a, b, 0.45), b, add(b, (0.016 * s, -0.055, 0.012))],
                [0.008, 0.009, 0.012, 0.001],
                [0.006, 0.006, 0.008, 0.001],
                RED,
                "Hand.R",
                n=6,
            )
    else:
        raise ValueError(f"Unknown prop {name}")
    return m
