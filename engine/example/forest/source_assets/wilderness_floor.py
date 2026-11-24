"""Deadwood, glacial stone and damp forest-floor species in local metres."""

from dataclasses import replace
from itertools import pairwise
from math import cos, pi, sin, tau
from random import Random

from engine.geometry import WHITE, Color, MeshData, Position

from .fern import fern_mesh
from .wilderness_mesh import (
    ORIGIN,
    UP,
    direction,
    point,
    ribbon,
    shade,
    spray,
    tube,
    unit,
    uv,
    vertex,
)
from .wilderness_species import canopy

DEADWOOD = ("windfall", "nurse_log", "splintered_stump", "root_plate")
ROCKS = ("moss_boulder", "granite_slab", "cobbles", "gravel_bar")
UNDERSTORY = (
    "sword_fern",
    "deer_fern",
    "salal",
    "huckleberry",
    "fir_seedling",
    "sedge",
    "rush",
    "reed_clump",
)


def _rock_faces(
    mesh: MeshData,
    rows: list[list[Position]],
    top: Position,
    material: str,
    phase: float,
    rng: Random,
) -> None:
    # Fit a metre-scaled box around the full stone. A pebble samples part of
    # the image, keeping the lichen grain comparable across a shingle bank.
    points = [top, *(p for row in rows for p in row)]
    xs, ys, zs = [p.x for p in points], [p.y for p in points], [p.z for p in points]
    scale = 0.96 / max(0.79, max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))

    def offset(values: list[float], signed_scale: float, center: float) -> float:
        low, high = sorted((min(values) * signed_scale, max(values) * signed_scale))
        # Translate the entire chart into its atlas cell to preserve the UV
        # Jacobian at the edges. Clamping individual corners flattens triangles.
        return max(0.02 - low, min(0.98 - high, center - 0.5 * (low + high)))

    moss = material == "moss_granite"
    x_u = offset(xs, scale, 0.50 + 0.22 * sin(phase))
    z_u = offset(zs, scale, 0.50 + 0.22 * cos(phase))
    z_v = offset(zs, scale, 0.50 + 0.19 * sin(phase))
    y_v = offset(ys, -scale, 0.57 if moss else 0.50 + 0.19 * cos(phase))
    ids: dict[tuple[Position, int, int], int] = {}

    def triangle(
        a: Position, b: Position, c: Position, n: Position, tint: Color
    ) -> None:
        face = (b - a).cross(c - a)
        axes = abs(face.x), abs(face.y), abs(face.z)
        axis = axes.index(max(axes))
        radial_axis = 0
        if moss and axis == 1:
            # Sample moss near the crown and granite at the rim, following
            # the same green-to-bare transition as the vertical shoulders.
            dx = a.x + b.x + c.x - 3 * top.x
            dz = a.z + b.z + c.z - 3 * top.z
            if abs(dx) > abs(dz):
                radial_axis = 1 if dx >= 0 else -1
            else:
                radial_axis = 2 if dz >= 0 else -2
        for p in (a, b, c):
            key = p, axis, radial_axis
            if key not in ids:
                # Largest normal component gives a stretch ratio <= sqrt(3).
                # Adjacent faces on one plane use identical coordinates.
                u = (
                    p.z * scale + z_u
                    if axis == 0 or abs(radial_axis) == 1
                    else p.x * scale + x_u
                )
                if radial_axis:
                    radial = p.x - top.x if abs(radial_axis) == 1 else p.z - top.z
                    v = 0.13 + (scale if radial_axis > 0 else -scale) * radial
                else:
                    v = p.z * scale + z_v if axis == 1 else -p.y * scale + y_v
                ids[key] = len(mesh.vertices)
                mesh.vertices.append(vertex(p, n, material, u, v, tint))
            mesh.indices.append(ids[key])

    sides = len(rows[0])
    for lower, upper in pairwise(rows):
        for i in range(sides):
            j = (i + 1) % sides
            a, b, c, d = lower[i], upper[i], upper[j], lower[j]
            n = unit((b - a).cross(d - a))
            tint = shade(0.81 + 0.18 * rng.random(), 1.01)
            ids.clear()  # Hard facet normals and tints, shared diagonal when possible.
            triangle(a, b, c, n, tint)
            triangle(a, c, d, n, tint)
    ids.clear()
    for i in range(sides):
        triangle(top, rows[-1][(i + 1) % sides], rows[-1][i], UP, WHITE)


