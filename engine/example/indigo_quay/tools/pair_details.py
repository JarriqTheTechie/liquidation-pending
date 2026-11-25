"""Lay out native-pixel crops from the paired 1080p detail_views captures."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# Coordinates are shared by both captures of each fixed inspection camera.
CHARACTER = (
    ("hair-cuffs", "Ren's hair and collar", (680, 85, 1240, 470)),
    ("hand", "Cuff, thumb and fingers", (690, 230, 1250, 729)),
)
STREET = (
    ("counter", "Fruit counter joinery", (600, 480, 1580, 915)),
    ("canvas", "Market awning and valance", (640, 255, 1620, 690)),
    ("branches", "Waterfront tree forks", (500, 190, 1480, 625)),
    ("coping", "Quay coping stones", (450, 420, 1430, 770)),
    ("frontage", "Shopfront threshold", (380, 390, 1360, 740)),
)


def make_plate(painted: Path, final: Path, output: Path, rows: tuple) -> None:
    panel = rows[0][2][2] - rows[0][2][0]
    header, caption, gutter = 54, 37, 6
    height = header + sum(caption + bottom - top for _, _, (_, top, _, bottom) in rows)
    plate = Image.new("RGB", (panel * 2 + gutter, height), (30, 37, 46))
    draw = ImageDraw.Draw(plate)
    title_font = ImageFont.load_default(size=27)
    label_font = ImageFont.load_default(size=19)
    for x, title in ((0, "Painted base"), (panel + gutter, "Final geometry")):
        draw.text((x + 15, 11), title, font=title_font, fill=(249, 240, 219))

    y = header
    for name, label, box in rows:
        draw.rectangle((0, y, plate.width - 1, y + caption - 1), fill=(45, 54, 64))
        draw.text((15, y + 6), label, font=label_font, fill=(239, 231, 213))
        y += caption
        for x, directory in ((0, painted), (panel + gutter, final)):
            path = directory / f"{name}.jpg"
            with Image.open(path) as frame:
                if frame.size != (1920, 1080):
                    raise ValueError(f"Expected a 1920x1080 detail capture at {path}")
                plate.paste(frame.crop(box), (x, y))
        y += box[3] - box[1]
    plate.save(output, quality=94, subsampling=0, optimize=True)
    print(f"{output.name} ({plate.width} x {plate.height})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("painted", "final", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    make_plate(
        args.painted, args.final, args.output / "character-detail.jpg", CHARACTER
    )
    make_plate(args.painted, args.final, args.output / "street-detail.jpg", STREET)
