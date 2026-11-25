"""The courier's traveling layers and the three orders of bell-shrine armor."""

import itertools
from dataclasses import dataclass, field
from math import cos, exp, pi, sin, sqrt, tau

from .cast_mesh import Bind, Surface, V, add, color, mix, mul, unit
from .cast_props import EQUIPMENT, GOLD, INK, LIGHT_GOLD, WEAPON_LENGTH, hoop, prop

WHITE = (1.0, 1.0, 1.0)
IVORY = color("e5d7b8")
SKIN = color("edb58b")
SASH = color("bf3c37")
RUBY = color("872d3a")
NAVY = color("283448")
SLATE = color("435469")
LEATHER = color("4d3736")
BRASS = color("9f7145")


def scale_for(actor: str) -> V:
    return {
        "courier": (1.0, 1.0, 1.0),
        "sentinel": (1.10, 1.04, 1.07),
        "warden": (1.01, 1.10, 1.06),
        "guardian": (1.65, 1.43, 1.57),
    }[actor]


def bones_for(actor: str) -> dict[str, tuple[str, V]]:
    bones: dict[str, tuple[str, V]] = {
        "Hips": ("", (0, 0.89, 0)),
        "Spine": ("Hips", (0, 1.016, 0)),
        "Chest": ("Spine", (0, 1.26, 0)),
        "Neck": ("Chest", (0, 1.464, 0.004)),
        "Head": ("Neck", (0, 1.51, 0.002)),
        "BackSocket": ("Chest", (0, 1.28, -0.136)),
        "Tail": ("Head", (0, 1.719, -0.139)),
        "TailTip": ("Tail", (0, 1.48, -0.241)),
    }
    for s, side in ((1, "R"), (-1, "L")):
        bones.update(
            {
                f"Shoulder.{side}": ("Chest", (s * 0.203, 1.397, 0.0)),
                f"Elbow.{side}": (f"Shoulder.{side}", (s * 0.271, 1.113, -0.009)),
                f"Hand.{side}": (f"Elbow.{side}", (s * 0.286, 0.869, 0.028)),
                f"Hip.{side}": ("Hips", (s * 0.108, 0.877, 0.001)),
                f"Knee.{side}": (f"Hip.{side}", (s * 0.129, 0.482, 0.016)),
                f"Foot.{side}": (f"Knee.{side}", (s * 0.153, 0.116, -0.014)),
                f"Mantle.{side}": ("Chest", (s * 0.136, 1.393, -0.110)),
                f"Sash.{side}": ("Hips", (s * 0.151, 1.008, -0.088)),
            }
        )
    h = bones["Hand.R"][1]
    length = WEAPON_LENGTH[EQUIPMENT[actor]]
    root = 1.04 if actor == "warden" else 0.115
    bones["BladeBase"] = ("Hand.R", add(h, (0.0, 0.0, root)))
    bones["BladeTip"] = (
        "Hand.R",
        add(
            h,
            (
                0.0 if actor == "warden" else -0.1 if actor == "guardian" else -0.072,
                0.0,
                length,
            ),
        ),
    )
    return bones


@dataclass
class Cast:
    name: str
    fittings: Surface = field(default_factory=Surface)
    brocade: Surface = field(default_factory=Surface)
    coat: Surface = field(default_factory=Surface)
    lacquer: Surface = field(default_factory=Surface)
    face: Surface = field(default_factory=Surface)
    hair: Surface = field(default_factory=Surface)

    @property
    def hero(self) -> bool:
        return self.name == "courier"

    @property
    def boss(self) -> bool:
        return self.name == "guardian"


def _ring(
    m: Surface,
    y: float,
    rx: float,
    rz: float,
    r: float,
    tint: V,
    bone: Bind,
    z: float = 0.0,
) -> None:
    m.cord(
        [(rx * sin(i * tau / 36), y, z + rz * cos(i * tau / 36)) for i in range(37)],
        r,
        tint,
        bone,
    )


