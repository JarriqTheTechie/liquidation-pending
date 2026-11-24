"""Prepare looping surface sets from the three original generated color masters.

Offline tool, requires NumPy and Pillow. Run with no arguments to build all
three materials, or pass material names to rebuild selected surfaces. The PNGs
in textures/ are immutable inputs. All pixel filtering below is periodic.
"""
# NumPy and Pillow belong to the optional offline build environment.
# mypy: disable-error-code="import-not-found"

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image

type Pixels = NDArray[Any]
ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Surface:
    width_m: float
    height_m: float
    relief_m: float
    roughness_min: float
    roughness_max: float


SURFACES = {
    "fir_bark": Surface(0.80, 0.80, 0.028, 0.67, 0.94),
    "needle_duff": Surface(1.20, 1.20, 0.026, 0.59, 0.94),
    "moss_bank": Surface(0.90, 0.90, 0.047, 0.64, 0.96),
}


def _box_axis(data: Pixels, radius: int, axis: int) -> Pixels:
    """Running-sum box filter with wrap addressing and no external FFT dependency."""
    if radius == 0:
        return data
    a = np.swapaxes(data, 0, axis)
    r = min(radius, len(a) - 1)
    padded = np.concatenate((a[-r:], a, a[:r]))
    sums = np.zeros((len(padded) + 1, *a.shape[1:]), dtype=np.float32)
    np.cumsum(padded, axis=0, dtype=np.float32, out=sums[1:])
    size = 2 * r + 1
    return np.swapaxes((sums[size:] - sums[:-size]) / size, 0, axis)


def _blur(data: Pixels, radius: int) -> Pixels:
    for _ in range(2):
        data = _box_axis(_box_axis(data, radius, 0), radius, 1)
    return data


def _cut_path(cost: Pixels) -> Pixels:
    """Minimum-error closed cut; the last and first rows meet at the same texel."""
    rows, width = cost.shape
    start = int(np.argmin(cost[0] + cost[-1]))
    previous = np.full(width, np.inf, dtype=np.float32)
    previous[start] = 0.0
    parents = np.zeros((rows, width), dtype=np.int8)
    options = np.empty((3, width), dtype=np.float32)
    options[0, 0] = options[2, -1] = np.inf
    for y in range(1, rows):
        # Small turn cost discourages sawtooth cuts between near-identical pixels.
        options[0, 1:] = previous[:-1] + 0.7
        options[1] = previous
        options[2, :-1] = previous[1:] + 0.7
        parents[y] = options.argmin(axis=0).astype(np.int8) - 1
        previous = cost[y] + options.min(axis=0)
    path = np.empty(rows, dtype=np.int32)
    path[-1] = start
    for y in range(rows - 1, 0, -1):
        path[y - 1] = path[y] + parents[y, path[y]]
    return path


