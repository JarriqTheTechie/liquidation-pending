"""Compose the Stormbell score and foley. NumPy is an offline dependency."""
# mypy: disable-error-code="import-not-found"

import wave
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

RATE = 32000
OUT = Path(__file__).resolve().parents[1] / "assets" / "audio"
TAU = 2 * np.pi


def time(duration: float) -> NDArray[np.float64]:
    return np.arange(round(RATE * duration)) / RATE


def synth(note: int, seconds: float, voice: str) -> NDArray[np.float64]:
    t = time(seconds)
    hz = 440 * 2 ** ((note - 69) / 12)
    phase = TAU * hz * t
    if voice == "flute":
        breath = np.minimum(1, t / 0.22) * np.minimum(1, (seconds - t) / 0.3)
        vib = 0.17 * np.sin(TAU * 4.7 * t) * np.minimum(1, t / 0.35)
        return (
            0.82 * np.sin(phase + vib)
            + 0.11 * np.sin(2 * phase + vib)
            + 0.06 * np.sin(3 * phase)
        ) * breath
    if voice == "drum":
        return np.sin(TAU * (hz * t + 2.1 * (1 - np.exp(-t * 24)))) * np.exp(
            -6 * t
        ) + 0.14 * np.sin(phase * 2.8) * np.exp(-33 * t)
    if voice == "pad":
        env = np.sin(np.pi * t / seconds) ** 1.3
        return env * (
            0.54 * np.sin(phase)
            + 0.29 * np.sin(phase * 1.002)
            + 0.17 * np.sin(phase * 0.997)
        )
    return np.minimum(1, t / 0.005) * sum(
        np.sin(phase * ratio) * w * np.exp(-t * rate)
        for ratio, w, rate in (
            (1, 0.64, 2.4),
            (2, 0.20, 3.5),
            (3.005, 0.14, 5.5),
            (5.012, 0.08, 8),
        )
    )


def score(boss: bool) -> NDArray[np.float64]:
    beat = 0.46 if boss else 0.66
    bars = 12
    limit = bars * 4 * beat
    mix = np.zeros((round(limit * RATE), 2))

    def add(
        start: float, note: int, length: float, voice: str, level: float, pan: float
    ) -> None:
        part = synth(note, length, voice) * level
        i = round(start * RATE)
        # Circular tails keep the music seamless as the motif returns.
        for delay, gain in ((0, 1), (0.162, 0.18), (0.317, 0.09)):
            at = (i + round(delay * RATE)) % len(mix)
            sig = np.column_stack((part * np.sqrt(1 - pan), part * np.sqrt(pan))) * gain
            n = min(len(part), len(mix) - at)
            mix[at : at + n] += sig[:n]
            if n < len(part):
                mix[: len(part) - n] += sig[n:]

    roots = (50, 46, 48, 50, 53, 48, 46, 45, 50, 53, 48, 45)
    phrases = ((0, 7, 12, 10), (5, 7, 3, 0), (10, 7, 5, 3), (0, 3, 5, 7))
    for bar, root in enumerate(roots):
        start = bar * 4 * beat
        for interval, pan in ((0, 0.28), (7, 0.73)):
            add(start, root - 12 + interval, 4.4 * beat, "pad", 0.10, pan)
        melody = phrases[bar % 4]
        for i, interval in enumerate(melody):
            if boss or i != 2:
                add(
                    start + (i + 0.10 * (i % 2)) * beat,
                    root + interval,
                    1.9 * beat,
                    "pluck",
                    0.19,
                    0.30 + 0.37 * (i % 2),
                )
        if bar % 3 != 2:
            add(
                start + 0.45 * beat,
                root + 12 + melody[0],
                2.4 * beat,
                "flute",
                0.12,
                0.65,
            )
        if boss:
            for offset, level in ((0, 0.32), (1.5, 0.14), (2, 0.27), (3.5, 0.20)):
                add(
                    start + offset * beat,
                    34 if offset in (0, 2) else 43,
                    0.72,
                    "drum",
                    level,
                    0.48,
                )
    return mix


