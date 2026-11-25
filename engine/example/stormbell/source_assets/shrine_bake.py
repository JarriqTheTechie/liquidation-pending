"""Bake the twenty-six shrine models. Offline dependency: Pillow."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps  # type: ignore[import-not-found]

from . import shrine_architecture as architecture
from . import shrine_landscape as landscape
from .shrine_mesh import Sculpture

ROOT = Path(__file__).resolve().parents[1]
MATERIALS = ROOT / "assets" / "materials"
OUT = ROOT / "assets" / "models" / "scenery"
SOURCES = ROOT / "source_assets" / "paint"
MODELS: dict[str, Callable[[Sculpture], None]] = {
    "terrace_paving": architecture.terrace,
    "lantern_stair": architecture.stair,
    "cliff_plinth": landscape.rock,
    "gate_torii": architecture.gate,
    "bronze_lantern": architecture.bronze_lantern,
    "bridge_deck": architecture.bridge_deck,
    "bridge_gallery": architecture.bridge_gallery,
    "red_balustrade": architecture.rail,
    "bell_pavilion": architecture.bell_pavilion,
    "hanging_bell": architecture.bell,
    "pilgrim_hall": architecture.hall,
    "pagoda_tower": architecture.pagoda,
    "split_cedar": partial(landscape.tree, style="cedar"),
    "windswept_pine": partial(landscape.tree, style="pine"),
    "wind_banner": landscape.banner,
    "sacred_rope": landscape.rope,
    "offering_table": landscape.altar,
    "waystones": landscape.stones,
    "bell_crest": landscape.crest,
    "lantern_cluster": landscape.lanterns,
    "rocky_spire": partial(landscape.rock, distant=True),
    "cloud_bank": landscape.clouds,
    "sky_panorama": landscape.panorama,
    "ember_maple": partial(landscape.tree, style="maple"),
    "votive_rack": landscape.votive,
    "bridge_pier": architecture.bridge_pier,
}


def encode(im: Image.Image) -> bytes:
    buf = BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def materials() -> dict[str, bytes]:
    MATERIALS.mkdir(exist_ok=True, parents=True)
    with Image.open(SOURCES / "shrine_surfaces.png") as master:
        master = master.convert("RGB")
    tile = 512
    atlas = Image.new("RGB", (tile * 3, tile * 4), "white")
    palette = [
        ("#6f292f", "#ff8c59"),
        ("#28364e", "#92a9bc"),
        ("#61737f", "#b6c1c5"),
        ("#644c47", "#efd39a"),
        ("#998d94", "#ffedcc"),
        ("#423b47", "#ab9280"),
    ]
    for i, (shade, light) in enumerate(palette):
        x = i % 3
        y = i // 3
        a, b = master.size
        source = master.crop(
            (x * a // 3 + 2, y * b // 2 + 2, (x + 1) * a // 3 - 2, (y + 1) * b // 2 - 2)
        )
        source = source.resize((tile, tile), Image.Resampling.LANCZOS)
        values = ImageOps.autocontrast(ImageOps.grayscale(source), cutoff=1)
        graded = ImageOps.colorize(values, shade, light)
        result = Image.blend(graded, source, 0.22 if i == 1 else 0.12)
        atlas.paste(result, (x * tile, y * tile))
        if i == 2:
            # A dressed paving slab has one continuous cleft face. Crop single
            # stones out of the masonry study before mapping separate flagstones.
            for k, bounds in enumerate(((161, 144, 343, 271), (33, 343, 173, 458))):
                face = result.crop(bounds).resize(
                    (tile, tile), Image.Resampling.BICUBIC
                )
                face = Image.blend(
                    face, Image.new("RGB", face.size, (141, 151, 161)), 0.19
                )
                atlas.paste(face, ((k + 1) * tile, 2 * tile))
        elif i == 0:
            timber = ImageOps.colorize(values, "#4d3840", "#a77f6b")
            atlas.paste(timber, (tile, 3 * tile))
        elif i == 4:
            shoji = Image.blend(Image.new("RGB", result.size, "#ead9b6"), result, 0.13)
            ink = ImageDraw.Draw(shoji)
            for xx in (0, 128, 256, 384, 508):
                ink.rectangle((xx - 4, 0, xx + 3, 512), fill="#544749")
                ink.line((xx + 4, 0, xx + 4, 512), fill="#a78366", width=2)
            for yy in (2, 72, 154, 236, 318, 400, 488, 510):
                ink.rectangle((0, yy - 3, 512, yy + 3), fill="#655247")
                ink.line((0, yy + 4, 512, yy + 4), fill="#b29b7c", width=2)
            for xx in range(-128, 640, 64):
                ink.line((xx, 8, xx + 64, 66), fill="#9a856a", width=3)
                ink.line((xx + 64, 8, xx, 66), fill="#9a856a", width=3)
            ink.rectangle((2, 2, 509, 509), outline="#4c4142", width=12)
            atlas.paste(shoji, (0, 3 * tile))
    atlas.save(MATERIALS / "shrine_atlas.png", optimize=True)
    with Image.open(SOURCES / "shrine_botany.png") as leaf:
        foliage = leaf.convert("RGBA").resize((1024, 512), Image.Resampling.LANCZOS)
    foliage.save(MATERIALS / "shrine_branches.png", optimize=True)
    with Image.open(SOURCES / "cloud_sea.png") as raw:
        painting = raw.convert("RGB")
    # The painting spans 62 degrees of elevation. Extend its edge painting into
    # the zenith with a broad reflected bank that dissolves into the sky colour.
    # Using latitude keeps overhead views free of stretched vertical pixels.
    sw, sh = painting.size
    sky = Image.new("RGB", (sw, 1080))
    for row in range(sky.height):
        angle = 90 - 180 * row / (sky.height - 1)
        v = (36 - angle) / 62
        if v < 0:
            fraction = min(1.0, -v * 0.95)
            pos = fraction * 0.68
            flat = (115, 155, 175)
        elif v > 1:
            fraction = min(1.0, (v - 1) * 1.12)
            pos = 1 - fraction * 0.48
            flat = (145, 169, 192)
        else:
            fraction = 0.0
            pos = v
            flat = (0, 0, 0)
        sy = round(pos * (sh - 1))
        strip = painting.crop((0, sy, sw, sy + 1))
        if fraction:
            strip = Image.blend(
                strip,
                Image.new("RGB", strip.size, flat),
                fraction * fraction * (3 - 2 * fraction),
            )
        sky.paste(strip, (0, row))
    # The native material uses the detailed master; compact copies travel inside
    # the portable models so a modeller can open an individual GLB in isolation.
    return {
        "surface": encode(
            atlas.resize((384, 512), Image.Resampling.LANCZOS).quantize(colors=192)
        ),
        "leaves": encode(foliage.resize((512, 256), Image.Resampling.LANCZOS)),
        "sky": encode(sky),
    }


def main() -> None:
    tex = materials()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, builder in MODELS.items():
        model = Sculpture()
        builder(model)
        model.write(OUT / (name + ".glb"), tex)
        print(name, sum(len(p.indices) // 3 for p in model.parts.values()))


if __name__ == "__main__":
    main()
