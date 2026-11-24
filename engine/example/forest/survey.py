"""First-person trail walking and acoustic survey rules, in metres and seconds."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import ceil, cos, floor, hypot, radians, sin
from typing import TYPE_CHECKING

from .forest_audio import STATION_SECONDS
from .layout import RECORDER_POSITIONS, SPAWN, STATIONS, Station
from .terrain import height_at

if TYPE_CHECKING:
    from .wilderness import World

PLAYER_RADIUS = 0.31
WADING_DEPTH = 0.72
REACH = 3.1
SAMPLES = ("Winter wren", "Mountain chickadee", "Hermit thrush")
type Disc = tuple[float, float, float]
type ObstacleGrid = dict[tuple[int, int], list[Disc]]


@dataclass(frozen=True, slots=True)
class Command:
    forward: float = 0
    right: float = 0
    turn: float = 0
    tilt: float = 0
    run: bool = False
    record: bool = False


class Survey:
    x: float
    z: float
    ground: float

    def __init__(
        self,
        obstacles: Iterable[tuple[float, float, float]] = (),
        *,
        world: "World | None" = None,
    ) -> None:
        self.world = world
        self._core_cells = self._grid(obstacles)
        self._stream_cells: ObstacleGrid = {}
        self.restart()

    @staticmethod
    def _grid(obstacles: Iterable[Disc]) -> ObstacleGrid:
        cells: ObstacleGrid = {}
        for x, z, radius in obstacles:
            clearance = radius + PLAYER_RADIUS
            disc = x, z, clearance
            for i in range(floor((x - clearance) / 4), floor((x + clearance) / 4) + 1):
                for j in range(
                    floor((z - clearance) / 4), floor((z + clearance) / 4) + 1
                ):
                    cells.setdefault((i, j), []).append(disc)
        return cells

    def set_obstacles(self, obstacles: Iterable[Disc]) -> None:
        self._core_cells = self._grid(obstacles)
        self._stream_cells = {}

    def set_stream_obstacles(self, obstacles: Iterable[Disc]) -> None:
        self._stream_cells = self._grid(obstacles)

    def _at(self, cell: tuple[int, int]) -> Iterable[Disc]:
        core = self._core_cells.get(cell)
        nearby = self._stream_cells.get(cell)
        if core and nearby:
            return (*core, *nearby)
        return core or nearby or ()

    def overlaps_obstacle(self, x: float, z: float) -> bool:
        return any(
            (x - cx) ** 2 + (z - cz) ** 2 < clearance**2
            for cx, cz, clearance in self._at((floor(x / 4), floor(z / 4)))
        )

    def settle_checkpoint(self) -> bool:
        """Recover a saved position if newly placed scenery intersects the walker."""
        if self.world is None or not self.overlaps_obstacle(self.x, self.z):
            return False
        for ring in range(1, 33):
            for azimuth in range(0, 360, 15):
                a = radians(azimuth)
                x, z = self.x + ring * 0.35 * cos(a), self.z + ring * 0.35 * sin(a)
                water = self.world.water_at(x, z)
                if self.overlaps_obstacle(x, z) or (
                    water and water.depth > WADING_DEPTH
                ):
                    continue
                y = self.world.height_at(x, z)
                if abs(y - self.ground) > ring * 0.35 * 0.87:
                    continue
                self.x, self.z, self.ground = x, z, y
                self.depth = water.depth if water else 0.0
                return True
        return False

    def restart(self) -> None:
        self.x, self.z = SPAWN
        self.yaw, self.pitch = -4.0, 5.0
        self.ground = (
            self.world.height_at(self.x, self.z)
            if self.world
            else height_at(self.x, self.z)
        )
        self.depth = 0.0
        self.deep_water = False
        self.logged = 0
        self.recorded_seconds = self.last_log_seconds = self.distance_walked = 0.0
        self.at_boundary = False

    def canopy_shelter(self) -> float:
        """Approximate interception by nearby large stems in the walking grid."""
        cx, cz = floor(self.x / 4), floor(self.z / 4)
        cover = 0.0
        for i in range(cx - 1, cx + 2):
            for j in range(cz - 1, cz + 2):
                for x, z, r in self._at((i, j)):
                    radius = (r - PLAYER_RADIUS) * 6.0
                    if radius > 1.8:
                        cover = max(cover, 1.0 - hypot(x - self.x, z - self.z) / radius)
        return min(0.85, cover)

    @property
    def target(self) -> Station | None:
        return STATIONS[self.logged] if self.logged < len(STATIONS) else None

    @property
    def target_distance(self) -> float:
        if self.target is None:
            return 0.0
        x, z = RECORDER_POSITIONS[self.logged]
        return hypot(self.x - x, self.z - z)

    def _try_step(self, dx: float, dz: float) -> bool:
        x, z = self.x + dx, self.z + dz
        if self.world is None and (abs(x) > 61 or z < -59 or z > 61):
            self.at_boundary = True
            return False
        if self.overlaps_obstacle(x, z):
            return False
        water = self.world.water_at(x, z) if self.world else None
        depth = water.depth if water else 0.0
        if depth > WADING_DEPTH and depth >= self.depth:
            self.deep_water = True
            return False
        height = self.world.height_at(x, z) if self.world else height_at(x, z)
        distance = hypot(dx, dz)
        if abs(height - self.ground) > 0.87 * distance + 1e-5:
            return False
        self.x, self.z, self.ground = x, z, height
        self.depth = depth
        self.distance_walked += distance
        return True

    def update(self, dt: float, command: Command) -> bool:
        """Return true exactly once for each completed recording."""
        dt = min(0.12, max(0.0, dt))
        self.last_log_seconds = max(0.0, self.last_log_seconds - dt)
        self.yaw = (self.yaw + command.turn) % 360
        self.pitch = max(-78.0, min(78.0, self.pitch + command.tilt))
        length = hypot(command.forward, command.right)
        self.at_boundary = False
        self.deep_water = False
        if length:
            angle = radians(self.yaw)
            stride = (5.4 if command.run else 3.25) * dt / max(1.0, length)
            stride /= 1.0 + 1.65 * self.depth
            steps = max(1, ceil(length * stride / 0.16))
            dx = (
                (command.forward * sin(angle) + command.right * cos(angle))
                * stride
                / steps
            )
            dz = (
                (command.forward * cos(angle) - command.right * sin(angle))
                * stride
                / steps
            )
            for _ in range(steps):
                if not self._try_step(dx, dz):
                    if dx:
                        self._try_step(dx, 0)
                    if dz:
                        self._try_step(0, dz)

        if self.target and self.target_distance <= REACH and command.record:
            self.recorded_seconds += dt
            if self.recorded_seconds >= STATION_SECONDS[self.logged] - 1e-8:
                self.logged += 1
                self.recorded_seconds = 0.0
                self.last_log_seconds = 4.0
                return True
        else:
            self.recorded_seconds = 0.0
        return False
