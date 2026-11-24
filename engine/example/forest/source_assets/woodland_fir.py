"""Raised branch pads and hanging shoots on mature and regenerating Douglas-fir."""

from collections.abc import Callable
from math import cos, pi, sin, tau
from random import Random

from engine.geometry import MeshData, Position

from .wilderness_mesh import UP, direction, shade, spray, tube


def _branch(
    wood: MeshData,
    foliage: MeshData,
    origin: Position,
    stem: float,
    angle: float,
    length: float,
    rank: float,
    seed: int,
    lod: int,
) -> None:
    r = Random(seed)
    heading = direction(angle)
    across = direction(angle + pi / 2)
    sweep = r.uniform(-0.25, 0.25)
    dip = r.uniform(0.07, 0.20) * (1.0 - 0.33 * rank)
    rise = r.uniform(-0.035, 0.18) + 0.53 * max(0, (rank - 0.68) / 0.32)

    def rail(t: float) -> Position:
        return (
            origin
            + heading.scaled(length * t)
            + across.scaled(sweep * length * t * t)
            + UP.scaled(length * (rise * t - dip * sin(pi * t)))
        )

    if not lod or seed % 3 == 0:
        tube(
            wood,
            [(rail(0), stem), (rail(0.48), stem * 0.48), (rail(1), stem * 0.044)],
            "fir_bark",
            6 if not lod else 3,
            grain_m=4.5,
        )
    # Shoots start on the outer half of old bare wood. Several face down or
    # nearly sideways along each pad, with much smaller sprays at the live edge.
    fingers = (4 if length > 2.1 else 3) if not lod else 2
    for side in (-1, 1):
        for k in range(fingers):
            fork = Random(seed + side * 1103 + k * 3121)
            t = 0.24 + 0.59 * (k + fork.uniform(0.08, 0.82)) / fingers
            start = rail(t)
            wing = heading.scaled(fork.uniform(0.38, 0.63)) + across.scaled(
                side * fork.uniform(0.44, 0.79)
            )
            reach = length * (0.68 - 0.28 * t) * fork.uniform(0.82, 1.17)
            # Turn a few tips inwards or down. This breaks the repeated outline
            # of flat outward-facing texture fans when viewed parallel to a tier.
            hanging = fork.uniform(0.33, 0.76) * (1.03 - 0.36 * rank)
            drape = wing.scaled(reach) - UP.scaled(reach * hanging)
            elbow = (
                start + wing.scaled(reach * 0.59) - UP.scaled(hanging * reach * 0.37)
            )
            tip = start + drape
            tint = shade(fork.uniform(0.74, 0.92), 1.015)
            if not lod:
                tube(
                    wood,
                    [(start, stem * 0.23), (elbow, stem * 0.079), (tip, stem * 0.012)],
                    "fir_bark",
                    4,
                    grain_m=6,
                )
            spray(
                foliage,
                start,
                drape,
                reach * (0.49 if lod else 0.33),
                "fir_bough",
                tint,
                roll=side * fork.uniform(0.78, 1.14),
                bend=reach * 0.14,
                segments=1 if lod else 2,
                folded=not lod,
            )
            if not lod or (k == 0 and (seed + side) % 3 != 0):
                terminal = wing.scaled(reach * 0.83) + UP.scaled(
                    reach * fork.uniform(-0.15, 0.35)
                )
                spray(
                    foliage,
                    start + heading.scaled(0.07 * length),
                    terminal,
                    reach * (0.44 if lod else 0.38),
                    "fir_bough",
                    shade(fork.uniform(0.86, 0.99)),
                    roll=side * fork.uniform(0.06, 0.48),
                    bend=0.13 * reach,
                    segments=1 if lod else 2,
                    folded=False,
                )
            if not lod:
                for tip_side in (-1, 1):
                    end = wing.scaled(reach * 0.63) + across.scaled(
                        tip_side * reach * 0.36
                    )
                    end -= UP.scaled(reach * fork.uniform(0.13, 0.59))
                    spray(
                        foliage,
                        elbow,
                        end,
                        reach * fork.uniform(0.15, 0.23),
                        "fir_spray",
                        shade(fork.uniform(0.79, 1)),
                        roll=side * fork.uniform(-1.08, 1.08),
                        bend=0.08 * reach,
                        segments=2,
                    )
    spray(
        foliage,
        rail(0.70),
        rail(1.07) - rail(0.70),
        0.166 * length,
        "fir_bough",
        shade(0.95),
        roll=r.uniform(-0.66, 0.66),
        segments=1 if lod else 2,
        folded=not lod,
    )