def _torso(c: Cast) -> None:
    f = c.fittings
    c.brocade.loft(
        [
            (0, y, z, w, d)
            for y, z, w, d in (
                (0.85, 0, 0.159, 0.127),
                (0.96, 0, 0.157, 0.112),
                (1.06, 0.002, 0.132, 0.104),
                (1.16, 0.006, 0.147, 0.115),
                (1.277, 0.009, 0.187, 0.139),
                (1.35, 0, 0.197, 0.126),
                (1.40, -0.004, 0.179, 0.105),
                (1.44, 0, 0.103, 0.080),
            )
        ],
        WHITE,
        "Chest",
        binds=[
            "Hips",
            "Hips",
            "Spine",
            "Spine",
            (("Spine", 0.3), ("Chest", 0.7)),
            "Chest",
            "Chest",
            "Chest",
        ],
    )
    f.loft(
        [
            (0, 1.401, -0.004, 0.066, 0.061),
            (0, 1.451, -0.001, 0.050, 0.051),
            (0, 1.482, 0.005, 0.044, 0.047),
            (0, 1.537, 0.014, 0.052, 0.052),
        ],
        SKIN if c.hero or c.name == "sentinel" else NAVY,
        "Neck",
    )
    waist = [
        (0.982, 0.148, 0.118),
        (1.005, 0.147, 0.117),
        (1.04, 0.142, 0.113),
        (1.077, 0.142, 0.110),
    ]
    f.loft(
        [(0, y, 0, x, z) for y, x, z in waist],
        SASH if c.hero or c.boss else SLATE,
        "Spine",
    )
    for y, w, d in ((0.991, 0.15, 0.118), (1.018, 0.146, 0.116), (1.060, 0.145, 0.115)):
        _ring(f, y, w, d, 0.004, RUBY if c.hero else GOLD, "Spine")
    if c.hero:
        # Fitted ivory traveling coat. Contrasting collar follows the torso surface.
        coat_rings = [
            (0.0, 1.081, 0.002, 0.142, 0.113),
            (0.0, 1.167, 0.007, 0.160, 0.128),
            (0.0, 1.285, 0.006, 0.194, 0.146),
            (0.0, 1.36, -0.002, 0.205, 0.134),
            (0.0, 1.405, -0.004, 0.180, 0.110),
            (0.0, 1.44, 0.0, 0.090, 0.080),
        ]
        weights: list[Bind] = [
            "Spine",
            (("Spine", 0.8), ("Chest", 0.2)),
            "Chest",
            "Chest",
            "Chest",
            "Chest",
        ]
        f.loft(coat_rings, IVORY, "Chest", binds=weights, n=32)

        def chest_depth(x: float, y: float) -> float:
            for a, b in itertools.pairwise(coat_rings):
                if a[1] <= y <= b[1]:
                    t = (y - a[1]) / (b[1] - a[1])
                    w = a[3] * (1 - t) + b[3] * t
                    return (a[2] * (1 - t) + b[2] * t) + (
                        a[4] * (1 - t) + b[4] * t
                    ) * sqrt(max(0.04, 1 - (x / w) ** 2))
            return 0.069

        for side in (-1, 1):
            outline = []
            binds = []
            for k in range(18):
                t = k / 17 * (0.36 if side < 0 else 1.0)
                y = 1.438 - 0.345 * t
                x = side * (0.069 - 0.191 * t)
                outline.append((x, y, chest_depth(x, y) + 0.009 + (side == 1) * 0.004))
                w = max(0.0, min(1.0, (y - 1.107) / 0.164))
                binds.append((("Chest", w), ("Spine", 1 - w)))
            f.sweep(
                outline, [0.018] * 18, [0.0037] * 18, NAVY, "Chest", n=8, binds=binds
            )
            f.sweep(
                [add(p, (side * 0.012, 0, 0.004)) for p in outline],
                [0.0027] * 18,
                [0.0025] * 18,
                GOLD,
                "Chest",
                n=6,
                binds=binds,
            )
        # A traveling haori lies over the shoulder strap. Its back bears the swallow
        # and bell rendered on the commissioned garment texture.
        panel = []
        binds = []
        for j in range(13):
            t = j / 12
            row = []
            for k in range(17):
                q = k / 8 - 1
                w = 0.191 - 0.048 * t + 0.015 * sin(pi * t)
                yy = 1.405 - 0.314 * t - 0.022 * abs(q) + 0.009 * cos(q * pi)
                zz = (
                    -0.035
                    - (0.096 + 0.042 * t) * sqrt(max(0.05, 1 - 0.79 * q * q))
                    - 0.023 * t
                )
                row.append((q * w, yy, zz - 0.01 * sin(q * 9) * t))
            panel.append(row)
            weight = max(0.0, min(1.0, (1.405 - 0.314 * t - 1.106) / 0.174))
            binds.append((("Chest", weight), ("Spine", 1 - weight)))
        c.coat.shape(
            panel,
            WHITE,
            "Chest",
            wrap=False,
            caps=False,
            binds=binds,
            uv_fn=lambda j, k, p: (1 - k / 16, j / 12),
        )
        for k in (0, 16):
            f.sweep(
                [row[k] for row in panel],
                [0.005] * 13,
                [0.005] * 13,
                GOLD,
                "Chest",
                binds=binds,
            )
        f.cord(panel[-1], 0.005, RUBY, "Spine")
        harness = []
        bindings = []
        for i in range(20):
            t = i / 19
            x = 0.146 - 0.25 * t
            y = 1.398 - 0.315 * t
            harness.append((x, y, chest_depth(x, y) + 0.019))
            w = max(0.0, min(1.0, (y - 1.107) / 0.164))
            bindings.append((("Chest", w), ("Spine", 1 - w)))
        f.sweep(
            harness, [0.014] * 20, [0.004] * 20, LEATHER, "Chest", n=8, binds=bindings
        )
        p = harness[5]
        frame = [
            add(p, d)
            for d in (
                (-0.018, 0.003, 0.005),
                (0.003, 0.020, 0.005),
                (0.018, -0.003, 0.006),
                (-0.004, -0.019, 0.007),
                (-0.018, 0.003, 0.005),
            )
        ]
        f.cord(frame, 0.0031, LIGHT_GOLD, "Chest")
        # Scarf folds overlap from collarbone to nape; the chin remains visible.
        for j in range(3):
            _ring(
                f,
                1.435 + j * 0.013,
                0.080 - j * 0.006,
                0.074 - j * 0.005,
                0.0135,
                SASH,
                "Neck",
            )
        # A leather document pouch and envelope flap sit below the diagonal strap.
        pouch_start = len(f.positions)
        f.plate(
            [
                (-0.132, 1.185, -0.112),
                (-0.015, 1.20, -0.148),
                (0.001, 1.085, -0.142),
                (-0.121, 1.062, -0.107),
            ],
            (0, 0, -0.039),
            LEATHER,
            "Spine",
        )
        f.plate(
            [
                (-0.135, 1.183, -0.152),
                (-0.016, 1.199, -0.184),
                (-0.018, 1.142, -0.180),
                (-0.075, 1.111, -0.168),
                (-0.122, 1.138, -0.154),
            ],
            (0, 0, -0.007),
            BRASS,
            "Spine",
        )
        f.ball(
            (-0.073, 1.147, -0.181),
            (0.012, 0.012, 0.007),
            LIGHT_GOLD,
            "Spine",
            n=10,
            stacks=6,
        )
        # Fit the document pouch at belt height on the right rear quarter,
        # clear of the painted haori and its independently weighted hem.
        for k in range(pouch_start, len(f.positions)):
            x, y, z = f.positions[k]
            f.positions[k] = (x + 0.161, y - 0.203, z - 0.001)
            f.weights[k] = (("Hips", 1.0),)
    else:
        # Cuirass plates follow the body on both front and back, with rolled lips.
        for j in range(5):
            y = 1.091 + j * 0.055
            w = 0.15 + j * 0.009
            d = 0.11 + j * 0.005
            c.lacquer.loft(
                [
                    (0, y - 0.004, 0, w + 0.004, d + 0.005),
                    (0, y + 0.005, 0, w + 0.009, d + 0.011),
                    (0, y + 0.050, 0, w - 0.002, d + 0.002),
                ],
                WHITE,
                "Chest",
            )
            _ring(
                f,
                y + 0.002,
                w + 0.01,
                d + 0.013,
                0.0039,
                GOLD if j % 2 == 0 else SLATE,
                "Chest",
            )
        for side in (-1, 1):
            path = [
                (0.104 * side, 1.422, 0.041),
                (0.128 * side, 1.397, 0.090),
                (0.136 * side, 1.323, 0.115),
                (0.097 * side, 1.271, 0.132),
            ]
            f.sweep(path, [0.025, 0.032, 0.025, 0.017], [0.012] * 4, BRASS, "Chest")
            f.plate(
                [
                    (side * 0.045, 1.359, 0.129),
                    (side * 0.123, 1.327, 0.118),
                    (side * 0.092, 1.274, 0.145),
                    (side * 0.031, 1.302, 0.151),
                ],
                (0, 0.006, 0.014),
                GOLD,
                "Chest",
            )
        for face in (-1, 1):
            hoop(
                f,
                (0, 1.255, face * 0.151),
                0.041,
                0.047,
                0.008,
                LIGHT_GOLD,
                "Chest",
                0.3,
                2.96,
            )
            hoop(
                f,
                (0, 1.255, face * 0.151),
                0.041,
                0.047,
                0.008,
                GOLD,
                "Chest",
                3.46,
                6.16,
            )
        f.loft(
            [
                (0, 1.392, 0, 0.101, 0.084),
                (0, 1.424, 0, 0.108, 0.091),
                (0, 1.455, -0.002, 0.084, 0.076),
                (0, 1.484, 0, 0.074, 0.065),
                (0, 1.539, 0.002, 0.069, 0.061),
            ],
            NAVY,
            "Neck",
        )
        for j in range(3):
            _ring(
                f,
                1.419 + 0.019 * j,
                0.104 - 0.009 * j,
                0.089 - 0.006 * j,
                0.0058,
                BRASS,
                "Neck",
            )
    for side in (-1, 1):
        f.plate(
            [
                (side * 0.018, 1.056, 0.116),
                (side * 0.056, 1.042, 0.111),
                (side * 0.061, 1.006, 0.116),
                (side * 0.020, 0.989, 0.125),
            ],
            (0, 0, 0.009),
            GOLD,
            "Spine",
        )


