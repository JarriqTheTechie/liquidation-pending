"""Perching and short flights by the three species heard along the survey route."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from math import atan2, cos, degrees, hypot, pi, sin, tau

from engine.geometry import Color, MeshData, Position, Scale, Transform, Vertex
from engine.scene import Material, SceneObject

from .landmarks import landmark_objects
from .layout import RECORDER_POSITIONS, RECORDER_SIDE, STATIONS, TRAIL, trail_offset
from .terrain import height_at

type Point = tuple[float, float, float]
type Perches = tuple[Position, ...]

_LIT = Material(lit=True)
_BACK = (Color(0.48, 0.30, 0.16), Color(0.39, 0.43, 0.43), Color(0.49, 0.36, 0.22))
_FLANK = (Color(0.65, 0.42, 0.23), Color(0.67, 0.65, 0.56), Color(0.80, 0.71, 0.56))
_PALE = Color(0.88, 0.85, 0.71)
_DARK = Color(0.075, 0.083, 0.077)


def _triangle(mesh: MeshData, a: Point, b: Point, c: Point, color: Color) -> None:
    i = len(mesh.vertices)
    mesh.vertices.extend(Vertex(x=x, y=y, z=z, color=color) for x, y, z in (a, b, c))
    mesh.indices.extend((i, i + 1, i + 2))


def _round_form(
    mesh: MeshData,
    center: Point,
    radii: Point,
    back: Color,
    breast: Color,
    *,
    head: bool = False,
) -> None:
    start = len(mesh.vertices)
    segments, rings = 10, 7
    for row in range(rings + 1):
        lat = pi * (row / rings - 0.5)
        for side in range(segments):
            angle = tau * side / segments
            nx, ny, nz = cos(lat) * cos(angle), sin(lat), cos(lat) * sin(angle)
            # Keep the eye-line distinct from the breast and crown.
            blend = min(
                1.0,
                max(0.0, (0.2 - ny) * 3.8 if head else 0.57 - 0.65 * ny + 0.25 * nz),
            )
            color = Color(
                *(back[i] * (1 - blend) + breast[i] * blend for i in range(3))
            )
            mesh.vertices.append(
                Vertex(
                    x=center[0] + radii[0] * nx,
                    y=center[1] + radii[1] * ny,
                    z=center[2] + radii[2] * nz,
                    color=color,
                    normal=Position(x=nx / radii[0], y=ny / radii[1], z=nz / radii[2]),
                )
            )
    for row in range(rings):
        for side in range(segments):
            a = start + row * segments + side
            b = start + row * segments + (side + 1) % segments
            if row:
                mesh.indices.extend((a, a + segments, b))
            if row < rings - 1:
                mesh.indices.extend((b, a + segments, b + segments))


@cache
def _body(species: int) -> MeshData:
    mesh = MeshData([], [])
    back, flank = _BACK[species], _FLANK[species]
    _round_form(mesh, (0.0, 0.064, -0.006), (0.031, 0.038, 0.061), back, flank)
    _round_form(
        mesh,
        (0.0, 0.102, 0.035),
        (0.025, 0.025, 0.031),
        _DARK if species == 1 else back,
        _PALE if species == 1 else flank,
        head=True,
    )
    _triangle(
        mesh, (-0.009, 0.095, 0.059), (0.009, 0.095, 0.059), (0.0, 0.096, 0.088), _DARK
    )
    _triangle(
        mesh, (0.0, 0.105, 0.059), (-0.009, 0.095, 0.059), (0.0, 0.096, 0.088), _DARK
    )
    _triangle(
        mesh, (0.009, 0.095, 0.059), (0.0, 0.105, 0.059), (0.0, 0.096, 0.088), _DARK
    )
    tail_tip = 0.124 if species == 0 else 0.053
    tail_length = -0.085 if species == 0 else -0.119
    tail = Color(0.55, 0.32, 0.16) if species == 2 else back
    for side in (-1, 1):
        # Cocked tail on a wren, long narrow rectrices on the other two.
        _triangle(
            mesh,
            (0.0, 0.076, -0.048),
            (side * 0.018, 0.076, -0.046),
            (side * 0.020, tail_tip, tail_length),
            tail,
        )
        _triangle(
            mesh,
            (0.0, 0.076, -0.048),
            (side * 0.020, tail_tip, tail_length),
            (0.0, tail_tip + 0.004, tail_length),
            tail,
        )
        _round_form(
            mesh, (side * 0.020, 0.106, 0.051), (0.0033, 0.0039, 0.0040), _DARK, _DARK
        )
        if species != 2:
            _triangle(
                mesh,
                (side * 0.024, 0.110, 0.031),
                (side * 0.021, 0.112, 0.052),
                (side * 0.021, 0.115, 0.039),
                _PALE,
            )
        else:
            for j in range(3):
                z = 0.026 + 0.009 * j
                _triangle(
                    mesh,
                    (side * 0.020, 0.067, z),
                    (side * 0.023, 0.073, z - 0.004),
                    (side * 0.022, 0.073, z + 0.004),
                    back,
                )
        # Slender legs and a pair of toes touching the support.
        x = side * 0.012
        _triangle(
            mesh,
            (x - 0.0019, 0.037, 0.006),
            (x + 0.0019, 0.037, 0.006),
            (x, 0.001, 0.010),
            _DARK,
        )
        _triangle(
            mesh,
            (x - 0.0017, 0.002, 0.006),
            (x + 0.002, 0.002, 0.006),
            (x + side * 0.003, 0.001, 0.023),
            _DARK,
        )
    return mesh


@cache
def _wing(species: int, side: int) -> MeshData:
    mesh = MeshData([], [])
    root = (0.0, 0.0, 0.0)
    shoulder = (side * 0.041, 0.013, 0.005)
    wrist = (side * 0.073, 0.009, -0.015)
    base = (side * 0.006, -0.004, -0.032)
    cover = _BACK[species]
    _triangle(mesh, root, shoulder, base, cover)
    _triangle(mesh, shoulder, wrist, base, cover)
    for i in range(5):
        t = i / 4
        x = side * (0.136 - 0.016 * t)
        z = -0.028 - 0.048 * t
        feather = Color(0.25 + t * 0.06, 0.245 + t * 0.05, 0.205 + t * 0.05)
        _triangle(
            mesh,
            wrist,
            (x, -0.001 - t * 0.004, z),
            (x - side * 0.017, -0.006, z - 0.015),
            feather,
        )
        _triangle(mesh, base, wrist, (x - side * 0.017, -0.006, z - 0.015), feather)
    if species == 1:
        _triangle(
            mesh,
            (side * 0.041, 0.011, 0.002),
            (side * 0.053, 0.013, -0.002),
            (side * 0.032, 0.004, -0.033),
            _PALE,
        )
    if side < 0:
        # Mirroring the feather geometry flips its winding.
        for j in range(0, len(mesh.indices), 3):
            mesh.indices[j + 1], mesh.indices[j + 2] = (
                mesh.indices[j + 2],
                mesh.indices[j + 1],
            )
    return mesh


def _perch_height(x: float, z: float, props: MeshData, height: float) -> float:
    vertices, indices = props.vertices, props.indices
    for j in range(0, len(indices), 3):
        a, b, c = (vertices[indices[j + k]] for k in range(3))
        if not (
            min(a.x, b.x, c.x) <= x <= max(a.x, b.x, c.x)
            and min(a.z, b.z, c.z) <= z <= max(a.z, b.z, c.z)
        ):
            continue
        dx1, dz1, dx2, dz2 = b.x - a.x, b.z - a.z, c.x - a.x, c.z - a.z
        det = dx1 * dz2 - dx2 * dz1
        if abs(det) < 1.0e-10:
            continue
        p = ((x - a.x) * dz2 - (z - a.z) * dx2) / det
        q = (dx1 * (z - a.z) - dz1 * (x - a.x)) / det
        if p >= -0.00001 and q >= -0.00001 and p + q <= 1.00001:
            height = max(height, a.y + (b.y - a.y) * p + (c.y - a.y) * q)
    return height


def _landing(x: float, z: float, landmarks: list[SceneObject]) -> Position:
    """Sample the prop batches at this perch, including the textured boulders."""
    height = height_at(x, z)
    for landmark in landmarks:
        height = _perch_height(x, z, landmark.mesh, height)
    return Position(x=x, y=height + 0.001, z=z)


@dataclass
class _Bird:
    root: Transform
    wings: tuple[Transform, Transform]
    perches: Perches
    phase: float
    slot: int = 0
    rest: float = 0.0
    flight: float = -1.0
    clock: float = 0.0

    def pose(self, dt: float, x: float, z: float) -> None:
        self.clock += dt
        here = self.perches[self.slot]
        there = self.perches[(self.slot + 1) % len(self.perches)]
        d = hypot(there.x - here.x, there.z - here.z)
        facing = degrees(atan2(there.x - here.x, there.z - here.z))
        self.root.visible = hypot(here.x - x, here.z - z) < 27.0
        if not self.root.visible:
            return
        if self.flight < 0.0:
            self.rest += dt
            close = hypot(x - here.x, z - here.z) < 1.25
            if self.rest > (1.1 if close else 7.5 + self.phase * 1.65):
                self.flight, self.rest = 0.0, 0.0
        if self.flight >= 0.0:
            self.flight += dt
            t = min(1.0, self.flight / (0.50 + 0.19 * d))
            u = t * t * (3 - 2 * t)
            bow = sin(pi * t)
            lateral = bow * 0.2
            self.root.position = Position(
                x=here.x + (there.x - here.x) * u + lateral * (there.z - here.z) / d,
                y=here.y + (there.y - here.y) * u + bow * (0.45 + 0.13 * d),
                z=here.z + (there.z - here.z) * u - lateral * (there.x - here.x) / d,
            )
            self.root.rotation_y_degrees = facing
            self.root.pitch_degrees = 12 * cos(pi * t)
            spread = 1 - min(1.0, 9 * min(t, 1 - t))
            flap = sin(tau * (8.7 * self.flight + self.phase))
            if t >= 1:
                self.slot = (self.slot + 1) % len(self.perches)
                self.flight = -1.0
        else:
            self.root.position = here
            self.root.rotation_y_degrees = facing + 22 * sin(
                self.phase + self.clock * 0.9
            )
            self.root.pitch_degrees = 3 * sin(self.clock * 3.2 + self.phase)
            spread, flap = 1.0, 0.0
        for side, wing in zip((-1, 1), self.wings, strict=True):
            wing.rotation_y_degrees = side * (6 + 72 * spread)
            wing.roll_degrees = side * (39 * flap * (1 - spread) - 12 * spread)


class BirdLife:
    def __init__(self) -> None:
        self.objects: list[SceneObject] = []
        self._birds: list[_Bird] = []
        landmarks = landmark_objects()
        hollow, rock = (TRAIL.index((s.x, s.z)) for s in STATIONS[:2])
        paths = (
            (
                0,
                (
                    RECORDER_POSITIONS[0],
                    trail_offset(hollow, -3.56, -0.85),
                    trail_offset(hollow, -3.07, 1.12),
                ),
            ),
            (
                1,
                (
                    RECORDER_POSITIONS[1],
                    trail_offset(rock, -4.50, -0.18),
                    trail_offset(rock, -3.02, 0.03),
                ),
            ),
            (
                1,
                (
                    trail_offset(rock, -2.95, 0.36),
                    trail_offset(rock, -4.43, 0.44),
                    trail_offset(rock, RECORDER_SIDE + 0.16, -0.12),
                ),
            ),
            (2, ((6.10, 49.90), RECORDER_POSITIONS[2], (4.0, 49.60), (8.10, 49.65))),
        )
        for index, (species, locations) in enumerate(paths):
            s = (0.78, 0.95, 1.18)[species]
            root = Transform(scale=Scale(x=s, y=s, z=s))
            perches = tuple(_landing(x, z, landmarks) for x, z in locations)
            root.position = perches[0]
            self.objects.append(
                SceneObject(
                    mesh=_body(species),
                    position=Position(),
                    transform=root,
                    material=_LIT,
                )
            )
            wings = (
                Transform(position=Position(x=-0.023, y=0.078, z=0.006)),
                Transform(position=Position(x=0.023, y=0.078, z=0.006)),
            )
            for side, wing in zip((-1, 1), wings, strict=True):
                wing.reparent(root)
                self.objects.append(
                    SceneObject(
                        mesh=_wing(species, side),
                        position=Position(),
                        transform=wing,
                        material=_LIT,
                    )
                )
            bird = _Bird(root, wings, perches, 0.6 + index * 0.77, rest=index * 1.27)
            # Initialize the folded wings before the first station comes into view.
            bird.pose(0.0, perches[0].x, perches[0].z)
            self._birds.append(bird)

    def update(self, dt: float, x: float, z: float) -> None:
        """Advance local perching and flight; distant birds incur no pose updates."""
        for bird in self._birds:
            bird.pose(dt, x, z)
