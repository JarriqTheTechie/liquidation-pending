"""Bake shared textures and portable GLBs. Run as a module from the checkout root."""

from __future__ import annotations

import io
import math
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageDraw  # type: ignore[import-not-found]

from engine.example.stormbell.source_assets.shrine_landscape import panorama

from . import market_harbor as harbor
from . import market_shops as shops
from . import market_wares
from . import market_watercolor as wash
from .market_mesh import MarketMesh

ROOT = Path(__file__).resolve().parents[1]
MATERIALS = ROOT / "assets" / "materials"
MODELS = ROOT / "assets" / "models" / "market"


def _gate_title() -> Image.Image:
    # Original brush lettering (青河市場) on enamel, with a dual-line brass key.
    sign = Image.new("RGB", (768, 152), (42, 78, 95))
    paint = ImageDraw.Draw(sign)
    for b in (3, 9):
        paint.rounded_rectangle(
            (b, b, 767 - b, 151 - b),
            radius=12,
            outline=(213, 187, 122),
            width=3 if b == 3 else 1,
        )
    glyphs: tuple[list[list[tuple[float, float]]], ...] = (
        [
            [(2, 2), (8, 2)],
            [(1.5, 3.7), (8.5, 3.7)],
            [(0.7, 5.2), (9.2, 5.2)],
            [(5, 0.6), (5, 5.2)],
            [(2.6, 6.2), (2.6, 9.6)],
            [(2.6, 6.2), (7.7, 6.2), (7.7, 9.5), (6.5, 9.2)],
            [(2.8, 7.3), (7.6, 7.3)],
            [(2.8, 8.45), (7.6, 8.45)],
        ],
        [
            [(0.8, 1.4), (2.2, 2.2)],
            [(0.4, 4), (1.95, 4.7)],
            [(0.7, 8.8), (2.4, 6.2)],
            [(3, 1.7), (9.6, 1.7)],
            [(8.6, 1.8), (8.6, 9.4), (7.1, 9)],
            [(3.9, 3.6), (3.9, 7.2)],
            [(3.9, 3.6), (6.6, 3.6), (6.6, 6.5), (4, 6.5)],
        ],
        [
            [(4.4, 0.5), (5.1, 1.65)],
            [(0.7, 2.6), (9.3, 2.6)],
            [(2.1, 4.5), (2.1, 8.4)],
            [(2.1, 4.5), (8.0, 4.5), (8.0, 8.3), (7.0, 8)],
            [(5.05, 2.9), (5.05, 9.6)],
        ],
        [
            [(2.0, 0.8), (2, 7.6)],
            [(0.4, 3.8), (3.2, 3.8)],
            [(0.2, 8.4), (3.35, 7)],
            [(4.3, 1.0), (4.3, 4.1)],
            [(4.3, 1.0), (8.6, 1), (8.6, 4.1), (4.3, 4.1)],
            [(4.4, 2.5), (8.6, 2.5)],
            [(3.55, 5.2), (9.55, 5.2)],
            [(5.2, 5.3), (3.8, 7)],
            [(4.7, 6.5), (9, 6.5), (8.5, 9.3), (7.5, 9.2)],
            [(6.3, 6.6), (4.15, 9)],
            [(7.8, 6.6), (5.55, 9.45)],
        ],
    )
    for n, glyph in enumerate(glyphs):
        for j, path in enumerate(glyph):
            pts = [(152 + n * 120 + x * 9.45, 20 + y * 10.4) for x, y in path]
            paint.line(pts, fill=(241, 225, 177), width=5 + j % 2, joint="curve")
            xx, yy = pts[-1]
            paint.line((xx - 2, yy, xx + 2, yy + 2), fill=(225, 202, 154), width=2)
    for x in (84, 684):
        paint.ellipse((x - 24, 51, x + 24, 99), outline=(226, 194, 125), width=3)
        for j in range(5):
            a = j * math.tau / 5
            xx = x + 8 * math.cos(a)
            yy = 75 + 8 * math.sin(a)
            paint.ellipse((xx - 6, yy - 6, xx + 6, yy + 6), fill=(226, 194, 125))
    return sign


def materials() -> dict[str, bytes]:
    MATERIALS.mkdir(parents=True, exist_ok=True)
    wash.ground_maps()
    atlas = wash.base_atlas(_gate_title())
    leaves = wash.foliage()
    sky = wash.backdrop()
    out = {}
    for name, img, filestem in (
        ("surface", atlas, "market_atlas"),
        ("sky", sky, "market_sky"),
        ("leaves", leaves, "market_foliage"),
    ):
        img.save(MATERIALS / (filestem + ".png"), compress_level=6)
        thumb = img.copy()
        thumb.thumbnail((512, 512), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        thumb.save(buffer, format="PNG", compress_level=8)
        out[name] = buffer.getvalue()
    return out


def bake() -> None:
    MODELS.mkdir(parents=True, exist_ok=True)
    textures = materials()

    def model(name: str, draw: Callable[[MarketMesh], None]) -> None:
        mesh = MarketMesh()
        mesh.shade_mode = name
        draw(mesh)
        wash.prepare(mesh, name)
        mesh.write(MODELS / (name + ".glb"), textures)

    for i, name in enumerate(shops.KINDS):
        for prefix, draw in (
            ("shop", shops.shop),
            ("awning", shops.canopy),
            ("wares", market_wares.wares),
        ):
            mesh = MarketMesh()
            mesh.shade_mode = prefix
            draw(mesh, i)
            wash.prepare(mesh, prefix + "_" + name)
            mesh.write(MODELS / (prefix + "_" + name + ".glb"), textures)
        if i < 2:
            mesh = MarketMesh()
            shops.standard(mesh, i)
            wash.prepare(mesh, "standard_" + name)
            mesh.write(MODELS / ("standard_" + name + ".glb"), textures)
    for name, draw_single in (
        ("sky", panorama),
        ("paving", harbor.paving),
        ("bridge", harbor.bridge),
        ("quay", harbor.quay),
        ("canal", harbor.canal),
        ("ferry", harbor.ferry),
        ("willow", harbor.willow),
        ("wisteria", harbor.wisteria),
        ("customs", shops.customs),
        ("festoon", shops.festoon),
        ("arcade", shops.arcade),
        ("spill", market_wares.spill),
        ("foundation", harbor.foundation),
        ("berth", harbor.berth),
        ("suncloth", harbor.suncloth),
        ("crates", market_wares.crates),
    ):
        model(name, draw_single)


if __name__ == "__main__":
    bake()
