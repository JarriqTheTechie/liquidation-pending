"""Built-in artwork for placeable route, puzzle and tactics mechanics."""

from collections.abc import Mapping
from math import isfinite
from typing import Any

from .puzzle_mechanics import _puzzle_sprite
from .route_mechanics import _route_sprite, grapple_rope_sprite
from .turn_mechanics import TurnSpec, _board_art, _PAWN, _SIDE_TONES
from .world2d import Sprite, Vec2


_ROUTE_SIZES = {
    "waypoint-route": (30, 12), "vehicle": (34, 16), "camera-rail": (210, 110),
    "elevator": (42, 12), "ladder": (18, 96), "ledge": (24, 22),
    "wall-traversal": (24, 96), "zipline": (24, 18), "grapple": (18, 18),
}
_PUZZLE_SIZES = {
    "puzzle-hinge": (46, 8), "puzzle-rope": (22, 8), "puzzle-spring": (28, 12),
    "puzzle-bridge": (72, 8), "puzzle-swing": (54, 10), "puzzle-pulley": (38, 10),
    "puzzle-switch": (18, 18), "puzzle-device": (16, 48), "puzzle-emitter": (16, 16),
    "puzzle-mirror": (28, 6), "puzzle-receiver": (18, 18),
}


def _bounded(values: Mapping[str, Any], field: str, default: float, low: float, high: float) -> float:
    value = values.get(field)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        value = default
    elif isinstance(value, float) and not isfinite(value):
        value = default
    return float(max(low, min(high, value)))


def _size(values: Mapping[str, Any], default: tuple[int, int]) -> Vec2:
    return Vec2(_bounded(values, "width", default[0], 1., 4096.),
                _bounded(values, "height", default[1], 1., 4096.))


def stage_preview(kind: str, slot: str, values: Mapping[str, Any]) -> Sprite | None:
    """Build a sprite with the same default artwork used by the runtime."""
    if kind == "grapple" and slot == "rope":
        return grapple_rope_sprite()
    if slot != "graphic":
        return None
    if kind in _ROUTE_SIZES:
        return _route_sprite(kind, _size(values, _ROUTE_SIZES[kind]))
    if kind in _PUZZLE_SIZES:
        return _puzzle_sprite(kind, _size(values, _PUZZLE_SIZES[kind]))
    if kind == "tactics-board":
        size = _size(values, (144, 96))
        columns = int(_bounded(values, "columns", 6, 2, 16))
        rows = int(_bounded(values, "rows", 4, 2, 16))
        cost = int(_bounded(values, "moveCost", 1, 1, 100))
        board = TurnSpec("preview", Vec2(), size, columns, rows, (cost,) * (columns * rows), cost, 1, 0, ())
        return Sprite(_board_art(board), size=size)
    if kind == "tactics-unit":
        side = values.get("side", "blue")
        tone = _SIDE_TONES[1 if side == "red" else 0]
        return Sprite(_PAWN, tint=tone, size=_size(values, (12, 12)))
    return None
