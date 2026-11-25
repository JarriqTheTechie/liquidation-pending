"""Original four-frame ink and light effects, drawn at double resolution."""
# mypy: disable-error-code="import-not-found"

from math import cos, pi, sin, tau
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "assets" / "effects"
N = 384


def streak(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    angle: float,
    length: float,
    width: float,
    color: tuple[int, int, int, int],
) -> None:
    dx, dy = cos(angle), sin(angle)
    draw.polygon(
        [
            (x, y),
            (x + dx * length * 0.27 - dy * width, y + dy * length * 0.27 + dx * width),
            (x + dx * length, y + dy * length),
            (
                x + dx * length * 0.21 + dy * width * 0.65,
                y + dy * length * 0.21 - dx * width * 0.65,
            ),
        ],
        fill=color,
    )


def cel(name: str, frame: int) -> Image.Image:
    r = Random(9307)
    t = (frame + 0.5) / 4
    im = Image.new("RGBA", (N, N))
    p = ImageDraw.Draw(im)
    cool = (166, 241, 255, 235)
    gold = (255, 191, 83, 242)
    white = (255, 251, 216, 255)
    if name == "blade_arc":
        for j in range(4):
            outside = []
            inside = []
            for k in range(64):
                u = k / 63
                a = (-0.93 + t * 0.31 + u * (1.45 - t * 0.32)) * pi
                radius = 144 + j * 5
                thick = (2 if j else 15) * sin(pi * u) ** 0.7 * (1.16 - t * 0.5)
                outside.append((192 + cos(a) * radius, 192 + sin(a) * radius * 0.72))
                inside.append(
                    (
                        192 + cos(a) * (radius - thick),
                        192 + sin(a) * (radius - thick) * 0.72,
                    )
                )
            p.polygon(
                outside + inside[::-1],
                fill=white if not j else (112, 213, 251, max(20, 155 - j * 27)),
            )
    elif name in ("parry_star", "steel_contact", "posture_break"):
        count = {"parry_star": 28, "steel_contact": 15, "posture_break": 24}[name]
        for j in range(count):
            a = r.random() * tau
            dist = (t**1.4) * r.uniform(35, 159)
            length = (1.0 - t * 0.55) * r.uniform(21, 103)
            if name == "steel_contact":
                a = round(a / (pi / 4)) * (pi / 4) + r.uniform(-0.18, 0.18)
                length *= 0.72
            if name == "posture_break":
                a = (
                    (1 if j % 2 else -1) * 0.58
                    + r.choice((0, pi))
                    + r.uniform(-0.4, 0.4)
                )
            streak(
                p,
                192 + cos(a) * dist,
                192 + sin(a) * dist,
                a,
                length,
                r.uniform(1.6, 6.2) * (1 - t * 0.4),
                (
                    white
                    if j % 4 == 0
                    else (cool if name == "parry_star" and j % 2 else gold)
                ),
            )
        if frame < 2:
            for a in (0, pi * 0.5, pi, pi * 1.5):
                streak(
                    p,
                    192,
                    192,
                    a,
                    (134 if name == "parry_star" else 60) * (1 - t),
                    5 * (1 - t),
                    white,
                )
    elif name in ("shock_seal", "bell_wave"):
        radius = 103 + frame * 18
        for i in range(3):
            rad = radius - i * 7
            box = (192 - rad, 192 - rad, 192 + rad, 192 + rad)
            color = gold if name == "bell_wave" else cool
            p.arc(box, 18 + i * 13, 169 + i * 8, fill=color, width=4 - i)
            p.arc(box, 191 + i * 8, 347 + i * 8, fill=color, width=4 - i)
        for j in range(12):
            a = j * tau / 12 + t * 0.2
            streak(
                p,
                192 + cos(a) * radius,
                192 + sin(a) * radius,
                a + 0.25,
                12 if j % 3 else 33,
                2,
                white,
            )
    elif name == "thunderbolt":
        # Forks share a main channel. Its afterimage breaks into cold filaments.
        spine = [
            (238, -9),
            (211, 46),
            (227, 72),
            (167, 142),
            (191, 136),
            (152, 208),
            (174, 200),
            (145, 258),
            (162, 253),
            (189, 367),
        ]
        branches = [
            [(211, 46), (265, 80), (253, 83), (295, 122), (307, 156)],
            [(167, 142), (112, 148), (122, 159), (86, 176), (65, 203)],
            [(152, 208), (192, 234), (202, 232), (230, 262), (247, 281)],
            [(145, 258), (114, 282), (124, 283), (97, 318)],
        ]
        for j, path in enumerate([spine, *branches]):
            if frame == 3 and j in (1, 3):
                continue
            channel = [
                (x + (r.randrange(-4, 5) if i and frame else 0), y)
                for i, (x, y) in enumerate(path)
            ]
            power = (1, 0.87, 0.57, 0.24)[frame] * (1 if not j else 0.68)
            weight = (7 if not j else 3) * (1.1 - t * 0.55)
            p.line(
                channel,
                fill=(63, 137, 255, int(power * 152)),
                width=round(weight * 2.9),
                joint="curve",
            )
            p.line(
                channel,
                fill=(137, 224, 255, int(power * 250)),
                width=round(weight * 1.6),
                joint="curve",
            )
            p.line(
                channel,
                fill=(254, 255, 236, int(power * 255)),
                width=max(1, round(weight * 0.66)),
            )
        for j in range(19):
            a = pi * r.uniform(1.02, 1.98)
            streak(
                p,
                189,
                368,
                a,
                r.uniform(16, 63) * (1 - t * 0.6),
                r.uniform(1, 3),
                (192, 247, 255, round(240 * (1 - t))),
            )
    elif name == "rain":
        for _ in range(36):
            drop_x = r.randrange(55, 400)
            drop_y = ((r.randrange(-100, 390) + frame * 81) % 450) - 30
            length = r.uniform(15, 62)
            p.line(
                [(drop_x, drop_y), (drop_x - length * 0.27, drop_y + length)],
                fill=(202, 223, 242, r.randrange(56, 144)),
                width=r.choice((1, 2)),
            )
    elif name == "paper":
        for j in range(5):
            a = r.random() * tau
            x = 181 + cos(a) * (52 + j * 17) + frame * 4
            y = 175 + sin(a) * (50 + j * 20) + frame * 7
            w = 8 + abs(cos(a + t * pi)) * 8
            p.polygon(
                [(x - w, y - 9), (x + 3, y - 15), (x + w, y + 7), (x + 2, y + 12)],
                fill=(242, 222, 176, 210),
            )
            p.line(
                [(x - w, y - 9), (x + 2, y + 12)], fill=(156, 134, 112, 190), width=2
            )
    if name not in ("rain", "paper"):
        glow = im.filter(ImageFilter.GaussianBlur(6))
        glow.putalpha(glow.getchannel("A").point(lambda a: int(0.53 * a)))
        glow.alpha_composite(im)
        im = glow
    return im.resize((192, 192), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for effect in (
        "blade_arc",
        "parry_star",
        "steel_contact",
        "posture_break",
        "shock_seal",
        "bell_wave",
        "rain",
        "paper",
    ):
        sheet = Image.new("RGBA", (192 * 4, 384 if effect == "shock_seal" else 192))
        for frame in range(4):
            sheet.paste(cel(effect, frame), (frame * 192, 0))
            if effect == "shock_seal":
                sheet.paste(cel("thunderbolt", frame), (frame * 192, 192))
        sheet.save(OUT / (effect + ".png"), optimize=True)
