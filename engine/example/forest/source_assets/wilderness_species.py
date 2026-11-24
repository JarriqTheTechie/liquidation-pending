"""Douglas-fir, western hemlock and red alder forms from the Alderwatch reserve."""

from dataclasses import replace
from math import cos, pi, sin, tau
from random import Random

from engine.geometry import MeshData, Position

from .hero_tree import _wood_center, tree_parts
from .wilderness_mesh import ORIGIN, UP, direction, point, shade, spray, tube, uv
from .woodland_fir import fir_pads

TALL = (
    "douglas_fir",
    "broken_fir",
    "young_fir",
    "western_hemlock",
    "young_hemlock",
    "red_alder",
    "coppice_alder",
    "snag",
)


def _fir_master() -> tuple[MeshData, MeshData]:
    parts = tree_parts(0, crown=False)
    surface, leaves = MeshData([], []), MeshData([], [])
    for kind, mesh in parts.items():
        dst = leaves if kind == "needles" else surface
        tile = {"needles": "fir_spray", "bark": "fir_bark", "heartwood": "endgrain"}[
            kind
        ]
        offset = len(dst.vertices)
        for v in mesh.vertices:
            u, t = uv(tile, v.u, v.v)
            dst.vertices.append(replace(v, u=u, v=t))
        dst.indices.extend(i + offset for i in mesh.indices)
    fir_pads(
        surface,
        leaves,
        25.5,
        0.57,
        lambda f: _wood_center(25.5 * f),
        young=False,
        lod=0,
    )
    return surface, leaves


def _roots(
    wood: MeshData, base: Position, radius: float, tile: str, rng: Random, lod: int
) -> None:
    for i in range(6 if lod == 0 else 4):
        d = direction(i * 2.39 + rng.uniform(-0.27, 0.27))
        reach = radius * rng.uniform(2.1, 4.0)
        tube(
            wood,
            [
                (
                    base + d.scaled(0.25 * radius) + UP.scaled(radius * 0.94),
                    radius * 0.51,
                ),
                (
                    base + d.scaled(0.45 * reach) + UP.scaled(radius * 0.16),
                    radius * 0.36,
                ),
                (base + d.scaled(reach) - UP.scaled(radius * 0.12), radius * 0.035),
            ],
            tile,
            7 if not lod else 4,
            tint=shade(0.86),
            flute=0.18,
        )