def _legs(c: Cast) -> None:
    f = c.fittings
    for side, hand in ((1, "R"), (-1, "L")):
        thigh, knee, foot = (f"{k}.{hand}" for k in ("Hip", "Knee", "Foot"))
        rings = [
            (0.426, 0.128, 0.066, 0.065),
            (0.49, 0.127, 0.079, 0.075),
            (0.55, 0.126, 0.087, 0.083),
            (0.68, 0.119, 0.101, 0.092),
            (0.795, 0.112, 0.113, 0.102),
            (0.868, 0.108, 0.103, 0.096),
            (0.907, 0.104, 0.080, 0.080),
        ]
        c.brocade.loft(
            [(x * side, y, 0, rx, rz) for y, x, rx, rz in rings],
            WHITE,
            thigh,
            n=32,
            pleats=0.064,
            binds=[
                knee,
                ((knee, 0.55), (thigh, 0.45)),
                thigh,
                thigh,
                thigh,
                thigh,
                "Hips",
            ],
        )
        f.loft(
            [
                (side * x, y, z, w, d)
                for y, x, z, w, d in (
                    (0.077, 0.153, -0.013, 0.043, 0.042),
                    (0.139, 0.15, -0.006, 0.050, 0.048),
                    (0.271, 0.143, -0.010, 0.067, 0.067),
                    (0.346, 0.139, -0.005, 0.077, 0.066),
                    (0.432, 0.13, 0.005, 0.059, 0.056),
                    (0.479, 0.13, 0.006, 0.062, 0.059),
                )
            ],
            LEATHER if c.hero else NAVY,
            knee,
            n=18,
        )
        for n in range(6):
            t = n / 5
            y = 0.162 + 0.244 * t
            x = (0.151 - 0.019 * t) * side
            r = 0.051 + 0.018 * sin(t * pi)
            path = [
                (x + r * sin(a), y + 0.010 * cos(a + 0.8), -0.005 + (r * 0.94) * cos(a))
                for a in (k * tau / 20 for k in range(21))
            ]
            f.cord(path, 0.0062, IVORY if c.hero else BRASS, knee)
        f.loft(
            [
                (side * 0.153, y, z, w, d)
                for y, z, w, d in (
                    (0.008, 0.055, 0.056, 0.108),
                    (0.022, 0.059, 0.064, 0.118),
                    (0.046, 0.065, 0.063, 0.119),
                    (0.082, 0.041, 0.056, 0.098),
                    (0.126, -0.003, 0.045, 0.053),
                )
            ],
            INK,
            foot,
            n=20,
        )
        for sign in (-1, 1):
            foot_path = [
                (side * 0.153 + sign * 0.034, 0.043, 0.095),
                (side * 0.153 + sign * 0.032, 0.059, 0.108),
                (side * 0.153 + sign * 0.013, 0.069, 0.137),
                (side * 0.153, 0.051, 0.157),
            ]
            f.cord(foot_path, 0.0055, GOLD if not c.hero else RUBY, foot)
        f.loft(
            [
                (side * 0.153, y, z, w, d)
                for y, z, w, d in (
                    (0.009, 0.115, 0.040, 0.063),
                    (0.022, 0.124, 0.045, 0.059),
                    (0.044, 0.124, 0.038, 0.052),
                    (0.060, 0.113, 0.027, 0.044),
                )
            ],
            LEATHER if c.hero else SLATE,
            foot,
        )
        if not c.hero:
            c.lacquer.plate(
                [
                    (side * 0.13 - 0.047, 0.424, 0.054),
                    (side * 0.13 - 0.03, 0.482, 0.055),
                    (side * 0.13 + 0.04, 0.474, 0.055),
                    (side * 0.13 + 0.054, 0.421, 0.048),
                    (side * 0.143 + 0.039, 0.201, 0.043),
                    (side * 0.145 - 0.024, 0.157, 0.035),
                ],
                (0, 0, 0.035),
                WHITE,
                knee,
            )
            f.cord(
                [
                    (side * 0.13, 0.473, 0.093),
                    (side * 0.137, 0.358, 0.098),
                    (side * 0.145, 0.177, 0.074),
                ],
                0.006,
                GOLD,
                knee,
            )


