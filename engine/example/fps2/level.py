"""Velvet Voltage nightclub. X/Z are floor coordinates in meters."""

from math import cos, pi, sin
from typing import NamedTuple

from engine.assets import AssetDirectory
from engine.collision import Bounds, Wall
from engine.geometry import Color, MeshData, Position, Transform
from engine.mesh_builder import MeshBuilder
from engine.scene import SceneObject


HEIGHT = 5.0
SPAWN = Position(y=1.5, z=-13.4)
SPAWN_YAW = 0.0
EXIT = Position(z=14.8)
ENEMY_SPAWNS = tuple(Position(x=x, z=z) for x, z in (
    (-4, -8), (1.3, 0.5), (-8, 4), (10, -2), (10, 5.8), (-5, 11.9),
))

# Slots in the four-column, two-row finish atlas.
PANEL, MARBLE, DANCE, CARPET, METAL, SPEAKER, CEILING, VELVET = range(8)
GOLD = Color(0.83, 0.61, 0.39)
PLUM = Color(0.24, 0.12, 0.32)
EBONY = Color(0.13, 0.10, 0.18)
PINK = Color(1.0, 0.42, 0.79)
ICE = Color(0.49, 0.91, 0.96)
CREAM = Color(1.0, 0.87, 0.69)
GREEN = Color(0.57, 1.0, 0.73)


class Solid(NamedTuple):
    x: float
    z: float
    width: float
    depth: float
    height: float = HEIGHT
    finish: int = PANEL

    def wall(self) -> Wall:
        return Wall(center=Position(x=self.x, y=self.height / 2, z=self.z),
                    bounds=Bounds(width=self.width, height=self.height, depth=self.depth))


# Door openings are real gaps in these partitions. The VIP passage connects
# the lobby, dance floor and backstage at three independent doorways.
SHELL = (
    Solid(0, -16, 28.3, .30), Solid(0, 16, 28.3, .30, HEIGHT, METAL),
    Solid(-14, 0, .30, 32), Solid(14, 0, .30, 32),
    Solid(-8.8, -5, 10.4, .4), Solid(4.8, -5, 2.4, .4),
    Solid(6, -13.5, .4, 5), Solid(6, -3, .4, 8), Solid(6, 6, .4, 4),
    Solid(-12, 8, 4, .42), Solid(1.5, 8, 15, .42), Solid(12.75, 8, 2.5, .42),
)
# The left stage entrance spans x=-10..-6 and the VIP exit spans x=9..11.5.
FURNITURE = (
    Solid(-9.8, -9.7, 4.4, 1.45, 1.18),                   # coat check
    Solid(-9.3, -1.8, 2.7, 1.35, 1.72, VELVET),          # high-backed booth
    Solid(3.5, 2.4, 1.4, 2.9, 1.67, VELVET),
    Solid(-.2, 6.8, 5.2, 1.15, 1.22),                    # DJ booth
    Solid(-4.1, 7.0, 1.38, 1.12, 2.65, SPEAKER),
    Solid(3.7, 7.0, 1.38, 1.12, 2.65, SPEAKER),
    Solid(12.65, -2.1, 1.55, 6.0, 1.2),                  # VIP bar
    Solid(8.45, 1.4, 1.3, 2.15, 1.64, VELVET),
    Solid(-9, 12.1, 2.4, 1.6, 1.95, METAL),              # flight cases
    Solid(5.4, 11.2, 2.5, 1.8, 1.72, METAL),
)
WALLS = tuple(solid.wall() for solid in (*SHELL, *FURNITURE))

type Point = tuple[float, float, float]
type Region = tuple[float, float, float, float]


def _finish(slot: int) -> Region:
    # Inset half a texel to avoid bleeding when two materials share an edge.
    x, y = slot % 4, slot // 4
    return ((x * 384 + .5) / 1536, (y * 384 + .5) / 768,
            ((x + 1) * 384 - .5) / 1536, ((y + 1) * 384 - .5) / 768)


def _box(mesh: MeshBuilder, center: Point, size: Point, tint: Color) -> None:
    x, y, z = center
    width, height, depth = size
    box = MeshData.box(width=width, height=height, depth=depth)
    mesh.add_mesh(box, transform=Transform(position=Position(x=x, y=y, z=z)), tint=tint)


