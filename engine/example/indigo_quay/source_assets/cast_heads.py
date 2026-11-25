"""Sculpted head surfaces, fitted face projection and hand-shaped hair masses."""

from math import cos, exp, sin, tau

from engine.example.stormbell.source_assets.cast_mesh import V, color, mix

from .cast_curves import sample, sweep
from .cast_wardrobe import GOLD, SKINS, WHITE, Model, Person

# chin to crown; width/depth, rear displacement and usable fraction of the painted face.
PROFILE = [
    (1.528, 0.013, 0.024, 0.053, 0.035),
    (1.538, 0.044, 0.047, 0.036, 0.112),
    (1.553, 0.066, 0.067, 0.021, 0.165),
    (1.582, 0.088, 0.085, 0.006, 0.231),
    (1.611, 0.104, 0.099, -0.003, 0.274),
    (1.644, 0.116, 0.108, -0.007, 0.296),
    (1.665, 0.119, 0.111, -0.010, 0.305),
    (1.693, 0.120, 0.117, -0.012, 0.310),
    (1.723, 0.119, 0.117, -0.014, 0.309),
    (1.749, 0.110, 0.109, -0.014, 0.28),
    (1.777, 0.092, 0.092, -0.014, 0.236),
    (1.791, 0.069, 0.074, -0.014, 0.186),
    (1.801, 0.042, 0.043, -0.012, 0.105),
    (1.807, 0.008, 0.010, -0.010, 0.025),
]


def sculpt(c: Person, m: Model, low: bool) -> None:
    r = 22 if low else 72
    profile = PROFILE if low else sample(PROFILE, 3)
    rows = []
    face_start = len(m.skin.positions)
    for y, w, d, cz, _ in profile:
        row = []
        for i in range(r):
            angle = tau * i / r
            side = sin(angle)
            front = cos(angle)
            x = side * w
            relief = 0.0
            if front > 0:
                # Physical bridge, tip, brow, cheekbones and philtrum also read in profile.
                relief = (
                    0.024 * exp(-((x / 0.024) ** 2) - ((y - 1.625) / 0.024) ** 2)
                    + 0.011 * exp(-((x / 0.018) ** 2) - ((y - 1.66) / 0.049) ** 2)
                    + 0.005
                    * exp(
                        -(((abs(x) - 0.056) / 0.036) ** 2) - ((y - 1.638) / 0.022) ** 2
                    )
                    - 0.004
                    * exp(
                        -(((abs(x) - 0.052) / 0.028) ** 2) - ((y - 1.669) / 0.011) ** 2
                    )
                    + 0.006 * exp(-((x / 0.046) ** 2) - ((y - 1.584) / 0.014) ** 2)
                ) * front**2
            row.append((x, y, cz + front * d + relief))
        rows.append(row)
    # Fingers, ears, neck and nape share the atlas' small unpigmented cloth swatch.
    m.skin.uvs[:face_start] = [(0.010, 0.010)] * face_start
    triangle_start = len(m.skin.indices)
    m.skin.shape(
        rows,
        WHITE,
        "Head",
        caps=False,
        uv_fn=lambda j, i, p: (
            0.5 + sin(i * tau / r) * profile[j][4],
            0.015 + 0.940 * (1.807 - p[1]) / 0.279,
        ),
    )
    # Split the UV chart at the temples. Interpolating a back-of-head swatch
    # against the face atlas would pull an entire iris across the jaw in profile.
    # Copied seam vertices retain the original smoothed sculpt normal.
    back: dict[int, int] = {}
    for start in range(triangle_start, len(m.skin.indices), 3):
        triangle = m.skin.indices[start : start + 3]
        front = sum(cos((v - face_start) % r * tau / r) for v in triangle)
        if front >= 0.0:
            continue
        for k, v in enumerate(triangle):
            if v not in back:
                back[v] = m.skin.vertex(
                    m.skin.positions[v],
                    SKINS[c.face],
                    "Head",
                    (0.010, 0.010),
                    m.skin.normals[v],
                )
            m.skin.indices[start + k] = back[v]
    for s in (-1, 1):
        p = len(m.skin.positions)
        m.skin.ball(
            (s * 0.116, 1.645, -0.006),
            (0.017, 0.031, 0.016),
            SKINS[c.face],
            "Head",
            n=10 if low else 16,
            stacks=6,
        )
        if not low:
            m.skin.ball(
                (s * 0.127, 1.646, -0.002),
                (0.008, 0.018, 0.009),
                mix(SKINS[c.face], color("ac6658"), 0.41),
                "Head",
                n=10,
                stacks=5,
            )
        m.skin.uvs[p:] = [(0.010, 0.010)] * (len(m.skin.uvs) - p)
    haircut(c, m, low)