def _conifer(name: str, lod: int) -> tuple[MeshData, MeshData]:
    wood, leaves = MeshData([], []), MeshData([], [])
    hemlock = name in ("western_hemlock", "young_hemlock")
    broken = name == "broken_fir"
    young = name in ("young_hemlock", "young_fir", "fir_seedling")
    height = {
        "douglas_fir": 25.5,
        "broken_fir": 17.2,
        "young_fir": 8.3,
        "western_hemlock": 21.4,
        "young_hemlock": 6.2,
        "fir_seedling": 1.17,
    }[name]
    radius = height * (0.025 if hemlock else 0.028) * (0.76 if young else 1.0)
    if name == "douglas_fir":
        radius = 0.55
    tile = "hemlock_bark" if hemlock else "fir_bark"
    spray_tile = "hemlock_spray" if hemlock else "fir_spray"
    bough_tile = "hemlock_bough" if hemlock else "fir_bough"
    seed = (
        731
        + (
            "douglas_fir",
            "broken_fir",
            "young_fir",
            "western_hemlock",
            "young_hemlock",
            "fir_seedling",
        ).index(name)
        * 13
    )
    lean = direction(seed * 0.31)

    def axis(f: float) -> Position:
        bend = height * (0.026 * sin(pi * f) + (0.052 if hemlock else 0.017) * f * f)
        return lean.scaled(bend) + point(
            0.13 * radius * sin(2.2 * pi * f),
            height * f,
            0.14 * radius * sin(3.5 * pi * f),
        )

    ring_f = (
        [-0.015, 0, 0.027, 0.11, 0.27, 0.5, 0.72, 0.89, 1]
        if lod == 0
        else [-0.012, 0, 0.10, 0.42, 0.73, 1]
    )
    stem = [
        (
            axis(t),
            radius
            * (max(0.0, 1 - t) ** 0.82 + (0.26 if broken else 0.012))
            * (1 + 0.55 * max(0.0, 1 - abs(t) / 0.06)),
        )
        for t in ring_f
    ]
    tube(
        wood,
        stem,
        tile,
        (15, 8, 5)[lod],
        cap="endgrain",
        grain_m=(1.4, 4.5, 30)[lod],
        flute=0.09,
        phase=seed,
    )
    if lod < 2:
        _roots(wood, ORIGIN, radius, tile, Random(seed), lod)
    if name in ("douglas_fir", "young_fir"):
        fir_pads(wood, leaves, height, radius, axis, young=young, lod=lod)
        return wood, leaves
    if broken:
        for i in range((11, 5, 3)[lod]):
            d = direction(i * 2.4)
            p = axis(1) + d.scaled(radius * 0.21)
            tube(
                wood,
                [
                    (p, radius * 0.12),
                    (
                        p
                        + d.scaled(0.12)
                        + UP.scaled(radius * (0.30 + 0.45 * (1 + sin(i * 3.1)))),
                        radius * 0.008,
                    ),
                ],
                "silverwood",
                4,
                cap="endgrain",
            )
        for j in range(3):
            d = direction(0.28 + j * 2.48)
            p = axis(0.81 + 0.062 * j)
            tube(
                wood,
                [
                    (p, 0.112 - j * 0.018),
                    (p + d.scaled(1.42 - 0.23 * j) + UP.scaled(0.28), 0.046),
                    (p + d.scaled(2.06 - 0.29 * j) + UP.scaled(0.95), 0.017),
                ],
                "silverwood",
                (6, 4, 3)[lod],
                cap="endgrain",
            )
    lower = 0.10 if young else 0.25 if hemlock else 0.30
    layers = (20, 14, 6)[lod] if not young else (17, 12, 5)[lod]
    count = (7, 5, 4)[lod]
    for j in range(layers):
        f = lower + (1 - lower) * (j + 0.4) / layers
        br = Random(seed * 31 + int(f * 100) * 17)
        spread = (
            height
            * (0.225 if not hemlock else 0.245)
            * (1 - (f - lower) / (1 - lower)) ** (0.67 if hemlock else 0.68)
        )
        if broken:
            spread = max(spread, 0.04 * height) * (1 + 0.23 * sin(j * 0.83))
        for k in range(count):
            a = j * 2.3999 + tau * (k + br.uniform(-0.17, 0.17)) / count
            if broken and (f > 0.79 or (f > 0.57 and cos(a - 0.6) > 0.1)):
                continue
            d, cross = direction(a), direction(a + pi / 2)
            base = axis(f) + UP.scaled(height * br.uniform(-0.016, 0.016))
            length = spread * br.uniform(0.77, 1.16) * (1 + 0.13 * cos(a - 0.82))
            droop = length * (0.28 if hemlock else 0.15)
            mid = base + d.scaled(length * 0.49) - UP.scaled(droop)
            end = (
                base
                + d.scaled(length)
                + UP.scaled(length * (0.085 if not hemlock else -0.18))
            )
            tint = shade(br.uniform(0.74, 0.99), 1.015 if hemlock else 1.0)
            if lod == 0 or (lod == 1 and j % 3 == 0 and k % 2 == 0):
                tube(
                    wood,
                    [
                        (base, radius * (0.22 - 0.11 * f)),
                        (mid, radius * 0.080),
                        (end, radius * 0.012),
                    ],
                    tile,
                    5 if lod == 0 else 3,
                    tint=shade(0.80),
                    grain_m=4,
                )
            # Drooping branchlets along both sides, with lifted fir tips and pendulous hemlock tips.
            if lod == 0:
                for m in range(3):
                    t = 0.18 + m * 0.23
                    start = base + (mid - base).scaled(t * 1.4)
                    for side in (-1, 1):
                        span = d.scaled(length * (0.38 - 0.07 * m)) + cross.scaled(
                            side * length * (0.32 - 0.047 * m)
                        )
                        span += UP.scaled(
                            length * (-0.32 if hemlock else -0.13) * (1 - 0.14 * m)
                        )
                        spray(
                            leaves,
                            start,
                            span,
                            length * (0.154 - 0.018 * m),
                            spray_tile,
                            tint,
                            bend=0.038 * length,
                            roll=side * (0.22 + 0.19 * br.random()),
                            segments=2,
                        )
            # A drooping skirt under each principal limb gives the crown volume
            # when the viewer is level with the branch or looking up from below.
            for wing in (-1, 1) if lod < 2 else (1,):
                start = base + d.scaled(0.16 * length) + UP.scaled(length * 0.05)
                reach = d.scaled(length * 0.81) + cross.scaled(wing * length * 0.18)
                reach -= UP.scaled(length * (0.49 if hemlock else 0.26))
                spray(
                    leaves,
                    start,
                    reach,
                    length * (0.34 if hemlock else 0.32),
                    bough_tile,
                    tint,
                    bend=0.05 * length,
                    roll=wing * (0.80 if hemlock else 0.64),
                    segments=2 if not lod else 1,
                    folded=not lod,
                )
            spray(
                leaves,
                mid if lod == 0 else base,
                end - (mid if lod == 0 else base),
                length * (0.27 if lod == 0 else 0.48 if lod == 1 else 0.55),
                bough_tile,
                tint,
                bend=-droop * (0.22 if lod == 0 else 0.7),
                roll=br.uniform(-0.44, 0.44),
                segments=2 if lod == 0 else 1,
                folded=lod < 2,
            )
    if hemlock:
        p = axis(1)
        tip = lean.scaled(height * 0.064) + UP.scaled(-height * 0.032)
        spray(
            leaves,
            p - UP.scaled(height * 0.085),
            tip + UP.scaled(height * 0.085),
            height * 0.022,
            spray_tile,
            shade(0.94),
            bend=height * 0.044,
            segments=3,
        )
    return wood, leaves