def _join_horizontal_edges(image: Pixels) -> Pixels:
    """Replace a narrow wrap boundary with a continuous donor strip from this master."""
    height, width = image.shape[:2]
    mid = width // 2
    radius = max(6, round(width * 0.074))
    band = 2 * radius
    shoulder = max(2, round(radius * 0.74))
    base = np.roll(image, mid, axis=1)
    old = base[:, mid - radius : mid + radius].astype(np.float32)
    # Test both ends of each potential bridge. Pixels near the original join
    # are intentionally excluded from the donor cost.
    ends = np.r_[0:shoulder:3, band - shoulder : band : 3]
    stride = max(1, height // 256)
    comparison = old[::stride, ends]
    starts = np.r_[
        np.linspace(0, mid - radius - band, 13, dtype=int),
        np.linspace(mid + radius, width - band, 13, dtype=int),
    ]
    start = min(
        starts,
        key=lambda x: float(np.abs(base[::stride, x + ends] - comparison).mean()),
    )
    donor = base[:, start : start + band].astype(np.float32)
    mismatch = np.abs(old - donor).mean(axis=2)
    coarse = _blur(mismatch, max(1, radius // 20))
    cost = 0.65 * mismatch + 0.35 * coarse
    left = _cut_path(cost[:, :shoulder])
    right = band - shoulder + _cut_path(cost[:, -shoulder:])
    x = np.arange(band)
    signed = np.minimum(x - left[:, None], right[:, None] - x)
    # Paste high frequencies at the cut to keep needles, cracks and pebbles
    # sharp. Feather low-frequency color over a wider collar.
    edge = max(1.0, width / 820.0)
    collar = max(3.0, radius * 0.14)

    def feather(distance: float) -> Pixels:
        t = np.clip(0.5 + signed / (2.0 * distance), 0.0, 1.0)
        return np.asarray((t * t * (3.0 - 2.0 * t))[..., None], dtype=np.float32)

    # Make both blend masks reach zero at the ends of the band, even if one
    # minimum-energy cut rides its outside border for several rows.
    boundary = np.minimum(x, band - 1 - x).astype(np.float32)
    hard = feather(edge) * (np.clip(boundary / edge, 0, 1)[None, :, None])
    soft = feather(collar) * (np.clip(boundary / collar, 0, 1)[None, :, None])
    delta = donor - old
    low_delta = _blur(delta, max(1, round(collar / 3)))
    patch = old + (delta - low_delta) * hard + low_delta * soft
    base[:, mid - radius : mid + radius] = np.clip(np.rint(patch), 0, 255).astype(
        np.uint8
    )
    return np.roll(base, -mid, axis=1)


def _repair_wrap(image: Pixels) -> Pixels:
    if min(image.shape[:2]) < 96:
        raise ValueError("Source master is too small for overlapping seam cuts.")
    welded = _join_horizontal_edges(image)
    return np.ascontiguousarray(
        _join_horizontal_edges(welded.swapaxes(0, 1)).swapaxes(0, 1)
    )


def _robust_range(data: Pixels) -> Pixels:
    low, high = np.percentile(data, (1.5, 98.5))
    return np.asarray(np.clip((data - low) / max(float(high - low), 0.0001), 0, 1))


def _surface_estimates(image: Pixels, name: str) -> tuple[Pixels, Pixels]:
    surface = SURFACES[name]
    red, green, blue = (
        image[:, :, channel].astype(np.float32) / 255 for channel in range(3)
    )
    luma = 0.213 * red + 0.715 * green + 0.072 * blue
    texels_per_m = image.shape[1] / surface.width_m
    fine = _blur(luma, max(1, round(texels_per_m * 0.0009)))
    medium = _blur(luma, max(2, round(texels_per_m * 0.0038)))
    broad = _blur(luma, max(3, round(texels_per_m * 0.024)))
    detail = np.clip((fine - medium) * 3.0, -0.40, 0.40)
    surface_form = _robust_range(0.81 * medium + 0.19 * broad)
    if name == "fir_bark":
        # Deep fissures are dark over several neighboring millimetres. Raised
        # plates take less relief from high-frequency color flecks and lichen.
        crevices = np.clip((broad - medium) * 2.3, 0, 0.45)
        height = 0.17 + 0.52 * np.sqrt(surface_form) + 0.21 * detail - 0.42 * crevices
        roughness = 0.34 + 0.47 * (1 - surface_form) + 0.28 * np.abs(detail)
        shape_radius_m, fine_weight, middle_weight = 0.0020, 0.15, 0.65
    elif name == "needle_duff":
        needle = np.clip(0.30 + 4.2 * (fine - medium) + 1.1 * (red - blue), 0, 1)
        height = 0.11 + 0.55 * surface_form + 0.16 * needle + 0.18 * detail
        roughness = 0.75 - 0.43 * needle + 0.20 * (1 - surface_form)
        shape_radius_m, fine_weight, middle_weight = 0.0038, 0.08, 0.42
    else:
        moss = np.clip(0.42 + (green - red) * 4.5 + (green - blue) * 1.8, 0, 1)
        cushions = _blur(moss, max(2, round(texels_per_m * 0.005)))
        height = 0.11 + 0.41 * surface_form + 0.35 * cushions + 0.22 * detail
        roughness = 0.23 + 0.55 * moss + 0.25 * np.abs(detail)
        shape_radius_m, fine_weight, middle_weight = 0.0050, 0.08, 0.45
    roughness = surface.roughness_min + (
        surface.roughness_max - surface.roughness_min
    ) * np.clip(roughness, 0, 1)
    # Allocate most of the displacement to broad bark plates, matted needles
    # or moss cushions. Pigment specks should introduce only shallow relief.
    height = _robust_range(height)
    r = max(1, round(texels_per_m * shape_radius_m))
    height = (
        fine_weight * height
        + middle_weight * _blur(height, r)
        + (1 - fine_weight - middle_weight) * _blur(height, 3 * r)
    )
    return height, roughness


def _normal_map(height: Pixels, surface: Surface) -> Pixels:
    rows, cols = height.shape
    h = 0.55 * height + 0.45 * _blur(height, 1)
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * (
        0.5 * surface.relief_m * cols / surface.width_m
    )
    down = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * (
        0.5 * surface.relief_m * rows / surface.height_m
    )
    # Pixel rows increase down; the green channel of a +Y tangent normal points up.
    # Roll off subpixel slopes to avoid jagged, near-horizontal normal samples.
    limit = 1 / np.sqrt(1 + (dx * dx + down * down) / (3.2**2))
    dx, down = dx * limit, down * limit
    inv_norm = 1 / np.sqrt(1 + dx * dx + down * down)
    vectors = np.stack((-dx * inv_norm, down * inv_norm, inv_norm), axis=2)
    return np.rint(127.5 + 127.5 * vectors).astype(np.uint8)


def build(root: Path, name: str) -> None:
    master = root / "textures" / f"{name}.png"
    with Image.open(master) as source:
        if "A" in source.getbands() and source.getchannel("A").getextrema() != (
            255,
            255,
        ):
            raise ValueError(f"{master.name} needs an opaque surface master")
        image = _repair_wrap(np.array(source.convert("RGB")))
    height, roughness = _surface_estimates(image, name)
    files = {
        "basecolor": image,
        "height": np.rint(height * 65535).astype(np.uint16),
        "normal_gl": _normal_map(height, SURFACES[name]),
        "roughness": np.rint(roughness * 255).astype(np.uint8),
    }
    target = root / "materials" / name
    target.mkdir(parents=True, exist_ok=True)
    for filename, pixels in files.items():
        Image.fromarray(pixels).save(target / f"{filename}.png", compress_level=8)
    print(f"{name}: {image.shape[1]} × {image.shape[0]} pixels", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "names", nargs="*", metavar="MATERIAL", help=", ".join(SURFACES)
    )
    names = parser.parse_args().names or list(SURFACES)
    for name in names:
        if name not in SURFACES:
            parser.error(f"Unknown material {name!r}")
        build(ROOT, name)


if __name__ == "__main__":
    main()
