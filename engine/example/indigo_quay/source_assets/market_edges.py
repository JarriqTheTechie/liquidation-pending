"""Small, authored mesh operations for the joinery, woody branches and quay stones."""

from __future__ import annotations

from collections import defaultdict
from itertools import pairwise
from math import cos, hypot, radians, sin, tau
from random import Random
from typing import TYPE_CHECKING

from engine.example.stormbell.source_assets.shrine_mesh import (
    RGB,
    UV,
    Point,
    cross,
    normalized,
    sub,
)

if TYPE_CHECKING:
    from .market_mesh import MarketMesh


def dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def surface(
    mesh: MarketMesh,
    faces: list[tuple[list[Point], list[UV]]],
    material: str,
    color: RGB,
) -> None:
    """Area-weight adjacent faces through split UV vertices, retaining 55-degree creases."""
    normals = []
    incident: dict[Point, list[tuple[Point, float]]] = defaultdict(list)
    for pts, _ in faces:
        vectors = [
            cross(sub(pts[j], pts[0]), sub(pts[j + 1], pts[0]))
            for j in range(1, len(pts) - 1)
        ]
        total = (
            sum(n[0] for n in vectors),
            sum(n[1] for n in vectors),
            sum(n[2] for n in vectors),
        )
        unit = normalized(total)
        normals.append(unit)
        for p in pts:
            incident[p].append((unit, hypot(*total)))
    cut = cos(radians(55))
    for (pts, uv), unit in zip(faces, normals, strict=True):
        vertex_normals = []
        for p in pts:
            n = [0.0, 0.0, 0.0]
            for other, area in incident[p]:
                if dot(unit, other) >= cut:
                    for axis in range(3):
                        n[axis] += other[axis] * area
            vertex_normals.append(normalized((n[0], n[1], n[2])))
        mesh.face(pts, material, color, uv, normals=vertex_normals)


def joinery(
    mesh: MarketMesh,
    x: float,
    y: float,
    z: float,
    w: float,
    h: float,
    d: float,
    color: RGB,
) -> None:
    # One mitre per edge and one facet per corner. The broad planes dominate the
    # weighted normals, keeping the board flat and placing the light catch at its edge.
    half = (w * 0.5, h * 0.5, d * 0.5)
    radius = min(0.042, min(w, h, d) * 0.19)
    faces = []

    def vertex(face: int, signs: tuple[int, ...]) -> Point:
        q = [
            origin + s * (a if i == face else a - radius)
            for i, (s, a, origin) in enumerate(zip(signs, half, (x, y, z), strict=True))
        ]
        return q[0], q[1], q[2]

    def append(pts: list[Point], n: Point, axis: int) -> None:
        if dot(cross(sub(pts[1], pts[0]), sub(pts[2], pts[0])), n) < 0:
            pts.reverse()
        a, b = sorted((i for i in range(3) if i != axis), key=lambda i: -half[i])
        uv = [
            (
                0.5 + (p[a] - (x, y, z)[a]) / (2 * half[a]),
                0.5 - (p[b] - (x, y, z)[b]) / (2 * half[b]),
            )
            for p in pts
        ]
        faces.append((pts, uv))

    for axis in range(3):
        a, b = (axis + 1) % 3, (axis + 2) % 3
        for v in (-1, 1):
            signs = [0] * 3
            signs[axis] = v
            n = [0.0, 0.0, 0.0]
            n[axis] = v
            pts = []
            for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                signs[a], signs[b] = i, j
                pts.append(vertex(axis, tuple(signs)))
            append(pts, (n[0], n[1], n[2]), axis)
        for i in (-1, 1):
            for j in (-1, 1):
                signs = [0] * 3
                signs[a], signs[b] = i, j
                pts = []
                for end, side in ((-1, a), (-1, b), (1, b), (1, a)):
                    signs[axis] = end
                    pts.append(vertex(side, tuple(signs)))
                n = [0.0, 0.0, 0.0]
                n[a], n[b] = i, j
                append(pts, (n[0], n[1], n[2]), a)
    for i in (-1, 1):
        for j in (-1, 1):
            for k in (-1, 1):
                append([vertex(axis, (i, j, k)) for axis in range(3)], (i, j, k), 1)
    surface(mesh, faces, "wood", color)