def _alder_stem(
    wood: MeshData, leaves: MeshData, stem: int, coppice: bool, lod: int
) -> None:
    rng = Random(1301 + 269 * stem)
    a = 0.87 + stem * 2.39 + rng.uniform(-0.22, 0.22)
    lean, sideways = direction(a), direction(a + pi / 2)
    h = (11.1 if coppice else 17.1) * (1 - 0.078 * stem)
    radius = 0.205 if coppice else 0.41
    offset = lean.scaled(0.24 if coppice else 0.055)

    def trunk(f: float) -> Position:
        return (
            offset
            + UP.scaled(h * f)
            + lean.scaled(h * (0.34 if coppice else 0.086) * f**1.14)
            + sideways.scaled(h * 0.032 * (sin(f * 5.7 + 0.1) - sin(0.1)))
        )

    path = [
        (
            trunk(f),
            radius
            * (0.025 + max(0, 1 - f / 0.91) ** 0.68)
            * (1.23 if f < 0.03 else 1.0),
        )
        for f in (0, 0.02, 0.14, 0.29, 0.51, 0.7, 0.91)
    ]
    tube(
        wood,
        path,
        "alder_bark",
        (13, 7, 4)[lod],
        cap="endgrain",
        grain_m=(1.65, 5, 22)[lod],
    )
    if lod < 2:
        _roots(wood, offset, radius, "alder_bark", rng, lod)

    # A lower branch often reaches into the light horizontally. Higher
    # scaffolds rise first, then fan out, each carrying its own crooked forks.
    count = 7 if coppice else 12
    for j in range(count):
        r = Random(10782 + 397 * stem + 73 * j)
        rank = (j + 0.25) / count
        f = 0.27 + 0.59 * rank + r.uniform(-0.025, 0.025)
        theta = a + 2.399 * j + r.uniform(-0.34, 0.34)
        d, side = direction(theta), direction(theta + pi * 0.5)
        crown_shape = 0.41 + 0.59 * sin(pi * (0.18 + 0.76 * rank)) ** 0.7
        reach = h * (0.24 if coppice else 0.30) * crown_shape * r.uniform(0.82, 1.04)
        rise = h * r.uniform(0.09, 0.17) * (1 - 0.55 * rank)
        drift = r.uniform(-0.27, 0.27)
        p = trunk(f)
        elbow = p + d.scaled(reach * 0.38) + UP.scaled(rise * 0.70)
        elbow += side.scaled(-drift * reach * 0.24)
        tip = p + d.scaled(reach) + side.scaled(reach * drift) + UP.scaled(rise)
        tube(
            wood,
            [
                (p, radius * (0.59 - 0.33 * rank)),
                (elbow, radius * (0.26 - 0.14 * rank)),
                (tip, radius * 0.047),
            ],
            "alder_bark",
            (6, 3, 3)[lod],
            grain_m=5,
        )

        # Forks splay across each scaffold. The inner and outer clusters
        # overlap in projection, while their tips turn in different directions.
        forks = 5 if not lod else 4
        for k in range(forks):
            t = (k + r.uniform(0.06, 0.58)) / forks
            start = p + (elbow - p).scaled(0.76 + t * 0.24)
            start += (tip - elbow).scaled(t)
            wing = 1 if k % 2 == 0 else -1
            angle = theta + wing * r.uniform(0.43, 1.63)
            lateral = direction(angle)
            reach_fork = reach * r.uniform(0.48, 0.87) * (1.0 - t * 0.20)
            lift = reach_fork * r.uniform(-0.17, 0.53)
            q = start + lateral.scaled(0.49 * reach_fork) + UP.scaled(lift * 0.7)
            end = start + lateral.scaled(reach_fork) + UP.scaled(lift)
            end += direction(angle + pi * 0.5).scaled(
                reach_fork * r.uniform(-0.24, 0.24)
            )
            if not lod:
                tube(
                    wood,
                    [
                        (start, radius * (0.13 - 0.055 * t)),
                        (q, radius * 0.052),
                        (end, radius * 0.009),
                    ],
                    "alder_bark",
                    3,
                    grain_m=8,
                )
            # Lower faces drape below the limbs and upper fans arch into
            # side light. Vary size, pitch and azimuth locally, as a broadleaf
            # crown has gaps between clusters instead of a regular set of whorls.
            fans = 3 if not lod else 2
            for i in range(fans):
                length = reach_fork * r.uniform(0.72, 1.24)
                along = (i + r.uniform(0.00, 0.35)) / fans
                base = start + (end - start).scaled(along * 0.77)
                v = direction(angle + (i - 0.65) * wing * r.uniform(0.56, 1.36))
                lift_fan = r.uniform(-0.65, -0.14) if i == 0 else r.uniform(-0.03, 0.51)
                span = v.scaled(length) + UP.scaled(lift_fan * length)
                tint = shade(r.uniform(0.76, 0.88) if i == 0 else r.uniform(0.84, 0.98))
                spray(
                    leaves,
                    base,
                    span,
                    length * r.uniform(0.44, 0.68),
                    "alder_bough",
                    tint,
                    roll=wing * (1 if i % 2 else -1) * r.uniform(0.48, 1.08),
                    bend=length * r.uniform(0.08, 0.26),
                    segments=2 if not lod else 1,
                    folded=(not lod and i != 0),
                )
            if not lod:
                # Smaller twig sprays break up the outline and expose actual leaves
                # on the outermost twigs when the crown is seen from below.
                span = (end - q).scaled(0.79) - UP.scaled(0.17 * reach_fork)
                spray(
                    leaves,
                    q,
                    span,
                    reach_fork * 0.21,
                    "alder_leaves",
                    shade(0.92),
                    roll=r.uniform(-1.1, 1.1),
                    segments=2,
                    folded=False,
                )

    # A few light, overlapping terminals finish the leading shoot; even in
    # the stand model the main stem ends among leaves.
    for i in range(4):
        v = direction(a + i * 2.40 + 0.27)
        length = h * (0.10 if coppice else 0.14) * (1.0 - 0.09 * i)
        span = v.scaled(length) + UP.scaled(length * (0.5 - 0.1 * i))
        spray(
            leaves,
            trunk(0.86 + i * 0.012),
            span,
            length * 0.51,
            "alder_bough",
            shade(0.94),
            bend=length * 0.13,
            roll=(-1 if i % 2 else 1) * 0.71,
            segments=2 if not lod else 1,
            folded=False,
        )


