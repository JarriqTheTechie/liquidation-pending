"""Validated, self-contained SVG artwork for the 2D scene and Studio."""

from ctypes import CDLL, POINTER, byref, c_char_p, c_float, c_int, c_void_p, string_at
from dataclasses import dataclass
from functools import cache
from math import ceil, isfinite
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from .native import VECTOR_LIBRARY

_NUMBER = r"[+-]?(?:(?:\d+\.?\d*)|(?:\.\d+))(?:[eE][+-]?\d+)?"
_PAINT = {"fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit",
          "opacity", "fill-opacity", "stroke-opacity", "fill-rule", "display"}
_COMMON = {"id", "transform", "style"} | _PAINT
_TAGS = {
    "svg": {"width", "height", "viewBox", "version", "preserveAspectRatio"},
    "g": set(), "defs": set(), "title": set(), "desc": set(),
    "linearGradient": {"x1", "x2", "y1", "y2", "gradientUnits", "gradientTransform", "spreadMethod"},
    "stop": {"offset", "stop-color", "stop-opacity"},
    "path": {"d"}, "rect": {"x", "y", "width", "height", "rx", "ry"},
    "circle": {"cx", "cy", "r"}, "ellipse": {"cx", "cy", "rx", "ry"},
    "line": {"x1", "y1", "x2", "y2"}, "polyline": {"points"}, "polygon": {"points"},
}
_XMLNS = "{http://www.w3.org/2000/svg}"
_COMMANDS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}
_NAMED_COLORS = frozenset("""
aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet
brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan
darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen
darkorange darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey
darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite
forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew
hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue
lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon
lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime
limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple
mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue
mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid
palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum
powderblue purple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell sienna
silver skyblue slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato
turquoise violet wheat white whitesmoke yellow yellowgreen
""".split())
_LENGTH_ATTRIBUTES = {"width", "height", "x", "y", "x1", "x2", "y1", "y2", "cx", "cy", "r",
                      "rx", "ry", "stroke-width", "stroke-miterlimit"}


def _length(value: str) -> tuple[float, str]:
    match = re.fullmatch(rf"({_NUMBER})(px|%)?", value.strip())
    if not match or abs(number := float(match[1])) > 5_000_000 or not isfinite(number):
        raise ValueError(f"invalid SVG length {value!r}")
    return number, match[2] or ""


def _paint_color(value: str) -> str:
    value = value.strip().lower()
    if re.fullmatch(r"#[\da-f]{3}(?:[\da-f]{3})?", value) or value in _NAMED_COLORS:
        return value
    if value == "rebeccapurple":
        return "#663399"
    rgb = re.fullmatch(r"rgb\(([^()]+)\)", value)
    if rgb:
        channels = [_length(channel) for channel in rgb[1].split(",")]
        if len(channels) == 3 and all(unit in ("", "%") for _, unit in channels):
            return "#" + "".join(f"{round(min(255, max(0, n * (255/100 if unit else 1)))):02x}"
                                 for n, unit in channels)
    raise ValueError("unsupported color " + value)


def _numbers(value: str) -> list[float]:
    if re.sub(_NUMBER, "", value).strip(" ,\t\n\r"):
        raise ValueError("expected a list of numbers")
    numbers = [float(n) for n in re.findall(_NUMBER, value)]
    if any(not isfinite(n) or abs(n) > 5_000_000 for n in numbers):
        raise ValueError("coordinate outside supported range")
    return numbers


def _dimension(value: str) -> float:
    if not re.fullmatch(_NUMBER + "(?:px)?", value.strip()):
        raise ValueError("expected a pixel dimension")
    return _numbers(value.strip().removesuffix("px"))[0]


