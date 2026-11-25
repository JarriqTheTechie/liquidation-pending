"""Walkable shrine terraces, the bridge over the cloud sea, and the summit court."""

from __future__ import annotations

import itertools
from math import cos, floor, radians, sin
from pathlib import Path

from engine.collision import Bounds, CollisionWorld, Wall
from engine.geometry import Position
from engine.scene import DirectionalLight, Scene
from engine.shadows import ShadowSettings

ASSETS = Path(__file__).resolve().parent / "assets"
# Each flight has sixteen 150 mm risers with 750 mm treads.
FLIGHTS = (10.0, 40.0, 98.0)
TERRACES = (
    (-12.0, 10.0, 8.0),
    (22.0, 40.0, 8.0),
    (52.0, 88.0, 5.05),
    (88.0, 98.0, 7.0),
    (110.0, 148.0, 11.0),
)


def ground_y(z: float) -> float:
    return round(
        sum(0.15 * max(0, min(16, 1 + floor((z - start) / 0.75))) for start in FLIGHTS),
        5,
    )


def ground(x: float, z: float) -> float:
    return ground_y(z)


def half_width(z: float) -> float:
    for start, end, width in TERRACES:
        if start <= z < end:
            return width
    return 4.5


def _anchor(x: float, z: float) -> Position:
    return Position(x=x, y=ground_y(z), z=z)


SPAWN = _anchor(0, 0)
SENTINEL = _anchor(-0.8, 28)
BRIDGE_BLADE = _anchor(-2, 68)
BRIDGE_SPEAR = _anchor(2, 74)
CHECKPOINT = _anchor(0, 94)
GUARDIAN = _anchor(0, 124)
BELL = _anchor(0, 139)


def _walls() -> list[Wall]:
    from .shrine_scene import layout

    walls: list[Wall] = []

    def box(
        x: float, y: float, z: float, w: float, h: float, d: float, surface: str
    ) -> None:
        walls.append(
            Wall(
                center=Position(x=x, y=y, z=z),
                bounds=Bounds(width=w, height=h, depth=d),
                surface=surface,
            )
        )

    segments = sorted([*TERRACES, *((s, s + 12, 4.5) for s in FLIGHTS)])
    for a, b, width in segments:
        middle = (a + b) / 2
        if a in FLIGHTS:
            for i in range(16):
                z = a + (i + 0.5) * 0.75
                box(0, ground_y(z) - 1.0, z, 2 * width, 2.0, 0.75, "stone")
        else:
            box(
                0,
                ground_y(middle) - 1,
                middle,
                width * 2,
                2,
                b - a,
                "wood" if a == 52 else "stone",
            )
        # The parapets protect the outside edge. Ends also cover the shoulders
        # where a broad terrace meets a narrower flight or bridge.
        y0, y1 = ground_y(a), ground_y(b - 0.001)
        for sign in (-1, 1):
            box(
                sign * (width + 0.18),
                (y0 + y1) / 2 + 0.5,
                middle,
                0.36,
                y1 - y0 + 1.2,
                b - a,
                "railing",
            )
    for (a, b, wide), (_a, _b, nxt) in itertools.pairwise(segments):
        if wide != nxt:
            for sign in (-1, 1):
                box(
                    sign * (wide + nxt) / 2,
                    ground_y(b) + 0.5,
                    b,
                    abs(wide - nxt),
                    1.2,
                    0.35,
                    "railing",
                )
    for z in (-12.0, 148.0):
        box(
            0,
            ground_y(z) + 0.55,
            z,
            half_width(z - 0.01 if z > 0 else z) * 2,
            1.3,
            0.35,
            "railing",
        )
    # Use the same placements as the renderer, so landmarks stay solid when
    # dressing changes. The bell hangs above the interaction point.
    for prop in layout(False):
        if abs(prop.x) > half_width(prop.z) + 0.5:
            continue
        x, y, z = prop.x, prop.y, prop.z
        s = prop.size[0]
        if prop.name == "gate_torii":
            for side in (-1, 1):
                box(
                    x + side * 4.15 * s,
                    y + 3.43 * s,
                    z,
                    0.78 * s,
                    6.86 * s,
                    0.78 * s,
                    "wood",
                )
        elif prop.name == "bell_pavilion":
            for side in (-1, 1):
                for end in (-1, 1):
                    box(
                        x + side * 4.2,
                        y + 2.68,
                        z + end * 3.1,
                        0.66,
                        5.36,
                        0.66,
                        "wood",
                    )
        elif prop.name in ("windswept_pine", "ember_maple", "split_cedar"):
            box(x, y + 1.55 * s, z, 0.74 * s, 3.1 * s, 0.76 * s, "wood")
        elif prop.name == "bronze_lantern":
            box(x, y + 1.1 * s, z, 0.7 * s, 2.2 * s, 0.7 * s, "stone")
        elif prop.name == "offering_table":
            a = radians(prop.yaw)
            w = abs(cos(a)) * 2.0 + abs(sin(a))
            d = abs(cos(a)) + abs(sin(a)) * 2.0
            box(x, y + 0.51 * s, z, w * s, 1.02 * s, d * s, "wood")
    return walls


def add_collision(world: CollisionWorld) -> None:
    for wall in _walls():
        world.register(wall)


def build_world() -> CollisionWorld:
    from .duel_collision import ShrineCollisionWorld

    return ShrineCollisionWorld(_walls())


def shrine_light(cinematic: bool = False) -> DirectionalLight:
    return DirectionalLight(
        direction=Position(x=-0.68, y=0.86, z=-0.46),
        ambient=0.58,
        shadows=ShadowSettings(
            resolution=2048 if cinematic else 1024,
            center=Position(y=4, z=67),
            width=160,
            height=122,
            depth=220,
        ),
    )


def add_scenery(scene: Scene, *, cinematic: bool = False) -> None:
    from .shrine_scene import populate

    populate(scene, cinematic)


def update_scenery(scene: Scene, elapsed: float, bell: float = 0.0) -> None:
    from .shrine_scene import animate

    animate(scene, elapsed, bell)
