"""Dress the shrine with metres-based models and share their geometry across placements."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from math import cos, sin
from random import Random
from weakref import WeakKeyDictionary

from engine.assets import AssetDirectory
from engine.geometry import Color, Position, Scale, Transform
from engine.scene import Material, Scene, SceneObject

from .shrine import ASSETS, BELL, FLIGHTS, TERRACES, ground_y


@dataclass(frozen=True, slots=True)
class Placement:
    name: str
    x: float
    y: float
    z: float
    yaw: float
    size: tuple[float, float, float]
    shade: tuple[float, float, float]
    distant: bool


def layout(cinematic: bool) -> list[Placement]:
    placements = []
    x: float
    z: float
    rng = Random(421)

    def put(
        n: str,
        x: float,
        z: float,
        *,
        y: float | None = None,
        yaw: float = 0,
        size: float | tuple[float, float, float] = 1.0,
        shade: tuple[float, float, float] = (1.0, 1.0, 1.0),
        distant: bool = False,
    ) -> None:
        placements.append(
            Placement(
                n,
                x,
                ground_y(z) if y is None else y,
                z,
                yaw,
                (size, size, size) if isinstance(size, (int, float)) else size,
                shade,
                distant,
            )
        )

    put("sky_panorama", 0, 67, y=3, distant=True)
    for x, z, s, h in (
        (-68, 63, 2.40, -30),
        (65, 90, 2.15, -22),
        (-88, 128, 2.8, -30),
        (98, 146, 2.4, -23),
        (29, 173, 2.2, -19),
        (-44, -30, 1.55, -23),
        (80, -25, 2.52, -29),
        (-112, 178, 3.45, -33),
        (-70, 218, 2.9, -40),
        (128, 211, 3.1, -42),
        (47, 239, 3.42, -45),
    ):
        put(
            "rocky_spire",
            x,
            z,
            y=h,
            size=(s, s * 0.85, s),
            yaw=rng.randrange(360),
            distant=True,
        )
    for x, z, s in (
        (-49, 13, 1.3),
        (56, 44, 1.23),
        (-41, 63, 1.55),
        (43, 114, 1.32),
        (56, 149, 1.75),
        (-82, 167, 1.83),
        (-43, 141, 1.12),
        (38, -38, 1.8),
    ):
        put(
            "cloud_bank",
            x,
            z,
            y=rng.uniform(-19, -13),
            size=(s, 1, s),
            yaw=rng.uniform(-16, 16),
            distant=True,
        )
    for a, b, width in TERRACES:
        if a == 52:
            for z in range(55, 88, 6):
                put("bridge_deck", 0, z)
                for side in (-1, 1):
                    put("red_balustrade", side * 5.05, z)
            for z in (55.2, 61.1, 84.8):
                put("bridge_gallery", 0, z)
            for z in (53.1, 64.2, 81.0, 87.2):
                put("bridge_pier", 0, z)
            for z in (55.2, 85.0):
                for side in (-1, 1):
                    put(
                        "lantern_cluster",
                        side * 4.05,
                        z,
                        y=ground_y(z) + 3.90,
                        size=0.66,
                        yaw=side * 6,
                    )
            continue
        tiles = round((b - a) / 6)
        cols = round(width / 4)
        for iz in range(tiles):
            z = a + (iz + 0.5) * (b - a) / tiles
            for ix in range(cols):
                x = width * (-1 + (ix + 0.5) * 2 / cols)
                put(
                    "terrace_paving",
                    x,
                    z,
                    size=(width * 2 / (cols * 8), 1, (b - a) / (6 * tiles)),
                    yaw=180 if (iz + ix) % 2 else 0,
                )
        for side in (-1, 1):
            for i in range(max(1, round((b - a) / 6))):
                length = (b - a) / max(1, round((b - a) / 6))
                put(
                    "red_balustrade",
                    side * width,
                    a + (i + 0.5) * length,
                    size=(0.94, 0.88, length / 6),
                )
        for z in range(round(a) + 1, round(b), 8):
            put(
                "cliff_plinth",
                0,
                z,
                y=ground_y(z - 11) - 0.25,
                size=(width / 6.65, 1.04, 1.14),
                yaw=rng.uniform(-11, 11),
            )
    for start in FLIGHTS:
        put("lantern_stair", 0, start, y=ground_y(start - 0.01))
        put(
            "cliff_plinth",
            0,
            start + 4.0,
            y=ground_y(start - 0.01) - 0.48,
            size=(0.92, 0.80, 1.17),
        )
        put(
            "cliff_plinth",
            0,
            start + 9.2,
            y=ground_y(start - 0.01) - 0.28,
            size=(0.88, 0.92, 1.04),
            yaw=168,
        )
    for z, w, sc in (
        (6.0, 6.8, 1.03),
        (13, 4.6, 0.84),
        (19, 4.6, 0.88),
        (33.5, 6.45, 1.09),
        (44, 4.68, 0.85),
        (50, 4.68, 0.82),
        (90.5, 6.04, 1.04),
        (100, 4.62, 0.88),
        (108, 4.64, 0.93),
        (115, 9.5, 1.03),
        (133.5, 9.2, 1.13),
    ):
        for side in (-1, 1):
            put("bronze_lantern", side * w, z, size=sc)
    for z, sc in ((5.7, 0.91), (39.1, 1.0), (110.7, 1.09)):
        put("gate_torii", 0, z, size=sc)
        put("sacred_rope", 0, z - 0.31 * sc, y=ground_y(z) + 5.31 * sc, size=sc)
    for x, z, yaw in (
        (-6.8, 3, 35),
        (6.8, 32, -65),
        (-4.9, 59, 19),
        (4.9, 78, 178),
        (-8.8, 116, 27),
        (9.4, 138, 190),
    ):
        put("wind_banner", x, z, yaw=yaw)
    # Stone islands supporting the side halls and the distant landmark pagoda.
    for x, z, s, y in (
        (-15.9, 28, 1.18, 2.18),
        (17.2, 31, 1.25, 2.04),
        (22, 69, 1.32, 4.0),
        (-19, 94, 1.1, 4.21),
        (-19, 135, 1.25, 6.38),
        (20, 139, 1.32, 6.72),
    ):
        put("cliff_plinth", x, z, y=y, size=(s, 1.39, s), yaw=rng.uniform(-17, 17))
    for x, z, y, yaw, sc in (
        (-15.9, 28, 2.0, 65, 1.18),
        (16.4, 32, 2.0, -59, 0.93),
        (-18.2, 95, 4.06, 71, 0.91),
        (18.9, 137.8, 6.50, -45, 0.94),
    ):
        put("pilgrim_hall", x, z, y=y, yaw=-yaw, size=sc)
    put("pagoda_tower", 22, 69, y=4, yaw=-15, size=1.18)
    put("pagoda_tower", -19, 136, y=6.3, yaw=18, size=0.80)
    put("bell_pavilion", BELL.x, BELL.z)
    put("bell_crest", 0, 124)
    put("offering_table", -5.36, 3.76)
    put("offering_table", -3.26, 137.0, yaw=-8)
    put("offering_table", 4.23, 142.0, yaw=23, size=0.88)
    for x, z, yaw in (
        (-6.36, 4, 19),
        (6.59, 24, -25),
        (-5.12, 91, 15),
        (7.65, 132, 168),
    ):
        put("waystones", x, z, yaw=yaw)
    put("votive_rack", 6.89, 7.4, yaw=-47)
    put("votive_rack", -6.89, 35.6, yaw=63)
    put("votive_rack", -6.15, 96.1, yaw=27)
    put("lantern_cluster", 0, 138.0, y=ground_y(139) + 5.49, size=0.78)
    # The foreground frames change sides along the route, leaving the central fight lane open.
    for name, x, z, y, sc, ang in (
        ("ember_maple", -6.84, 6.4, 0, 1.08, -19),
        ("windswept_pine", 7.13, 9.0, 0, 1.06, 68),
        ("split_cedar", 7.2, 31.4, 2.33, 1.13, 23),
        ("ember_maple", -6.89, 37.0, 2.36, 0.83, 145),
        ("windswept_pine", 13.2, 26.0, 2.0, 0.78, 220),
        ("windswept_pine", -16.3, 32.0, 2.0, 0.94, 17),
        ("windswept_pine", 19.4, 69.0, 4.0, 1.19, 112),
        ("windswept_pine", 23.0, 66.0, 3.8, 0.86, 17),
        ("split_cedar", -6.1, 93.9, 4.69, 0.87, 176),
        ("ember_maple", 6.26, 95.7, 4.77, 0.90, 11),
        ("windswept_pine", -9.85, 118.2, 7.13, 1.28, 225),
        ("ember_maple", 10.1, 131.6, 7.12, 1.04, 115),
        ("split_cedar", -10.5, 142.2, 7.1, 1.35, -45),
        ("windswept_pine", 9, 145, 7.1, 1.12, 62),
    ):
        put(name, x, z, y=y, size=sc, yaw=ang)
    if cinematic:
        for x, z, sc in (
            (-16, 23, 0.85),
            (17.8, 35, 0.81),
            (-20.7, 96, 0.87),
            (-16, 139, 0.97),
            (22, 135, 0.73),
        ):
            put(
                "windswept_pine",
                x,
                z,
                y=ground_y(z) - 0.36,
                size=sc,
                yaw=rng.uniform(0, 360),
            )
    return placements


@cache
def _kit() -> AssetDirectory:
    return AssetDirectory(ASSETS)


_bells: WeakKeyDictionary[Scene, Transform] = WeakKeyDictionary()
_cloth: WeakKeyDictionary[Scene, list[tuple[Transform, float, float]]] = (
    WeakKeyDictionary()
)


def populate(scene: Scene, cinematic: bool = False) -> None:
    kit = _kit()
    surface = kit.texture("materials/shrine_atlas.png")
    sprigs = kit.texture("materials/shrine_branches.png")
    _cloth[scene] = []
    # Adjacent repeated opaque objects qualify for GPU instancing on stock backends.
    for p in sorted(layout(cinematic), key=lambda item: item.name):
        asset = kit._model(f"models/scenery/{p.name}.glb")
        for draw in asset.draws:
            sky = p.name == "sky_panorama"
            leaf = draw.cutoff is not None
            ground = p.name in (
                "terrace_paving",
                "lantern_stair",
                "bridge_deck",
                "bell_crest",
            )
            pos = Position(x=p.x, y=p.y, z=p.z)
            trans = None
            yaw = p.yaw
            if p.name == "wind_banner":
                trans = Transform(position=pos, rotation_y_degrees=yaw)
                _cloth[scene].append((trans, p.z, yaw))
                pos = Position()
                yaw = 0
            mat = Material(
                lit=not p.distant,
                casts_shadow=not (p.distant or ground),
                receives_shadow=ground or leaf,
                alpha_cutoff=draw.cutoff,
                sampling="mipmap",
            )
            scene.add(
                SceneObject(
                    mesh=draw.mesh,
                    material=mat,
                    texture=draw.texture if sky else sprigs if leaf else surface,
                    position=pos,
                    transform=trans,
                    rotation_y_degrees=yaw,
                    scale=Scale(x=p.size[0], y=p.size[1], z=p.size[2]),
                    tint=Color(*p.shade),
                )
            )
    pivot = Transform(position=Position(x=BELL.x, y=BELL.y + 5.53, z=BELL.z))
    _bells[scene] = pivot
    draw = kit._model("models/scenery/hanging_bell.glb").draws[0]
    scene.add(
        SceneObject(
            mesh=draw.mesh,
            position=Position(y=-3.93),
            texture=surface,
            transform=pivot,
            material=Material(lit=True, sampling="mipmap"),
        ),
        name="hung-bell",
    )


def animate(scene: Scene, elapsed: float, resonance: float) -> None:
    for trans, z, yaw in _cloth.get(scene, []):
        trans.rotation_y_degrees = (
            yaw + 3.3 * sin(elapsed * 1.66 + z) + 1.4 * cos(elapsed * 2.8 + z)
        )
    if scene in _bells:
        _bells[scene].pitch_degrees = (
            max(0, min(1, resonance)) * 6.5 * sin(elapsed * 4.2)
        )
