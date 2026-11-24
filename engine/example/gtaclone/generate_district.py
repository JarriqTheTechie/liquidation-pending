"""Bake Port Calder's waterfront, printed signs, horizon panorama and sound cues."""
from __future__ import annotations

import importlib
import math
from pathlib import Path
import random
import struct
from typing import TYPE_CHECKING
import wave
import zlib

if TYPE_CHECKING or __package__:
    from .generate_assets import Part, export_glb
    from .generate_scenery import build_scenery
else:
    kit = importlib.import_module("generate_assets")
    Part, export_glb = kit.Part, kit.export_glb
    build_scenery = importlib.import_module("generate_scenery").build_scenery

RGB = tuple[int, int, int]
Point = tuple[float, float, float]


class Canvas:
    def __init__(self, width: int, height: int, background: RGB):
        self.width = width
        self.height = height
        self.data = bytearray(bytes(background) * (width * height))

    def rect(self, x: int, y: int, w: int, h: int, color: RGB) -> None:
        left, right = max(0, x), min(self.width, x + w)
        if right <= left:
            return
        row = bytes(color) * (right - left)
        for j in range(max(0, y), min(self.height, y + h)):
            start = (j * self.width + left) * 3
            self.data[start:start + len(row)] = row

    def png(self) -> bytes:
        def chunk(tag: bytes, payload: bytes) -> bytes:
            return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload))
        stride = self.width * 3
        scanlines = b"".join(b"\0" + self.data[i:i + stride] for i in range(0, len(self.data), stride))
        header = struct.pack(">2I5B", self.width, self.height, 8, 2, 0, 0, 0)
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(scanlines)) + chunk(b"IEND", b"")


def _sky() -> Canvas:
    # The panorama carries only the sky and remote coastal haze. Every building
    # over the harbor has world-space geometry and its own motion parallax.
    sky = Canvas(1536, 384, (100, 96, 130))
    rng = random.Random(455)
    field = [[rng.random() for _ in range(64)] for _ in range(48)]

    def cloud(u: float, v: float) -> float:
        ix, iy = math.floor(u), math.floor(v)
        fx, fy = u - ix, v - iy
        fx, fy = fx*fx*(3-2*fx), fy*fy*(3-2*fy)
        top = field[iy%48][ix%64]*(1-fx) + field[iy%48][(ix+1)%64]*fx
        bot = field[(iy+1)%48][ix%64]*(1-fx) + field[(iy+1)%48][(ix+1)%64]*fx
        return top*(1-fy) + bot*fy

    # Heading is measured from +Z. The cylinder starts at -Z, so the WSW
    # sunset is at azimuth -64 degrees in its texture coordinates.
    sun_angle = math.radians(-64)
    headings = [math.tau*x/sky.width for x in range(sky.width)]
    warmth = [max(0., math.cos(a-sun_angle))**3 for a in headings]
    angles = [math.atan2(math.sin(a-sun_angle), math.cos(a-sun_angle)) for a in headings]
    for y in range(sky.height):
        elev = math.atan2(220-285*y/(sky.height-1), 240)
        e = max(0., min(1., elev/.73))
        fade = e**.74
        for x in range(sky.width):
            west, angle = warmth[x], angles[x]
            horizon = (191+59*west, 144+24*west, 188-48*west)
            zenith = (52+19*west, 61-3*west, 115+5*west)
            rgb = [low + (high-low)*fade for low, high in zip(horizon, zenith)]
            # Seamless wind-sheared cloud sheets at several spatial scales.
            u=x/sky.width
            n=cloud(8*u+2.8*e, 12*e+.3)
            n=.53*n+.31*cloud(16*u+3*n, 36*e+1.7*n)+.16*cloud(64*u+4*n, 97*e)
            density=max(0.,min(1.,(n-.48)*5.5))*min(1.,max(0.,e*15))
            glow=math.exp(-((angle/.64)**2 + ((elev-.15)/.16)**2))
            if density:
                undershine=max(0.,1-abs(n-.57)*9)*west
                cloud_rgb=(99+103*undershine,89+32*undershine,143+8*undershine)
                rgb=[v+(c-v)*density*.80 for v,c in zip(rgb,cloud_rgb)]
            sun_distance=math.hypot(angle*math.cos(elev), elev-.14)
            disc=min(1.,max(0.,(.036-sun_distance)*600))
            for ch, sun in enumerate((255,224,173)):
                rgb[ch]+=((255,184,145)[ch]-rgb[ch])*glow*.67
                rgb[ch]+=(sun-rgb[ch])*disc*(1-.72*density)
            if elev<0:
                mist=min(1.,-elev*8.5)
                rgb=[v+(c-v)*mist for v,c in zip(rgb,(126,113,150))]
            dither=rng.uniform(-.72,.72)
            index=3*(x+y*sky.width)
            sky.data[index:index+3]=bytes(max(0,min(255,round(v+dither))) for v in rgb)
    return sky


