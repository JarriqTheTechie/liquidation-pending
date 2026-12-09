"""Game Interface system: custom font atlases, project HUD runtime, and menu screen overlays."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import re
from typing import Any
import unicodedata

from .assets import AssetDirectory, TextureData
from .audio import Audio
from .geometry import Color, WHITE
from .input import Controls, GamepadButton, Key, MouseButton
from .menu import MenuButton, MenuFocus
from .mesh_builder import AtlasRegion
from .scene import Scene
from .ui import Anchor, FilledRect, FontAtlas, Image, Label, Overlay, ScreenLayout, TextAlign


_FONT_ID_RE = re.compile(r"^[a-zA-Z0-9_.-]+$")
_PUNCTUATION: dict[str, str | int | None] = {
    "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2014": "-", "\u2013": "-", "\u2026": "...",
    "\u00b7": "|",
}
_ANCHOR_ALIASES = {
    "top-left": "top-left", "top_left": "top-left", "topleft": "top-left",
    "top-center": "top-center", "top_center": "top-center", "topcenter": "top-center",
    "top-right": "top-right", "top_right": "top-right", "topright": "top-right",
    "center-left": "center-left", "center_left": "center-left", "centerleft": "center-left",
    "center": "center", "middle": "center",
    "center-right": "center-right", "center_right": "center-right", "centerright": "center-right",
    "bottom-left": "bottom-left", "bottom_left": "bottom-left", "bottomleft": "bottom-left",
    "bottom-center": "bottom-center", "bottom_center": "bottom-center", "bottomcenter": "bottom-center",
    "bottom-right": "bottom-right", "bottom_right": "bottom-right", "bottomright": "bottom-right",
}

# Cache keyed by (resolved_root, normalized_font_file) -> (mtime_ns, file_size, FontAtlas).
_FONT_CACHE: dict[tuple[Path, str], tuple[int, int, FontAtlas]] = {}

_UI_MUSIC_CHANNEL = "__game_ui_music__"


# ---------------------------------------------------------------------------
# Color & text helpers
# ---------------------------------------------------------------------------

def parse_hex_color(value: str | Color | None, fallback: Color = WHITE) -> Color:
    """Parse #RGB, #RRGGBB, or #RRGGBBAA into a linear-ish normalized Color."""
    if isinstance(value, Color):
        return value
    if not isinstance(value, str):
        return fallback
    raw = value.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    elif len(raw) == 4:
        raw = "".join(ch * 2 for ch in raw[:3])
    elif len(raw) == 8:
        raw = raw[:6]
    if len(raw) != 6:
        return fallback
    try:
        r = int(raw[0:2], 16) / 255.0
        g = int(raw[2:4], 16) / 255.0
        b = int(raw[4:6], 16) / 255.0
    except ValueError:
        return fallback
    return Color(r, g, b)


def _parse_hex_rgba(value: str | None, fallback: tuple[int, int, int, int] = (20, 20, 18, 255)) -> tuple[int, int, int, int]:
    if not isinstance(value, str):
        return fallback
    raw = value.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw) + "ff"
    elif len(raw) == 4:
        raw = "".join(ch * 2 for ch in raw)
    elif len(raw) == 6:
        raw += "ff"
    if len(raw) != 8:
        return fallback
    try:
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16), int(raw[6:8], 16))
    except ValueError:
        return fallback


def sanitize_ui_text(text: str, font: FontAtlas | None = None) -> str:
    """Normalize text so every character exists in the active font atlas (or printable ASCII)."""
    normalized = text.translate(str.maketrans(_PUNCTUATION))
    stripped = "".join(
        ch for ch in unicodedata.normalize("NFKD", normalized)
        if not unicodedata.combining(ch)
    )
    glyphs = font.glyphs if font is not None else None
    fallback_ch = "?" if (glyphs is None or "?" in glyphs) else " "
    out: list[str] = []
    for ch in stripped:
        if ch == "\n":
            out.append(ch)
        elif glyphs is not None:
            out.append(ch if ch in glyphs else fallback_ch)
        else:
            out.append(ch if 32 <= ord(ch) <= 126 else fallback_ch)
    return "".join(out)


def _normalize_anchor(value: Any) -> str:
    if isinstance(value, Anchor):
        return _ANCHOR_ALIASES[value.name.lower()]
    if isinstance(value, str):
        key = value.strip().lower().replace(" ", "-")
        if key in _ANCHOR_ALIASES:
            return _ANCHOR_ALIASES[key]
    return "top-left"


def _clamp01(value: Any, default: float = 1.0) -> float:
    if type(value) in (int, float) and math.isfinite(value):
        return max(0.0, min(1.0, float(value)))
    return default


def _finite_float(value: Any, default: float = 0.0) -> float:
    if type(value) in (int, float) and math.isfinite(value):
        return float(value)
    return default


def _opt_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else None
    return None


def _rel_posix(root: Path, relative: str) -> str:
    rel = Path(relative)
    resolved_root = root.resolve()
    target = (resolved_root / rel).resolve()
    if rel.anchor or not target.is_relative_to(resolved_root):
        raise ValueError(f"{relative!r} must be relative to project root {resolved_root}")
    return target.relative_to(resolved_root).as_posix()


# ---------------------------------------------------------------------------
# 9-point anchor layout math (exact across all aspect ratios)
# ---------------------------------------------------------------------------

def _anchor_axes(anchor: str) -> tuple[str, str]:
    norm = _normalize_anchor(anchor)
    if norm == "center":
        return "center", "center"
    v, h = norm.split("-", 1)
    return h, v


def anchored_layout(
    anchor: str,
    x: float,
    y: float,
    *,
    width: float | None = None,
    height: float | None = None,
    ref_height: float = 1080.0,
    tint: Color = WHITE,
    opacity: float = 1.0,
    rotation_degrees: float = 0.0,
    visible: bool = True,
) -> ScreenLayout:
    """Create a ScreenLayout supporting all 9 anchor points accurately at any aspect ratio."""
    h_axis, v_axis = _anchor_axes(anchor)
    elem_h = height if height is not None else 0.0

    if h_axis == "center":
        engine_anchor = Anchor.CENTER
        inset_x = x
        if v_axis == "top":
            inset_y = y - 0.5 * ref_height + 0.5 * elem_h
        elif v_axis == "bottom":
            inset_y = 0.5 * (ref_height - elem_h) - y
        else:
            inset_y = y
    elif h_axis == "left":
        inset_x = x
        if v_axis == "top":
            engine_anchor = Anchor.TOP_LEFT
            inset_y = y
        elif v_axis == "bottom":
            engine_anchor = Anchor.BOTTOM_LEFT
            inset_y = y
        else:
            engine_anchor = Anchor.TOP_LEFT
            inset_y = 0.5 * (ref_height - elem_h) + y
    else:  # right
        inset_x = x
        if v_axis == "top":
            engine_anchor = Anchor.TOP_RIGHT
            inset_y = y
        elif v_axis == "bottom":
            engine_anchor = Anchor.BOTTOM_RIGHT
            inset_y = y
        else:
            engine_anchor = Anchor.TOP_RIGHT
            inset_y = 0.5 * (ref_height - elem_h) + y

    return ScreenLayout(
        anchor=engine_anchor,
        inset_x=inset_x,
        inset_y=inset_y,
        width=width,
        height=height,
        rotation_degrees=rotation_degrees,
        tint=tint,
        opacity=max(0.0, min(1.0, opacity)),
        visible=visible,
        reference_height=ref_height,
    )


def child_in_box_layout(
    anchor: str,
    parent_x: float,
    parent_y: float,
    parent_w: float,
    parent_h: float,
    local_x: float,
    local_y: float,
    child_w: float | None,
    child_h: float,
    *,
    ref_height: float = 1080.0,
    tint: Color = WHITE,
    opacity: float = 1.0,
    rotation_degrees: float = 0.0,
    visible: bool = True,
    center_h: bool = False,
) -> ScreenLayout:
    """Position a child inside an anchored parent box at (local_x, local_y) from the parent's top-left."""
    h_axis, v_axis = _anchor_axes(anchor)
    cw = child_w if child_w is not None else parent_w

    if h_axis == "center":
        engine_anchor = Anchor.CENTER
        if center_h:
            inset_x = parent_x + (local_x + cw * 0.5 - parent_w * 0.5) if child_w is not None else parent_x
        else:
            inset_x = parent_x + local_x + 0.5 * (cw - parent_w)
        if v_axis == "top":
            inset_y = (parent_y + local_y) - 0.5 * ref_height + 0.5 * child_h
        elif v_axis == "bottom":
            inset_y = (0.5 * ref_height - parent_h - parent_y + local_y) + 0.5 * child_h
        else:
            inset_y = parent_y + local_y + 0.5 * (child_h - parent_h)
    elif h_axis == "left":
        inset_x = parent_x + local_x
        if v_axis == "top":
            engine_anchor = Anchor.TOP_LEFT
            inset_y = parent_y + local_y
        elif v_axis == "bottom":
            engine_anchor = Anchor.BOTTOM_LEFT
            inset_y = parent_y + (parent_h - child_h) - local_y
        else:
            engine_anchor = Anchor.TOP_LEFT
            inset_y = 0.5 * (ref_height - parent_h) + parent_y + local_y
    else:  # right
        inset_x = parent_x + (parent_w - cw) - local_x
        if v_axis == "top":
            engine_anchor = Anchor.TOP_RIGHT
            inset_y = parent_y + local_y
        elif v_axis == "bottom":
            engine_anchor = Anchor.BOTTOM_RIGHT
            inset_y = parent_y + (parent_h - child_h) - local_y
        else:
            engine_anchor = Anchor.TOP_RIGHT
            inset_y = 0.5 * (ref_height - parent_h) + parent_y + local_y

    return ScreenLayout(
        anchor=engine_anchor,
        inset_x=inset_x,
        inset_y=inset_y,
        width=child_w,
        height=child_h,
        rotation_degrees=rotation_degrees,
        tint=tint,
        opacity=max(0.0, min(1.0, opacity)),
        visible=visible,
        reference_height=ref_height,
    )


# ---------------------------------------------------------------------------
# Font Atlas Discovery, Baking & Runtime Loading
# ---------------------------------------------------------------------------

def _font_search_dirs() -> list[Path]:
    dirs: list[Path] = []
    windir = os.environ.get("WINDIR")
    if windir:
        dirs.append(Path(windir) / "Fonts")
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        dirs.append(Path(local_app) / "Microsoft" / "Windows" / "Fonts")
    for candidate in (
        Path(r"C:\Windows\Fonts"),
        Path("/usr/share/fonts/truetype"),
        Path("/usr/share/fonts"),
        Path("/System/Library/Fonts"),
        Path("/Library/Fonts"),
    ):
        if candidate not in dirs and candidate.is_dir():
            dirs.append(candidate)
    return [d for d in dirs if d.is_dir()]


def _find_system_font(candidates: tuple[str, ...], search_dirs: list[Path]) -> Path | None:
    for directory in search_dirs:
        for filename in candidates:
            direct = directory / filename
            if direct.is_file():
                return direct
    for directory in search_dirs:
        lower_targets = {name.lower() for name in candidates}
        try:
            for item in directory.iterdir():
                if item.is_file() and item.name.lower() in lower_targets:
                    return item
        except OSError:
            continue
    return None