def _arms(c: Cast) -> None:
    f = c.fittings
    for s, side in ((1, "R"), (-1, "L")):
        arm, elbow, hand = (f"{k}.{side}" for k in ("Shoulder", "Elbow", "Hand"))
        p = [
            (s * 0.193, 1.397, 0),
            (s * 0.214, 1.36, -0.001),
            (s * 0.239, 1.277, -0.004),
            (s * 0.262, 1.17, -0.006),
            (s * 0.271, 1.11, -0.009),
            (s * 0.275, 1.066, 0.0),
        ]
        sleeve = f if c.hero else c.brocade
        sleeve.sweep(
            p,
            [0.058, 0.076, 0.081, 0.074, 0.078, 0.067],
            [0.061, 0.080, 0.087, 0.072, 0.075, 0.067],
            IVORY if c.hero else WHITE,
            arm,
            binds=[
                (("Chest", 0.4), (arm, 0.6)),
                arm,
                arm,
                arm,
                ((arm, 0.6), (elbow, 0.4)),
                elbow,
            ],
            n=18,
        )
        f.sweep(
            p[-2:],
            [0.078, 0.069],
            [0.076, 0.070],
            RUBY if c.hero else BRASS,
            elbow,
            n=18,
        )
        if c.hero:
            # Bias pleats to the inner elbow. The hem and warm shadow fold stay
            # visible when the arm bends, breaking the cylindrical sleeve profile.
            for k in (-1, 1):
                points = [
                    (s * 0.242, 1.285, k * 0.079),
                    (s * 0.265, 1.205, k * 0.061),
                    (s * 0.290, 1.156, k * 0.066),
                    (s * 0.298, 1.120, k * 0.061),
                ]
                f.sweep(
                    points,
                    [0.001, 0.008, 0.007, 0.001],
                    [0.001, 0.003, 0.004, 0.001],
                    color("b5a58e"),
                    arm,
                    n=5,
                )
            if s > 0:
                f.plate(
                    [
                        (0.268, 1.287, 0.031),
                        (0.283, 1.284, -0.024),
                        (0.304, 1.193, -0.029),
                        (0.311, 1.145, 0.020),
                        (0.285, 1.162, 0.045),
                    ],
                    (0.012, 0, 0),
                    LEATHER,
                    arm,
                )
                for r in (0.0, 0.030):
                    f.ball(
                        (0.299, 1.215 + r, 0.023),
                        (0.007, 0.007, 0.007),
                        GOLD,
                        arm,
                        n=9,
                        stacks=5,
                    )
        f.sweep(
            [
                (s * 0.274, 1.070, 0),
                (s * 0.280, 1.008, 0.012),
                (s * 0.286, 0.902, 0.023),
                (s * 0.286, 0.857, 0.03),
            ],
            [0.060, 0.062, 0.046, 0.042],
            [0.057, 0.052, 0.040, 0.037],
            LEATHER if c.hero else NAVY,
            elbow,
        )
        for j in range(3):
            t = j / 3
            y = 0.908 + 0.115 * t
            x = (0.286 - 0.006 * t) * s
            f.loft(
                [
                    (x, y, 0.020, 0.047 + 0.014 * t, 0.043 + 0.010 * t),
                    (x, y + 0.012, 0.020, 0.048 + 0.014 * t, 0.043 + 0.010 * t),
                ],
                GOLD if not c.hero else SASH,
                elbow,
                n=14,
            )
        # Finger shapes follow the sword grip and leave a readable thumb line.
        f.ball((s * 0.298, 0.867, 0.032), (0.040, 0.039, 0.044), LEATHER, hand)
        for j in range(4):
            z = 0.004 + j * 0.018
            f.sweep(
                [
                    (s * 0.304, 0.852, z),
                    (s * 0.308, 0.839, z + 0.003),
                    (s * 0.284, 0.831, z + 0.003),
                    (s * 0.263, 0.847, z + 0.004),
                ],
                [0.012, 0.0125, 0.010, 0.0065],
                [0.008, 0.0095, 0.008, 0.006],
                color("b58769") if c.hero else LEATHER,
                hand,
                n=8,
            )
        f.sweep(
            [
                (s * 0.281, 0.880, 0.060),
                (s * 0.259, 0.868, 0.069),
                (s * 0.258, 0.849, 0.058),
            ],
            [0.015, 0.014, 0.009],
            [0.012, 0.010, 0.008],
            SKIN if c.hero else LEATHER,
            hand,
            n=8,
        )
        if c.hero:
            # One asymmetrical plate carries the bell guild's insignia.
            if s < 0:
                f.ball(
                    (s * 0.222, 1.38, -0.002), (0.102, 0.075, 0.104), NAVY, arm, n=20
                )
                f.cord(
                    [
                        (s * 0.313, 1.371, -0.035),
                        (s * 0.322, 1.348, 0.0),
                        (s * 0.299, 1.323, 0.061),
                    ],
                    0.008,
                    GOLD,
                    arm,
                )
        else:
            for j in range(4 if c.boss else 3):
                y = 1.424 - 0.046 * j
                x = s * (0.207 + 0.011 * j)
                w = 0.092 + 0.012 * j
                d = 0.113
                ring = [
                    (x - s * w * 0.62, y + 0.015, -d),
                    (x + s * w * 0.75, y + 0.012, -d * 0.81),
                    (x + s * w, y - 0.013, -d * 0.22),
                    (x + s * w, y - 0.014, d * 0.63),
                    (x + s * w * 0.50, y + 0.002, d),
                    (x - s * w * 0.60, y + 0.013, d * 0.81),
                ]
                c.lacquer.plate(ring, (s * 0.006, 0.032, 0.0), WHITE, arm)
                f.cord(ring[1:5], 0.006, GOLD if j in (0, 2) else SLATE, arm)
                for z in (-0.057, 0.041):
                    f.sweep(
                        [
                            (x + s * w * 0.98, y + 0.006, z),
                            (x + s * w * 1.02, y - 0.039, z + 0.009),
                        ],
                        [0.006, 0.005],
                        [0.005, 0.005],
                        SASH if c.boss else IVORY,
                        arm,
                        n=6,
                    )


