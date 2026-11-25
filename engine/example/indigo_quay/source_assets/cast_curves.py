"""Cubic tailoring curves with smoothly blended bone influences at each new ring."""

from collections import defaultdict
from collections.abc import Sequence
from math import atan2, cos, hypot, radians

from engine.example.stormbell.source_assets.cast_mesh import (
    Bind,
    Ring,
    Surface,
    V,
    Weights,
    add,
    cross,
    dot,
    mul,
    sub,
    unit,
)


def cubic(a: float, b: float, c: float, d: float, t: float) -> float:
    return 0.5 * (
        (2 * b)
        + (-a + c) * t
        + (2 * a - 5 * b + 4 * c - d) * t * t
        + (-a + 3 * b - 3 * c + d) * t * t * t
    )


def sample(rows: Sequence[Sequence[float]], segments: int) -> list[tuple[float, ...]]:
    result = []
    for i in range(len(rows) - 1):
        r0, r1, r2, r3 = [
            rows[min(len(rows) - 1, max(0, i + k))] for k in (-1, 0, 1, 2)
        ]
        for j in range(segments):
            result.append(
                tuple(
                    cubic(a, b, c, d, j / segments)
                    for a, b, c, d in zip(r0, r1, r2, r3, strict=True)
                )
            )
    result.append(tuple(rows[-1]))
    return result


def weights(b: Bind) -> Weights:
    return ((b, 1.0),) if isinstance(b, str) else b


def interp_binds(binds: Sequence[Bind] | None, segments: int) -> list[Bind] | None:
    if binds is None:
        return None
    result: list[Bind] = []
    for i in range(len(binds) - 1):
        for j in range(segments):
            t = j / segments
            current: dict[str, float] = {}
            for bone, w in weights(binds[i]):
                current[bone] = w * (1.0 - t)
            for bone, w in weights(binds[i + 1]):
                current[bone] = current.get(bone, 0.0) + w * t
            result.append(tuple((b, w) for b, w in current.items() if w > 0.000001))
    result.append(binds[-1])
    return result


def smooth_section(m: Surface, first_index: int, degrees: float = 55.0) -> None:
    """Angle-weight normals within manifold fans. UV, material and garment borders stay split."""
    faces: list[V] = []
    corners: dict[int, list[tuple[int, int, float]]] = defaultdict(list)
    edges: dict[tuple[int, int], list[int]] = defaultdict(list)
    for start in range(first_index, len(m.indices), 3):
        tri = m.indices[start : start + 3]
        p, q, r = (m.positions[v] for v in tri)
        face = len(faces)
        faces.append(unit(cross(sub(q, p), sub(r, p))))
        for k, v in enumerate(tri):
            next_v = tri[(k + 1) % 3]
            a = sub(m.positions[next_v], m.positions[v])
            b = sub(m.positions[tri[(k + 2) % 3]], m.positions[v])
            corners[v].append((face, start + k, atan2(hypot(*cross(a, b)), dot(a, b))))
            edges[min(v, next_v), max(v, next_v)].append(face)

    limit = cos(radians(degrees))
    connected: dict[tuple[int, int], list[int]] = defaultdict(list)
    for (va, vb), incident in edges.items():
        if len(incident) != 2:
            continue
        f, g = incident
        if dot(faces[f], faces[g]) >= limit:
            for v in (va, vb):
                connected[v, f].append(g)
                connected[v, g].append(f)

    for v, incident_corners in corners.items():
        # Index-based adjacency keeps abutting caps and independently cut garments
        # separate even if they share a spatial position and the same paint colour.
        remaining = {f: (offset, angle) for f, offset, angle in incident_corners}
        first_fan = True
        while remaining:
            pending = [next(iter(remaining))]
            fan = []
            total = (0.0, 0.0, 0.0)
            while pending:
                face = pending.pop()
                if face not in remaining:
                    continue
                offset, angle = remaining.pop(face)
                fan.append(offset)
                total = add(total, mul(faces[face], angle))
                pending.extend(connected.get((v, face), ()))
            if first_fan:
                index = v
                first_fan = False
            else:
                index = m.vertex(m.positions[v], m.colors[v], m.weights[v], m.uvs[v])
            m.normals[index] = unit(total)
            for offset in fan:
                m.indices[offset] = index


def loft(
    m: Surface,
    rings: Sequence[Ring],
    tint: V,
    bone: Bind,
    *,
    n: int,
    segments: int = 3,
    binds: Sequence[Bind] | None = None,
    pleats: float = 0.0,
    support: tuple[int, float, float] | None = None,
) -> None:
    refined = [
        (x, y, z, max(0.0005, w), max(0.0005, d))
        for x, y, z, w, d in sample(rings, segments)
    ]
    skin = interp_binds(binds, segments)
    first = len(m.positions)
    if support:
        # Insert a single ring into the existing sampled joint transition. Keep
        # the original UV ordinates and interpolate new points and bone weights.
        interval, width_add, depth_add = support
        index = interval * segments + segments // 2
        a, b = refined[index : index + 2]
        x, y, z, w, d = ((v0 + v1) * 0.5 for v0, v1 in zip(a, b, strict=True))
        refined.insert(index + 1, (x, y, z, w + width_add, d + depth_add))
        if skin:
            split = interp_binds(skin[index : index + 2], 2)
            assert split is not None
            skin.insert(index + 1, split[1])
    m.loft(refined, tint, bone, n=n, binds=skin, pleats=pleats)
    if support:
        for j in range(len(refined)):
            v = (j if j <= index else index + 0.5 if j == index + 1 else j - 1) / (
                len(refined) - 2
            )
            for i in range(first + j * n, first + (j + 1) * n):
                m.uvs[i] = (m.uvs[i][0], v)


def sweep(
    m: Surface,
    path: Sequence[V],
    widths: Sequence[float],
    depths: Sequence[float],
    tint: V,
    bone: Bind,
    *,
    n: int = 14,
    segments: int = 4,
    width_axis: V = (1.0, 0.0, 0.0),
    binds: Sequence[Bind] | None = None,
) -> None:
    refined = sample(
        [(x, y, z, w, d) for (x, y, z), w, d in zip(path, widths, depths, strict=True)],
        segments,
    )
    m.sweep(
        [(x, y, z) for x, y, z, _, _ in refined],
        [max(0.0005, r[3]) for r in refined],
        [max(0.0005, r[4]) for r in refined],
        tint,
        bone,
        n=n,
        width_axis=width_axis,
        binds=interp_binds(binds, segments),
    )
