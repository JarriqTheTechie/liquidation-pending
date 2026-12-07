"""Reusable canvas layers, scene illumination and deterministic CPU sprite emitters."""

from copy import deepcopy
from dataclasses import dataclass
import json
from math import ceil, cos, floor, isfinite, radians, sin
from pathlib import PurePosixPath
from random import Random
from typing import Any

from .assets import TextureData
from .geometry import Color, WHITE
from .ui import Anchor, Image, Label, ScreenLayout
from .world2d import DirectionalLight2D, Lighting2D, PointLight2D, Sprite, Vec2

WHITE_PIXEL = TextureData(width=1, height=1, rgba=b"\xff" * 4)


def _number(row, key, default, minimum=-1e6, maximum=1e6):
    value = row.get(key, default)
    if type(value) not in (int, float) or not isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"{key} must be between {minimum:g} and {maximum:g}")
    return value


def _xy(row, key, default=(0, 0)):
    value = row.get(key, {})
    if not isinstance(value, dict):
        raise ValueError(f"Expected a position for {key}")
    return Vec2(_number(value, "x", default[0]), _number(value, "y", default[1]))


def _color(text):
    if isinstance(text, str) and len(text) == 7 and text.startswith("#"):
        try:
            return Color(*(int(text[i:i+2], 16) / 255 for i in (1, 3, 5)))
        except ValueError:
            pass
    raise ValueError("Choose an RGB color in #rrggbb format")


def _rows(doc, key, maximum):
    values = doc.get(key, [])
    if not isinstance(values, list) or len(values) > maximum or any(not isinstance(row, dict) for row in values):
        raise ValueError(f"Expected up to {maximum} {key}")
    return values


def _hud_layout(row: dict[str, Any], default_height: float) -> ScreenLayout:
    anchor = row.get("anchor", "TOP_LEFT")
    if not isinstance(anchor, str) or anchor not in Anchor.__members__:
        raise ValueError("Choose a HUD anchor")
    position = _xy(row, "position")
    return ScreenLayout(anchor=Anchor[anchor], inset_x=position.x, inset_y=position.y,
                        height=_number(row, "height", default_height, .1),
                        opacity=_number(row, "opacity", 1, 0, 1))


@dataclass(slots=True)
class HudLabel2D:
    binding: str
    text: str
    variable: str
    label: Label

    @classmethod
    def read(cls, row: dict[str, Any]) -> "HudLabel2D":
        binding = row.get("binding")
        if binding not in ("text", "health", "variable") or not isinstance(row.get("text"), str):
            raise ValueError("Choose a HUD label type and supply its text")
        variable = row.get("variable", "") if binding == "variable" else ""
        if binding == "variable" and (not isinstance(variable, str) or not variable.strip()):
            raise ValueError("Choose a Rules variable for the HUD counter")
        layout = _hud_layout(row, 16)
        layout.tint = _color(row.get("color", "#ffffff"))
        result = cls(binding, row["text"], variable, Label("", layout=layout))
        if binding == "text":
            result.display("")
        elif binding == "variable":
            result.display("0")
        return result

    def display(self, value: str) -> None:
        text = " ".join(part for part in (self.text, value) if part)
        # The engine bitmap font contains printable ASCII and supports newlines.
        self.label.text = "".join(ch if " " <= ch <= "~" or ch == "\n" else "?" for ch in text)


@dataclass(frozen=True, slots=True)
class CanvasLayer2D:
    name: str = ""
    order: int = 0
    screen: bool = False
    scroll: Vec2 = Vec2(1, 1)
    autoscroll: Vec2 = Vec2()
    repeat: Vec2 = Vec2()
    repeat_count: int = 1

    def positions(self, origin: Vec2, seconds: float):
        x=origin.x*self.scroll.x - seconds*self.autoscroll.x
        y=origin.y*self.scroll.y - seconds*self.autoscroll.y
        def axis(value,period):
            if not period:return (value,)
            base=value % period
            return tuple(base + n*period for n in range(-self.repeat_count,self.repeat_count+1))
        for px in axis(x,self.repeat.x):
            for py in axis(y,self.repeat.y):
                yield Vec2(px,py)


