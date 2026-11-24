"""The floor, wall panels and fixtures of Bay 01, in engine world coordinates."""

from engine.assets import AssetDirectory
from engine.geometry import Color, MeshData, Position, Transform
from engine.mesh_builder import MeshBuilder
from engine.scene import SceneObject

from .gameplay import RAIL_DEPTH, RAIL_Z, ROOM_HALF_LENGTH, ROOM_HALF_WIDTH


CEILING = 4.2
type Corner = tuple[float, float, float]


def _fixtures() -> MeshBuilder:
    """Build one static mesh for the rail, roof structure and light fittings."""
    fixtures = MeshBuilder()
    steel = Color(0.22, 0.29, 0.30)
    housing = Color(0.32, 0.39, 0.40)
    amber = Color(0.95, 0.61, 0.29)

    def box(center: Corner, size: Corner, color: Color) -> None:
        x, y, z = center
        width, height, depth = size
        part = MeshData.box(width=width, height=height, depth=depth)
        fixtures.add_mesh(part, transform=Transform(position=Position(x=x, y=y, z=z)), tint=color)

    width = 2 * ROOM_HALF_WIDTH
    for z in (-5.6, -1.8, 2.0, 5.8):
        box((0, CEILING - 0.09, z), (width, 0.18, 0.18), steel)
        for x in (-3.25, 3.25):
            box((x, CEILING - 0.21, z), (2.55, 0.10, 0.30), housing)
            # The tube itself is luminous across its entire underside.
            lamp_y = CEILING - 0.263
            fixtures.add_quad((x - 1.19, lamp_y, z - 0.11), (x + 1.19, lamp_y, z - 0.11),
                              (x + 1.19, lamp_y, z + 0.11), (x - 1.19, lamp_y, z + 0.11))
    for x in (-ROOM_HALF_WIDTH + 0.05, ROOM_HALF_WIDTH - 0.05):
        for z in (-5.6, -1.8, 2.0, 5.8):
            box((x, CEILING / 2, z), (0.10, CEILING, 0.17), housing)
        box((x, 0.20, 0), (0.10, 0.10, 2 * ROOM_HALF_LENGTH), steel)

    # The upper edge marks the same boundary used by player collision.
    box((0, 0.785, RAIL_Z), (width, 0.13, RAIL_DEPTH), steel)
    box((0, 0.853, RAIL_Z), (width, 0.006, RAIL_DEPTH), amber)
    box((0, 0.38, RAIL_Z), (width, 0.045, RAIL_DEPTH / 2), housing)
    for x in (-5.9, -3, 0, 3, 5.9):
        box((x, 0.37, RAIL_Z), (0.12, 0.74, RAIL_DEPTH), housing)
    return fixtures


def build_room(assets: AssetDirectory) -> list[SceneObject]:
    """Build the enclosed bay, with each surface group sharing a draw call."""
    w, d, h = ROOM_HALF_WIDTH, ROOM_HALF_LENGTH, CEILING
    floor = MeshBuilder()
    floor.add_quad((w, 0, -d), (-w, 0, -d), (-w, 0, d), (w, 0, d))

    walls = MeshBuilder()
    # Each row in the PNG holds a full wall viewed from the inside of the bay.
    for left, right, row in (((w, -d), (-w, -d), 0), ((-w, -d), (-w, d), 1),
                             ((w, d), (w, -d), 1), ((-w, d), (w, d), 2)):
        lx, lz = left
        rx, rz = right
        walls.add_quad((lx, h, lz), (rx, h, rz), (rx, 0, rz), (lx, 0, lz),
                       uv_bounds=(0, (row * 512 + 0.5) / 1536, 1, ((row + 1) * 512 - 0.5) / 1536))

    ceiling = MeshBuilder()
    tile_width, tile_depth = 2 * w / 3, 2 * d / 4
    for column in range(3):
        x = -w + column * tile_width
        for row in range(4):
            z = -d + row * tile_depth
            ceiling.add_quad((x, h, z), (x + tile_width, h, z),
                             (x + tile_width, h, z + tile_depth), (x, h, z + tile_depth))

    surfaces = ((walls, "bay-walls.png"), (floor, "bay-floor.png"), (ceiling, "bay-ceiling.png"))
    objects = [SceneObject(position=Position(), mesh=mesh, texture=assets.texture(filename))
               for builder, filename in surfaces for mesh in builder.build()]
    objects.extend(SceneObject(position=Position(), mesh=mesh) for mesh in _fixtures().build())
    return objects
