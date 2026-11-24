"""Shared building dimensions and placements for the city and its scenery bake."""

from typing import NamedTuple


AVENUES = (-48, -24, 0, 24, 48)
LOT_OFFSETS = ((8, 8), (16, 8), (8, 16), (16, 16))
SIGNAL_CORNERS = ((4.35, -27.4), (-4.35, 3.4), (19.65, 3.4), (4.35, 27.4))


class Building(NamedTuple):
    name: str
    width: float
    height: float
    depth: float
    height_scale: float


def building_at(a: int, b: int, i: int) -> Building | None:
    if (a * 2 + b + i) % 6 == 0:
        return None
    shops = ("building_concrete", "building_diner", "building_pizzeria")
    shop = shops[(a + 2 * b + i // 2) % len(shops)]
    kind = (a + 2 * b + i) % 3
    name, w, h, d = (("building_brick", 6.7, 7.6, 6.2), (shop, 6.9, 4.9, 6.3), ("building_tower", 6.3, 12.2, 6.1))[
        kind
    ]
    variation = (2 * a + b + i) % 5
    # Allow roughly 2.7–3 m per residential floor beside the 1.79 m pedestrians.
    # Single-storey shop signs, doors and awnings keep their street-level scale.
    scale = (1.80 + .065 * variation, .86 + .07 * variation, 1.55 + .075 * variation)[kind]
    return Building(name, w, h, d, scale)
