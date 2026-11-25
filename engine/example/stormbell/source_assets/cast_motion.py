"""Author the cast's glTF performances, including two-bone sword-hand and foot placement."""

import itertools
from dataclasses import dataclass
from math import cos, hypot, pi, radians, sin, sqrt, tau

from ..duel_moves import CLIPS, STRIKES
from .cast_costume import bones_for
from .cast_mesh import V, add, cross, dot, mix, mul, sub, unit

type Q = tuple[float, float, float, float]
IDENTITY: Q = (0.0, 0.0, 0.0, 1.0)


def product(a: Q, b: Q) -> Q:
    x, y, z, w = a
    u, v, s, t = b
    return (
        w * u + x * t + y * s - z * v,
        w * v - x * s + y * t + z * u,
        w * s + x * v - y * u + z * t,
        w * t - x * u - y * v - z * s,
    )


def inverse(q: Q) -> Q:
    return -q[0], -q[1], -q[2], q[3]


def rot(q: Q, p: V) -> V:
    u = (q[0], q[1], q[2])
    t = mul(cross(u, p), 2)
    return add(p, add(mul(t, q[3]), cross(u, t)))


def axis(axis_vector: V, angle: float) -> Q:
    s = sin(radians(angle) * 0.5)
    return (
        axis_vector[0] * s,
        axis_vector[1] * s,
        axis_vector[2] * s,
        cos(radians(angle) * 0.5),
    )


def angles(x: float = 0, y: float = 0, z: float = 0) -> Q:
    return product(axis((0, 1, 0), y), product(axis((1, 0, 0), x), axis((0, 0, 1), z)))


def arc(a: V, b: V) -> Q:
    a, b = unit(a), unit(b)
    v = cross(a, b)
    w = 1 + dot(a, b)
    if w < 0.000001:
        return axis(unit(cross(a, (1, 0, 0) if abs(a[0]) < 0.9 else (0, 1, 0))), 180)
    k = 1 / hypot(*v, w)
    return v[0] * k, v[1] * k, v[2] * k, w * k


@dataclass(frozen=True)
class Beat:
    hand: V
    aim: V  # yaw, elevation and axial roll of the blade, in degrees
    torso: V  # forward lean, yaw, lateral tilt
    dip: float
    brace: float = 0.0

    def blend(self, b: "Beat", t: float) -> "Beat":
        return Beat(
            mix(self.hand, b.hand, t),
            mix(self.aim, b.aim, t),
            mix(self.torso, b.torso, t),
            self.dip + (b.dip - self.dip) * t,
            self.brace + (b.brace - self.brace) * t,
        )


GUARD = Beat((0.276, 1.041, 0.222), (15.0, 24.0, -18.0), (4.0, -8.0, -3.0), 0.047, 0.05)
HIGH = Beat((0.23, 1.64, -0.098), (13.0, 118.0, 10.0), (-12.0, 36.0, -10.0), 0.11, 0.86)
LOW = Beat((0.36, 0.890, 0.106), (96.0, -29.0, 33.0), (12.0, 35.0, -7.0), 0.145, 0.02)
OUT = Beat((0.47, 1.29, 0.030), (114.0, 14.0, 38.0), (-4.0, 39.0, -5.0), 0.08, 0.03)
ACROSS = Beat(
    (-0.177, 1.29, 0.204), (-106.0, 21.0, -40.0), (10.0, -44.0, 7.0), 0.107, 0.38
)
FORWARD = Beat(
    (0.086, 1.238, 0.519), (0.0, -4.0, -14.0), (14.0, -12.0, -6.0), 0.116, 0.36
)
LOW_END = Beat(
    (-0.105, 0.966, 0.257), (-59.0, -31.0, -25.0), (18.0, -28.0, 5.0), 0.146, 0.61
)
LIFT_END = Beat(
    (-0.098, 1.506, 0.266), (-39.0, 65.0, -47.0), (-6.0, -27.0, 8.0), 0.071, 0.18
)
PARRY = Beat((-0.109, 1.309, 0.253), (60.0, 53.0, 42.0), (1.0, -24.0, 3.0), 0.103, 0.82)


def _sample(keys: list[tuple[float, Beat]], time: float) -> Beat:
    for (a, pa), (b, pb) in itertools.pairwise(keys):
        if time <= b:
            t = max(0.0, min(1.0, (time - a) / (b - a)))
            return pa.blend(pb, t * t * (3 - 2 * t))
    return keys[-1][1]


