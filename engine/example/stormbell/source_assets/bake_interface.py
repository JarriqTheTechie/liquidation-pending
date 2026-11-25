"""Bake the original portrait, end-card and HUD art. Pillow is only used offline."""
# mypy: disable-error-code="import-not-found"

import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

SOURCE = Path(__file__).parent
OUT = SOURCE.parent / "assets" / "interface"
BARLOW = SOURCE.parents[1] / "gtaclone" / "assets"
GOLD = (225, 194, 128, 255)
IVORY = (249, 240, 219, 255)


def serif(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for f in ("georgia.ttf", "DejaVuSerif.ttf", "LiberationSerif-Regular.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def crest(pen: ImageDraw.ImageDraw, x: int, y: int, r: int) -> None:
    for radius in (r, int(r * 0.8)):
        box = (x - radius, y - radius, x + radius, y + radius)
        pen.arc(box, 105, 258, fill=GOLD, width=3)
        pen.arc(box, 282, 434, fill=GOLD, width=3)
    pen.polygon([(x, y - r - 4), (x + 4, y), (x, y + r + 4), (x - 4, y)], fill=IVORY)


def bake() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("courier_portrait", "guardian_portrait"):
        with Image.open(SOURCE / "paint" / (name + ".png")) as im:
            art = ImageOps.fit(
                im.convert("RGBA"), (384, 384), method=Image.Resampling.LANCZOS
            )
        alpha = Image.new("L", art.size)
        ImageDraw.Draw(alpha).polygon(
            [(16, 0), (383, 0), (383, 364), (362, 383), (0, 383), (0, 17)], fill=255
        )
        art.putalpha(alpha)
        art.save(OUT / (name + ".png"), optimize=True)
    with Image.open(SOURCE / "paint/title_paint.png") as im:
        ImageOps.fit(
            im.convert("RGB"), (1920, 1080), method=Image.Resampling.LANCZOS
        ).save(OUT / "summit.png", optimize=True)

    sheet = Image.new("RGBA", (1024, 1024))
    pen = ImageDraw.Draw(sheet)
    # A split bronze ring and fine hand-ruled frame tie the HUD to the bell's cast ornament.
    pen.polygon(
        [(0, 0), (414, 0), (390, 75), (20, 75), (0, 51)], fill=(16, 25, 44, 218)
    )
    pen.line([(4, 2), (411, 2), (401, 28)], fill=(196, 168, 118, 210), width=2)
    pen.line([(12, 66), (394, 66)], fill=(118, 129, 139, 180), width=1)
    crest(pen, 31, 35, 14)
    pen.polygon([(0, 92), (566, 92), (544, 153), (20, 153)], fill=(16, 22, 38, 230))
    pen.line([(7, 93), (560, 93)], fill=GOLD, width=2)
    crest(pen, 24, 120, 10)
    # Transparent typography can sit directly over the live opening vista.
    pen.text(
        (3, 161),
        "Stormbell",
        font=serif(124),
        fill=IVORY,
        stroke_width=1,
        stroke_fill=(43, 45, 56, 200),
    )
    pen.line([(6, 321), (118, 321)], fill=GOLD, width=2)
    crest(pen, 136, 321, 8)
    pen.line([(153, 321), (437, 321)], fill=(186, 154, 98, 185), width=1)
    cx, cy = 620, 46
    for direction in (0, 90, 180, 270):
        pen.arc(
            (cx - 22, cy - 22, cx + 22, cy + 22),
            direction + 8,
            direction + 43,
            fill=(248, 225, 164, 240),
            width=3,
        )
    pen.polygon([(cx, cy - 5), (cx + 4, cy), (cx, cy + 5), (cx - 4, cy)], fill=IVORY)
    # These feathered washes keep pale interface lettering legible against the cloud sea.
    for x in range(512):
        for y in range(80):
            edge = min(1.0, (80 - y) / 10)
            opacity = round(174 * edge * min(1.0, (512 - x) / 130))
            sheet.putpixel((x, 369 + 79 - y), (13, 19, 33, opacity))
            sheet.putpixel((1023 - x, 369 + y), (13, 19, 33, opacity))
    with Image.open(BARLOW / "hud-type.png") as font:
        sheet.alpha_composite(font.convert("RGBA"), (0, 512))
    sheet.save(OUT / "hud.png", optimize=True)
    widths = json.loads((BARLOW / "hud-type-metrics.json").read_text())
    (OUT / "type.json").write_text(json.dumps(widths, separators=(",", ":")) + "\n")
    shutil.copyfile(BARLOW / "HUD-TYPE-LICENSE.txt", OUT / "FONT-LICENSE.txt")


if __name__ == "__main__":
    bake()
