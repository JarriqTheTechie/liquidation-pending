"""Offline bake of the 1.2 m shore material from original pebble and silt imagery."""
# mypy: disable-error-code="import-not-found"

from pathlib import Path

import numpy as np
from PIL import Image

from .build_materials import _repair_wrap


def bake() -> None:
    root = Path(__file__).resolve().parent
    with Image.open(root / "textures" / "wilderness" / "shore.png") as master:
        w, h = master.width // 2, master.height // 2
        stone = master.crop((w, 0, 2 * w, h)).convert("RGB")
        silt = master.crop((0, h, w, 2 * h)).convert("RGB")
    side = 768
    gravel = _repair_wrap(
        np.asarray(stone.resize((side // 2, side // 2), Image.Resampling.LANCZOS))
    ).astype(np.float32)
    fines = _repair_wrap(
        np.asarray(silt.resize((side, side), Image.Resampling.LANCZOS))
    ).astype(np.float32)
    gravel = np.tile(gravel, (2, 2, 1))
    v, u = np.mgrid[0:side, 0:side] / side * (2 * np.pi)
    # Periodic lobes loosely group stones along natural silt ribbons. The
    # source stones supply the fine masks so the change follows their edges.
    deposit = (
        0.48
        + 0.19 * np.sin(2 * u + v + 0.7 * np.sin(v))
        + 0.13 * np.sin(3 * v - u + 0.8 * np.sin(u))
        + 0.08 * np.cos(4 * u - 2 * v)
    )
    luminance = gravel.mean(axis=2) / 255
    mask = np.clip((deposit + 0.37 * (luminance - 0.36) - 0.33) / 0.42, 0, 1)
    mask = (mask * mask * (3 - 2 * mask))[..., None]
    pixels = fines * 0.93 * (1 - mask) + gravel * mask
    Image.fromarray(np.uint8(np.clip(pixels, 0, 255))).save(
        root.parent / "assets" / "shore_gravel.png", compress_level=8
    )


if __name__ == "__main__":
    bake()