def feather_tip(path: list[V], azimuth: float, layer: int) -> None:
    """Release a lock from the cap and turn the thinning end along the hair flow."""
    sn, cs = sin(azimuth), cos(azimuth)
    # Leave the eyebrows clear; the longer rear locks curl into the nape.
    turn = (0.010 + 0.016 * max(0.0, -cs)) * (0.73 if layer else 1.0)
    drop = (0.005 + 0.016 * max(0.0, -cs)) * (0.70 if layer else 1.0)
    for j, k in ((-2, 0.28), (-1, 1.0)):
        x, y, z = path[j]
        path[j] = (
            x + cs * turn * k + sn * 0.005 * k,
            y - drop * k,
            z - sn * turn * k + cs * 0.005 * k,
        )


def haircut(c: Person, m: Model, low: bool) -> None:
    h = m.hair
    shade = color(c.hair)
    light = mix(shade, color("c2b4a5"), 0.18)
    n = 20 if low else 64
    cap_rows = 9 if low else 19
    # Sculpt the dome down to the occiput, leaving a high irregular hairline at the brow.
    rows = []
    for j in range(cap_rows):
        k = j / (cap_rows - 1)
        line = []
        for i in range(n):
            p = i * tau / n
            front = cos(p)
            side = sin(p)
            edge = (
                1.651
                + 0.069 * front
                + 0.012 * side
                + (0.027 * max(-front, 0) if c.haircut == "wind" else 0.0)
            )
            if c.haircut in ("crop", "topknot", "bun"):
                edge += 0.018 * max(0, front)
            ang = (1 - k) * 1.585
            rad = sin(ang)
            line.append(
                (
                    side * 0.128 * rad - 0.010 * k,
                    edge + (1.826 - edge) * cos(ang),
                    -0.013 + 0.125 * front * rad - 0.011 * k,
                )
            )
        rows.append(line)
    h.shape(
        rows,
        shade,
        "Head",
        caps=True,
        uv_fn=lambda j, i, p: (i / n, 1 - j / (cap_rows - 1)),
    )
    count = (
        (12 if low else 23)
        if c.haircut not in ("crop", "topknot")
        else (8 if low else 17)
    )
    for i in range(count):
        p = tau * (i + 0.21) / count
        sn, cs = sin(p), cos(p)
        swing = 0.38 if c.haircut in ("wind", "officer", "tail") else 0.22
        forehead = max(0, cs)
        end = 1.601 + 0.102 * cs + 0.010 * sn + 0.012 * sin(3 * p + 0.6)
        if c.haircut in ("crop", "band", "topknot", "bun"):
            end += 0.035 * forehead + 0.015
        if c.haircut == "wind" and cs > 0.63:
            end += 0.018 - 0.014 * max(0, -sn)
        if c.haircut == "wind":
            end += 0.040 * max(-cs, 0)
        # Monotonic lock paths avoid doubled-back tubes on the short fringe.
        # A broad root tapers into a fine tip that curves off the cranium.
        span = 1.806 - end
        path = [
            (0.055 * sin(p + swing), 1.806, -0.022 + 0.060 * cos(p + swing)),
            (
                0.089 * sin(p + swing * 0.82),
                end + 0.78 * span,
                -0.019 + 0.096 * cos(p + swing * 0.82),
            ),
            (
                0.119 * sin(p + swing * 0.52),
                end + 0.52 * span,
                -0.017 + 0.121 * cos(p + swing * 0.52),
            ),
            (
                0.131 * sin(p + swing * 0.21),
                end + 0.24 * span,
                -0.015 + 0.131 * cos(p + swing * 0.21),
            ),
            (0.129 * sn + 0.007 * sin(3 * p), end, -0.013 + 0.123 * cs),
        ]
        if cs < -0.30:
            curl = 0.030 * sin(2.7 * p + 0.5)
            path[-2] = (
                path[-2][0] + curl * 0.45,
                path[-2][1] + 0.011 * cos(3 * p),
                path[-2][2] - 0.003,
            )
            path[-1] = (
                path[-1][0] + curl,
                end + 0.018 * cos(5 * p),
                path[-1][2] - 0.005,
            )

        hero = c.name == "ren"
        if hero:
            feather_tip(path, p, 0)
        wide = 0.039 if count < 16 else 0.029
        sweep(
            h,
            path,
            [
                0.012,
                wide,
                wide * 1.08,
                wide * (0.58 if hero else 0.76),
                0.0005 if hero else 0.0012,
            ],
            [0.007, 0.012, 0.014, 0.009 if hero else 0.012, 0.0005 if hero else 0.0014],
            mix(shade, light, 0.51 + 0.45 * sin(i * 4.1)),
            "Head",
            width_axis=(cs, 0.0, -sn),
            n=5 if low else 14,
            segments=1 if low else 4,
        )
        if not low and (i % 3 == 0 or forehead > 0.6):
            streak = [
                (x + sn * 0.010, y + 0.003, z + cs * 0.011) for x, y, z in path[1:4]
            ]
            h.sweep(
                streak,
                [0.001, 0.0036, 0.0006],
                [0.001, 0.002, 0.001],
                light,
                "Head",
                width_axis=(cs, 0.0, -sn),
                n=5,
            )
    if not low:
        # Overlapping upper layers radiate from the asymmetric crown part and
        # cross the lower layer before terminating in feathered ends.
        count_top = 14 if c.haircut in ("wind", "tail", "officer") else 9
        for j in range(count_top):
            p = tau * (j + 0.43) / count_top
            sn, cs = sin(p), cos(p)
            length = 0.077 + 0.068 * (1 - cs) * 0.5 + 0.012 * sin(3 * p)
            wind = 0.49 if c.haircut in ("wind", "officer", "tail") else 0.30
            q = p + wind
            crown = [
                (-0.014 + 0.023 * sin(q), 1.822, -0.025 + 0.030 * cos(q)),
                (-0.006 + 0.059 * sin(q), 1.813, -0.022 + 0.061 * cos(q)),
                (
                    0.095 * sin(p + 0.70 * wind),
                    1.791,
                    -0.017 + 0.100 * cos(p + 0.70 * wind),
                ),
                (
                    0.12 * sin(p + 0.31 * wind),
                    1.821 - 0.67 * length,
                    -0.014 + 0.127 * cos(p + 0.31 * wind),
                ),
                (0.133 * sn, 1.821 - length, -0.015 + 0.135 * cs),
            ]
            if c.name == "ren":
                feather_tip(crown, p, 1)
            wide = 0.023 + 0.005 * sin(3 * p)
            sweep(
                h,
                crown,
                [
                    0.009,
                    wide * 0.85,
                    wide,
                    wide * (0.55 if c.name == "ren" else 0.78),
                    0.0005 if c.name == "ren" else 0.0011,
                ],
                [
                    0.003,
                    0.007,
                    0.009,
                    0.006 if c.name == "ren" else 0.007,
                    0.0005 if c.name == "ren" else 0.001,
                ],
                mix(shade, light, 0.43 + 0.22 * cos(4 * p)),
                "Head",
                n=12,
                segments=4,
                width_axis=(cs, 0.0, -sn),
            )
    if c.haircut == "wind":
        # Short side sweeps and one cowlick rise directly out of the crown.
        for x, y, z, dx, dy, dz in (
            (-0.05, 1.806, -0.026, -0.044, 0.013, -0.030),
            (0.091, 1.754, -0.079, 0.044, -0.019, -0.026),
            (-0.111, 1.685, -0.067, -0.038, -0.037, -0.016),
        ):
            sweep(
                h,
                [
                    (x, y, z),
                    (x + 0.45 * dx, y + 0.3 * dy + 0.008, z + 0.35 * dz),
                    (x + 0.76 * dx, y + 0.59 * dy + 0.008, z + 0.7 * dz),
                    (x + dx, y + dy, z + dz),
                ],
                [0.008, 0.014, 0.010, 0.0008],
                [0.005, 0.008, 0.005, 0.0007],
                mix(shade, light, 0.36),
                "Head",
                n=6 if low else 12,
                segments=1 if low else 4,
            )
    if c.haircut in ("topknot", "bun", "tail", "officer"):
        bun = c.haircut in ("bun", "topknot", "officer")
        y = 1.766 if c.haircut in ("tail", "bun") else 1.810
        h.ball(
            (0, y, -0.124 if bun else -0.117),
            (0.064, 0.058, 0.061) if bun else (0.045, 0.037, 0.042),
            shade,
            "Head",
            n=14 if low else 22,
            stacks=8,
        )
        if bun:
            for j in range(4 if low else 7):
                a = (j + 0.3) * 0.72
                h.cord(
                    [
                        (0.047 * sin(a), y - 0.030, -0.160),
                        (0.063 * sin(a), y + 0.006, -0.176),
                        (0.037 * sin(a), y + 0.044, -0.159),
                    ],
                    0.0035,
                    light,
                    "Head",
                    5,
                )
            m.metal.cord(
                [
                    (-0.077, y + 0.014, -0.134),
                    (0.061, y + 0.030, -0.15),
                    (0.097, y + 0.037, -0.158),
                ],
                0.0047,
                GOLD,
                "Head",
                7,
            )
        else:
            h.sweep(
                [
                    (0, y, -0.119),
                    (0.016, y - 0.04, -0.162),
                    (0.032, y - 0.146, -0.178),
                    (0.050, y - 0.248, -0.155),
                    (0.058, y - 0.329, -0.173),
                ],
                [0.021, 0.047, 0.048, 0.035, 0.002],
                [0.022, 0.041, 0.036, 0.025, 0.003],
                shade,
                "Tail",
                n=12,
                binds=[
                    "Head",
                    "Tail",
                    "Tail",
                    (("Tail", 0.45), ("TailTip", 0.55)),
                    "TailTip",
                ],
            )
    if c.haircut == "band":
        from .cast_wardrobe import ribbon

        rows = [
            [
                (
                    0.132 * sin(i * tau / n),
                    y + 0.012 * cos(i * tau / n),
                    -0.013 + 0.132 * cos(i * tau / n),
                )
                for i in range(n)
            ]
            for y in (1.688, 1.710)
        ]
        m.cloth.shape(rows, color(c.accent), "Head", caps=False)
        ribbon(
            m.cloth,
            [
                (0.116, 1.70, -0.066),
                (0.142, 1.685, -0.113),
                (0.155, 1.632, -0.141),
                (0.176, 1.603, -0.161),
            ],
            [0.012, 0.022, 0.019, 0.005],
            color(c.accent),
            "Head",
        )
    if c.name == "ren":
        m.metal.cord(
            [(0.113, 1.72, 0.055), (0.129, 1.734, 0.020), (0.133, 1.739, -0.004)],
            0.0038,
            GOLD,
            "Head",
            6,
        )
