"""Metre-scale joinery, upholstery and produce forms for Indigo Quay."""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence

from engine.example.stormbell.source_assets.shrine_mesh import (
    RGB,
    UV,
    WHITE,
    Point,
    Sculpture,
    cross,
    normalized,
    sub,
    tint,
)

from .market_edges import joinery

__all__ = [
    "BRASS",
    "DARK",
    "IVORY",
    "JADE",
    "NAVY",
    "RED",
    "RGB",
    "WHITE",
    "WOOD",
    "MarketMesh",
    "Point",
    "tint",
]

CELLS = {
    "stone": 0,
    "wood": 1,
    "tile": 2,
    "basket": 3,
    "fruit_shop": 4,
    "dye_shop": 5,
    "fish_shop": 6,
    "tea_shop": 7,
    "fruit_sign": 8,
    "fish_sign": 9,
    "dye_sign": 10,
    "tea_sign": 11,
    "plaster": 12,
    "cloth": 13,
    "water": 14,
    "plain": 15,
    "glass": 15,
    "fruit": 15,
    "glaze": 15,
    "limestone": 12,
    "gate_sign": 12,
}
CHIPS = {
    "plain": (0, 0),
    "glass": (1, 0),
    "fruit": (0, 1),
    "glaze": (1, 1),
    "plaster": (0, 0),
    "limestone": (1, 0),
    "gate_sign": (0, 1),
}