def _panel(part: Part, points: list[Point], uv: list[tuple[float, float]], color: RGB = (255, 255, 255)) -> None:
    part.face(points, color=color)
    part.uvs[-len(points):] = uv
    part.colors[-len(points):] = [(*color, 255)] * len(points)


def _sky_mesh() -> Part:
    part = Part("sky")
    # This cylinder sits beyond the modeled city even from the outer seawall.
    for i in range(64):
        a, b = math.tau * i / 64, math.tau * (i + 1) / 64
        x, z = 240 * math.sin(a), -240 * math.cos(a)
        xx, zz = 240 * math.sin(b), -240 * math.cos(b)
        _panel(part, [(x, 220, z), (xx, 220, zz), (xx, -65, zz), (x, -65, z)],
               [(i / 64, 0), ((i + 1) / 64, 0), ((i + 1) / 64, 1), (i / 64, 1)])
        _panel(part, [(x, 220, z), (0, 220, 0), (xx, 220, zz)], [(.5, 0)] * 3)
    return part


GLYPHS = {
    "A":"0e11111f111111", "C":"0f10101010100f", "D":"1e11111111111e", "E":"1f10101e10101f",
    "H":"1111111f111111", "L":"1010101010101f", "O":"0e11111111110e", "P":"1e11111e101010",
    "Q":"0e11111115120d", "R":"1e11111e141211", "S":"0f10100e01011e", "T":"1f040404040404",
    "U":"1111111111110e", "Y":"11110a04040404", " ":"00000000000000",
}


def _label(canvas: Canvas, text: str, x: int, y: int, scale: int, color: RGB) -> None:
    for letter in text:
        for row, bits in enumerate(bytes.fromhex(GLYPHS[letter])):
            for col in range(5):
                if bits & (16 >> col):
                    canvas.rect(x + col * scale, y + row * scale, scale, scale, color)
        x += 6 * scale