def foley(name: str, seed: int) -> NDArray[np.float64]:
    durations = {
        "wind": 6.0,
        "rain": 5.0,
        "stone_step": 0.26,
        "wood_step": 0.3,
        "sword_air": 0.38,
        "impact": 0.43,
        "parry": 1.30,
        "break": 1.05,
        "thunder": 2.6,
        "bell": 6.2,
    }
    d = durations[name]
    t = time(d)
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 1, len(t))
    soft = np.convolve(noise, np.ones(28) / 28, mode="same")
    if name in ("wind", "rain"):
        if name == "wind":
            sound = soft * (0.38 + 0.12 * np.sin(TAU * t / d)) + 0.15 * np.sin(
                TAU * 47 * t + 0.5 * np.sin(TAU * t / d)
            )
        else:
            sound = noise * 0.052 + soft * 0.14
            for _ in range(380):
                i = rng.integers(0, len(t) - 1200)
                u = np.arange(1200) / RATE
                sound[i : i + 1200] += (
                    0.04 * np.sin(TAU * rng.uniform(1500, 3900) * u) * np.exp(-u * 200)
                )
        seam = round(RATE * 0.14)
        sound[:seam] = (
            np.linspace(0, 1, seam) * sound[:seam]
            + np.linspace(1, 0, seam) * sound[-seam:]
        )
        return sound[:-seam]
    if name in ("stone_step", "wood_step"):
        body = 135 if name == "stone_step" else 198
        sound = 0.5 * np.sin(TAU * body * t) * np.exp(-t * 36) + noise * 0.21 * np.exp(
            -t * 42
        )
        sound += 0.25 * soft * np.exp(-abs(t - 0.069) * 32)
    elif name == "sword_air":
        sound = (0.66 * soft + 0.16 * noise) * np.exp(-(((t - 0.155) / 0.064) ** 2))
    elif name == "thunder":
        sound = (
            (soft + 0.49 * np.sin(TAU * (39 * t + 1.3 * np.sin(t * 3))))
            * np.exp(-1.8 * t)
            * np.minimum(1, t / 0.055)
        )
    elif name == "bell":
        sound = sum(
            a * np.sin(TAU * freq * t) * np.exp(-decay * t)
            for a, freq, decay in (
                (0.44, 115, 0.57),
                (0.25, 231.3, 0.65),
                (0.21, 291.7, 0.82),
                (0.18, 325.1, 1.00),
                (0.13, 476.9, 1.4),
                (0.08, 678, 1.6),
            )
        )
    else:
        freq = {"impact": 162, "parry": 861, "break": 279}[name]
        sound = (noise * 0.30 + soft * 0.37) * np.exp(-t * 48)
        for k, a in ((1, 0.36), (1.48, 0.23), (2.77, 0.14), (4.31, 0.1)):
            sound += (
                a
                * np.sin(TAU * k * freq * t)
                * np.exp(-t * (3 if name == "parry" else 8) * k**0.4)
            )
    return sound * np.minimum(1, t / 0.003) * np.minimum(1, (d - t) / 0.045)


def write(name: str, data: NDArray[np.float64]) -> None:
    if data.ndim == 1:
        data = data[:, None]
    peak = np.max(abs(data))
    pcm = np.asarray(
        np.clip(data / (max(0.80, peak) * 1.13), -1, 1) * 32767, dtype="<i2"
    )
    with wave.open(str(OUT / (name + ".wav")), "wb") as stream:
        stream.setparams((pcm.shape[1], 2, RATE, 0, "NONE", "not compressed"))
        stream.writeframes(pcm.tobytes())


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for boss in (False, True):
        write("guardian_theme" if boss else "ascent_theme", score(boss))
    for i, cue in enumerate(
        (
            "wind",
            "rain",
            "stone_step",
            "wood_step",
            "sword_air",
            "impact",
            "parry",
            "break",
            "thunder",
            "bell",
        )
    ):
        write(cue, foley(cue, 7311 + i))
