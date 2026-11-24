"""Bake the five forest-floor surfaces and mossy root bark with NumPy and Pillow."""
# mypy: disable-error-code="import-not-found"

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .build_materials import Pixels, Surface, _blur, _normal_map, _repair_wrap

ROOT = Path(__file__).resolve().parent
SIZE = 1024
SPAN_M = 1.45
SURFACES = {
    "needle": Surface(SPAN_M, SPAN_M, 0.026, 0.66, 0.94),
    "moss": Surface(SPAN_M, SPAN_M, 0.048, 0.69, 0.96),
    "roots": Surface(SPAN_M, SPAN_M, 0.038, 0.60, 0.92),
    "alluvium": Surface(SPAN_M, SPAN_M, 0.024, 0.41, 0.83),
    "broadleaf": Surface(SPAN_M, SPAN_M, 0.034, 0.58, 0.91),
    "root_bark": Surface(0.80, 0.80, 0.030, 0.64, 0.96),
}


def _range(values: Pixels, low: float = 1, high: float = 99) -> Pixels:
    a, b = np.percentile(values, (low, high))
    return np.clip((values - a) / max(float(b - a), 1e-5), 0, 1).astype(np.float32)


def _ridges(light: Pixels) -> Pixels:
    """Roots and thin sticks tend to have a persistent ridge between two darker sides."""
    contrast = np.zeros_like(light)
    for radius in (3, 7):
        diag = round(radius * 0.707)
        for dy, dx in ((0, radius), (radius, 0), (diag, diag), (diag, -diag)):
            left = np.roll(light, (dy, dx), (0, 1))
            right = np.roll(light, (-dy, -dx), (0, 1))
            # A long bright/dark edge alone is insufficient evidence for a root.
            contrast = np.maximum(contrast, np.minimum(light - left, light - right))
    return _blur(np.clip(contrast * 7, 0, 1), 1)


def _relief_and_roughness(rgb: Pixels, name: str) -> tuple[Pixels, Pixels]:
    red, green, blue = (rgb[:, :, i].astype(np.float32) / 255 for i in range(3))
    light = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    # Work in perceptual lightness. Neighboring texels have to support a bright
    # point before it can produce a raised feature. This removes individual mica
    # flecks from the displacement estimate while retaining them in the pigment.
    medium = _blur(light, 3)
    clipped = np.clip(light, medium - 0.11, medium + 0.09)
    fine = _blur(clipped, 1)
    wide = _blur(medium, 13)
    warm = _range(_blur(red - blue, 2), 6, 96)
    hollows = np.clip((wide - medium) * 6.0, 0, 0.80)
    grain = np.clip((fine - medium) * 3.5, -0.26, 0.26)
    grit = np.clip(_blur(np.abs(clipped - medium), 2) * 15, 0, 1)
    ground = _range(0.65 * medium + 0.35 * wide)
    if name == "needle":
        strands = _ridges(fine) * (0.56 + 0.44 * warm)
        form = 0.58 * ground + 0.18 * warm + 0.22 * strands - 0.37 * hollows
        rough = 0.59 + 0.24 * grit + 0.19 * hollows - 0.39 * strands
        radius = 2
    elif name in ("moss", "root_bark"):
        # Green cover supplies broad hummocks. Deep litter gaps sit below the
        # cushions even where a pale twig crosses one of those gaps.
        growth = np.clip(0.22 + 6.0 * (green - red) + 2.2 * (green - blue), 0, 1)
        cushions = _blur(growth, 11)
        form = (
            0.32 * ground + 0.40 * cushions + 0.25 * _blur(growth, 3) - 0.32 * hollows
        )
        rough = 0.31 + 0.45 * cushions + 0.18 * grit + 0.09 * growth
        radius = 4
    elif name == "roots":
        woody = _ridges(fine)
        # Grain that shares a direction over a centimetre distinguishes a root
        # from scattered light mineral grit. A structure tensor estimates that
        # directional agreement without preferring any world axis.
        dx = np.roll(medium, -1, 1) - np.roll(medium, 1, 1)
        dy = np.roll(medium, -1, 0) - np.roll(medium, 1, 0)
        xx, yy, xy = _blur(dx * dx, 5), _blur(dy * dy, 5), _blur(dx * dy, 5)
        coherence = np.sqrt((xx - yy) ** 2 + 4 * xy**2) / (xx + yy + 0.00008)
        roots = _blur(woody * (0.22 + 0.78 * coherence), 2)
        form = 0.50 * ground + 0.38 * roots + 0.13 * warm - 0.38 * hollows
        rough = 0.62 + 0.25 * grit - 0.42 * roots - 0.10 * warm
        radius = 3
    elif name == "broadleaf":
        # Broad overlapping blades support a larger rise than the slender
        # leaf veins, and occluded slots between leaves form the lowest layer.
        blades = _range(_blur(fine, 5) + 0.12 * warm)
        form = 0.53 * blades + 0.24 * ground + 0.13 * _ridges(fine) - 0.43 * hollows
        rough = 0.64 + 0.22 * grit - 0.32 * warm + 0.16 * hollows
        radius = 2
    else:
        # Soft banks and sediment pockets carry most of the alluvial relief.
        # Isolated grains occupy only a small fraction of its vertical range.
        fines = _range(_blur(medium, 6))
        form = 0.54 * fines + 0.26 * ground + 0.12 * warm - 0.42 * hollows
        rough = 0.37 + 0.32 * grit + 0.21 * warm - 0.34 * hollows
        radius = 3
    shaped = _range(form, 0.75, 99.25)
    relief = (
        0.10 * shaped + 0.60 * _blur(shaped, radius) + 0.30 * _blur(shaped, 3 * radius)
    )
    relief = np.clip(0.025 + 0.95 * relief + 0.066 * grain, 0, 1)
    spec = SURFACES[name]
    roughness = spec.roughness_min + (
        spec.roughness_max - spec.roughness_min
    ) * np.clip(rough, 0, 1)
    return relief, roughness


