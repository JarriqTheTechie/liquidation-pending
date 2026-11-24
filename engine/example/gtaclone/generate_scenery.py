"""Bake South Quay's neighborhoods, skyline and street furniture in world space."""

from __future__ import annotations

import importlib
import math
import random
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from .district_lots import AVENUES, LOT_OFFSETS, SIGNAL_CORNERS, building_at
    from .generate_assets import Part
else:
    Part = importlib.import_module("generate_assets").Part
    plan = importlib.import_module("district_lots")
    AVENUES, LOT_OFFSETS = plan.AVENUES, plan.LOT_OFFSETS
    SIGNAL_CORNERS, building_at = plan.SIGNAL_CORNERS, plan.building_at

if TYPE_CHECKING:
    from .generate_district import Canvas

type Point = tuple[float, float, float]
type RGB = tuple[int, int, int]

WHITE_UV = (0.99, 0.99)
MAGENTA = (239, 86, 188)
CYAN = (89, 219, 234)
AMBER = (255, 194, 122)


def _solid(part: Part, x: float, y: float, z: float, w: float, h: float, d: float, color: RGB) -> None:
    first = len(part.uvs)
    part.box((x, y, z), (w, h, d), color)
    part.uvs[first:] = [WHITE_UV] * (len(part.uvs) - first)


def _post(part: Part, x: float, z: float, y0: float, y1: float, radius: float, tip: float, color: RGB) -> None:
    first = len(part.uvs)
    part.post(x, z, y0, y1, radius, tip, color, 12)
    part.uvs[first:] = [WHITE_UV] * (len(part.uvs) - first)


def _beam(part: Part, start: Point, end: Point, width: float, color: RGB) -> None:
    """Connect points with a four-sided girder, including sloping bridge cables."""
    ax, ay, az = start
    bx, by, bz = end
    dx, dy, dz = bx - ax, by - ay, bz - az
    horiz, length = math.hypot(dx, dz), math.hypot(dx, dy, dz)
    if horiz < 0.001:
        _solid(part, ax, (ay + by) / 2, az, width, length, width, color)
        return
    ux, uz = -dz / horiz, dx / horiz
    vx, vy, vz = -dx * dy / (horiz * length), horiz / length, -dz * dy / (horiz * length)
    rings = [
        [
            (x + width * (i * ux + j * vx) / 2, y + width * j * vy / 2, z + width * (i * uz + j * vz) / 2)
            for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]
        for x, y, z in (start, end)
    ]
    first = len(part.uvs)
    for a in range(4):
        b = (a + 1) % 4
        part.face([rings[0][a], rings[0][b], rings[1][b], rings[1][a]], color=color)
    part.uvs[first:] = [WHITE_UV] * (len(part.uvs) - first)