def _stone(
    mesh: MeshData,
    center: Position,
    size: Position,
    rng: Random,
    rings: int,
    sides: int,
    tile: str,
    moss: bool = False,
) -> None:
    """Irregular stratified stone with a broad buried footprint and a lichen shoulder."""
    phase = rng.random() * tau
    az = [
        tau * i / sides + rng.uniform(-0.22, 0.22) * tau / sides for i in range(sides)
    ]
    radii = [rng.uniform(0.82, 1.15) for _ in az]
    rows = []
    for j in range(rings + 1):
        f = j / rings
        radius = (0.78 + 0.27 * sin(min(1, f * 2) * pi * 0.55)) * (1 - 0.97 * f**3)
        row = []
        for i, a in enumerate(az):
            rr = radii[i] * radius * (1 + 0.036 * sin(4 * a + 2.3 * f + phase))
            row.append(
                center
                + point(
                    size.x * rr * cos(a),
                    size.y
                    * (
                        f
                        + (0.045 * sin(3 * a + phase) + 0.11 * cos(a + 0.45))
                        * f
                        * radius
                    ),
                    size.z * rr * sin(a),
                )
            )
        rows.append(row)
    top = center + UP.scaled(size.y)
    if tile in ("granite", "cobble"):
        _rock_faces(mesh, rows, top, "moss_granite" if moss else tile, phase, rng)
        return
    # Root plates and moss mounds use the existing soil cap and vertical skirt.
    for j in range(rings):
        for i in range(sides):
            k = (i + 1) % sides
            corners = (rows[j][i], rows[j + 1][i], rows[j + 1][k], rows[j][k])
            # Project gradients on each facet while keeping upper faces irregularly marked.
            n = unit((corners[1] - corners[0]).cross(corners[3] - corners[0]))
            shade1 = shade(0.81 + 0.18 * rng.random(), 1.01)
            base = len(mesh.vertices)
            for p in corners:
                local = p - center
                if n.y > 0.66:
                    s, t = (
                        local.x / (2.7 * size.x) + 0.5,
                        local.z / (2.7 * size.z) + 0.5,
                    )
                else:
                    s, t = (
                        (local.z / size.z if abs(n.x) > abs(n.z) else local.x / size.x)
                        * 0.37
                        + 0.5,
                        1 - local.y / (1.35 * size.y),
                    )
                mesh.vertices.append(vertex(p, n, tile, s, t, shade1))
            mesh.indices.extend((base, base + 1, base + 2, base, base + 2, base + 3))
    # Finish the crown with the irregular vertices from the last latitude.
    start = len(mesh.vertices)
    mesh.vertices.append(vertex(top, UP, tile, 0.5, 0.5))
    for p in rows[-1]:
        mesh.vertices.append(
            vertex(
                p,
                UP,
                tile,
                0.5 + (p.x - top.x) / (size.x * 2.7),
                0.5 + (p.z - top.z) / (size.z * 2.7),
            )
        )
    for i in range(sides):
        mesh.indices.extend((start, start + 1 + (i + 1) % sides, start + 1 + i))


