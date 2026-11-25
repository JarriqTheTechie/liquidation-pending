"""Character-specific market tools and ornamental ferry swords modeled in rest space."""

from math import cos, sin, tau

from engine.example.stormbell.source_assets.cast_mesh import V, add, color, mix

from .cast_wardrobe import GOLD, INK, IVORY, LEATHER, Model, Person, ribbon


def outfit(c: Person, m: Model, low: bool) -> None:
    g = m.cloth
    a = color(c.accent)
    main = color(c.jacket)
    if c.gear == "kasa":
        rings = [
            (0, 1.732, -0.010, 0.229, 0.212),
            (0, 1.740, -0.010, 0.234, 0.219),
            (0, 1.774, -0.011, 0.177, 0.168),
            (0, 1.827, -0.013, 0.086, 0.080),
            (0, 1.849, -0.013, 0.017, 0.017),
        ]
        g.loft(rings, color("caa872"), "Head", n=24 if low else 42)
        for i in range(6 if low else 13):
            p = tau * i / (6 if low else 13)
            g.cord(
                [
                    (0.02 * sin(p), 1.845, -0.013 + 0.020 * cos(p)),
                    (0.095 * sin(p), 1.823, -0.013 + 0.09 * cos(p)),
                    (0.228 * sin(p), 1.74, -0.010 + 0.214 * cos(p)),
                ],
                0.0023,
                color("ae8c61"),
                "Head",
                5,
            )
    if c.gear == "apron":
        rows = []
        for y, w, z in (
            (0.645, 0.165, 0.135),
            (0.778, 0.180, 0.141),
            (0.906, 0.183, 0.130),
            (1.013, 0.162, 0.123),
            (1.16, 0.114, 0.123),
            (1.328, 0.102, 0.142),
        ):
            rows.append(
                [
                    (
                        w * (2 * i / 8 - 1),
                        y,
                        z * (1 - 0.15 * (2 * i / 8 - 1) ** 2) + 0.005,
                    )
                    for i in range(9)
                ]
            )
        g.shape(
            rows,
            a,
            "Spine",
            wrap=False,
            caps=False,
            binds=["Hips", "Hips", "Hips", "Hips", "Spine", "Chest"],
        )
        for s in (-1, 1):
            ribbon(
                g,
                [
                    (s * 0.090, 1.318, 0.124),
                    (s * 0.115, 1.402, 0.104),
                    (s * 0.098, 1.444, 0.034),
                ],
                [0.012, 0.014, 0.011],
                IVORY,
                "Chest",
            )
        g.plate(
            [
                (-0.099, 0.968, 0.135),
                (0.004, 0.968, 0.140),
                (-0.002, 0.899, 0.143),
                (-0.084, 0.881, 0.139),
            ],
            (0, 0, 0.005),
            mix(a, IVORY, 0.26),
            "Hips",
        )
    if c.gear in ("satchel", "basket", "captain", "ferryman"):
        ribbon(
            g,
            [
                (-0.152, 1.418, 0.067),
                (-0.085, 1.339, 0.140),
                (0.014, 1.232, 0.143),
                (0.106, 1.111, 0.100),
                (0.153, 1.039, 0.083),
            ],
            [0.017, 0.018, 0.020, 0.018, 0.016],
            LEATHER,
            "Chest",
        )
        g.plate(
            [
                (0.092, 1.130, 0.103),
                (0.119, 1.104, 0.094),
                (0.140, 1.132, 0.089),
                (0.110, 1.154, 0.105),
            ],
            (0, 0, 0.006),
            GOLD,
            "Spine",
        )
        g.loft(
            [
                (0.163, 0.860, 0.047, 0.050, 0.034),
                (0.167, 0.874, 0.047, 0.062, 0.044),
                (0.164, 0.979, 0.045, 0.064, 0.045),
                (0.162, 0.994, 0.045, 0.054, 0.038),
            ],
            LEATHER,
            "Hips",
            n=12,
        )
        g.plate(
            [
                (0.118, 0.979, 0.082),
                (0.212, 0.977, 0.079),
                (0.197, 0.933, 0.090),
                (0.147, 0.924, 0.093),
            ],
            (0, 0, 0.005),
            mix(LEATHER, a, 0.30),
            "Hips",
        )
    if c.gear == "basket":
        rings = [
            (0, 1.005, -0.155, 0.111, 0.089),
            (0, 1.047, -0.160, 0.131, 0.102),
            (0, 1.333, -0.164, 0.164, 0.114),
            (0, 1.357, -0.164, 0.162, 0.113),
        ]
        g.loft(rings, color("bc945e"), "Chest", n=20)
        for j in range(5):
            y = 1.055 + 0.063 * j
            g.cord(
                [
                    (
                        (0.132 + 0.006 * j) * sin(i * tau / 20),
                        y,
                        -0.165 + (0.103 + 0.002 * j) * cos(i * tau / 20),
                    )
                    for i in range(21)
                ],
                0.005,
                LEATHER,
                "Chest",
                5,
            )
        for j in range(4):
            x = (j - 1.5) * 0.047
            g.loft(
                [
                    (x, 1.32, -0.17, 0.024, 0.033),
                    (x, 1.425 + 0.026 * (j % 2), -0.168, 0.023, 0.032),
                ],
                color("a9a179"),
                "Chest",
                n=8,
            )
    if c.gear == "hood":
        g.loft(
            [
                (0, 1.36, -0.004, 0.174, 0.132),
                (0, 1.402, -0.014, 0.157, 0.117),
                (0, 1.437, -0.016, 0.109, 0.104),
                (0, 1.466, -0.014, 0.079, 0.082),
            ],
            mix(main, INK, 0.40),
            "Chest",
            n=20,
        )
        g.ball(
            (0, 1.337, -0.114),
            (0.124, 0.095, 0.052),
            mix(main, INK, 0.42),
            "Chest",
            n=15,
            stacks=8,
        )
    if c.gear in ("captain", "vest", "bracer", "ribbons"):
        s = -1 if c.gear in ("bracer", "ribbons") else 1
        if c.gear in ("vest", "captain"):
            for ss in (-1, 1):
                ribbon(
                    g,
                    [
                        (ss * 0.155, 1.410, 0.074),
                        (ss * 0.123, 1.349, 0.121),
                        (ss * 0.106, 1.208, 0.121),
                        (ss * 0.119, 1.074, 0.088),
                    ],
                    [0.040, 0.055, 0.046, 0.036],
                    mix(main, INK, 0.44),
                    "Chest",
                    0.008,
                )
                if c.gear == "captain":
                    for j in range(3):
                        g.cord(
                            [
                                (ss * 0.057, 1.23 + j * 0.048, 0.143),
                                (ss * 0.138, 1.236 + j * 0.048, 0.112),
                            ],
                            0.004,
                            GOLD,
                            "Chest",
                            6,
                        )
        if c.gear == "bracer":
            g.loft(
                [
                    (s * 0.284, 1.021, 0.012, 0.063, 0.055),
                    (s * 0.280, 1.093, 0.004, 0.069, 0.058),
                    (s * 0.277, 1.130, -0.005, 0.073, 0.059),
                ],
                LEATHER,
                "Elbow.L",
                n=16,
            )
        if c.gear == "ribbons":
            for j, t in enumerate(("c7787a", "d69d69", "90b2a6")):
                ribbon(
                    g,
                    [
                        (0.122 + j * 0.011, 1.02, -0.048),
                        (0.154 + j * 0.019, 0.938, -0.072),
                        (0.154 + j * 0.023, 0.83 - j * 0.038, -0.079),
                    ],
                    [0.013, 0.015, 0.005],
                    color(t),
                    "Sash.R",
                )
    if c.gear == "ferryman":
        sheath = [
            (-0.177, 0.992, 0.104),
            (-0.175, 0.951, 0.046),
            (-0.174, 0.858, -0.116),
            (-0.167, 0.726, -0.384),
            (-0.137, 0.624, -0.575),
        ]
        g.sweep(
            sheath,
            [0.021, 0.023, 0.023, 0.022, 0.016],
            [0.015, 0.016, 0.017, 0.016, 0.012],
            color("5b514c"),
            "Hips",
            n=12,
        )
        for lo, hi in ((0, 1), (3, 4)):
            a0, b0 = sheath[lo], sheath[hi]
            start = a0 if lo == 0 else mix(a0, b0, 0.87)
            end = mix(a0, b0, 0.22) if lo == 0 else b0
            m.metal.sweep(
                [start, end], [0.024, 0.023], [0.017, 0.017], GOLD, "Hips", n=12
            )
    if c.length:
        weapon(c, m)


