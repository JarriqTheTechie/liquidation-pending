"""Produce the irregular dry edges of a watercolor sheet and the UI's two paper washes."""

from pathlib import Path
from shutil import copyfile

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "assets" / "interface"


def cloud(
    width: int, height: int, spacing: int, rng: np.random.Generator
) -> np.ndarray:
    field = rng.integers(
        0,
        256,
        (max(3, height // spacing + 2), max(3, width // spacing + 2)),
        dtype=np.uint8,
    )
    small = Image.fromarray(field)
    return (
        np.asarray(
            small.resize((width, height), Image.Resampling.BICUBIC), dtype=np.float32
        )
        / 255
    )


def paper(width: int, height: int, seed: int, *, frame: bool) -> Image.Image:
    rng = np.random.default_rng(seed)
    y, x = np.ogrid[:height, :width]
    broad = cloud(width, height, 65, rng)
    pool = cloud(width, height, 24, rng)
    tears = cloud(width, height, 6, rng)
    grain = rng.normal(0, 1, size=(height, width)).astype(np.float32)
    tint = np.array([250, 238, 211]) if not frame else np.array([254, 247, 228])
    surface = (
        tint
        + ((broad - 0.5) * 13 + (pool - 0.5) * 8 + (tears - 0.5) * 6 + grain * 2.4)[
            :, :, None
        ]
    )
    if frame:
        side = np.minimum(x, width - 1 - x)
        top = np.minimum(y, height - 1 - y)
        edge = np.minimum(side, top)
        corner = np.exp(-side / 65) * np.exp(-top / 50)
        reach = 2 + broad**2 * 18 + pool**2 * 9 + (tears - 0.5) * 5 + 44 * corner
        contour = reach - edge
        alpha = np.clip(contour * 0.56 + 0.28 + grain * 0.16, 0, 1)
        # Pigment collects inside the wet perimeter, then breaks into exposed paper.
        rim = np.exp(-(((contour + 2) / 3.4) ** 2)) * (0.17 + 0.38 * pool)
        pigment = np.stack((142 + 35 * broad, 116 + 24 * broad, 95 + 46 * pool), axis=2)
        final_alpha = alpha + (1 - alpha) * rim
        rgb = (
            surface * alpha[:, :, None] + pigment * ((1 - alpha) * rim)[:, :, None]
        ) / np.maximum(final_alpha[:, :, None], 0.00001)
    else:
        # A brush-loaded sheet with an uneven cut edge and an umber drying line.
        edge = np.minimum(np.minimum(x, width - 1 - x), np.minimum(y, height - 1 - y))
        margin = 3.2 + (broad - 0.5) * 4 + (tears - 0.5) * 3.8
        d = edge - margin
        final_alpha = np.clip(d + 0.45 + grain * 0.12, 0, 1) * 0.978
        drying = np.exp(-(((d - 1) / 2.6) ** 2)) + 0.27 * np.exp(-np.maximum(d, 0) / 11)
        rgb = surface - drying[:, :, None] * np.array([14, 32, 49])
    rgba = np.dstack((np.clip(rgb, 0, 255), np.clip(final_alpha * 255, 0, 255))).astype(
        np.uint8
    )
    return Image.fromarray(rgba)


def bake() -> None:
    OUT.mkdir(exist_ok=True, parents=True)
    # The engine example's Barlow atlas includes a black outline for light lettering.
    # Recover the interior glyph coverage to set fine dark type on the paper cards.
    font_source = Path(__file__).resolve().parents[2] / "gtaclone/assets/hud-type.png"
    copyfile(font_source.with_name("hud-type-metrics.json"), OUT / "type_metrics.json")
    copyfile(
        font_source.with_name("HUD-TYPE-LICENSE.txt"), OUT / "HUD-TYPE-LICENSE.txt"
    )
    with Image.open(font_source) as src:
        outline = np.asarray(src.convert("RGBA"), dtype=np.float32)
    interior = np.clip((outline[:, :, 0] - 24) / 231, 0, 1) * outline[:, :, 3]
    lettering = Image.new("RGBA", (outline.shape[1], outline.shape[0]), "white")
    lettering.putalpha(Image.fromarray(interior.astype(np.uint8)))
    lettering.save(OUT / "wash_type.png", optimize=True)
    paper(1536, 864, 5581, frame=True).save(OUT / "paper_edge.png", optimize=True)
    panel = paper(760, 156, 228, frame=False)
    panel.save(OUT / "parchment.png", optimize=True)
    # A diluted neutral ink wash behind the single-line controls and sword meters.
    arr = np.array(panel)
    grey = arr[:, :, :3].mean(axis=2)
    for i, base in enumerate((51, 51, 57)):
        arr[:, :, i] = np.clip(base + (grey - 211) * 0.22, 0, 255)
    fade = np.linspace(0, 1, arr.shape[1])
    opacity = 0.83 * (1 - np.clip((fade - 0.78) / 0.22, 0, 1) ** 1.7)
    arr[:, :, 3] = (arr[:, :, 3] * opacity).astype(np.uint8)
    Image.fromarray(arr).save(OUT / "shade.png", optimize=True)


if __name__ == "__main__":
    bake()
