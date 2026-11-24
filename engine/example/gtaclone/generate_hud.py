"""Rasterize the bundled Barlow outlines into the Port Calder HUD atlas."""

import json
import math
import struct
import zlib
from itertools import pairwise
from pathlib import Path

# Each glyph occupies one 64 px cell. The baseline is at y=48; at 50 pixels
# per em the font's capital height is 35 px. The rest is padding for descenders.
CELL = 64
EM = 50
COLUMNS = 16
ROWS = 6
ORIGIN = 6
BASELINE = 48
CAP_TOP = 13
SAMPLES = 4


def _raster(contours: list[list[list[int]]]) -> list[float]:
    """Even-odd scan conversion with four subrows and analytic horizontal coverage."""
    coverage = [0.] * (CELL * CELL)
    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for contour in contours:
        points = [(ORIGIN + x * EM / 1000, BASELINE - y * EM / 1000) for x, y in contour]
        edges.extend((a, b) for a, b in pairwise([*points, points[0]]) if a[1] != b[1])
    for row in range(CELL):
        for sample in range(SAMPLES):
            scan = row + (sample + .5) / SAMPLES
            crossings = sorted(x0 + (scan - y0) * (x1 - x0) / (y1 - y0)
                               for (x0, y0), (x1, y1) in edges if min(y0, y1) <= scan < max(y0, y1))
            for left, right in zip(crossings[::2], crossings[1::2]):
                for x in range(max(0, int(left)), min(CELL, math.ceil(right))):
                    coverage[row * CELL + x] += (min(x + 1., right) - max(x, left)) / SAMPLES
    return coverage


def generate_hud_type(output_dir: Path) -> None:
    inputs = Path(__file__).with_name("third_party")
    glyphs = json.loads((inputs / "hud-outlines.json").read_text(encoding="utf-8"))
    width, height = CELL * COLUMNS, CELL * ROWS
    stride = 1 + width * 4
    pixels = bytearray(stride * height)
    for cell, (_, _, contours) in enumerate(glyphs):
        coverage = _raster(contours)
        left, top = cell % COLUMNS * CELL, cell // COLUMNS * CELL
        # The engine cuts out transparent texels. Store the antialiased edge
        # against a narrow ink outline so the type reads on sky and dark walls.
        for y in range(2, CELL - 2):
            for x in range(2, CELL - 2):
                i = y * CELL + x
                filled = min(1., coverage[i])
                outline = max(coverage[i + dx + dy * CELL]
                              for dx, dy in ((0, 0), (-2, 0), (2, 0), (0, -2), (0, 2),
                                             (-1, -1), (1, -1), (-1, 1), (1, 1)))
                if outline:
                    shade = round(23 + filled * 232)
                    start = 1 + (top + y) * stride + (left + x) * 4
                    pixels[start:start + 4] = bytes((shade, shade, min(255, shade + 2), round(255 * min(1., outline))))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">2I5B", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels, 9)) + chunk(b"IEND", b"")
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "hud-type.png").write_bytes(png)
    advances = [advance for _, advance, _ in glyphs]
    (output_dir / "hud-type-metrics.json").write_bytes((json.dumps(advances) + "\n").encode())
    license_name = "HUD-TYPE-LICENSE.txt"
    (output_dir / license_name).write_bytes((inputs / license_name).read_bytes())


if __name__ == "__main__":
    generate_hud_type(Path(__file__).with_name("assets"))