def weapon(c: Person, m: Model) -> None:
    base = (0.286, 0.834, 0.066)

    def p(x: float, y: float, z: float) -> V:
        return add(base, (x, y, z))

    # Blade is faceted as a forged bevel, narrowing into a subtly recurved tip.
    g = m.blade
    h = m.blade
    b = "Hand.R"
    L = c.length
    for y in (-0.001, 0.001):
        rows = []
        for t, w in (
            (0.105, 0.020),
            (0.150, 0.024),
            (L * 0.54, 0.020),
            (L * 0.82, 0.016),
            (L - 0.054, 0.013),
            (L, 0.0005),
        ):
            x = -0.061 * (max(0, t - 0.105) / (L - 0.105)) ** 1.7
            rows.append(
                [
                    p(x - w, y, t),
                    p(x - w * 0.16, y + (1 if y > 0 else -1) * 0.005, t),
                    p(x + w, y, t),
                ]
            )
        g.shape(
            rows,
            color("b9d2d7"),
            b,
            wrap=False,
            caps=False,
            tones=[color("c9d9db"), color("aebfc4"), color("eff3e4")],
        )
    for t, width, col in (
        (0.090, 0.064, GOLD),
        (0.096, 0.062, color("9b754e")),
        (-0.103, 0.023, GOLD),
    ):
        g.sweep(
            [p(0, 0, t - 0.003), p(0, 0, t + 0.003)],
            [width, width],
            [width * 0.61, width * 0.61],
            col,
            b,
            n=14,
        )
    h.sweep(
        [p(0, 0, -0.096), p(0, 0, -0.082), p(0, 0, 0.084)],
        [0.016, 0.021, 0.020],
        [0.014, 0.016, 0.016],
        INK,
        b,
        n=14,
    )
    for j in range(6):
        t = -0.075 + 0.026 * j
        h.cord(
            [
                p(
                    0.020 * sin(i * tau / 10),
                    0.016 * cos(i * tau / 10),
                    t + 0.017 * i / 10,
                )
                for i in range(11)
            ],
            0.0034,
            color(c.accent),
            b,
            6,
        )