class ParticleEmitter2D:
    def __init__(self, row):
        self.position = _xy(row, "position")
        self.rate = _number(row, "rate", 12, 0.1, 120)
        self.mode = row.get("mode", "continuous")
        if self.mode not in ("burst", "continuous"):
            raise ValueError("Choose burst or continuous particle emission")
        self.lifetime = _number(row, "lifetime", 1, .05, 20)
        self.speed = _number(row, "speed", 60, 0)
        self.angle = radians(_number(row, "angle", -90))
        self.spread = radians(_number(row, "spread", 45, 0, 360))
        self.gravity = _number(row, "gravity", 50)
        seed = row.get("seed", 1)
        if type(seed) is not int:
            raise ValueError("Particle seed must be an integer")
        self.seed = seed
        self.texture = row.get("texture")
        if self.texture is not None and (not isinstance(self.texture,str) or not self.texture or PurePosixPath(self.texture).suffix.lower() not in (".png",".svg")):
            raise ValueError("Choose a PNG or SVG particle texture")
        self.material = row.get("material")
        if self.material is not None and (not isinstance(self.material,str) or not self.material):
            raise ValueError("Choose a particle material")
        size = _number(row, "size", 6, .1, 1024)
        tint = _color(row.get("color", "#ffffff"))
        self.canvas = row.get("canvas", "")
        order = row.get("order", 0)
        if type(order) is not int:
            raise ValueError("Particle draw order must be an integer")
        count = row.get("count", 12) if self.mode == "burst" else ceil(self.rate * self.lifetime)
        if type(count) is not int or not 1 <= count <= 512:
            raise ValueError("A particle emitter can display 1 to 512 simultaneous particles")
        self.sprites = [Sprite(self.texture or WHITE_PIXEL, material=self.material, size=Vec2(size, size),
            visible=False, layer=order, tint=tint, canvas_layer=self.canvas) for _ in range(count)]
        self._directions = [(-1, 0., 0.)] * count

    def sample(self, time: float) -> None:
        last = floor(time * self.rate)
        for index, sprite in enumerate(self.sprites):
            if self.mode == "burst":
                birth, age = index, time
            else:
                birth = last - (last-index) % len(self.sprites)
                age = time - birth / self.rate
            sprite.visible = birth >= 0 and 0 <= age < self.lifetime
            if not sprite.visible:
                continue
            cached, dx, dy = self._directions[index]
            if cached != birth:
                rng = Random(self.seed + birth)
                direction = self.angle + self.spread * (rng.random() - .5)
                dx, dy = self.speed * cos(direction), self.speed * sin(direction)
                self._directions[index] = birth, dx, dy
            sprite.transform.position = Vec2(self.position.x + dx * age, self.position.y + dy * age + .5 * self.gravity * age * age)
            sprite.opacity = min(1., 3 * (1 - age / self.lifetime))


def emitter_settings(document):
    parameters={"mode","count","rate","lifetime","speed","angle","spread","gravity","size","seed","color","texture","material"}
    if not isinstance(document,dict) or document.get("version")!=1 or not isinstance(document.get("emitter"),dict):
        raise ValueError("Expected a version 1 particle emitter resource")
    settings=document["emitter"]
    if settings.keys()-parameters:
        raise ValueError("Particle resources contain emission settings. Name, position, draw order and canvas belong to each placement.")
    return settings