def _alder(name: str, lod: int) -> tuple[MeshData, MeshData]:
    """A spreading broadleaf crown on crooked, repeatedly forked scaffolds."""
    wood, leaves = MeshData([], []), MeshData([], [])
    coppice = name == "coppice_alder"
    for stem in range(3 if coppice else 1):
        _alder_stem(wood, leaves, stem, coppice, lod)
    return wood, leaves


def snag(lod: int) -> tuple[MeshData, MeshData]:
    wood = MeshData([], [])
    spine = [
        (point(0, -0.18, 0), 0.87),
        (point(0, 0.36, 0.04), 0.87),
        (point(-0.08, 2.2, 0.14), 0.67),
        (point(0.11, 5.1, 0.21), 0.54),
        (point(0.28, 8.0, 0.06), 0.44),
        (point(0.36, 11.4, -0.18), 0.30),
    ]
    tube(
        wood,
        spine,
        "silverwood",
        (18, 9, 6)[lod],
        flute=0.13,
        grain_m=(1.8, 4, 14)[lod],
        cap="endgrain",
    )
    if lod < 2:
        _roots(wood, ORIGIN, 0.70, "fir_bark", Random(847), lod)
    rng = Random(4792)
    for i in range((16, 8, 4)[lod]):
        f = rng.uniform(0.20, 0.95)
        base = point(0.3 * f, 11.4 * f, 0.10)
        d = direction(rng.uniform(0, tau))
        length = rng.uniform(0.55, 2.65) * (1 - 0.4 * f)
        tube(
            wood,
            [
                (base, 0.18 * (1 - 0.6 * f)),
                (base + d.scaled(length * 0.61) + UP.scaled(0.36), 0.085),
                (base + d.scaled(length) + UP.scaled(0.64), 0.022),
            ],
            "silverwood",
            5,
            cap="endgrain",
        )
    for i in range((10, 6, 3)[lod]):
        d = direction(i * 2.39)
        base = spine[-1][0] + d.scaled(0.21)
        tube(
            wood,
            [
                (base, 0.11),
                (base + d.scaled(0.11) + UP.scaled(0.26 + 1.03 * rng.random()), 0.007),
            ],
            "silverwood",
            4,
            cap="endgrain",
        )
    return wood, MeshData([], [])


