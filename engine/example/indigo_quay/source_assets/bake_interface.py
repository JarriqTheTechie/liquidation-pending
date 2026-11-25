"""Bake the menu painting, letterpress title treatment and contact flipbook. Requires Pillow."""

from math import cos, sin
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .bake_parchment import bake as bake_parchment

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "assets" / "interface"


def bake() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    with Image.open(ROOT / "source_assets/paint/wash_menu.png") as art:
        menu = ImageOps.fit(
            art.convert("RGB"), (1600, 900), method=Image.Resampling.LANCZOS
        )
    shade = Image.new("RGBA", (1600, 900))
    draw = ImageDraw.Draw(shade)
    for x in range(1600):
        strength = 0.64 * max(0.0, 1 - x / 775) ** 0.9
        draw.line((x, 0, x, 899), fill=(9, 23, 40, round(strength * 255)))
    menu.paste(shade, mask=shade.getchannel("A"))
    menu.save(DEST / "closing.png", optimize=True)
    title = Image.new("RGBA", (850, 168))
    draw = ImageDraw.Draw(title)
    font = ImageFont.truetype("georgia.ttf", 116)
    draw.text(
        (17, 9),
        "Indigo Quay",
        font=font,
        stroke_width=2,
        stroke_fill=(19, 35, 43, 143),
        fill=(255, 245, 212),
    )
    draw.line((22, 154, 603, 154), fill=(242, 196, 123, 245), width=2)
    for j in range(3):
        x = 623 + j * 17
        draw.polygon(
            ((x, 154), (x + 5, 150), (x + 10, 154), (x + 5, 158)), fill=(242, 196, 123)
        )
    title.save(DEST / "wordmark.png")
    bake_parchment()
    atlas = Image.new("RGBA", (1024, 768))
    for row in range(3):
        rng = Random(829 + row)
        bits = [
            (rng.uniform(-3.14, 3.14), rng.uniform(20, 108), rng.uniform(4, 25))
            for _ in range(13)
        ]
        for frame in range(4):
            cell = Image.new("RGBA", (256, 256))
            d = ImageDraw.Draw(cell)
            t = (frame + 0.45) / 4
            for angle, radius, length in bits:
                x = 128 + cos(angle) * radius * t
                y = 128 + sin(angle) * radius * t + (44 * t * t if row else 0)
                a = int(240 * (1 - t * 0.83))
                if row == 0:
                    d.line(
                        (
                            x,
                            y,
                            x + cos(angle) * length * (1 - t),
                            y + sin(angle) * length * (1 - t),
                        ),
                        fill=(255, 224, 145, a),
                        width=3,
                    )
                elif row == 1:
                    d.polygon(
                        [
                            (x, y),
                            (x + length * 0.53, y - 4),
                            (x + length * 0.67, y - 1),
                            (x + 4, y + 4),
                        ],
                        fill=(175, 115, 65, a),
                    )
                else:
                    r = 3 + 7 * t
                    d.ellipse(
                        (x - r, y - r * 0.4, x + r, y + r * 0.4),
                        fill=(198, 178, 151, int(a * 0.5)),
                    )
            atlas.paste(cell, (256 * frame, 256 * row))
    atlas.resize((512, 384), Image.Resampling.LANCZOS).save(DEST / "contacts.png")


if __name__ == "__main__":
    bake()
