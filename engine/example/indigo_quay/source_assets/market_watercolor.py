"""Bake watercolor base colour into the market's existing UV atlas and road footprint."""

from __future__ import annotations

from functools import cache
from math import cos, radians, sin, tau
from pathlib import Path
from random import Random

import numpy as np  # type: ignore[import-not-found]
from PIL import Image, ImageDraw, ImageFilter, ImageOps  # type: ignore[import-not-found]

from ..market import Placement, layout
from .market_harbor import paving
from .market_mesh import MarketMesh

PAINT = Path(__file__).resolve().parent / "paint"
OUT = PAINT.parents[1] / "assets" / "materials"
LANCZOS = Image.Resampling.LANCZOS


@cache
def master(name: str) -> Image.Image:
    with Image.open(PAINT / f"wash_market_{name}.png") as picture:
        return picture.convert("RGBA" if name == "botany" else "RGB")


def panel(name: str, index: int, size: int) -> Image.Image:
    im = master(name)
    half_w, half_h = im.width // 2, im.height // 2
    x, y = index % 2 * half_w, index // 2 * half_h
    return im.crop((x + 3, y + 3, x + half_w - 3, y + half_h - 3)).resize(
        (size, size), LANCZOS
    )


def diluted(im: Image.Image, paper: tuple[int, int, int], amount: float) -> Image.Image:
    return Image.blend(im, Image.new("RGB", im.size, paper), amount)


@cache
def backdrop() -> Image.Image:
    w, h = 3072, 1536
    top, sea = 330, 810
    sheet = master("sky")
    painting = sheet.resize((w, sea - top), LANCZOS)
    sky = Image.new("RGB", (w, h))
    sky.paste(painting, (0, top))
    # Continue the cerulean sky through the zenith and bridge the wrap seam.
    sky.paste(ImageOps.flip(painting.crop((0, 0, w, top))), (0, 0))
    lower = master("water").resize((w, h - sea), LANCZOS)
    horizon = painting.crop((0, painting.height - 1, w, painting.height)).resize(
        (w, 48)
    )
    seam = Image.new("L", (1, 48))
    seam.putdata([round(255 * (1 - j / 47) ** 2) for j in range(48)])
    lower.paste(horizon, (0, 0), seam.resize((w, 48)))
    sky.paste(lower, (0, sea))
    side = 96
    a = sky.crop((0, 0, side, h))
    b = ImageOps.mirror(sky.crop((w - side, 0, w, h)))
    fade = Image.new("L", (side, 1))
    fade.putdata([round(127 * (1 - i / (side - 1)) ** 2) for i in range(side)])
    mask = fade.resize((side, h))
    sky.paste(b, (0, 0), mask)
    sky.paste(ImageOps.mirror(a), (w - side, 0), ImageOps.mirror(mask))
    return sky


