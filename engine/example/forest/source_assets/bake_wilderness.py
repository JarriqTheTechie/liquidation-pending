"""Bake the field atlases and their alpha-preserving mips. Offline NumPy and Pillow tool."""
# mypy: disable-error-code="import-not-found"

from math import hypot, sin
from pathlib import Path
from random import Random

import numpy as np
from PIL import Image, ImageEnhance, ImageOps

from ..renderer import _preserve_coverage
from .wilderness_mesh import CELL, GUTTER, LEAVES, SURFACES

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "assets"
INNER = CELL - 2 * GUTTER
RESIZE = Image.Resampling.LANCZOS


def _quarter(path: Path, i: int) -> Image.Image:
    with Image.open(path) as img:
        w, h = img.size
        x = i % 2 * w // 2
        y = i // 2 * h // 2
        return img.crop((x, y, x + w // 2, y + h // 2))


def _source(name: str) -> Image.Image:
    base = ROOT / "textures" / "wilderness"
    wood = ("hemlock_bark", "alder_bark", "silverwood", "endgrain")
    new_leaves = ("hemlock_spray", "alder_leaves", "salal", "huckleberry")
    shore = ("granite", "cobble", "silt", "fiber")
    if name in wood:
        return _quarter(base / "wood.png", wood.index(name))
    if name in new_leaves:
        return _quarter(base / "foliage.png", new_leaves.index(name))
    if name in shore:
        return _quarter(base / "shore.png", shore.index(name))
    if name == "moss_granite":
        stone = _source("granite").convert("RGB").resize((INNER, INNER), RESIZE)
        moss = _source("moss").convert("RGB").resize(stone.size, RESIZE)
        rng = np.random.default_rng(1854)
        broad = (
            np.asarray(
                Image.fromarray(rng.uniform(0, 255, (9, 9)).astype(np.uint8)).resize(
                    stone.size, Image.Resampling.BICUBIC
                ),
                dtype=np.float32,
            )
            / 255
        )
        grain = np.asarray(stone.convert("L"), dtype=np.float32) / 255
        t = np.linspace(0, 1, INNER)[:, None]
        mask = np.uint8(
            255
            * np.clip(
                (0.39 - t + 0.50 * (broad - 0.5) + 0.27 * (grain - 0.5)) / 0.11, 0, 1
            )
        )
        return Image.composite(moss, stone, Image.fromarray(mask))
    if name.endswith("_bough"):
        return _bough(name)
    if name in ("sword_fern", "fir_spray"):
        with Image.open(ROOT / "textures" / f"{name}.png") as img:
            return img.convert("RGBA")
    old = {"fir_bark": "fir_bark", "moss": "moss_bank", "duff": "needle_duff"}[name]
    with Image.open(ROOT / "materials" / old / "basecolor.png") as img:
        return img.convert("RGB")


def _bough(name: str) -> Image.Image:
    """Build a compound branch from photographic sprigs before reducing distant geometry."""
    src = _source(
        {
            "fir_bough": "fir_spray",
            "hemlock_bough": "hemlock_spray",
            "alder_bough": "alder_leaves",
        }[name]
    ).convert("RGBA")
    src = src.crop(src.getchannel("A").point(lambda a: 255 if a > 20 else 0).getbbox())
    dst = Image.new("RGBA", (640, 640))
    rng = Random(
        907 if name == "alder_bough" else 648 if name == "hemlock_bough" else 511
    )

    def stamp(
        x: float, y: float, dx: float, dy: float, width: float, light: float
    ) -> None:
        length = hypot(dx, dy)
        ac, as_ = -dy / length, dx / length
        u0, u1 = ac * src.width / width, as_ * src.width / width
        v0, v1 = -as_ * src.height / length, ac * src.height / length
        im = ImageEnhance.Brightness(src).enhance(light)
        im = im.transform(
            dst.size,
            Image.Transform.AFFINE,
            (
                u0,
                u1,
                src.width * 0.5 - u0 * x - u1 * y,
                v0,
                v1,
                src.height - v0 * x - v1 * y,
            ),
            Image.Resampling.BILINEAR,
        )
        dst.alpha_composite(im)

    # One tapering leader with alternately attached side sprays; the inner shaded
    # row fills the crown and the smaller fresh tips retain a ragged edge.
    stamp(320, 595, 17, -530, 210, 0.73)
    for j in range(10):
        f = j / 10
        for side in (-1, 1):
            x = 319 + 22 * sin(f * 3.5)
            y = 578 - 434 * f + rng.uniform(-10, 10)
            span = (218 - 127 * f) * rng.uniform(0.82, 1.13)
            dx = side * span
            dy = -(126 - 43 * f) * rng.uniform(0.85, 1.16)
            if name == "hemlock_bough":
                dy *= 0.69
            if name == "alder_bough":
                dx *= 0.9
            stamp(
                x,
                y,
                dx,
                dy,
                span * (0.98 if name == "alder_bough" else 0.72),
                0.76 + 0.18 * f + rng.uniform(-0.06, 0.06),
            )
            stamp(
                x + dx * 0.42,
                y + dy * 0.42,
                dx * 0.66,
                dy * 0.94,
                span * 0.51,
                0.91 + rng.uniform(-0.07, 0.07),
            )
    return dst


def _detail(name: str, rgb: Image.Image) -> Image.Image:
    old = {"fir_bark": "fir_bark", "moss": "moss_bank", "duff": "needle_duff"}
    if name in old:
        path = ROOT / "materials" / old[name]
        with Image.open(path / "normal_gl.png") as img:
            r, g, _ = img.convert("RGB").resize((INNER, INNER), RESIZE).split()
        with Image.open(path / "roughness.png") as img:
            rough = img.convert("L").resize((INNER, INNER), RESIZE)
        with Image.open(path / "height.png") as img:
            h = (
                Image.fromarray(np.asarray(img, dtype=np.float32) / 257)
                .resize((INNER, INNER), RESIZE)
                .convert("L")
            )
        return Image.merge("RGBA", (r, g, rough, h))
    lum = np.asarray(rgb.convert("L"), dtype=np.float32) / 255
    lmin, lmax = np.quantile(lum, (0.025, 0.985))
    height = np.clip((lum - lmin) / max(0.1, lmax - lmin), 0, 1)
    # Relate broad forms to fine details. Roughness and relief are estimated from pigment.
    h = np.pad(height, 2, mode="edge")
    fine = (
        height * 0.36
        + (h[1:-3, 2:-2] + h[3:-1, 2:-2] + h[2:-2, 1:-3] + h[2:-2, 3:-1]) * 0.16
    )
    gy, gx = np.gradient(fine)
    strength = {
        "silt": 2.7,
        "silverwood": 6.1,
        "hemlock_bark": 5.7,
        "fiber": 2.0,
        "cobble": 4.2,
    }.get(name, 3.4)
    dx = -gx * strength
    dy = gy * strength
    unit = 1 / np.sqrt(dx * dx + dy * dy + 1)
    rough = np.clip(
        (0.65 if name in ("silt", "cobble") else 0.87) + (0.5 - height) * 0.15, 0, 1
    )
    packed = np.stack(
        (0.5 + 0.5 * dx * unit, 0.5 + 0.5 * dy * unit, rough, height), axis=2
    )
    return Image.fromarray(np.rint(np.clip(packed, 0, 1) * 255).astype(np.uint8))


def _gutter(image: Image.Image) -> Image.Image:
    pixels = np.asarray(image)
    return Image.fromarray(
        np.pad(pixels, ((GUTTER, GUTTER), (GUTTER, GUTTER), (0, 0)), mode="edge")
    )


def cutout_mips(tiles: list[Image.Image], columns: int, dest: Path) -> None:
    tile_w, tile_h = tiles[0].size
    rows = len(tiles) // columns
    atlas_w, atlas_h = columns * tile_w, rows * tile_h
    levels: list[Image.Image] = []
    coverages = [
        sum(tile.getchannel("A").histogram()[128:]) / (tile_w * tile_h)
        for tile in tiles
    ]
    w, h = atlas_w, atlas_h
    while max(w, h) > 1:
        w, h = max(1, w // 2), max(1, h // 2)
        out = Image.new("RGBA", (w, h))
        if w >= columns and h >= rows:
            cell = (w // columns, h // rows)
            for i, (tile, cov) in enumerate(zip(tiles, coverages, strict=True)):
                scaled = tile.resize(cell, Image.Resampling.BOX)
                raw = _preserve_coverage(scaled.tobytes(), cov)
                out.paste(
                    Image.frombytes("RGBA", cell, raw),
                    ((i % columns) * cell[0], (i // columns) * cell[1]),
                )
        else:
            out = levels[-1].resize((w, h), Image.Resampling.BOX)
        levels.append(out)
    result = Image.new("RGBA", (levels[0].width, sum(level.height for level in levels)))
    y = 0
    for level in levels:
        result.paste(level, (0, y))
        y += level.height
    result.save(dest, compress_level=8)


def main() -> None:
    surfaces = Image.new("RGB", (4 * CELL, 3 * CELL))
    detail = Image.new("RGBA", surfaces.size)
    for i, name in enumerate(SURFACES):
        color = _source(name).convert("RGB").resize((INNER, INNER), RESIZE)
        pos = (i % 4 * CELL, i // 4 * CELL)
        surfaces.paste(_gutter(color), pos)
        detail.paste(_gutter(_detail(name, color)), pos)
    surfaces.save(OUT / "wilderness_surfaces.png", compress_level=8)
    detail.save(OUT / "wilderness_surface_detail.png", compress_level=8)
    leaves = Image.new("RGBA", (3 * CELL, 3 * CELL))
    tiles = []
    for i, name in enumerate(LEAVES):
        leaf = _source(name).convert("RGBA")
        box = leaf.getchannel("A").point(lambda a: 255 if a > 20 else 0).getbbox()
        if box is None or leaf.getchannel("A").getextrema()[0] >= 128:
            raise ValueError(f"Expected isolated transparent foliage in {name}")
        leaf = leaf.crop(box)
        leaf = ImageOps.pad(
            leaf,
            (INNER, INNER),
            method=RESIZE,
            color=(0, 0, 0, 0),
            centering=(0.5, 1.0),
        )
        tile = Image.new("RGBA", (CELL, CELL))
        tile.paste(leaf, (GUTTER, GUTTER))
        tiles.append(tile)
        leaves.paste(tile, (i % 3 * CELL, i // 3 * CELL))
    leaves.save(OUT / "wilderness_leaves.png", compress_level=8)
    cutout_mips(tiles, 3, OUT / "wilderness_leaves_mips.png")
    print("Baked twelve opaque surfaces, material channels and nine botanical cutouts.")


if __name__ == "__main__":
    main()
