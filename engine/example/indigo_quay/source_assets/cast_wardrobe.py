"""Original wardrobe, props and proportions for the Indigo Quay ferry market cast."""

from dataclasses import dataclass, field
from math import cos, sin, sqrt, tau

from engine.example.stormbell.source_assets.cast_mesh import (
    Bind,
    Surface,
    V,
    color,
    mix,
)

from .cast_curves import loft, smooth_section, sweep


@dataclass(frozen=True)
class Person:
    name: str
    role: str
    face: int
    hair: str
    haircut: str
    jacket: str
    pants: str
    accent: str
    gear: str
    scale: V
    length: float = 0.0


PEOPLE = {
    p.name: p
    for p in [
        Person(
            "ren",
            "Ren, the ferry hand",
            0,
            "283344",
            "wind",
            "294b73",
            "4b566a",
            "e7a54a",
            "ferryman",
            (1, 1, 1),
            0.88,
        ),
        Person(
            "bandit_1",
            "Sedge, the wharf collector",
            1,
            "443032",
            "band",
            "9a5142",
            "464854",
            "d2a052",
            "bracer",
            (1.17, 1.04, 1.12),
            0.79,
        ),
        Person(
            "bandit_2",
            "Hook, the rooftop lookout",
            2,
            "342c44",
            "tail",
            "655479",
            "38475a",
            "bc5452",
            "hood",
            (0.89, 0.96, 0.95),
            0.82,
        ),
        Person(
            "bandit_3",
            "Ash, the old tallyman",
            3,
            "8b877c",
            "topknot",
            "49635e",
            "665745",
            "ecc389",
            "vest",
            (1.10, 1.01, 1.09),
            0.85,
        ),
        Person(
            "bandit_4",
            "Sumi, the toll captain",
            1,
            "312832",
            "officer",
            "3d424c",
            "674948",
            "c86740",
            "captain",
            (1.09, 1.10, 1.02),
            0.95,
        ),
        Person(
            "civilian_1",
            "Aya, the silk stallholder",
            4,
            "49322e",
            "bun",
            "d99a63",
            "65716a",
            "598986",
            "apron",
            (0.93, 0.94, 1.03),
        ),
        Person(
            "civilian_2",
            "Mio, the fruit vendor",
            2,
            "4d3936",
            "crop",
            "9bab83",
            "676158",
            "ab8758",
            "kasa",
            (0.92, 0.95, 0.98),
        ),
        Person(
            "civilian_3",
            "Sota, the ferry deckhand and porter",
            1,
            "393437",
            "band",
            "647680",
            "57544e",
            "c99a62",
            "basket",
            (1.15, 1.06, 1.11),
        ),
        Person(
            "civilian_4",
            "Ume, the flower seller",
            4,
            "9b9189",
            "bun",
            "84917c",
            "5d6860",
            "d1ac85",
            "apron",
            (0.93, 0.90, 1.04),
        ),
        Person(
            "civilian_5",
            "Gen, the scale maker",
            3,
            "85847b",
            "crop",
            "527a89",
            "565861",
            "d6c794",
            "kasa",
            (1.05, 1.02, 1.01),
        ),
        Person(
            "civilian_6",
            "Nami, the dyer",
            2,
            "5b3d38",
            "tail",
            "b76067",
            "414e69",
            "e9bc78",
            "ribbons",
            (0.92, 1.01, 0.95),
        ),
        Person(
            "civilian_7",
            "Kai, the customs runner",
            0,
            "493b44",
            "wind",
            "af6751",
            "3f616c",
            "efd58e",
            "satchel",
            (0.88, 0.95, 0.91),
        ),
        Person(
            "civilian_8",
            "Iori, keeper of the blue book",
            2,
            "5a5361",
            "topknot",
            "817691",
            "68616c",
            "eab485",
            "vest",
            (0.98, 1.02, 0.98),
        ),
    ]
}
WHITE = (1.0, 1.0, 1.0)
SKINS = [
    color("ecc19c"),
    color("d9a47e"),
    color("e4b798"),
    color("dfb693"),
    color("ecc3a1"),
]
GOLD = color("d3a45b")
IVORY = color("e8d7b5")
LEATHER = color("694a40")
INK = color("343747")


@dataclass
class Model:
    skin: Surface = field(default_factory=Surface)
    hair: Surface = field(default_factory=Surface)
    cloth: Surface = field(default_factory=Surface)
    metal: Surface = field(default_factory=Surface)
    motif: Surface = field(default_factory=Surface)
    blade: Surface = field(default_factory=Surface)
    panel_end: int = 0