def atlas_uv(material: str, u: float, v: float) -> UV:
    cell = CELLS[material]
    if material in CHIPS:
        x, y = CHIPS[material]
        u, v = (x + 0.012 + 0.976 * u) * 0.5, (y + 0.012 + 0.976 * v) * 0.5
    return (cell % 4 + 0.009 + 0.982 * u) / 4, (cell // 4 + 0.009 + 0.982 * v) / 4


WOOD = (175, 126, 90)
DARK = (94, 69, 69)
IVORY = (248, 232, 194)
NAVY = (48, 79, 106)
RED = (210, 78, 64)
JADE = (70, 133, 116)
BRASS = (200, 154, 88)


class MarketMesh(Sculpture):
    shade_mode = ""

    def face(
        self,
        points: Sequence[Point],
        material: str = "plain",
        color: RGB = WHITE,
        uvs: Sequence[UV] | None = None,
        colors: Sequence[RGB] | None = None,
        normals: Sequence[Point] | None = None,
    ) -> None:
        normal = cross(sub(points[1], points[0]), sub(points[2], points[0]))
        if math.hypot(*normal) < 1e-8:
            return
        n = normalized(normal)
        part = self.parts[
            "sky"
            if material == "sky"
            else "leaves"
            if material in ("blossom", "green")
            else "surface"
        ]
        if uvs is None:
            uvs = (
                ((0, 1), (0, 0), (1, 0), (1, 1))
                if len(points) == 4
                else tuple(
                    (
                        0.5 + 0.48 * math.cos(math.tau * i / len(points)),
                        0.5 + 0.48 * math.sin(math.tau * i / len(points)),
                    )
                    for i in range(len(points))
                )
            )
        base = len(part.positions)
        for i, ((x, y, z), (u, v)) in enumerate(zip(points, uvs, strict=True)):
            if material in CELLS:
                u, v = atlas_uv(material, u, v)
            elif material in ("blossom", "green"):
                u = ((0 if material == "blossom" else 1) + 0.004 + 0.992 * u) / 2
                v = 0.004 + 0.992 * v
            part.positions.append((x, y, -z))
            nn = normals[i] if normals else n
            part.normals.append((nn[0], nn[1], -nn[2]))
            shade = colors[i] if colors else color
            if self.shade_mode in ("shop", "wares", "customs"):
                # Painted bounce light under eaves, shelf aprons and projecting shop trim.
                pocket = 0.0
                if self.shade_mode == "shop" and y < 4.04 and z < 1.23:
                    pocket = 0.10 if z < 0.03 else 0.045
                elif self.shade_mode == "wares":
                    pocket = 0.13 * max(0, min(1, (1.09 - y) / 0.77)) + 0.015
                pocket += 0.07 * max(0, -nn[1])
                shade = (
                    round(shade[0] * (1 - 0.99 * pocket)),
                    round(shade[1] * (1 - 0.88 * pocket)),
                    round(shade[2] * (1 - 0.66 * pocket)),
                )
            part.colors.append(shade)
            part.uvs.append((u, v))
        for i in range(1, len(points) - 1):
            part.indices.extend((base, base + i + 1, base + i))

    def panel(
        self,
        x: float,
        y: float,
        z: float,
        w: float,
        h: float,
        mat: str,
        color: RGB = WHITE,
    ) -> None:
        """A front elevation whose printed left edge appears left from the street."""
        self.face(
            (
                (x + w / 2, y - h / 2, z),
                (x + w / 2, y + h / 2, z),
                (x - w / 2, y + h / 2, z),
                (x - w / 2, y - h / 2, z),
            ),
            mat,
            color,
        )

    def timber(
        self,
        x: float,
        y: float,
        z: float,
        w: float,
        h: float,
        d: float,
        color: RGB = WOOD,
    ) -> None:
        self.box(x, y, z, w, h, d, "wood", color)

    def box(
        self,
        x: float,
        y: float,
        z: float,
        w: float,
        h: float,
        d: float,
        mat: str = "plain",
        color: RGB = WHITE,
    ) -> None:
        dims = (w, h, d)
        if (
            mat == "wood"
            and self.shade_mode in ("wares", "crates", "shop")
            and min(dims) >= 0.039
            and max(dims) >= 0.37
            and (self.shade_mode != "shop" or h > 2.0 and y < 3.6)
        ):
            joinery(self, x, y, z, w, h, d, color)
            return
        if (
            min(dims) < 0.096
            or max(dims) < 0.32
            or mat in ("stone", "plaster")
            and min(dims) > 0.7
        ):
            super().box(x, y, z, w, h, d, mat, color)
            return
        half = tuple(v / 2 for v in dims)
        bevel = min(0.060, min(dims) * 0.22)
        for axis in range(3):
            a = (axis + 1) % 3
            b = (axis + 2) % 3
            for side in (-1, 1):

                def sample(
                    i: float,
                    j: float,
                    axis: int = axis,
                    side: int = side,
                    a: int = a,
                    b: int = b,
                ) -> tuple[Point, Point]:
                    coord = [0.0, 0.0, 0.0]
                    coord[axis] = side * half[axis]
                    coord[a] = i
                    coord[b] = j
                    core = [
                        max(-q + bevel, min(q - bevel, v))
                        for q, v in zip(half, coord, strict=True)
                    ]
                    n = normalized(
                        (coord[0] - core[0], coord[1] - core[1], coord[2] - core[2])
                    )
                    return (
                        x + core[0] + n[0] * bevel,
                        y + core[1] + n[1] * bevel,
                        z + core[2] + n[2] * bevel,
                    ), n

                ga = (-half[a], -half[a] + bevel, half[a] - bevel, half[a])
                gb = (-half[b], -half[b] + bevel, half[b] - bevel, half[b])
                for i0, i1 in itertools.pairwise(ga):
                    for j0, j1 in itertools.pairwise(gb):
                        ij = [(i0, j0), (i1, j0), (i1, j1), (i0, j1)]
                        if side < 0:
                            ij.reverse()
                        samples = [sample(i, j) for i, j in ij]
                        self.face(
                            [pos for pos, _ in samples],
                            mat,
                            color,
                            [
                                (i / (2 * half[a]) + 0.5, 0.5 - j / (2 * half[b]))
                                for i, j in ij
                            ],
                            normals=[normal for _, normal in samples],
                        )

    def oval(
        self,
        center: Point,
        radii: Point,
        color: RGB,
        *,
        sides: int = 12,
        rings: int = 6,
        mat: str = "plain",
        crease: float = 0.0,
    ) -> None:
        """Continuous normals, with optional paired lobes for stone fruit."""
        part = self.parts["surface"]
        start = len(part.positions)
        cx, cy, cz = center
        rx, ry, rz = radii
        for j in range(rings + 1):
            lon = math.pi * (j / rings - 0.5)
            s, c = math.sin(lon), math.cos(lon)
            for i in range(sides + 1):
                phi = math.tau * i / sides
                u, v = math.cos(phi), math.sin(phi)
                k = 1 - crease * max(0, math.cos(phi - 0.72)) ** 26 * (0.5 + 0.5 * c)
                part.positions.append(
                    (cx + rx * c * u * k, cy + ry * s, -cz - rz * c * v * k)
                )
                normal = normalized((c * u / rx, s / ry, c * v / rz))
                part.normals.append((normal[0], normal[1], -normal[2]))
                light = 0.5 + 0.25 * s + 0.25 * c * math.cos(phi - 0.73)
                shade = tint(color, 0.61 + 0.39 * light)
                part.colors.append(shade)
                part.uvs.append(atlas_uv(mat, i / sides, 1 - j / rings))
        for j in range(rings):
            for i in range(sides):
                a = start + j * (sides + 1) + i
                b = a + sides + 1
                if j > 0:
                    part.indices.extend((a, a + 1, b))
                if j < rings - 1:
                    part.indices.extend((a + 1, b + 1, b))

    def vase(
        self,
        x: float,
        z: float,
        profile: Sequence[tuple[float, float]],
        mat: str,
        color: RGB = WHITE,
        sides: int = 16,
        phase: float = 0,
    ) -> None:
        """Continuous revolution UVs, smooth radial normals and hard rims at the caps."""
        if mat in ("basket", "glaze"):
            sides = max(24, sides)
        rings = []
        normals = []
        for i, (height, radius) in enumerate(profile):
            prev = profile[max(0, i - 1)]
            nxt = profile[min(len(profile) - 1, i + 1)]
            dy = nxt[0] - prev[0]
            dr = nxt[1] - prev[1]
            row = []
            row_normals = []
            for j in range(sides + 1):
                theta = phase - j * math.tau / sides
                u, v = math.cos(theta), math.sin(theta)
                row.append((x + radius * u, height, z + radius * v))
                row_normals.append(normalized((u * dy, -dr, v * dy)))
            rings.append(row)
            normals.append(row_normals)
        height_span = max(1.0e-8, profile[-1][0] - profile[0][0])
        for i, (lo, hi) in enumerate(itertools.pairwise(rings)):
            v0 = 1 - (profile[i][0] - profile[0][0]) / height_span
            v1 = 1 - (profile[i + 1][0] - profile[0][0]) / height_span
            for j in range(sides):
                u0 = j / sides
                u1 = (j + 1) / sides
                self.face(
                    (lo[j], lo[j + 1], hi[j + 1], hi[j]),
                    mat,
                    color,
                    ((u0, v0), (u1, v0), (u1, v1), (u0, v1)),
                    normals=(
                        normals[i][j],
                        normals[i][j + 1],
                        normals[i + 1][j + 1],
                        normals[i + 1][j],
                    ),
                )
        self.face(rings[0][:-1][::-1], mat, color)
        self.face(rings[-1][:-1], mat, color)

    def limb(
        self,
        start: Point,
        end: Point,
        r0: float,
        r1: float,
        mat: str = "plain",
        color: RGB = WHITE,
        sides: int = 7,
    ) -> None:
        if max(r0, r1) < 0.092:
            super().limb(start, end, r0, r1, mat, color, sides)
            return
        axis = normalized(sub(end, start))
        lateral = normalized(
            cross(axis, (0, 1, 0) if abs(axis[1]) < 0.92 else (0, 0, 1))
        )
        radial = cross(axis, lateral)
        lo = []
        hi = []
        norm = []
        segments = max(sides, 16)
        for j in range(segments + 1):
            a = j * math.tau / segments
            n = tuple(
                lateral[k] * math.cos(a) + radial[k] * math.sin(a) for k in range(3)
            )
            norm.append((n[0], n[1], n[2]))
            lo.append(
                (start[0] + n[0] * r0, start[1] + n[1] * r0, start[2] + n[2] * r0)
            )
            hi.append((end[0] + n[0] * r1, end[1] + n[1] * r1, end[2] + n[2] * r1))
        for j in range(segments):
            a = j / segments
            b = (j + 1) / segments
            self.face(
                (lo[j], lo[j + 1], hi[j + 1], hi[j]),
                mat,
                color,
                ((a, 1), (b, 1), (b, 0), (a, 0)),
                normals=(norm[j], norm[j + 1], norm[j + 1], norm[j]),
            )
        self.face(lo[:-1][::-1], mat, color)
        self.face(hi[:-1], mat, color)
