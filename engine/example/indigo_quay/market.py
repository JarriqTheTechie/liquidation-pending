"""The canal landing, merchants' lane, stone bridge and customs clock square."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from itertools import pairwise
from math import cos, sin
from pathlib import Path
from random import Random
from weakref import WeakKeyDictionary

from engine.assets import AssetDirectory
from engine.collision import Bounds, CollisionWorld, Wall
from engine.geometry import Position, Scale, Transform
from engine.scene import DirectionalLight, Material, Scene, SceneObject
from engine.shadows import ShadowSettings

ASSETS = Path(__file__).resolve().parent / "assets"
ZONES = (
    (-10.0, 22.0, 8.0),
    (22.0, 64.0, 5.2),
    (64.0, 76.0, 5.2),
    (76.0, 88.0, 5.2),
    (88.0, 115.0, 8.0),
)
KINDS = ("fruit", "dye", "fish", "tea")


def ground(x: float, z: float) -> float:
    """The quay and bridge share a grade, including at their stone expansion joints."""
    return 0.0


def build_world() -> CollisionWorld:
    walls: list[Wall] = []

    def add(
        x: float, y: float, z: float, w: float, h: float, d: float, surface: str
    ) -> None:
        walls.append(
            Wall(
                center=Position(x=x, y=y, z=z),
                bounds=Bounds(width=w, height=h, depth=d),
                surface=surface,
            )
        )

    for start, end, width in ZONES:
        middle = (start + end) / 2
        add(0, -0.6, middle, 2 * width + 1, 1.2, end - start, "stone")
        for side in (-1, 1):
            add(side * (width + 0.18), 1.4, middle, 0.36, 2.8, end - start, "railing")
    for (_, z, w), (_, _, other) in pairwise(ZONES):
        if w != other:
            for side in (-1, 1):
                add(side * (w + other) / 2, 1.4, z, abs(w - other), 2.8, 0.2, "wood")
    for z in (-10.0, 115.0):
        add(0, 1.4, z, 16.4, 2.8, 0.35, "stone")
    return CollisionWorld(walls)


def light(cinematic: bool = False) -> DirectionalLight:
    return DirectionalLight(
        direction=Position(x=-0.65, y=1.03, z=-0.58),
        ambient=0.77,
        shadows=ShadowSettings(
            resolution=2048 if cinematic else 1024,
            center=Position(y=2.4, z=40),
            width=50,
            height=48,
            depth=100,
        ),
    )


@dataclass(frozen=True, slots=True)
class Placement:
    name: str
    x: float
    y: float
    z: float
    yaw: float
    size: tuple[float, float, float]
    state: str


def layout(cinematic: bool) -> list[Placement]:
    x: float
    z: float
    yaw: float
    result: list[Placement] = []
    rng = Random(9812)

    def put(
        name: str,
        x: float,
        z: float,
        *,
        y: float = 0.0,
        yaw: float = 0.0,
        size: float | tuple[float, float, float] = 1.0,
        state: str = "",
    ) -> None:
        result.append(
            Placement(
                name,
                x,
                y,
                z,
                yaw,
                (size, size, size) if isinstance(size, (int, float)) else size,
                state,
            )
        )

    put("sky", 0, 52, y=2)
    for start, end, width in ZONES:
        if start == 64:
            put("bridge", 0, 70)
            continue
        n = round((end - start) / 7)
        for j in range(n):
            depth = (end - start) / n
            put(
                "paving",
                1.55 if start == -10 else 0.0,
                start + (j + 0.5) * depth,
                size=((width + (1.75 if start == -10 else 3.3)) / 8, 1, depth / 8),
            )
    for x, z, sx, sz in (
        (-27, 4, 1.5, 1.65),
        (0, -28, 2.6, 1.1),
        (0, 70, 4.5, 0.56),
        (26, 110, 1.8, 2.05),
        (-26, 112, 1.7, 1.55),
    ):
        put("canal", x, z, y=-1.7, size=(sx, 1, sz))
    # The left quay opens onto the river near spawn, before the tightly built shopping street.
    for z in (-6.0, 2.0, 10.0, 18.0):
        put("quay", -8.15, z, yaw=90)
    for x in (-5.6, 2.4):
        put("quay", x, -9.9, yaw=0)
    for z in (62.65, 77.15):
        for x in (-17.0, -9.1, 9.1, 17.0):
            put("quay", x, z, yaw=180 if z < 70 else 0)
    for x, z, yaw, sc in (
        (-11.0, 2.9, -8, 0.94),
        (-14.0, -3.9, 13, 0.78),
        (13.6, 70, 77, 0.89),
        (-17.8, 68.6, -74, 1.16),
    ):
        put("ferry", x, z, y=-1.61, yaw=yaw, size=sc, state="boat")
    put("berth", -7.4, 1.6, yaw=-9)
    put("arcade", 0, 17.9)
    put("berth", -7.6, 11.3, yaw=167, size=0.79)
    put("crates", 7.90, -1.5, yaw=-46)
    put("crates", -7.7, 13.35, yaw=114, size=1.10)
    for x, z, sx, sz in (
        (-35, 0, 2.35, 4.2),
        (0, 121, 4.45, 1.71),
        (-21, 85, 2.5, 1.77),
        (22, 86, 2.4, 1.8),
        (-13, 44, 1.37, 5.05),
        (13.8, 25, 1.72, 9.5),
        (-18.75, 58.65, 1.55, 1.04),
        (18.75, 58.65, 1.58, 1.01),
    ):
        put("foundation", x, z, y=-0.099, size=(sx, 1, sz))

    # A bay's front elevation is local +Z. The canopy, display and signs share this frame.
    for side, centers, kinds in (
        (
            -1,
            (
                16.0,
                23.3,
                31.0,
                38.65,
                46.3,
                53.95,
                61.15,
                80.45,
                88.15,
                95.8,
                103.45,
                111.1,
            ),
            (3, 1, 0, 0, 2, 3, 1, 2, 1, 3, 2, 0),
        ),
        (
            1,
            (
                -7.0,
                0.65,
                8.3,
                15.95,
                23.6,
                31.25,
                38.9,
                46.55,
                54.2,
                61.4,
                80.5,
                88.15,
                95.8,
                103.45,
                111.10,
            ),
            (1, 0, 2, 3, 0, 2, 1, 3, 0, 2, 0, 3, 0, 1, 3),
        ),
    ):
        for j, (z, k) in enumerate(zip(centers, kinds, strict=True)):
            wide = z < 17 or z >= 94
            x = (10.52 if wide else 8.43) + (0.30, -0.26, 0.16, -0.09)[
                (j + int(side)) % 4
            ]
            yaw = -side * 90.0
            shop = KINDS[k]
            yn = rng.uniform(0.90, 1.15)
            put("shop_" + shop, side * x, z, yaw=yaw, size=(1.0, yn, 1.0))
            if (side, j) not in ((-1, 5), (1, 8)):
                put(
                    "awning_" + shop,
                    side * (x - 0.10),
                    z,
                    yaw=yaw,
                    size=(rng.uniform(0.85, 1.07), yn, rng.uniform(0.94, 1.30)),
                )
            damage_bay = side == -1 and z == 38.65
            if not damage_bay:
                put(
                    "wares_" + shop,
                    side * (x - 1.76),
                    z + rng.uniform(-0.29, 0.29),
                    yaw=yaw,
                    size=(rng.uniform(0.92, 1.07), rng.uniform(0.94, 1.08), 1),
                )
            if j % 3 == 1:
                put(
                    "standard_" + ("dye" if k in (1, 3) else "fruit"),
                    side * (x - 2.75),
                    z - 2.9,
                    yaw=yaw * 0.3 + rng.uniform(-11, 11),
                    size=rng.uniform(0.88, 1.08),
                )
    put("wares_fruit", -6.59, 38.65, yaw=90, state="intact")
    put("spill", -5.77, 38.0, yaw=90, state="spill")
    put("wares_fruit", -6.65, 38.4, yaw=87, size=(0.87, 0.92, 1), state="mended")
    for x, z, yaw, sc in (
        (-5.55, 28.25, 84, 0.83),
        (5.98, 35.05, -101, 0.88),
        (-5.88, 42.0, 109, 1.08),
        (5.91, 58.0, -84, 0.84),
        (7.70, 100.4, -108, 0.97),
    ):
        put("crates", x, z, yaw=yaw, size=sc)
    for z, yaw, sc in (
        (22.1, -7, 1.01),
        (42.1, 174, 1.00),
        (53.5, 12, 0.85),
        (87.4, 179, 0.99),
    ):
        put("suncloth", 0, z, yaw=yaw, size=(sc, 1, 0.88 if z < 30 else 1.06))
    for z in (21.3, 31.6, 48.9, 60.9, 80.4, 94.7):
        put(
            "festoon",
            0,
            z,
            yaw=rng.uniform(-8, 8),
            y=rng.uniform(-0.1, 0.6),
            size=(1.27 if z > 92 else 1.09, 1, 1),
        )
    for x, z, sc, yaw in (
        (-7.94, -1.6, 1.08, 36),
        (-8.55, 14.6, 0.95, 196),
        (10.4, 10.9, 0.73, 92),
        (-12.45, 61.3, 1.08, 242),
        (14.5, 79.3, 0.89, 39),
        (-9.9, 91.2, 0.94, -12),
        (9.85, 110.6, 1.05, 198),
    ):
        put("willow", x, z, size=sc, yaw=yaw)
    for x, z, yaw in (
        (-8, 29, 90),
        (8, 38, -90),
        (-8, 55, 90),
        (10, 96, -90),
        (-10, 108, 90),
    ):
        put("wisteria", x, z, y=4.35, yaw=yaw)
    put("customs", 0, 118.2, yaw=180, size=1.16)
    for x, z, yaw, k, sc in (
        (-30, 1, 90, 1, 1.16),
        (-31, 9, 77, 3, 1.33),
        (-30, -9, 99, 0, 1.08),
        (-20, 86, 135, 3, 1.13),
        (21, 88, 220, 2, 1.21),
        (-9, 120, 180, 3, 1.2),
        (10.2, 122, 169, 1, 1.37),
    ):
        put("shop_" + KINDS[k], x, z, yaw=yaw, size=sc)
    if cinematic:
        for x, z in ((-28, 13), (22, 83), (-20, 90), (16, 120)):
            put("willow", x, z, yaw=rng.uniform(0, 360), size=1.2)
    return result


@cache
def _kit() -> AssetDirectory:
    return AssetDirectory(ASSETS)


_motion: WeakKeyDictionary[Scene, list[tuple[Placement, Transform]]] = (
    WeakKeyDictionary()
)


def populate(scene: Scene, cinematic: bool = False) -> None:
    kit = _kit()
    surfaces = kit.texture("materials/market_atlas.png")
    leaves = kit.texture("materials/market_foliage.png")
    sky = kit.texture("materials/market_sky.png")
    moving: list[tuple[Placement, Transform]] = []
    _motion[scene] = moving
    for p in sorted(layout(cinematic), key=lambda item: item.name):
        pos = Position(x=p.x, y=p.y, z=p.z)
        pivot = Transform(position=pos, rotation_y_degrees=p.yaw) if p.state else None
        if pivot:
            moving.append((p, pivot))
            pivot.visible = p.state not in ("spill", "mended")
        for draw in kit._model(f"models/market/{p.name}.glb").draws:
            scene.add(
                SceneObject(
                    mesh=draw.mesh,
                    texture=sky
                    if p.name == "sky"
                    else leaves
                    if draw.cutoff is not None
                    else surfaces,
                    material=Material(
                        lit=p.name != "sky",
                        casts_shadow=p.name not in ("paving", "sky", "canal"),
                        receives_shadow=p.name != "sky",
                        alpha_cutoff=draw.cutoff,
                        sampling="mipmap",
                    ),
                    position=Position() if pivot else pos,
                    transform=pivot,
                    rotation_y_degrees=0 if pivot else p.yaw,
                    scale=Scale(x=p.size[0], y=p.size[1], z=p.size[2]),
                )
            )


def animate(scene: Scene, elapsed: float, damage: int = 0) -> None:
    for p, root in _motion.get(scene, []):
        if p.state == "boat":
            root.position = Position(
                x=p.x, y=p.y + 0.037 * sin(elapsed * 1.12 + p.z), z=p.z
            )
            root.roll_degrees = 1.05 * sin(elapsed * 0.73 + p.x)
            root.pitch_degrees = 0.65 * cos(elapsed * 0.83 + p.z)
        else:
            root.visible = (
                p.state == "intact"
                and damage == 0
                or p.state == "spill"
                and damage >= 1
                or p.state == "mended"
                and damage >= 2
            )
