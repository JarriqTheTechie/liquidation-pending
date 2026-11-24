"""Exposed structural roots, measured against the fine walking triangles."""

from collections.abc import Sequence
from math import cos, floor, hypot, pi, radians, sin, tau
from random import Random

from engine.geometry import Color, MeshData, Position, Vertex

from .layout import HOLLOW_FIR
from .stream_mesh import PreparedMesh
from .stream_pacing import yield_stream
from .terrain import trail_distance
from .wilderness import CORE, World, mix


def root_bed(
    world: World,
    x0: int,
    z0: int,
    side: int,
    trunks: Sequence[tuple[float, float, float]],
) -> PreparedMesh | None:
    """One draw for nearby mature stems. The root tips and forks re-enter the soil."""
    stems = []
    for x, z, radius in trunks:
        if not (x0 <= x < x0 + side and z0 <= z < z0 + side) or radius < 0.43:
            continue
        seed = mix(world.seed, floor(x * 11), floor(z * 11), 9271)
        hero = hypot(x - HOLLOW_FIR[0], z - HOLLOW_FIR[1]) < 0.05
        if (hero or seed % 9 < 4) and world.water_at(x, z) is None:
            stems.append((not hero, seed, x, z, radius))
    mesh = MeshData([], [])

    def limb(
        x: float,
        z: float,
        bearing: float,
        length: float,
        radius: float,
        rng: Random,
        fork: bool,
    ) -> None:
        phase = rng.uniform(0, tau)
        pale = rng.uniform(0.84, 0.98)
        sx, sz = cos(bearing), sin(bearing)
        bend = rng.uniform(-0.36, 0.36)
        start = len(mesh.vertices)
        steps, ribs = (13 if fork else 8), 7
        for i in range(steps + 1):
            t = i / steps
            wag = length * (bend * t * t + 0.066 * sin(t * 7 + phase) * t)
            xx, zz = x + sx * t * length - sz * wag, z + sz * t * length + sx * wag
            w = (
                radius
                * (0.13 + 0.87 * (1 - t) ** 0.76)
                * (1 + 0.10 * sin(t * 12 + phase))
            )
            # The soil covers a section of each root before a smaller exposed knuckle.
            crown = w * (0.57 + 0.38 * sin(t * 9 + phase)) - 0.018 - 0.065 * t**5
            if max(abs(xx), abs(zz)) < CORE and trail_distance(xx, zz) < 1.0:
                crown = min(crown, 0.012)
            for j in range(ribs):
                angle = pi * j / (ribs - 1)
                lateral = w * cos(angle)
                wx, wz = xx - sz * lateral, zz + sx * lateral
                h = world.height_at(wx, wz) + crown - w * 0.9 * (1 - sin(angle))
                n = Position(x=-sz * cos(angle), y=0.2 + sin(angle), z=sx * cos(angle))
                moss = max(
                    0.0,
                    min(
                        0.86,
                        (0.13 + 0.46 * sin(angle) + 0.24 * sin(phase + t * 4)) * pale,
                    ),
                )
                shade = pale * (0.68 + 0.32 * sin(angle))
                mesh.vertices.append(
                    Vertex(
                        x=wx - x0,
                        y=h,
                        z=wz - z0,
                        normal=n,
                        color=Color(shade, shade * 0.97, moss),
                        u=0.2 + 0.58 * j / (ribs - 1),
                        v=-t * length / 0.8 - phase,
                    )
                )
                if i and j:
                    a = start + (i - 1) * ribs + j - 1
                    mesh.indices.extend(
                        (a, a + ribs, a + 1, a + 1, a + ribs, a + ribs + 1)
                    )
            if i == steps // 2 and fork:
                branch_x, branch_z = xx, zz
        if fork:
            limb(
                branch_x,
                branch_z,
                bearing + rng.choice((-1, 1)) * rng.uniform(0.34, 0.83),
                length * rng.uniform(0.36, 0.55),
                radius * 0.51,
                rng,
                False,
            )

    for ordinary, seed, x, z, r in sorted(stems)[:2]:
        yield_stream()
        rng = Random(seed)
        # The old fir's seven buttresses face these angles in its source model.
        directions = (
            [a - radians(192) for a in (0.11, 1.03, 2.17, 3.02, 4.08, 5.31, 5.84)]
            if not ordinary
            else [tau * (i + rng.uniform(-0.23, 0.23)) / 4 for i in range(4)]
        )
        for angle in directions:
            length = r * rng.uniform(3.1, 5.3)
            limb(
                x + cos(angle) * r * 0.73,
                z + sin(angle) * r * 0.73,
                angle,
                length,
                r * rng.uniform(0.23, 0.41),
                rng,
                True,
            )
    if not mesh.indices:
        return None
    prepared = PreparedMesh.from_mesh(mesh)
    # Resident cells use lazy vertex access; the builder's Python objects
    # can be released as soon as the upload bytes have been prepared.
    return PreparedMesh.from_packed(
        prepared.vertex_bytes(), mesh.indices, prepared.bounds
    )