def fir_pads(
    wood: MeshData,
    foliage: MeshData,
    height: float,
    radius: float,
    axis: Callable[[float], Position],
    *,
    young: bool,
    lod: int,
) -> None:
    """Place pad groups around openings, with age-related differences in the live crown."""
    levels = (
        (0.13, 0.22, 0.31, 0.39, 0.46, 0.55, 0.62, 0.70, 0.78, 0.86, 0.93, 0.982)
        if young
        else (0.315, 0.391, 0.46, 0.545, 0.61, 0.695, 0.76, 0.80, 0.875, 0.922, 0.979)
    )
    seed = 57203 if young else 18461
    if lod or young:
        # Old scars and dead knobs interrupt the bole below the live crown.
        for k in range(4 if young else 7):
            r = Random(seed + 93 * k)
            rank = (k + 0.4) / (4 if young else 7)
            p = axis(0.06 + rank * (levels[0] - 0.03))
            d = direction(r.random() * tau)
            reach = height * r.uniform(0.010, 0.031) * (0.58 + rank * 0.6)
            tube(
                wood,
                [
                    (p, radius * (0.071 + rank * 0.076)),
                    (p + d.scaled(reach) + UP.scaled(reach * 0.15), radius * 0.026),
                ],
                "silverwood",
                3 if lod else 5,
                cap="endgrain",
            )
    for j, f in enumerate(levels):
        layer = Random(seed + 1597 * j)
        around = (
            layer.choice((4, 4, 5, 5, 6)) if young else layer.choice((3, 4, 4, 5, 6))
        )
        pivot = j * 2.04 + layer.uniform(-0.53, 0.53)
        span = height * (
            (0.225 if young else 0.168)
            * (1 - (f - levels[0]) / (1 - levels[0])) ** 0.65
            + 0.006
        )
        lee = cos(pivot - 0.6)
        for k in range(around):
            branch_seed = seed + 4067 * j + 811 * k
            r = Random(branch_seed)
            theta = pivot + tau * (k + r.uniform(-0.23, 0.23)) / around
            # Long-lived branches occupy the lee, interspersed with missing
            # limbs and foreshortened pads where neighboring trees shaded them.
            if (
                j % 4 != 1
                and k == around - 1
                and j < 8
                and ((not young and lee > 0.05) or (young and lee > 0.77))
            ):
                continue
            root = axis(f + r.uniform(-0.014, 0.015))
            length = span * r.uniform(0.71, 1.16) * (1 + 0.20 * cos(theta - 0.45))
            if j % 4 == 2 and cos(theta + 0.91) > 0.1:
                length *= 0.65 if young else 0.53
            _branch(
                wood,
                foliage,
                root,
                radius * (0.19 - 0.13 * f),
                theta,
                length,
                f,
                branch_seed,
                lod,
            )
    # Staggered shoots of recent growth partly cover the upper stem. A few
    # rise through the gap between major pads or curl across the terminal bud.
    for j in range(15):
        t = j / 14
        angle = j * 2.39 + 0.51 * sin(j)
        run = height * ((0.053 if young else 0.043) * (1 - t) ** 0.72 + 0.006)
        p = axis(0.70 + 0.28 * t)
        for hand in (-1, 1):
            delta = direction(angle + hand * 0.41).scaled(run)
            delta += UP.scaled(run * (0.21 + t * 0.68) + 0.2 * hand * run)
            spray(
                foliage,
                p,
                delta,
                run * (0.43 if hand > 0 else 0.34),
                "fir_bough",
                shade(0.90 + 0.07 * t),
                roll=hand * (0.42 + 0.22 * t),
                segments=1 if lod else 2,
                folded=False,
            )
    for j in range(5):
        a = j * 2.39 + 0.63
        run = height * (0.008 + 0.010 * (j % 2))
        spray(
            foliage,
            axis(0.95 + j * 0.009),
            direction(a).scaled(run) + UP.scaled(run * 0.91),
            run * 0.49,
            "fir_spray",
            shade(0.94),
            roll=0.47 * sin(a),
            segments=1 if lod else 2,
        )
