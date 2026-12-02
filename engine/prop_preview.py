"""Built-in mechanic graphics drawn from the same art as the room runtime."""

from collections.abc import Mapping
from math import isfinite
from typing import Any

from .advanced_mechanics import KINDS as FEATURE_KINDS, feature_texture
from .interaction_mechanics import pushable_texture
from .object_mechanics import body_sprite, socket_sprite, surface_sprite
from .world2d import Sprite, Vec2
from .world_mechanics import STATIONS, rain_sprite, station_sprite


_PHYSICAL_OBJECTS = frozenset((
    "carry-object", "throw-object", "stack-object", "break-object", "physical-object", "room-object",
))


def _dimension(value: object, fallback: float) -> float:
    if (not isinstance(value, (int, float)) or isinstance(value, bool)
            or isinstance(value, float) and not isfinite(value) or value <= 0):
        return fallback
    return float(max(1, min(1024, value)))


def _size(values: Mapping[str, Any], width: float, height: float) -> Vec2:
    return Vec2(_dimension(values.get("width"), width), _dimension(values.get("height"), height))


def prop_preview(kind: str, slot: str, values: Mapping[str, Any]) -> Sprite | None:
    """Resolve the default artwork for a supported picker recipe or placed mechanic."""
    if kind == "weather-cycle" and slot == "rain":
        return rain_sprite()
    if slot != "graphic":
        return None
    if kind in ("push-pull", "prop"):
        return Sprite(pushable_texture(), size=_size(values, 24, 24), sampling="nearest")
    if kind in _PHYSICAL_OBJECTS:
        return body_sprite(_size(values, 20, 20), breakable=kind == "break-object" or values.get("breakable") is True)
    if kind in ("slot-object", "socket"):
        return socket_sprite(_size(values, 28, 28))
    if kind.startswith("surface-"):
        return surface_sprite(kind.removeprefix("surface-"), _size(values, 72, 32))
    if kind.startswith("feature-"):
        feature = kind.removeprefix("feature-")
        if feature in FEATURE_KINDS and feature != "spawn":
            return Sprite(feature_texture(feature, solid=feature == "variant"), size=_size(values, 24, 24), sampling="nearest")
    if kind in STATIONS:
        return station_sprite(_size(values, 32, 24))
    return None