def _rock_family(name: str, lod: int) -> MeshData:
    mesh = MeshData([], [])
    rng = Random(467 + ROCKS.index(name) * 17)
    if name in ("moss_boulder", "granite_slab"):
        boulder = name == "moss_boulder"
        _stone(
            mesh,
            point(0, -0.16, 0),
            point(1.38, 1.76, 1.14) if boulder else point(2.30, 0.68, 1.45),
            rng,
            (5, 3, 2)[lod],
            (16, 9, 6)[lod],
            "granite",
            boulder,
        )
        if boulder and not lod:
            _stone(
                mesh,
                point(0.97, -0.12, 0.57),
                point(0.55, 0.62, 0.48),
                rng,
                4,
                9,
                "granite",
                True,
            )
    else:
        broad = name == "gravel_bar"
        count = ((48, 19, 8) if broad else (13, 7, 4))[lod]
        for _ in range(count):
            angle = rng.random() * tau
            spread = rng.random() ** 0.5
            s = rng.uniform(0.09, 0.31) if broad else rng.uniform(0.15, 0.41)
            center = point(
                cos(angle) * spread * (2.2 if broad else 0.94),
                -s * 0.11,
                sin(angle) * spread * (1.13 if broad else 0.58),
            )
            _stone(
                mesh,
                center,
                point(s, rng.uniform(0.31, 0.69) * s, rng.uniform(0.63, 1.28) * s),
                rng,
                (4, 2, 1)[lod],
                (9, 6, 5)[lod],
                "cobble" if broad else "granite",
            )
    return mesh


def _deadwood(name: str, lod: int) -> MeshData:
    mesh = MeshData([], [])
    rng = Random(6021 + DEADWOOD.index(name) * 71)
    sides = (22, 11, 6)[lod]
    if name in ("windfall", "nurse_log"):
        nurse = name == "nurse_log"
        length = 5.5 if nurse else 3.7
        radius = 0.55 if nurse else 0.35

        def spine(t: float) -> Position:
            return point(
                0.06 * sin(pi * t),
                radius * (0.72 - 0.13 * t) + 0.045 * sin(t * pi),
                length * (t - 0.5),
            )

        path = [
            (spine(f), radius * (1 - 0.37 * f) * (1 + 0.032 * sin(f * 8)))
            for f in (0, 0.12, 0.38, 0.67, 0.86, 1)
        ]
        tube(
            mesh,
            path,
            "silverwood" if nurse else "fir_bark",
            sides,
            cap="endgrain",
            bottom=True,
            grain_m=1.20,
        )
        for i in range((8, 5, 3)[lod]):
            f = (i + 0.5) / (8, 5, 3)[lod]
            p = spine(f)
            a = rng.uniform(0.1, pi - 0.1)
            d = point(cos(a), sin(a), rng.uniform(-0.25, 0.1))
            length1 = radius * rng.uniform(1.5, 3.1)
            tube(
                mesh,
                [
                    (p + d.scaled(radius * 0.65), radius * 0.25),
                    (p + d.scaled(length1) + point(0, 0.10, 0.09), radius * 0.06),
                ],
                "silverwood" if i % 3 == 0 else "fir_bark",
                (9, 6, 4)[lod],
                cap="endgrain",
            )
        if nurse:
            for i in range((12, 7, 3)[lod]):
                p = spine((i + 0.5) / (12, 7, 3)[lod]) + point(
                    rng.uniform(-0.2, 0.2), radius * 0.67, 0
                )
                _stone(mesh, p, point(0.28, 0.14, 0.38), rng, 2, (8, 6, 4)[lod], "moss")
    elif name == "splintered_stump":
        path = [
            (point(0.04, -0.12, 0), 0.84),
            (ORIGIN + UP.scaled(0.19), 0.72),
            (point(-0.06, 0.81, 0), 0.56),
            (point(-0.05, 1.12, 0.04), 0.48),
        ]
        tube(mesh, path, "fir_bark", sides, cap="endgrain", flute=0.13)
        for i in range((17, 9, 4)[lod]):
            d = direction(i * 2.4)
            start = path[-1][0] + d.scaled(rng.uniform(0.09, 0.43))
            tube(
                mesh,
                [
                    (start, 0.052 + rng.random() * 0.059),
                    (
                        start + d.scaled(0.085) + UP.scaled(0.09 + 0.48 * rng.random()),
                        0.007,
                    ),
                ],
                "silverwood",
                (5, 4, 3)[lod],
                cap="endgrain",
            )
        for i in range((7, 5, 3)[lod]):
            d = direction(i * 0.90)
            tube(
                mesh,
                [
                    (UP.scaled(0.42), 0.24),
                    (d.scaled(0.69) + UP.scaled(0.16), 0.19),
                    (d.scaled(1.24) - UP.scaled(0.045), 0.045),
                ],
                "fir_bark",
                (8, 5, 3)[lod],
            )
    else:
        _stone(
            mesh,
            point(0, -0.16, -0.13),
            point(1.07, 1.68, 0.55),
            rng,
            (5, 3, 2)[lod],
            (15, 9, 6)[lod],
            "silt",
            True,
        )
        tube(
            mesh,
            [
                (point(0, 0.65, -0.18), 0.43),
                (point(0.05, 0.44, -1.0), 0.38),
                (point(0.16, 0.39, -2.9), 0.29),
            ],
            "fir_bark",
            sides,
            cap="endgrain",
        )
        for i in range((22, 12, 6)[lod]):
            a = rng.uniform(-0.42, pi + 0.42)
            reach = rng.uniform(0.68, 1.5)
            p = point(0.78 * cos(a), 0.63 + 0.66 * sin(a), 0.14 + rng.random() * 0.17)
            span = point(cos(a) * reach, sin(a) * reach, rng.uniform(0.25, 0.78))
            mid = p + span.scaled(0.63)
            tip = p + span - UP.scaled(0.31)
            tube(
                mesh,
                [(p, 0.12), (mid, 0.068), (tip, 0.014)],
                "silverwood",
                (6, 4, 3)[lod],
            )
            if not lod:
                tube(
                    mesh,
                    [
                        (mid, 0.038),
                        (
                            mid + point(0.23 * cos(a + 0.6), 0.26 * sin(a + 0.6), 0.23),
                            0.008,
                        ),
                    ],
                    "silverwood",
                    4,
                )
    return mesh


