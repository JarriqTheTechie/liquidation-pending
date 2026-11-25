"""In-place acting and foot/hand IK for Indigo Quay. Distances use metres."""

import itertools
from functools import lru_cache
from math import cos, hypot, pi, sin, sqrt, tau

from engine.example.stormbell.source_assets.cast_costume import bones_for
from engine.example.stormbell.source_assets.cast_mesh import (
    V,
    add,
    dot,
    mix,
    mul,
    sub,
    unit,
)
from engine.example.stormbell.source_assets.cast_motion import (
    IDENTITY,
    Beat,
    Q,
    angles,
    arc,
    inverse,
    product,
    rot,
)

from .cast_wardrobe import Person

DURATIONS = {
    "Idle": 2.4,
    "Walk": 1.05,
    "Run": 0.76,
    "Light1": 0.82,
    "Light2": 0.95,
    "Heavy": 1.38,
    "Guard": 1.6,
    "Parry": 0.63,
    "Dodge": 0.7,
    "Hit": 0.47,
    "Fall": 1.3,
    "Surrender": 2.1,
    "Work": 3.6,
}
CONTACTS = {
    "Light1": (0.31, 0.46),
    "Light2": (0.36, 0.53),
    "Heavy": (0.65, 0.87),
    "Parry": (0.09, 0.25),
}
PEACEFUL = ("Idle", "Walk", "Run", "Work", "Surrender")
REST = Beat((0.273, 1.027, 0.193), (20, 18, -16), (3, -7, -3), 0.052, 0.04)
WIND = Beat((0.446, 1.388, 0.017), (93, 18, 39), (-7, 39, -7), 0.107, 0.11)
REACH = Beat((0.091, 1.202, 0.498), (1, 0, -15), (15, -7, -6), 0.122, 0.32)
FOLLOW = Beat((-0.155, 1.125, 0.280), (-91, -6, -39), (12, -36, 5), 0.124, 0.32)
BACK = Beat((-0.175, 1.255, 0.237), (-104, 24, -41), (9, -40, 8), 0.095, 0.33)
RISE = Beat((0.389, 1.438, 0.186), (68, 47, 38), (-4, 32, -8), 0.087, 0.16)
CROWN = Beat((0.162, 1.669, -0.055), (12, 116, 8), (-11, 26, -10), 0.103, 0.86)
SINK = Beat((-0.13, 0.943, 0.316), (-43, -42, -19), (23, -26, 5), 0.170, 0.67)
BRACE = Beat((-0.072, 1.358, 0.268), (62, 58, 41), (4, -19, 2), 0.132, 0.79)
CROUCH = Beat((0.326, 0.876, -0.016), (80, -15, -27), (29, 20, 17), 0.245, 0.02)
FLINCH = Beat((0.39, 1.12, -0.055), (86, -22, 29), (-16, 21, 14), 0.11, 0.07)


@lru_cache
def skeleton(c: Person) -> dict[str, tuple[str, V]]:
    bs = bones_for("courier")
    if c.length:
        bs["BladeBase"] = ("Hand.R", (0.286, 0.834, 0.171))
        bs["BladeTip"] = ("Hand.R", (0.225, 0.834, 0.066 + c.length))
    else:
        del bs["BladeBase"], bs["BladeTip"]
    return bs


def blend(keys: list[tuple[float, Beat]], u: float) -> Beat:
    for (a, x), (b, y) in itertools.pairwise(keys):
        if u <= b:
            p = max(0.0, min(1.0, (u - a) / (b - a)))
            return x.blend(y, p * p * (3.0 - 2.0 * p))
    return keys[-1][1]


def marks(name: str) -> list[float]:
    duration = DURATIONS[name]
    n = max(12, round(duration * (26 if name in CONTACTS else 18)))
    result = {round(duration * i / n, 6) for i in range(n + 1)}
    if name in CONTACTS:
        a, b = CONTACTS[name]
        result.update(
            round(v, 6) for v in (a - 0.023, a, a + 0.50 * (b - a), b, b + 0.04)
        )
    return sorted(result)


