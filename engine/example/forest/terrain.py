"""Alderwatch's trail, glacial valley, and granite ridges, in world meters."""

from bisect import bisect_right
from dataclasses import replace
from functools import cache, lru_cache
from itertools import pairwise
from math import atan2, cos, exp, floor, hypot, pow, sin, sqrt
from random import Random
from typing import NamedTuple

from engine.assets import TextureData, load_png
from engine.geometry import WHITE, Color, MeshData, Position, Vertex
from engine.scene import Material, SceneObject

from .layout import HOLLOW_FIR, TRAIL
from .ridge_art import RIDGE_MAP

# Retain the same grid on both sides of the meadow-to-mountain transition.
# Every playable cell is .75 m wide. Outside the forest, the spacing grows.
_OUTER = (
    (67.5, 69.0)
    + tuple(72 + i * 4.5 for i in range(32))
    + tuple(219 + i * 7.5 for i in range(20))
)
_AXIS = (
    tuple(-n for n in reversed(_OUTER))
    + tuple(n * 0.75 for n in range(-88, 89))
    + _OUTER
)
_LAST = len(_AXIS) - 1
_SEGMENTS = tuple(
    (ax, az, bx - ax, bz - az, 1 / ((bx - ax) ** 2 + (bz - az) ** 2))
    for (ax, az), (bx, bz) in pairwise(TRAIL)
)
_TRAIL_X0, _TRAIL_X1 = min(x for x, _ in TRAIL) - 24, max(x for x, _ in TRAIL) + 24
_TRAIL_Z0, _TRAIL_Z1 = min(z for _, z in TRAIL) - 24, max(z for _, z in TRAIL) + 24


def trail_distance(x: float, z: float) -> float:
    """Horizontal distance to the nearest point on the complete walking route."""
    nearest = float("inf")
    for ax, az, dx, dz, inv_length_sq in _SEGMENTS:
        px, pz = x - ax, z - az
        along = max(0.0, min(1.0, (px * dx + pz * dz) * inv_length_sq))
        sx, sz = px - dx * along, pz - dz * along
        nearest = min(nearest, sx * sx + sz * sz)
    return sqrt(nearest)


def _smooth(low: float, high: float, x: float) -> float:
    if x <= low:
        return 0.0
    if x >= high:
        return 1.0
    t = (x - low) / (high - low)
    return t * t * (3 - 2 * t)