def _room_surfaces(mesh: MeshBuilder) -> None:
    for x in range(-14, 14, 2):
        for z in range(-16, 16, 2):
            slot = MARBLE
            if z >= 8:
                slot = CEILING
            elif x >= 6:
                slot = CARPET
            elif -6 <= x < 4 and -4 <= z < 6:
                slot = DANCE
            mesh.add_quad((x, 0, z+2), (x+2, 0, z+2), (x+2, 0, z), (x, 0, z), uv_bounds=_finish(slot))
            mesh.add_quad((x, HEIGHT, z), (x+2, HEIGHT, z), (x+2, HEIGHT, z+2),
                          (x, HEIGHT, z+2), uv_bounds=_finish(CEILING))

    for solid in (*SHELL, *FURNITURE):
        left, right = solid.x - solid.width / 2, solid.x + solid.width / 2
        front, back = solid.z - solid.depth / 2, solid.z + solid.depth / 2
        top = solid.height
        rect = _finish(solid.finish)
        for x0, z0, x1, z1, length in ((left, front, right, front, solid.width),
                                       (right, back, left, back, solid.width),
                                       (right, front, right, back, solid.depth),
                                       (left, back, left, front, solid.depth)):
            count = max(1, round(length / 3))
            for i in range(count):
                ax, az = x0+(x1-x0)*i/count, z0+(z1-z0)*i/count
                bx, bz = x0+(x1-x0)*(i+1)/count, z0+(z1-z0)*(i+1)/count
                mesh.add_quad((ax, top, az), (bx, top, bz), (bx, 0, bz), (ax, 0, az), uv_bounds=rect)
        if top < HEIGHT:
            mesh.add_quad((left, top, back), (right, top, back), (right, top, front),
                          (left, top, front), uv_bounds=_finish(MARBLE if solid.finish == PANEL else solid.finish))


def _marquee(mesh: MeshBuilder, index: int, center: Point, width: float, height: float, *,
             along_x: bool = True, reverse: bool = False) -> None:
    x, y, z = center
    half = width / 2 * (-1 if reverse else 1)
    dx, dz = (half, 0.0) if along_x else (0.0, half)
    top, bottom = y + height / 2, y - height / 2
    mesh.add_quad((x-dx, top, z-dz), (x+dx, top, z+dz), (x+dx, bottom, z+dz),
                  (x-dx, bottom, z-dz), uv_bounds=(.0006, (index*164+.5)/984, .9994, ((index+1)*164-.5)/984))


def _chandelier(mesh: MeshBuilder, cx: float, cz: float, radius: float) -> None:
    # Faceted concentric light rings, with vertical suspension at each quadrant.
    for r, y, color in ((radius, 3.94, GOLD), (radius-.08, 3.89, PINK),
                        (radius*.65, 4.27, CREAM)):
        segments = 32
        for index in range(segments):
            a, b = 2*pi*index/segments, 2*pi*(index+1)/segments
            mesh.add_quad((cx+r*cos(a), y+.06, cz+r*sin(a)), (cx+r*cos(b), y+.06, cz+r*sin(b)),
                          (cx+r*cos(b), y-.06, cz+r*sin(b)), (cx+r*cos(a), y-.06, cz+r*sin(a)), tint=color)
    for index in range(4):
        angle = index*pi/2
        _box(mesh, (cx+radius*cos(angle), 4.5, cz+radius*sin(angle)), (.04, 1, .04), GOLD)


