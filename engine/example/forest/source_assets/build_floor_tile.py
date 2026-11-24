"""Bake the placeable forest floor. Run python -m engine.example.forest.source_assets.build_floor_tile."""

# NumPy and Pillow are needed only for the optional offline rebuild.
# mypy: disable-error-code="import-not-found"

from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image

type Grid = NDArray[Any]
ROOT = Path(__file__).resolve().parent
SPAN = 5.4
TEXELS = 4096
CELLS = 128
CHUNK = 64


@dataclass
class Surface:
    linear_color: Grid
    height: Grid
    roughness: Grid


def _surface(name: str) -> Surface:
    folder = ROOT / "materials" / name
    with Image.open(folder / "basecolor.png") as img:
        c = np.asarray(img.convert("RGB"), dtype=np.float32) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    with Image.open(folder / "height.png") as img:
        h = np.asarray(img, dtype=np.float32) / 65535
    with Image.open(folder / "roughness.png") as img:
        r = np.asarray(img, dtype=np.float32) / 255
    return Surface(c, h, r)


def _smooth(t: Grid) -> Grid:
    t = np.clip(t, 0, 1)
    return np.asarray(t * t * (3 - 2 * t))


def _noise(u: Grid, v: Grid, lattice: Grid) -> Grid:
    n, m = lattice.shape
    x = (u % 1) * m
    z = (v % 1) * n
    i, j = np.floor(x).astype(np.int32), np.floor(z).astype(np.int32)
    fx, fz = _smooth(x - i), _smooth(z - j)
    ni, nj = (i + 1) % m, (j + 1) % n
    i, j = i % m, j % n
    top = lattice[j, i] * (1 - fx) + lattice[j, ni] * fx
    bottom = lattice[nj, i] * (1 - fx) + lattice[nj, ni] * fx
    return np.asarray(top * (1 - fz) + bottom * fz, dtype=np.float32)


def _sample(grid: Grid, u: Grid, v: Grid) -> Grid:
    """Repeat and bilinearly sample at texel centers, as in the runtime sampler."""
    rows, cols = grid.shape[:2]
    x, z = (u % 1) * cols - 0.5, (v % 1) * rows - 0.5
    i, j = np.floor(x).astype(np.int32), np.floor(z).astype(np.int32)
    fx, fz = (x - i).astype(np.float32), (z - j).astype(np.float32)
    if grid.ndim == 3:
        fx, fz = fx[..., None], fz[..., None]
    ni, nj = (i + 1) % cols, (j + 1) % rows
    i, j = i % cols, j % rows
    top = grid[j, i] * (1 - fx) + grid[j, ni] * fx
    bottom = grid[nj, i] * (1 - fx) + grid[nj, ni] * fx
    return np.asarray(top * (1 - fz) + bottom * fz, dtype=np.float32)


def _bytes(values: Grid) -> Grid:
    return np.clip(np.rint(values * 255), 0, 255).astype(np.uint8)


def _surface_fields() -> tuple[Grid, Grid, Grid]:
    duff, moss = _surface("needle_duff"), _surface("moss_bank")
    albedo = np.empty((TEXELS, TEXELS, 3), dtype=np.uint8)
    roughness = np.empty((TEXELS, TEXELS), dtype=np.uint8)
    relief = np.empty((TEXELS, TEXELS), dtype=np.float32)
    # Every lattice wraps at the border of this tile. The large bands produce
    # soft hummocks, with smaller scattered colonies along their edges.
    rng = np.random.default_rng(901247)
    lattices = [
        rng.random(shape, dtype=np.float32)
        for shape in ((3, 4), (4, 3), (7, 9), (14, 17), (29, 27))
    ]
    coord = (np.arange(TEXELS, dtype=np.float32) + 0.5) / TEXELS
    u = coord[None, :]
    for row in range(0, TEXELS, CHUNK):
        block = slice(row, min(row + CHUNK, TEXELS))
        v = coord[block, None]
        coarse = _noise(u, v, lattices[0])
        cross = _noise(u + 0.211, v + 0.079, lattices[1])
        ridges = _noise(u + 0.055 * cross, v + 0.067 * coarse, lattices[2])
        tuft = _noise(u + 0.031 * ridges, v, lattices[3])
        seed = _noise(u, v + 0.017 * ridges, lattices[4])
        # Integer repeats guarantee matching edges. Turning the moss grain by
        # 90 degrees and varying the sampling phase avoids aligned motifs.
        ud, vd = 5 * u + 0.18 * coarse + 0.09 * ridges, 5 * v + 0.15 * cross
        um, vm = -6 * v + 0.15 * ridges, 6 * u + 0.13 * cross + 0.07 * tuft
        hd, hm = _sample(duff.height, ud, vd), _sample(moss.height, um, vm)
        field = (
            0.53 * coarse
            + 0.24 * ridges
            + 0.15 * cross
            + 0.055 * tuft
            + 0.025 * seed
            + 0.062 * (hm - hd)
        )
        cover = _smooth((field - 0.465) / 0.088)
        wood = _sample(duff.linear_color, ud, vd)
        green = _sample(moss.linear_color, um, vm)
        c = wood + cover[..., None] * (green - wood)
        srgb = np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)
        albedo[block] = _bytes(srgb)
        rd, rm = _sample(duff.roughness, ud, vd), _sample(moss.roughness, um, vm)
        roughness[block] = _bytes(rd + (rm - rd) * cover)
        ground = 0.070 * (cross - 0.5) + 0.037 * (ridges - 0.5) + 0.016 * (tuft - 0.5)
        duff_top = ground + (hd - 0.50) * 0.026
        moss_top = ground + 0.020 + 0.044 * tuft + (hm - 0.45) * 0.047
        relief[block] = duff_top + cover * (moss_top - duff_top)
    return albedo, roughness, relief