def _facades(atlas: Canvas) -> None:
    """Four repeatable, multi-floor office facades, including occupied and dark windows."""
    rng = random.Random(414)
    for k, (body, glass) in enumerate(
        (
            ((53, 55, 78), (53, 81, 102)),
            ((73, 58, 80), (66, 78, 109)),
            ((53, 64, 83), (44, 89, 105)),
            ((91, 74, 85), (64, 79, 98)),
        )
    ):
        left = k * 128
        atlas.rect(left, 256, 128, 128, body)
        for row in range(8):
            y = 256 + row * 16
            atlas.rect(left, y + 14, 128, 2, (41, 42, 65))
            atlas.rect(left, y + 1, 128, 1, (109, 99, 117))
            occupied = rng.random() < 0.38
            for col in range(8):
                x = left + col * 16
                lit = rng.random() < (0.53 if occupied else 0.13)
                color = (
                    rng.choice(((230, 167, 119), (255, 211, 155), (155, 199, 203), (182, 151, 168)))
                    if lit
                    else glass
                )
                atlas.rect(x + 2, y + 3, 12, 10, color)
                atlas.rect(x + 8, y + 3, 1, 10, body)
                if lit and rng.random() < 0.6:
                    atlas.rect(
                        x + 2,
                        y + 3,
                        12,
                        rng.randint(1, 4),
                        (color[0] * 2 // 3, color[1] * 2 // 3, color[2] * 2 // 3),
                    )
                elif not lit:
                    atlas.rect(x + 2, y + 4, 12, 2, (glass[0] + 11, glass[1] + 11, glass[2] + 11))
        if k == 1 or k == 3:
            for x in range(left, left + 128, 32):
                atlas.rect(x, 256, 2, 128, (117, 100, 118))
        if k == 1:
            # Narrow vertical ribs dominate the terracotta bank buildings.
            for x in range(left, left + 128, 16):
                atlas.rect(x, 256, 3, 128, (149, 112, 117))
                atlas.rect(x + 3, 256, 2, 128, (84, 66, 81))
        elif k == 2:
            # A continuous curtain wall collects a gradient of reflected sky.
            for row in range(8):
                atlas.rect(left, 270 + 16 * row, 128, 2, (58, 99, 125))
            for x in range(left, left + 128, 32):
                atlas.rect(x, 256, 2, 128, (116, 153, 170))
        elif k == 3:
            for row in range(4):
                y = 256 + row * 32
                atlas.rect(left, y + 15, 128, 7, (136, 104, 106))
                atlas.rect(left, y + 16, 128, 1, (181, 144, 133))


def _tower(
    part: Part,
    x: float,
    z: float,
    base: float,
    w: float,
    d: float,
    h: float,
    bevel: float,
    slot: int,
    tint: RGB,
    *,
    curved: bool = False,
) -> None:
    """Extrude a chamfered floor plate. Each UV island covers a bank of windows."""
    corners = [
        (-w / 2 + bevel, -d / 2),
        (w / 2 - bevel, -d / 2),
        (w / 2, -d / 2 + bevel),
        (w / 2, d / 2 - bevel),
        (w / 2 - bevel, d / 2),
        (-w / 2 + bevel, d / 2),
        (-w / 2, d / 2 - bevel),
        (-w / 2, -d / 2 + bevel),
    ]
    if curved:
        corners = [(w / 2 * math.cos(j * math.tau / 16), d / 2 * math.sin(j * math.tau / 16)) for j in range(16)]
    top = base + h
    for j, (px, pz) in enumerate(corners):
        qx, qz = corners[(j + 1) % len(corners)]
        dx, dz = qx - px, qz - pz
        length = math.hypot(dx, dz)
        if length < 0.02:
            continue
        # Surface toward the western sunset catches softer, warmer light.
        sun = 0.5 + 0.5 * (dx * 0.44 - dz * 0.90) / length
        shade = (
            int(tint[0] * (0.73 + 0.27 * sun)),
            int(tint[1] * (0.79 + 0.21 * sun)),
            int(tint[2] * (0.91 + 0.09 * sun)),
        )
        cols, rows = max(1, round(length / 10)), max(1, round(h / 13))
        u0, u1 = ((slot * 128 + 0.6) / 512, (slot * 128 + 127.4) / 512)
        # A narrow bevel uses one window column instead of eight squeezed bays.
        u1 = min(u1, u0 + max(1, round(length / cols)) * 12.5 / 512)
        for i in range(cols):
            ax, az = x + px + dx * i / cols, z + pz + dz * i / cols
            bx, bz = x + px + dx * (i + 1) / cols, z + pz + dz * (i + 1) / cols
            for level in range(rows):
                y0, y1 = base + h * level / rows, base + h * (level + 1) / rows
                part.face([(ax, y1, az), (bx, y1, bz), (bx, y0, bz), (ax, y0, az)], color=shade)
                part.uvs[-4:] = [(u0, 256.6 / 512), (u1, 256.6 / 512), (u1, 383.4 / 512), (u0, 383.4 / 512)]
                part.colors[-4:] = [(*shade, 255)] * 4
    part.face([(x + px, top, z + pz) for px, pz in reversed(corners)], color=(111, 95, 117))
    part.uvs[-len(corners) :] = [WHITE_UV] * len(corners)


def _downtown(part: Part, lights: Part) -> None:
    # The north avenue terminates in a stepped beacon, framed by two closer
    # shoulders. Moving across the quay reveals the towers behind each other.
    buildings = [
        (-38, 63, 16, 11, 19),
        (-24, 68, 11, 14, 29),
        (-13, 73, 9, 9, 36),
        (13, 69, 11, 11, 32),
        (28, 70, 14, 11, 23),
        (46, 61, 18, 10, 14),
        (3, 94, 12, 15, 47),
        (21, 98, 13, 12, 45),
        (-31, 98, 14, 15, 40),
        (-48, 85, 12, 16, 33),
        (58, 87, 15, 13, 41),
        (-72, 46, 15, 15, 28),
        (-68, 25, 9, 13, 34),
        (-77, 7, 12, 14, 21),
        (-90, -7, 13, 11, 40),
        (-69, -29, 13, 11, 23),
        (-77, -52, 13, 16, 27),
        (-106, 30, 13, 17, 42),
        (-104, -36, 18, 12, 36),
        (-54, -75, 13, 12, 33),
        (-32, -68, 15, 13, 24),
        (-11, -76, 12, 13, 32),
        (12, -70, 17, 15, 24),
        (31, -80, 12, 18, 36),
        (54, -73, 14, 12, 27),
        (0, -101, 12, 11, 43),
        (34, -108, 16, 15, 40),
        (88, -51, 17, 15, 22),
        (84, -22, 18, 11, 18),
        (96, 1, 15, 17, 35),
        (91, 28, 15, 13, 28),
        (116, 18, 11, 10, 40),
        (112, -36, 11, 14, 33),
    ]
    for i, (x, z, w, d, h) in enumerate(buildings):
        ledge = (103, 97, 123)
        # Independent quays leave visible strips of water between city blocks.
        _solid(part, x, -1.25, z, w + 3.8, 2.3, d + 4.4, (86, 81, 101))
        _solid(part, x, -0.02, z, w + 4, 0.29, d + 4.6, (163, 134, 141))
        base = 0.13
        podium_h = 3.2 + (i % 3) * 1.15
        _tower(part, x, z, base, w + 1.8, d + 1.4, podium_h, 0.65, (i + 1) % 4, (201, 188, 208))
        base += podium_h
        far = math.hypot(x, z) > 91
        tint = (222, 201, 221) if far else (249, 226, 235)
        skin = i % 4
        round_tower = i in (1, 7, 16, 20, 29)
        _tower(part, x, z, base, w, d, h, 0.6 if i % 3 else 1.7, skin, tint, curved=round_tower)
        if round_tower:
            _tower(part, x, z, base + h, w * 0.92, d * 0.92, 1.35, 0.3, 2, tint, curved=True)
        else:
            _solid(part, x, base + h + 0.16, z, w - 0.4, 0.35, d - 0.35, ledge)
        if i % 3 != 1:
            crown = h * (0.12 if i != 6 else 0.28)
            _tower(part, x, z, base + h + 0.31, w * 0.69, d * 0.72, crown, 0.55, skin, tint)
            peak = base + h + 0.31 + crown
            _solid(part, x, peak + 0.12, z, w * 0.71, 0.30, d * 0.74, ledge)
        else:
            peak = base + h + 0.33
        _solid(part, x, peak + 0.9, z, w * 0.33, 1.8, d * 0.39, (101, 96, 120))
        if i % 4 == 0 or i == 6:
            _post(part, x, z, peak + 1.8, peak + 5.5, 0.13, 0.07, (178, 156, 173))
            _solid(lights, x, peak + 5.55, z, 0.16, 0.14, 0.16, (255, 124, 117))
        if i in (2, 3, 6, 7, 13, 22, 28):
            glow = CYAN if i in (2, 6, 22, 28) else MAGENTA
            front = -1 if z > 0 else 1
            for edge in (-0.34, 0.34):
                facade = d / 2 * (math.sqrt(1 - (edge * 2) ** 2) if round_tower else 1)
                front_z = z + front * facade
                _solid(part, x + edge * w, base + h * 0.57, front_z, 0.55, h * 0.87, 0.52, ledge)
                _solid(lights, x + edge * w, base + h * 0.57, front_z + front * 0.31, 0.29, h * 0.86, 0.16, glow)
            _solid(lights, x, base + h + 0.23, z - d / 2 - 0.02, w - 0.85, 0.20, 0.20, glow)
        if i in (6, 13, 22):
            # Recessed architectural fins extend beyond the mechanical crown.
            for sx in (-1, 1):
                _solid(part, x + sx * w * 0.22, peak + 2, z, w * 0.07, 4.4, d * 0.35, ledge)
                _solid(lights, x + sx * w * 0.22, peak + 4.25, z, w * 0.073, 0.12, d * 0.35, AMBER)


def _bridge(part: Part, lights: Part) -> None:
    """A cable-stayed crossing beyond the seawall, in front of the north skyline."""
    z = 62.3
    _solid(part, 0, 4.35, z, 123, 1.1, 3.3, (99, 96, 120))
    for side in (-1, 1):
        _solid(part, 0, 5.11, z + side * 1.51, 123, 0.50, 0.31, (151, 136, 150))
    for x in (-28, 28):
        _solid(part, x, 0.84, z, 2.1, 4.4, 3.2, (100, 100, 117))
        for side in (-1, 1):
            origin = (x, 16.8, z + side * 0.31)
            _beam(part, (x, 4.9, z + side * 1.8), origin, 0.54, (159, 141, 153))
            for reach in (-17, -11, -6, 6, 11, 17):
                _beam(part, origin, (x + reach, 5.25, z + side * 1.48), 0.085, (187, 158, 171))
        _solid(lights, x, 16.98, z, 0.27, 0.20, 0.72, AMBER)
    for x in range(-56, 60, 7):
        _solid(lights, x, 5.31, z - 1.67, 0.42, 0.14, 0.1, (237, 177, 128))


def _corona(batch: Part, center: Point, radius: float, color: RGB, direction: Point) -> None:
    """Pack a light into four vertices. UVs are physical offsets used by the billboard shader."""
    x, y, z = center
    corners = [(-radius, radius), (radius, radius), (radius, -radius), (-radius, -radius)]
    # Span all three axes so the ordinary mesh bounds cover the camera-facing
    # sprite on every viewing angle. The shader recovers the common center.
    batch.face([(x+u, y+v, z+u) for u, v in corners])
    batch.uvs[-4:] = corners
    dx, dy, dz = direction
    batch.normals[-4:] = [(dx, dy, -dz)] * 4  # glTF uses the reflected Z axis.
    batch.colors[-4:] = [(*color, 255)] * 4


def _street_details(street: Part, lights: Part, coronas: Part) -> None:
    for a, x0 in enumerate(AVENUES[:-1]):
        for b, z0 in enumerate(AVENUES[:-1]):
            _solid(lights, x0 + 4.25, 5.045, z0 + 6.24, 0.145, 0.075, 0.30, (255, 225, 175))
            _corona(coronas, (x0+4.25, 4.995, z0+6.24), .70, (255,175,99), (0,-1,0))
            for i, (dx, dz) in enumerate(LOT_OFFSETS):
                building = building_at(a, b, i)
                if building is None:
                    continue
                x, z = x0 + dx, z0 + dz
                y = building.height * building.height_scale
                # The baked structures sit on the actual upper surface of each
                # scaled playable lot. All projecting fixtures clear the sidewalk.
                if building.name == "building_brick" and (a + b + i) % 2 == 0:
                    _solid(street, x - 0.8, y + 0.36, z + 0.4, 1.45, 0.74, 1.3, (83, 70, 76))
                    _post(street, x - 0.8, z + 0.4, y + 0.7, y + 2.17, 0.77, 0.77, (137, 93, 76))
                    _post(street, x - 0.8, z + 0.4, y + 2.17, y + 2.63, 0.85, 0.07, (97, 85, 96))
                    for level in (0.92, 1.62, 2.02):
                        _post(street, x - 0.8, z + 0.4, y + level, y + level + 0.05, 0.79, 0.79, (73, 62, 71))
                elif building.name == "building_tower":
                    _solid(street, x - 0.35, y + 0.55, z, 2.0, 1.12, 1.45, (139, 122, 121))
                    _solid(street, x - 0.35, y + 1.17, z, 2.16, 0.18, 1.56, (109, 101, 105))
                    _post(street, x + 0.6, z - 0.6, y, y + 2.15, 0.055, 0.035, (163, 142, 138))
                elif building.name in ("building_concrete", "building_diner", "building_pizzeria"):
                    for j in range(2):
                        _solid(street, x - 0.8 + j * 1.1, y + 0.20, z + 0.65, 0.86, 0.42, 0.76, (134, 121, 119))
                    if (a + b + i) % 2 == 0:
                        direction = -1 if dx == 8 else 1
                        edge = x + direction * (building.width / 2 + 0.19)
                        glow = (
                            CYAN
                            if building.name == "building_concrete"
                            else MAGENTA
                            if building.name == "building_diner"
                            else AMBER
                        )
                        _solid(street, edge, 3.02, z, 0.47, 0.32, building.depth * 0.82, (73, 54, 73))
                        _solid(lights, edge + direction * 0.24, 3.02, z, 0.035, 0.074, building.depth * 0.80, glow)


def _signals(street: Part, lights: Part, coronas: Part) -> None:
    for x, z in SIGNAL_CORNERS:
        direction = -1 if x > 0 and x < 10 else 1
        metal = (99, 99, 107)
        _post(street, x, z, 0, 0.29, 0.19, 0.13, (122, 116, 120))
        _post(street, x, z, 0.28, 5.10, 0.094, 0.066, metal)
        _beam(street, (x, 4.72, z), (x + 0.52 * direction, 5.28, z), 0.11, metal)
        _beam(street, (x + 0.52 * direction, 5.28, z), (x + 2.85 * direction, 5.28, z), 0.11, metal)
        for reach in (1.1, 2.68):
            hx = x + reach * direction
            _solid(street, hx, 4.85, z, 0.31, 0.81, 0.28, (112, 89, 64))
            for k in range(3):
                ly = 5.10 - k * 0.23
                _solid(street, hx, ly + 0.10, z - 0.19, 0.25, 0.05, 0.25, (58, 50, 57))
                lamp = (
                    (255, 99, 79)
                    if direction == 1 and k == 0
                    else (111, 247, 181)
                    if direction == -1 and k == 2
                    else (53, 49, 51)
                )
                for sign in (-1, 1):
                    if lamp != (53, 49, 51):
                        _corona(coronas, (hx, ly, z+sign*.17), .37, lamp, (0,0,sign))
                    points = [
                        (
                            hx + 0.086 * math.cos(n * math.tau / 12),
                            ly + 0.086 * math.sin(n * math.tau / 12),
                            z + sign * 0.147,
                        )
                        for n in range(12)
                    ]
                    lights.face(points, color=lamp)
                    lights.uvs[-12:] = [WHITE_UV] * 12
                    lights.colors[-12:] = [(*lamp, 255)] * 12


def _blades(street: Part, lights: Part, atlas: Canvas) -> None:
    # Painted letter faces are separate from the backing, readable from either
    # end of the avenue. Width and separation avoid depth fighting at distance.
    labels = ("HOTEL", "CAFE", "CLUB")
    colors = (CYAN, AMBER, MAGENTA)
    for n, word in enumerate(labels):
        start = n * 96
        atlas.rect(start, 385, 84, 126, (44, 31, 61))
        atlas.rect(start + 2, 387, 80, 122, colors[n])
        atlas.rect(start + 5, 390, 74, 116, (46, 35, 61))
        # Tall commercial blade signs use stacked capitals.
        glyphs = {
            "H": "1111111f111111",
            "O": "0e11111111110e",
            "T": "1f040404040404",
            "E": "1f10101e10101f",
            "L": "1010101010101f",
            "C": "0f10101010100f",
            "A": "0e11111f111111",
            "F": "1f10101e101010",
            "U": "1111111111110e",
            "B": "1e11111e11111e",
        }
        for line, letter in enumerate(word):
            for row, mask in enumerate(bytes.fromhex(glyphs[letter])):
                for col in range(5):
                    if mask & (16 >> col):
                        atlas.rect(start + 26 + col * 6, 396 + line * 21 + row * 2, 5, 2, colors[n])
    # Chosen along different streets, with the first pair framing the opening view.
    for x, z, facet, label, top in (
        (8, -8, -1, 0, 7.4),
        (-8, -16, 1, 1, 6.1),
        (-8, 16, 1, 2, 9.8),
        (8, 32, -1, 1, 5.5),
        (-32, 32, -1, 2, 6.8),
        (32, -32, -1, 1, 5.9),
    ):
        bx = x + facet * 3.9
        y = top - 1.5
        _solid(street, bx, y, z, 1, 3, 0.24, (43, 33, 57))
        for dy in (-0.9, 0.92):
            _solid(street, bx - facet * 0.50, y + dy, z, 0.85, 0.11, 0.13, (88, 68, 81))
        u0, u1 = (label * 96 + 0.65) / 512, (label * 96 + 83.35) / 512
        for side in (-1, 1):
            plane_z = z + side * 0.15
            half = 0.48 * (-side)
            lights.face(
                [
                    (bx - half, y + 1.45, plane_z),
                    (bx + half, y + 1.45, plane_z),
                    (bx + half, y - 1.45, plane_z),
                    (bx - half, y - 1.45, plane_z),
                ]
            )
            lights.uvs[-4:] = [(u0, 385.65 / 512), (u1, 385.65 / 512), (u1, 510.35 / 512), (u0, 510.35 / 512)]
            lights.colors[-4:] = [(255, 255, 255, 255)] * 4


def build_scenery(atlas: Canvas) -> list[Part]:
    _facades(atlas)
    towers, street, lights = Part("skyline"), Part("street_fixtures"), Part("neon")
    coronas = Part("light_coronas")
    _downtown(towers, lights)
    _bridge(towers, lights)
    _street_details(street, lights, coronas)
    _signals(street, lights, coronas)
    _blades(street, lights, atlas)
    return [towers, street, lights, coronas]
