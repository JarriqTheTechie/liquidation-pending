"""Bake the surrounding Alderwatch ranges. Run python -m engine.example.forest.ridge_art."""

from array import array
from math import hypot, sqrt
from pathlib import Path
from random import Random
from struct import pack
from zlib import compress, crc32

from .layout import SUN_DIRECTION

RIDGE_MAP = Path(__file__).with_name("assets") / "ridge-cover.png"


def _clamp(x: float) -> float:
    return min(1.0, max(0.0, x))


def _bake(size: int) -> bytearray:
    from .terrain import _AXIS, height_at, value_noise

    extent = _AXIS[-1]
    step = 2 * extent / (size - 1)
    axis = [i * step - extent for i in range(size)]
    elevation = array("f", (height_at(x, z) for z in axis for x in axis))
    pixels = bytearray(size * size * 3)
    trees = bytearray(size * size)
    haze = bytearray(size * size)
    light = SUN_DIRECTION
    horiz = hypot(light.x, light.z)
    sun_slope = light.y / horiz
    # Sample the heightfield up-sun to find long shadows in cirques and couloirs.
    rays = [
        (round(light.x / horiz * d / step), round(light.z / horiz * d / step), d)
        for d in (3.0, 9.0, 23.0, 46.0)
    ]
    rng = Random(6514)
    for j, z in enumerate(axis):
        row = j * size
        jm, jp = max(0, j - 2) * size, min(size - 1, j + 2) * size
        for i, x in enumerate(axis):
            at = row + i
            y = elevation[at]
            left, right = (
                elevation[row + max(0, i - 2)],
                elevation[row + min(size - 1, i + 2)],
            )
            back, front = elevation[jm + i], elevation[jp + i]
            dx, dz = (right - left) / (4 * step), (front - back) / (4 * step)
            slope = hypot(dx, dz)
            diffuse = max(
                0.0, (light.y - dx * light.x - dz * light.z) / sqrt(1 + slope * slope)
            )
            shadow = 0.0
            for ox, oz, distance in rays:
                ray_x, ray_z = i + ox, j + oz
                if 0 <= ray_x < size and 0 <= ray_z < size:
                    shade = (elevation[ray_z * size + ray_x] - y) / distance - sun_slope
                    shadow = max(shadow, shade)
            shadow = _clamp(shadow * 2.1)
            radius = hypot(x, z)
            # Concave land collects humus while exposed convex shoulders shed soil.
            relief = (
                y
                - (
                    elevation[row + max(0, i - 8)]
                    + elevation[row + min(size - 1, i + 8)]
                    + elevation[max(0, j - 8) * size + i]
                    + elevation[min(size - 1, j + 8) * size + i]
                )
                * 0.25
            )
            macro = value_noise(x * 0.031 + 45.0, z * 0.031)
            soil = value_noise(x * 0.092 + macro * 0.74, z * 0.105 + 21.0)
            chips = value_noise(x * 0.25 + 11.0, z * 0.32 - 29.0)
            soil_depth = (
                37.0 - y * 0.57 - slope * 35.0 - 1.9 * relief + 13 * macro + 9 * soil
            )
            cover = _clamp(0.49 + soil_depth * 0.050)
            stone = 1.0 - cover
            joints = abs(
                value_noise(
                    x * 0.095 + 0.04 * y + macro * 0.71, z * 0.063 + 15.0 + 0.029 * y
                )
            )
            crack = max(0.0, 1.0 - joints * 12.0) * _clamp(0.55 + chips)
            mineral = max(0.0, 1.0 - abs(soil - 0.27 - 0.13 * macro) * 9.0)
            talus = _clamp(0.32 - relief * 0.18 + soil * 0.45)
            rock_grain = (
                23 * soil
                + 15 * chips
                + 15 * talus
                - 37 * crack
                + 17 * mineral
                + rng.uniform(-6.0, 6.0)
            )
            stone_r, stone_g, stone_b = (
                168 + rock_grain,
                164 + rock_grain,
                147 + rock_grain,
            )
            earth = 12 * macro + 16 * soil + 7 * chips
            grass = _clamp(0.55 + 0.55 * soil + 0.31 * macro)
            forest_r, forest_g, forest_b = (
                57 + 24 * grass + earth,
                76 + 24 * grass + earth,
                59 + 11 * grass + earth,
            )
            r = forest_r + (stone_r - forest_r) * stone
            g = forest_g + (stone_g - forest_g) * stone
            b = forest_b + (stone_b - forest_b) * stone
            exposure = 0.68 + 0.51 * diffuse - 0.21 * shadow
            r, g, b = r * exposure, g * exposure, b * (exposure + 0.055 * shadow)
            mist = 0.14 * _clamp((radius - 76.0) / 90.0) + 0.31 * _clamp(
                (radius - 172.0) / 155.0
            )
            mist += 0.055 * _clamp((18.0 - y) / 23.0) * _clamp((radius - 80.0) / 65.0)
            r += (163.0 - r) * mist
            g += (182.0 - g) * mist
            b += (193.0 - b) * mist
            # Feather into the forest-floor tint at the border between meshes.
            blend = _clamp((max(abs(x), abs(z)) - 65.0) / 12.0)
            r, g, b = (
                67 + (r - 67) * blend,
                68 + (g - 68) * blend,
                43 + (b - 43) * blend,
            )
            k = at * 3
            pixels[k : k + 3] = bytes((round(r), round(g), round(b)))
            trees[at] = round(255 * cover)
            haze[at] = round(mist * 255)

    # Crown highlights and their tiny downslope shadows break up the wooded
    # flanks. Each crown's position is unique in the world-space texture.
    for _ in range(round(123000 * (size / 1024) ** 2)):
        i, j = rng.randrange(4, size - 4), rng.randrange(4, size - 4)
        at = j * size + i
        if rng.randrange(255) >= trees[at]:
            continue
        crown = rng.uniform(0.9, 2.6) * size / 1024
        d = max(1, round(crown))
        contrast = (1.0 - haze[at] / 255.0) * 0.88
        for dy in range(-d, d + 1):
            for dx in range(-d, d + 1):
                h = 1.0 - (dx * dx + dy * dy * 0.87) / (crown * crown)
                if h <= 0:
                    continue
                k = ((j + dy) * size + i + dx) * 3
                strength = contrast * h
                shadow_at = ((j + dy - 1) * size + i + dx + 1) * 3
                for band in range(3):
                    pixels[shadow_at + band] = round(
                        pixels[shadow_at + band] * (1.0 - 0.16 * strength)
                    )
                lighting = (-dx + dy) / max(1, d)
                for band, shift in enumerate((-8.0, -2.0, -6.0)):
                    pixels[k + band] = max(
                        0,
                        min(
                            255,
                            round(
                                pixels[k + band] + (shift + 14.0 * lighting) * strength
                            ),
                        ),
                    )
    return pixels


def _chunk(name: bytes, data: bytes) -> bytes:
    return (
        pack(">I", len(data))
        + name
        + data
        + pack(">I", crc32(name + data) & 0xFFFFFFFF)
    )


def main() -> None:
    size = 1024
    pixels = _bake(size)
    rows = b"".join(
        b"\0" + pixels[y * size * 3 : (y + 1) * size * 3] for y in range(size)
    )
    header = pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    RIDGE_MAP.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", compress(rows, 9))
        + _chunk(b"IEND", b"")
    )
    print(f"{RIDGE_MAP.name}: {size} x {size}, {RIDGE_MAP.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