def _displacement(relief: Grid) -> tuple[Grid, Grid, Grid]:
    # A vertex samples an area centered at each grid corner. X and Z borders
    # are duplicate vertices; derivatives use neighbors across the periodic edge.
    stride = TEXELS // CELLS
    centered = np.roll(relief, (stride // 2, stride // 2), (0, 1))
    h = centered.reshape(CELLS, stride, CELLS, stride).mean(axis=(1, 3))
    hx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * (CELLS / (2 * SPAN))
    hz = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * (CELLS / (2 * SPAN))
    return h, hx, hz


def _tangent_normals(relief: Grid, hx: Grid, hz: Grid) -> Grid:
    """Project the full heightfield normal into the displaced mesh's tangent frame."""
    out = np.empty((TEXELS, TEXELS, 3), dtype=np.uint8)
    u = (np.arange(TEXELS, dtype=np.float32)[None, :] + 0.5) / TEXELS
    k = TEXELS / (2 * SPAN)
    for row in range(0, TEXELS, CHUNK):
        rows = np.arange(row, min(TEXELS, row + CHUNK))
        v = (rows[:, None].astype(np.float32) + 0.5) / TEXELS
        height = relief[rows]
        full_x = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * k
        full_z = (relief[(rows + 1) % TEXELS] - relief[(rows - 1) % TEXELS]) * k
        # The coarse samples are situated at grid corners, not texel centers.
        gx = _sample(hx, u + 0.5 / CELLS, v + 0.5 / CELLS)
        gz = _sample(hz, u + 0.5 / CELLS, v + 0.5 / CELLS)
        tlen = np.sqrt(1 + gx * gx)
        nlen = np.sqrt(1 + gx * gx + gz * gz)
        t = (gx - full_x) / tlen
        b = (gz + gx * full_x * gz - full_z * (1 + gx * gx)) / (nlen * tlen)
        n = (1 + gx * full_x + gz * full_z) / nlen
        # Fine pigmentation can produce near-vertical slopes from one texel
        # to the next. Roll off that unresolved tail of the frequency range.
        n = np.maximum(0.15, n)
        t, b = t / n, b / n
        correction = 1 / np.sqrt(1 + (t * t + b * b) / (3.2**2))
        t, b = t * correction, b * correction
        norm = 1 / np.sqrt(1 + t * t + b * b)
        out[rows] = _bytes(0.5 + 0.5 * np.stack((t * norm, b * norm, norm), axis=2))
    return out


def _geometry(h: Grid, hx: Grid, hz: Grid) -> tuple[Grid, Grid]:
    g = np.linspace(0, 1, CELLS + 1, dtype=np.float32)
    u, v = np.meshgrid(g, g)
    cols = np.arange(CELLS + 1) % CELLS
    dy, gx, gz = (a[np.ix_(cols, cols)] for a in (h, hx, hz))
    tlen = np.sqrt(1 + gx * gx)
    nlen = np.sqrt(1 + gx * gx + gz * gz)
    one = np.ones_like(u)
    # U increases toward +X and V toward +Z; glTF bitangent sign is -1.
    vertices = np.stack(
        (
            (u - 0.5) * SPAN,
            dy,
            (v - 0.5) * SPAN,
            -gx / nlen,
            one / nlen,
            -gz / nlen,
            one / tlen,
            gx / tlen,
            0 * one,
            -one,
            u,
            v,
        ),
        axis=2,
    ).astype("<f4")
    i, j = np.meshgrid(np.arange(CELLS), np.arange(CELLS))
    a = j * (CELLS + 1) + i
    b = a + CELLS + 1
    indices = np.stack((a, b, a + 1, a + 1, b, b + 1), axis=2).astype("<u2").ravel()
    return vertices, indices


def _jpeg(pixels: Grid, quality: int) -> bytes:
    out = BytesIO()
    Image.fromarray(pixels).save(
        out, "JPEG", quality=quality, subsampling=0, optimize=True
    )
    return out.getvalue()


def _packed_roughness(roughness: Grid) -> bytes:
    r = (
        roughness.reshape(TEXELS // 2, 2, TEXELS // 2, 2)
        .mean(axis=(1, 3))
        .round()
        .astype(np.uint8)
    )
    # PNG retains even small roughness changes and keeps the constant channels exact.
    packed = np.stack((np.full_like(r, 255), r, np.zeros_like(r)), axis=2)
    out = BytesIO()
    Image.fromarray(packed).save(out, "PNG")
    return out.getvalue()


def _write(
    destination: Path,
    vertices: Grid,
    indices: Grid,
    textures: tuple[bytes, bytes, bytes],
) -> None:
    data = bytearray()
    views: list[dict[str, int]] = []

    def append(buffer: bytes, **attrs: int) -> int:
        data.extend(b"\0" * (-len(data) % 4))
        views.append(
            dict(buffer=0, byteOffset=len(data), byteLength=len(buffer), **attrs)
        )
        data.extend(buffer)
        return len(views) - 1

    vert = append(vertices.tobytes(), target=34962, byteStride=48)
    idx = append(indices.tobytes(), target=34963)
    accessors: list[dict[str, Any]] = []
    count = (CELLS + 1) ** 2
    for shape, offset in (("VEC3", 0), ("VEC3", 12), ("VEC4", 24), ("VEC2", 40)):
        accessors.append(
            {
                "bufferView": vert,
                "byteOffset": offset,
                "componentType": 5126,
                "count": count,
                "type": shape,
            }
        )
    p = vertices[..., :3].reshape(-1, 3)
    accessors[0].update(min=p.min(axis=0).tolist(), max=p.max(axis=0).tolist())
    accessors.append(
        {
            "bufferView": idx,
            "componentType": 5123,
            "count": int(indices.size),
            "type": "SCALAR",
        }
    )
    images = [
        {"name": name, "bufferView": append(blob), "mimeType": mime}
        for name, mime, blob in zip(
            (
                "Forest floor color",
                "Forest floor surface normals",
                "Forest floor roughness",
            ),
            ("image/jpeg", "image/jpeg", "image/png"),
            textures,
            strict=True,
        )
    ]
    material = {
        "name": "Moss and needle duff",
        "pbrMetallicRoughness": {
            "baseColorTexture": {"index": 0},
            "metallicFactor": 0,
            "roughnessFactor": 1,
            "metallicRoughnessTexture": {"index": 2},
        },
        "normalTexture": {"index": 1},
    }
    primitive = {
        "attributes": {"POSITION": 0, "NORMAL": 1, "TANGENT": 2, "TEXCOORD_0": 3},
        "indices": 4,
        "material": 0,
    }
    doc = {
        "asset": {"version": "2.0", "generator": "Alderwatch forest floor baker"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "Forest floor (5.4 m)", "mesh": 0}],
        "meshes": [
            {"name": "Moss cushions and needle duff", "primitives": [primitive]}
        ],
        "images": images,
        "samplers": [
            {"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}
        ],
        "textures": [{"sampler": 0, "source": i} for i in range(3)],
        "materials": [material],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(data)}],
    }
    header = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
    header += b" " * (-len(header) % 4)
    data.extend(b"\0" * (-len(data) % 4))
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as file:
        file.write(
            struct.pack(
                "<4sIII4s",
                b"glTF",
                2,
                28 + len(header) + len(data),
                len(header),
                b"JSON",
            )
        )
        file.write(header)
        file.write(struct.pack("<I4s", len(data), b"BIN\0"))
        file.write(data)


def main() -> None:
    color, roughness, relief = _surface_fields()
    h, hx, hz = _displacement(relief)
    verts, indices = _geometry(h, hx, hz)
    normals = _tangent_normals(relief, hx, hz)
    dest = ROOT / "models" / "forest_floor.glb"
    _write(
        dest,
        verts,
        indices,
        (_jpeg(color, 91), _jpeg(normals, 93), _packed_roughness(roughness)),
    )
    print(
        f"{dest.name}: {SPAN} m square, {indices.size // 3} triangles, {dest.stat().st_size:,} bytes"
    )


if __name__ == "__main__":
    main()
