"""Planar vehicle forces and wheel motion, in meters, kilograms and seconds."""

from dataclasses import dataclass, field
from math import atan2, cos, degrees, exp, hypot, radians, sin, tan

from .engine_bridge import EnginePhysics, Vec3
from .health import Damageable


def heading(yaw: float) -> Vec3:
    angle = radians(yaw)
    return Vec3(sin(angle), 0, cos(angle))


def bearing(start: Vec3, end: Vec3) -> float:
    return degrees(atan2(end.x - start.x, end.z - start.z))


def distance(a: Vec3, b: Vec3) -> float:
    return hypot(a.x - b.x, a.z - b.z)


def clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


@dataclass(frozen=True)
class Chassis:
    mass: float
    motor: float
    top_speed: float
    width: float
    length: float


CHASSIS = {
    "sedan": Chassis(1250, 8800, 22, 1.72, 3.85),
    "coupe": Chassis(1060, 9200, 26, 1.70, 3.60),
    "van": Chassis(1750, 9400, 17, 1.94, 4.55),
    "cruiser": Chassis(1370, 11000, 25, 1.76, 4.06),
}


@dataclass
class Vehicle(Damageable):
    id: int
    kind: str
    position: Vec3
    yaw: float
    driver: str
    velocity: Vec3 = field(default_factory=Vec3)
    wheel_angle: float = 0.0
    wheel_spin: float = 0.0
    speed: float = 0.0
    route: tuple[Vec3, ...] = ()
    waypoint: int = 0
    sensor_timer: float = 0.0
    road_blocked: bool = False
    stopped_time: float = 0.0
    reverse_time: float = 0.0
    police_goal: Vec3 | None = None
    contact_timer: float = 0.0

    @property
    def size(self) -> Vec3:
        # Project a yawed chassis onto the axes used by the bridge's box sweep.
        spec = CHASSIS[self.kind]
        f = heading(self.yaw)
        return Vec3(abs(f.z) * spec.width + abs(f.x) * spec.length, 1.05,
                    abs(f.x) * spec.width + abs(f.z) * spec.length)

    def move(self, physics: EnginePhysics, dt: float, throttle: float, steer: float, handbrake: bool) -> float:
        """Apply engine, braking, drag and tire forces. Return speed lost to static impact."""
        spec = CHASSIS[self.kind]
        self.contact_timer = max(0.0, self.contact_timer - dt)
        steering_lock = 32 / (1 + abs(self.speed) * (.022 if handbrake else .055))
        self.wheel_angle += (clamp(steer) * steering_lock - self.wheel_angle) * (1 - exp(-8 * dt))
        if self.health <= 0:
            throttle, handbrake = 0.0, True
        axis = heading(self.yaw)
        lateral = Vec3(axis.z, 0, -axis.x)
        forward_speed = self.velocity.dot(axis)
        side_speed = self.velocity.dot(lateral)
        # Opposite input brakes first, then powers reverse once rolling backward.
        braking = throttle * forward_speed < -0.25
        push = clamp(throttle) * (spec.mass * 15 if braking else spec.motor)
        if not braking:
            cap = spec.top_speed if throttle >= 0 else 7.0
            push *= max(0.0, 1.0 - abs(forward_speed) / cap)
        resistance = .23 + .006 * abs(forward_speed) + (2.4 if handbrake else 0)
        grip = 1.6 if handbrake else 8.0
        force = axis * (push - spec.mass * forward_speed * resistance) - lateral * (spec.mass * side_speed * grip)
        self.velocity = physics.apply_force(self.velocity, force, spec.mass, dt)
        if throttle == 0 and self.velocity.length() < 0.10:
            self.velocity = Vec3()
        forward_speed = self.velocity.dot(axis)
        turn = degrees(forward_speed * tan(radians(self.wheel_angle)) / (spec.length * .68))
        old_yaw = self.yaw
        self.yaw = (self.yaw + clamp(turn, -112, 112) * dt * (1.15 if handbrake else 1)) % 360
        center = self.position + Vec3(0, .65, 0)
        if abs(turn) > .01 and physics.overlaps(center, self.size):
            self.yaw = old_yaw
        delta = self.velocity * dt
        impact = 0.0
        if abs(delta.x) + abs(delta.z) > .00001:
            moved = physics.slide(center, delta, self.size) - center
            self.position = self.position + Vec3(moved.x, 0, moved.z)
            if abs(moved.x - delta.x) + abs(moved.z - delta.z) > .002:
                actual = Vec3(moved.x / dt, 0, moved.z / dt)
                impact = (self.velocity - actual).length()
                self.velocity = actual * .72
                if impact > 4 and self.contact_timer <= 0:
                    self.vitals.apply_damage((impact - 3) * 1.9)
                    self.contact_timer = .45
        self.speed = self.velocity.dot(heading(self.yaw))
        self.wheel_spin = (self.wheel_spin + degrees(self.speed / .33 * dt)) % 360
        return impact
