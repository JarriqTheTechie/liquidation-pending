"""Synthesize Alderwatch's original woodland loop and field cassette recorder cue."""

from __future__ import annotations

import argparse
import sys
import wave
from array import array
from math import cos, exp, pi, sin, sqrt, tau
from pathlib import Path
from random import Random

RATE = 24_000
WOODS_SECONDS = 18.0
RECORDER_SECONDS = 0.53
STATION_SECONDS = (2.30, 2.15, 2.45)


def _wind(count: int) -> array[float]:
    rng = Random(30498)
    samples = array("f")
    air = bass = leaf_l = body_l = leaf_r = body_r = 0.0
    warmup = RATE // 4
    for i in range(-warmup, count):
        # Turbulent air is shared across the stereo field. Nearer leaves move independently.
        white = rng.uniform(-1.0, 1.0)
        air += 0.046 * (white - air)
        bass += 0.009 * (white - bass)
        white_l, white_r = rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0)
        leaf_l += 0.45 * (white_l - leaf_l)
        leaf_r += 0.45 * (white_r - leaf_r)
        body_l += 0.059 * (white_l - body_l)
        body_r += 0.059 * (white_r - body_r)
        if i < 0:
            continue
        t = tau * i / (RATE * WOODS_SECONDS)
        gust = (
            0.63
            + 0.22 * sin(2 * t - 0.8)
            + 0.11 * sin(5 * t + 2.1)
            + 0.04 * cos(11 * t)
        )
        sway = 0.12 * sin(t + 1.3)
        wind = (0.24 * air + 0.23 * bass) * (0.72 + 0.45 * gust)
        samples.extend(
            (
                wind + (0.052 + 0.076 * gust + 0.018 * sway) * (leaf_l - 0.63 * body_l),
                wind + (0.052 + 0.076 * gust - 0.018 * sway) * (leaf_r - 0.63 * body_r),
            )
        )
    return samples


def _mix_note(
    samples: array[float],
    start: float,
    duration: float,
    first_hz: float,
    last_hz: float,
    volume: float,
    pan: float,
    voice: str,
    rng: Random,
) -> None:
    onset = round(start * RATE)
    n = round(duration * RATE)
    jitter = rng.uniform(0.0, tau)
    left, right = sqrt((1 - pan) / 2), sqrt((1 + pan) / 2)
    phase = 0.0
    damp = 0.0
    for i in range(n):
        u = i / n
        t = i / RATE
        bend = first_hz + (last_hz - first_hz) * u
        if voice == "wren":
            bend += 168 * sin(pi * u) + 52 * sin(tau * 61 * t + jitter)
            shape = 0.79 + 0.21 * sin(tau * 74 * t + jitter)
            harmonic = 0.16
        elif voice == "thrush":
            bend += 97 * sin(pi * u) + 11 * sin(tau * 22 * t + jitter)
            shape = 0.85 + 0.15 * sin(tau * 11 * t + jitter)
            harmonic = 0.12
        elif voice == "nuthatch":
            bend += 192 * sin(pi * u) + 32 * sin(tau * 32 * t)
            shape = 0.80 + 0.20 * cos(tau * 52 * t)
            harmonic = 0.37
        elif voice == "chickadee":
            bend -= 86 * sin(pi * u)
            shape = 0.95 + 0.05 * sin(tau * 16 * t + jitter)
            harmonic = 0.075
        else:
            bend += 250 * sin(pi * u) + 21 * sin(tau * 18 * t + jitter)
            shape = 0.88 + 0.12 * cos(tau * 35 * t)
            harmonic = 0.22
        phase += tau * bend / RATE
        onset_gate = min(1.0, i / (RATE * 0.015))
        envelope = sin(pi * u) ** 0.69 * onset_gate
        call = (
            volume
            * envelope
            * shape
            * (
                sin(phase)
                + harmonic * sin(2 * phase + 0.29)
                + 0.4 * harmonic * sin(3 * phase - 0.83)
            )
        )
        index = 2 * (onset + i)
        samples[index] += call * left
        samples[index + 1] += call * right
        # Two quiet diffuse reflections, band-limited by the canopy.
        damp += 0.18 * (call - damp)
        early, late = index + 2 * 1327, index + 2 * 2981
        if late + 1 < len(samples):
            samples[early] += 0.19 * damp * right
            samples[early + 1] += 0.14 * damp * left
            samples[late] += 0.079 * damp * left
            samples[late + 1] += 0.092 * damp * right


