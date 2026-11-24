"""Geometry source for a mature coastal Douglas-fir. Coordinates and distances are metres."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from itertools import pairwise
from math import ceil, cos, exp, floor, pi, pow, sin, tau
from random import Random

from engine.geometry import WHITE, Color, MeshData, Position, Vertex

HEIGHT = 25.5
_TILE = 0.80
_UP = Position(y=1)
_RIGHT = Position(x=1)
_ROOT_ANGLES = (0.11, 1.03, 2.17, 3.02, 4.08, 5.31, 5.84)
type Parts = dict[str, MeshData]


def _unit(p: Position) -> Position:
    return p.scaled(1.0 / p.length())


def _horizontal(angle: float) -> Position:
    return Position(x=cos(angle), z=sin(angle))


def _tint(c: Color, k: float) -> Color:
    return Color(*(max(0.0, min(1.0, x * k)) for x in c))


def _vertex(
    p: Position, n: Position, color: Color, u: float = 0, v: float = 0
) -> Vertex:
    return Vertex(x=p.x, y=p.y, z=p.z, normal=n, color=color, u=u, v=v)


def _wood_center(y: float) -> Position:
    u = max(y, 0.0) / HEIGHT
    return Position(
        x=u * (0.32 + 0.45 * sin(5.4 * u)),
        y=y,
        z=u * (0.29 * sin(8.7 * u - 0.6) - 0.17),
    )


def _radius(y: float) -> float:
    u = max(y, 0.0) / HEIGHT
    return 0.018 + 0.54 * pow(1.0 - u, 0.77) + 0.18 * exp(-max(y, 0.0) * 1.7)


@dataclass(frozen=True, slots=True)
class Knot:
    center: Position
    radius: float


def _cross_section(angle: float, y: float, trunk: bool) -> float:
    grain = 0.038 * sin(3 * angle + y * 0.15) + 0.026 * sin(7 * angle - y * 0.08)
    if trunk:
        grain += 0.018 * cos(13 * angle + y * 0.17)
        if y < 2.6:
            for root in _ROOT_ANGLES:
                grain += 0.56 * exp(
                    -max(y, 0.0) * 1.65 - 18.0 * (1.0 - cos(angle - root))
                )
    return 1.0 + grain


def _with_seams(values: list[float]) -> list[float]:
    """Split the coordinate grid on texture boundaries for clamp-only native samplers."""
    return sorted(
        {round(v, 8) for v in (*values, *range(ceil(values[0]), ceil(values[-1])))}
    )


def _strips(values: list[float]) -> list[tuple[int, int, int]]:
    groups: list[tuple[int, int, int]] = []
    for j, (a, b) in enumerate(pairwise(values)):
        tile = floor((a + b) * 0.5)
        if groups and groups[-1][2] == tile:
            groups[-1] = groups[-1][0], j + 1, tile
        else:
            groups.append((j, j + 1, tile))
    return groups


def _tube(
    mesh: MeshData,
    path: list[Knot],
    sides: int,
    *,
    trunk: bool = False,
    broken: float = 0,
    phase: float = 0,
    tone: float = 1.0,
) -> tuple[list[Position], Position]:
    """Sweep a parallel-transported section and close the UV seam at each bark repeat."""
    yuv = [0.13 + (phase * 0.731) % 0.73]
    for a, b in pairwise(path):
        yuv.append(yuv[-1] + (b.center - a.center).length() / _TILE)
    around = tau * max(k.radius for k in path) / _TILE
    around = float(max(1, round(around))) if around > 0.72 else max(0.03, around)
    first_u = 0.0 if trunk else (0.17 + abs(phase) * 0.21) % 0.56
    cols = _with_seams([first_u + around * i / sides for i in range(sides + 1)])
    rows = _with_seams(yuv)
    knots: list[Knot] = []
    segment = 0
    for v in rows:
        while segment < len(path) - 2 and v > yuv[segment + 1]:
            segment += 1
        a, b = path[segment : segment + 2]
        f = min(1.0, max(0.0, (v - yuv[segment]) / (yuv[segment + 1] - yuv[segment])))
        knots.append(
            Knot(
                a.center + (b.center - a.center).scaled(f),
                a.radius + (b.radius - a.radius) * f,
            )
        )

    rings: list[list[tuple[Position, Position]]] = []
    axis = _unit(path[1].center - path[0].center)
    right = _RIGHT if abs(axis.x) < 0.80 else _UP
    for j, knot in enumerate(knots):
        before, after = knots[max(0, j - 1)], knots[min(len(knots) - 1, j + 1)]
        chord = after.center - before.center
        axis = _unit(chord)
        right = _unit(right - axis.scaled(axis.dot(right)))
        front = right.cross(axis)
        ring = []
        for u in cols:
            angle = tau * (u - first_u) / around
            radial = right.scaled(cos(angle)) + front.scaled(sin(angle))
            circum = front.scaled(cos(angle)) - right.scaled(sin(angle))
            r = knot.radius * _cross_section(angle + phase, knot.center.y, trunk)
            dr_da = (
                knot.radius
                * (
                    _cross_section(angle + phase + 0.01, knot.center.y, trunk)
                    - _cross_section(angle + phase - 0.01, knot.center.y, trunk)
                )
                / 0.02
            )
            dr_ds = (
                after.radius * _cross_section(angle + phase, after.center.y, trunk)
                - before.radius * _cross_section(angle + phase, before.center.y, trunk)
            ) / chord.length()
            point = knot.center + radial.scaled(r)
            if broken and j == len(knots) - 1:
                point += axis.scaled(
                    broken * (0.43 * cos(3 * angle + phase) + 0.48 * sin(5 * angle))
                )
            normal = _unit(radial - circum.scaled(dr_da / r) - axis.scaled(dr_ds))
            ring.append((point, normal))
        rings.append(ring)

    tint = _tint(WHITE, tone)
    for j0, j1, vtile in _strips(rows):
        for i0, i1, utile in _strips(cols):
            start = len(mesh.vertices)
            stride = i1 - i0 + 1
            for j in range(j0, j1 + 1):
                for i in range(i0, i1 + 1):
                    pos, norm = rings[j][i]
                    mesh.vertices.append(
                        _vertex(pos, norm, tint, cols[i] - utile, 1 - (rows[j] - vtile))
                    )
            for j in range(j1 - j0):
                for i in range(i1 - i0):
                    first = start + j * stride + i
                    mesh.indices.extend(
                        (
                            first,
                            first + stride,
                            first + 1,
                            first + 1,
                            first + stride,
                            first + stride + 1,
                        )
                    )
    return [point for point, _ in rings[-1][:-1]], axis


def _wound(
    mesh: MeshData, rim: list[Position], center: Position, axis: Position, radius: float
) -> None:
    """Sapwood ring, grey heartwood and dark radial splits across a snapped limb."""
    rng = Random(round(center.y * 971 + center.z * 421))
    inset = center - axis.scaled(radius * 0.21)
    count = len(rim)
    colors = (
        Color(0.36, 0.23, 0.13),
        Color(0.69, 0.51, 0.32),
        Color(0.54, 0.40, 0.25),
        Color(0.45, 0.33, 0.20),
    )
    first = len(mesh.vertices)
    for scale, color in zip((1.0, 0.88, 0.68, 0.32), colors, strict=True):
        for p in rim:
            point = inset + (p - inset).scaled(scale)
            mesh.vertices.append(
                _vertex(point, axis, _tint(color, rng.uniform(0.82, 1.05)))
            )
    for band in range(3):
        a = first + band * count
        for i in range(count):
            j = (i + 1) % count
            mesh.indices.extend(
                (a + i, a + i + count, a + j, a + j, a + i + count, a + j + count)
            )
    core = len(mesh.vertices)
    mesh.vertices.append(_vertex(inset, axis, Color(0.53, 0.38, 0.22)))
    for i in range(count):
        mesh.indices.extend(
            (first + 3 * count + i, core, first + 3 * count + (i + 1) % count)
        )
    for slot in rng.sample(range(count), min(3, count)):
        ray = rim[slot] - inset
        lip = _unit(axis.cross(ray)).scaled(radius * rng.uniform(0.018, 0.046))
        lift = axis.scaled(radius * 0.018)
        a = len(mesh.vertices)
        for p in (
            inset + ray.scaled(0.22),
            inset + ray.scaled(0.75) + lip,
            inset + ray.scaled(0.81),
        ):
            mesh.vertices.append(_vertex(p + lift, axis, Color(0.16, 0.11, 0.065)))
        mesh.indices.extend((a, a + 1, a + 2))


def _orient_wood(mesh: MeshData) -> None:
    # At a tight fork, the inner bank of a thick collar may turn back on the
    # following ring. Use the continuous outer normals for single-sided export.
    faces: list[int] = []
    vertices, indices = mesh
    for slot in range(0, len(indices), 3):
        ia, ib, ic = indices[slot : slot + 3]
        a, b, c = vertices[ia], vertices[ib], vertices[ic]
        dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
        ex, ey, ez = c.x - a.x, c.y - a.y, c.z - a.z
        nx, ny, nz = dy * ez - dz * ey, dz * ex - dx * ez, dx * ey - dy * ex
        if nx * nx + ny * ny + nz * nz < 1e-22:
            continue
        an, bn, cn = a.normal, b.normal, c.normal
        assert an and bn and cn
        outward = (
            nx * (an.x + bn.x + cn.x)
            + ny * (an.y + bn.y + cn.y)
            + nz * (an.z + bn.z + cn.z)
        )
        faces.extend((ia, ib, ic) if outward >= 0 else (ia, ic, ib))
    indices[:] = faces


def _roots(mesh: MeshData, lod: int) -> None:
    for index, angle in enumerate(_ROOT_ANGLES):
        rng = Random(327 + index)
        direction = _horizontal(angle)
        cross = _horizontal(angle + pi / 2)
        length = rng.uniform(1.40, 2.38)
        girth = rng.uniform(0.26, 0.37)
        curl = (-1 if index % 2 else 1) * rng.uniform(0.27, 0.65)
        dip = rng.uniform(0.04, 0.16)
        path = []
        for f, y, r in (
            (0.05, 0.70, 1.12),
            (0.24, 0.30, 1.13),
            (0.38, 0.075, 0.98),
            (0.54, -0.062, 0.71),
            (0.69, -0.085, 0.54),
            (0.83, -0.18, 0.34),
            (1.00, -0.34, 0.06),
        ):
            p = direction.scaled(0.13 + length * f) + cross.scaled(
                curl * f * (sin(1.64 * pi * f) + 0.32 * sin(3 * pi * f))
            )
            path.append(Knot(p + _UP.scaled(y - dip * f), girth * r))
        _tube(mesh, path, 12 if not lod else 6, phase=angle, tone=0.88)
        for n in range(2 if not lod and index % 3 == 0 else 1):
            k = path[2 + n]
            side = -1 if (index + n) % 2 else 1
            fork = _horizontal(angle + side * rng.uniform(0.52, 1.13))
            elbow = k.center + fork.scaled(length * 0.21) - _UP.scaled(0.16)
            end = elbow + direction.scaled(length * 0.29) - _UP.scaled(0.24)
            _tube(
                mesh,
                [
                    Knot(k.center, k.radius * 0.76),
                    Knot(elbow, k.radius * 0.48),
                    Knot(end, 0.012),
                ],
                7 if not lod else 4,
                phase=angle + n,
                tone=0.90,
            )


def _stub(
    parts: Parts,
    y: float,
    angle: float,
    length: float,
    radius: float,
    lod: int,
    rng: Random,
) -> None:
    direction = _horizontal(angle)
    side = _horizontal(angle + pi / 2)
    start = _wood_center(y) + direction.scaled(_radius(y) * 0.72)
    bent = (
        start
        + direction.scaled(length * 0.61)
        + _UP.scaled(length * rng.uniform(-0.10, 0.24))
    )
    end = (
        start
        + direction.scaled(length)
        + side.scaled(length * rng.uniform(-0.18, 0.18))
    )
    end += _UP.scaled(length * rng.uniform(0.14, 0.63))
    path = [
        Knot(start, radius * 1.45),
        Knot(start + direction.scaled(length * 0.18), radius * 1.16),
        Knot(bent, radius * 0.68),
        Knot(end, radius * 0.41),
    ]
    rim, axis = _tube(
        parts["bark"],
        path,
        13 if not lod else 6,
        broken=radius * 0.54,
        phase=angle,
        tone=0.89,
    )
    _wound(parts["heartwood"], rim, end, axis, radius * 0.41)
    if length > 0.85:
        tip = (
            bent
            + side.scaled(length * 0.28)
            + direction.scaled(length * 0.11)
            + _UP.scaled(length * 0.21)
        )
        rim, axis = _tube(
            parts["bark"],
            [Knot(bent, radius * 0.40), Knot(tip, radius * 0.13)],
            6 if not lod else 4,
            broken=radius * 0.18,
            phase=angle + 0.2,
            tone=0.87,
        )
        _wound(parts["heartwood"], rim, tip, axis, radius * 0.13)


def _spray(
    mesh: MeshData,
    base: Position,
    delta: Position,
    width: float,
    roll: float,
    tint: Color,
    lod: int,
    flip: bool,
) -> None:
    """Fold and bow a cutout along its woody midrib; the source image points up."""
    axis = _unit(delta)
    side = _unit(axis.cross(_UP))
    dorsal = _unit(side.cross(axis))
    wing = side.scaled(cos(roll)) + dorsal.scaled(sin(roll))
    back = _unit(wing.cross(axis))
    first = len(mesh.vertices)
    rows = (0.0, 0.5, 1.0) if not lod else (0.0, 1.0)
    for t in rows:
        camber = 0.17 * delta.length() * sin(pi * t)
        center = base + delta.scaled(t) + dorsal.scaled(camber)
        # The generated cutout's stem enters at u=.474 and terminates at .517.
        # Opaque needles occupy x=121..1137 and y=4..1249 in its 1254 px image.
        spine_u = 0.474 + 0.043 * t
        for f in (-1.0, 0.0, 1.0):
            column = -f if flip else f
            u = 0.092 if column < 0 else 0.912 if column > 0 else spine_u
            offset = (u - spine_u) * 2 * width * (-1 if flip else 1)
            fold = abs(offset) * 0.22 * (0.46 + 0.54 * sin(pi * t))
            point = center + wing.scaled(offset) - back.scaled(fold)
            n = _unit(back + wing.scaled(0.25 * f) - axis.scaled(0.20 * cos(pi * t)))
            mesh.vertices.append(_vertex(point, n, tint, u, 0.998 - 0.997 * t))
    for j in range(len(rows) - 1):
        for i in range(2):
            a = first + 3 * j + i
            mesh.indices.extend((a, a + 1, a + 3, a + 1, a + 4, a + 3))


def _bough(
    parts: Parts, y: float, angle: float, reach: float, lod: int, seed: int
) -> None:
    rng = Random(seed)
    direction, side = _horizontal(angle), _horizontal(angle + pi / 2)
    crown = y / HEIGHT
    base = _wood_center(y) + direction.scaled(_radius(y) * 0.56)
    drift = rng.uniform(-0.34, 0.29)
    uplift = rng.uniform(-0.27, 0.20) + 0.56 * crown**3
    sag = rng.uniform(0.12, 0.28) * (1.15 - 0.40 * crown)
    crook = rng.uniform(-0.14, 0.18)
    tip_curl = rng.uniform(-0.10, 0.19)
    curtain = rng.uniform(0.62, 1.15) * (1.12 - 0.40 * crown)

    def rail(t: float) -> Position:
        return (
            base
            + direction.scaled(reach * t)
            + side.scaled(reach * (drift * t * t + crook * sin(pi * t)))
            + _UP.scaled(
                reach
                * (
                    uplift * t
                    - sag * sin(pi * t)
                    + 0.06 * sin(2 * pi * t)
                    + tip_curl * t**3
                )
            )
        )

    radius = reach * rng.uniform(0.019, 0.026)
    sections = (
        (0.0, 0.10, 0.24, 0.40, 0.58, 0.76, 0.91, 1.0)
        if not lod
        else (0.0, 0.20, 0.55, 0.81, 1.0)
    )
    path = [
        Knot(rail(t), radius * ((1.0 - t) ** 0.83 + 0.035) * (1.40 if t == 0 else 1.0))
        for t in sections
    ]
    _tube(parts["bark"], path, 8 if not lod else 5, phase=angle)
    pairs = max(3, round(1.45 * reach))
    for i in range(pairs):
        for hand in (-1, 1):
            br = Random(seed + 2051 * i + 7919 * hand)
            t = 0.11 + 0.79 * (i + br.uniform(0.10, 0.84)) / pairs
            origin = rail(t)
            length = reach * (0.36 - 0.14 * t) * br.uniform(0.77, 1.20)
            d = _unit(
                direction.scaled(0.41 + 0.45 * t)
                + side.scaled(hand * br.uniform(0.65, 1.0))
            )
            lift = br.uniform(-0.29, 0.23) + uplift * 0.35
            elbow = (
                origin
                + d.scaled(length * 0.53)
                + _UP.scaled(length * (lift * 0.45 - 0.14))
            )
            tip = origin + d.scaled(length) + _UP.scaled(length * lift)
            if not lod:
                _tube(
                    parts["bark"],
                    [
                        Knot(origin, radius * 0.26 * (1.04 - t * 0.65)),
                        Knot(elbow, radius * 0.10),
                        Knot(tip, 0.0025),
                    ],
                    4,
                    phase=t + angle,
                )
            # Successive years of growth form a dark inner fan, with drooping
            # third-order shoots below new, more horizontally spread terminal growth.
            verdure = br.uniform(0.87, 1.04)
            tint = _tint(Color(0.88, 0.96, 0.89), verdure * (0.77 + 0.23 * t))
            pale = _tint(Color(0.98, 0.99, 0.87), verdure * (0.89 + 0.11 * t))
            shaded = _tint(Color(0.70, 0.81, 0.77), verdure * (0.74 + 0.24 * t))
            roll = hand * br.uniform(0.24, 1.21)
            pendulum = _horizontal(angle + hand * br.uniform(0.40, 1.24))
            hanging = (
                pendulum.scaled(br.uniform(0.33, 0.73))
                - _UP.scaled(curtain * br.uniform(0.78, 1.51))
            ).scaled(length)
            if lod:
                if i % 2 == 0 or i == pairs - 1:
                    tip_delta = tip - origin
                    _spray(
                        parts["needles"],
                        origin,
                        tip_delta.scaled(1.42),
                        length * 0.72,
                        roll,
                        pale,
                        lod,
                        hand > 0,
                    )
                    _spray(
                        parts["needles"],
                        elbow,
                        hanging,
                        length * 0.53,
                        -roll * 0.67,
                        shaded,
                        lod,
                        hand < 0,
                    )
                continue
            _spray(
                parts["needles"],
                elbow,
                (tip - elbow).scaled(1.70),
                length * 0.42,
                roll,
                pale,
                lod,
                hand > 0,
            )
            _spray(
                parts["needles"],
                elbow,
                hanging,
                length * br.uniform(0.37, 0.59),
                -roll * 0.67,
                shaded,
                lod,
                hand < 0,
            )
            inner_start = origin + (elbow - origin).scaled(br.uniform(0.16, 0.42))
            inner_axis = d.scaled(br.uniform(0.22, 0.52)) - _UP.scaled(
                curtain * br.uniform(0.51, 0.99)
            )
            _spray(
                parts["needles"],
                inner_start,
                inner_axis.scaled(length),
                length * br.uniform(0.32, 0.58),
                roll + 0.53 * hand,
                shaded,
                lod,
                hand > 0,
            )
            for twig, branch_hand in enumerate((-1, 1)):
                a = (
                    angle
                    + hand * (0.80 - 0.31 * t)
                    + branch_hand * br.uniform(0.40, 1.02)
                )
                span = length * br.uniform(0.58, 0.94)
                shoot = origin + (elbow - origin).scaled(0.58 + 0.53 * twig)
                delta = _horizontal(a).scaled(span) + _UP.scaled(
                    span * br.uniform(-0.54, 0.35)
                )
                _spray(
                    parts["needles"],
                    shoot,
                    delta,
                    span * br.uniform(0.38, 0.55),
                    roll + branch_hand * br.uniform(0.22, 0.56),
                    tint,
                    lod,
                    branch_hand > 0,
                )
    end = rail(0.82)
    _spray(
        parts["needles"],
        end,
        (rail(1) - end).scaled(1.40),
        reach * 0.095,
        rng.uniform(-0.5, 0.5),
        Color(0.97, 1.0, 0.92),
        lod,
        False,
    )


@cache
def tree_parts(lod: int = 0, *, crown: bool = True) -> Parts:
    """Build separated material meshes for the engine inspector or the glTF exporter."""
    if lod not in (0, 1):
        raise ValueError("Douglas-fir supports LOD 0 or 1")
    parts = {key: MeshData([], []) for key in ("bark", "heartwood", "needles")}
    levels = [-0.32, -0.04, 0.13, 0.34, 0.63, 1.05, 1.58, 2.18, 3.13]
    levels.extend(i * 0.77 for i in range(5, 33))
    levels.append(HEIGHT)
    path = [Knot(_wood_center(y), _radius(y)) for y in levels]
    rim, axis = _tube(parts["bark"], path, 56 if not lod else 22, trunk=True)
    _wound(parts["heartwood"], rim, path[-1].center, axis, 0.018)
    _roots(parts["bark"], lod)
    rng = Random(50173)
    for i in range(23):
        y = 0.91 + i * 0.47 + rng.uniform(-0.17, 0.18)
        _stub(
            parts,
            y,
            i * 2.399 + rng.uniform(-0.56, 0.56),
            rng.uniform(0.28, 1.73),
            rng.uniform(0.062, 0.155),
            lod,
            rng,
        )
    if not crown:
        _orient_wood(parts["bark"])
        _orient_wood(parts["heartwood"])
        return parts
    for cohort in range(21):
        layer = Random(19763 + cohort * 3511)
        y = 6.0 + cohort * 0.88 + layer.uniform(-0.46, 0.38)
        fork_count = layer.choice((4, 5, 5, 6, 7))
        offset = cohort * 2.39 + layer.uniform(-0.46, 0.46)
        for i in range(fork_count):
            seed = 74091 + cohort * 739 + i * 4903
            br = Random(seed)
            a = offset + tau * (i + br.uniform(-0.17, 0.17)) / fork_count
            branch_y = y + br.uniform(-0.62, 0.60)
            age = (branch_y - 6.0) / (HEIGHT - 6.0)
            # Sheltered lower limbs remain long on one side; a narrow sky window
            # and missing storm limbs break the silhouette between neighboring trees.
            lee = 0.87 + 0.16 * cos(a - 0.76) + 0.07 * sin(3 * a + cohort * 0.39)
            if (cohort < 4 and cos(a + 1.2) > 0.37) or (cohort in (6, 12) and i == 1):
                continue
            spread = (
                (0.64 + 4.82 * (1.0 - max(0.0, age)) ** 0.70)
                * lee
                * br.uniform(0.81, 1.16)
            )
            _bough(parts, branch_y, a, spread, lod, seed)
    for i in range(9):
        t = i / 9
        a = i * 2.4
        delta = _horizontal(a).scaled(0.53 * (1 - t) + 0.10) + _UP.scaled(
            0.48 * (1 - t) + 0.12
        )
        _spray(
            parts["needles"],
            _wood_center(24.35 + 0.99 * t),
            delta,
            0.16 * (1 - t) + 0.04,
            0.6 * sin(a),
            Color(0.98, 1.0, 0.92),
            lod,
            i % 2 == 0,
        )
    _orient_wood(parts["bark"])
    _orient_wood(parts["heartwood"])
    return parts