def _skirts(c: Cast) -> None:
    f = c.fittings
    for s, side in ((1, "R"), (-1, "L")):
        hip = f"Hip.{side}"
        # Separate curved, overlapping apron panels articulate with the thighs.
        for j, angle in enumerate((0.37, 1.18, 2.08, 2.82)):
            path = []
            for y, rad in (
                (0.654, 0.252),
                (0.73, 0.233),
                (0.86, 0.199),
                (0.96, 0.173),
                (0.984, 0.159),
            ):
                points = []
                for k in range(7):
                    a = angle + (k / 6 - 0.5) * 0.84
                    fall = (
                        (0.075 * (1 - abs(k / 3 - 1))) if y == 0.654 and j != 1 else 0.0
                    )
                    points.append((s * rad * sin(a), y - fall, (rad * 0.74) * cos(a)))
                path.append(points if s > 0 else list(reversed(points)))
            shell = (
                c.brocade if c.hero and j in (0, 3) or not c.hero and j % 2 == 1 else f
            )
            shell.shape(
                path,
                WHITE if shell is c.brocade else (IVORY if c.hero else NAVY),
                hip,
                wrap=False,
                caps=False,
                binds=[hip, hip, ((hip, 0.65), ("Hips", 0.35)), "Hips", "Hips"],
            )
            f.cord(path[0], 0.0046, GOLD if not c.hero else RUBY, hip)
            for edge in (0, 6):
                f.cord([row[edge] for row in path], 0.003, GOLD, hip)
            if not c.hero:
                for edge_index in (1, 2):
                    f.cord(path[edge_index], 0.006, BRASS, hip)
        anchor = f"Sash.{side}"
        red = SASH if c.hero or c.boss else color("42908d")
        knots = [
            (s * 0.124, 1.014, -0.083),
            (s * 0.158, 1.000, -0.12),
            (s * 0.192, 0.962, -0.128),
        ]
        f.sweep(knots, [0.026, 0.041, 0.026], [0.014, 0.027, 0.017], red, "Hips", n=8)
        # Cut silk ribbon with a broken angular tip and a separately modeled gold selvage.
        dx = 0.27 if s > 0 else 0.18
        end = 0.64 if c.hero and s > 0 else 0.73
        ribbon = [
            (s * 0.165, 1.008, -0.110),
            (s * 0.20, 0.974, -0.159),
            (s * dx, 0.879, -0.206),
            (s * (dx + 0.05), end + 0.064, -0.195),
            (s * (dx + 0.085), end, -0.163),
        ]
        if not c.hero:
            ribbon = [(p[0] * 0.93, p[1] + 0.01, p[2]) for p in ribbon]
        f.sweep(
            ribbon,
            [0.020, 0.034, 0.042, 0.041, 0.0008],
            [0.009, 0.009, 0.010, 0.006, 0.001],
            red,
            anchor,
            n=6,
            tones=(red, red, mul(red, 0.76), mul(red, 0.67), red, mul(red, 0.93)),
        )
        f.cord(
            [add(p, (s * 0.019, 0, -0.006)) for p in ribbon[1:-1]],
            0.0029,
            LIGHT_GOLD,
            anchor,
            n=5,
        )
        if c.boss or c.name == "warden":
            m = f"Mantle.{side}"
            rows = []
            for t in (0.0, 0.18, 0.49, 0.78, 1.0):
                row = []
                for k in range(9):
                    q = k / 8
                    x = s * (
                        0.031 + q * (0.19 + t * (0.12 if c.boss else 0.045)) + 0.028 * t
                    )
                    y = (
                        1.411
                        - t * (0.63 if c.boss else 0.40)
                        - 0.055 * q
                        + (0.061 * abs(2 * q - 1) if t == 1 else 0)
                    )
                    z = -0.124 - 0.14 * t - 0.032 * sin(q * tau * 1.6 + 0.4) + 0.03 * q
                    row.append((x, y, z))
                rows.append(row)
            # Order edge winding toward the observer behind the fighter.
            if s > 0:
                rows = [list(reversed(row)) for row in rows]
            f.shape(
                rows,
                color("3f4b79") if c.boss else color("44878b"),
                m,
                wrap=False,
                caps=False,
            )
            for edge in (0, -1):
                f.cord([row[edge] for row in rows], 0.005, BRASS, m)
            f.cord(rows[-1], 0.007, LIGHT_GOLD, m)
            q = 3
            f.cord(
                [add(row[q], (0.0, 0.0, -0.006)) for row in rows],
                0.006,
                color("8aa9b0"),
                m,
            )
            if c.boss:
                # Broken-ring bronze embroidery across each cape panel.
                for i in range(2):
                    center = (
                        s * (0.112 + i * 0.024),
                        1.199 - i * 0.18,
                        -0.218 - i * 0.047,
                    )
                    hoop(f, center, 0.045, 0.06, 0.005, LIGHT_GOLD, m, 0.30, 5.11)
    if c.hero:
        sheath = prop("scabbard")
        f.extend(
            sheath,
            lambda p: (
                -0.164 - 0.026 * p[2] + p[0],
                0.989 - 0.60 * p[2] + p[1],
                -0.014 - 0.77 * p[2],
            ),
            "Hips",
        )


FACE_ROWS = [
    (1.490, 0.028, 0.038, 0.029),
    (1.506, 0.066, 0.077, 0.021),
    (1.531, 0.091, 0.097, 0.015),
    (1.566, 0.110, 0.110, 0.008),
    (1.604, 0.123, 0.118, 0.002),
    (1.649, 0.132, 0.124, -0.002),
    (1.691, 0.133, 0.124, -0.004),
    (1.734, 0.122, 0.122, -0.006),
    (1.764, 0.101, 0.108, -0.01),
    (1.792, 0.053, 0.066, -0.012),
    (1.798, 0.009, 0.02, -0.01),
]