def _birds(samples: array[float]) -> None:
    rng = Random(6450)
    # A slow fluted introduction, a curling chain of shorter syllables, and open air between phrases.
    for start, shift, pan, level in (
        (1.26, 1.0, -0.58, 0.224),
        (11.35, 0.89, -0.37, 0.144),
    ):
        phrase = (
            (0.0, 0.37, 1530, 1740),
            (0.47, 0.13, 2180, 2790),
            (0.64, 0.13, 2740, 2120),
            (0.82, 0.105, 2580, 3020),
            (0.96, 0.21, 2230, 1970),
        )
        for delay, length, low, high in phrase:
            _mix_note(
                samples,
                start + delay,
                length,
                low * shift,
                high * shift,
                level * rng.uniform(0.72, 1.0),
                pan + rng.uniform(-0.04, 0.04),
                "thrush",
                rng,
            )
    for start, pitch in ((5.40, 1.0), (5.75, 0.97), (6.18, 0.93)):
        _mix_note(
            samples,
            start,
            0.138,
            1120 * pitch,
            1520 * pitch,
            0.112,
            0.62,
            "nuthatch",
            rng,
        )
    for start, shift, pan in ((7.78, 1.0, 0.39), (15.00, 1.08, 0.70)):
        _mix_note(
            samples,
            start,
            0.29,
            3330 * shift,
            3090 * shift,
            0.131,
            pan,
            "chickadee",
            rng,
        )
        _mix_note(
            samples,
            start + 0.37,
            0.39,
            2670 * shift,
            2550 * shift,
            0.113,
            pan,
            "chickadee",
            rng,
        )
    for start, hz in ((3.69, 1880), (3.88, 2040), (13.56, 1950)):
        _mix_note(samples, start, 0.093, hz, hz * 0.73, 0.073, -0.82, "robin", rng)


def _litter(samples: array[float]) -> None:
    """Brief broadband scuffs made by leaves rubbing in the louder gusts."""
    rng = Random(81205)
    for start, pan in (
        (2.88, -0.72),
        (4.18, -0.65),
        (9.50, 0.62),
        (12.46, 0.75),
        (16.60, -0.56),
    ):
        for _ in range(9):
            offset = 2 * round((start + rng.uniform(0.0, 0.43)) * RATE)
            length = rng.uniform(0.02, 0.093)
            n = round(length * RATE)
            amp = rng.uniform(0.013, 0.037)
            state = 0.0
            for i in range(n):
                noise = rng.uniform(-1.0, 1.0)
                state += 0.27 * (noise - state)
                env = sin(pi * i / n) ** 1.6
                value = (noise - state) * env * amp
                samples[offset + 2 * i] += value * (0.7 - 0.3 * pan)
                samples[offset + 2 * i + 1] += value * (0.7 + 0.3 * pan)


def _woods() -> array[float]:
    count = round(WOODS_SECONDS * RATE)
    overlap = round(0.85 * RATE)
    samples = _wind(count + overlap)
    _birds(samples)
    _litter(samples)
    # At frame zero we hear frame count; its immediate predecessor is still at the end.
    for i in range(overlap):
        a = i / (overlap - 1) * pi / 2
        for channel in (0, 1):
            j = i * 2 + channel
            samples[j] = samples[j] * sin(a) + samples[count * 2 + j] * cos(a)
    del samples[count * 2 :]
    return samples


