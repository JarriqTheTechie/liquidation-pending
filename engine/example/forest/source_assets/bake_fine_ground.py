"""Bake the authored grass, seedhead, sorrel and bilberry atlas. Offline NumPy and Pillow."""
# mypy: disable-error-code="import-not-found"

from pathlib import Path
from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from .bake_wilderness import cutout_mips

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "assets"
EDGE = 512
RESAMPLE = Image.Resampling.LANCZOS


def _swatch(src: Image.Image, cell: int) -> Image.Image:
    x, y = src.width // 2, src.height // 2
    left, top = (cell % 2) * x, (cell // 2) * y
    part = src.crop((left, top, left + x, top + y)).convert("RGBA")
    box = part.getchannel("A").point(lambda a: 255 if a > 70 else 0).getbbox()
    if box is None or part.getchannel("A").getextrema()[0]:
        raise ValueError("The plant source needs isolated transparent specimens.")
    plant = part.crop(box)
    colors = np.array(plant)
    # Preserve the neutral overcast hue, with a little cooler fill at the grass
    # bases. Near-transparent RGB is ignored when Pillow filters the alpha.
    if cell == 0:
        green = colors[:, :, :3].astype(np.float32)
        green *= np.array([0.89, 1.00, 1.10])
        colors[:, :, :3] = np.uint8(np.clip(green, 0, 255))
    elif cell == 1:
        green = colors[:, :, :3].astype(np.float32)
        green *= np.array([1.07, 1.02, 0.92])
        colors[:, :, :3] = np.uint8(np.clip(green, 0, 255))
    return Image.fromarray(colors)


def _colony(grass: Image.Image, seeds: Image.Image, shade: bool) -> Image.Image:
    dst = Image.new("RGBA", (640, 600))
    plants = [
        (0, 0.68, 0.37, 0.83, False),
        (1, 0.61, 0.59, 0.81, False),
        (0, 0.36, 0.41, 0.92, True),
        (0, 0.40, 0.53, 0.79, True),
        (0, 0.81, 0.42, 0.64, False),
        (0, 0.21, 0.43, 0.56, True),
        (0, 0.55, 0.37, 0.68, False),
        (0, 0.69, 0.33, 0.49, True),
        (0, 0.34, 0.41, 0.50, False),
    ]
    # The bright pasture has a denser, shorter basal layer below the spaced
    # long leaves. Several distinct feet remain legible on ground silhouettes.
    rng = Random(4721 if shade else 9324)
    for _ in range(6 if shade else 20):
        plants.append(
            (
                0,
                rng.uniform(0.14, 0.87),
                rng.uniform(0.26, 0.48),
                rng.uniform(0.25, 0.61),
                rng.random() < 0.5,
            )
        )
    for j, (kind, offset, w, h, mirror) in enumerate(plants):
        source = seeds if kind == 1 and not shade else grass
        blade = ImageOps.mirror(source) if mirror else source
        if shade:
            h *= 0.78 + 0.04 * (j % 3)
        blade = blade.resize((int(w * 640), int(h * 570)), RESAMPLE)
        tint = ImageEnhance.Brightness(blade).enhance(0.72 + (j % 4) * 0.065)
        dst.alpha_composite(
            tint,
            (int(offset * 640 - tint.width / 2), int(554 + 17 * (j % 3) - tint.height)),
        )
    box = dst.getchannel("A").point(lambda a: 255 if a > 35 else 0).getbbox()
    return dst.crop(box)


def _blade_skin(plant: Image.Image, dry: bool) -> Image.Image:
    # Trace the center grass leaf from base toward its tip. Resample its actual
    # color across the ribbon for veins and softly weathered edges. Geometry
    # supplies this cell's outline, width, twist and pointed tip.
    rgba = np.asarray(plant)
    h, w = rgba.shape[:2]
    ys = np.rint(np.linspace(h * 0.80, h * 0.28, 224)).astype(int)
    ridge = float(w) * 0.49
    result = np.empty((len(ys), 64, 4), dtype=np.uint8)
    for j, y in enumerate(ys):
        line = rgba[y, :, 3] > 170
        edges = np.flatnonzero(
            np.diff(np.r_[False, line, False].astype(np.int8))
        ).reshape(-1, 2)
        choices = [(int(u), int(v)) for u, v in edges if v - u >= 2]
        if choices:
            left, right = min(
                choices,
                key=lambda pair: (
                    abs(0.5 * (pair[1] + pair[0]) - ridge)
                    - 0.11 * min(12, pair[1] - pair[0])
                ),
            )
            ridge = 0.5 * (right + left)
            xs = np.clip(
                np.linspace(
                    left + 0.16 * (right - left), right - 1 - 0.16 * (right - left), 64
                ),
                left,
                right - 1,
            )
            rgb = rgba[y, np.rint(xs).astype(int), :3].astype(np.float32)
        elif j:
            result[-1 - j] = result[-j]
            continue
        else:
            rgb = np.tile((105, 121, 70), (64, 1)).astype(np.float32)
        if dry:
            lum = rgb @ np.array((0.31, 0.58, 0.11))
            rgb = np.stack((0.74 * lum + 59, 0.74 * lum + 42, 0.61 * lum + 23), axis=1)
        result[-1 - j, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
        result[-1 - j, :, 3] = 255
    # A thin, overlapping stem can briefly cross the sampled blade. Restore
    # those rows from adjacent leaf tissue while keeping fine lateral veins.
    pixels = result[:, :, :3].astype(np.float32)
    padded = np.pad(pixels, ((4, 4), (0, 0), (0, 0)), mode="edge")
    smooth = np.median(
        np.lib.stride_tricks.sliding_window_view(padded, 9, axis=0), axis=-1
    )
    result[:, :, :3] = np.clip(pixels, smooth - 5, smooth + 5).astype(np.uint8)
    return Image.fromarray(result)


def main() -> None:
    with Image.open(ROOT / "textures/fine_ground/specimens.png") as master:
        specimens = [_swatch(master, i) for i in range(4)]
    grass, seeds = specimens[:2]
    images = [
        *specimens,
        _colony(grass, seeds, False),
        _colony(grass, seeds, True),
        _blade_skin(grass, False),
        _blade_skin(grass, True),
    ]
    atlas = Image.new("RGBA", (EDGE * 4, EDGE * 2))
    tiles = []
    for j, image in enumerate(images):
        tile = Image.new("RGBA", (EDGE, EDGE))
        tile.paste(image.resize((502, 502), RESAMPLE), (5, 5))
        tiles.append(tile)
        atlas.paste(tile, (j % 4 * EDGE, j // 4 * EDGE))
    atlas.save(OUT / "fine_ground.png", compress_level=8)
    cutout_mips(tiles, 4, OUT / "fine_ground_mips.png")
    # A neutral backing makes the tiny negative spaces and bleached seed heads visible.
    proof = Image.new("RGB", (1280, 736), "#253029")
    pen = ImageDraw.Draw(proof)
    font = ImageFont.load_default(size=19)
    pen.text(
        (16, 8),
        "Alderwatch   /   understory cutouts",
        font=ImageFont.load_default(size=28),
        fill="#eeeadd",
    )
    labels = [
        "Hairgrass",
        "Spent panicles",
        "Wood sorrel",
        "Low bilberry",
        "Sunny sward",
        "Shaded sward",
        "Blade pigment",
        "Dry blade pigment",
    ]
    for j, tile in enumerate(tiles):
        x = j % 4 * 320
        y = 54 + j // 4 * 337
        bg = Image.new("RGB", (306, 286), "#9ca391")
        image = tile.resize((282, 282), RESAMPLE)
        bg.paste(image, (12, 2), image.getchannel("A"))
        proof.paste(bg, (x + 7, y))
        pen.text((x + 8, y + 290), labels[j], font=font, fill="#e5e8d9")
    proof.save(ROOT / "fine_ground.jpg", quality=91, subsampling=0)


if __name__ == "__main__":
    main()