def _ferns(name: str, lod: int) -> MeshData:
    if name == "sword_fern" and lod == 0:
        original = fern_mesh()
        vertices = []
        for v in original.vertices:
            u, t = uv("sword_fern", v.u, v.v)
            vertices.append(replace(v, u=u, v=t))
        return MeshData(vertices, original.indices)
    mesh = MeshData([], [])
    dwarf = name == "deer_fern"
    rng = Random(757 if dwarf else 41)
    for i in range((13, 9, 5)[lod] if dwarf else (8, 6, 4)[lod]):
        a = i * 2.4 + rng.uniform(-0.12, 0.12)
        h = rng.uniform(0.19, 0.34) if dwarf else rng.uniform(0.35, 0.49)
        reach = rng.uniform(0.29, 0.48) if dwarf else rng.uniform(0.48, 0.66)
        spray(
            mesh,
            ORIGIN,
            direction(a).scaled(reach) + UP.scaled(h * 0.48),
            reach * (0.13 if dwarf else 0.21),
            "sword_fern",
            Color(0.74, 0.88, 0.79) if dwarf else shade(0.94),
            bend=h * 0.83,
            roll=rng.uniform(-0.22, 0.22),
            segments=(5, 3, 1)[lod],
        )
    if dwarf:
        for i in range((5, 3, 2)[lod]):
            a = i * 2.38 + 0.44
            spray(
                mesh,
                ORIGIN,
                direction(a).scaled(0.105) + UP.scaled(0.48 + 0.13 * rng.random()),
                0.032,
                "sword_fern",
                Color(0.73, 0.67, 0.48),
                segments=3 if not lod else 1,
            )
    return mesh