def discover_starter_system_fonts() -> list[dict[str, Any]]:
    """Return curated starter font presets mapped to real installed .ttf files."""
    search_dirs = _font_search_dirs()
    presets = (
        (
            "clean-sans",
            "Clean Sans",
            "Crisp humanist sans-serif for HUD readouts, prompts, and menus.",
            ("segoeui.ttf", "arial.ttf", "calibri.ttf", "DejaVuSans.ttf"),
            28,
            0,
            True,
        ),
        (
            "editorial-serif",
            "Editorial Serif",
            "Classic literary serif for titles, lore panels, and dialogue.",
            ("georgia.ttf", "times.ttf", "pala.ttf", "DejaVuSerif.ttf"),
            32,
            1,
            True,
        ),
        (
            "carved-display",
            "Carved Display",
            "Bold sculpted serif for logos, banners, and screen headers.",
            ("georgiab.ttf", "palab.ttf", "timesbd.ttf", "arialbd.ttf", "DejaVuSerif-Bold.ttf"),
            44,
            2,
            True,
        ),
        (
            "tactile-mono",
            "Tactile Mono",
            "Clean monospace face for counters, timers, and stats.",
            ("consola.ttf", "lucon.ttf", "cour.ttf", "DejaVuSansMono.ttf"),
            24,
            0,
            False,
        ),
    )
    results: list[dict[str, Any]] = []
    for preset_id, label, description, candidates, default_size, default_outline, default_shadow in presets:
        path = _find_system_font(candidates, search_dirs)
        if path is not None:
            results.append({
                "id": preset_id,
                "name": label,
                "description": description,
                "ttfPath": str(path),
                "defaultSize": default_size,
                "defaultOutline": default_outline,
                "defaultShadow": default_shadow,
            })
    return results


