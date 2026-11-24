"""Movement and scoring for the single-room target range."""

from math import hypot

from engine.geometry import Position, Transform


ROOM_HALF_WIDTH = 6.0
ROOM_HALF_LENGTH = 7.0
RAIL_Z = -2.6
RAIL_DEPTH = 0.12
PLAYER_RADIUS = 0.30
WALK_SPEED = 3.0

# The target GLB's origin is on the floor beneath its circular face.
TARGET_Z = -4.5
FACE_HEIGHT = 1.3
FACE_FRONT = 0.09
FACE_RADIUS = 0.60
LANES = (0.0, -4.0, 2.0, -2.0, 4.0, 0.0, 4.0, -4.0)
SPAWN = Position(y=FACE_HEIGHT, z=4.6)


class RangeGame:
    goal = len(LANES)

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.position = SPAWN
        self.yaw_degrees = 180.0
        self.hits = 0
        self.shots = 0

    @property
    def complete(self) -> bool:
        return self.hits == self.goal

    @property
    def target_position(self) -> Position:
        """Floor origin for the current target, or the last one after completion."""
        return Position(x=LANES[min(self.hits, self.goal - 1)], z=TARGET_Z)

    @property
    def accuracy(self) -> int:
        return round(100 * self.hits / self.shots) if self.shots else 0

    def look(self, yaw_delta_degrees: float) -> None:
        self.yaw_degrees = (self.yaw_degrees + yaw_delta_degrees) % 360

    def walk(self, seconds: float, *, sideways: float, forward: float) -> None:
        # Preserve analog input below full deflection, cap diagonal speed, and
        # limit the first step after restoring a minimized window.
        distance = WALK_SPEED * min(seconds, 0.1) / max(1.0, hypot(sideways, forward))
        cosine, sine = Transform(rotation_y_degrees=self.yaw_degrees).yaw_axes()
        x = self.position.x + distance * (cosine * sideways + sine * forward)
        z = self.position.z + distance * (cosine * forward - sine * sideways)
        side_limit = ROOM_HALF_WIDTH - PLAYER_RADIUS
        front_limit = RAIL_Z + RAIL_DEPTH / 2 + PLAYER_RADIUS
        self.position = Position(x=max(-side_limit, min(side_limit, x)), y=self.position.y,
                                 z=max(front_limit, min(ROOM_HALF_LENGTH - PLAYER_RADIUS, z)))

    def fire(self) -> bool:
        """Shoot along the camera centerline and advance on a target-face hit."""
        if self.complete:
            return False
        self.shots += 1
        target = self.target_position
        dir_z, dir_x = Transform(rotation_y_degrees=self.yaw_degrees).yaw_axes()
        # The rail always keeps the player on the positive-Z side of the face.
        if dir_z >= 0:
            return False
        distance = (target.z + FACE_FRONT - self.position.z) / dir_z
        impact_x = self.position.x + distance * dir_x
        if hypot(impact_x - target.x, self.position.y - FACE_HEIGHT) > FACE_RADIUS:
            return False
        self.hits += 1
        return True
