"""Small modelling vocabulary for Stormbell's authored architectural kit, in metres."""

from __future__ import annotations

import itertools
import json
import math
import struct
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

type Point = tuple[float, float, float]
type UV = tuple[float, float]
type RGB = tuple[int, int, int]

WHITE = (255, 255, 255)
INK = (34, 39, 57)
SLATE = (144, 165, 190)
GOLD = (249, 200, 119)
OCHRE = (177, 113, 65)
CREAM = (255, 225, 181)
VERMILION = (190, 61, 49)
JADE = (74, 124, 123)
TILES = {
    "lacquer": 0,
    "roof": 1,
    "stone": 2,
    "bronze": 3,
    "silk": 4,
    "bark": 5,
    "plain": 6,
    "slate": 7,
    "flag": 8,
    "shoji": 9,
    "deck": 10,
}


def sub(a: Point, b: Point) -> Point:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def offset(point: Point, vector: Point, scale: float) -> Point:
    return (
        point[0] + scale * vector[0],
        point[1] + scale * vector[1],
        point[2] + scale * vector[2],
    )


def cross(a: Point, b: Point) -> Point:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def normalized(v: Point) -> Point:
    size = math.hypot(*v)
    return (v[0] / size, v[1] / size, v[2] / size) if size else (0, 1, 0)


def tint(color: RGB, factor: float) -> RGB:
    return tuple(round(max(0, min(255, x * factor))) for x in color)  # type: ignore[return-value]


class Primitive:
    def __init__(self) -> None:
        self.positions: list[Point] = []
        self.normals: list[Point] = []
        self.colors: list[RGB] = []
        self.uvs: list[UV] = []
        self.indices: list[int] = []