def waist(
    m: Surface, y: float, w: float, d: float, h: float, tint: V, bone: str
) -> None:
    m.loft(
        [
            (0, y - h, 0, w * 0.98, d * 0.98),
            (0, y - h * 0.64, 0, w, d),
            (0, y + h * 0.63, 0, w, d),
            (0, y + h, 0, w * 0.98, d * 0.98),
        ],
        tint,
        bone,
        n=28,
    )


def ribbon(
    m: Surface,
    path: list[V],
    widths: list[float],
    tint: V,
    bone: Bind,
    depth: float = 0.004,
) -> None:
    m.sweep(path, widths, [depth] * len(path), tint, bone, n=6)


def shoe(m: Surface, s: int, side: str, low: bool) -> None:
    foot = f"Foot.{side}"
    x = 0.153 * s
    loft(
        m,
        [
            (x, 0.019, 0.030, 0.057, 0.113),
            (x, 0.028, 0.035, 0.065, 0.133),
            (x, 0.058, 0.035, 0.067, 0.132),
            (x, 0.088, 0.023, 0.061, 0.106),
            (x, 0.124, 0.002, 0.050, 0.071),
            (x, 0.171, -0.006, 0.045, 0.050),
        ],
        color("464653"),
        foot,
        n=12 if low else 32,
        segments=1 if low else 3,
    )
    loft(
        m,
        [
            (x, 0.012, 0.036, 0.061, 0.124),
            (x, 0.022, 0.035, 0.067, 0.135),
            (x, 0.034, 0.035, 0.067, 0.134),
        ],
        color("817663"),
        foot,
        n=12 if low else 32,
        segments=1 if low else 3,
    )
    m.cord(
        [(x - 0.05, 0.081, 0.081), (x, 0.092, 0.109), (x + 0.049, 0.080, 0.081)],
        0.004,
        IVORY,
        foot,
        5,
    )

    if not low:
        # Split-toe stitching, reinforced heel and a crossing instep strap.
        for sign in (1, -1):
            sweep(
                m,
                [
                    (x + sign * 0.048, 0.056, 0.125),
                    (x + sign * 0.043, 0.077, 0.103),
                    (x + sign * 0.033, 0.090, 0.075),
                    (x + sign * 0.015, 0.111, 0.047),
                ],
                [0.002, 0.007, 0.007, 0.003],
                [0.002, 0.003, 0.003, 0.002],
                color("998358"),
                foot,
                n=8,
                segments=3,
            )
        m.cord(
            [
                (x - s * 0.011, 0.040, 0.164),
                (x - s * 0.011, 0.062, 0.153),
                (x - s * 0.017, 0.077, 0.132),
            ],
            0.0025,
            color("2f3441"),
            foot,
            8,
        )
        for sign in (1, -1):
            m.cord(
                [
                    (x + sign * 0.058, 0.036, 0.083),
                    (x + sign * 0.061, 0.045, 0.030),
                    (x + sign * 0.056, 0.063, -0.034),
                    (x + sign * 0.042, 0.085, -0.070),
                ],
                0.0037,
                color("696366"),
                foot,
                7,
            )


