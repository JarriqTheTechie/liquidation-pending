"""A sword fern in metres, with individually curved, folded and UV-mapped fronds."""

from math import cos, pi, sin, tau
from random import Random

from engine.geometry import Color, MeshData, Position, Vertex


def fern_mesh(size: float = 0.72, *, seed: int = 4563) -> MeshData:
    """Grow a reproducible eight-frond rosette, rooted at the local origin."""
    rng = Random(seed)
    mesh = MeshData([], [])
    phase = rng.random() * tau
    up = Position(y=1)
    for i in range(8):
        angle = phase + i * tau / 8 + rng.uniform(-0.13, 0.13)
        outward = Position(x=cos(angle), z=sin(angle))
        across = Position(x=-sin(angle), z=cos(angle))
        length = size * rng.uniform(0.70, 1.15)
        tint = Color(
            rng.uniform(0.89, 1), rng.uniform(0.91, 1), rng.uniform(0.84, 0.99)
        )
        first = len(mesh.vertices)
        for j in range(8):
            t = j / 7
            center = outward.scaled(length * (0.18 * t + 0.83 * t * t)) + up.scaled(
                length * (1.38 * t - 1.08 * t * t)
            )
            tangent = outward.scaled(0.18 + 1.66 * t) + up.scaled(1.38 - 2.16 * t)
            for side in (-1, 0, 1):
                p = (
                    center
                    + across.scaled(side * length * 0.205)
                    - up.scaled(abs(side) * length * 0.058 * sin(pi * t))
                )
                wing = across - up.scaled(side * 0.058 / 0.205 * sin(pi * t))
                normal = wing.cross(tangent)
                mesh.vertices.append(
                    Vertex(
                        x=p.x,
                        y=p.y,
                        z=p.z,
                        color=tint,
                        normal=normal.scaled(1 / normal.length()),
                        u=(side + 1) * 0.5,
                        v=1 - t,
                    )
                )
        for j in range(7):
            for side in (0, 1):
                k = first + j * 3 + side
                mesh.indices.extend((k, k + 1, k + 3, k + 1, k + 4, k + 3))
    return mesh