def _bytes(values: Pixels) -> Pixels:
    return np.rint(np.clip(values, 0, 1) * 255).astype(np.uint8)


def _seam_ratio(values: Pixels, axis: int) -> float:
    p = np.swapaxes(values.astype(np.float32), 0, axis)
    # The wrap step is a texel wide just like every interior step. Comparing
    # against those steps avoids calling ordinary grain a discontinuity.
    return float(
        np.abs(p[-1] - p[0]).mean() / max(1e-6, np.abs(np.diff(p, axis=0)).mean())
    )


def bake(name: str, dest: Path) -> None:
    with Image.open(ROOT / "textures" / "groundcover" / f"{name}.png") as src:
        if src.width != src.height or min(src.size) < SIZE:
            raise ValueError(
                f"{name} needs a square source at least {SIZE} pixels wide"
            )
        if "A" in src.getbands() and src.getchannel("A").getextrema() != (255, 255):
            raise ValueError(f"{name} needs an opaque color source")
        image = src.convert("RGB").resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    # Minimum-error donor cuts restore continuity without mirroring stones or
    # duplicating the shape of a root along either tile boundary.
    color = _repair_wrap(np.asarray(image))
    height, roughness = _relief_and_roughness(color, name)
    normal = _normal_map(height, SURFACES[name])
    detail = np.dstack((normal[:, :, :2], _bytes(roughness), _bytes(height)))
    dest.mkdir(parents=True, exist_ok=True)
    Image.fromarray(color).save(dest / f"{name}-color.png", compress_level=8)
    Image.fromarray(detail).save(dest / f"{name}-detail.png", compress_level=8)
    seam_x, seam_y = _seam_ratio(color, 1), _seam_ratio(color, 0)
    print(
        f"{name}: color seam / interior X {seam_x:.2f}, Y {seam_y:.2f}; "
        f"effective relief {float(np.ptp(height)) * SURFACES[name].relief_m * 1000:.1f} mm; "
        f"roughness {roughness.min():.2f}–{roughness.max():.2f}",
        flush=True,
    )


def contact_sheet(dest: Path, output: Path) -> None:
    """Show a full tile and a 0.51 m sample lit from the side for each surface."""
    card, gap = 344, 18
    width = 4 * card + 5 * gap
    sheet = Image.new("RGB", (width, 3 * (card + 42) + 136), "#24302b")
    pen = ImageDraw.Draw(sheet)
    heading = ImageFont.load_default(size=34)
    body = ImageFont.load_default(size=22)
    small = ImageFont.load_default(size=17)
    pen.text((gap, 16), "Alderwatch  /  forest floor", font=heading, fill="#f3efdc")
    pen.text(
        (gap, 66),
        "Color and raking-light detail  /  1.45 m forest-floor studies and 0.8 m root bark",
        font=small,
        fill="#d0d9c9",
    )
    labels = (
        "Needle litter",
        "Feather moss",
        "Exposed roots",
        "Alluvial silt",
        "Alder leaf litter",
        "Mossy root bark",
    )
    for i, (name, label) in enumerate(zip(SURFACES, labels, strict=True)):
        with Image.open(dest / f"{name}-color.png") as image:
            color = image.convert("RGB")
        with Image.open(dest / f"{name}-detail.png") as image:
            detail = np.asarray(image).astype(np.float32) / 255
        x, y = gap + (i % 2) * 2 * (card + gap), 102 + (i // 2) * (card + 44)
        pen.text((x, y), label, font=body, fill="#e8eadc")
        sheet.paste(color.resize((card, card), Image.Resampling.LANCZOS), (x, y + 32))
        box = (336, 292, 696, 652)
        base = np.asarray(color.crop(box)).astype(np.float32) / 255
        xy = detail[box[1] : box[3], box[0] : box[2], :2] * 2 - 1
        nz = np.sqrt(np.maximum(0, 1 - (xy**2).sum(axis=2)))
        lambert = np.clip(-0.84 * xy[:, :, 0] + 0.30 * xy[:, :, 1] + 0.45 * nz, 0, 1)
        lifted = np.power(
            np.power(base, 2.2) * (0.55 + 1.05 * lambert[:, :, None]), 1 / 2.2
        )
        swatch = Image.fromarray(_bytes(lifted)).resize(
            (card, card), Image.Resampling.LANCZOS
        )
        sheet.paste(swatch, (x + card + gap, y + 32))
    sheet.save(output, quality=92, subsampling=0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT.parent / "assets" / "groundcover"
    )
    parser.add_argument("--sheet", type=Path, default=ROOT / "groundcover.jpg")
    args = parser.parse_args()
    for name in SURFACES:
        bake(name, args.output)
    contact_sheet(args.output, args.sheet)


if __name__ == "__main__":
    main()
