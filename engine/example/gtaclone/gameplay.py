"""Arcade city simulation. Positions are model origins at street level, yaw is in degrees."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum
from math import cos, exp, radians, sqrt

from .city import AVENUES
from .driving import CHASSIS, Vehicle, bearing, clamp, distance, heading
from .engine_bridge import EnginePhysics, Vec3, ray_box_distance
from .health import Damageable


BODY = Vec3(.56, 1.62, .56)
DESTINATIONS = tuple(Vec3(x, 0, z) for x, z in ((24, -24), (-24, 24), (48, 0), (0, -48)))


@dataclass
class Commands:
    forward: float = 0
    sideways: float = 0
    camera_yaw: float = 0
    sprint: bool = False
    jump: bool = False
    interact: bool = False
    handbrake: bool = False
    fire: bool = False
    melee: bool = False
    switch_weapon: bool = False
    weapon: str | None = None
    reload: bool = False
    aim_origin: Vec3 | None = None
    aim_direction: Vec3 | None = None


class PlayerMode(str, Enum):
    WALK = "walk"
    SPRINT = "sprint"
    JUMP = "jump"
    ENTER = "enter"
    DRIVE = "drive"
    EXIT = "exit"
    DOWN = "down"


@dataclass
class Arsenal:
    selected: str = "pistol"
    ammo: int = 12
    wait: float = 0.0
    reload_time: float = 0.0

    def reload(self) -> None:
        if self.ammo < 12 and self.reload_time <= 0:
            self.reload_time = 1.0

    def tick(self, dt: float) -> None:
        self.wait = max(0., self.wait - dt)
        if self.reload_time > 0:
            self.reload_time = max(0., self.reload_time - dt)
            if self.reload_time == 0:
                self.ammo = 12

    def attack(self, melee: bool) -> bool:
        if self.wait > 0 or (not melee and (self.reload_time > 0 or self.ammo == 0)):
            return False
        self.wait = .52 if melee else .24
        if not melee:
            self.ammo -= 1
            if self.ammo == 0:
                self.reload()
        return True


@dataclass
class Player(Damageable):
    position: Vec3
    yaw: float = 0.0
    speed: float = 0.0
    grounded: bool = True
    mode: PlayerMode = PlayerMode.WALK
    vehicle: Vehicle | None = None
    vertical_speed: float = 0.0
    attack_time: float = 0.0
    hurt_time: float = 0.0
    arsenal: Arsenal = field(default_factory=Arsenal)

    @property
    def weapon(self) -> str:
        return self.arsenal.selected

    @property
    def ammo(self) -> int:
        return self.arsenal.ammo

    @property
    def reload_time(self) -> float:
        return self.arsenal.reload_time


@dataclass
class Pedestrian(Damageable):
    id: int
    kind: str
    position: Vec3
    yaw: float
    route: tuple[Vec3, ...] = ()
    waypoint: int = 0
    state: str = "wander"
    timer: float = 0.0
    threat: Vec3 = field(default_factory=Vec3)
    hurt_time: float = 0.0
    speed: float = 0.0


@dataclass
class Shot:
    start: Vec3
    end: Vec3
    hostile: bool
    life: float = .13


def _angle(delta: float) -> float:
    return (delta + 180) % 360 - 180


def _direction(a: Vec3, b: Vec3) -> Vec3:
    length = distance(a, b)
    return Vec3((b.x - a.x) / length, 0, (b.z - a.z) / length) if length > .001 else Vec3()


def _ray_circle(origin: Vec3, axis: Vec3, point: Vec3, radius: float) -> float | None:
    delta = point - origin
    along = delta.x * axis.x + delta.z * axis.z
    side = delta.x * axis.z - delta.z * axis.x
    if abs(side) > radius:
        return None
    half = sqrt(max(0., radius * radius - side * side))
    return max(0., along - half) if along + half >= 0 else None


class Game:
    def __init__(self, physics: EnginePhysics, *, spawn: Vec3, traffic_routes: Sequence[Sequence[Vec3]],
                 walk_routes: Sequence[Sequence[Vec3]]) -> None:
        self.physics = physics
        self.spawn = spawn
        self.lanes = [tuple(route) for route in traffic_routes if len(route) >= 2]
        self.sidewalks = [tuple(route) for route in walk_routes if len(route) >= 2]
        self.reset()

    def reset(self) -> None:
        self.player = Player(self.spawn)
        # The coupe is parked on the west curb, facing the southbound lane and the courier turn.
        self.vehicles = [Vehicle(0, "coupe", self.spawn + Vec3(1.5, 0, 2), 180, "parked")]
        self.pedestrians: list[Pedestrian] = []
        for i in range(min(10, len(self.lanes) * 2)):
            route = self.lanes[i % len(self.lanes)]
            leg = (i * 3 + i // len(self.lanes)) % len(route)
            start, end = route[leg], route[(leg + 1) % len(route)]
            p = start + (end - start) * (.32 if i < len(self.lanes) else .72)
            if self._near_car(p, 4.5):
                continue
            kind = ("sedan", "van", "coupe")[i % 3]
            self.vehicles.append(Vehicle(i + 1, kind, p, bearing(start, end), "traffic",
                                         route=route, waypoint=(leg + 1) % len(route)))
        for i in range(min(10, len(self.sidewalks) * 3)):
            route = self.sidewalks[i % len(self.sidewalks)]
            leg = (i + i // len(self.sidewalks)) % len(route)
            start, end = route[leg], route[(leg + 1) % len(route)]
            p = start + (end - start) * (.18 + .12 * (i % 5))
            self.pedestrians.append(Pedestrian(i, "civilian", p, bearing(start, end), route, (leg + 1) % len(route)))
        self.shots: list[Shot] = []
        self.lock_target: Pedestrian | None = None
        self.heat = 0.
        self._escape_delay = 0.
        self._sight_check = 0.
        self._tracked = False
        self._spawn_delay = 0.
        self._next_id = 100
        self.cash = 0
        self.deliveries = 0
        self.destination = DESTINATIONS[0]
        self.message = "Take the coupe to the courier marker"
        self._message_time = 5.
        self._door_time = 0.
        self._door_start = self.spawn
        self._door_end = self.spawn

    @property
    def dead(self) -> bool:
        return self.player.mode == PlayerMode.DOWN

    @property
    def wanted(self) -> int:
        return 3 if self.heat >= 5 else 2 if self.heat >= 2.5 else int(self.heat > 0)

    @property
    def nearby_vehicle(self) -> Vehicle | None:
        available = [v for v in self.vehicles if v.health > 0 and abs(v.speed) < 7 and distance(v.position, self.player.position) < 3.5]
        return min(available, key=lambda v: distance(v.position, self.player.position), default=None)

    def _near_car(self, p: Vec3, gap: float, exclude: Vehicle | None = None) -> bool:
        return any(v is not exclude and distance(v.position, p) < gap for v in self.vehicles)

    def _say(self, text: str) -> None:
        self.message, self._message_time = text, 3.

    def _report(self, points: float) -> None:
        self.heat = min(7., self.heat + points)
        self._escape_delay = 11.

    def _hurt(self, damage: float) -> None:
        p = self.player
        p.vitals.apply_damage(damage)
        p.hurt_time = .48
        if p.health == 0:
            p.mode = PlayerMode.DOWN
            self._say("Out of action")

    def update(self, seconds: float, commands: Commands) -> None:
        if self.dead:
            return
        dt = clamp(seconds, 0., .12)
        p = self.player
        if commands.weapon in ("pistol", "fists"):
            p.arsenal.selected = commands.weapon
        elif commands.switch_weapon:
            p.arsenal.selected = "fists" if p.weapon == "pistol" else "pistol"
        if commands.reload:
            p.arsenal.reload()
        if commands.interact:
            self._interact()
        if commands.jump and p.grounded and p.mode in (PlayerMode.WALK, PlayerMode.SPRINT):
            p.vertical_speed, p.grounded = 6.0, False
        # Short steps keep contacts stable and action edges fire only once.
        first = True
        while dt > .000001 and not self.dead:
            step = min(dt, 1 / 30)
            dt -= step
            self._step(step, commands, commands.melee and first)
            first = False

    def _interact(self) -> None:
        p = self.player
        if p.mode in (PlayerMode.ENTER, PlayerMode.EXIT) or not p.grounded:
            return
        car = p.vehicle
        if car is None:
            car = self.nearby_vehicle
            if car is None:
                return
            if car.driver != "parked":
                self._report(2. if car.kind == "cruiser" else 1.2)
                self._say("Vehicle taken")
            car.driver, car.velocity, car.speed = "player", Vec3(), 0.
            p.vehicle, p.mode = car, PlayerMode.ENTER
            self._door_end = car.position
        else:
            if abs(car.speed) > 6:
                self._say("Slow down to exit")
                return
            f = heading(car.yaw)
            side = Vec3(f.z, 0, -f.x)
            for offset in (side * -1.65, side * 1.65, f * -2.9):
                door = car.position + offset
                center = car.position + Vec3(0, BODY.y / 2, 0)
                reached = self.physics.slide(center, offset, BODY)
                if distance(reached, door) < .08 and not self._near_car(door, 1.9, car):
                    self._door_end = door
                    break
            else:
                self._say("Door blocked")
                return
            car.velocity, car.speed = Vec3(), 0.
            p.mode = PlayerMode.EXIT
        self._door_start, self._door_time = p.position, .32

    def _step(self, dt: float, cmd: Commands, melee: bool) -> None:
        p = self.player
        p.arsenal.tick(dt)
        p.attack_time = max(0., p.attack_time - dt)
        p.hurt_time = max(0., p.hurt_time - dt)
        self._message_time = max(0., self._message_time - dt)
        if self._message_time == 0:
            self.message = ""
        for shot in self.shots:
            shot.life -= dt
        self.shots = [s for s in self.shots if s.life > 0]
        if p.mode in (PlayerMode.ENTER, PlayerMode.EXIT):
            self._door_time = max(0., self._door_time - dt)
            t = 1 - self._door_time / .32
            p.position = self._door_start + (self._door_end - self._door_start) * (t * t * (3 - 2 * t))
            if self._door_time == 0 and p.vehicle is not None:
                p.yaw = p.vehicle.yaw
                if p.mode == PlayerMode.EXIT:
                    p.vehicle.driver, p.vehicle, p.mode = "parked", None, PlayerMode.WALK
                else:
                    p.mode = PlayerMode.DRIVE
        elif p.vehicle is None:
            self._walk(dt, cmd)
            if cmd.fire or melee:
                self._attack(cmd, melee or p.weapon == "fists")
        self._police(dt)
        for v in self.vehicles:
            self._move_car(v, dt, cmd)
        self._car_contacts()
        for ped in self.pedestrians:
            self._move_ped(ped, dt)
        if p.mode == PlayerMode.DRIVE and p.vehicle is not None:
            car = p.vehicle
            p.position, p.yaw, p.speed = car.position, car.yaw, car.speed
            if distance(car.position, self.destination) < 3.5:
                self.cash += 250
                self.deliveries += 1
                self.destination = DESTINATIONS[self.deliveries % len(DESTINATIONS)]
                self._say("Delivery complete  +$250")
            if car.health <= 0:
                self._say("Vehicle disabled · exit to continue")

    def _walk(self, dt: float, cmd: Commands) -> None:
        p = self.player
        direction = heading(cmd.camera_yaw)
        input_x, input_z = clamp(cmd.sideways), clamp(cmd.forward)
        walk = direction * input_z + Vec3(direction.z, 0, -direction.x) * input_x
        speed = 6.7 if cmd.sprint else 3.6
        delta = walk * (speed * dt / max(1., walk.length()))
        center = p.position + Vec3(0, BODY.y / 2, 0)
        moved = self.physics.slide(center, delta, BODY) - center if walk.length() > .001 else Vec3()
        trial = p.position + moved
        for car in self.vehicles:
            if self._inside_car(trial, car, .20) and not self._inside_car(p.position, car, .20):
                trial = p.position
                break
        p.speed = distance(trial, p.position) / dt
        if p.speed > .01 and not cmd.fire:
            p.yaw += _angle(bearing(p.position, trial) - p.yaw) * (1 - exp(-14 * dt))
        p.vertical_speed -= 17. * dt
        y = max(0., trial.y + p.vertical_speed * dt)
        p.grounded = y <= .0001
        if p.grounded:
            p.vertical_speed = 0.
        p.position = Vec3(trial.x, y, trial.z)
        p.mode = PlayerMode.JUMP if not p.grounded else PlayerMode.SPRINT if p.speed > 4 else PlayerMode.WALK
        if not cmd.fire:
            self.lock_target = None

    @staticmethod
    def _inside_car(p: Vec3, car: Vehicle, margin: float) -> bool:
        d, f, spec = p - car.position, heading(car.yaw), CHASSIS[car.kind]
        return (abs(d.x * f.x + d.z * f.z) < spec.length / 2 + margin
                and abs(d.x * f.z - d.z * f.x) < spec.width / 2 + margin)

    def _cast_attack(self, origin: Vec3, axis: Vec3, reach: float) -> tuple[float, Pedestrian | Vehicle | None]:
        obstruction = self.physics.raycast(origin, axis, reach)
        nearest = obstruction.distance if obstruction else reach
        hit: Pedestrian | Vehicle | None = None
        for ped in self.pedestrians:
            contact = ray_box_distance(origin, axis, ped.position + Vec3(0, .89, 0), Vec3(.72, 1.78, .64))
            if ped.health > 0 and contact is not None and contact < nearest:
                nearest, hit = contact, ped
        for car in self.vehicles:
            forward = heading(car.yaw)
            right = Vec3(forward.z, 0, -forward.x)
            offset = origin - car.position
            local_start = Vec3(offset.dot(right), offset.y, offset.dot(forward))
            local_axis = Vec3(axis.dot(right), axis.y, axis.dot(forward))
            spec = CHASSIS[car.kind]
            height = 1.85 if car.kind == "van" else 1.45
            contact = ray_box_distance(local_start, local_axis, Vec3(0, height / 2, 0),
                                       Vec3(spec.width, height, spec.length))
            if contact is not None and contact < nearest:
                nearest, hit = contact, car
        return nearest, hit

    def _aim_point(self, eye: Vec3, view: Vec3, muzzle: Vec3, reach: float, melee: bool) -> Vec3:
        # First resolve the crosshair's actual surface. A nearby obstruction also
        # limits the cone search so aim assist never selects a target through it.
        limit, direct = self._cast_attack(eye, view, reach + (muzzle - eye).length())
        point = eye + view * limit
        if direct is not None:
            return point
        cone = cos(radians(65 if melee else 12))
        candidates = []
        for ped in self.pedestrians:
            chest = ped.position + Vec3(0, 1.15, 0)
            offset = chest - eye
            length = offset.length()
            if ped.health == 0 or length <= .001 or length > limit or (chest - muzzle).length() > reach:
                continue
            direction = offset / length
            align = view.dot(direction)
            if align >= cone:
                score = 1 - align + .2 * (1 - cone) * length / reach
                candidates.append((score, ped.id, ped, direction, length))
        for _, _, ped, direction, length in sorted(candidates):
            _, visible = self._cast_attack(eye, direction, length)
            if visible is ped:
                chest = ped.position + Vec3(0, 1.15, 0)
                return Vec3(chest.x, muzzle.y, chest.z) if melee else chest
        return point

    def _attack(self, cmd: Commands, melee: bool) -> None:
        p = self.player
        if not p.arsenal.attack(melee):
            return
        origin = p.position + Vec3(0, 1.15 if melee else 1.39, 0)
        reach = 1.9 if melee else 38.
        eye = origin if melee or cmd.aim_origin is None else cmd.aim_origin
        view = heading(cmd.camera_yaw)
        if not melee and cmd.aim_direction is not None and cmd.aim_direction.length() > .001:
            view = cmd.aim_direction.normalized()
        point = self._aim_point(eye, view, origin, reach, melee)
        aim = point - origin
        p.yaw = bearing(Vec3(), aim) if abs(aim.x) + abs(aim.z) > .001 else cmd.camera_yaw
        hit: Pedestrian | Vehicle | None = None
        blocked = False
        if not melee:
            # The prop's grip is .249 m to the right and .47 m forward; its
            # muzzle projects a further .17 m. Check that short segment too.
            facing = heading(p.yaw)
            barrel = facing * .64 + Vec3(facing.z, 0, -facing.x) * .249
            distance_out, hit = self._cast_attack(origin, barrel.normalized(), barrel.length())
            blocked = distance_out < barrel.length()
            origin = origin + barrel.normalized() * distance_out
        aim = point - origin
        axis = aim.normalized() if aim.length() > .001 else view
        nearest = 0.
        if not blocked and axis.dot(view) > 0 and aim.length() > .001:
            # The shoulder camera can see past a corner that still blocks the muzzle.
            nearest, hit = self._cast_attack(origin, axis, min(reach, aim.length() + .001))
        self.lock_target = hit if isinstance(hit, Pedestrian) else None
        p.attack_time = .22
        if not melee:
            self.shots.append(Shot(origin, origin + axis * nearest, False))
            self._scare(p.position, 15.)
        if isinstance(hit, Pedestrian):
            self._damage_ped(hit, 34 if not melee else 45, True)
        elif isinstance(hit, Vehicle):
            hit.vitals.apply_damage(14 if not melee else 3)
            self._report(1. if hit.kind != "cruiser" else 2.)

    def _scare(self, source: Vec3, radius: float) -> None:
        for ped in self.pedestrians:
            if ped.kind == "civilian" and ped.health and distance(source, ped.position) < radius:
                ped.state, ped.timer, ped.threat = "flee", 4.5, source

    def _damage_ped(self, ped: Pedestrian, damage: int, by_player: bool) -> None:
        ped.vitals.apply_damage(damage)
        ped.hurt_time = .3
        if by_player:
            self._report(1.5 if ped.kind == "civilian" else 2.5)
            self._scare(self.player.position, 12.)
        if ped.health == 0:
            ped.state, ped.timer, ped.speed = "down", 22., 0.

    def _traffic_controls(self, car: Vehicle, dt: float) -> tuple[float, float]:
        target = car.route[car.waypoint]
        gap = distance(car.position, target)
        if gap < max(2.2, abs(car.speed) * .55):
            car.waypoint = (car.waypoint + 1) % len(car.route)
            target = car.route[car.waypoint]
            gap = distance(car.position, target)
        # Follow a point a few meters ahead on the lane. Steering at the far
        # intersection lets a car drift into oncoming traffic for the whole block.
        start = car.route[car.waypoint - 1]
        lane = _direction(start, target)
        along = (car.position - start).dot(lane)
        aim = start + lane * clamp(along + 3.0 + .32 * abs(car.speed), 0., distance(start, target))
        turn = _angle(bearing(car.position, aim) - car.yaw)
        car.sensor_timer -= dt
        if car.sensor_timer <= 0:
            car.sensor_timer = .18 + (car.id % 3) * .018
            axis = heading(car.yaw)
            nose = car.position + axis * (CHASSIS[car.kind].length * .45) + Vec3(0, .7, 0)
            look = 1.0 + abs(car.speed) * .70
            car.road_blocked = self.physics.raycast(nose, axis, look) is not None
            for other in self.vehicles:
                if other is not car:
                    front = _ray_circle(nose, axis, other.position, 1.25)
                    if front is not None and front < look:
                        car.road_blocked = True
                        break
            if self.player.vehicle is None:
                front = _ray_circle(nose, axis, self.player.position, .75)
                car.road_blocked |= front is not None and front < look
        if car.road_blocked and abs(car.speed) < .5:
            car.stopped_time += dt
        else:
            car.stopped_time = 0.
        if car.stopped_time > 1.6 + .2 * (car.id % 5):
            # A vehicle can end up nose-to-nose after an intersection contact.
            # Only back up when there is a free length of road behind the bumper.
            back = heading(car.yaw) * -1
            bumper = car.position + back * (CHASSIS[car.kind].length / 2) + Vec3(0, .65, 0)
            room = self.physics.raycast(bumper, back, 2.) is None
            room &= not any(v is not car and (hit := _ray_circle(bumper, back, v.position, 1.2)) is not None
                            and hit < 2.6 for v in self.vehicles)
            if room and (self.player.vehicle is not None or distance(self.player.position, bumper) > 2.6):
                car.reverse_time = 1.25
            car.stopped_time = 0.
        if car.reverse_time > 0:
            car.reverse_time = max(0., car.reverse_time - dt)
            return clamp((-2.8 - car.speed) * .6), -clamp(turn / 18)
        cruise = 0. if car.road_blocked else min(3.0 + .4 * gap, max(2.0, 7.0 - abs(turn) * .065))
        throttle = clamp((cruise - car.speed) * .55)
        return throttle, clamp(turn / 30)

    @staticmethod
    def _road_turn(start: Vec3, finish: Vec3) -> Vec3:
        """Pick a connected intersection along the street the cruiser currently occupies."""
        x = min(AVENUES, key=lambda a: abs(a - start.x))
        z = min(AVENUES, key=lambda a: abs(a - start.z))
        gx = min(AVENUES, key=lambda a: abs(a - finish.x))
        gz = min(AVENUES, key=lambda a: abs(a - finish.z))
        if abs(start.x - x) <= abs(start.z - z):
            return Vec3(x, 0, gz) if abs(start.z - gz) > 3 else Vec3(gx, 0, gz)
        return Vec3(gx, 0, z) if abs(start.x - gx) > 3 else Vec3(gx, 0, gz)

    def _pursuit_controls(self, car: Vehicle, dt: float) -> tuple[float, float]:
        p = self.player
        lead = p.vehicle.velocity * .65 if p.vehicle is not None else heading(p.yaw) * min(3., p.speed * .55)
        intercept = p.position + lead
        car.sensor_timer -= dt
        if car.sensor_timer <= 0 or car.police_goal is None or distance(car.position, car.police_goal) < 2.3:
            car.sensor_timer = .4
            axis = _direction(car.position, intercept)
            visible = axis.length() < .001 or self.physics.raycast(car.position + Vec3(0, .85, 0), axis,
                                                                  distance(car.position, intercept)) is None
            car.police_goal = intercept if visible else self._road_turn(car.position, intercept)
        turn = _angle(bearing(car.position, car.police_goal) - car.yaw)
        speed = (8. + 2 * self.wanted) / (1 + abs(turn) * .015)
        if abs(turn) > 130 and abs(car.speed) < 3.8:
            return -.65, -clamp(turn / 30)
        return clamp((speed - car.speed) * .5), clamp(turn / 27)

    def _move_car(self, car: Vehicle, dt: float, cmd: Commands) -> None:
        throttle, steer, handbrake = 0., 0., True
        if car.driver == "player" and self.player.mode == PlayerMode.DRIVE:
            throttle, steer, handbrake = cmd.forward, cmd.sideways, cmd.handbrake
        elif car.driver == "traffic" and car.route:
            throttle, steer = self._traffic_controls(car, dt)
            handbrake = False
        elif car.driver == "police":
            throttle, steer = self._pursuit_controls(car, dt)
            handbrake = False
        impact = car.move(self.physics, dt, throttle, steer, handbrake)
        if self.player.vehicle is car and impact > 7 and self.player.hurt_time == 0:
            self._hurt((impact - 5.) * .8)
        if abs(car.speed) > 3.0 and car.contact_timer <= 0:
            for ped in self.pedestrians:
                if ped.health and self._inside_car(ped.position, car, .22):
                    self._damage_ped(ped, int(10 + 4 * abs(car.speed)), car.driver == "player")
                    car.contact_timer = .75
                    car.velocity = car.velocity * .78
                    break
            p = self.player
            if p.vehicle is None and p.position.y < 1.1 and p.hurt_time <= 0 and self._inside_car(p.position, car, .20):
                self._hurt(5 + abs(car.speed) * 1.3)
                car.velocity = car.velocity * .45
                car.contact_timer = .8

    def _car_contacts(self) -> None:
        # Two circles along each chassis let bumpers meet before the car centers overlap.
        for i, car in enumerate(self.vehicles):
            for other in self.vehicles[i + 1:]:
                if distance(car.position, other.position) > 4.6:
                    continue
                a, b = CHASSIS[car.kind], CHASSIS[other.kind]
                f1 = heading(car.yaw) * ((a.length - a.width) / 2)
                f2 = heading(other.yaw) * ((b.length - b.width) / 2)
                centers = ((car.position + f1 * k, other.position + f2 * j) for k in (-1, 1) for j in (-1, 1))
                left, right = min(centers, key=lambda pair: distance(*pair))
                gap = distance(left, right)
                overlap = (a.width + b.width) / 2 - gap
                if overlap <= 0:
                    continue
                normal = _direction(left, right) if gap > .001 else Vec3(1, 0, 0)
                closing = (car.velocity - other.velocity).dot(normal)
                for v, sign in ((car, -1), (other, 1)):
                    center = v.position + Vec3(0,.65,0)
                    correction = self.physics.slide(center, normal * (sign * overlap * .51), v.size) - center
                    v.position = v.position + correction
                if closing > 0:
                    impulse = 1.15 * closing / (1/a.mass + 1/b.mass)
                    car.velocity = car.velocity - normal * (impulse / a.mass)
                    other.velocity = other.velocity + normal * (impulse / b.mass)
                    if closing > 3. and min(car.contact_timer, other.contact_timer) <= 0:
                        for v in (car, other):
                            v.vitals.apply_damage((closing - 2) * 2)
                            v.contact_timer = .5
                        if self.player.vehicle in (car, other):
                            self._hurt((closing - 2) * .8)
                            if car.driver == "police" or other.driver == "police":
                                self._escape_delay = 11.

    def _move_ped(self, ped: Pedestrian, dt: float) -> None:
        ped.timer = max(0., ped.timer - dt)
        ped.hurt_time = max(0., ped.hurt_time - dt)
        if ped.state == "down":
            if ped.timer == 0 and ped.route and distance(ped.position, self.player.position) > 20:
                ped.vitals.reset()
                ped.position, ped.state = ped.route[0], "wander"
            return
        if ped.kind == "officer":
            p = self.player
            target, speed = p.position, 3.1
            gap = distance(p.position, ped.position)
            if gap < 15 and ped.timer <= 0:
                origin = ped.position + Vec3(0, 1.25, 0)
                axis = _direction(ped.position, p.position)
                if axis.length() and self.physics.raycast(origin, axis, gap) is None:
                    end = p.position + Vec3(0, 1.1, 0)
                    if abs(p.speed) < 5.5:
                        if p.vehicle is None:
                            self._hurt(6. + self.wanted)
                        else:
                            p.vehicle.vitals.apply_damage(5)
                    else:
                        end = end + Vec3(axis.z, 0, -axis.x)
                    self.shots.append(Shot(origin, end, True))
                ped.timer = 2.4 - self.wanted * .18
            if gap < 6.:
                speed = 0.
        elif ped.state == "flee" and ped.timer > 0:
            target = ped.position + _direction(ped.threat, ped.position) * 6
            speed = 4.0
        else:
            if ped.state == "flee":
                ped.waypoint = min(range(len(ped.route)), key=lambda i: distance(ped.route[i], ped.position))
            ped.state = "wander"
            target = ped.route[ped.waypoint]
            if distance(ped.position, target) < .65:
                ped.waypoint = (ped.waypoint + 1) % len(ped.route)
                target = ped.route[ped.waypoint]
            speed = 1.1 + (ped.id % 4) * .11
        direction = _direction(ped.position, target)
        center = ped.position + Vec3(0, BODY.y / 2, 0)
        delta = direction * (dt * speed)
        moved = self.physics.slide(center, delta, BODY) - center if speed else Vec3()
        if speed and moved.length() < speed * dt * .15:
            tangent = Vec3(direction.z, 0, -direction.x) * (1 if ped.id % 2 else -1)
            moved = self.physics.slide(center, tangent * (dt * speed), BODY) - center
        ped.speed = moved.length() / dt
        if ped.speed > .05:
            ped.yaw = bearing(Vec3(), moved)
            ped.position = ped.position + moved
        elif ped.kind == "officer":
            ped.yaw = bearing(ped.position, target)

    def _police(self, dt: float) -> None:
        cruisers = [v for v in self.vehicles if v.driver == "police"]
        self._spawn_delay = max(0., self._spawn_delay - dt)
        self._escape_delay = max(0., self._escape_delay - dt)
        if self.wanted and self._escape_delay == 0:
            self._sight_check -= dt
            if self._sight_check <= 0:
                self._sight_check = .4
                observers = [v.position for v in cruisers if v.health > 0]
                observers.extend(p.position for p in self.pedestrians if p.kind == "officer" and p.health)
                target = self.player.position
                self._tracked = any(distance(pos, target) < 21 and
                                    self.physics.raycast(pos + Vec3(0, 1.2, 0), _direction(pos, target),
                                                         distance(pos, target)) is None for pos in observers)
            if not self._tracked:
                self.heat = max(0., self.heat - dt * .55)
        if self.wanted == 0:
            if cruisers or any(p.kind == "officer" for p in self.pedestrians):
                self.vehicles = [v for v in self.vehicles if v.driver != "police"]
                self.pedestrians = [p for p in self.pedestrians if p.kind != "officer"]
                self._say("Pursuit escaped")
            return
        if self._spawn_delay == 0 and sum(v.health > 0 for v in cruisers) < self.wanted:
            self._dispatch(cruisers)
            self._spawn_delay = 4.0

    def _dispatch(self, cruisers: list[Vehicle]) -> None:
        # Spawn on a lane away from the player and active traffic.
        p = self.player.position
        sites = [a + (route[(i+1) % len(route)] - a) * t for route in self.lanes
                 for i, a in enumerate(route) for t in (.18, .52, .82)]
        sites = [site for site in sites if distance(site, p) > 17 and not self._near_car(site, 5.)]
        sites.sort(key=lambda site: abs(distance(site, p) - 25))
        for site in sites:
            cruiser = Vehicle(self._next_id, "cruiser", site, bearing(site, p), "police")
            if self.physics.overlaps(site + Vec3(0,.65,0), cruiser.size):
                continue
            wreck = next((v for v in cruisers if v.health <= 0), None)
            if wreck is not None:
                self.vehicles.remove(wreck)
                self.pedestrians = [ped for ped in self.pedestrians if ped.id != wreck.id]
            elif len(cruisers) >= 3:
                return
            self._next_id += 1
            self.vehicles.append(cruiser)
            axis = heading(cruiser.yaw)
            for side in (-1, 1):
                foot = site + Vec3(axis.z, 0, -axis.x) * (1.6 * side)
                if not self.physics.overlaps(foot + Vec3(0, BODY.y / 2, 0), BODY):
                    self.pedestrians.append(Pedestrian(cruiser.id, "officer", foot, cruiser.yaw,
                                                       state="pursue", timer=1.2))
                    break
            return
