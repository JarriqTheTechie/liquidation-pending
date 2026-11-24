"""The streets, lots, traffic lanes and sidewalks of South Quay, in metres."""

from dataclasses import dataclass

from .district_lots import AVENUES as AVENUES, LOT_OFFSETS, SIGNAL_CORNERS, building_at
from .engine_bridge import EngineScene, Transform, Vec3
from .generate_assets import road_curb_distance


SPAWN = Vec3(-3.45, 0, -19.55)
ROADS = tuple((Vec3(i, 0, -48), Vec3(i, 0, 48)) for i in AVENUES) + tuple(
    (Vec3(-48, 0, i), Vec3(48, 0, i)) for i in AVENUES)


def _block_loop(x: int, z: int, width: int, depth: int, inset: float,
                first: int = 0) -> tuple[Vec3, ...]:
    corners = (Vec3(x + inset, 0, z + inset), Vec3(x + inset, 0, z + depth - inset),
               Vec3(x + width - inset, 0, z + depth - inset), Vec3(x + width - inset, 0, z + inset))
    return corners[first:] + corners[:first]


TRAFFIC_ROUTES = (
    _block_loop(0, -48, 24, 24, 1.45, 0),
    _block_loop(-24, -24, 24, 24, 1.45, 1),
    _block_loop(-48, -48, 24, 48, 1.45, 2),
    _block_loop(0, 0, 48, 24, 1.45, 0),
    _block_loop(-48, 24, 48, 24, 1.45, 1),
    _block_loop(24, -48, 24, 48, 1.45, 2),
    _block_loop(-48, 0, 24, 24, 1.45, 0),
    _block_loop(0, 24, 48, 24, 1.45, 3),
)
WALK_ROUTES = tuple(_block_loop(x, z, 24, 24, 3.55, (ix + iz) % 4)
                    for ix, x in enumerate(AVENUES[:-1]) for iz, z in enumerate(AVENUES[:-1]))


@dataclass(frozen=True)
class Placement:
    model: str
    x: float
    z: float
    yaw: float = 0
    scale: Vec3 = Vec3(1, 1, 1)
    size: Vec3 | None = None
    elevation: float = 0

    def solid(self) -> tuple[Vec3, Vec3] | None:
        if self.size is None:
            return None
        w, h, d = self.size.x * self.scale.x, self.size.y * self.scale.y, self.size.z * self.scale.z
        if int(self.yaw) % 180 == 90:
            w, d = d, w
        return Vec3(self.x, self.elevation + h / 2, self.z), Vec3(w, h, d)


def _tiles() -> list[Placement]:
    tiles = []
    for x in range(-48, 49, 8):
        for z in range(-48, 49, 8):
            if x in AVENUES and z in AVENUES:
                if abs(x) == abs(z) == 48:
                    yaw = {(-48, -48): 0, (-48, 48): 90, (48, 48): 180, (48, -48): 270}[x, z]
                    tiles.append(Placement("road_corner", x, z, yaw))
                elif abs(x) == 48 or abs(z) == 48:
                    yaw = 0 if z == -48 else 180 if z == 48 else 90 if x == -48 else 270
                    tiles.append(Placement("road_tee", x, z, yaw))
                else:
                    tiles.append(Placement("road_intersection", x, z))
            elif x in AVENUES or z in AVENUES:
                tiles.append(Placement("road_straight", x, z, 0 if x in AVENUES else 90))
    return tiles


