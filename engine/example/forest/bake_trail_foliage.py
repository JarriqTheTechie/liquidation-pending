"""Rebuild the walking scene's cutout mip sheets with Pillow."""
# mypy: disable-error-code="import-not-found"

from pathlib import Path

from PIL import Image

from .renderer import _preserve_coverage

_ROOT = Path(__file__).resolve().parent


def bake(name: str) -> None:
    with Image.open(_ROOT / "source_assets" / "textures" / f"{name}.png") as src:
        image = src.convert("RGBA")
    alpha = image.getchannel("A").histogram()
    coverage = sum(alpha[128:]) / (image.width * image.height)
    w, h = image.size
    levels = []
    while max(w, h) > 1:
        w, h = max(1, w // 2), max(1, h // 2)
        # Pillow's RGBA resize averages color weighted by alpha. Always sample
        # the master so sharpening one cutoff cannot accumulate into the next.
        reduced = image.resize((w, h), Image.Resampling.BOX)
        levels.append(
            Image.frombytes(
                "RGBA", (w, h), _preserve_coverage(reduced.tobytes(), coverage)
            )
        )
    sheet = Image.new("RGBA", (levels[0].width, sum(level.height for level in levels)))
    y = 0
    for level in levels:
        sheet.paste(level, (0, y))
        y += level.height
    sheet.save(_ROOT / "assets" / f"{name}_mips.png", optimize=True)


if __name__ == "__main__":
    for species in ("fir_spray", "sword_fern"):
        bake(species)
