"""Market occupations, pedestrian circuits, flight to shelter and reopening."""

from collections.abc import Callable
from dataclasses import dataclass
from math import atan2, degrees, hypot, sin

from engine.geometry import Position


@dataclass(slots=True)
class Citizen:
    id: str
    model: str
    name: str
    position: Position
    home: Position
    route: tuple[Position, ...]
    shelter: Position
    yaw: float
    work_yaw: float
    pace: float
    clip: str = "Idle"
    clip_time: float = 0.0
    action_id: int = 0
    visible: bool = True
    stop: int = 0
    dwell: float = 0.0
    mode: str = "trade"
    index: int = 0

    def animate(self, clip: str, seconds: float) -> None:
        if self.clip != clip:
            self.clip = clip
            self.clip_time = 0.0
            self.action_id += 1
        self.clip_time += seconds


# The first eight named townsfolk have permanent work stations. The porters
# and shoppers travel through separate lanes instead of marching single-file.
_WORKERS = (
    ("aya", "Aya", 1, -3.8, 35.0, 64),
    ("mio", "Mio", 2, 4.5, 10.0, -78),
    ("sota", "Sota", 3, -4.5, 4.0, 86),
    ("ume", "Ume", 4, -4.2, 18.0, 72),
    ("gen", "Gen", 5, 4.15, 46.0, -67),
    ("nami", "Nami", 6, -4.1, 57.0, 85),
    ("kai", "Kai", 7, 4.15, 81.0, -86),
    ("iori", "Iori", 8, -5.1, 98.0, 65),
)
WORKPLACES = {entry[0]: Position(x=entry[3], z=entry[4]) for entry in _WORKERS}
_PEDESTRIANS = (
    (-1.6, 1.2, 3.1, 10.2),
    (2.7, 3.2, -2.7, 7.4),
    (-3.2, 7.9, -1.9, 16.4),
    (0.9, 11.7, 3.4, 19.1),
    (-2.3, 14.2, 1.9, 22.0),
    (3.0, 17.2, 3.8, 24.5),
    (-0.9, 21.2, -3.1, 28.4),
    (1.5, 24.4, 1.0, 33.1),
    (-3.2, 27.4, -1.4, 37.1),
    (3.4, 31.0, 2.8, 40.6),
    (-2.0, 42.1, 2.6, 48.4),
    (1.6, 50.1, 3.6, 57.1),
    (-2.1, 61.3, -3.3, 70.6),
    (2.0, 75.2, -1.7, 85.8),
    (-2.4, 88.4, 3.4, 96.4),
    (3.3, 105.0, -3.5, 100.1),
)


def make_crowd(ground: Callable[[float, float], float]) -> list[Citizen]:
    def feet(x: float, z: float) -> Position:
        return Position(x=x, y=ground(x, z), z=z)

    result = []
    for i, (key, name, model, x, z, yaw) in enumerate(_WORKERS):
        home = feet(x, z)
        side = -1 if x < 0 else 1
        shelter = feet(side * (6.2 if z < 22 or z > 88 else 4.45), z + 1.6)
        result.append(
            Citizen(
                key,
                f"civilian_{model}",
                name,
                home,
                home,
                (),
                shelter,
                yaw,
                yaw,
                1.0,
                "Work",
                i * 0.41,
                index=i,
            )
        )
    for k, (x, z, u, w) in enumerate(_PEDESTRIANS):
        i = len(result)
        home = feet(x, z)
        route = (feet(u, w), feet(u * 0.86, w + 1.2), home)
        side = -1 if k % 2 == 0 else 1
        shelter = feet(side * (6.0 if z < 22 or z > 88 else 4.43), z + 1.2 * sin(k))
        result.append(
            Citizen(
                f"patron_{k + 1:02}",
                f"civilian_{(k * 3 + 2) % 8 + 1}",
                "Shopper",
                home,
                home,
                route,
                shelter,
                degrees(atan2(u - x, w - z)),
                90 * -side,
                0.65 + 0.09 * (k % 5),
                "Walk",
                0.16 * k,
                index=i,
            )
        )
    return result


def update_crowd(
    crowd: list[Citizen],
    dt: float,
    ground: Callable[[float, float], float],
    ren: Position,
    danger: float | None,
    returning: bool,
    talking_to: str,
    damage: int,
) -> None:
    for person in crowd:
        alarm = danger is not None and abs(person.home.z - danger) < 33
        if alarm:
            mode = "shelter"
        elif returning:
            mode = "reopen" if person.mode in ("shelter", "reopen") else "trade"
        else:
            mode = person.mode
        if mode != person.mode:
            person.mode, person.dwell = mode, 0.12 * (person.index % 6)

        repairing = damage == 2 and person.id in ("patron_08", "patron_09")
        if person.id == talking_to:
            person.yaw = degrees(
                atan2(ren.x - person.position.x, ren.z - person.position.z)
            )
            person.animate("Idle", dt)
            continue
        if person.dwell > 0:
            person.dwell -= dt
            person.animate("Idle", dt)
            continue
        if mode == "shelter":
            goal, speed = person.shelter, 2.4 + 0.14 * (person.index % 4)
        elif repairing:
            goal = Position(
                x=-4.4 + 0.8 * (person.index % 2), z=36.4 + 0.55 * (person.index % 2)
            )
            speed = person.pace
        elif mode == "reopen":
            goal, speed = person.home, person.pace
        elif person.route:
            goal, speed = person.route[person.stop], person.pace
        else:
            person.yaw = person.work_yaw
            person.animate("Work", dt)
            continue

        old = person.position
        dx, dz = goal.x - old.x, goal.z - old.z
        distance = hypot(dx, dz)
        if distance < 0.06:
            if mode == "shelter":
                person.yaw = person.work_yaw
                person.animate("Idle", dt)
            elif repairing:
                person.yaw = -105
                person.animate("Work", dt)
            else:
                person.mode = "trade"
                if person.route:
                    person.stop = (person.stop + 1) % len(person.route)
                    person.dwell = 0.6 + 0.33 * (person.index % 6)
                person.animate("Idle", dt)
            continue
        vx, vz = dx / distance, dz / distance
        # Steer around Ren inside the aisle. A shopper already beside a stall
        # can wait rather than being pushed behind the counter.
        rx, rz = old.x - ren.x, old.z - ren.z
        clearance = hypot(rx, rz)
        if 0.01 < clearance < 0.83 and vx * rx + vz * rz < 0:
            side = 1 if vx * rz - vz * rx >= 0 else -1
            vx, vz = vx - side * vz * 0.9, vz + side * vx * 0.9
            unit = hypot(vx, vz)
            vx, vz = vx / unit, vz / unit
        stride = min(speed * dt, distance)
        x, z = old.x + stride * vx, old.z + stride * vz
        curb = 7.1 if z < 22 or z > 88 else 4.53
        x = max(-curb, min(curb, x))
        person.position = Position(x=x, y=ground(x, z), z=z)
        person.yaw = degrees(atan2(vx, vz))
        person.animate("Run" if mode == "shelter" else "Walk", dt)