def _recorder() -> array[float]:
    samples = array("f")
    rng = Random(1661)
    for i in range(round(RECORDER_SECONDS * RATE)):
        t = i / RATE
        v = 0.0
        if t < 0.026:
            v = 0.105 * exp(-t * 225) * sin(tau * 225 * t) + 0.055 * exp(
                -t * 250
            ) * rng.uniform(-1.0, 1.0)
        for start, hz, length, amp in (
            (0.035, 880.0, 0.115, 0.203),
            (0.159, 1174.66, 0.248, 0.212),
        ):
            dt = t - start
            if 0 <= dt < length:
                env = (
                    min(1.0, dt / 0.008)
                    * exp(-9 * dt)
                    * min(1.0, (length - dt) / 0.032)
                )
                v += amp * env * (sin(tau * hz * dt) + 0.11 * sin(tau * 2 * hz * dt))
        samples.extend((v, v))
    return samples


def _station(station: int) -> array[float]:
    count = round(STATION_SECONDS[station - 1] * RATE)
    samples = _wind(count)
    for i in range(count):
        fade = min(1.0, i / (RATE * 0.075), (count - 1 - i) / (RATE * 0.14))
        samples[2 * i] *= 0.54 * fade
        samples[2 * i + 1] *= 0.54 * fade
    rng = Random(4178 + station)
    if station == 1:
        # Winter wren. Rapid groups of high sliding notes change register during the phrase.
        start = 0.15
        for cluster, number in enumerate((3, 5, 4, 5, 4)):
            for j in range(number):
                hz = (3700, 4310, 3200, 4630, 3850)[cluster] + 175 * sin(j * 2.3)
                sweep = (640, -830, 1100, -810, 670)[cluster]
                length = rng.uniform(0.044, 0.087)
                _mix_note(
                    samples,
                    start,
                    length,
                    hz,
                    hz + sweep,
                    rng.uniform(0.175, 0.234),
                    -0.28,
                    "wren",
                    rng,
                )
                start += length + rng.uniform(0.005, 0.025)
            start += 0.046
    elif station == 2:
        # Mountain chickadee. Three increasingly low, clear whistles, then a shorter reply.
        for start, length, low, high in (
            (0.14, 0.27, 3360, 3110),
            (0.50, 0.30, 2900, 2840),
            (0.85, 0.26, 2640, 2500),
            (1.35, 0.20, 3100, 3000),
            (1.62, 0.26, 2590, 2470),
        ):
            _mix_note(samples, start, length, low, high, 0.218, 0.22, "chickadee", rng)
    else:
        # Hermit thrush. An isolated flute note resolves into a rippling higher answer.
        for start, length, low, high, level in (
            (0.15, 0.57, 1640, 1670, 0.25),
            (0.85, 0.20, 2510, 3230, 0.21),
            (1.09, 0.13, 3170, 2630, 0.22),
            (1.24, 0.17, 2900, 3440, 0.18),
            (1.43, 0.13, 2920, 2400, 0.21),
            (1.59, 0.23, 2210, 2000, 0.17),
            (1.87, 0.22, 2670, 2480, 0.13),
        ):
            _mix_note(samples, start, length, low, high, level, -0.43, "thrush", rng)
    return samples


def _write(path: Path, samples: array[float]) -> None:
    pcm = array("h", (round(max(-1.0, min(1.0, sample)) * 32767) for sample in samples))
    if sys.byteorder != "little":
        pcm.byteswap()
    with wave.open(str(path), "wb") as output:
        output.setparams((2, 2, RATE, len(samples) // 2, "NONE", "not compressed"))
        output.writeframes(pcm.tobytes())


def rain_woods() -> array[float]:
    """Light rain on foliage underneath the woodland ambience, in stereo."""
    samples = _woods()
    rng = Random(7694)
    for channel in (0, 1):
        low = drop = 0.0
        for i in range(channel, len(samples), 2):
            noise = rng.uniform(-1, 1)
            low += 0.18 * (noise - low)
            drop *= 0.975
            if rng.random() < 0.0018:
                drop = rng.uniform(0.025, 0.11)
            samples[i] = 0.67 * samples[i] + 0.095 * low + (0.04 + drop) * (noise - low)
    return samples


def generate(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    _write(output / "woods.wav", _woods())
    _write(output / "rain-woods.wav", rain_woods())
    _write(output / "recorder.wav", _recorder())
    for station in range(1, 4):
        _write(output / f"station{station}.wav", _station(station))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).with_name("assets")
    )
    generate(parser.parse_args().output)
