"""Animation-local seconds shared by the character exporter and the sword simulation."""

from dataclasses import dataclass
from math import cos, radians, sin

from engine.animation import AnimationEvent
from engine.geometry import Position


@dataclass(frozen=True, slots=True)
class ClipTiming:
    duration: float
    active_start: float = 0
    active_end: float = 0

    @property
    def markers(self) -> tuple[AnimationEvent, ...]:
        if self.active_end == 0:
            return ()
        return (
            AnimationEvent("open", self.active_start),
            AnimationEvent("close", self.active_end),
        )


CLIPS = {
    "Idle": ClipTiming(2),
    "IdleStorm": ClipTiming(2),
    "Walk": ClipTiming(1),
    "Run": ClipTiming(0.72),
    "Light1": ClipTiming(0.62, 0.22, 0.36),
    "Light2": ClipTiming(0.66, 0.24, 0.39),
    "Light3": ClipTiming(0.86, 0.33, 0.51),
    "Heavy": ClipTiming(1.05, 0.49, 0.68),
    "Riposte": ClipTiming(1.05, 0.37, 0.56),
    "Parry": ClipTiming(0.61, 0.07, 0.24),
    "Dodge": ClipTiming(0.58, 0.07, 0.36),
    "Hit": ClipTiming(0.38),
    "Fall": ClipTiming(1.2),
    "Attack1": ClipTiming(1.25, 0.63, 0.80),
    "Attack2": ClipTiming(1.48, 0.84, 1.05),
    "Attack3": ClipTiming(1.92, 1.17, 1.40),
    "AttackStorm": ClipTiming(2, 1.20, 1.45),
    "Break": ClipTiming(2.1),
    "Phase": ClipTiming(2),
    "Victory": ClipTiming(2.3),
}


@dataclass(frozen=True, slots=True)
class Strike:
    damage: int
    posture: int
    lunge: float


STRIKES = {
    "Light1": Strike(15, 15, 0.30),
    "Light2": Strike(17, 18, 0.32),
    "Light3": Strike(23, 25, 0.40),
    "Heavy": Strike(28, 43, 0.44),
    "Riposte": Strike(74, 0, 0.35),
    "Attack1": Strike(16, 11, 0.34),
    "Attack2": Strike(22, 18, 0.45),
    "Attack3": Strike(31, 27, 0.55),
    "AttackStorm": Strike(34, 30, 0),
}

GROUND_RADIUS = 2.5
LOCOMOTION = frozenset(("Idle", "IdleStorm", "Walk", "Run"))


def facing(yaw: float) -> Position:
    a = radians(yaw)
    return Position(x=sin(a), z=cos(a))


def world_socket(local: Position, feet: Position, yaw: float) -> Position:
    d = facing(yaw)
    return feet + Position(
        x=local.x * d.z + local.z * d.x, y=local.y, z=local.z * d.z - local.x * d.x
    )


def _segment_distance(a: Position, b: Position, c: Position, d: Position) -> float:
    """Shortest separation between bounded segments, including parallel/point cases."""
    p, q, w = b - a, d - c, a - c
    aa, bb, cc, dd, ee = p.dot(p), p.dot(q), q.dot(q), p.dot(w), q.dot(w)
    if cc < 1e-10:
        s = max(0.0, min(1.0, -dd / aa)) if aa > 1e-10 else 0.0
        return (w + p.scaled(s)).length()
    det = aa * cc - bb * bb
    s = max(0.0, min(1.0, (bb * ee - cc * dd) / det)) if det > 1e-10 else 0.0
    t = (bb * s + ee) / cc
    if t < 0 or t > 1:
        t = max(0.0, min(1.0, t))
        s = max(0.0, min(1.0, (bb * t - dd) / aa)) if aa > 1e-10 else 0.0
    return (w + p.scaled(s) - q.scaled(t)).length()


def swept_contact(
    start: tuple[Position, Position],
    end: tuple[Position, Position],
    feet: Position,
    height: float,
    radius: float,
) -> Position | None:
    """Sweep a whole blade past an upright hurt capsule, accounting for the tip arc."""
    lo = feet + Position(y=radius)
    hi = feet + Position(y=max(radius, height - radius))
    displacement = max((end[0] - start[0]).length(), (end[1] - start[1]).length())
    # Subdivide fast sword-tip travel to less than a quarter capsule radius.
    slices = max(1, int(displacement / (radius * 0.25)) + 1)
    for i in range(slices + 1):
        t = i / slices
        a = start[0] + (end[0] - start[0]).scaled(t)
        b = start[1] + (end[1] - start[1]).scaled(t)
        if _segment_distance(a, b, lo, hi) <= radius + 0.055:
            delta = b - a
            center = feet + Position(y=height * 0.55)
            u = max(
                0.0, min(1.0, (center - a).dot(delta) / max(1e-10, delta.dot(delta)))
            )
            return a + delta.scaled(u)
    return None