class Rendering2D:
    def __init__(self, document, assets=None, *, dependency=None):
        if not isinstance(document, dict):
            raise ValueError("Expected a 2D rendering document")
        self.document = deepcopy(document)
        self.antialiasing=document.get("antialiasing","none")
        if self.antialiasing not in ("none","spatial"):
            raise ValueError("Choose none or spatial for 2D antialiasing")
        self.layers = {"":CanvasLayer2D()}
        for row in _rows(document,"layers",64):
            name = row.get("name")
            if not isinstance(name,str) or not name.strip() or name in self.layers:
                raise ValueError("Canvas layers need unique, nonempty names")
            order = row.get("order", 0)
            space = row.get("space", "world")
            if type(order) is not int or space not in ("screen", "world"):
                raise ValueError("Choose a canvas space and an integer draw order")
            repeat=_xy(row,"repeat")
            count=row.get("repeat_count",1)
            if repeat.x<0 or repeat.y<0 or type(count) is not int or not 1<=count<=16:
                raise ValueError("Choose nonnegative repeat spacing and 1 to 16 neighboring copies")
            self.layers[name] = CanvasLayer2D(name,order,space=="screen",_xy(row,"scroll",(1,1)),_xy(row,"autoscroll"),repeat,count)
        self.lighting = None
        if any(key in document for key in ("ambient", "lights", "occluders", "directional")):
            lights = tuple(PointLight2D(_xy(row, "position"), _number(row, "radius", 120, .1),
                _color(row.get("color", "#ffffff")), _number(row,"intensity",1,0,1),_number(row,"height",64,.01)) for row in _rows(document,"lights",8))
            directional = tuple(DirectionalLight2D(_xy(row,"direction",(-1,-1)),_color(row.get("color","#ffffff")),
                _number(row,"intensity",1,0,1),_number(row,"elevation",.65,.001,10)) for row in _rows(document,"directional",4))
            edges = []
            for row in _rows(document,"occluders",16):
                points = row.get("points")
                if not isinstance(points,list) or len(points)<2:
                    raise ValueError("An occluder needs at least two points")
                points = [_xy({"point":point},"point") for point in points]
                edges.extend(zip(points, points[1:]))
                if len(points)>2:
                    edges.append((points[-1],points[0]))
            self.lighting = Lighting2D(_color(document.get("ambient","#ffffff")),lights,tuple(edges),directional)
        self.resources=set()
        self.emitters=[]
        for placement in _rows(document,"emitters",32):
            row=placement
            if "resource" in placement:
                file=placement["resource"]
                if not isinstance(file,str) or not file.startswith("emitters/") or not file.endswith(".emitter.json") or ".." in PurePosixPath(file).parts:
                    raise ValueError("Choose a resource under emitters/ ending in .emitter.json")
                self.resources.add(file)
                if dependency:dependency(file)
                if assets is None:raise ValueError("A particle emitter resource needs its project asset directory")
                path=assets._path(file)
                settings=emitter_settings(json.loads(path.read_bytes())) if path.is_file() or dependency is None else {}
                row={**settings,**{key:placement[key] for key in ("name","position","canvas","order") if key in placement}}
            self.emitters.append(ParticleEmitter2D(row))
        self.hud=[]
        for row in _rows(document,"hud",128):
            texture=row.get("texture")
            if not isinstance(texture,str) or PurePosixPath(texture).suffix.lower() not in (".png",".svg"):
                raise ValueError("Choose a PNG or SVG for the HUD graphic")
            layout = _hud_layout(row, 64)
            layout.width = _number(row, "width", 64, .1)
            layout.rotation_degrees = _number(row, "rotation", 0)
            self.hud.append(Image(texture,material=row.get("material"),layout=layout))
        self.hud_labels = [HudLabel2D.read(row) for row in _rows(document, "hud_labels", 128)]
        for emitter in self.emitters:
            self.layer(emitter.canvas)
        if sum(len(emitter.sprites) for emitter in self.emitters) > 2048:
            raise ValueError("A scene can display up to 2,048 emitted particles")
        self.time = 0.
        self.seek(0.)

    def layer(self, name) -> CanvasLayer2D:
        if name not in self.layers:
            raise ValueError(f"Unknown canvas layer {name!r}")
        return self.layers[name]

    def seek(self, time: float) -> None:
        self.time = time
        for emitter in self.emitters:
            emitter.sample(time)

    def dependencies(self):
        return self.resources | {name for item in [*self.emitters,*self.hud] for name in (item.texture,item.material) if name}