def bake_font_atlas(
    ttf_path: Path,
    project_root: Path,
    font_id: str,
    name: str,
    *,
    size: int = 32,
    scale: int = 2,
    outline: int = 0,
    outline_color: str = "#141412",
    shadow: bool = False,
) -> dict[str, Any]:
    """Rasterize printable ASCII (32..126) from a TTF into fonts/<font_id>.png and .font.json."""
    from PIL import Image as PilImage, ImageDraw, ImageFont

    ttf = Path(ttf_path)
    root = Path(project_root).resolve()
    if not ttf.is_file():
        raise FileNotFoundError(f"Font file not found: {ttf}")
    if not isinstance(font_id, str) or not _FONT_ID_RE.fullmatch(font_id) or font_id in (".", ".."):
        raise ValueError(f"Invalid font_id {font_id!r}")
    if type(size) is not int or size < 4:
        raise ValueError("Font size must be an integer >= 4")
    if type(scale) is not int or scale < 1:
        raise ValueError("Font scale must be a positive integer")
    if type(outline) is not int or outline < 0:
        raise ValueError("Font outline must be a nonnegative integer")

    pixel_size = size * scale
    stroke_width = outline * scale
    shadow_dx = scale if shadow else 0
    shadow_dy = scale * 2 if shadow else 0
    outline_rgba = _parse_hex_rgba(outline_color, (20, 20, 18, 255))
    shadow_rgba = (12, 12, 14, 155)

    font = ImageFont.truetype(str(ttf), pixel_size)
    ascent, descent = font.getmetrics()
    characters = [chr(code) for code in range(32, 127)]

    # Measure vertical extents across all glyphs so every glyph shares a uniform baseline & height.
    scratch = PilImage.new("RGBA", (16, 16), (0, 0, 0, 0))
    measure_draw = ImageDraw.Draw(scratch)
    bboxes: dict[str, tuple[int, int, int, int] | None] = {}
    advances: dict[str, float] = {}
    min_top = 0
    max_bottom = ascent + descent

    for ch in characters:
        advances[ch] = float(font.getlength(ch))
        if ch == " ":
            bboxes[ch] = None
            continue
        box = measure_draw.textbbox((0, 0), ch, font=font, stroke_width=stroke_width)
        bboxes[ch] = box
        if box[1] < min_top:
            min_top = box[1]
        if box[3] > max_bottom:
            max_bottom = box[3]

    y_draw = max(0, -min_top) + stroke_width
    raw_height = max(ascent + descent, max_bottom - min(0, min_top)) + stroke_width * 2 + shadow_dy
    cell_h = max(scale, ((int(math.ceil(raw_height)) + scale - 1) // scale) * scale)

    glyph_metrics: dict[str, tuple[int, int]] = {}  # ch -> (cell_w, x_draw)
    for ch in characters:
        adv = advances[ch]
        box = bboxes[ch]
        if box is None:
            raw_w = max(float(scale), adv)
            x_draw = 0
        else:
            left, _, right, _ = box
            x_draw = max(0, -left) + stroke_width
            span = (right - min(0, left)) + stroke_width * 2
            raw_w = max(adv + stroke_width, float(span)) + shadow_dx
        cell_w = max(scale, ((int(math.ceil(raw_w)) + scale - 1) // scale) * scale)
        glyph_metrics[ch] = (cell_w, x_draw)

    # Shelf-pack glyphs neatly with a gutter so bilinear filtering never bleeds across neighbors.
    gutter = max(2, scale)
    max_glyph_w = max(w for w, _ in glyph_metrics.values())
    total_w_est = sum(w + gutter for w, _ in glyph_metrics.values())
    target_row_w = max(max_glyph_w + gutter * 2, int(math.ceil(math.sqrt(total_w_est * (cell_h + gutter)))))
    target_row_w = ((target_row_w + scale - 1) // scale) * scale

    placements: dict[str, tuple[int, int, int, int]] = {}
    cursor_x = gutter
    cursor_y = gutter
    atlas_w = gutter
    for ch in characters:
        cw, _ = glyph_metrics[ch]
        if cursor_x > gutter and cursor_x + cw + gutter > target_row_w:
            cursor_x = gutter
            cursor_y += cell_h + gutter
        placements[ch] = (cursor_x, cursor_y, cw, cell_h)
        cursor_x += cw + gutter
        if cursor_x > atlas_w:
            atlas_w = cursor_x
    atlas_h = cursor_y + cell_h + gutter

    atlas = PilImage.new("RGBA", (atlas_w, atlas_h), (0, 0, 0, 0))
    glyphs_json: dict[str, dict[str, int]] = {}

    for ch in characters:
        gx, gy, cw, ch_h = placements[ch]
        _, x_draw = glyph_metrics[ch]
        glyphs_json[ch] = {"x": gx, "y": gy, "w": cw, "h": ch_h}
        if ch == " ":
            continue

        fg_cell = PilImage.new("RGBA", (cw, ch_h), (0, 0, 0, 0))
        fg_draw = ImageDraw.Draw(fg_cell)
        if stroke_width > 0:
            fg_draw.text(
                (x_draw, y_draw),
                ch,
                font=font,
                fill=(255, 255, 255, 255),
                stroke_width=stroke_width,
                stroke_fill=outline_rgba,
            )
        else:
            fg_draw.text((x_draw, y_draw), ch, font=font, fill=(255, 255, 255, 255))

        if shadow:
            shadow_cell = PilImage.new("RGBA", (cw, ch_h), (0, 0, 0, 0))
            shadow_draw = ImageDraw.Draw(shadow_cell)
            if stroke_width > 0:
                shadow_draw.text(
                    (x_draw + shadow_dx, y_draw + shadow_dy),
                    ch,
                    font=font,
                    fill=shadow_rgba,
                    stroke_width=stroke_width,
                    stroke_fill=shadow_rgba,
                )
            else:
                shadow_draw.text((x_draw + shadow_dx, y_draw + shadow_dy), ch, font=font, fill=shadow_rgba)
            composed = PilImage.alpha_composite(shadow_cell, fg_cell)
        else:
            composed = fg_cell

        atlas.paste(composed, (gx, gy))

    fonts_dir = root / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    texture_rel = f"fonts/{font_id}.png"
    font_file_rel = f"fonts/{font_id}.font.json"
    atlas.save(root / texture_rel, format="PNG")

    font_doc = {
        "version": 1,
        "id": font_id,
        "name": name,
        "source": ttf.name,
        "texture": texture_rel,
        "size": size,
        "scale": scale,
        "outline": outline,
        "outlineColor": outline_color,
        "shadow": bool(shadow),
        "glyphs": glyphs_json,
    }
    (root / font_file_rel).write_text(json.dumps(font_doc, indent=2) + "\n", encoding="utf-8")

    # Invalidate cached atlas if re-baked.
    _FONT_CACHE.pop((root, font_file_rel), None)

    return {
        "id": font_id,
        "name": name,
        "file": font_file_rel,
        "texture": texture_rel,
        "size": size,
        "outline": outline,
        "outlineColor": outline_color,
        "shadow": bool(shadow),
    }


def load_font_atlas(root: Path, font_file: str) -> FontAtlas:
    """Load a baked font atlas JSON + PNG purely through engine.assets (no Pillow)."""
    resolved_root = Path(root).resolve()
    assets = AssetDirectory(resolved_root)
    font_path = assets._path(font_file)
    norm_key = font_path.relative_to(resolved_root).as_posix()
    stat = font_path.stat()
    cache_key = (resolved_root, norm_key)
    cached = _FONT_CACHE.get(cache_key)
    if cached is not None and cached[:2] == (stat.st_mtime_ns, stat.st_size):
        return cached[2]

    meta = json.loads(font_path.read_text(encoding="utf-8"))
    if not isinstance(meta, dict) or meta.get("version") != 1:
        raise ValueError(f"{font_path}: expected font atlas version 1")
    texture_ref = meta.get("texture")
    if not isinstance(texture_ref, str) or not texture_ref:
        raise ValueError(f"{font_path}: missing texture path")
    raw_glyphs = meta.get("glyphs")
    if not isinstance(raw_glyphs, dict) or not raw_glyphs:
        raise ValueError(f"{font_path}: missing glyphs table")
    scale = meta.get("scale", 1)
    if type(scale) is not int or scale < 1:
        raise ValueError(f"{font_path}: scale must be a positive integer")

    texture = assets.texture(texture_ref)
    glyphs: dict[str, AtlasRegion] = {}
    for ch, box in raw_glyphs.items():
        if not isinstance(ch, str) or len(ch) != 1 or not isinstance(box, dict):
            raise ValueError(f"{font_path}: invalid glyph entry {ch!r}")
        glyphs[ch] = AtlasRegion(int(box["x"]), int(box["y"]), int(box["w"]), int(box["h"]))

    atlas = FontAtlas(texture, glyphs, scale=scale)
    _FONT_CACHE[cache_key] = (stat.st_mtime_ns, stat.st_size, atlas)
    return atlas


# ---------------------------------------------------------------------------
# ui.json Schema Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class FontEntry:
    id: str
    name: str
    file: str
    size: int = 32
    outline: int = 0
    outline_color: str = "#141412"
    shadow: bool = False

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FontEntry:
        return cls(
            id=str(data["id"]),
            name=str(data.get("name") or data["id"]),
            file=str(data["file"]),
            size=int(data.get("size", 32)),
            outline=int(data.get("outline", 0)),
            outline_color=str(data.get("outlineColor", "#141412")),
            shadow=bool(data.get("shadow", False)),
        )


@dataclass(frozen=True, slots=True)
class DialogueBoxTheme:
    anchor: str = "bottom-center"
    height: float = 220.0
    margin: float = 36.0
    background_texture: str | None = None
    speaker_color: str | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DialogueBoxTheme:
        return cls(
            anchor=_normalize_anchor(data.get("anchor", "bottom-center")),
            height=_finite_float(data.get("height"), 220.0),
            margin=_finite_float(data.get("margin"), 36.0),
            background_texture=_opt_str(data.get("backgroundTexture")),
            speaker_color=_opt_str(data.get("speakerColor")),
        )


@dataclass(frozen=True, slots=True)
class UiThemeConfig:
    display_font: str | None = None
    ui_font: str | None = None
    dialogue_font: str | None = None
    accent_color: str = "#e6b85c"
    panel_color: str = "#141821"
    panel_opacity: float = 0.92
    border_color: str = "#3a4354"
    text_color: str = "#f4f1ea"
    muted_color: str = "#a6adb8"
    dialogue_box: DialogueBoxTheme | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> UiThemeConfig:
        if not isinstance(data, Mapping):
            return cls()
        raw_dialogue = data.get("dialogueBox")
        dialogue_box = DialogueBoxTheme.from_dict(raw_dialogue) if isinstance(raw_dialogue, Mapping) else None
        return cls(
            display_font=_opt_str(data.get("displayFont")),
            ui_font=_opt_str(data.get("uiFont")),
            dialogue_font=_opt_str(data.get("dialogueFont")),
            accent_color=str(data.get("accentColor") or "#e6b85c"),
            panel_color=str(data.get("panelColor") or "#141821"),
            panel_opacity=_clamp01(data.get("panelOpacity"), 0.92),
            border_color=str(data.get("borderColor") or "#3a4354"),
            text_color=str(data.get("textColor") or "#f4f1ea"),
            muted_color=str(data.get("mutedColor") or "#a6adb8"),
            dialogue_box=dialogue_box,
        )


@dataclass(frozen=True, slots=True)
class HudWidgetConfig:
    id: str
    kind: str  # "bar" | "pips" | "graphic" | "label"
    name: str
    anchor: str = "top-left"
    x: float = 0.0
    y: float = 0.0
    opacity: float = 1.0
    # Shared binding fields
    binding: str = "text"
    variable: str | None = None
    max_value: float | None = None
    # Bar fields
    width: float = 240.0
    height: float = 28.0
    fill_color: str = "#d94f4f"
    back_color: str = "#1c1f29"
    border_color: str | None = None
    frame_texture: str | None = None
    fill_texture: str | None = None
    show_text: bool = False
    label: str = ""
    font: str | None = None
    text_color: str = "#f4f1ea"
    # Pips fields
    max_count: int = 5
    pip_size: float = 28.0
    gap: float = 8.0
    full_texture: str | None = None
    empty_texture: str | None = None
    full_color: str = "#e6b85c"
    empty_color: str = "#323746"
    # Graphic fields
    texture: str | None = None
    material: str | None = None
    rotation: float = 0.0
    # Label fields
    text: str = ""
    color: str = "#f4f1ea"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> HudWidgetConfig:
        kind = str(data.get("kind", "label"))
        if kind not in ("bar", "pips", "graphic", "label"):
            raise ValueError(f"Unsupported HUD widget kind {kind!r}")
        pos = data.get("position")
        px = _finite_float(pos.get("x"), 0.0) if isinstance(pos, Mapping) else _finite_float(data.get("x"), 0.0)
        py = _finite_float(pos.get("y"), 0.0) if isinstance(pos, Mapping) else _finite_float(data.get("y"), 0.0)
        raw_max = data.get("maxValue")
        max_value = _finite_float(raw_max, 0.0) if raw_max is not None else None
        return cls(
            id=str(data.get("id") or f"widget-{kind}"),
            kind=kind,
            name=str(data.get("name") or data.get("id") or kind),
            anchor=_normalize_anchor(data.get("anchor", "top-left")),
            x=px,
            y=py,
            opacity=_clamp01(data.get("opacity"), 1.0),
            binding=str(data.get("binding") or ("health" if kind in ("bar", "pips") else "text")),
            variable=_opt_str(data.get("variable")),
            max_value=max_value,
            width=max(0.0, _finite_float(data.get("width"), 240.0)),
            height=max(1.0, _finite_float(data.get("height"), 28.0)),
            fill_color=str(data.get("fillColor") or "#d94f4f"),
            back_color=str(data.get("backColor") or "#1c1f29"),
            border_color=_opt_str(data.get("borderColor")),
            frame_texture=_opt_str(data.get("frameTexture")),
            fill_texture=_opt_str(data.get("fillTexture")),
            show_text=bool(data.get("showText", False)),
            label=str(data.get("label") or ""),
            font=_opt_str(data.get("font")),
            text_color=str(data.get("textColor") or data.get("color") or "#f4f1ea"),
            max_count=max(1, int(data.get("maxCount", 5))),
            pip_size=max(2.0, _finite_float(data.get("pipSize"), 28.0)),
            gap=max(0.0, _finite_float(data.get("gap"), 8.0)),
            full_texture=_opt_str(data.get("fullTexture")),
            empty_texture=_opt_str(data.get("emptyTexture")),
            full_color=str(data.get("fullColor") or "#e6b85c"),
            empty_color=str(data.get("emptyColor") or "#323746"),
            texture=_opt_str(data.get("texture")),
            material=_opt_str(data.get("material")),
            rotation=_finite_float(data.get("rotation"), 0.0),
            text=str(data.get("text") or ""),
            color=str(data.get("color") or data.get("textColor") or "#f4f1ea"),
        )


@dataclass(frozen=True, slots=True)
class HudConfig:
    enabled: bool = True
    widgets: tuple[HudWidgetConfig, ...] = ()
    room_overrides: Mapping[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> HudConfig:
        if not isinstance(data, Mapping):
            return cls(enabled=False)
        raw_widgets = data.get("widgets", [])
        widgets = tuple(HudWidgetConfig.from_dict(w) for w in raw_widgets if isinstance(w, Mapping))
        raw_overrides = data.get("roomOverrides")
        overrides: dict[str, str] = {}
        if isinstance(raw_overrides, Mapping):
            for room_id, mode in raw_overrides.items():
                if isinstance(room_id, str) and mode in ("project", "custom", "hidden"):
                    overrides[room_id] = str(mode)
        return cls(
            enabled=bool(data.get("enabled", True)),
            widgets=widgets,
            room_overrides=overrides,
        )


@dataclass(frozen=True, slots=True)
class MenuButtonConfig:
    id: str
    label: str
    action: str
    enabled: bool = True

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MenuButtonConfig:
        action = str(data.get("action") or data.get("id") or "resume")
        return cls(
            id=str(data.get("id") or action),
            label=str(data.get("label") or action.replace("-", " ").title()),
            action=action,
            enabled=bool(data.get("enabled", True)),
        )


@dataclass(frozen=True, slots=True)
class MenuScreenConfig:
    enabled: bool = False
    title: str = ""
    subtitle: str | None = None
    logo_texture: str | None = None
    background_texture: str | None = None
    background_mode: str = "solid"  # "image" | "room" | "solid"
    background_color: str = "#0e1118"
    vignette_opacity: float = 0.45
    alignment: str = "center"  # "left" | "center" | "right"
    button_style: str = "solid"  # "solid" | "outline" | "minimal" | "textured"
    button_texture: str | None = None
    cursor_texture: str | None = None
    music: str | None = None
    buttons: tuple[MenuButtonConfig, ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None, *, default_title: str = "") -> MenuScreenConfig:
        if not isinstance(data, Mapping):
            return cls(enabled=False, title=default_title)
        bg_mode = str(data.get("backgroundMode") or "solid")
        if bg_mode not in ("image", "room", "solid"):
            bg_mode = "solid"
        alignment = str(data.get("alignment") or "center")
        if alignment not in ("left", "center", "right"):
            alignment = "center"
        btn_style = str(data.get("buttonStyle") or "solid")
        if btn_style not in ("solid", "outline", "minimal", "textured"):
            btn_style = "solid"
        raw_buttons = data.get("buttons", [])
        buttons = tuple(MenuButtonConfig.from_dict(b) for b in raw_buttons if isinstance(b, Mapping))
        return cls(
            enabled=bool(data.get("enabled", False)),
            title=str(data.get("title") if data.get("title") is not None else default_title),
            subtitle=_opt_str(data.get("subtitle")),
            logo_texture=_opt_str(data.get("logoTexture")),
            background_texture=_opt_str(data.get("backgroundTexture")),
            background_mode=bg_mode,
            background_color=str(data.get("backgroundColor") or "#0e1118"),
            vignette_opacity=_clamp01(data.get("vignetteOpacity"), 0.45),
            alignment=alignment,
            button_style=btn_style,
            button_texture=_opt_str(data.get("buttonTexture")),
            cursor_texture=_opt_str(data.get("cursorTexture")),
            music=_opt_str(data.get("music")),
            buttons=buttons,
        )


@dataclass(frozen=True, slots=True)
class ScreensConfig:
    start: MenuScreenConfig = field(default_factory=lambda: MenuScreenConfig(title="Start"))
    pause: MenuScreenConfig = field(default_factory=lambda: MenuScreenConfig(title="Paused"))
    victory: MenuScreenConfig = field(default_factory=lambda: MenuScreenConfig(title="Victory"))
    gameover: MenuScreenConfig = field(default_factory=lambda: MenuScreenConfig(title="Game Over"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> ScreensConfig:
        if not isinstance(data, Mapping):
            return cls()
        return cls(
            start=MenuScreenConfig.from_dict(data.get("start"), default_title="Start"),
            pause=MenuScreenConfig.from_dict(data.get("pause"), default_title="Paused"),
            victory=MenuScreenConfig.from_dict(data.get("victory"), default_title="Victory"),
            gameover=MenuScreenConfig.from_dict(data.get("gameover"), default_title="Game Over"),
        )

    def all_screens(self) -> tuple[MenuScreenConfig, ...]:
        return (self.start, self.pause, self.victory, self.gameover)


@dataclass(frozen=True, slots=True)
class AudioTrackConfig:
    file: str
    label: str = ""
    category: str = "music"  # "music" | "sfx" | "ambient"
    volume: float = 1.0
    loop: bool = True

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> AudioTrackConfig:
        file_ref = _opt_str(data.get("file"))
        if not file_ref:
            raise ValueError("AudioTrackConfig requires a non-empty 'file' path")
        raw_cat = str(data.get("category") or "music").strip().lower()
        category = raw_cat if raw_cat in ("music", "sfx", "ambient") else "music"
        default_loop = category != "sfx"
        label = str(data.get("label") or Path(file_ref).stem)
        return cls(
            file=file_ref,
            label=label,
            category=category,
            volume=_clamp01(data.get("volume"), 1.0),
            loop=bool(data.get("loop", default_loop)),
        )


@dataclass(frozen=True, slots=True)
class AudioSettingsConfig:
    music_volume: float = 0.8
    sfx_volume: float = 1.0
    room_music: Mapping[str, str] = field(default_factory=dict)
    tracks: tuple[AudioTrackConfig, ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> AudioSettingsConfig:
        if not isinstance(data, Mapping):
            return cls()
        raw_room_music = data.get("roomMusic")
        room_music: dict[str, str] = {}
        if isinstance(raw_room_music, Mapping):
            for room_id, wav in raw_room_music.items():
                wav_str = _opt_str(wav)
                if isinstance(room_id, str) and room_id.strip() and wav_str is not None:
                    room_music[room_id.strip()] = wav_str
        raw_tracks = data.get("tracks", [])
        tracks: list[AudioTrackConfig] = []
        if isinstance(raw_tracks, (list, tuple)):
            for item in raw_tracks:
                if isinstance(item, Mapping) and _opt_str(item.get("file")):
                    tracks.append(AudioTrackConfig.from_dict(item))
        return cls(
            music_volume=_clamp01(data.get("musicVolume"), 0.8),
            sfx_volume=_clamp01(data.get("sfxVolume"), 1.0),
            room_music=room_music,
            tracks=tuple(tracks),
        )

    def track_for(self, file_ref: str) -> AudioTrackConfig | None:
        norm = file_ref.replace("\\", "/").strip()
        for track in self.tracks:
            if track.file.replace("\\", "/").strip() == norm:
                return track
        return None


@dataclass(frozen=True, slots=True)
class GameUiConfig:
    version: int = 1
    reference_height: float = 1080.0
    fonts: tuple[FontEntry, ...] = ()
    theme: UiThemeConfig = field(default_factory=UiThemeConfig)
    hud: HudConfig = field(default_factory=HudConfig)
    screens: ScreensConfig = field(default_factory=ScreensConfig)
    audio: AudioSettingsConfig = field(default_factory=AudioSettingsConfig)
    root: Path | None = None

    @classmethod
    def load(cls, root: Path) -> GameUiConfig | None:
        resolved = Path(root).resolve()
        path = resolved / "ui.json"
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{path}: expected a JSON object")
        return cls.from_dict(data, root=resolved)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, root: Path | None = None) -> GameUiConfig:
        version = data.get("version", 1)
        if type(version) is not int or version != 1:
            raise ValueError(f"ui.json: expected version 1, got {version!r}")
        ref_h = _finite_float(data.get("referenceHeight"), 1080.0)
        if ref_h <= 0:
            raise ValueError("ui.json: referenceHeight must be positive")
        raw_fonts = data.get("fonts", [])
        fonts = tuple(FontEntry.from_dict(f) for f in raw_fonts if isinstance(f, Mapping))
        return cls(
            version=version,
            reference_height=ref_h,
            fonts=fonts,
            theme=UiThemeConfig.from_dict(data.get("theme")),
            hud=HudConfig.from_dict(data.get("hud")),
            screens=ScreensConfig.from_dict(data.get("screens")),
            audio=AudioSettingsConfig.from_dict(data.get("audio")),
            root=Path(root).resolve() if root is not None else None,
        )

    def font_entry(self, font_id: str | None) -> FontEntry | None:
        if not font_id:
            return None
        for entry in self.fonts:
            if entry.id == font_id or entry.file == font_id:
                return entry
        return None

    def resolve_font(self, root: Path | None, font_id: str | None) -> FontAtlas | None:
        base = root or self.root
        if base is None or not font_id:
            return None
        entry = self.font_entry(font_id)
        font_file = entry.file if entry is not None else (font_id if font_id.endswith(".font.json") else None)
        if not font_file:
            return None
        candidate = (Path(base).resolve() / font_file).resolve()
        if not candidate.is_file():
            return None
        return load_font_atlas(Path(base), font_file)

    def hud_mode_for_room(self, room_id: str) -> str:
        return self.hud.room_overrides.get(room_id, "project")

    def room_music_for(self, room_id: str) -> tuple[str, float, bool] | None:
        """Return (wav_file, effective_volume, loop) for a room, or None if unassigned."""
        wav_file = self.audio.room_music.get(room_id)
        if not wav_file:
            return None
        track = self.audio.track_for(wav_file)
        track_vol = track.volume if track is not None else 1.0
        loop = track.loop if track is not None else True
        effective_volume = max(0.0, min(1.0, self.audio.music_volume * track_vol))
        return (wav_file, effective_volume, loop)

    def dependencies(self, root: Path | None = None) -> set[str]:
        """Return relative POSIX paths for ui.json and all referenced fonts, art, materials, and music."""
        base = Path(root).resolve() if root is not None else self.root
        if base is None:
            raise ValueError("Pass project root to GameUiConfig.dependencies()")

        deps: set[str] = {"ui.json"}

        def add_ref(ref: str | None) -> None:
            if ref:
                deps.add(_rel_posix(base, ref))

        for entry in self.fonts:
            rel_font = _rel_posix(base, entry.file)
            deps.add(rel_font)
            font_path = base / rel_font
            if font_path.is_file():
                meta = json.loads(font_path.read_text(encoding="utf-8"))
                if isinstance(meta, dict) and isinstance(meta.get("texture"), str) and meta["texture"]:
                    add_ref(meta["texture"])

        if self.theme.dialogue_box is not None:
            add_ref(self.theme.dialogue_box.background_texture)

        for widget in self.hud.widgets:
            add_ref(widget.frame_texture)
            add_ref(widget.fill_texture)
            add_ref(widget.full_texture)
            add_ref(widget.empty_texture)
            add_ref(widget.texture)
            add_ref(widget.material)

        for screen in self.screens.all_screens():
            add_ref(screen.logo_texture)
            add_ref(screen.background_texture)
            add_ref(screen.button_texture)
            add_ref(screen.cursor_texture)
            add_ref(screen.music)

        for wav in self.audio.room_music.values():
            add_ref(wav)

        for track in self.audio.tracks:
            add_ref(track.file)

        return deps


# ---------------------------------------------------------------------------
# Texture & material helper for UI overlays
# ---------------------------------------------------------------------------

def _load_ui_texture(assets: AssetDirectory | None, ref: str | None) -> TextureData | str | None:
    if not ref:
        return None
    if assets is None:
        return ref
    path = assets._path(ref)
    if path.is_file():
        return assets.raster_art(assets.artwork(ref))
    return ref


def _load_ui_material(assets: AssetDirectory | None, ref: str | None) -> Any:
    if not ref:
        return None
    if assets is None:
        return ref
    if ref == "@engine/edge-smoothing" or assets._path(ref).is_file():
        return assets.material(ref)
    return ref


# ---------------------------------------------------------------------------
# ProjectHudRuntime
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class _BarRuntime:
    config: HudWidgetConfig
    border: FilledRect | None
    back: FilledRect
    fill: FilledRect | Image
    frame: Image | None
    text_label: Label | None
    inner_pad: float
    inner_w: float
    inner_h: float
    ratio: float = 1.0


@dataclass(slots=True)
class _PipsRuntime:
    config: HudWidgetConfig
    full_items: tuple[FilledRect | Image, ...]
    empty_items: tuple[FilledRect | Image, ...]
    filled_count: int = 0


@dataclass(slots=True)
class _GraphicRuntime:
    config: HudWidgetConfig
    image: Image


@dataclass(slots=True)
class _LabelRuntime:
    config: HudWidgetConfig
    label: Label


type _WidgetRuntime = _BarRuntime | _PipsRuntime | _GraphicRuntime | _LabelRuntime


class ProjectHudRuntime:
    """Attach project-authored HUD widgets to a Scene and update them live each frame."""

    def __init__(self, ui: GameUiConfig, scene: Scene, root: Path | None = None) -> None:
        self.ui = ui
        self.scene = scene
        self.root = Path(root).resolve() if root is not None else ui.root
        self._assets = AssetDirectory(self.root) if self.root is not None else None
        self._visible = True
        self.widgets: dict[str, _WidgetRuntime] = {}
        self._all_overlays: list[Overlay] = []
        self._build()

    @property
    def visible(self) -> bool:
        return self._visible

    def _resolve_font(self, font_id: str | None) -> FontAtlas | None:
        return self.ui.resolve_font(self.root, font_id or self.ui.theme.ui_font)

    def _add(self, overlay: Overlay) -> None:
        self.scene.add(overlay)
        self._all_overlays.append(overlay)

    def _build(self) -> None:
        ref_h = self.ui.reference_height
        for widget in self.ui.hud.widgets:
            if widget.kind == "bar":
                self._build_bar(widget, ref_h)
            elif widget.kind == "pips":
                self._build_pips(widget, ref_h)
            elif widget.kind == "graphic":
                self._build_graphic(widget, ref_h)
            elif widget.kind == "label":
                self._build_label(widget, ref_h)

    def _build_bar(self, w: HudWidgetConfig, ref_h: float) -> None:
        border_rect: FilledRect | None = None
        inner_pad = 0.0
        if w.border_color:
            inner_pad = max(1.0, min(3.0, w.height * 0.12))
            border_rect = FilledRect(layout=anchored_layout(
                w.anchor, w.x, w.y,
                width=w.width, height=w.height, ref_height=ref_h,
                tint=parse_hex_color(w.border_color), opacity=w.opacity, visible=self._visible,
            ))
            self._add(border_rect)

        inner_w = max(0.0, w.width - inner_pad * 2.0)
        inner_h = max(1.0, w.height - inner_pad * 2.0)

        back_rect = FilledRect(layout=child_in_box_layout(
            w.anchor, w.x, w.y, w.width, w.height,
            inner_pad, inner_pad, inner_w, inner_h,
            ref_height=ref_h, tint=parse_hex_color(w.back_color), opacity=w.opacity, visible=self._visible,
        ))
        self._add(back_rect)

        fill_layout = child_in_box_layout(
            w.anchor, w.x, w.y, w.width, w.height,
            inner_pad, inner_pad, inner_w, inner_h,
            ref_height=ref_h, tint=WHITE if w.fill_texture else parse_hex_color(w.fill_color),
            opacity=w.opacity, visible=self._visible,
        )
        fill_tex = _load_ui_texture(self._assets, w.fill_texture)
        fill_drawable: FilledRect | Image = Image(fill_tex, layout=fill_layout) if fill_tex is not None else FilledRect(layout=fill_layout)
        self._add(fill_drawable)

        frame_img: Image | None = None
        frame_tex = _load_ui_texture(self._assets, w.frame_texture)
        if frame_tex is not None:
            frame_img = Image(frame_tex, layout=anchored_layout(
                w.anchor, w.x, w.y,
                width=w.width, height=w.height, ref_height=ref_h,
                tint=WHITE, opacity=w.opacity, visible=self._visible,
            ))
            self._add(frame_img)

        text_label: Label | None = None
        if w.show_text or w.label:
            font = self._resolve_font(w.font)
            text_h = max(8.0, w.height * 0.68)
            label_y = max(0.0, (w.height - text_h) * 0.5)
            label_layout = child_in_box_layout(
                w.anchor, w.x, w.y, w.width, w.height,
                8.0, label_y, None, text_h,
                ref_height=ref_h, tint=parse_hex_color(w.text_color), opacity=w.opacity,
                visible=self._visible, center_h=True,
            )
            text_label = Label(sanitize_ui_text(w.label, font), font=font, align=TextAlign.CENTER, layout=label_layout)
            self._add(text_label)

        self.widgets[w.id] = _BarRuntime(
            config=w, border=border_rect, back=back_rect, fill=fill_drawable,
            frame=frame_img, text_label=text_label, inner_pad=inner_pad,
            inner_w=inner_w, inner_h=inner_h,
        )

    def _build_pips(self, w: HudWidgetConfig, ref_h: float) -> None:
        total_w = w.max_count * w.pip_size + max(0, w.max_count - 1) * w.gap
        total_h = w.pip_size
        full_tex = _load_ui_texture(self._assets, w.full_texture)
        empty_tex = _load_ui_texture(self._assets, w.empty_texture)
        full_color = WHITE if full_tex is not None else parse_hex_color(w.full_color)
        empty_color = WHITE if empty_tex is not None else parse_hex_color(w.empty_color)

        full_items: list[FilledRect | Image] = []
        empty_items: list[FilledRect | Image] = []
        for idx in range(w.max_count):
            local_x = idx * (w.pip_size + w.gap)
            empty_layout = child_in_box_layout(
                w.anchor, w.x, w.y, total_w, total_h,
                local_x, 0.0, w.pip_size, w.pip_size,
                ref_height=ref_h, tint=empty_color, opacity=w.opacity, visible=self._visible,
            )
            full_layout = child_in_box_layout(
                w.anchor, w.x, w.y, total_w, total_h,
                local_x, 0.0, w.pip_size, w.pip_size,
                ref_height=ref_h, tint=full_color, opacity=w.opacity, visible=self._visible,
            )
            empty_item: FilledRect | Image = Image(empty_tex, layout=empty_layout) if empty_tex is not None else FilledRect(layout=empty_layout)
            full_item: FilledRect | Image = Image(full_tex, layout=full_layout) if full_tex is not None else FilledRect(layout=full_layout)
            self._add(empty_item)
            self._add(full_item)
            empty_items.append(empty_item)
            full_items.append(full_item)

        self.widgets[w.id] = _PipsRuntime(
            config=w, full_items=tuple(full_items), empty_items=tuple(empty_items), filled_count=w.max_count,
        )

    def _build_graphic(self, w: HudWidgetConfig, ref_h: float) -> None:
        tex = _load_ui_texture(self._assets, w.texture)
        if tex is None:
            return
        mat = _load_ui_material(self._assets, w.material)
        img = Image(tex, material=mat, layout=anchored_layout(
            w.anchor, w.x, w.y,
            width=w.width if w.width > 0 else None,
            height=w.height if w.height > 0 else None,
            ref_height=ref_h, tint=WHITE, opacity=w.opacity,
            rotation_degrees=w.rotation, visible=self._visible,
        ))
        self._add(img)
        self.widgets[w.id] = _GraphicRuntime(config=w, image=img)

    def _build_label(self, w: HudWidgetConfig, ref_h: float) -> None:
        font = self._resolve_font(w.font)
        h_axis, _ = _anchor_axes(w.anchor)
        align = TextAlign.CENTER if h_axis == "center" else TextAlign.RIGHT if h_axis == "right" else TextAlign.LEFT
        lbl = Label(
            sanitize_ui_text(w.text, font),
            font=font,
            align=align,
            layout=anchored_layout(
                w.anchor, w.x, w.y,
                width=None, height=w.height, ref_height=ref_h,
                tint=parse_hex_color(w.color), opacity=w.opacity, visible=self._visible,
            ),
        )
        self._add(lbl)
        self.widgets[w.id] = _LabelRuntime(config=w, label=lbl)

    def set_visible(self, visible: bool) -> None:
        self._visible = bool(visible)
        for item in self.widgets.values():
            if isinstance(item, _BarRuntime):
                if item.border is not None:
                    item.border.layout.visible = self._visible
                item.back.layout.visible = self._visible
                item.fill.layout.visible = self._visible and item.ratio > 0.0
                if item.frame is not None:
                    item.frame.layout.visible = self._visible
                if item.text_label is not None:
                    item.text_label.layout.visible = self._visible
            elif isinstance(item, _PipsRuntime):
                for idx in range(len(item.full_items)):
                    is_full = idx < item.filled_count
                    item.full_items[idx].layout.visible = self._visible and is_full
                    item.empty_items[idx].layout.visible = self._visible and not is_full
            elif isinstance(item, _GraphicRuntime):
                item.image.layout.visible = self._visible
            elif isinstance(item, _LabelRuntime):
                item.label.layout.visible = self._visible

    @staticmethod
    def _num(variables: Mapping[str, Any], key: str | None) -> float:
        if not key or key not in variables:
            return 0.0
        val = variables[key]
        if isinstance(val, bool):
            return 1.0 if val else 0.0
        if isinstance(val, (int, float)) and math.isfinite(val):
            return float(val)
        return 0.0

    @staticmethod
    def _format_value(val: Any) -> str:
        if isinstance(val, bool):
            return "Yes" if val else "No"
        if isinstance(val, float):
            return str(int(round(val))) if abs(val - round(val)) < 1e-6 else f"{val:.1f}"
        return str(val)

    def update(
        self,
        health: float = 0.0,
        max_health: float = 100.0,
        energy: float = 0.0,
        max_energy: float = 100.0,
        variables: Mapping[str, Any] | None = None,
        room_name: str = "",
    ) -> None:
        vars_map: Mapping[str, Any] = variables or {}
        ref_h = self.ui.reference_height

        for item in self.widgets.values():
            if isinstance(item, _BarRuntime):
                w = item.config
                if w.binding == "health":
                    value = float(health)
                    maximum = float(max_health) if max_health > 0 else float(w.max_value or 100.0)
                elif w.binding == "energy":
                    value = float(energy)
                    maximum = float(max_energy) if max_energy > 0 else float(w.max_value or 100.0)
                else:
                    value = self._num(vars_map, w.variable)
                    maximum = float(w.max_value) if w.max_value and w.max_value > 0 else 100.0
                ratio = max(0.0, min(1.0, value / maximum)) if maximum > 0 else 0.0
                item.ratio = ratio
                fill_w = item.inner_w * ratio
                new_layout = child_in_box_layout(
                    w.anchor, w.x, w.y, w.width, w.height,
                    item.inner_pad, item.inner_pad, fill_w, item.inner_h,
                    ref_height=ref_h,
                    tint=item.fill.layout.tint,
                    opacity=w.opacity,
                    visible=self._visible and ratio > 0.0,
                )
                item.fill.layout.anchor = new_layout.anchor
                item.fill.layout.inset_x = new_layout.inset_x
                item.fill.layout.inset_y = new_layout.inset_y
                item.fill.layout.width = new_layout.width
                item.fill.layout.height = new_layout.height
                item.fill.layout.visible = new_layout.visible

                if item.text_label is not None:
                    if w.show_text:
                        nums = f"{int(round(value))}/{int(round(maximum))}"
                        raw_text = f"{w.label} {nums}" if w.label else nums
                    else:
                        raw_text = w.label
                    safe = sanitize_ui_text(raw_text, item.text_label.font)
                    if item.text_label.text != safe:
                        item.text_label.text = safe

            elif isinstance(item, _PipsRuntime):
                w = item.config
                if w.binding == "health":
                    if health <= 0:
                        filled = 0
                    elif max_health > 0:
                        if abs(max_health - w.max_count) < 1e-6:
                            filled = int(round(health))
                        else:
                            filled = math.ceil((health / max_health) * w.max_count)
                    else:
                        filled = int(round(health))
                else:
                    filled = int(round(self._num(vars_map, w.variable)))
                filled = max(0, min(w.max_count, filled))
                item.filled_count = filled
                for idx in range(len(item.full_items)):
                    is_full = idx < filled
                    item.full_items[idx].layout.visible = self._visible and is_full
                    item.empty_items[idx].layout.visible = self._visible and not is_full

            elif isinstance(item, _LabelRuntime):
                w = item.config
                if w.binding == "health":
                    val_str = f"{int(round(health))}/{int(round(max_health))}"
                    if "{value}" in w.text:
                        raw = w.text.replace("{value}", self._format_value(health)).replace("{max}", self._format_value(max_health))
                    else:
                        raw = f"{w.text}{val_str}" if w.text else val_str
                elif w.binding == "variable":
                    raw_val = vars_map.get(w.variable, 0) if w.variable else 0
                    formatted = self._format_value(raw_val)
                    if "{value}" in w.text:
                        raw = w.text.replace("{value}", formatted)
                    else:
                        raw = f"{w.text}{formatted}" if w.text else formatted
                elif w.binding == "room":
                    if "{room}" in w.text:
                        raw = w.text.replace("{room}", room_name)
                    else:
                        raw = f"{w.text}{room_name}" if w.text else room_name
                else:
                    raw = w.text
                safe = sanitize_ui_text(raw, item.label.font)
                if item.label.text != safe:
                    item.label.text = safe


# ---------------------------------------------------------------------------
# MenuScreenOverlay (Start, Pause, Victory, Game Over)
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class _ButtonView:
    config: MenuButtonConfig
    menu_button: MenuButton
    border: FilledRect | None
    panel: FilledRect | Image
    label: Label
    base_y: float


class MenuScreenOverlay:
    """Interactive screen-space menu overlay supporting Start, Pause, Victory, and Game Over."""

    def __init__(
        self,
        screen: MenuScreenConfig,
        ui: GameUiConfig,
        scene: Scene | None = None,
        root: Path | None = None,
        *,
        audio: Audio | None = None,
    ) -> None:
        self.screen = screen
        self.ui = ui
        self.root = Path(root).resolve() if root is not None else ui.root
        self._assets = AssetDirectory(self.root) if self.root is not None else None
        self.audio = audio
        self._visible = False
        self._has_save = False
        self._music_started = False
        self._overlays: list[Overlay] = []
        self._buttons: list[_ButtonView] = []
        self._cursor: FilledRect | Image | None = None
        self.focus: MenuFocus | None = None
        self._pending_action: str | None = None
        if scene is not None:
            self.bind(scene)

    @property
    def visible(self) -> bool:
        return self._visible

    @property
    def focused_action(self) -> str | None:
        if self.focus is None or self.focus.focused is None:
            return None
        for view in self._buttons:
            if view.menu_button is self.focus.focused:
                return view.config.action
        return None

    def _add(self, scene: Scene, overlay: Overlay) -> None:
        scene.add(overlay)
        self._overlays.append(overlay)

    def bind(self, scene: Scene) -> None:
        self._overlays.clear()
        self._buttons.clear()
        self._cursor = None
        self.focus = None

        ref_h = self.ui.reference_height
        screen = self.screen
        theme = self.ui.theme
        bg_color = parse_hex_color(screen.background_color, Color(0.055, 0.067, 0.094))
        panel_color = parse_hex_color(theme.panel_color, Color(0.078, 0.094, 0.129))
        border_color = parse_hex_color(theme.border_color, Color(0.227, 0.263, 0.329))
        accent_color = parse_hex_color(theme.accent_color, Color(0.902, 0.722, 0.361))
        text_color = parse_hex_color(theme.text_color, WHITE)
        muted_color = parse_hex_color(theme.muted_color, Color(0.65, 0.68, 0.72))

        display_font = self.ui.resolve_font(self.root, theme.display_font or theme.ui_font)
        ui_font = self.ui.resolve_font(self.root, theme.ui_font)

        # 1. Backdrop
        if screen.background_mode == "room":
            scrim = FilledRect(layout=ScreenLayout(
                anchor=Anchor.CENTER, width=ref_h * 4.0, height=ref_h,
                reference_height=ref_h, tint=bg_color,
                opacity=max(0.15, min(0.85, screen.vignette_opacity)), visible=False,
            ))
            self._add(scene, scrim)
        elif screen.background_mode == "image" and screen.background_texture:
            base = FilledRect(layout=ScreenLayout(
                anchor=Anchor.CENTER, width=ref_h * 4.0, height=ref_h,
                reference_height=ref_h, tint=bg_color, opacity=1.0, visible=False,
            ))
            self._add(scene, base)
            bg_tex = _load_ui_texture(self._assets, screen.background_texture)
            if bg_tex is not None:
                bg_img = Image(bg_tex, layout=ScreenLayout(
                    anchor=Anchor.CENTER, width=None, height=ref_h,
                    reference_height=ref_h, tint=WHITE, opacity=1.0, visible=False,
                ))
                self._add(scene, bg_img)
            if screen.vignette_opacity > 0:
                vignette = FilledRect(layout=ScreenLayout(
                    anchor=Anchor.CENTER, width=ref_h * 4.0, height=ref_h,
                    reference_height=ref_h, tint=Color(0.02, 0.02, 0.03),
                    opacity=screen.vignette_opacity * 0.65, visible=False,
                ))
                self._add(scene, vignette)
        else:
            solid = FilledRect(layout=ScreenLayout(
                anchor=Anchor.CENTER, width=ref_h * 4.0, height=ref_h,
                reference_height=ref_h, tint=bg_color, opacity=1.0, visible=False,
            ))
            self._add(scene, solid)
            if screen.vignette_opacity > 0:
                vignette = FilledRect(layout=ScreenLayout(
                    anchor=Anchor.CENTER, width=ref_h * 4.0, height=ref_h,
                    reference_height=ref_h, tint=Color(0.01, 0.01, 0.02),
                    opacity=screen.vignette_opacity * 0.35, visible=False,
                ))
                self._add(scene, vignette)

        # Alignment mapping
        if screen.alignment == "left":
            anchor_top = "top-left"
            margin_x = ref_h * 0.09
            text_align = TextAlign.LEFT
        elif screen.alignment == "right":
            anchor_top = "top-right"
            margin_x = ref_h * 0.09
            text_align = TextAlign.RIGHT
        else:
            anchor_top = "top-center"
            margin_x = 0.0
            text_align = TextAlign.CENTER

        # 2. Logo or Title + Subtitle
        header_y = ref_h * 0.16
        logo_tex = _load_ui_texture(self._assets, screen.logo_texture)
        if logo_tex is not None:
            logo_h = ref_h * 0.16
            logo = Image(logo_tex, layout=anchored_layout(
                anchor_top, margin_x, header_y, width=None, height=logo_h,
                ref_height=ref_h, tint=WHITE, opacity=1.0, visible=False,
            ))
            self._add(scene, logo)
            next_y = header_y + logo_h + ref_h * 0.025
        elif screen.title:
            title_h = ref_h * 0.082
            title = Label(
                sanitize_ui_text(screen.title, display_font),
                font=display_font, align=text_align,
                layout=anchored_layout(
                    anchor_top, margin_x, header_y, width=None, height=title_h,
                    ref_height=ref_h, tint=text_color, opacity=1.0, visible=False,
                ),
            )
            self._add(scene, title)
            next_y = header_y + title_h + ref_h * 0.025
        else:
            next_y = header_y

        if screen.subtitle:
            sub_h = ref_h * 0.032
            subtitle = Label(
                sanitize_ui_text(screen.subtitle, ui_font),
                font=ui_font, align=text_align,
                layout=anchored_layout(
                    anchor_top, margin_x, next_y, width=None, height=sub_h,
                    ref_height=ref_h, tint=muted_color, opacity=0.95, visible=False,
                ),
            )
            self._add(scene, subtitle)
            next_y += sub_h + ref_h * 0.055
        else:
            next_y += ref_h * 0.045

        # 3. Buttons
        btn_w = ref_h * 0.34
        btn_h = ref_h * 0.064
        btn_gap = ref_h * 0.020
        btn_start_y = max(next_y, ref_h * 0.42)
        btn_tex = _load_ui_texture(self._assets, screen.button_texture) if screen.button_style == "textured" else None

        menu_buttons: list[MenuButton] = []
        for idx, btn_cfg in enumerate(screen.buttons):
            by = btn_start_y + idx * (btn_h + btn_gap)
            border_rect: FilledRect | None = None
            border_pad = 3.0 if screen.button_style in ("solid", "outline") else 0.0
            if border_pad > 0:
                border_rect = FilledRect(layout=anchored_layout(
                    anchor_top, margin_x, by, width=btn_w, height=btn_h,
                    ref_height=ref_h, tint=border_color, opacity=0.9, visible=False,
                ))
                self._add(scene, border_rect)

            panel_layout = child_in_box_layout(
                anchor_top, margin_x, by, btn_w, btn_h,
                border_pad, border_pad, btn_w - border_pad * 2.0, btn_h - border_pad * 2.0,
                ref_height=ref_h,
                tint=WHITE if btn_tex is not None else panel_color,
                opacity=(0.0 if screen.button_style == "minimal" else
                         0.45 if screen.button_style == "outline" else theme.panel_opacity),
                visible=False,
            )
            panel: FilledRect | Image = Image(btn_tex, layout=panel_layout) if btn_tex is not None else FilledRect(layout=panel_layout)
            self._add(scene, panel)

            label_h = btn_h * 0.50
            label_y = (btn_h - label_h) * 0.5
            label_layout = child_in_box_layout(
                anchor_top, margin_x, by, btn_w, btn_h,
                16.0 if screen.alignment == "left" else 0.0, label_y, None, label_h,
                ref_height=ref_h, tint=text_color, opacity=1.0, visible=False,
                center_h=(screen.alignment == "center"),
            )
            lbl = Label(
                sanitize_ui_text(btn_cfg.label, ui_font),
                font=ui_font, align=text_align, layout=label_layout,
            )
            self._add(scene, lbl)

            hit_layout = border_rect.layout if border_rect is not None else panel.layout

            def _make_activate(action_name: str) -> Callable[[], None]:
                def _activate() -> None:
                    self._pending_action = action_name
                return _activate

            mb = MenuButton(layout=hit_layout, activate=_make_activate(btn_cfg.action), enabled=btn_cfg.enabled)
            menu_buttons.append(mb)
            self._buttons.append(_ButtonView(btn_cfg, mb, border_rect, panel, lbl, by))

        # 4. Focus cursor
        cursor_size = btn_h * 0.52
        cursor_tex = _load_ui_texture(self._assets, screen.cursor_texture)
        cursor_layout = anchored_layout(
            anchor_top, margin_x, btn_start_y, width=cursor_size if cursor_tex is not None else 6.0,
            height=cursor_size, ref_height=ref_h,
            tint=WHITE if cursor_tex is not None else accent_color, opacity=1.0, visible=False,
        )
        self._cursor = Image(cursor_tex, layout=cursor_layout) if cursor_tex is not None else FilledRect(layout=cursor_layout)
        self._add(scene, self._cursor)

        self.focus = MenuFocus(menu_buttons)
        if self._visible:
            self.set_visible(True, has_save=self._has_save)

    def _sync_continue_enabled(self, has_save: bool) -> None:
        self._has_save = has_save
        for view in self._buttons:
            if view.config.action == "continue":
                view.menu_button.enabled = view.config.enabled and has_save
            else:
                view.menu_button.enabled = view.config.enabled

    def _start_music(self) -> None:
        if self._music_started or not self.screen.music or self.audio is None:
            return
        try:
            track = self.ui.audio.track_for(self.screen.music)
            track_vol = track.volume if track is not None else 1.0
            bus = self.audio.bus("music")
            bus.volume = max(0.0, min(1.0, self.ui.audio.music_volume * track_vol))
            self.audio.play(self.screen.music, loop=True, channel=_UI_MUSIC_CHANNEL, bus=bus)
            self._music_started = True
        except (RuntimeError, OSError, ValueError):
            pass

    def _stop_music(self) -> None:
        if not self._music_started or self.audio is None:
            return
        try:
            self.audio.stop(channel=_UI_MUSIC_CHANNEL)
        except (RuntimeError, OSError):
            pass
        self._music_started = False

    def _update_visuals(self) -> None:
        theme = self.ui.theme
        accent = parse_hex_color(theme.accent_color, Color(0.902, 0.722, 0.361))
        panel = parse_hex_color(theme.panel_color, Color(0.078, 0.094, 0.129))
        border = parse_hex_color(theme.border_color, Color(0.227, 0.263, 0.329))
        text_color = parse_hex_color(theme.text_color, WHITE)
        muted = parse_hex_color(theme.muted_color, Color(0.65, 0.68, 0.72))
        style = self.screen.button_style
        ref_h = self.ui.reference_height
        btn_w = ref_h * 0.34
        btn_h = ref_h * 0.064
        focused_btn = self.focus.focused if self.focus is not None else None
        focused_view: _ButtonView | None = None

        for view in self._buttons:
            is_focused = self._visible and view.menu_button is focused_btn
            is_enabled = view.menu_button.enabled
            if is_focused:
                focused_view = view
            if view.border is not None:
                view.border.layout.tint = accent if is_focused else border
                view.border.layout.opacity = 1.0 if is_focused else (0.45 if not is_enabled else 0.85)
            if isinstance(view.panel, FilledRect):
                if style == "minimal":
                    view.panel.layout.tint = accent
                    view.panel.layout.opacity = 0.16 if is_focused else 0.0
                elif style == "outline":
                    view.panel.layout.tint = panel
                    view.panel.layout.opacity = 0.85 if is_focused else (0.25 if not is_enabled else 0.45)
                else:
                    view.panel.layout.tint = Color(
                        min(1.0, panel.red * 1.25 + accent.red * 0.12),
                        min(1.0, panel.green * 1.25 + accent.green * 0.12),
                        min(1.0, panel.blue * 1.25 + accent.blue * 0.12),
                    ) if is_focused else panel
                    view.panel.layout.opacity = min(1.0, theme.panel_opacity + 0.08) if is_focused else (
                        theme.panel_opacity * 0.55 if not is_enabled else theme.panel_opacity
                    )
            else:
                view.panel.layout.tint = WHITE if is_focused else (muted if not is_enabled else Color(0.88, 0.88, 0.88))
                view.panel.layout.opacity = 1.0 if is_focused else (0.45 if not is_enabled else 0.9)

            view.label.layout.tint = accent if is_focused else (muted if not is_enabled else text_color)
            view.label.layout.opacity = 1.0 if is_enabled else 0.45

        if self._cursor is not None:
            if focused_view is not None and self._visible:
                cursor_h = btn_h * 0.52
                cy_off = (btn_h - cursor_h) * 0.5
                if self.screen.alignment == "left":
                    anchor_top = "top-left"
                    margin_x = ref_h * 0.09
                elif self.screen.alignment == "right":
                    anchor_top = "top-right"
                    margin_x = ref_h * 0.09
                else:
                    anchor_top = "top-center"
                    margin_x = 0.0
                cursor_w = cursor_h if isinstance(self._cursor, Image) else 6.0
                local_x = -cursor_w - 14.0 if isinstance(self._cursor, Image) else 6.0
                cl = child_in_box_layout(
                    anchor_top, margin_x, focused_view.base_y, btn_w, btn_h,
                    local_x, cy_off, cursor_w, cursor_h,
                    ref_height=ref_h, tint=self._cursor.layout.tint, opacity=1.0, visible=True,
                )
                self._cursor.layout.anchor = cl.anchor
                self._cursor.layout.inset_x = cl.inset_x
                self._cursor.layout.inset_y = cl.inset_y
                self._cursor.layout.width = cl.width
                self._cursor.layout.height = cl.height
                self._cursor.layout.visible = True
            else:
                self._cursor.layout.visible = False

    def set_visible(self, visible: bool, *, has_save: bool = False) -> None:
        self._visible = bool(visible)
        self._sync_continue_enabled(has_save)
        for overlay in self._overlays:
            overlay.layout.visible = self._visible
        if self._visible:
            if self.focus is not None:
                self.focus.reset()
            self._update_visuals()
            self._start_music()
        else:
            if self._cursor is not None:
                self._cursor.layout.visible = False
            self._stop_music()

    def set_button_label(self, action: str, label: str) -> None:
        for view in self._buttons:
            if view.config.action == action:
                safe = sanitize_ui_text(label, view.label.font)
                if view.label.text != safe:
                    view.label.text = safe

    def frame(
        self,
        controls: Controls,
        actions_callback: Callable[[str], None] | None = None,
        has_save: bool = False,
    ) -> str | None:
        if not self._visible or self.focus is None:
            return None
        if has_save != self._has_save:
            self._sync_continue_enabled(has_save)
            if self.focus.focused is None or not self.focus.focused.enabled:
                self.focus.reset()
        if self.screen.music and not self._music_started:
            self._start_music()

        previous = controls.action_pressed("menu.up") or controls.pressed(Key.UP, Key.W, GamepadButton.DPAD_UP)
        following = controls.action_pressed("menu.down") or controls.pressed(Key.DOWN, Key.S, GamepadButton.DPAD_DOWN)
        confirm = controls.action_pressed("menu.confirm") or controls.pressed(Key.ENTER, Key.SPACE, GamepadButton.SOUTH)
        click = controls.pressed(MouseButton.LEFT)

        self._pending_action = None
        self.focus.update(controls, previous=previous, following=following, confirm=confirm, click=click)
        self._update_visuals()

        action = self._pending_action
        self._pending_action = None
        if action is not None and actions_callback is not None:
            actions_callback(action)
        return action


# ---------------------------------------------------------------------------
# ControlsScreenOverlay (In-Game Controls Reference)
# ---------------------------------------------------------------------------

_CONTROL_ROWS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("Move", ("move.left", "move.right"), "A/D | Left Stick"),
    ("Jump", ("jump",), "Space | A"),
    ("Attack", ("combat.melee", "fire"), "J/Z | X"),
    ("Special", ("combat.projectile", "air-bloom"), "K/X | Y"),
    ("Dodge", ("dodge", "sprint"), "Shift/Ctrl | B"),
    ("Interact", ("interact",), "E | RB"),
    ("Pause", ("pause",), "Esc | Start"),
)

_KEY_READABLE: dict[Key, str] = {
    Key.ESCAPE: "Esc",
    Key.LEFT_SHIFT: "Shift",
    Key.RIGHT_SHIFT: "Shift",
    Key.LEFT_CTRL: "Ctrl",
    Key.RIGHT_CTRL: "Ctrl",
    Key.LEFT_ALT: "Alt",
    Key.RIGHT_ALT: "Alt",
    Key.SPACE: "Space",
    Key.ENTER: "Enter",
    Key.BACKSPACE: "Backspace",
    Key.TAB: "Tab",
    Key.LEFT: "Left",
    Key.RIGHT: "Right",
    Key.UP: "Up",
    Key.DOWN: "Down",
}

_GAMEPAD_READABLE: dict[GamepadButton, str] = {
    GamepadButton.SOUTH: "A",
    GamepadButton.EAST: "B",
    GamepadButton.WEST: "X",
    GamepadButton.NORTH: "Y",
    GamepadButton.LEFT_SHOULDER: "LB",
    GamepadButton.RIGHT_SHOULDER: "RB",
    GamepadButton.LEFT_TRIGGER: "LT",
    GamepadButton.RIGHT_TRIGGER: "RT",
    GamepadButton.START: "Start",
    GamepadButton.BACK: "Back",
    GamepadButton.DPAD_LEFT: "D-Pad Left",
    GamepadButton.DPAD_RIGHT: "D-Pad Right",
    GamepadButton.DPAD_UP: "D-Pad Up",
    GamepadButton.DPAD_DOWN: "D-Pad Down",
    GamepadButton.LEFT_STICK: "L3",
    GamepadButton.RIGHT_STICK: "R3",
}


def _format_button_token(btn: Any) -> tuple[str, bool]:
    """Return (readable_label, is_gamepad) for a Key, MouseButton, or GamepadButton."""
    if isinstance(btn, Key):
        if btn in _KEY_READABLE:
            return _KEY_READABLE[btn], False
        name = btn.name
        if name.startswith("DIGIT_"):
            return name[6:], False
        if len(name) == 1:
            return name, False
        return name.replace("_", " ").title(), False
    if isinstance(btn, MouseButton):
        mouse_names = {
            MouseButton.LEFT: "LMB",
            MouseButton.RIGHT: "RMB",
            MouseButton.MIDDLE: "MMB",
        }
        return mouse_names.get(btn, btn.name.replace("_", " ").title()), False
    if isinstance(btn, GamepadButton):
        return _GAMEPAD_READABLE.get(btn, btn.name.replace("_", " ").title()), True
    return str(btn), False


def _format_controls_row(controls: Controls | None, actions: tuple[str, ...], fallback: str) -> str:
    """Format keyboard + gamepad bindings queried from Controls, with a clean fallback."""
    if controls is None:
        return fallback
    kb_tokens: list[str] = []
    pad_tokens: list[str] = []
    for action_name in actions:
        try:
            buttons = controls.action_buttons(action_name)
        except (KeyError, ValueError, AttributeError):
            continue
        for btn in buttons:
            token, is_pad = _format_button_token(btn)
            target = pad_tokens if is_pad else kb_tokens
            if token and token not in target:
                target.append(token)
        # If the first action in a primary/secondary pair (e.g. combat.melee vs fire) yielded bindings,
        # keep move.left+move.right combined while avoiding clutter for single-slot rows.
        if actions != ("move.left", "move.right") and (kb_tokens or pad_tokens):
            break
    if not kb_tokens and not pad_tokens:
        return fallback
    if actions == ("move.left", "move.right"):
        if "Left Stick" not in pad_tokens:
            pad_tokens = ["Left Stick"]
        kb_display = "/".join(kb_tokens[:4]) if kb_tokens else "A/D"
        return f"{kb_display} | {'/'.join(pad_tokens[:2])}"
    parts: list[str] = []
    if kb_tokens:
        parts.append("/".join(kb_tokens[:3]))
    if pad_tokens:
        parts.append("/".join(pad_tokens[:2]))
    return " | ".join(parts) if parts else fallback


class ControlsScreenOverlay:
    """Theme-styled in-game Controls overlay displaying keyboard & gamepad bindings with a Back button."""

    def __init__(
        self,
        ui: GameUiConfig,
        scene: Scene | None = None,
        root: Path | None = None,
    ) -> None:
        self.ui = ui
        self.root = Path(root).resolve() if root is not None else ui.root
        self._visible = False
        self._overlays: list[Overlay] = []
        self._row_labels: list[tuple[str, tuple[str, ...], str, Label]] = []
        self._back_border: FilledRect | None = None
        self._back_panel: FilledRect | None = None
        self._back_label: Label | None = None
        self.focus: MenuFocus | None = None
        self._pending_back = False
        self._bindings_synced = False
        if scene is not None:
            self.bind(scene)

    @property
    def visible(self) -> bool:
        return self._visible

    @property
    def rows(self) -> tuple[tuple[str, str], ...]:
        """Current displayed (action_label, binding_text) pairs."""
        return tuple((title, lbl.text) for title, _, _, lbl in self._row_labels)

    def _add(self, scene: Scene, overlay: Overlay) -> None:
        scene.add(overlay)
        self._overlays.append(overlay)

    def bind(self, scene: Scene) -> None:
        self._overlays.clear()
        self._row_labels.clear()
        self._back_border = None
        self._back_panel = None
        self._back_label = None
        self.focus = None
        self._bindings_synced = False

        ref_h = self.ui.reference_height
        theme = self.ui.theme
        panel_color = parse_hex_color(theme.panel_color, Color(0.078, 0.094, 0.129))
        border_color = parse_hex_color(theme.border_color, Color(0.227, 0.263, 0.329))
        accent_color = parse_hex_color(theme.accent_color, Color(0.902, 0.722, 0.361))
        text_color = parse_hex_color(theme.text_color, WHITE)
        muted_color = parse_hex_color(theme.muted_color, Color(0.65, 0.68, 0.72))

        display_font = self.ui.resolve_font(self.root, theme.display_font or theme.ui_font)
        ui_font = self.ui.resolve_font(self.root, theme.ui_font)

        # 1. Dark backdrop scrim
        scrim = FilledRect(layout=ScreenLayout(
            anchor=Anchor.CENTER, width=ref_h * 4.0, height=ref_h,
            reference_height=ref_h, tint=Color(0.03, 0.04, 0.06), opacity=0.76, visible=False,
        ))
        self._add(scene, scrim)

        # 2. Centered card
        card_w = ref_h * 0.68
        card_h = ref_h * 0.72
        border_pad = 3.0
        card_border = FilledRect(layout=anchored_layout(
            "center", 0.0, 0.0, width=card_w, height=card_h,
            ref_height=ref_h, tint=border_color, opacity=0.95, visible=False,
        ))
        self._add(scene, card_border)

        card_panel = FilledRect(layout=child_in_box_layout(
            "center", 0.0, 0.0, card_w, card_h,
            border_pad, border_pad, card_w - border_pad * 2.0, card_h - border_pad * 2.0,
            ref_height=ref_h, tint=panel_color, opacity=max(0.88, theme.panel_opacity), visible=False,
        ))
        self._add(scene, card_panel)

        # 3. Title "Controls"
        title_h = ref_h * 0.056
        title_y = card_h * 0.055
        title_label = Label(
            sanitize_ui_text("Controls", display_font),
            font=display_font, align=TextAlign.CENTER,
            layout=child_in_box_layout(
                "center", 0.0, 0.0, card_w, card_h,
                0.0, title_y, None, title_h,
                ref_height=ref_h, tint=accent_color, opacity=1.0, visible=False, center_h=True,
            ),
        )
        self._add(scene, title_label)

        # 4. Divider under title
        div_y = title_y + title_h + card_h * 0.030
        pad_x = card_w * 0.07
        divider = FilledRect(layout=child_in_box_layout(
            "center", 0.0, 0.0, card_w, card_h,
            pad_x, div_y, card_w - pad_x * 2.0, 2.0,
            ref_height=ref_h, tint=border_color, opacity=0.7, visible=False,
        ))
        self._add(scene, divider)

        # 5. Action rows
        rows_top = div_y + card_h * 0.035
        row_h = card_h * 0.078
        row_gap = card_h * 0.014
        text_h = row_h * 0.56
        text_y_off = (row_h - text_h) * 0.5
        col_w = (card_w - pad_x * 2.0) * 0.5

        for idx, (action_title, action_names, fallback_text) in enumerate(_CONTROL_ROWS):
            ry = rows_top + idx * (row_h + row_gap)
            if idx % 2 == 0:
                stripe = FilledRect(layout=child_in_box_layout(
                    "center", 0.0, 0.0, card_w, card_h,
                    pad_x, ry, card_w - pad_x * 2.0, row_h,
                    ref_height=ref_h, tint=border_color, opacity=0.14, visible=False,
                ))
                self._add(scene, stripe)

            left_lbl = Label(
                sanitize_ui_text(action_title, ui_font),
                font=ui_font, align=TextAlign.LEFT,
                layout=child_in_box_layout(
                    "center", 0.0, 0.0, card_w, card_h,
                    pad_x + 12.0, ry + text_y_off, col_w - 16.0, text_h,
                    ref_height=ref_h, tint=text_color, opacity=1.0, visible=False,
                ),
            )
            self._add(scene, left_lbl)

            right_lbl = Label(
                sanitize_ui_text(fallback_text, ui_font),
                font=ui_font, align=TextAlign.RIGHT,
                layout=child_in_box_layout(
                    "center", 0.0, 0.0, card_w, card_h,
                    pad_x + col_w, ry + text_y_off, col_w - 12.0, text_h,
                    ref_height=ref_h, tint=muted_color, opacity=0.98, visible=False,
                ),
            )
            self._add(scene, right_lbl)
            self._row_labels.append((action_title, action_names, fallback_text, right_lbl))

        # 6. Back button
        btn_w = ref_h * 0.24
        btn_h = ref_h * 0.056
        btn_x = (card_w - btn_w) * 0.5
        btn_y = card_h - btn_h - card_h * 0.052

        back_border = FilledRect(layout=child_in_box_layout(
            "center", 0.0, 0.0, card_w, card_h,
            btn_x, btn_y, btn_w, btn_h,
            ref_height=ref_h, tint=accent_color, opacity=1.0, visible=False,
        ))
        self._add(scene, back_border)
        self._back_border = back_border

        back_panel = FilledRect(layout=child_in_box_layout(
            "center", 0.0, 0.0, card_w, card_h,
            btn_x + 2.5, btn_y + 2.5, btn_w - 5.0, btn_h - 5.0,
            ref_height=ref_h, tint=panel_color, opacity=0.95, visible=False,
        ))
        self._add(scene, back_panel)
        self._back_panel = back_panel

        back_lbl_h = btn_h * 0.52
        back_label = Label(
            sanitize_ui_text("Back", ui_font),
            font=ui_font, align=TextAlign.CENTER,
            layout=child_in_box_layout(
                "center", 0.0, 0.0, card_w, card_h,
                btn_x, btn_y + (btn_h - back_lbl_h) * 0.5, btn_w, back_lbl_h,
                ref_height=ref_h, tint=accent_color, opacity=1.0, visible=False, center_h=True,
            ),
        )
        self._add(scene, back_label)
        self._back_label = back_label

        def _activate_back() -> None:
            self._pending_back = True

        back_btn = MenuButton(layout=back_border.layout, activate=_activate_back, enabled=True)
        self.focus = MenuFocus([back_btn])
        if self._visible:
            self.set_visible(True)

    def sync_bindings(self, controls: Controls | None) -> None:
        """Refresh displayed control bindings from active Controls."""
        for _, action_names, fallback_text, lbl in self._row_labels:
            formatted = _format_controls_row(controls, action_names, fallback_text)
            safe = sanitize_ui_text(formatted, lbl.font)
            if lbl.text != safe:
                lbl.text = safe
        self._bindings_synced = controls is not None

    def _update_visuals(self) -> None:
        theme = self.ui.theme
        accent = parse_hex_color(theme.accent_color, Color(0.902, 0.722, 0.361))
        border = parse_hex_color(theme.border_color, Color(0.227, 0.263, 0.329))
        text_color = parse_hex_color(theme.text_color, WHITE)
        is_focused = self._visible and self.focus is not None and self.focus.focused is not None
        if self._back_border is not None:
            self._back_border.layout.tint = accent if is_focused else border
        if self._back_label is not None:
            self._back_label.layout.tint = accent if is_focused else text_color

    def set_visible(self, visible: bool, *, controls: Controls | None = None) -> None:
        self._visible = bool(visible)
        for overlay in self._overlays:
            overlay.layout.visible = self._visible
        if self._visible:
            if controls is not None:
                self.sync_bindings(controls)
            if self.focus is not None:
                self.focus.reset()
            self._update_visuals()

    def frame(
        self,
        controls: Controls,
        on_back: Callable[[], None] | None = None,
    ) -> bool:
        """Process input for the Controls overlay; returns True if Back/Cancel was triggered."""
        if not self._visible or self.focus is None:
            return False
        if not self._bindings_synced:
            self.sync_bindings(controls)

        cancel = controls.action_pressed("menu.cancel") or controls.pressed(Key.ESCAPE, GamepadButton.EAST)
        if cancel:
            if on_back is not None:
                on_back()
            return True

        confirm = controls.action_pressed("menu.confirm") or controls.pressed(Key.ENTER, Key.SPACE, GamepadButton.SOUTH)
        click = controls.pressed(MouseButton.LEFT)
        self._pending_back = False
        self.focus.update(controls, previous=False, following=False, confirm=confirm, click=click)
        self._update_visuals()
        if self._pending_back:
            self._pending_back = False
            if on_back is not None:
                on_back()
            return True
        return False


# ---------------------------------------------------------------------------
# Pause Menu Adapter (compatible with RulePauseMenu interface)
# ---------------------------------------------------------------------------

class GameUiPauseMenu:
    """Drop-in replacement for RulePauseMenu backed by MenuScreenOverlay."""

    def __init__(
        self,
        screen: MenuScreenConfig,
        ui: GameUiConfig,
        root: Path | None,
        simulation: Any,
        audio: Audio | None,
        *,
        can_open: Callable[[], bool] | None = None,
        on_action: Callable[[str], None] | None = None,
    ) -> None:
        self.screen = screen
        self.ui = ui
        self.root = root
        self.simulation = simulation
        self.audio = audio
        self._can_open = can_open
        self._on_action = on_action
        self.opened = False
        self._controls_open = False
        self.overlay = MenuScreenOverlay(screen, ui, root=root, audio=audio)
        self.controls_overlay = ControlsScreenOverlay(ui, root=root)

    def bind(self, scene: Scene) -> None:
        self.overlay.bind(scene)
        self.controls_overlay.bind(scene)
        self.overlay.set_visible(self.opened and not self._controls_open)
        self.controls_overlay.set_visible(self.opened and self._controls_open)
        self._sync_sound_label()

    def _sync_sound_label(self) -> None:
        if self.audio is None:
            text = "Sound: Off"
        else:
            text = "Sound: Off" if self.audio.bus("default").muted else "Sound: On"
        for action in ("sound", "mute", "toggle-sound"):
            self.overlay.set_button_label(action, text)

    def _close_controls(self) -> None:
        self._controls_open = False
        self.controls_overlay.set_visible(False)
        if self.opened:
            self.overlay.set_visible(True)

    def _close(self, sources: Any | None) -> None:
        self.opened = False
        self._controls_open = False
        self.controls_overlay.set_visible(False)
        self.overlay.set_visible(False)
        if sources is not None:
            sources.menu("pause", False)
            sources.ui_focus("gameplay")
            sources.runtime.emit("game.resumed", data={"reason": "player"})
        self.simulation.resume()

    def frame(
        self,
        controls: Controls,
        sources: Any,
        abandon: Callable[[], None],
        actor: str,
    ) -> None:
        toggle = controls.action_pressed("pause") or controls.pressed(Key.P)
        if not self.opened:
            if self.simulation.paused or not toggle:
                return
            if self._can_open is not None and not self._can_open():
                return
            self.opened = True
            self._controls_open = False
            self.simulation.pause()
            self._sync_sound_label()
            self.controls_overlay.set_visible(False)
            self.overlay.set_visible(True)
            if sources is not None:
                sources.runtime.emit("game.paused", data={"reason": "player"})
                sources.menu("pause", True)
                sources.ui_focus("pause")
                sources.setting("muted", self.audio is None or self.audio.bus("default").muted)
            controls._finish_frame()
            return

        if self._controls_open:
            self.controls_overlay.frame(controls, on_back=self._close_controls)
            controls._finish_frame()
            return

        cancel = toggle or controls.action_pressed("menu.cancel") or controls.pressed(Key.ESCAPE)
        if cancel:
            self._close(sources)
            controls._finish_frame()
            return

        def handle_action(action: str) -> None:
            if action == "resume":
                self._close(sources)
            elif action == "controls":
                self._controls_open = True
                self.overlay.set_visible(False)
                self.controls_overlay.set_visible(True, controls=controls)
                if self._on_action is not None:
                    self._on_action(action)
            elif action in ("sound", "mute", "toggle-sound"):
                if self.audio is not None:
                    bus = self.audio.bus("default")
                    muted = not bus.muted
                    bus.muted = muted
                    self.audio.bus("music").muted = muted
                    if sources is not None:
                        sources.setting("muted", muted)
                    self._sync_sound_label()
            elif action in ("quit", "abandon"):
                self.opened = False
                self._controls_open = False
                self.controls_overlay.set_visible(False)
                self.overlay.set_visible(False)
                if sources is not None:
                    sources.menu("pause", False)
                abandon()
            elif action in ("restart", "title", "main-menu", "start-menu"):
                self._close(sources)
                if self._on_action is not None:
                    self._on_action(action)
            elif self._on_action is not None:
                self._on_action(action)

        self.overlay.frame(controls, handle_action)
        controls._finish_frame()


__all__ = [
    "AudioSettingsConfig",
    "AudioTrackConfig",
    "ControlsScreenOverlay",
    "DialogueBoxTheme",
    "FontEntry",
    "GameUiConfig",
    "GameUiPauseMenu",
    "HudConfig",
    "HudWidgetConfig",
    "MenuButtonConfig",
    "MenuScreenConfig",
    "MenuScreenOverlay",
    "ProjectHudRuntime",
    "ScreensConfig",
    "UiThemeConfig",
    "anchored_layout",
    "bake_font_atlas",
    "child_in_box_layout",
    "discover_starter_system_fonts",
    "load_font_atlas",
    "parse_hex_color",
    "sanitize_ui_text",
]