def _lots() -> list[Placement]:
    lots: list[Placement] = []
    for a, x in enumerate(AVENUES[:-1]):
        for b, z in enumerate(AVENUES[:-1]):
            for i, (dx, dz) in enumerate(LOT_OFFSETS):
                building = building_at(a, b, i)
                if building is None:
                    # Give the planted lots a narrow trunk collider so the space
                    # under the canopy and the pavement around the bed stay usable.
                    px, pz = x + dx, z + dz
                    turn = (a + b + i) % 4
                    ax, az = ((1, 0), (0, -1), (-1, 0), (0, 1))[turn]
                    yaw = 90 * turn
                    lots.extend((
                        Placement("planting_bed", px, pz, yaw),
                        Placement("street_tree", px - .65 * ax, pz - .65 * az, yaw, size=Vec3(.46, 2.2, .46)),
                        Placement("park_shrub", px + 1.45 * ax, pz + 1.45 * az, yaw),
                    ))
                    continue
                size = Vec3(building.width, building.height, building.depth)
                lots.append(Placement(building.name, x + dx, z + dz, 180 if dz == 8 else 0,
                                      Vec3(1, building.height_scale, 1), size))
            # Set the poles inside the block edge, clear of the walking route.
            lots.append(Placement("streetlamp", x + 4.25, z + 7, 90, size=Vec3(.22, 4.2, .22)))
            lots.append(Placement("hydrant", x + 17, z + 4.24, size=Vec3(.42, .7, .42)))
            if (a + b) % 3 == 0:
                lots.append(Placement("dumpster", x + 12, z + 8, 90, size=Vec3(2.02, 1.4, .85)))
    return lots


GANTRY_Z = (-33, -7, 26)
PLACEMENTS = _tiles() + _lots() + [
    Placement("cargo_container", 62, z, yaw=90, elevation=3.78) for z in GANTRY_Z
] + [
    Placement("waterfront_palm", x, z, yaw, Vec3(scale, scale, scale), Vec3(.48, 3.3, .48))
    for x, z, yaw, scale in (
        (4.52, -4.58, 32, .97), (-4.48, -10.7, 98, 1.06), (4.68, 11.9, 204, .92),
        (-4.7, 35.7, 71, 1.02), (43.52, -35.9, 241, 1.05), (43.52, -12., 17, .96),
        (43.52, 12., 157, 1.07), (43.52, 36., 281, .94),
    )
]
_ROAD_TILES = {(p.x, p.z): p for p in PLACEMENTS if p.model.startswith("road_")}


def street_height(x: float, z: float) -> float:
    """Height of the visible road surface at an actor's feet."""
    tile = _ROAD_TILES.get((8 * round(x / 8), 8 * round(z / 8)))
    if tile is None:
        return 0.
    dx, dz = x - tile.x, z - tile.z
    lx, lz = ((dx, dz), (-dz, dx), (-dx, -dz), (dz, -dx))[int(tile.yaw // 90) % 4]
    curb = road_curb_distance(tile.model.removeprefix("road_"), lx, lz)
    return 0. if curb < 0 else .055 + .045 * min(1., curb / .055)

# Low concrete seawalls surround the district. Their visual counterparts are
# baked into district.glb. They keep both vehicles and pedestrians on the quay.
SEAWALLS = ((Vec3(0, .52, -52), Vec3(104.4, 1.04, .46)),
            (Vec3(0, .52, 52), Vec3(104.4, 1.04, .46)),
            (Vec3(-52, .52, 0), Vec3(.46, 1.04, 104.4)),
            (Vec3(52, .52, 0), Vec3(.46, 1.04, 104.4)))
SIGNPOSTS = tuple((Vec3(x, 2.65, -19.8), Vec3(.20, 5.3, .22)) for x in (-4.55, 4.55))
SIGNAL_MASTS = tuple((Vec3(x, 2.55, z), Vec3(.18, 5.1, .18)) for x, z in SIGNAL_CORNERS)
SOLIDS = tuple(s for p in PLACEMENTS if (s := p.solid()) is not None) + SEAWALLS + SIGNPOSTS + SIGNAL_MASTS


def place_city(scene: EngineScene) -> None:
    scene.model("district.glb")
    for p in PLACEMENTS:
        scene.model(p.model + ".glb", Transform(position=Vec3(p.x, p.elevation, p.z), yaw=p.yaw, scale=p.scale))