def _beats(name: str, t: float) -> Beat:
    spec = CLIPS[name]
    u = t / spec.duration
    if name in STRIKES:
        high = name in ("Heavy", "Attack3", "AttackStorm")
        thrust = name == "Riposte"
        reverse = name in ("Light2", "Attack2")
        upper = name == "Light3"
        wind = HIGH if high else ACROSS if reverse else LOW if upper else OUT
        if thrust:
            wind = Beat(
                (0.233, 1.146, 0.002), (0.0, 4.0, -23.0), (-5.0, 31.0, -5.0), 0.12, 0.68
            )
        cut = FORWARD
        if upper:
            cut = Beat(
                (0.124, 1.104, 0.471),
                (2.0, 11.0, -15.0),
                (10.0, -11.0, -5.0),
                0.13,
                0.20,
            )
        if high:
            cut = Beat(
                (0.096, 1.383, 0.461), (0.0, 2.0, 13.0), (19.0, 0.0, -4.0), 0.13, 0.81
            )
        end = (
            FORWARD
            if thrust
            else LOW_END
            if high
            else OUT
            if reverse
            else LIFT_END
            if upper
            else ACROSS
        )
        start, stop = spec.active_start, spec.active_end
        wind_end = start - 0.025
        return _sample(
            [
                (0, GUARD),
                (0.60 * start, wind),
                (wind_end, wind),
                (start + (stop - start) * 0.47, cut),
                (stop, end),
                (stop + (spec.duration - stop) * 0.22, end),
                (spec.duration, GUARD),
            ],
            t,
        )
    if name == "Parry":
        return _sample(
            [(0, GUARD), (0.065, PARRY), (0.238, PARRY), (0.40, ACROSS), (0.61, GUARD)],
            t,
        )
    if name == "Dodge":
        crouch = Beat(
            (0.38, 0.87, -0.006), (94.0, -17.0, -30.0), (28.0, 30.0, 18.0), 0.24
        )
        return _sample([(0, GUARD), (0.11, crouch), (0.29, crouch), (0.58, GUARD)], t)
    if name in ("Hit", "Break", "Fall"):
        hit = Beat(
            (0.37, 1.006, -0.066), (95.0, -24.0, 30.0), (-17.0, 23.0, 12.0), 0.15
        )
        kneel = Beat(
            (0.20, 0.785, 0.230), (49.0, -40.0, 33.0), (30.0, -11.0, -12.0), 0.33
        )
        final = Beat(
            (0.31, 0.71, -0.09), (88.0, -6.0, 51.0), (-48.0, -28.0, -39.0), 0.51
        )
        return _sample(
            [
                (0, GUARD),
                (0.11 * spec.duration, hit),
                (0.4 * spec.duration, kneel),
                (
                    spec.duration,
                    final if name == "Fall" else GUARD if name == "Hit" else kneel,
                ),
            ],
            t,
        )
    if name in ("Victory", "Phase"):
        raise_blade = Beat(
            (0.30, 1.638, 0.120), (4.0, 80.0, -9.0), (-12.0, 7.0, -5.0), 0.02, 0.15
        )
        return _sample(
            [
                (0, GUARD),
                (0.26 * spec.duration, PARRY),
                (0.68 * spec.duration, raise_blade),
                (spec.duration, raise_blade if name == "Victory" else GUARD),
            ],
            t,
        )
    if name in ("Walk", "Run"):
        run = name == "Run"
        wave = sin(tau * u)
        return Beat(
            (0.31, 1.10 + 0.027 * wave, 0.13 + 0.12 * wave),
            (59.0 + wave * 12, 10.0 + wave * 11, -30),
            (17.0 if run else 7.0, -6.0 + 9.0 * wave, -3.0 + 2.0 * wave),
            0.055 + 0.022 * cos(tau * u * 2),
            0.01,
        )
    scale = 1.5 if name == "IdleStorm" else 1.0
    return Beat(
        add(
            GUARD.hand,
            (0.008 * sin(tau * u), 0.011 * cos(tau * u), 0.006 * sin(tau * u)),
        ),
        add(GUARD.aim, (2.0 * sin(tau * u), 3.0 * cos(tau * u), 0)),
        add(GUARD.torso, (1.3 * sin(tau * u), 2.0 * sin(tau * u) * scale, 0)),
        0.047 + 0.006 * cos(tau * u),
    )