def _path(value: str) -> None:
    groups = tuple(re.finditer(r"([MLHVCSQTAZ])([^MLHVCSQTAZ]*)", value, re.I))
    if not groups or groups[0][1].upper() != "M" or value[:groups[0].start()].strip():
        raise ValueError("path must begin with moveto")
    for group in groups:
        cmd, coords = group[1].upper(), _numbers(group[2])
        size = _COMMANDS[cmd]
        if (not size and coords) or (size and (not coords or len(coords) % size)):
            raise ValueError(f"invalid coordinates for path command {cmd}")
        if cmd == "A" and any(coords[i] not in (0, 1) for i in range(len(coords)) if i % 7 in (3, 4)):
            raise ValueError("arc flags must be zero or one")


def _transform(value: str) -> None:
    calls = tuple(re.finditer(r"([a-zA-Z]+)\s*\(([^()]*)\)", value))
    counts = {"matrix": {6}, "translate": {1,2}, "scale": {1,2}, "rotate": {1,3}, "skewX": {1}, "skewY": {1}}
    tail = 0
    for call in calls:
        if value[tail:call.start()].strip(" ,\t\r\n") or len(_numbers(call[2])) not in counts.get(call[1], set()):
            raise ValueError("unsupported transform " + call[0])
        tail = call.end()
    if not calls or value[tail:].strip():
        raise ValueError("invalid transform")


@dataclass(frozen=True, eq=False, slots=True)
class VectorArtwork:
    width: int
    height: int
    source: bytes
    name: str

    def rgba(self) -> bytes:
        if self.width*self.height > 16_777_216:
            raise ValueError(f"{self.name}: vector texture inputs support up to 16 megapixels")
        from ctypes import create_string_buffer
        data = create_string_buffer(self.width*self.height*4)
        if not _library().lp_svg_raster(self.source,self.width,self.height,data):
            raise ValueError(f"{self.name}: could not rasterize vector texture")
        return data.raw

    def triangles(self, scale: float) -> bytes:
        """Return consecutive (x, y, red, green, blue, alpha) triangle vertices."""
        api = _library()
        pointer, count = c_void_p(), c_int()
        if not api.lp_svg_mesh(self.source, scale, byref(pointer), byref(count)):
            raise ValueError(f"{self.name}: SVG geometry could not be tessellated")
        try:
            return string_at(pointer, count.value * 24) if count.value else b""
        finally:
            api.lp_svg_free(pointer)


@cache
def _library() -> CDLL:
    dll = CDLL(str(VECTOR_LIBRARY))
    dll.lp_svg_mesh.argtypes = [c_char_p, c_float, POINTER(c_void_p), POINTER(c_int)]
    dll.lp_svg_mesh.restype = c_int
    dll.lp_svg_free.argtypes = [c_void_p]
    dll.lp_svg_free.restype = None
    dll.lp_svg_raster.argtypes = [c_char_p,c_int,c_int,c_void_p]
    dll.lp_svg_raster.restype = c_int
    return dll