def _decor(mesh: MeshBuilder, signs: MeshBuilder) -> None:
    # A pair of stepped pylons and an illuminated marquee frame the dance floor.
    _box(mesh, (0, 4.46, -5), (7.24, 1.08, .41), EBONY)
    _marquee(signs, 0, (0, 4.44, -5.29), 6.85, .94)
    _marquee(signs, 5, (-9.8, 2.65, -5.27), 4.1, .79)
    for side in (-1, 1):
        for i, color in enumerate((GOLD, PINK, CREAM)):
            _box(mesh, (side*(3.65+.14*i), 2.25, -5.22-.035*i), (.07, 4.5-i*.34, .095), color)
        for z in (-14.7, -10.6, -6.8):
            # Recessed lines provide visible highlights leading to the portal.
            _box(mesh, (side*2.7, 4.89, z), (2.3, .08, .15), PINK if z == -10.6 else CREAM)
    for x in (-3.45, 3.45):
        _box(mesh, (x, .008, -10.45), (.085, .016, 10.8), GOLD)

    for x in (-11.4, -5.4, 4.6):
        _box(mesh, (x, 4.91, 1.5), (.13, .16, 12.1), EBONY)
        _box(mesh, (x, 4.79, 1.5), (.09, .085, 11.9), PINK)
    _chandelier(mesh, -1, .8, 2.6)
    _chandelier(mesh, 10, -6, 1.45)

    # Frame the original mural and fit the mixer and the two speaker stacks.
    _box(mesh, (-.2, 2.44, 7.65), (7.13, 4.8, .18), GOLD)
    for x in (-4.96, 4.56):
        _box(mesh, (x, 2.4, 7.61), (.08, 4.24, .1), PINK)
    for x in (-1.55, .25, 1.45):
        _box(mesh, (x, 1.28, 6.76), (.67, .12, .52), EBONY)
        _box(mesh, (x, 1.35, 6.7), (.42, .025, .12), ICE)
    for s in FURNITURE:
        if s.finish != SPEAKER:
            _box(mesh, (s.x, s.height-.11, s.z), (s.width+.02, .075, s.depth+.02), GOLD)
    for j in range(15):
        x = -2.5 + j*.33
        height = .21 + .49 * abs(sin(j*1.1))
        _box(mesh, (x, .25+height/2, 6.20), (.18, height, .045), ICE if j%3 == 0 else PINK)

    for z in (-9, 2.5):
        _box(mesh, (6, 4.36, z), (.42, 1.27, 4 if z < 0 else 3), EBONY)
        _marquee(signs, 1, (5.71, 4.33, z), 3.02 if z < 0 else 2.74, .65,
                 along_x=False, reverse=True)
    _marquee(signs, 4, (6.29, 4.32, 2.5), 2.74, .65, along_x=False)
    # The east window overlooks the city from the private lounge.
    _box(mesh, (13.8, 2.72, -8.4), (.10, 3.82, 5.67), GOLD)
    for z in (-13.25, -4.6, -2.5, 1.5, 5.5):
        _box(mesh, (13.78, 2.85, z), (.10, 2.35, .21), GOLD)
        _box(mesh, (13.70, 2.85, z), (.075, 2.06, .09), PINK)
    for j in range(10):
        z = -4.72+j*.58
        h = .24+.055*(j%3)
        _box(mesh, (13.17, 1.2+h/2, z), (.13, h, .13), (ICE, PINK, GOLD)[j%3])
        _box(mesh, (13.17, 1.24+h, z), (.07, .09, .07), GOLD)

    for x, w in ((-8, 4), (10.25, 2.5)):
        _box(mesh, (x, 4.4, 8), (w, 1.2, .42), EBONY)
        _marquee(signs, 2, (x, 4.38, 7.68), w-.21, .73)
    for x in (-9.5, -3, 3, 9.5):
        _box(mesh, (x, 4.78, 12.3), (2.3, .09, .28), ICE)
    _box(mesh, (0, 1.63, 15.82), (2.7, 3.26, .12), EBONY)
    for side in (-1, 1):
        _box(mesh, (side*.62, 1.52, 15.72), (1.14, 2.97, .11), PLUM)
        _box(mesh, (side*.62, 1.28, 15.62), (.92, .13, .08), GREEN)
        _box(mesh, (side*1.38, 1.68, 15.71), (.09, 3.36, .09), GREEN)
    _marquee(signs, 3, (0, 3.69, 15.69), 3.25, .75)


def build_level(assets: AssetDirectory) -> list[SceneObject]:
    """Batch the club into five meshes grouped by texture."""
    surfaces, decor, signs, mural, window = (MeshBuilder() for _ in range(5))
    _room_surfaces(surfaces)
    _decor(decor, signs)
    mural.add_quad((-3.68, 4.76, 7.50), (3.28, 4.76, 7.50),
                   (3.28, .12, 7.50), (-3.68, .12, 7.50))
    window.add_quad((13.69, 4.56, -5.64), (13.69, 4.56, -11.16),
                    (13.69, .88, -11.16), (13.69, .88, -5.64))
    groups = ((surfaces, "club-finishes.png"), (decor, None), (signs, "club-marquees.png"),
              (mural, "mural.png"), (window, "skyline.png"))
    return [SceneObject(position=Position(), mesh=part, texture=assets.texture(texture) if texture else None)
            for builder, texture in groups for part in builder.build()]