def _face(c: Cast) -> None:
    f = c.fittings
    if not c.hero and not c.boss:
        f.loft(
            [
                (0, y, -0.007, w, d)
                for y, w, d in (
                    (1.490, 0.055, 0.055),
                    (1.54, 0.089, 0.082),
                    (1.598, 0.111, 0.096),
                    (1.654, 0.120, 0.108),
                    (1.702, 0.123, 0.105),
                    (1.755, 0.090, 0.090),
                    (1.777, 0.042, 0.042),
                )
            ],
            NAVY,
            "Head",
        )
        return
    skin = c.face
    rows = []
    for j in range((len(FACE_ROWS) - 1) * 3 + 1):
        idx, t = divmod(j, 3)
        a = FACE_ROWS[idx]
        b = FACE_ROWS[min(idx + 1, len(FACE_ROWS) - 1)]
        y, w, d, z = [p + (q - p) * t / 3 for p, q in zip(a, b, strict=True)]
        row = []
        for k in range(56):
            phi = k * tau / 56
            x = w * sin(phi)
            forward = max(0.0, cos(phi))
            # Model the bridge, nostril, brow, orbital folds and cheeks in depth.
            nose = 0.021 * exp(
                -((x / 0.023) ** 2) - ((y - 1.596) / 0.024) ** 2
            ) + 0.015 * exp(-((x / 0.019) ** 2) - ((y - 1.627) / 0.045) ** 2)
            eye = 0.0065 * exp(
                -(((abs(x) - 0.051) / 0.033) ** 2) - ((y - 1.649) / 0.014) ** 2
            )
            arch = 0.006 * exp(
                -(((abs(x) - 0.054) / 0.043) ** 2) - ((y - 1.676) / 0.011) ** 2
            )
            chin = 0.007 * exp(-((x / 0.036) ** 2) - ((y - 1.531) / 0.019) ** 2)
            cheeks = 0.009 * exp(
                -(((abs(x) - 0.066) / 0.03) ** 2) - ((y - 1.609) / 0.020) ** 2
            )
            p = (
                x,
                y,
                z + d * cos(phi) + (nose + eye + arch + chin + cheeks) * forward**3,
            )
            row.append(p)
        rows.append(row)

    def uv(j: int, k: int, p: V) -> tuple[float, float]:
        front = cos(k * tau / 56) > 0.1
        return (
            (
                max(0.002, min(0.998, 0.5 - p[0] / 0.218)),
                max(0.002, min(0.998, (1.720 - p[1]) / 0.193)),
            )
            if front
            else (0.005, 0.99)
        )

    skin.shape(rows, WHITE, "Head", uv_fn=uv)
    if c.hero:
        # Facial planes use an artist-directed normal near the nose and brows.
        # The geometry still gives a three-quarter/profile silhouette and proper depth.
        for i, (x, y, z) in enumerate(skin.positions):
            if 0.09 < z and abs(x) < 0.094 and 1.521 < y < 1.715:
                w = exp(-((x / 0.088) ** 6) - ((y - 1.62) / 0.079) ** 6)
                broad = unit((x / 0.17, (y - 1.62) / 0.34, 1.0))
                skin.normals[i] = unit(mix(unit(skin.normals[i]), broad, 0.83 * w))
    for s in (-1, 1):
        f.ball(
            (s * 0.126, 1.624, 0.000),
            (0.022, 0.035, 0.019),
            SKIN if c.hero else BRASS,
            "Head",
            n=14,
            stacks=8,
        )
        if c.hero:
            f.ball(
                (s * 0.143, 1.621, 0.009),
                (0.006, 0.020, 0.010),
                color("bd8074"),
                "Head",
                n=10,
                stacks=6,
            )
            hoop(f, (s * 0.136, 1.583, 0.008), 0.011, 0.015, 0.0025, LIGHT_GOLD, "Head")
            f.sweep(
                [
                    (s * 0.136, 1.571, 0.009),
                    (s * 0.136, 1.555, 0.01),
                    (s * 0.136, 1.538, 0.008),
                ],
                [0.003, 0.008, 0.001],
                [0.003, 0.004, 0.001],
                color("84c7bd"),
                "Head",
                n=6,
            )


