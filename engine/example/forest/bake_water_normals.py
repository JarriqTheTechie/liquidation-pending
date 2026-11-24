"""Bake a seamless capillary-wave slope field for lake and river water."""

# mypy: disable-error-code="import-not-found"
from pathlib import Path

import numpy as np
from PIL import Image


def main() -> None:
    size = 512
    k = np.fft.fftfreq(size) * size
    kx, kz = np.meshgrid(k, k)
    k2 = kx * kx + kz * kz
    # Band-pass a full noise spectrum. A broad directional spread gives
    # ripples finite crests and occasional still patches.
    envelope = np.exp(-k2 / (2 * 30**2)) * (1 - np.exp(-k2 / (2 * 4**2)))
    crosswind = 0.91 * kz - 0.41 * kx
    envelope *= 0.34 + 0.66 * np.exp(-(crosswind**2) / (2 * 9**2))
    white = np.random.default_rng(49283).standard_normal((size, size))
    spectrum = np.fft.fft2(white) * envelope
    slope_x = np.fft.ifft2(1j * kx * spectrum).real
    slope_z = np.fft.ifft2(1j * kz * spectrum).real
    magnitude = 3.4 * max(slope_x.std(), slope_z.std())
    rg = np.stack((slope_x / magnitude, slope_z / magnitude), axis=2)
    color = np.zeros((size, size, 3), dtype=np.uint8)
    color[:, :, :2] = np.rint((0.5 + 0.5 * np.clip(rg, -1, 1)) * 255)
    color[:, :, 2] = 255
    Image.fromarray(color).save(
        Path(__file__).with_name("assets") / "lake_slopes.png", optimize=True
    )


if __name__ == "__main__":
    main()
