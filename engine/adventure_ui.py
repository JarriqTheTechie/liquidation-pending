"""Data-bound screen cards for fixed-tick 2D adventures, laid out in a 1280 by 720 design space."""
from __future__ import annotations

from collections.abc import Mapping
from math import isfinite
from typing import Any
import unicodedata

from .geometry import Color
from .scene import Scene
from .ui import FilledRect, FontAtlas, Label, ScreenLayout


BINDINGS = frozenset("district day clock cash pending remaining countdown fund escapeNet health stamina investigation bounty mission stage vehicle inventory properties encounter settled relationships fare".split())


def validate_screens(data: Mapping[str, Any]) -> None:
    ids = set()
    for screen in data.get("screens", []):
        name = screen["id"]
        if name in ids or screen.get("kind") not in ("hud", "menu"):
            raise ValueError(f"Screen {name}: expected a unique ID and HUD or menu kind")
        ids.add(name)
        for key in ("x","y","width","height"):
            value = screen.get(key)
            if type(value) not in (int,float) or not isfinite(value) or (key in ("width","height") and value<=0):
                raise ValueError(f"Screen {name}: invalid {key}")
        for key in ("accent","background"):
            color(screen[key])
        for field in screen.get("fields", []):
            if field.get("binding") not in BINDINGS or not isinstance(field.get("label"),str):
                raise ValueError(f"Screen {name}: choose a supported binding and label")


def color(value: str) -> Color:
    if not isinstance(value,str) or len(value)!=7 or value[0]!="#":
        raise ValueError(f"Expected #RRGGBB screen color, got {value!r}")
    return Color(*(int(value[i:i+2],16)/255 for i in (1,3,5)))


def display_text(value: object) -> str:
    replacements = {0x2019:"'", 0x2018:"'", 0x201C:'"', 0x201D:'"', 0x2014:" - ",
                    0x2013:"-", 0x2026:"...", 0xB7:"/", 0x2192:">"}
    text = str(value).translate(replacements)
    return unicodedata.normalize("NFKD",text).encode("ascii","ignore").decode("ascii")


class ScreenCanvas:
    """Reuse GPU overlay objects across live value changes and hide unused widgets."""
    def __init__(self, scene: Scene, font: FontAtlas) -> None:
        self.scene, self.font = scene, font
        self.line_height = max(region.height for region in font.glyphs.values())
        self.items: dict[str, FilledRect | Label] = {}
        self.used: set[str] = set()
        self.scale_x = 1.

    def begin(self) -> None:
        self.used.clear()
        self.scale_x = self.scene.viewport.aspect * 720 / 1280

    def _place(self, obj: FilledRect | Label, x: float, y: float, h: float, tint: str) -> None:
        v = obj.layout
        v.inset_x, v.inset_y, v.height = x*self.scale_x, y, h
        v.tint, v.visible = color(tint), True

    def rect(self, key: str, x: float, y: float, w: float, h: float, tint: str, alpha: float = 1.) -> None:
        self.used.add(key)
        obj = self.items.get(key)
        if obj is None:
            obj = FilledRect(layout=ScreenLayout(reference_height=720))
            self.scene.add(obj)
            self.items[key] = obj
        assert isinstance(obj,FilledRect)
        self._place(obj,x,y,h,tint)
        obj.layout.width, obj.layout.opacity = max(0,w*self.scale_x), alpha

    def width(self, text: str, h: float, spacing: int = 1) -> float:
        return sum(self.font.glyphs[c].width + spacing for c in text if c in self.font.glyphs)*h/self.line_height

    def text(self, key: str, value: object, x: float, y: float, h: float, tint: str,
             max_width: float, *, spacing: int = 1) -> None:
        self.used.add(key)
        obj = self.items.get(key)
        if obj is None:
            obj = Label("",font=self.font,layout=ScreenLayout(reference_height=720))
            self.scene.add(obj)
            self.items[key] = obj
        assert isinstance(obj,Label)
        text = display_text(value).replace("\n"," ")
        width = max(1,max_width*self.scale_x)
        if self.width(text,h,spacing)>width:
            while text and self.width(text+"...",h,spacing)>width:
                text=text[:-1]
            text=text.rstrip()+"..."
        obj.text, obj.spacing = text,spacing
        self._place(obj,x,y,h,tint)

    def end(self) -> None:
        for key,obj in self.items.items():
            if key not in self.used:
                obj.layout.visible=False