def branch(
    mesh: MarketMesh, centres: list[Point], radii: list[float], color: RGB, sides: int
) -> None:
    # Continuous cross-sections cross the bends without overlapping cylinder caps.
    rings = []
    lengths = [0.0]
    for previous, following in pairwise(centres):
        lengths.append(lengths[-1] + hypot(*sub(previous, following)))
    for idx, (p, r) in enumerate(zip(centres, radii, strict=True)):
        v = normalized(
            sub(centres[min(len(centres) - 1, idx + 1)], centres[max(0, idx - 1)])
        )
        ref = (1.0, 0.0, 0.0) if abs(v[0]) < 0.9 else (0.0, 0.0, 1.0)
        u = normalized(cross(v, ref))
        side = cross(v, u)
        row = []
        for j in range(sides):
            theta = j * tau / sides
            a, b = cos(theta), sin(theta)
            radius = r * (
                1 + 0.08 * cos(3 * theta + 0.55) + 0.035 * sin(5 * theta + idx * 0.23)
            )
            row.append(
                (
                    p[0] + radius * (a * u[0] + b * side[0]),
                    p[1] + radius * (a * u[1] + b * side[1]),
                    p[2] + radius * (a * u[2] + b * side[2]),
                )
            )
        rings.append(row)
    faces = []
    for i, (low, high) in enumerate(pairwise(rings)):
        for j in range(sides):
            k = (j + 1) % sides
            faces.append(
                (
                    [low[j], low[k], high[k], high[j]],
                    [
                        (lengths[i] / lengths[-1], j / sides),
                        (lengths[i] / lengths[-1], (j + 1) / sides),
                        (lengths[i + 1] / lengths[-1], (j + 1) / sides),
                        (lengths[i + 1] / lengths[-1], j / sides),
                    ],
                )
            )
    for cap in (rings[0][::-1], rings[-1]):
        faces.append(
            (
                cap,
                [
                    (
                        0.5 + 0.48 * cos(j * tau / sides),
                        0.5 + 0.48 * sin(j * tau / sides),
                    )
                    for j in range(sides)
                ],
            )
        )
    surface(mesh, faces, "wood", color)


def worn_block(
    mesh: MarketMesh,
    x: float,
    z: float,
    width: float,
    depth: float,
    base: float,
    height: float,
    rng: Random,
    damp: bool = False,
) -> None:
    """A shallow, seated stone whose chipped bevels catch light along the street edge."""
    a, b = width / 2, depth / 2
    chipped = [rng.uniform(0.05, 0.18) * min(width, depth) for _ in range(4)]
    outline = [
        (-a + chipped[0], -b),
        (-a, -b + chipped[0]),
        (-a, b - chipped[1]),
        (-a + chipped[1], b),
        (a - chipped[2], b),
        (a, b - chipped[2]),
        (a, -b + chipped[3]),
        (a - chipped[3], -b),
    ]
    bottom = []
    ledge = []
    top = []
    for xx, zz in outline:
        bottom.append((x + xx, base, z + zz))
        ledge.append(
            (x + xx, base + height * 0.66 + rng.uniform(-0.025, 0.025) * height, z + zz)
        )
        top.append(
            (
                x + xx * 0.93,
                base + height + rng.uniform(-0.038, 0.038) * height,
                z + zz * 0.90,
            )
        )
    tint = rng.randrange(-13, 12)
    crown = (231 + tint, 220 + tint, 195 + tint)
    root = (
        (141 + tint, 152 + tint, 113 + tint)
        if damp
        else (171 + tint, 157 + tint, 133 + tint)
    )
    lip = (204 + tint, 192 + tint, 170 + tint)
    for j in range(8):
        k = (j + 1) % 8
        mesh.face(
            [bottom[j], bottom[k], ledge[k], ledge[j]],
            "limestone",
            colors=[root, root, lip, lip],
        )
        mesh.face(
            [ledge[j], ledge[k], top[k], top[j]],
            "limestone",
            colors=[lip, lip, crown, crown],
        )
    mesh.face(
        top,
        "limestone",
        crown,
        uvs=[(0.5 + (xx - x) / width, 0.5 + (zz - z) / depth) for xx, _, zz in top],
    )
