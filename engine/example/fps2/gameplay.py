"""Combat and movement for the Velvet Voltage club encounter."""

from dataclasses import dataclass, replace
from math import ceil, hypot
from typing import Literal

from engine.collision import Bounds, CollisionWorld
from engine.geometry import Position, Transform
from engine.raycast import Ray

from . import level


PLAYER_BODY = Bounds(width=0.62, height=1.76, depth=0.62)
ENEMY_BODY = Bounds(width=0.85, height=2.05, depth=0.85)
PLAYER_SPEED = 4.6
ENEMY_HEALTH = 60
ALERT_RANGE = 13.5
PULSE_SPEED = 7.5
CHARGE_SECONDS = 0.85
SHOT_INTERVAL = 0.24


@dataclass(slots=True)
class Enemy:
    position: Position
    home: Position
    patrol_x: bool
    patrol_sign: int
    cooldown: float
    health: int = ENEMY_HEALTH
    charge_time: float = 0.0
    hurt_time: float = 0.0
    pulse: Position | None = None
    # Locked when the charge starts so players can dodge the incoming pulse.
    aim: Position = Position(z=1)
    pulse_travel_left: float = 0.0


class Game:
    def __init__(self) -> None:
        self.world = CollisionWorld(level.WALLS)
        self.reset()

    def reset(self) -> None:
        self.position = level.SPAWN
        self.yaw_degrees = level.SPAWN_YAW
        self.health = 100
        self.state: Literal["playing", "won", "lost"] = "playing"
        self.hurt_time = 0.0
        self.hit_time = 0.0
        self.recoil_time = 0.0
        self._shot_wait = 0.0
        self.enemies = [Enemy(p, p, i % 3 != 2, 1 if i % 2 else -1, 1.2 + i * 0.17)
                        for i, p in enumerate(level.ENEMY_SPAWNS)]

    @property
    def remaining(self) -> int:
        return sum(enemy.health > 0 for enemy in self.enemies)

    def update(self, seconds: float, *, sideways: float = 0, forward: float = 0,
               turn: float = 0, fire: bool = False) -> None:
        if self.state != "playing":
            return
        self.yaw_degrees = (self.yaw_degrees + turn) % 360
        seconds = max(0.0, min(seconds, 0.10))
        steps = max(1, ceil(seconds / 0.04))
        dt = seconds / steps
        cosine, sine = Transform(rotation_y_degrees=self.yaw_degrees).yaw_axes()
        travel = PLAYER_SPEED * dt / max(1.0, hypot(sideways, forward))
        dx = (sideways * cosine + forward * sine) * travel
        dz = (forward * cosine - sideways * sine) * travel
        for _ in range(steps):
            self.hurt_time = max(0.0, self.hurt_time - dt)
            self.hit_time = max(0.0, self.hit_time - dt)
            self.recoil_time = max(0.0, self.recoil_time - dt)
            self._shot_wait = max(0.0, self._shot_wait - dt)
            # Slide along the unblocked axis when approaching fixtures diagonally.
            if dx:
                self._try_walk(replace(self.position, x=self.position.x + dx))
            if dz:
                self._try_walk(replace(self.position, z=self.position.z + dz))
            if fire and self._shot_wait <= 0:
                self._shoot(Position(x=sine, z=cosine))
            for enemy in self.enemies:
                if enemy.health:
                    self._update_enemy(enemy, dt)
                if self.health == 0:
                    self.state = "lost"
                    return
            if self.remaining == 0 and hypot(self.position.x - level.EXIT.x, self.position.z - level.EXIT.z) < 1.5:
                self.state = "won"
                return

    def _try_walk(self, eye: Position) -> None:
        body = replace(eye, y=PLAYER_BODY.height / 2)
        if self.world.would_collide(PLAYER_BODY, at=body):
            return
        if any(enemy.health and self._touches_player(enemy.position, eye) for enemy in self.enemies):
            return
        self.position = eye

    @staticmethod
    def _touches_player(enemy: Position, eye: Position) -> bool:
        return (abs(enemy.x - eye.x) < (PLAYER_BODY.width + ENEMY_BODY.width) / 2
                and abs(enemy.z - eye.z) < (PLAYER_BODY.depth + ENEMY_BODY.depth) / 2)

    def _shoot(self, direction: Position) -> None:
        self._shot_wait = SHOT_INTERVAL
        self.recoil_time = 0.14
        ray = Ray(origin=self.position, direction=direction)
        shot_range = 55.0
        wall = self.world.raycast(ray, max_distance=shot_range)
        nearest = wall.distance if wall is not None else shot_range
        target = None
        for enemy in self.enemies:
            if enemy.health:
                center = replace(enemy.position, y=enemy.position.y + ENEMY_BODY.height / 2)
                distance = ray.box_distance(ENEMY_BODY, at=center)
                if distance is not None and distance < nearest:
                    target, nearest = enemy, distance
        if target is not None:
            self.hit_time = 0.16
            target.hurt_time = 0.19
            target.health = max(0, target.health - 30)
            if target.health == 0:
                target.charge_time = 0.0
                target.pulse = None

    def _patrol(self, enemy: Enemy, dt: float) -> None:
        distance = enemy.patrol_sign * 0.78 * dt
        p = enemy.position
        dest = replace(p, x=p.x + distance) if enemy.patrol_x else replace(p, z=p.z + distance)
        center = replace(dest, y=dest.y + ENEMY_BODY.height / 2)
        if (hypot(dest.x - enemy.home.x, dest.z - enemy.home.z) > 1.6
                or self._touches_player(dest, self.position)
                or self.world.would_collide(ENEMY_BODY, at=center)):
            enemy.patrol_sign *= -1
        else:
            enemy.position = dest

    def _update_enemy(self, enemy: Enemy, dt: float) -> None:
        enemy.hurt_time = max(0.0, enemy.hurt_time - dt)
        if enemy.pulse is not None:
            self._advance_pulse(enemy, enemy.pulse, dt)
        if enemy.charge_time > 0:
            enemy.charge_time = max(0.0, enemy.charge_time - dt)
            if enemy.charge_time == 0:
                enemy.pulse = replace(enemy.position, y=self.position.y)
                ray = Ray(origin=enemy.pulse, direction=enemy.aim)
                pulse_range = ALERT_RANGE + 4
                wall = self.world.raycast(ray, max_distance=pulse_range)
                enemy.pulse_travel_left = wall.distance if wall is not None else pulse_range
                enemy.cooldown = 1.65
            return

        self._patrol(enemy, dt)
        enemy.cooldown = max(0.0, enemy.cooldown - dt)
        if enemy.cooldown > 0 or enemy.pulse is not None:
            return
        origin = replace(enemy.position, y=self.position.y)
        dx, dz = self.position.x - origin.x, self.position.z - origin.z
        distance = hypot(dx, dz)
        if 0 < distance <= ALERT_RANGE:
            ray = Ray(origin=origin, direction=Position(x=dx, z=dz))
            if self.world.raycast(ray, max_distance=distance) is None:
                enemy.aim = ray.direction
                enemy.charge_time = CHARGE_SECONDS
                return
        enemy.cooldown = 0.20

    def _advance_pulse(self, enemy: Enemy, origin: Position, dt: float) -> None:
        travel = min(PULSE_SPEED * dt, enemy.pulse_travel_left)
        ray = Ray(origin=origin, direction=enemy.aim)
        player_center = replace(self.position, y=PLAYER_BODY.height / 2)
        impact = ray.box_distance(PLAYER_BODY, at=player_center)
        if impact is not None and impact <= travel and impact < enemy.pulse_travel_left:
            self.health = max(0, self.health - 12)
            self.hurt_time = 0.38
            enemy.pulse = None
        elif travel >= enemy.pulse_travel_left:
            enemy.pulse = None
        else:
            enemy.pulse = replace(origin, x=origin.x + enemy.aim.x * travel, z=origin.z + enemy.aim.z * travel)
            enemy.pulse_travel_left -= travel