def _district() -> tuple[list[Part], Canvas]:
    atlas = Canvas(512, 512, (255, 255, 255))
    rng = random.Random(314)
    # The first strip is a waterfront sign; two other patches supply ground and water.
    atlas.rect(0, 0, 512, 96, (26, 61, 74))
    atlas.rect(5, 4, 502, 2, (203, 177, 132))
    atlas.rect(5, 89, 502, 2, (203, 177, 132))
    for j in range(6):
        atlas.rect(14+2*j, 38+j*3, 23-j*3, 3, (121, 211, 203))
    _label(atlas, "SOUTH QUAY", 60, 23, 6, (250, 231, 193))
    _label(atlas, "PORT CALDER", 61, 72, 1, (202, 216, 201))
    for j in range(3):
        atlas.rect(452+j*9,28+j*3,6,36-j*6,(226,173,122))
    atlas.rect(0, 128, 128, 128, (60, 88, 100))
    atlas.rect(128, 128, 128, 128, (122, 116, 110))
    for _ in range(2200):
        x, y = rng.randrange(128), rng.randrange(128, 256)
        t = rng.randint(-12, 12)
        atlas.rect(x, y, min(128 - x, rng.randint(1, 7)), 1, (60 + t, 88 + t, 100 + t))
        atlas.rect(x + 128, y, 1, 1, (122 + t, 116 + t, 110 + t))
    part = Part("quay")
    sea = Part("water")

    def floor(x: float, z: float, w: float, d: float, y: float, water: bool) -> None:
        u = 0 if water else .25
        _panel(sea if water else part, [(x, y, z), (x, y, z + d), (x + w, y, z + d), (x + w, y, z)],
               [(u + .001, .251), (u + .001, .499), (u + .249, .499), (u + .249, .251)])

    for x in range(-132, 132, 12):
        for z in range(-132, 132, 12):
            if abs(x + 6) >= 48 or abs(z + 6) >= 48:
                floor(x, z, 12, 12, -1.45, True)
    for x in range(-52, 52, 8):
        for z in range(-52, 52, 8):
            floor(x, z, 8, 8, -.035, False)

    def box(x: float, y: float, z: float, w: float, h: float, d: float, color: RGB) -> None:
        old = len(part.uvs)
        part.box((x, y, z), (w, h, d), color)
        part.uvs[old:] = [(.99, .99)] * (len(part.uvs) - old)

    for side in (-52, 52):
        box(0, -.18, side, 104.4, 2.45, .46, (108, 104, 102))
        box(side, -.18, 0, .46, 2.45, 104.4, (108, 104, 102))
        for i in range(-48, 49, 8):
            box(i, 1.07, side, .45, .12, .53, (216, 171, 90))
            box(side, 1.07, i, .53, .12, .45, (216, 171, 90))
    for post_x in (-4.55, 4.55):
        box(post_x, 2.65, -19.8, .20, 5.3, .22, (89, 96, 93))
    # Use the printed panel as the front surface. A decal a few centimetres
    # above another solid face flickers at street distances on the D16 buffer.
    for side in (-1, 1):
        z_face=-19.8+side*.14
        left,right=.45+side*3.68,.45-side*3.68
        _panel(part, [(left,5.63,z_face),(right,5.63,z_face),(right,4.54,z_face),(left,4.54,z_face)],
               [(.001, .003), (.998, .003), (.998, .185), (.001, .185)])
    for edge_y in (4.49, 5.67):
        box(.45, edge_y, -19.8, 7.54, .09, .33, (164, 146, 129))
    box(0,4.86,-19.8,9.27,.13,.14,(87,89,96))
    for edge_x in (-3.28,4.18):
        box(edge_x,5.08,-19.8,.09,1.18,.33,(150,139,129))
    for z in (-33, -7, 26):
        # Container gantries on the pier beyond the east seawall.
        box(62, -.64, z, 13, 1.6, 17, (80, 75, 79))
        for x in (58, 66):
            for dz in (-3, 3):
                box(x, 4.8, z + dz, .55, 9.6, .55, (164, 91, 63))
            box(x, 9.5, z + 3, .76, .85, 18, (201, 121, 73))
        box(62, 9.48, z, 8.6, .88, .72, (178, 101, 68))
        box(62, 7.75, z, .07, 3, .07, (65, 67, 75))
    return [part, sea, *build_scenery(atlas)], atlas


def _sounds(output: Path) -> None:
    output.mkdir(exist_ok=True)
    for index, (name, duration) in enumerate((("pulse", .14), ("thud", .18), ("siren", .95),
                                               ("reward", .67), ("ignition", .35))):
        rng = random.Random(index)
        data = bytearray()
        phase = 0.
        for n in range(round(duration * 22050)):
            t = n / 22050
            f = t / duration
            hz = (640 * (1 - f) + 75, 50 + 44 * (1 - f), 380 + 220 * math.sin(t * 8),
                  (392, 494, 587, 784)[min(3, int(f * 4))], 38 + 130 * f)[index]
            phase += math.tau * hz / 22050
            tone = math.sin(phase) + .27 * math.sin(phase * 2)
            if index in (0, 1, 4):
                tone += rng.uniform(-.75, .75) * (1 - f)
            envelope = min(1., 150 * t) * (1 - f) ** (2 if index < 2 else 1)
            data.extend(struct.pack("<h", int(tone * envelope * 5800)))
        with wave.open(str(output / (name + ".wav")), "wb") as stream:
            stream.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
            stream.writeframes(data)


def generate(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    district, atlas = _district()
    for name, parts, canvas in (("district", district, atlas), ("sky", [_sky_mesh()], _sky())):
        png = canvas.png()
        (output / (name + ".png")).write_bytes(png)
        export_glb(output / (name + ".glb"), parts, png, image_name=name)
    _sounds(output / "audio")