def pose(actor: str, name: str, t: float) -> tuple[dict[str, Q], V]:
    bones = bones_for(actor)
    b = _beats(name, t)
    u = t / CLIPS[name].duration
    wave = sin(tau * u)
    # Animation translations are in place; foot slip is handled by the controller's speed.
    step = name in ("Run", "Walk")
    wind = name in STRIKES
    body = (
        0.014 * sin(tau * u) if step else -0.012 * b.torso[2] / 7,
        -b.dip,
        0.025 if wind else 0.0,
    )
    if name == "Fall":
        body = (0.18 * u, body[1] - 0.10 * u, 0.07 * u)
    e: dict[str, Q] = {}

    def set_angles(bone: str, x: float = 0, y: float = 0, z: float = 0) -> None:
        e[bone] = angles(x, y, z)

    lean, twist, tilt = b.torso
    set_angles("Hips", lean * 0.19, twist * 0.30, tilt * 0.26)
    set_angles("Spine", lean * 0.31, twist * 0.38, tilt * 0.32)
    set_angles("Chest", lean * 0.5, twist * 0.32, tilt * 0.42)
    set_angles("Neck", -lean * 0.35, -twist * 0.42, -tilt * 0.28)
    set_angles("Head", -lean * 0.35, -twist * 0.39, -tilt * 0.25)
    if name == "Fall":
        set_angles("Hips", -82 * u, twist * 0.2, -41 * u)
    set_angles("Tail", 6 + 8 * wave + lean * 0.35, -twist * 0.41, 4 * wave)
    set_angles(
        "TailTip", 8 + 12 * sin(tau * u + 0.5), -twist * 0.17, 6 * sin(tau * u + 0.5)
    )
    for s, side in ((1, "R"), (-1, "L")):
        opening = 0.0
        if name == "Phase":
            opening = min(1.0, max(0.0, (u - 0.28) / 0.55))
        elif name in ("IdleStorm", "AttackStorm"):
            opening = 1.0
        set_angles(
            f"Mantle.{side}",
            6 + 13 * opening + lean * 0.18 + 3 * wave,
            9 * s * opening,
            s * (8 + 42 * opening) + s * 4 * wave,
        )
        set_angles(
            f"Sash.{side}",
            8 + lean * 0.4 + 6 * wave,
            s * twist * 0.30,
            s * (8 + 6 * wave),
        )

    def space(bone: str) -> tuple[V, Q]:
        parent, p = bones[bone]
        if not parent:
            return add(p, body), e.get(bone, IDENTITY)
        base, q = space(parent)
        return add(base, rot(q, sub(p, bones[parent][1]))), product(
            q, e.get(bone, IDENTITY)
        )

    def limb(first: str, second: str, tip: str, target: V, pole: V, orient: Q) -> None:
        start, qparent = space(first)
        parent = bones[first][0]
        qparent = space(parent)[1]
        upper = sub(bones[second][1], bones[first][1])
        lower = sub(bones[tip][1], bones[second][1])
        length_a, length_b = hypot(*upper), hypot(*lower)
        d = unit(sub(target, start))
        reach = max(
            abs(length_a - length_b) + 0.0001,
            min(length_a + length_b - 0.0001, hypot(*sub(target, start))),
        )
        along = (length_a**2 - length_b**2 + reach**2) / (2 * reach)
        across = unit(sub(pole, mul(d, dot(pole, d))))
        mid = add(
            start,
            add(
                mul(d, along), mul(across, sqrt(max(0.000001, length_a**2 - along**2)))
            ),
        )
        target = add(start, mul(d, reach))
        q1 = arc(upper, sub(mid, start))
        q2 = arc(lower, sub(target, mid))
        e[first] = product(inverse(qparent), q1)
        e[second] = product(inverse(q1), q2)
        e[tip] = product(inverse(q2), orient)

    for s, side in ((1, "R"), (-1, "L")):
        phase = tau * u + (0 if s == 1 else pi)
        stride = (0.22 if name == "Run" else 0.15) * sin(phase) if step else s * 0.085
        lift = (
            (0.105 if name == "Run" else 0.055) * max(0.0, cos(phase)) ** 2
            if step
            else 0.0
        )
        if name == "Fall":
            continue
        foot = (s * (0.157 + 0.16 * b.dip), 0.116 + lift, -0.014 + stride)
        limb(
            f"Hip.{side}",
            f"Knee.{side}",
            f"Foot.{side}",
            foot,
            (0.12 * s, 0.0, 1.0),
            angles(12.0 * max(0.0, sin(phase)) if step else 0, s * 8, 0),
        )
    yaw, elev, roll = b.aim
    wrist = angles(-elev, yaw, roll)
    target = b.hand
    if actor == "warden" and not wind:
        wrist = angles(-59, 8, -14)
    if actor == "guardian" and name in ("Idle", "IdleStorm"):
        wrist = angles(5, 47 + 4 * wave, -6)
    limb("Shoulder.R", "Elbow.R", "Hand.R", target, (0.83, -0.33, -0.52), wrist)
    left = (-0.28, 1.146, 0.193)
    if step:
        left = (-0.26, 1.15 + 0.05 * wave, 0.16 - 0.12 * wave)
    if name == "Victory":
        left = (-0.21, 1.33, 0.249)
    coupled = add(target, rot(wrist, (0, -0.01, -0.106)))
    left = mix(left, coupled, max(b.brace, 0.65 if actor == "warden" else 0.0))
    limb(
        "Shoulder.L",
        "Elbow.L",
        "Hand.L",
        left,
        (-0.90, -0.51, -0.26),
        angles(-20, -24, 23),
    )
    return e, body


def times(name: str) -> list[float]:
    spec = CLIPS[name]
    # More keys around contact than on a held pose. Include exact named marker times.
    n = max(12, round(spec.duration * 27))
    ts = {round(spec.duration * i / n, 6) for i in range(n + 1)}
    if spec.active_start:
        a, b = spec.active_start, spec.active_end
        ts.update(
            round(t, 6)
            for t in (
                a * 0.6,
                max(0.0, a - 0.025),
                a,
                a + (b - a) * 0.24,
                a + (b - a) * 0.47,
                a + (b - a) * 0.75,
                b,
            )
        )
    return sorted(ts)