def _shrub(name: str, lod: int) -> tuple[MeshData, MeshData]:
    wood, leaves = MeshData([], []), MeshData([], [])
    rng = Random(122 if name == "salal" else 5432)
    salal = name == "salal"
    count = (14, 8, 4)[lod] if salal else (19, 9, 4)[lod]
    for j in range(count):
        a = j * 2.4 + rng.uniform(-0.24, 0.24)
        d = direction(a)
        side = direction(a + pi / 2)
        h = rng.uniform(0.40, 0.79) if salal else rng.uniform(0.52, 1.17)
        reach = rng.uniform(0.16, 0.72)
        p = d.scaled(rng.uniform(0.02, 0.22))
        mid = p + d.scaled(reach * 0.37) + UP.scaled(0.51 * h)
        top = p + d.scaled(reach) + UP.scaled(0.85 * h)
        if lod < 2:
            tube(
                wood,
                [(p, 0.018), (mid, 0.013), (top, 0.005)],
                "alder_bark",
                4,
                grain_m=2,
                tint=Color(0.87, 0.66, 0.52) if not salal else shade(0.76),
            )
        for k in range((4, 2, 1)[lod]):
            f = (k + 0.1) / (4, 2, 1)[lod]
            start = mid + (top - mid).scaled(f)
            span = (
                d.scaled(0.21 if salal else 0.25)
                + side.scaled((1 if k % 2 else -1) * (0.16 + 0.12 * rng.random()))
                + UP.scaled(0.24 + 0.17 * rng.random())
            )
            spray(
                leaves,
                start,
                span,
                span.length() * (0.38 if salal else 0.30),
                name,
                shade(rng.uniform(0.79, 1), 1.02),
                roll=rng.uniform(-0.85, 0.85),
                bend=0.08,
                segments=2 if not lod else 1,
            )
    return wood, leaves


def _blades(name: str, lod: int) -> MeshData:
    mesh = MeshData([], [])
    rng = Random(484 + ("sedge", "rush", "reed_clump").index(name) * 31)
    count = {"sedge": (49, 23, 10), "rush": (36, 17, 7), "reed_clump": (15, 9, 5)}[
        name
    ][lod]
    for i in range(count):
        a = rng.uniform(0, tau)
        d = direction(a)
        spread = rng.random() ** 0.5 * (0.33 if name == "reed_clump" else 0.17)
        p = d.scaled(spread)
        if name == "sedge":
            length = rng.uniform(0.28, 0.68)
            ribbon(
                mesh,
                p,
                d.scaled(length * 0.68) + UP.scaled(length * 0.32),
                0.015 + length * 0.017,
                length * 0.36,
                "fiber",
                shade(rng.uniform(0.76, 1)),
                (6, 3, 2)[lod],
            )
        else:
            height = (
                rng.uniform(0.55, 1.08) if name == "rush" else rng.uniform(1.0, 1.9)
            )
            tip = p + UP.scaled(height) + d.scaled(rng.uniform(0.045, 0.24))
            stem_radius = 0.014 if name == "rush" else 0.021
            tube(
                mesh,
                [(p, stem_radius), (tip, stem_radius * 0.28)],
                "fiber",
                5 if not lod else 3,
                cap="fiber",
                grain_m=3,
            )
            if name == "reed_clump":
                for k in range((4, 3, 1)[lod]):
                    along = 0.21 + k * 0.16
                    heading = direction(a + k * 2.47)
                    ribbon(
                        mesh,
                        p + (tip - p).scaled(along),
                        heading.scaled(0.36) + UP.scaled(0.12),
                        0.027,
                        0.15,
                        "fiber",
                        shade(0.91),
                        (4, 3, 2)[lod],
                    )
                for k in range((7, 4, 2)[lod]):
                    heading = direction(a + k * 2.4)
                    q = tip - UP.scaled(0.16 * k / 7)
                    ribbon(
                        mesh,
                        q,
                        UP.scaled(0.14) + heading.scaled(0.10),
                        0.014,
                        0.03,
                        "silverwood",
                        Color(0.91, 0.82, 0.64),
                        2,
                    )
            elif i % 3 == 0:
                tube(
                    mesh,
                    [
                        (tip - UP.scaled(0.08), 0.013),
                        (tip + d.scaled(0.016), 0.027),
                        (tip + UP.scaled(0.065), 0.007),
                    ],
                    "endgrain",
                    4,
                    cap="endgrain",
                )
    return mesh


def floor_asset(name: str, lod: int) -> tuple[MeshData, MeshData]:
    empty = MeshData([], [])
    if name in ROCKS:
        return _rock_family(name, lod), empty
    if name in DEADWOOD:
        return _deadwood(name, lod), empty
    if name in ("salal", "huckleberry"):
        return _shrub(name, lod)
    if name in ("sword_fern", "deer_fern"):
        return empty, _ferns(name, lod)
    if name == "fir_seedling":
        return canopy(name, lod)
    return _blades(name, lod), empty