def frame(c: Person, name: str, t: float) -> tuple[dict[str, Q], V]:
    u = t / DURATIONS[name]
    wave = sin(tau * u)
    step = name in ("Walk", "Run")
    run = name == "Run"
    battle = bool(c.length) and name not in ("Idle", "Walk", "Run", "Work", "Surrender")
    beat = REST
    if name in ("Light1", "Light2", "Heavy"):
        a, b = CONTACTS[name]
        span = DURATIONS[name]
        wind, end = (
            (CROWN, SINK)
            if name == "Heavy"
            else (BACK, RISE)
            if name == "Light2"
            else (WIND, FOLLOW)
        )
        reach = (
            Beat((0.110, 1.365, 0.469), (0, 2, 8), (17, 0, -5), 0.135, 0.79)
            if name == "Heavy"
            else REACH
        )
        beat = blend(
            [
                (0, REST),
                (0.63 * a, wind),
                (a - 0.022, wind),
                (a + 0.50 * (b - a), reach),
                (b, end),
                (b + 0.18 * (span - b), end),
                (span, REST),
            ],
            t,
        )
    elif name == "Guard":
        beat = REST.blend(BRACE, 0.72 + 0.028 * wave)
    elif name == "Parry":
        beat = blend(
            [(0, REST), (0.09, BRACE), (0.25, BRACE), (0.40, BACK), (0.63, REST)], t
        )
    elif name == "Dodge":
        beat = blend([(0, REST), (0.18, CROUCH), (0.39, CROUCH), (0.7, REST)], t)
    elif name == "Hit":
        beat = blend([(0, REST), (0.09, FLINCH), (0.20, FLINCH), (0.47, REST)], t)
    elif name == "Fall":
        beat = blend([(0, REST), (0.17, FLINCH), (0.63, CROUCH), (1.3, CROUCH)], t)
    lean, yaw, tilt = (
        beat.torso if battle else (1.5 + sin(tau * u) * 0.8, 1.5 * wave, 0.7 * wave)
    )
    if step:
        lean, yaw, tilt = (12 if run else 4), 7 * wave, 1.8 * wave
    if name == "Work":
        lean, yaw, tilt = (4.5 + 3.2 * wave, -6.0 + 8 * wave, 2.0 * cos(tau * u))
    if name == "Surrender":
        lean, yaw, tilt = (-5 + 1.6 * wave, -4.0, 2.0)
    dy = -beat.dip if battle else -0.021 - 0.005 * cos(tau * u)
    if step:
        dy = -0.033 - (0.021 if run else 0.012) * cos(2 * tau * u)
    dx = -0.017 * tilt / 7 if battle else 0.009 * wave
    dz = 0.029 if name in ("Light1", "Light2", "Heavy") else 0.0
    if name == "Dodge":
        dx += 0.085 * sin(pi * u)
    if name == "Fall":
        dx += 0.14 * u
        dy -= 0.49 * u
        dz += 0.12 * u
    offset = (dx, dy, dz)
    e = {
        "Hips": angles(lean * 0.21, yaw * 0.29, tilt * 0.26),
        "Spine": angles(lean * 0.30, yaw * 0.37, tilt * 0.32),
        "Chest": angles(lean * 0.49, yaw * 0.34, tilt * 0.42),
        "Neck": angles(-lean * 0.40, -yaw * 0.45, -tilt * 0.36),
        "Head": angles(
            -lean * 0.36, -yaw * 0.38 + (3.2 * wave if not battle else 0), -tilt * 0.3
        ),
        "Tail": angles(wave * 5 + lean * 0.24, -yaw * 0.36, 4 * wave),
        "TailTip": angles(6 + 7 * wave, -yaw * 0.22, 4 * wave),
    }
    if name == "Fall":
        e["Hips"] = angles(-79 * u, yaw * 0.16, -32 * u)
    for sign, side in ((1, "R"), (-1, "L")):
        e[f"Sash.{side}"] = angles(
            4 + lean * 0.48 + (12 if run else 4) * wave,
            sign * yaw * 0.35,
            sign * (6 + 4 * wave),
        )
        e[f"Mantle.{side}"] = angles(
            3 + lean * 0.18 + (10 if run else 3) * wave,
            yaw * 0.15,
            sign * (4 + 3 * wave),
        )
    bones = skeleton(c)

    def space(bone: str) -> tuple[V, Q]:
        parent, p = bones[bone]
        if not parent:
            return add(p, offset), e.get(bone, IDENTITY)
        orig, q = space(parent)
        return add(orig, rot(q, sub(p, bones[parent][1]))), product(
            q, e.get(bone, IDENTITY)
        )

    def limb(
        first: str, second: str, tip: str, target: V, pole: V, orientation: Q
    ) -> None:
        root, _ = space(first)
        qp = space(bones[first][0])[1]
        upper = sub(bones[second][1], bones[first][1])
        lower = sub(bones[tip][1], bones[second][1])
        d = unit(sub(target, root))
        a, b = hypot(*upper), hypot(*lower)
        reach = min(a + b - 0.0001, max(abs(a - b) + 0.0001, hypot(*sub(target, root))))
        along = (a * a - b * b + reach * reach) / (2 * reach)
        ortho = unit(sub(pole, mul(d, dot(pole, d))))
        mid = add(
            root,
            add(mul(d, along), mul(ortho, sqrt(max(0.000001, a * a - along * along)))),
        )
        qa = arc(upper, sub(mid, root))
        qb = arc(lower, sub(add(root, mul(d, reach)), mid))
        e[first] = product(inverse(qp), qa)
        e[second] = product(inverse(qa), qb)
        e[tip] = product(inverse(qb), orientation)

    for sign, side in ((1, "R"), (-1, "L")):
        phase = tau * u + (0 if sign == 1 else pi)
        stride = (
            sin(phase) * (0.26 if run else 0.17)
            if step
            else sign * (0.082 if battle else 0.029)
        )
        lift = ((0.12 if run else 0.053) * max(0.0, cos(phase)) ** 2) if step else 0.0
        if name != "Fall":
            limb(
                f"Hip.{side}",
                f"Knee.{side}",
                f"Foot.{side}",
                (
                    sign * (0.150 + (0.04 if battle else 0.004)),
                    0.116 + lift,
                    -0.014 + stride,
                ),
                (0.10 * sign, 0, 1.0),
                angles((10 * max(0.0, sin(phase)) if step else 0), sign * 6, 0),
            )
        if name in ("Idle", "Walk", "Run"):
            # Shoulder swing is independent of the wrist. The elbow hinge folds in
            # the fore/aft plane as on a relaxed walker, instead of flaring sideward.
            shoulder_pitch = (
                (2.0 + 2.3 * cos(phase))
                if not step
                else ((14.0 if run else 5.0) + (34.0 if run else 18.0) * sin(phase))
            )
            elbow_bend = (
                (11.0 + 1.5 * cos(phase))
                if not step
                else ((57.0 if run else 14.0) + (11.0 if run else 6.0) * cos(phase))
            )
            e[f"Shoulder.{side}"] = angles(
                shoulder_pitch, sign * -2.0, sign * (1.7 + 1.3 * cos(phase))
            )
            e[f"Elbow.{side}"] = angles(-elbow_bend, sign * 2.0, sign * 0.8)
            e[f"Hand.{side}"] = angles(
                8.0 if not run else 0.0, sign * -5.0, sign * -3.0
            )
            if c.length and sign > 0:
                # The facing of a lowered sword stays clear of his leading foot.
                e["Hand.R"] = product(e["Hand.R"], angles(33.0, 25.0, 4.0))
            continue
        if battle:
            wrist = angles(-beat.aim[1], beat.aim[0], beat.aim[2])
            target = beat.hand
            if sign < 0:
                target = mix(
                    (-0.273, 1.107, 0.182),
                    add(beat.hand, rot(wrist, (0, -0.01, -0.103))),
                    beat.brace,
                )
                wrist = angles(-20, -29, 22)
        else:
            target = (
                sign * (0.247 + 0.008 * cos(phase)),
                0.881 + 0.007 * sin(phase),
                0.050 + 0.014 * sin(phase),
            )
            wrist = angles(-7, sign * 9, sign * -5)
            if name == "Work":
                if c.gear == "basket":
                    target = (sign * 0.174, 1.268 + 0.013 * cos(phase), 0.135)
                elif c.gear in ("apron", "ribbons", "vest"):
                    target = (
                        sign * (0.143 + 0.068 * sin(phase)),
                        1.078 + 0.048 * cos(phase),
                        0.285 + 0.072 * sin(phase),
                    )
                else:
                    target = (
                        sign * 0.184,
                        1.156 + 0.07 * cos(phase),
                        0.144 + 0.085 * sin(phase),
                    )
                wrist = angles(-35, sign * -14, sign * 11)
            if name == "Surrender":
                k = min(1.0, u / 0.31)
                k = k * k * (3 - 2 * k)
                target = mix(target, (sign * 0.343, 1.594 + 0.010 * wave, 0.135), k)
                wrist = angles(-72 * k, sign * 11, sign * 20 * k)
        limb(
            f"Shoulder.{side}",
            f"Elbow.{side}",
            f"Hand.{side}",
            target,
            (0.83 * sign, -0.32, -0.64) if battle else (0.12 * sign, -0.29, -0.98),
            wrist,
        )
    return e, offset