def foliage() -> Image.Image:
    """Repaint the established willow and wisteria silhouette, retaining its exact mask."""
    with Image.open(PAINT / "market_botany.png") as source:
        original = source.convert("RGBA")
    graphic = master("botany")
    out = Image.new("RGBA", original.size)
    width = original.width // 2
    for n in range(2):
        tile = original.crop((width * n, 0, width * (n + 1), original.height))
        old_alpha = tile.getchannel("A")
        bounds = old_alpha.point(lambda value: 255 if value > 60 else 0).getbbox()
        new = graphic.crop(
            (graphic.width * n // 2, 0, graphic.width * (n + 1) // 2, graphic.height)
        )
        new_bounds = (
            new.getchannel("A").point(lambda value: 255 if value > 60 else 0).getbbox()
        )
        assert bounds and new_bounds
        reg = new.crop(new_bounds).resize(
            (bounds[2] - bounds[0], bounds[3] - bounds[1]), LANCZOS
        )
        under = Image.new("RGBA", tile.size)
        under.paste(reg, bounds[:2])
        # Extend colour into internal holes and under alpha-tested edge texels. A
        # neutral paper/black matte would halo when the engine builds the mip chain.
        rgb = np.asarray(under.convert("RGB"), dtype=np.float32)
        alpha = np.asarray(under.getchannel("A"), dtype=np.float32) / 255
        color = np.empty_like(rgb)
        color[...] = (166, 139, 142) if n == 0 else (149, 161, 86)
        premul = Image.fromarray(np.uint8(rgb * alpha[..., None]))
        for radius in (48, 18, 5):
            aa = np.asarray(
                under.getchannel("A").filter(ImageFilter.GaussianBlur(radius)),
                dtype=np.float32,
            )
            cc = np.asarray(
                premul.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32
            )
            weight = np.minimum(1, aa / 24)[..., None]
            color = (
                color * (1 - weight)
                + (255 * cc / np.maximum(1, aa[..., None])) * weight
            )
        color = color * (1 - alpha[..., None]) + rgb * alpha[..., None]
        old_light = np.asarray(tile.convert("L"), dtype=np.float32)[..., None]
        body = np.clip(color * (0.85 + 0.21 * old_light / 255), 0, 255)
        tile = Image.fromarray(np.uint8(body))
        tile.putalpha(old_alpha)
        out.paste(tile, (n * width, 0))
    return out


def base_atlas(gate_sign: Image.Image, size: int = 768) -> Image.Image:
    atlas = Image.new("RGB", (size * 4, size * 4))
    for row, name in enumerate(("materials", "facades", "adverts")):
        for column in range(4):
            art = panel(name, column, size)
            if row == 0 and column == 3:
                art = diluted(art, (253, 240, 211), 0.32)
            atlas.paste(art, (column * size, row * size))
    # Stone faces, plaster elevations and the gate enamel share different
    # quadrants of the same cell in the shipping GLB layout.
    half = size // 2
    plaster = panel("goods", 1, half)
    stone = diluted(panel("materials", 0, half), (252, 234, 201), 0.28)
    masonry = plaster.resize((size, size), LANCZOS)
    masonry.paste(stone, (half, 0))
    masonry.paste(gate_sign.resize((half, half), LANCZOS), (0, half))
    cloth = diluted(panel("goods", 0, size), (251, 246, 234), 0.78)
    water = master("water").resize((size, size), LANCZOS)
    # The plain quadrant supports tints and little bright ripple glints.
    chips = diluted(plaster, (253, 250, 238), 0.83).resize((size, size), LANCZOS)
    glass = backdrop().crop((640, 585, 1170, 786)).resize((half, half), LANCZOS)
    glass = ImageOps.colorize(
        ImageOps.grayscale(glass), (82, 119, 140), (221, 230, 216)
    )
    chips.paste(glass, (half, 0))
    chips.paste(diluted(panel("goods", 2, half), (251, 244, 219), 0.16), (0, half))
    glaze = panel("goods", 3, half)
    # A small hard reserve differentiates glaze from the fruit's softer highlight.
    ink = ImageDraw.Draw(glaze)
    ink.polygon(
        [
            (half * 0.19, half * 0.30),
            (half * 0.225, half * 0.265),
            (half * 0.242, half * 0.265),
            (half * 0.224, half * 0.285),
            (half * 0.198, half * 0.312),
        ],
        fill=(255, 254, 243),
    )
    chips.paste(glaze, (half, half))
    for i, tile in enumerate((masonry, cloth, water, chips)):
        atlas.paste(tile, (i * size, 3 * size))
    return atlas


def _road_paint() -> Image.Image:
    """Map pigments over the complete street footprint, x [-12,12], z [-12,118]."""
    width, height = 768, 4096
    yy, xx = np.ogrid[:height, :width]
    rng = Random(1482)
    source = np.asarray(panel("materials", 0, 512), dtype=np.float32)

    def wash(u: np.ndarray, v: np.ndarray) -> np.ndarray:
        # Reflection makes the large washes continuous as their brush direction changes.
        ix = np.int32(np.abs((u % 2) - 1) * 511)
        iy = np.int32(np.abs((v % 2) - 1) * 511)
        return source[iy, ix]

    x = xx * (24 / width) - 12
    z = yy * (130 / height) - 12
    coarse = wash(
        x * 0.071 + z * 0.085 + 0.07 * np.sin(z * 0.23),
        z * 0.166 - x * 0.095 + 0.14 * np.cos(x * 0.59),
    )
    extra = wash(
        x * 0.16 - z * 0.039 + 0.21 * np.sin(z * 0.31),
        x * 0.048 + z * 0.22 + 0.19 * np.sin(x * 0.21),
    )
    ground = np.uint8(
        np.clip(0.53 * coarse + 0.24 * extra + 0.23 * np.array([251, 225, 178]), 0, 255)
    )
    sheet = Image.fromarray(ground)
    painter = ImageDraw.Draw(sheet, "RGBA")
    joints: list[tuple[float, float, float, float]] = []
    paving(MarketMesh(), joints)
    for p in layout(False):
        if p.name != "paving":
            continue

        def coord(u: float, v: float, p: Placement = p) -> tuple[float, float]:
            return (
                (p.x + p.size[0] * u + 12) * width / 24,
                (p.z + p.size[2] * v + 12) * height / 130,
            )

        for l, r, t, b in joints:
            if rng.random() > 0.36:
                continue
            # Irregular partial marks at real stone joints. Modules at other world
            # positions have different brush passes even though the stone mesh repeats.
            horizontal = rng.random() < 0.57
            fraction = rng.uniform(0.06, 0.68)
            x1, z1 = (
                (l + (r - l) * fraction, t)
                if horizontal
                else (l, t + (b - t) * fraction)
            )
            extent = rng.uniform(0.06, 0.42)
            xx0, yy0 = coord(x1, z1)
            for _ in range(rng.choice((1, 1, 2, 3))):
                end = coord(
                    x1 + extent if horizontal else x1,
                    z1 if horizontal else z1 + extent * 0.62,
                )
                if horizontal:
                    mid = ((xx0 + end[0]) / 2, yy0 + rng.uniform(-0.8, 0.8))
                else:
                    mid = (xx0 + rng.uniform(-0.65, 0.65), (yy0 + end[1]) / 2)
                strength = rng.randrange(82, 189)
                color = rng.choice(
                    (
                        (98, 98, 125, strength),
                        (120, 114, 131, strength),
                        (137, 113, 100, strength),
                    )
                )
                painter.line(
                    ((xx0, yy0), mid, end), fill=color, width=rng.choice((1, 1, 2))
                )
                # Directional paper catches a broken lower edge of the same joint.
                if rng.random() < 0.51:
                    painter.line(
                        (
                            (xx0 + 1.1, yy0 + 1),
                            ((mid[0] + end[0]) * 0.5, (mid[1] + end[1]) * 0.5 + 1.1),
                        ),
                        fill=(255, 246, 220, 174),
                        width=1,
                    )
                x1 += (extent + 0.045) if horizontal else 0
                z1 += 0 if horizontal else extent * 0.62 + 0.033
                xx0, yy0 = coord(x1, z1)
                extent *= 0.52
    # Compose deposits at the actual footings. They stay at the same address in the
    # road painting after a stall is damaged or repaired. The middle lane stays clear.
    footprint = Image.new("RGBA", sheet.size)
    dry = ImageDraw.Draw(footprint)
    deposits = Random(7219)
    for place in layout(False):
        if place.name.startswith("wares_") and place.state not in ("spill", "mended"):
            feet = [
                (-2.25, 0.54),
                (-0.0, 0.54),
                (2.25, 0.54),
                (-2.25, -0.56),
                (0.0, -0.56),
                (2.25, -0.56),
            ]
        elif place.name in ("crates", "berth", "willow"):
            feet = [(-0.42, -0.15), (0.37, 0.27), (-0.21, 0.41)]
        elif place.name == "quay":
            feet = [(j * 0.79, -0.12) for j in range(-4, 5)]
        else:
            continue
        angle = radians(place.yaw)
        for fx, fz in feet:
            xx = (
                place.x
                + fx * place.size[0] * cos(angle)
                + fz * place.size[2] * sin(angle)
            )
            zz = (
                place.z
                - fx * place.size[0] * sin(angle)
                + fz * place.size[2] * cos(angle)
            )
            if not -12 < xx < 12 or not -12 < zz < 118:
                continue
            for _ in range(deposits.randint(8, 16)):
                cx = (xx + 12 + deposits.gauss(0, 0.16)) * width / 24
                cy = (zz + 12 + deposits.gauss(0, 0.13)) * height / 130
                radius = deposits.uniform(2.4, 8.4)
                pool = []
                for n in range(11):
                    a = tau * n / 11
                    r = radius * deposits.uniform(0.65, 1.1)
                    pool.append((cx + r * cos(a), cy + r * 0.83 * sin(a)))
                shade = deposits.choice(
                    ((118, 128, 82), (145, 138, 89), (154, 132, 96), (167, 141, 95))
                )
                dry.polygon(pool, (*shade, deposits.randrange(26, 72)))
    return Image.alpha_composite(sheet.convert("RGBA"), footprint).convert("RGB")


def ground_maps() -> None:
    _road_paint().save(OUT / "limestone.png", compress_level=8)
    mineral = (
        np.asarray(panel("materials", 0, 512).convert("L"), dtype=np.float32) / 255
    )
    dx = np.roll(mineral, 1, 1) - np.roll(mineral, -1, 1)
    dy = np.roll(mineral, 1, 0) - np.roll(mineral, -1, 0)
    rough = np.clip(0.88 + np.abs(dx) * 0.4, 0.86, 0.97)
    normal = np.stack(
        (
            0.5 + np.clip(dx * 0.3, -0.14, 0.14),
            0.5 + np.clip(dy * 0.3, -0.14, 0.14),
            rough,
        ),
        axis=2,
    )
    Image.fromarray(np.uint8(normal * 255)).save(
        OUT / "limestone_relief.png", compress_level=8
    )


def prepare(mesh: MarketMesh, name: str) -> None:
    """Lift absorbing tints to leave room for pale washes after multiplication."""
    part = mesh.parts.get("surface")
    if part is None:
        return
    colors = []
    for color, uv, pos in zip(part.colors, part.uvs, part.positions, strict=True):
        cell = int(uv[0] * 4) + 4 * int(uv[1] * 4)
        if cell in (0, 1, 2, 3):
            paper = 0.48 if (cell != 1 or color[0] > color[2]) else 0.29
        elif cell == 14:
            paper = 0.69
        elif cell == 13:
            paper = 0.12
        elif cell == 15:
            paper = 0.17
        elif cell == 12:
            paper = 0.23 if name != "paving" else 0.0
        else:
            paper = 0.34
        # Coloured canvas panels have narrow local UV islands for every fold.
        # Dilution follows a continuous local coordinate across the entire hem.
        if cell == 13 and (name.startswith("awning") or name == "suncloth"):
            x, y, z = pos
            highlight = (0.5 + 0.5 * cos(z * 2.4 + x * 0.6)) ** 3
            paper += 0.16 * highlight * max(0.0, min(1.0, 3.38 - y))
        r, g, b = (min(255, round(c + (255 - c) * paper)) for c in color)
        colors.append((r, g, b))
    part.colors[:] = colors