def _hair(c: Cast) -> None:
    h = c.hair
    base = color("2c2731")
    middle = color("4b3c47")
    glint = color("88665f")
    if not c.hero:
        base, middle, glint = (
            (color("cbc4b0"), color("e3dfc8"), color("f1e9ce"))
            if c.boss
            else (INK, NAVY, SLATE)
        )
    # Scalp cap with a high hairline, swept temporal edges and full coverage at the nape.
    rows = []
    for j in range(10):
        t = j / 9
        row = []
        for k in range(48):
            a = tau * k / 48
            front = (cos(a) + 1) * 0.5
            bottom = 1.527 + 0.178 * front**2
            v = 0.055 + t * (1.01 - 0.055)
            y = 1.802 - (1.802 - bottom) * v * v
            r = sin(v * pi * 0.59)
            row.append((0.140 * r * sin(a), y, -0.008 + 0.139 * r * cos(a)))
        rows.append(row)
    if c.hero:
        h.shape(list(reversed(rows)), base, "Head")
    else:
        hood = [
            [(x * 0.88, 1.62 + (y - 1.62) * 0.74, z * 0.86) for x, y, z in r]
            for r in reversed(rows)
        ]
        h.shape(hood, NAVY, "Head")
    tones = (middle, base, base, mul(base, 0.78), base, middle)
    # The hair is built from curved, broad lock groups with a cel specular edge.
    count = 27 if c.hero else 20
    for k in range(count):
        a = tau * k / count
        d = sin(a)
        z = cos(a)
        front = (z + 1) * 0.5
        if not c.hero and z > 0.22:
            continue
        end = 1.49 + 0.200 * front**2 + 0.013 * sin(5 * a)
        if c.hero and z > 0.38:
            end = 1.568 + 0.110 * abs(sin(a * 1.2 + 0.48)) + 0.022 * d
        start = a - 0.49 + 0.08 * sin(a * 3)
        points = [
            (0.045 * sin(start), 1.798, -0.023 + 0.051 * cos(start)),
            (0.10 * sin(a - 0.33), 1.772, -0.011 + 0.112 * cos(a - 0.33)),
            (0.132 * sin(a - 0.16), 1.736, -0.006 + 0.142 * cos(a - 0.16)),
            (0.144 * sin(a + 0.014), end + 0.043, -0.009 + 0.144 * cos(a + 0.014)),
            (0.148 * sin(a + 0.08), end, -0.008 + 0.14 * cos(a + 0.08)),
        ]
        if c.hero and z > 0.55:
            # Shorten the eyes' central bangs; one off-centre tapered strand crosses the brow.
            points[-2] = (
                points[-2][0],
                max(points[-2][1], 1.707),
                points[-2][2] + 0.001,
            )
            points[-1] = (
                points[-1][0] + 0.013,
                max(points[-1][1], 1.674) + 0.004 * sin(2 * a),
                points[-1][2] + 0.008,
            )
        if not c.hero:
            # Flow out from beneath the helmet rim, never through its shell.
            points = points[2:]
            points[0] = (points[0][0] * 0.87, 1.669, points[0][2] * 0.87)
            points[1] = (points[1][0], 1.599, points[1][2])
            points[2] = (
                points[2][0] * 1.05,
                min(1.556, points[2][1]),
                points[2][2] * 1.05,
            )
            h.sweep(
                points,
                [0.015, 0.023, 0.001],
                [0.009, 0.014, 0.001],
                middle,
                "Head",
                n=6,
                width_axis=(cos(a), 0, -sin(a)),
                tones=tones,
            )
            continue
        axis = (cos(a), 0, -sin(a))
        h.sweep(
            points,
            [0.010, 0.028, 0.031, 0.022, 0.001],
            [0.004, 0.009, 0.012, 0.008, 0.001],
            base,
            "Head",
            n=6,
            width_axis=axis,
            tones=tones,
        )
        if k % 3 != 0:
            p = [add(points[i], (0.017 * d, 0.003, 0.017 * z)) for i in (1, 2, 3)]
            h.sweep(
                p,
                [0.001, 0.0075, 0.0005],
                [0.001, 0.0015, 0.0004],
                glint,
                "Head",
                n=4,
                width_axis=axis,
            )
    if c.hero:
        f = c.fittings
        h.ball((-0.021, 1.764, -0.120), (0.068, 0.068, 0.072), base, "Tail")
        f.sweep(
            [(-0.020, 1.766, -0.137), (-0.022, 1.735, -0.159), (-0.025, 1.728, -0.172)],
            [0.055, 0.057, 0.051],
            [0.042, 0.043, 0.037],
            SASH,
            "Tail",
            n=14,
        )
        for k in range(17):
            a = k * tau / 17
            w = 0.023 * cos(a)
            d = 0.026 * sin(a)
            path = [
                (-0.022 + w, 1.759, -0.145 + d),
                (-0.021 + w * 2, 1.685, -0.207 + d),
                (-0.047 + w * 2.4, 1.567, -0.242 + d * 2.2),
                (-0.080 + w * 2.1, 1.456, -0.230 + d * 1.8),
                (-0.127 + w * 1.2, 1.354 + 0.038 * sin(a * 3), -0.245 + d * 0.8),
                (-0.165 + w, 1.315 + 0.047 * sin(a * 3), -0.263 + d),
            ]
            h.sweep(
                path,
                [0.021, 0.032, 0.034, 0.029, 0.020, 0.001],
                [0.012, 0.021, 0.024, 0.019, 0.011, 0.001],
                middle,
                "Tail",
                n=6,
                width_axis=(1, 0, 0),
                tones=tones,
                binds=[
                    "Tail",
                    "Tail",
                    "Tail",
                    (("Tail", 0.46), ("TailTip", 0.54)),
                    "TailTip",
                    "TailTip",
                ],
            )
            if k in (1, 4, 8, 10, 13, 15):
                shine = [add(p, (cos(a) * 0.016, 0, sin(a) * 0.015)) for p in path[1:5]]
                h.sweep(
                    shine,
                    [0.001, 0.006, 0.004, 0.0006],
                    [0.001] * 4,
                    glint,
                    "Tail",
                    n=4,
                    binds=[
                        "Tail",
                        "Tail",
                        (("Tail", 0.4), ("TailTip", 0.6)),
                        "TailTip",
                    ],
                )
        for s in (-1, 1):
            bow = [
                (-0.025, 1.735, -0.165),
                (s * 0.073, 1.753, -0.194),
                (s * 0.102, 1.728, -0.209),
                (s * 0.082, 1.702, -0.223),
                (-0.017, 1.721, -0.178),
            ]
            f.sweep(
                bow,
                [0.009, 0.019, 0.021, 0.014, 0.004],
                [0.006, 0.007, 0.007, 0.006, 0.002],
                SASH,
                "Tail",
                n=6,
            )
            tail = [
                (-0.02, 1.726, -0.172),
                (s * 0.064, 1.692, -0.212),
                (s * 0.084, 1.603, -0.260),
                (s * 0.118, 1.502, -0.279),
                (s * 0.159, 1.460, -0.266),
            ]
            f.sweep(
                tail,
                [0.012, 0.017, 0.017, 0.012, 0.0005],
                [0.005, 0.006, 0.005, 0.003, 0.0007],
                SASH,
                "Tail",
                n=6,
                binds=["Tail", "Tail", "Tail", "TailTip", "TailTip"],
            )


