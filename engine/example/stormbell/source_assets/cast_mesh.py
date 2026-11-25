"""Profile, sweep and relief modeling tools for the Stormbell character workshop."""

import itertools
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from math import cos, hypot, pi, sin, tau

type V = tuple[float, float, float]
type UV = tuple[float, float]
type Weights = tuple[tuple[str, float], ...]
type Bind = str | Weights
type Ring = tuple[float, float, float, float, float]


def add(a: V, b: V) -> V:
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def sub(a: V, b: V) -> V:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def mul(p: V, k: float) -> V:
    return p[0] * k, p[1] * k, p[2] * k


def dot(a: V, b: V) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: V, b: V) -> V:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def unit(a: V) -> V:
    return mul(a, 1 / (hypot(*a) or 1))


def mix(a: V, b: V, t: float) -> V:
    return add(mul(a, 1 - t), mul(b, t))


def color(value: str) -> V:
    return (
        int(value[:2], 16) / 255,
        int(value[2:4], 16) / 255,
        int(value[4:6], 16) / 255,
    )


@dataclass
class Surface:
    positions: list[V] = field(default_factory=list)
    normals: list[V] = field(default_factory=list)
    colors: list[V] = field(default_factory=list)
    uvs: list[UV] = field(default_factory=list)
    weights: list[Weights] = field(default_factory=list)
    indices: list[int] = field(default_factory=list)

    def vertex(
        self, p: V, tint: V, bone: Bind, uv: UV = (0.0, 0.0), n: V = (0.0, 0.0, 0.0)
    ) -> int:
        i = len(self.positions)
        self.positions.append(p)
        self.normals.append(n)
        self.colors.append(tint)
        self.uvs.append(uv)
        self.weights.append(((bone, 1.0),) if isinstance(bone, str) else bone)
        return i

    def tri(self, a: int, b: int, c: int) -> None:
        p, q, r = (self.positions[k] for k in (a, b, c))
        n = cross(sub(q, p), sub(r, p))
        if dot(n, n) < 1e-20:
            return
        self.indices.extend((a, b, c))
        for k in (a, b, c):
            self.normals[k] = add(self.normals[k], n)

    def shape(
        self,
        rows: Sequence[Sequence[V]],
        tint: V,
        bone: Bind,
        *,
        wrap: bool = True,
        tones: Sequence[V] | None = None,
        binds: Sequence[Bind] | None = None,
        uv_fn: Callable[[int, int, V], UV] | None = None,
        caps: bool = True,
    ) -> None:
        ids = []
        n = len(rows[0])
        for j, row in enumerate(rows):
            ids.append(
                [
                    self.vertex(
                        p,
                        tones[i % len(tones)] if tones else tint,
                        binds[j] if binds else bone,
                        uv_fn(j, i, p) if uv_fn else (i / n, j / max(1, len(rows) - 1)),
                    )
                    for i, p in enumerate(row)
                ]
            )
        for a, b in itertools.pairwise(ids):
            for i in range(n if wrap else n - 1):
                k = (i + 1) % n
                self.tri(a[i], a[k], b[k])
                self.tri(a[i], b[k], b[i])
        if caps and wrap:
            for ring_index in (0, -1):
                cap = [
                    self.vertex(
                        self.positions[i], self.colors[i], self.weights[i], self.uvs[i]
                    )
                    for i in ids[ring_index]
                ]
                if ring_index == 0:
                    cap.reverse()
                for i in range(1, n - 1):
                    self.tri(cap[0], cap[i], cap[i + 1])

    def loft(
        self,
        rings: Sequence[Ring],
        tint: V,
        bone: Bind,
        *,
        n: int = 24,
        pleats: float = 0,
        binds: Sequence[Bind] | None = None,
    ) -> None:
        # Around +Y, phi=0 is forward. Winding gives outward normals.
        rows = []
        for x, y, z, w, d in rings:
            rows.append(
                [
                    (
                        x + w * sin(i * tau / n) * (1 + pleats * cos(8 * i * tau / n)),
                        y,
                        z + d * cos(i * tau / n) * (1 + pleats * cos(8 * i * tau / n)),
                    )
                    for i in range(n)
                ]
            )
        self.shape(rows, tint, bone, binds=binds)

    def ball(
        self, p: V, r: V, tint: V, bone: Bind, *, n: int = 18, stacks: int = 10
    ) -> None:
        self.loft(
            [
                (
                    p[0],
                    p[1] + r[1] * sin(a),
                    p[2],
                    max(0.0001, r[0] * cos(a)),
                    max(0.0001, r[2] * cos(a)),
                )
                for a in (-pi * 0.5 + j * pi / stacks for j in range(stacks + 1))
            ],
            tint,
            bone,
            n=n,
        )

    def sweep(
        self,
        path: Sequence[V],
        widths: Sequence[float],
        depths: Sequence[float],
        tint: V,
        bone: Bind,
        *,
        n: int = 10,
        width_axis: V = (1.0, 0.0, 0.0),
        tones: Sequence[V] | None = None,
        binds: Sequence[Bind] | None = None,
    ) -> None:
        rows = []
        for i, (p, w, d) in enumerate(zip(path, widths, depths, strict=True)):
            tangent = unit(sub(path[min(i + 1, len(path) - 1)], path[max(0, i - 1)]))
            axis = (
                width_axis
                if abs(dot(width_axis, tangent)) < 0.98
                else (0.0, 0.0, 1.0)
                if abs(tangent[2]) < 0.9
                else (0.0, 1.0, 0.0)
            )
            across = unit(sub(axis, mul(tangent, dot(axis, tangent))))
            depth = unit(cross(across, tangent))
            rows.append(
                [
                    add(
                        p,
                        add(
                            mul(across, w * sin(k * tau / n)),
                            mul(depth, d * cos(k * tau / n)),
                        ),
                    )
                    for k in range(n)
                ]
            )
        self.shape(rows, tint, bone, tones=tones, binds=binds)

    def cord(
        self, path: Sequence[V], r: float, tint: V, bone: Bind, n: int = 7
    ) -> None:
        self.sweep(path, [r] * len(path), [r] * len(path), tint, bone, n=n)

    def plate(
        self, ring: Sequence[V], offset: V, tint: V, bone: Bind, *, bevel: float = 0.08
    ) -> None:
        """Closed convex polygon with a narrow light-catching bevel; offset points out."""
        center = mul(tuple_sum(ring), 1 / len(ring))
        corners = list(ring)
        if (
            dot(cross(sub(corners[1], corners[0]), sub(corners[2], corners[1])), offset)
            < 0
        ):
            corners.reverse()
        face = [add(mix(p, center, bevel), offset) for p in corners]

        def polygon(points: Sequence[V], col: V) -> None:
            n = cross(sub(points[1], points[0]), sub(points[2], points[0]))
            axis = max(range(3), key=lambda k: abs(n[k]))
            uv_axes = ((2, 1), (0, 2), (0, 1))[axis]
            idx = [
                self.vertex(
                    p, col, bone, (p[uv_axes[0]] * 3 + 0.5, p[uv_axes[1]] * 3 + 0.5)
                )
                for p in points
            ]
            for i in range(1, len(idx) - 1):
                self.tri(idx[0], idx[i], idx[i + 1])

        polygon(face, tint)
        polygon(list(reversed(corners)), mul(tint, 0.78))
        for i, p in enumerate(corners):
            k = (i + 1) % len(corners)
            polygon([p, corners[k], face[k], face[i]], mul(tint, 0.87))

    def extend(self, other: "Surface", transform: Callable[[V], V], bone: str) -> None:
        base = len(self.positions)
        for i, p in enumerate(other.positions):
            self.vertex(transform(p), other.colors[i], bone, other.uvs[i])
        for a, b, c in zip(
            other.indices[::3], other.indices[1::3], other.indices[2::3], strict=True
        ):
            self.tri(base + a, base + b, base + c)


def tuple_sum(vs: Sequence[V]) -> V:
    return sum(p[0] for p in vs), sum(p[1] for p in vs), sum(p[2] for p in vs)