def parse_svg(text: str | bytes, *, name: str = "SVG") -> VectorArtwork:
    """Read a bounded SVG document. Errors identify the offending drawable or group."""
    if isinstance(text, bytes):
        try:
            text = text.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError(f"{name}: expected UTF-8 SVG artwork") from error
    if len(text) > 4_000_000 or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I):
        raise ValueError(f"{name}: expected a self-contained SVG under 4 MB")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ValueError(f"{name}: {error}") from error
    if root.tag.removeprefix(_XMLNS) != "svg":
        raise ValueError(f"{name}: expected an SVG root")
    ids: set[str] = set()
    gradients: set[str] = set()
    refs: list[tuple[str,str]] = []
    stack = [(root, 0)]
    nodes = 0
    while stack:
        el, depth = stack.pop()
        el.tag = tag = el.tag.removeprefix(_XMLNS)
        ident = el.get("id", "")
        label = f"{name}: <{tag}{' #'+ident if ident else ''}>"
        try:
            nodes += 1
            if nodes > 16000 or depth > 64:
                raise ValueError("drawing exceeds supported complexity")
            if tag not in _TAGS or (tag == "svg" and depth):
                raise ValueError("unsupported SVG element")
            if ident:
                if ident in ids or len(ident.encode()) > 62:
                    raise ValueError("expected a unique ID of at most 62 bytes")
                ids.add(ident)
                if tag == "linearGradient":
                    gradients.add(ident)
            # Make CSS presentation precedence independent of XML attribute ordering.
            style = el.attrib.pop("style", "")
            for entry in style.split(";"):
                if entry.strip():
                    key, sep, val = entry.partition(":")
                    if not sep or key.strip() not in _PAINT | {"stop-color", "stop-opacity"}:
                        raise ValueError("unsupported style " + entry)
                    el.set(key.strip(), val.strip())
            for k, v in el.attrib.items():
                if k not in _COMMON | _TAGS[tag]:
                    raise ValueError("unsupported attribute " + k)
                if k in ("transform", "gradientTransform"):
                    _transform(v)
                elif k in ("fill","stroke","stop-color"):
                    if v.startswith("url("):
                        match = re.fullmatch(r"url\(#([\w.:-]+)\)", v)
                        if not match:
                            raise ValueError("expected local gradient paint")
                        refs.append((match[1], label))
                    elif v != "none" or k == "stop-color":
                        el.set(k, _paint_color(v))
                elif k in _LENGTH_ATTRIBUTES:
                    number, unit = _length(v)
                    if k in ("width", "height", "r", "rx", "ry", "stroke-width") and number < 0:
                        raise ValueError(f"{k} must be nonnegative")
                    if k == "stroke-miterlimit" and (unit or number < 1):
                        raise ValueError("stroke-miterlimit must be at least one")
                elif k in ("opacity", "fill-opacity", "stroke-opacity", "stop-opacity", "offset"):
                    number, unit = _length(v)
                    if unit == "px":
                        raise ValueError(f"{k} expects a fraction or percent")
                    value = min(1., max(0., number / 100 if unit else number))
                    if k == "opacity" and tag in ("g", "svg") and value != 1:
                        raise ValueError("apply opacity to individual shapes or use inherited fill-opacity")
                    el.set(k,str(value))
                elif k == "d":
                    _path(v)
                elif k == "points":
                    if len(_numbers(v)) % 2:
                        raise ValueError("expected coordinate pairs")
                elif k == "gradientUnits" and v not in ("objectBoundingBox","userSpaceOnUse"):
                    raise ValueError("unsupported gradient units")
                elif k == "spreadMethod" and v != "pad":
                    raise ValueError("only pad gradient spreading is supported")
                elif k == "display" and v not in ("none","inline"):
                    raise ValueError("unsupported display mode")
                elif k == "fill-rule" and v not in ("evenodd","nonzero"):
                    raise ValueError("unsupported fill rule")
                elif k == "stroke-linejoin" and v not in ("round","bevel","miter"):
                    raise ValueError("unsupported stroke join")
                elif k == "stroke-linecap" and v not in ("round","square","butt"):
                    raise ValueError("unsupported stroke cap")
            stack.extend((child,depth+1) for child in reversed(el))
        except ValueError as error:
            raise ValueError(f"{label}: {error}") from error
    for ident, label in refs:
        if ident not in gradients:
            raise ValueError(f"{label}: missing linear gradient #{ident}")
    try:
        box = _numbers(root.attrib["viewBox"]) if "viewBox" in root.attrib else []
        if box and (len(box)!=4 or min(box[2:])<=0):
            raise ValueError("invalid viewBox")
        w = _dimension(root.attrib["width"]) if "width" in root.attrib else (box[2] if box else 0)
        h = _dimension(root.attrib["height"]) if "height" in root.attrib else (box[3] if box else 0)
        if not (0 < w <= 65536 and 0 < h <= 65536):
            raise ValueError("expected a positive width and height or viewBox, up to 65536")
        root.set("width", str(w))
        root.set("height", str(h))
    except ValueError as error:
        raise ValueError(f"{name}: <svg>: {error}") from error
    return VectorArtwork(ceil(w), ceil(h), ET.tostring(root, encoding="utf-8"), name)


def load_svg(path: Path) -> VectorArtwork:
    try:
        return parse_svg(path.read_bytes(), name=str(path))
    except OSError as error:
        raise ValueError(f"{path}: {error}") from error