def canopy(name: str, lod: int) -> tuple[MeshData, MeshData]:
    if name == "fir_seedling":
        wood, leaves = MeshData([], []), MeshData([], [])
        wood_color = shade(0.78, 1.06)
        tube(
            wood,
            [
                (point(0, -0.03, 0), 0.018),
                (point(0.015, 0.39, 0.01), 0.011),
                (point(-0.055, 0.94, 0.006), 0.0045),
            ],
            "alder_bark",
            (7, 4, 3)[lod],
            tint=wood_color,
        )
        rng = Random(195)
        for j, (height, reach, count) in enumerate(
            (
                (0.16, 0.32, 5),
                (0.33, 0.26, 4),
                (0.55, 0.21, 4),
                (0.74, 0.15, 3),
                (0.85, 0.10, 2),
            )
        ):
            for i in range(count if lod < 2 else 2):
                a = i * tau / count + j * 2.39 + rng.uniform(-0.16, 0.16)
                p = point(-0.04 * height, height, 0.01)
                span = direction(a).scaled(reach * rng.uniform(0.81, 1.15)) + UP.scaled(
                    0.058 + 0.19 * reach
                )
                spray(
                    leaves,
                    p,
                    span,
                    reach * 0.22,
                    "fir_spray",
                    shade(0.85 + 0.09 * rng.random(), 1.02),
                    roll=rng.uniform(-0.58, 0.58),
                    segments=2 if not lod else 1,
                )
        spray(
            leaves,
            point(-0.055, 0.84, 0),
            point(0.019, 0.21, 0.02),
            0.038,
            "fir_spray",
            shade(0.95),
            roll=0.36,
            segments=2,
        )
        return wood, leaves
    if name == "douglas_fir" and lod == 0:
        return _fir_master()
    if name in ("red_alder", "coppice_alder"):
        return _alder(name, lod)
    if name == "snag":
        return snag(lod)
    return _conifer(name, lod)