@lru_cache(maxsize=32768)
def _lattice(x: int, z: int) -> float:
    bits = (x * 374761393 + z * 668265263) & 0xFFFFFFFF
    bits = ((bits ^ (bits >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((bits ^ (bits >> 16)) & 65535) / 32767.5 - 1.0


def value_noise(x: float, z: float) -> float:
    """Continuous deterministic value noise in the range [-1, 1]."""
    ix, iz = floor(x), floor(z)
    tx, tz = x - ix, z - iz
    tx, tz = tx * tx * (3 - 2 * tx), tz * tz * (3 - 2 * tz)
    a, b = _lattice(ix, iz), _lattice(ix, iz + 1)
    near = a + tx * (_lattice(ix + 1, iz) - a)
    far = b + tx * (_lattice(ix + 1, iz + 1) - b)
    return near + tz * (far - near)


class _Sample(NamedTuple):
    height: float
    trail: float
    granite: float
    damp: float


def _highland(x: float, z: float, radius: float) -> float:
    bearing = atan2(x, z)
    fold = value_noise(x * 0.029 - 28, z * 0.029 + 17)
    # Ice and drainage cut branching chutes down each side of the front and
    # back ridges. Their broad spurs carry through to the silhouette.
    warp = value_noise(x * 0.018 + 78, z * 0.018 - 8)
    tributary = abs(sin(18 * bearing + radius * 0.021 + 1.45 * warp))
    gully = pow(max(0.0, 1.0 - tributary * 1.8), 1.4)
    minor = abs(sin(33 * bearing - radius * 0.012 + 1.9 * warp))
    ribs = 0.72 * abs(value_noise(x * 0.046 + 42, z * 0.045)) + 0.28 * abs(
        value_noise(x * 0.099, z * 0.093 - 18)
    )
    foothill = max(0.0, 1.0 - abs(radius - (116 + 9 * sin(4 * bearing))) / 43.0)
    front_center = (
        182 + 12 * sin(3 * bearing - 0.5) + 8 * cos(5 * bearing + 1.8) + 8 * warp
    )
    front = pow(max(0.0, 1.0 - abs(radius - front_center - 4 * fold) / 77.0), 1.3)
    front_peaks = (
        46 + 12 * sin(5 * bearing + 0.9) + 10 * cos(8 * bearing - 0.6) + 7 * fold
    )
    front_peaks += 14 * ribs - 13 * gully - 4 * max(0.0, 1.0 - minor * 2.8)
    back_center = 302 + 17 * cos(4 * bearing + 2.7) + 8 * sin(7 * bearing)
    back = pow(max(0.0, 1.0 - abs(radius - back_center) / 84.0), 1.2)
    back_peaks = (
        87 + 19 * sin(6 * bearing - 1.3) + 13 * cos(9 * bearing + 0.4) + 6 * fold
    )
    back_peaks += (
        19 * ribs
        - 22 * gully
        + 8 * sin(15 * bearing + 0.7)
        - 7 * max(0.0, 1.0 - minor * 2.8)
    )
    return (
        5
        + 3 * fold
        + foothill * (12 + 5 * cos(5 * bearing))
        + front * front_peaks
        + back * back_peaks
    )


@cache
def _sample(i: int, j: int) -> _Sample:
    x, z = _AXIS[i], _AXIS[j]
    radius = hypot(x, z)
    far = _smooth(78.0, 119.0, radius)
    if far == 1.0:
        height = _highland(x, z, radius)
        return _Sample(height, 0.0, _smooth(32.0, 65.0, height), 0.0)
    broad = value_noise(x * 0.035 + 18, z * 0.035 - 24)
    detail = value_noise(x * 0.19, z * 0.19)
    tread = route = 0.0
    if _TRAIL_X0 <= x <= _TRAIL_X1 and _TRAIL_Z0 <= z <= _TRAIL_Z1:
        distance = trail_distance(x, z)
        path_width = 1.18 + 0.25 * value_noise(x * 0.13, z * 0.13 + 45)
        tread = 1 - 0.72 * _smooth(path_width - 0.57, path_width + 1.5, distance)
        tread -= 0.28 * _smooth(path_width, path_width + 2.9, distance)
        # Grade a broad forested hillside around the trail. Tighten the blend
        # only at the granite lookout where the natural rock bench ends.
        width = 23.5 - 13.5 * _smooth(33.0, 45.0, z)
        route = 1 - _smooth(1.3, width, distance)

    # A glacial trough cuts through the east slope. The lookout sits on a
    # granite shoulder with exposed stone above the drainage.
    creek_x = 29 + 5 * sin(z / 14) + 2.4 * sin(z / 31)
    drainage = exp(-(((x - creek_x) / 8.8) ** 2))
    shoulder = exp(-(((x - 5) / 14) ** 2) - ((z - 46) / 10.5) ** 2)
    flank = 4.0 * sin(x * 0.079 + z * 0.026 + broad * 0.51)
    flank += 1.8 * sin(z * 0.072 - x * 0.024) + 1.8 * broad + 0.36 * detail
    # Rock shelves flatten at their crest and break away beyond it. Leave a
    # view into the low ground between the lookout and the northern ridgeline.
    open_valley = _smooth(40.0, 53.0, z) * (1 - _smooth(74.0, 107.0, z))
    open_valley *= exp(-(((x - 8) / 30.0) ** 2))
    flank = flank * (1 - 0.96 * shoulder) - 11.5 * drainage - 13 * open_valley
    grade = 1.1 + 18.4 * _smooth(-50.0, 52.0, z)
    height = grade + flank * (1 - route) + 0.11 * detail * route
    # Smoothly step off the playable shelf into a ring of distant mountains.
    if far:
        height += (_highland(x, z, radius) - height) * far
    granite = max(
        shoulder * 0.96,
        _smooth(0.30, 0.9, broad) * (1 - drainage) * 0.65,
        _smooth(26.0, 45.0, height) * far,
    )
    return _Sample(height, tread, granite, drainage)


def height_at(x: float, z: float) -> float:
    """Interpolate the same indexed triangle used to render the ground."""
    i = min(_LAST - 1, max(0, bisect_right(_AXIS, x) - 1))
    j = min(_LAST - 1, max(0, bisect_right(_AXIS, z) - 1))
    u = min(1.0, max(0.0, (x - _AXIS[i]) / (_AXIS[i + 1] - _AXIS[i])))
    v = min(1.0, max(0.0, (z - _AXIS[j]) / (_AXIS[j + 1] - _AXIS[j])))
    a, c = _sample(i, j).height, _sample(i + 1, j + 1).height
    if v >= u:
        return (1 - v) * a + (v - u) * _sample(i, j + 1).height + u * c
    return (1 - u) * a + v * c + (u - v) * _sample(i + 1, j).height


def _mix(a: Color, b: Color, k: float) -> Color:
    return Color(
        a.red + (b.red - a.red) * k,
        a.green + (b.green - a.green) * k,
        a.blue + (b.blue - a.blue) * k,
    )


def _fold(value: float) -> float:
    # Mirror a tile every 4.5 m. The UV extrema coincide with fine-grid
    # vertices, so the engine's clamped sampler can render a repeating surface.
    return 1 - abs((value / 4.5) % 2 - 1)


_HUMUS = Color(0.33, 0.30, 0.20)
_MOSS = Color(0.47, 0.50, 0.25)
_DAMP = Color(0.25, 0.27, 0.19)
_GRANITE = Color(0.49, 0.48, 0.44)
_QUARTZ = Color(0.71, 0.69, 0.62)
_DIRT = Color(0.55, 0.42, 0.28)
_GRIT = Color(0.74, 0.62, 0.41)


def _surface(i: int, j: int) -> tuple[Vertex, int]:
    x, z = _AXIS[i], _AXIS[j]
    sample = _sample(i, j)
    left, right = max(0, i - 1), min(_LAST, i + 1)
    back, front = max(0, j - 1), min(_LAST, j + 1)
    dx = (_sample(right, j).height - _sample(left, j).height) / (
        _AXIS[right] - _AXIS[left]
    )
    dz = (_sample(i, front).height - _sample(i, back).height) / (
        _AXIS[front] - _AXIS[back]
    )
    stone = max(sample.granite, _smooth(0.42, 1.08, hypot(dx, dz)) * 0.93)
    detail = value_noise(x * 0.34 + 4, z * 0.34)
    stone = _smooth(0.36, 0.86, stone + 0.13 * detail)
    moss = 0.50 + 0.32 * value_noise(x * 0.12 + 14, z * 0.12) + 0.18 * detail
    moss = min(1.0, max(0.0, moss - 0.24 * sample.damp))
    color = _mix(_HUMUS, _MOSS, moss)
    color = _mix(color, _DAMP, sample.damp * 0.57)
    granite = _mix(_GRANITE, _QUARTZ, 0.5 + 0.46 * detail)
    color = _mix(color, granite, stone)
    # Near the summit the dirt thins and bedrock comes through the footpath.
    tread = sample.trail * (1 - 0.77 * sample.granite)
    dirt = _mix(_DIRT, _GRIT, 0.5 + 0.41 * detail)
    color = _mix(color, dirt, tread)
    kind = 1 if tread > 0.54 else 2 if stone > 0.56 else 0
    if max(abs(x), abs(z)) >= 66.0:
        kind = 3
    normal = Position(x=-dx, y=1.0, z=-dz)
    vertex = Vertex(
        x=x, y=sample.height, z=z, color=color, u=_fold(x), v=_fold(z), normal=normal
    )
    return vertex, kind


_TILE = 160


def _ground_texture(kind: int) -> TextureData:
    """Paint fine moss, compressed tread, or granite grain at approximately 3 cm/texel."""
    rng = Random(4037 + kind)
    pixels = bytearray(_TILE * _TILE * 4)

    def paint(x: int, y: int, r: float, g: float, b: float) -> None:
        start = ((y % _TILE) * _TILE + (x % _TILE)) * 4
        for offset, value in enumerate((r, g, b)):
            pixels[start + offset] = max(0, min(255, round(value)))
        pixels[start + 3] = 255

    for y in range(_TILE):
        for x in range(_TILE):
            coarse = value_noise(x / 13.0, y / 13.0)
            medium = value_noise(x / 4.0, y / 4.0 + 66)
            grain = 209 + 16 * coarse + 12 * medium + rng.uniform(-12, 12)
            if kind == 2:
                foliation = abs(
                    sin((x + y * 0.54) * 0.095 + 1.5 * coarse + 0.17 * medium)
                )
                grain += 13 * medium - 27 * max(0.0, 1 - foliation * 3.5)
            paint(x, y, grain + coarse * 4, grain, grain - medium * 5)

    if kind < 2:
        # Needle litter and curled leaves sit among grains of mineral soil.
        for _ in range(290 if kind == 0 else 81):
            x, y = rng.randrange(_TILE), rng.randrange(_TILE)
            angle, length = rng.random() * 6.283, rng.uniform(1.1, 4.5)
            dx, dy = cos(angle), sin(angle)
            value = rng.uniform(146, 219)
            for step in range(round(length) + 1):
                px, py = round(x + dx * step), round(y + dy * step)
                paint(px, py + 1, value * 0.82, value * 0.80, value * 0.77)
                paint(px, py, value + 21, value + 4, value - 16)

    # Fine light-catching gravel or mica flecks, at several scales.
    for _ in range((88, 155, 355)[kind]):
        x, y = rng.randrange(_TILE), rng.randrange(_TILE)
        size = rng.choices((0, 1, 2), (8, 5, 1))[0]
        value = rng.uniform(145, 235)
        for dy in range(-size, size + 1):
            for dx in range(-size, size + 1):
                if abs(dx) + abs(dy) > size:
                    continue
                shade = value - (dx + dy) * 10
                paint(x + dx, y + dy, shade + 3, shade, shade - 2)
    return TextureData(width=_TILE, height=_TILE, rgba=bytes(pixels))


def _hollow_blends() -> dict[int, tuple[float, float]]:
    """Mix the tread, dry needle beds and moss banks on the approach to the first recorder."""
    result: dict[int, tuple[float, float]] = {}
    side = len(_AXIS)
    for j in range(bisect_right(_AXIS, -56), bisect_right(_AXIS, -9)):
        z = _AXIS[j]
        ends = _smooth(-55, -48, z) * (1 - _smooth(-18.5, -10.5, z))
        for i in range(bisect_right(_AXIS, -35), bisect_right(_AXIS, 15)):
            x = _AXIS[i]
            distance = trail_distance(x, z)
            broad = value_noise(x * 0.21, z * 0.16 + 31)
            coverage = ends * (1 - _smooth(5.9, 11.2 + 1.6 * broad, distance))
            if coverage <= 0:
                continue
            fine = value_noise(x * 0.65 + 9, z * 0.54 + 21)
            verge = _smooth(0.65, 2.3, distance + 0.33 * fine + 0.29 * broad)
            # Leave irregular stretches of mineral soil visible along the central tread.
            exposed = 0.24 + 0.46 * _smooth(-0.65, 0.65, broad + 0.26 * fine)
            coverage *= 1 - (1 - verge) * exposed
            root_dist = hypot(x - HOLLOW_FIR[0], z - HOLLOW_FIR[1])
            root_bank = 1 - _smooth(1.4, 4.3, root_dist + 0.45 * fine)
            wetness = 0.48 + 0.36 * broad + 0.29 * fine + 0.25 * root_bank
            moss = verge * _smooth(0.23, 0.74, wetness)
            result[j * side + i] = coverage, moss
    return result


@cache
def _ground() -> tuple[SceneObject, ...]:
    side = len(_AXIS)
    nodes = [_surface(i, j) for j in range(side) for i in range(side)]
    blends = _hollow_blends()
    # Neighbouring materials share boundary positions, normals, and colors. Only
    # the fine texture changes. Each GPU mesh stays within uint16 vertex indices.
    # The last three draws reuse the first three texture types. A triangle
    # belongs to exactly one draw; its height and its collision stay identical.
    lookup: list[dict[int, int]] = [{} for _ in range(7)]
    meshes = [MeshData([], []) for _ in lookup]
    for j in range(_LAST):
        for i in range(_LAST):
            a = j * side + i
            b, c, d = a + side, a + side + 1, a + 1
            for corners in ((a, b, c), (a, c, d)):
                k0, k1, k2 = (nodes[k][1] for k in corners)
                kind = k1 if k1 == k2 else k0
                if any(k in blends for k in corners):
                    kind += 4
                mesh, indices = meshes[kind], lookup[kind]
                for k in corners:
                    if k not in indices:
                        indices[k] = len(mesh.vertices)
                        vertex = nodes[k][0]
                        if kind >= 4:
                            coverage, moss = blends.get(k, (0.0, 0.0))
                            vertex = replace(vertex, u=coverage, v=moss)
                        elif kind == 3:
                            extent = _AXIS[-1]
                            vertex = replace(
                                vertex,
                                color=WHITE,
                                u=0.5 + vertex.x / (2 * extent),
                                v=0.5 + vertex.z / (2 * extent),
                            )
                        mesh.vertices.append(vertex)
                    mesh.indices.append(indices[k])
    textures = [*(_ground_texture(kind) for kind in range(3)), load_png(RIDGE_MAP)]
    return tuple(
        SceneObject(
            mesh=mesh,
            position=Position(),
            texture=textures[kind % 4],
            material=Material(lit=kind != 3),
        )
        for kind, mesh in enumerate(meshes)
        if mesh.indices
    )


def ground_objects() -> list[SceneObject]:
    """Share static ground meshes and textures across walks."""
    return list(_ground())


def hollow_ground_objects() -> tuple[SceneObject, ...]:
    """The playable terrain draws carrying the Fern Hollow blend weights."""
    return _ground()[4:]