def _helm(c: Cast) -> None:
    f = c.fittings
    if c.name == "sentinel":
        hat_start = len(c.lacquer.positions)
        trim_start = len(f.positions)
        c.lacquer.loft(
            [
                (0, 1.653, 0, 0.212, 0.198),
                (0, 1.665, -0.003, 0.238, 0.219),
                (0, 1.684, -0.008, 0.217, 0.196),
                (0, 1.758, -0.009, 0.108, 0.108),
                (0, 1.799, -0.01, 0.028, 0.024),
            ],
            WHITE,
            "Head",
            n=36,
        )
        _ring(f, 1.665, 0.238, 0.219, 0.0045, GOLD, "Head", -0.003)
        for i in range(12):
            a = tau * i / 12
            f.cord(
                [
                    (0.022 * sin(a), 1.799, -0.009 + 0.022 * cos(a)),
                    (0.114 * sin(a), 1.752, -0.009 + 0.108 * cos(a)),
                    (0.233 * sin(a), 1.669, -0.003 + 0.213 * cos(a)),
                ],
                0.0024,
                BRASS,
                "Head",
                n=5,
            )
        for surface, start in ((c.lacquer, hat_start), (f, trim_start)):
            for j in range(start, len(surface.positions)):
                x, y, z = surface.positions[j]
                surface.positions[j] = (x, y + 0.028, z)
        f.plate(
            [
                (-0.105, 1.622, 0.099),
                (-0.044, 1.643, 0.127),
                (0, 1.631, 0.139),
                (0.093, 1.626, 0.101),
                (0.074, 1.541, 0.098),
                (0, 1.514, 0.105),
                (-0.075, 1.54, 0.097),
            ],
            (0, 0, 0.015),
            color("63534e"),
            "Head",
        )
        for s in (-1, 1):
            f.sweep(
                [
                    (s * 0.103, 1.644, 0.113),
                    (s * 0.055, 1.659, 0.139),
                    (s * 0.023, 1.654, 0.151),
                ],
                [0.003, 0.008, 0.002],
                [0.002, 0.003, 0.001],
                color("e4c591"),
                "Head",
            )
            # Shi-koro ties, cheek ridges and intake slots under the visor.
            for i in range(3):
                y = 1.555 + 0.018 * i
                f.cord(
                    [
                        (s * 0.024, y + 0.004, 0.150),
                        (s * 0.046, y, 0.145),
                        (s * 0.079, y + 0.009, 0.132),
                    ],
                    0.0032,
                    INK,
                    "Head",
                    n=6,
                )
            f.cord(
                [
                    (s * 0.102, 1.667, 0.090),
                    (s * 0.115, 1.601, 0.065),
                    (s * 0.045, 1.504, 0.076),
                    (s * 0.018, 1.476, 0.035),
                ],
                0.0055,
                BRASS,
                "Head",
            )
    else:
        boss = c.boss
        plume = "Head"
        c.lacquer.loft(
            [
                (0, 1.665, -0.018, 0.151, 0.135),
                (0, 1.707, -0.017, 0.158, 0.156),
                (0, 1.755, -0.019, 0.135, 0.134),
                (0, 1.794, -0.021, 0.087, 0.090),
                (0, 1.802, -0.02, 0.038, 0.040),
            ],
            WHITE,
            "Head",
            n=32,
        )
        for k in range(5):
            a = pi * (0.55 + 0.22 * k)
            f.cord(
                [
                    (0.048 * sin(a), 1.803, -0.023 + 0.049 * cos(a)),
                    (0.112 * sin(a), 1.767, -0.02 + 0.110 * cos(a)),
                    (0.153 * sin(a), 1.69, -0.017 + 0.145 * cos(a)),
                ],
                0.006,
                GOLD,
                "Head",
            )
        # Swept jaw guards leave the painted guardian mask visible in the center.
        for s in (-1, 1):
            f.plate(
                [
                    (s * 0.103, 1.691, 0.101),
                    (s * 0.158, 1.716, 0.045),
                    (s * 0.168, 1.656, 0.013),
                    (s * 0.140, 1.551, 0.043),
                    (s * 0.097, 1.501, 0.083),
                    (s * 0.113, 1.602, 0.096),
                ],
                (s * 0.015, 0, 0.008),
                BRASS,
                "Head",
            )
            if boss:
                for i in range(3):
                    y = 1.560 + 0.037 * i
                    f.cord(
                        [
                            (s * 0.098, y, 0.083),
                            (s * 0.128, y + 0.016, 0.049),
                            (s * 0.146, y + 0.038, 0.034),
                        ],
                        0.0043,
                        LIGHT_GOLD,
                        "Head",
                        n=6,
                    )
                f.plate(
                    [
                        (s * 0.118, 1.658, 0.076),
                        (s * 0.123, 1.606, 0.075),
                        (s * 0.089, 1.528, 0.081),
                        (s * 0.048, 1.497, 0.071),
                        (s * 0.068, 1.542, 0.097),
                        (s * 0.105, 1.609, 0.10),
                    ],
                    (s * 0.008, 0, 0.007),
                    color("75604f"),
                    "Head",
                )
                path = [
                    (s * 0.086, 1.705, 0.100),
                    (s * 0.130, 1.753, 0.081),
                    (s * 0.190, 1.789, 0.061),
                    (s * 0.232, 1.858, 0.038),
                    (s * 0.229, 1.910, 0.044),
                    (s * 0.210, 1.964, 0.069),
                ]
                f.sweep(
                    path,
                    [0.031, 0.034, 0.029, 0.022, 0.012, 0.001],
                    [0.027, 0.027, 0.021, 0.016, 0.009, 0.001],
                    GOLD,
                    "Head",
                    n=7,
                    tones=(BRASS, GOLD, LIGHT_GOLD, LIGHT_GOLD, GOLD, BRASS, BRASS),
                )
                f.sweep(
                    [
                        (s * 0.067, 1.722, 0.114),
                        (s * 0.096, 1.779, 0.106),
                        (s * 0.098, 1.817, 0.10),
                    ],
                    [0.019, 0.013, 0.001],
                    [0.015, 0.009, 0.001],
                    IVORY,
                    "Head",
                    n=7,
                )
            else:
                f.sweep(
                    [
                        (s * 0.009, 1.734, 0.137),
                        (s * 0.057, 1.766, 0.128),
                        (s * 0.101, 1.835, 0.088),
                        (s * 0.108, 1.88, 0.069),
                    ],
                    [0.016, 0.020, 0.010, 0.0005],
                    [0.008, 0.009, 0.006, 0.001],
                    LIGHT_GOLD,
                    "Head",
                    n=6,
                )
        if not boss:
            f.plate(
                [
                    (-0.107, 1.675, 0.109),
                    (0, 1.689, 0.153),
                    (0.108, 1.675, 0.109),
                    (0.095, 1.598, 0.125),
                    (0, 1.52, 0.146),
                    (-0.092, 1.593, 0.125),
                ],
                (0, 0, 0.024),
                SLATE,
                "Head",
            )
            for s in (-1, 1):
                f.sweep(
                    [
                        (s * 0.089, 1.656, 0.149),
                        (s * 0.044, 1.646, 0.175),
                        (s * 0.012, 1.643, 0.181),
                    ],
                    [0.005, 0.008, 0.002],
                    [0.003, 0.004, 0.002],
                    color("e3c476"),
                    "Head",
                )
            path = [
                (0, 1.787, -0.034),
                (0, 1.855, -0.066),
                (-0.006, 1.878, -0.141),
                (0.004, 1.816, -0.199),
                (0.014, 1.721, -0.247),
                (0.023, 1.699, -0.259),
            ]
            f.sweep(
                path,
                [0.018, 0.030, 0.037, 0.027, 0.017, 0.0005],
                [0.012, 0.021, 0.027, 0.021, 0.011, 0.0005],
                color("689998"),
                plume,
                n=8,
            )


def character(name: str) -> Cast:
    c = Cast(name)
    _torso(c)
    _legs(c)
    _arms(c)
    _skirts(c)
    _face(c)
    _hair(c)
    if not c.hero:
        _helm(c)
    hand = bones_for(name)["Hand.R"][1]
    c.fittings.extend(prop(EQUIPMENT[name]), lambda p: add(hand, p), "Hand.R")
    return c