class Sculpture:
    def __init__(self) -> None:
        self.parts: dict[str, Primitive] = defaultdict(Primitive)

    def face(
        self,
        points: Sequence[Point],
        material: str = "plain",
        color: RGB = WHITE,
        uvs: Sequence[UV] | None = None,
        colors: Sequence[RGB] | None = None,
    ) -> None:
        n = cross(sub(points[1], points[0]), sub(points[2], points[0]))
        if math.hypot(*n) < 1e-8:
            return
        n = normalized(n)
        custom = material in ("pine", "maple", "sky")
        part = self.parts[
            "sky"
            if material == "sky"
            else "leaves"
            if material in ("pine", "maple")
            else "surface"
        ]
        if uvs is None:
            if len(points) == 4:
                uvs = ((0, 1), (0, 0), (1, 0), (1, 1))
            elif len(points) == 3:
                uvs = ((0, 1), (0.5, 0), (1, 1))
            else:
                uvs = tuple(
                    (
                        0.5 + 0.48 * math.cos(i * math.tau / len(points)),
                        0.5 + 0.48 * math.sin(i * math.tau / len(points)),
                    )
                    for i in range(len(points))
                )
        start = len(part.positions)
        for i, ((x, y, z), (u, v)) in enumerate(zip(points, uvs, strict=True)):
            if not custom:
                tile = TILES[material]
                u, v = (
                    (tile % 3 + 0.015 + 0.97 * u) / 3,
                    (tile // 3 + 0.015 + 0.97 * v) / 4,
                )
            elif material != "sky":
                u = ((1 if material == "maple" else 0) + 0.002 + 0.996 * u) / 2
                v = 0.002 + 0.996 * v
            part.positions.append((x, y, -z))
            part.normals.append((n[0], n[1], -n[2]))
            part.colors.append(colors[i] if colors else color)
            part.uvs.append((u, v))
        for i in range(1, len(points) - 1):
            part.indices.extend((start, start + i + 1, start + i))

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
        def ring(dy: float) -> list[Point]:
            return [
                (x + sx * w / 2, y + dy, z + sz * d / 2)
                for sx, sz in ((-1, -1), (-1, 1), (1, 1), (1, -1))
            ]

        self.rings((ring(-h / 2), ring(h / 2)), mat, color)

    def rings(
        self, rings: Sequence[Sequence[Point]], mat: str, color: RGB, caps: bool = True
    ) -> None:
        count = len(rings[0])
        for low, high in itertools.pairwise(rings):
            for i in range(count):
                j = (i + 1) % count
                self.face(
                    (low[i], low[j], high[j], high[i]),
                    mat,
                    color,
                    ((0, 1), (1, 1), (1, 0), (0, 0)),
                )
        if caps:
            self.face(rings[0][::-1], mat, color)
            self.face(rings[-1], mat, color)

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
        rings = [
            [
                (
                    x + r * math.cos(phase - i * math.tau / sides),
                    y,
                    z + r * math.sin(phase - i * math.tau / sides),
                )
                for i in range(sides)
            ]
            for y, r in profile
        ]
        self.rings(rings, mat, color)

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
        axis = normalized(sub(end, start))
        lateral = normalized(
            cross(axis, (0, 1, 0) if abs(axis[1]) < 0.92 else (0, 0, 1))
        )
        radial = cross(axis, lateral)
        rings = []
        for p, r in ((start, r0), (end, r1)):
            ring = []
            for i in range(sides):
                a = i * math.tau / sides
                u, v = r * math.cos(a), r * math.sin(a)
                ring.append(offset(offset(p, lateral, u), radial, v))
            rings.append(ring)
        self.rings(rings, mat, color)

    def ribbon(
        self,
        centers: Sequence[Point],
        radii: Sequence[float],
        mat: str,
        color: RGB = WHITE,
        sides: int = 6,
    ) -> None:
        for a, b, r, s in zip(centers, centers[1:], radii, radii[1:]):
            self.limb(a, b, r, s, mat, color, sides)

    def emblem(
        self,
        x: float,
        y: float,
        z: float,
        r: float,
        mat: str = "plain",
        color: RGB = GOLD,
        horizontal: bool = False,
    ) -> None:
        """Split-ring bell seal with a visible missing wedge at its crown."""

        def at(a: float, rad: float) -> Point:
            dx, dy = math.cos(a) * rad, math.sin(a) * rad
            return (x + dx, y, z + dy) if horizontal else (x + dx, y + dy, z)

        for i in range(29):
            a, b = 1.77 + i * 5.9 / 29, 1.77 + (i + 1) * 5.9 / 29
            self.face(
                (at(a, r), at(b, r), at(b, r * 0.79), at(a, r * 0.79)), mat, color
            )
        if horizontal:
            self.box(x, y + 0.001, z, r * 0.11, 0.012, r * 1.15, mat, color)
        else:
            self.box(x, y, z, r * 0.11, r * 1.15, 0.012, mat, color)

    def write(self, path: Path, textures: dict[str, bytes]) -> None:
        binary = bytearray()
        views: list[dict[str, int]] = []
        accessors: list[dict[str, object]] = []

        def view(data: bytes, target: int | None = None) -> int:
            binary.extend(b"\0" * (-len(binary) % 4))
            entry = {"buffer": 0, "byteOffset": len(binary), "byteLength": len(data)}
            if target:
                entry["target"] = target
            views.append(entry)
            binary.extend(data)
            return len(views) - 1

        def attr(
            values: Sequence[Sequence[float]],
            fmt: str,
            kind: str,
            ct: int,
            **extra: object,
        ) -> int:
            pack = struct.Struct("<" + fmt).pack
            vals = b"".join(pack(*v) for v in values)
            accessors.append(
                dict(
                    bufferView=view(vals, 34963 if kind == "SCALAR" else 34962),
                    componentType=ct,
                    count=len(values),
                    type=kind,
                    **extra,
                )
            )
            return len(accessors) - 1

        images = []
        materials = []
        primitives = []
        for i, (name, part) in enumerate(self.parts.items()):
            images.append(
                {
                    "name": name,
                    "mimeType": "image/png",
                    "bufferView": view(textures[name]),
                }
            )
            material = {
                "name": name,
                "doubleSided": True,
                "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": i},
                    "metallicFactor": 0,
                    "roughnessFactor": 0.8,
                },
            }
            if name == "leaves":
                material.update(alphaMode="MASK", alphaCutoff=0.43)
            materials.append(material)
            pos = attr(
                part.positions,
                "3f",
                "VEC3",
                5126,
                min=list(map(min, zip(*part.positions))),
                max=list(map(max, zip(*part.positions))),
            )
            norm = attr(part.normals, "3f", "VEC3", 5126)
            color = attr(
                [(*c, 255) for c in part.colors], "4B", "VEC4", 5121, normalized=True
            )
            uv = attr(part.uvs, "2f", "VEC2", 5126)
            use_short = len(part.positions) <= 65535
            indices = attr(
                [(v,) for v in part.indices],
                "H" if use_short else "I",
                "SCALAR",
                5123 if use_short else 5125,
            )
            primitives.append(
                {
                    "attributes": {
                        "POSITION": pos,
                        "NORMAL": norm,
                        "TEXCOORD_0": uv,
                        "COLOR_0": color,
                    },
                    "indices": indices,
                    "material": i,
                }
            )
        document = {
            "asset": {"version": "2.0", "generator": "Stormbell shrine workshop"},
            "scene": 0,
            "scenes": [{"nodes": [0]}],
            "nodes": [{"name": path.stem, "mesh": 0}],
            "meshes": [{"primitives": primitives}],
            "buffers": [{"byteLength": len(binary)}],
            "bufferViews": views,
            "accessors": accessors,
            "images": images,
            "textures": [{"source": i, "sampler": 0} for i in range(len(images))],
            "samplers": [
                {"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}
            ],
            "materials": materials,
        }
        js = json.dumps(document, separators=(",", ":")).encode()
        js += b" " * (-len(js) % 4)
        binary.extend(b"\0" * (-len(binary) % 4))
        chunks = (
            struct.pack("<I4s", len(js), b"JSON")
            + js
            + struct.pack("<I4s", len(binary), b"BIN\0")
            + binary
        )
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, len(chunks) + 12) + chunks)