def panel_uv(
    surface: Surface, start: int, square: int, out: dict[int, tuple[float, float]]
) -> None:
    # Two mirrored panels meet on the side seams. The weave runs down the length
    # of the garment while painted elbow and pleat gathers keep their orientation.
    for i in range(start, len(surface.uvs)):
        u, v = surface.uvs[i]
        x = 1.0 - abs(1.0 - ((u + 0.25) % 1.0) * 2.0)
        out[i] = (
            (square % 2) * 0.5 + 0.022 + 0.458 * x,
            (square // 2) * 0.5 + 0.022 + 0.458 * (1.0 - v),
        )


def mitten(m: Surface, sign: int, wrist: str, skin: V, grip: bool, low: bool) -> None:
    """Single joined finger mass, raised knuckles and an opposed thumb."""
    # Metacarpals broaden below the slimmer wrist. The little-finger edge
    # recedes while the index side reaches farther around the sword or parcel.
    profile = [
        (0.280, 0.766, 0.068 if grip else 0.053, 0.004, 0.003),
        (0.284, 0.774, 0.072 if grip else 0.054, 0.021, 0.006),
        (0.287, 0.789, 0.073 if grip else 0.052, 0.030, 0.010),
        (0.287, 0.805, 0.064 if grip else 0.048, 0.034, 0.014),
        (0.285, 0.821, 0.050 if grip else 0.042, 0.036, 0.017),
        (0.285, 0.839, 0.038, 0.034, 0.021),
        (0.286, 0.855, 0.029, 0.026, 0.018),
        (0.286, 0.875, 0.027, 0.021, 0.015),
    ]
    n = 8 if low else 20
    rows = []
    for j, (x, y, z, w, d) in enumerate(profile):
        if low and j in (1, 5):
            continue
        curl = max(0.0, 1 - j / 4.0)
        row = []
        for i in range(n):
            a = tau * i / n
            sx = sin(a)
            cz = cos(a)
            row.append(
                (
                    sign * x + w * sx,
                    y + 0.010 * curl * (0.5 + sign * 0.5 * sx),
                    z + d * cz,
                )
            )
        rows.append(row)
    start = len(m.indices)
    m.shape(rows, skin, wrist)
    # The valley between the thumb and the index finger stays open from both
    # sides. The thumb base sinks into the palm without a floating joint.
    sweep(
        m,
        [
            (sign * 0.262, 0.850, 0.037),
            (sign * 0.250, 0.839, 0.045),
            (sign * 0.235, 0.825, 0.054),
            (sign * 0.231, 0.810, 0.062),
            (sign * (0.244 if grip else 0.234), 0.797, 0.075 if grip else 0.067),
        ],
        [0.012, 0.014, 0.011, 0.010, 0.0028],
        [0.012, 0.014, 0.012, 0.009, 0.0028],
        skin,
        wrist,
        n=6 if low else 12,
        segments=1 if low else 3,
    )
    smooth_section(m, start)


def cuff(m: Surface, s: int, elbow: str, tint: V, low: bool) -> None:
    # Cross-section runs around the exposed underside and back up the outside,
    # giving the turned hem a rolled edge, hollow opening and a gentle flare.
    rings = [
        (0.286, 0.997, 0.019, 0.055, 0.045),
        (0.286, 0.979, 0.021, 0.058, 0.049),
        (0.286, 0.972, 0.022, 0.066, 0.056),
        (0.286, 0.971, 0.022, 0.077, 0.064),
        (0.286, 0.976, 0.021, 0.083, 0.070),
        (0.285, 0.984, 0.020, 0.085, 0.072),
        (0.284, 1.024, 0.011, 0.086, 0.071),
        (0.279, 1.065, 0.004, 0.083, 0.072),
        (0.279, 1.065, 0.004, 0.070, 0.058),
    ]
    n = 10 if low else 24
    if low:
        rings = [rings[i] for i in (0, 1, 3, 5, 7, 8)]
    start = len(m.indices)
    rows = [
        [(s * x + w * sin(i * tau / n), y, z + d * cos(i * tau / n)) for i in range(n)]
        for x, y, z, w, d in rings
    ]
    m.shape(rows, tint, elbow, caps=False)
    smooth_section(m, start)


def garments(c: Person, m: Model, low: bool) -> None:
    g = m.cloth
    coat, pants, accent = map(color, (c.jacket, c.pants, c.accent))
    n = 12 if low else 40 if c.length else 32
    female = c.face in (2, 4)
    # Curved haori and overlapping hem. Waist widths leave room for the moving thighs.
    rings = [
        (0.811, 0.225, 0.159),
        (0.837, 0.225, 0.157),
        (0.93, 0.193, 0.130),
        (1.055, 0.171, 0.109),
        (1.16, 0.178, 0.114),
        (1.26, 0.197, 0.132),
        (1.355, 0.223, 0.133),
        (1.408, 0.211, 0.115),
        (1.441, 0.158, 0.089),
        (1.45, 0.084, 0.067),
    ]
    if female:
        rings = [
            (
                y,
                w * (0.93 if 1.0 < y < 1.2 else 0.97),
                d * (1.045 if 1.23 < y < 1.39 else 1.0),
            )
            for y, w, d in rings
        ]
    binds: list[Bind] = [
        "Hips",
        "Hips",
        "Hips",
        (("Hips", 0.32), ("Spine", 0.68)),
        "Spine",
        (("Spine", 0.40), ("Chest", 0.60)),
        "Chest",
        "Chest",
        "Chest",
        "Chest",
    ]
    panels: dict[int, tuple[float, float]] = {}
    first = len(g.uvs)
    loft(
        g,
        [(0, y, 0, w, d) for y, w, d in rings],
        coat,
        "Chest",
        n=n,
        binds=binds,
        segments=1 if low else 3,
    )
    for i in range(first, len(g.uvs)):
        x, y, _ = g.positions[i]
        if y < 0.926 and abs(x) > 0.03:
            side = "R" if x > 0 else "L"
            influence = min(0.64, (0.926 - y) * 5.5) * min(1.0, abs(x) / 0.1)
            g.weights[i] = (("Hips", 1.0 - influence), (f"Hip.{side}", influence))

    panel_uv(g, first, 0, panels)
    # V placket is a continuous woven pair with pale interior and a fastening at the belt.
    for sign in (1, -1):
        path = [
            (sign * 0.061, 1.452, 0.044),
            (sign * 0.088, 1.409, 0.097),
            (sign * 0.073, 1.357, 0.130),
            (sign * 0.035, 1.280, 0.139),
            (-sign * 0.024, 1.209, 0.127),
            (-sign * 0.087, 1.121, 0.108),
            (-sign * 0.130, 1.043, 0.078),
        ]
        if sign < 0:
            path = path[:4]
        ribbon(
            g,
            path,
            [0.023, 0.023, 0.023, 0.022, 0.022, 0.018, 0.010][: len(path)],
            mix(coat, IVORY, 0.38) if sign < 0 else accent,
            "Chest",
        )
        if not low:
            g.cord(
                [(x + 0.010 * sign, y, z + 0.006) for x, y, z in path],
                0.0038,
                IVORY,
                "Chest",
                5,
            )
    waist(g, 1.005, 0.184, 0.126, 0.045, INK, "Hips")
    waist(g, 1.016, 0.187, 0.128, 0.015, accent, "Hips")
    for s, side in ((1, "R"), (-1, "L")):
        thigh, knee, wrist, arm, elbow = (
            f"{k}.{side}" for k in ("Hip", "Knee", "Hand", "Shoulder", "Elbow")
        )
        # Pleats open over the knee and settle into tied leggings.
        section = len(g.indices)
        first = len(g.uvs)
        loft(
            g,
            [
                (s * 0.149, 0.127, -0.006, 0.045, 0.045),
                (s * 0.147, 0.191, -0.003, 0.053, 0.055),
                (s * 0.14, 0.337, 0.008, 0.061, 0.068),
                (s * 0.133, 0.438, 0.018, 0.066, 0.074),
                (s * 0.13, 0.471, 0.018, 0.088, 0.092),
                (s * 0.127, 0.507, 0.017, 0.103, 0.101),
                (s * 0.114, 0.65, 0.008, 0.112, 0.116),
                (s * 0.104, 0.800, 0, 0.102, 0.107),
                (s * 0.097, 0.917, 0, 0.089, 0.100),
            ],
            pants,
            thigh,
            n=n,
            pleats=0.034,
            support=None if low else (3, 0.001, 0.0015),
            segments=1 if low else 3,
            binds=[
                knee,
                knee,
                knee,
                knee,
                ((knee, 0.53), (thigh, 0.47)),
                ((knee, 0.24), (thigh, 0.76)),
                thigh,
                thigh,
                thigh,
            ],
        )
        smooth_section(g, section)
        panel_uv(g, first, 2, panels)
        for j in range(2 if low else 3):
            yy = 0.167 + j * 0.064
            g.loft(
                [
                    (s * 0.146, yy, -0.003, 0.051 + j * 0.003, 0.054 + j * 0.004),
                    (
                        s * 0.146,
                        yy + 0.013,
                        -0.003,
                        0.052 + j * 0.003,
                        0.056 + j * 0.004,
                    ),
                ],
                mix(pants, IVORY, 0.40),
                knee,
                n=12,
            )
        shoe(g, s, side, low)
        shoulder_tie: Bind = (("Chest", 0.60), (arm, 0.40))
        sleeve_rings = [
            (s * 0.285, 0.991, 0.019, 0.070, 0.060),
            (s * 0.284, 1.025, 0.011, 0.078, 0.062),
            (s * 0.279, 1.071, 0.003, 0.075, 0.065),
            (s * 0.273, 1.110, -0.008, 0.073, 0.067),
            (s * 0.268, 1.157, -0.009, 0.077, 0.070),
            (s * 0.253, 1.231, -0.006, 0.077, 0.076),
            (s * 0.235, 1.311, -0.002, 0.082, 0.081),
            (s * 0.215, 1.367, 0, 0.081, 0.083),
            (s * 0.207, 1.391, 0, 0.075, 0.075),
            (s * 0.195, 1.411, 0, 0.061, 0.065),
            (s * 0.187, 1.426, 0, 0.043, 0.047),
            (s * 0.182, 1.432, 0, 0.016, 0.020),
        ]
        sleeve_binds: list[Bind] = [
            elbow,
            elbow,
            elbow,
            ((arm, 0.48), (elbow, 0.52)),
            ((arm, 0.84), (elbow, 0.16)),
            arm,
            arm,
            arm,
            arm,
            (("Chest", 0.26), (arm, 0.74)),
            shoulder_tie,
            "Chest",
        ]
        first = len(g.uvs)
        section = len(g.indices)
        loft(
            g,
            sleeve_rings,
            coat,
            arm,
            n=n,
            binds=sleeve_binds,
            support=(8, 0.0015, 0.001),
            segments=1 if low else 3,
        )
        smooth_section(g, section)
        panel_uv(g, first, 1, panels)
        cuff(g, s, elbow, mix(coat, IVORY, 0.37), low)
        section = len(g.indices)
        g.sweep(
            [
                (s * 0.284, 1.001, 0.014),
                (s * 0.285, 0.956, 0.019),
                (s * 0.286, 0.901, 0.024),
                (s * 0.286, 0.867, 0.027),
            ],
            [0.046, 0.045, 0.040, 0.033],
            [0.046, 0.041, 0.035, 0.030],
            mix(pants, IVORY, 0.32),
            elbow,
            n=n,
        )
        smooth_section(g, section)
        if not low:
            for j in range(3):
                y = 0.91 + j * 0.027
                g.cord(
                    [
                        (s * 0.26, y + 0.008, 0.044),
                        (s * 0.285, y, 0.064),
                        (s * 0.314, y - 0.007, 0.039),
                    ],
                    0.0036,
                    IVORY,
                    elbow,
                    5,
                )
        mitten(m.skin, s, wrist, SKINS[c.face], s == 1 and c.length > 0, low)
        if c.length or c.gear in ("ribbons", "satchel"):
            ribbon(
                g,
                [
                    (s * 0.136, 0.995, -0.071),
                    (s * 0.166, 0.944, -0.073),
                    (s * 0.167, 0.852, -0.088),
                    (s * 0.189, 0.768, -0.099),
                ],
                [0.024, 0.032, 0.028, 0.013],
                accent,
                f"Sash.{side}",
            )
    m.skin.loft(
        [
            (0, 1.411, 0, 0.071, 0.066),
            (0, 1.446, 0, 0.057, 0.051),
            (0, 1.50, 0.002, 0.048, 0.049),
            (0, 1.565, 0.005, 0.054, 0.050),
        ],
        SKINS[c.face],
        "Neck",
        n=n,
    )
    if c.name == "ren":
        # Project the crane painting onto the back curvature of his haori. Exact
        # panel contour follows all y-wise torso stations to keep it visible in motion.
        rows = []
        band = rings[3:9]
        total = 14
        for y, w, d in band:
            rows.append(
                [
                    (
                        w * 0.88 * (1 - 2 * i / total),
                        y,
                        -d * sqrt(1 - (0.88 * (1 - 2 * i / total)) ** 2) - 0.0035,
                    )
                    for i in range(total + 1)
                ]
            )
        m.motif.shape(
            rows,
            WHITE,
            "Chest",
            wrap=False,
            caps=False,
            binds=binds[3:9],
            uv_fn=lambda j, i, p: (
                i / total,
                1 - (p[1] - band[0][0]) / (band[-1][0] - band[0][0]),
            ),
        )
        # Ochre silk scarf, knotted at one collarbone with the longer end flying over the left shoulder.
        g.loft(
            [
                (0, 1.407, 0, 0.106, 0.091),
                (0, 1.429, 0, 0.100, 0.085),
                (0, 1.456, 0, 0.085, 0.071),
                (0, 1.468, 0, 0.065, 0.060),
            ],
            accent,
            "Chest",
            n=26,
        )
        g.ball(
            (-0.090, 1.421, -0.039),
            (0.040, 0.037, 0.033),
            accent,
            "Chest",
            n=14,
            stacks=6,
        )
        ribbon(
            g,
            [
                (-0.094, 1.424, -0.048),
                (-0.163, 1.408, -0.095),
                (-0.197, 1.359, -0.108),
                (-0.21, 1.303, -0.101),
                (-0.222, 1.255, -0.107),
            ],
            [0.018, 0.033, 0.032, 0.027, 0.004],
            accent,
            "Mantle.L",
        )

    # Small accessories sample the unpigmented texel of the clothing atlas.
    g.uvs = [panels.get(i, (0.010, 0.010)) for i in range(len(g.uvs))]
    m.panel_end = len(g.uvs)
