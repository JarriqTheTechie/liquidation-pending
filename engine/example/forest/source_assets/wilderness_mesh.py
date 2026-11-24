"""Metre-scale mesh primitives and atlas coordinates for the Alderwatch reserve."""

from math import ceil, cos, pi, sin, tau

from engine.geometry import WHITE, Color, MeshData, Position, Vertex

UP = Position(y=1)
SOUTH = Position(z=1)
ORIGIN = Position()
CELL = 512
GUTTER = 8
SURFACES = (
    "fir_bark",
    "hemlock_bark",
    "alder_bark",
    "silverwood",
    "endgrain",
    "moss",
    "granite",
    "cobble",
    "silt",
    "moss_granite",
    "fiber",
    "duff",
)
LEAVES = (
    "fir_spray",
    "sword_fern",
    "hemlock_spray",
    "alder_leaves",
    "salal",
    "huckleberry",
    "fir_bough",
    "hemlock_bough",
    "alder_bough",
)
_SLOTS = {
    **{name: (i % 4, i // 4, 4, 3) for i, name in enumerate(SURFACES)},
    **{name: (i % 3, i // 3, 3, 3) for i, name in enumerate(LEAVES)},
}


def point(x: float, y: float, z: float) -> Position:
    return Position(x=x, y=y, z=z)


def unit(p: Position) -> Position:
    mag = p.length()
    return p.scaled(1 / mag) if mag > 1e-8 else UP


def direction(angle: float) -> Position:
    return point(cos(angle), 0, sin(angle))


def shade(value: float, warm: float = 1.0) -> Color:
    return Color(min(1, value * warm), min(1, value), min(1, value / warm))


def uv(tile: str, u: float, v: float) -> tuple[float, float]:
    col, row, cols, rows = _SLOTS[tile]
    margin = (GUTTER + 0.5) / CELL
    return (
        (col + margin + u * (1 - 2 * margin)) / cols,
        (row + margin + v * (1 - 2 * margin)) / rows,
    )


def vertex(
    p: Position, n: Position, tile: str, u: float, v: float, tint: Color = WHITE
) -> Vertex:
    s, t = uv(tile, u, v)
    return Vertex(x=p.x, y=p.y, z=p.z, normal=n, u=s, v=t, color=tint)


def tube(
    mesh: MeshData,
    path: list[tuple[Position, float]],
    tile: str,
    sides: int,
    *,
    tint: Color = WHITE,
    cap: str | None = None,
    bottom: bool = False,
    grain_m: float = 1.6,
    flute: float = 0.07,
    phase: float = 0.0,
) -> None:
    """Grow a tapered, fluted stem along a spine. Bark grain follows the spine."""
    spine = [p for p, _ in path]
    tangents = [
        unit(spine[min(i + 1, len(spine) - 1)] - spine[max(0, i - 1)])
        for i in range(len(path))
    ]
    t = tangents[0]
    side = unit(t.cross(SOUTH if abs(t.z) < 0.88 else UP))
    rings = []
    normals = []
    angles = [tau * i / sides for i in range(sides)]
    for j, ((p, radius), t) in enumerate(zip(path, tangents, strict=True)):
        side = unit(side - t.scaled(side.dot(t)))
        fore = t.cross(side)
        radial = [side.scaled(cos(a)) + fore.scaled(sin(a)) for a in angles]
        radii = [
            radius
            * (1 + flute * (cos(5 * a + phase) + 0.4 * sin(3 * a - phase + 0.3 * j)))
            for a in angles
        ]
        rings.append([p + d.scaled(r) for d, r in zip(radial, radii, strict=True)])
        normals.append(radial)
    for j in range(len(path) - 1):
        start, end = rings[j], rings[j + 1]
        length = (spine[j + 1] - spine[j]).length()
        repeats = min(12, max(1, ceil(length / grain_m)))
        for k in range(repeats):
            first = len(mesh.vertices)
            for offset in range(2):
                f = (k + offset) / repeats
                for i in range(sides + 1):
                    q = i % sides
                    pos = start[q] + (end[q] - start[q]).scaled(f)
                    normal = unit(
                        normals[j][q].scaled(1 - f) + normals[j + 1][q].scaled(f)
                    )
                    mesh.vertices.append(
                        vertex(pos, normal, tile, i / sides, 1 - offset, tint)
                    )
            row = sides + 1
            for i in range(first, first + sides):
                mesh.indices.extend((i, i + 1, i + row, i + 1, i + row + 1, i + row))
    if cap:
        ends = (0, len(path) - 1) if bottom else (len(path) - 1,)
        for j in ends:
            origin = len(mesh.vertices)
            n = tangents[j].scaled(-1 if j == 0 else 1)
            mesh.vertices.append(vertex(spine[j], n, cap, 0.5, 0.5, tint))
            for p, a in zip(rings[j], angles, strict=True):
                mesh.vertices.append(
                    vertex(p, n, cap, 0.5 + 0.47 * cos(a), 0.5 + 0.47 * sin(a), tint)
                )
            for i in range(sides):
                a, b = origin + 1 + i, origin + 1 + (i + 1) % sides
                mesh.indices.extend((origin, b, a) if j == 0 else (origin, a, b))


def spray(
    mesh: MeshData,
    start: Position,
    span: Position,
    width: float,
    tile: str,
    tint: Color,
    *,
    bend: float = 0,
    roll: float = 0,
    segments: int = 2,
    folded: bool = True,
) -> None:
    """A creased foliage card. Its stem starts at the base of the botanical image."""
    horizontal = unit(point(-span.z, 0, span.x))
    cross = unit(
        horizontal.scaled(cos(roll)) + unit(span).cross(horizontal).scaled(sin(roll))
    )
    cols = (-1, 0, 1) if folded else (-1, 1)
    first = len(mesh.vertices)
    for j in range(segments + 1):
        t = j / segments
        p = start + span.scaled(t) + UP.scaled(bend * sin(pi * t))
        along = span + UP.scaled(bend * pi * cos(pi * t))
        for side in cols:
            normal = unit(
                (cross - UP.scaled(side * 0.18 if folded else 0)).cross(along)
            )
            if normal.y < 0:
                normal = normal.scaled(-1)
            wing = (
                p
                + cross.scaled(side * width)
                - UP.scaled(width * 0.18 * abs(side) * sin(pi * t))
            )
            mesh.vertices.append(
                vertex(wing, normal, tile, (side + 1) / 2, 1 - t, tint)
            )
    columns = len(cols)
    for j in range(segments):
        for i in range(columns - 1):
            a = first + j * columns + i
            mesh.indices.extend(
                (a, a + 1, a + columns, a + 1, a + columns + 1, a + columns)
            )


def ribbon(
    mesh: MeshData,
    start: Position,
    span: Position,
    width: float,
    arch: float,
    tile: str,
    color: Color,
    pieces: int,
) -> None:
    """Folded, tapering grass blade, individually shaped along its midrib."""
    across = unit(point(-span.z, 0, span.x))
    first = len(mesh.vertices)
    for j in range(pieces + 1):
        t = j / pieces
        mid = start + span.scaled(t) + UP.scaled(arch * sin(t * pi))
        half = (
            width
            * (0.015 + (1 - t) ** 0.66)
            * (0.62 + 0.38 * sin(min(1, t * 4) * pi * 0.5))
        )
        tangent = span + UP.scaled(arch * pi * cos(pi * t))
        for side in (-1, 0, 1):
            p = mid + across.scaled(side * half) - UP.scaled(abs(side) * half * 0.28)
            n = unit((across - UP.scaled(side * 0.28)).cross(tangent))
            mesh.vertices.append(vertex(p, n, tile, 0.5 + side * 0.45, 1 - t, color))
    for j in range(pieces):
        for i in range(2):
            a = first + 3 * j + i
            mesh.indices.extend((a, a + 1, a + 3, a + 1, a + 4, a + 3))
