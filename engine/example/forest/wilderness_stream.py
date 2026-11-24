"""Bounded render residency for 48 m sections of the endless reserve."""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, replace
from functools import lru_cache
from math import cos, floor, hypot, radians, sin
from random import Random
from struct import Struct
from time import monotonic

from engine.geometry import WHITE, Color, MeshData, Position, Scale, Transform, Vertex
from engine.scene import SceneObject

from .creek_bars import bars
from .fieldstones import StoneField, field_layout, field_mesh
from .forest_floor import leaf_cover, woodland_weights
from .ground_debris import CELL as FLOOR_CELL
from .ground_debris import debris_mesh
from .shore_material import shore_texture
from .stream_mesh import PreparedMesh
from .stream_pacing import start_stream_worker, yield_stream
from .terrain import _AXIS, value_noise
from .weather import ForestMaterial
from .wilderness import CHUNK, CORE, STEP, World, cell_triangles, creek_axis, mix

_FLOOR = ForestMaterial(kind="shore")
_DISTANT = ForestMaterial(kind="distant", lit=True)
_WATER = ForestMaterial(kind="water")
_UP = Position(y=1)
_RADIUS = 3
_VERTEX = Struct("=11f")
type TileKey = tuple[int, int]
type Disc = tuple[float, float, float]
type Sector = tuple[int, int, int]


def clip_core_ground(objects: Sequence[SceneObject]) -> list[SceneObject]:
    """Keep the surveyed part of the old mesh. Both grids contain the ±72 m boundary."""
    clipped = []
    for obj in objects:
        verts, faces = obj.mesh
        inside = [max(abs(v.x), abs(v.z)) <= CORE for v in verts]
        if all(inside):
            clipped.append(obj)
            continue
        if not any(inside):
            continue
        mesh = MeshData([], [])
        remap: dict[int, int] = {}
        for j in range(0, len(faces), 3):
            tri = faces[j : j + 3]
            if not all(inside[k] for k in tri):
                continue
            for k in tri:
                if k not in remap:
                    remap[k] = len(mesh.vertices)
                    mesh.vertices.append(verts[k])
                mesh.indices.append(remap[k])
        if mesh.indices:
            clipped.append(replace(obj, mesh=mesh))
    return clipped


@dataclass(frozen=True, slots=True)
class _Plant:
    name: str
    x: float
    y: float
    z: float
    yaw: float
    size: float
    tree: bool
    tint: Color
    featured: bool = False
    patch: bool = False


def _terrain(world: World, cx: int, cz: int, lod: int) -> tuple[MeshData, MeshData]:
    x0, z0 = cx * CHUNK, cz * CHUNK
    ground, water = MeshData([], []), MeshData([], [])
    ids: dict[tuple[float, float], int] = {}
    wids: dict[tuple[float, float], int] = {}
    overlaps_core = (
        x0 < CORE and x0 + CHUNK > -CORE and z0 < CORE and z0 + CHUNK > -CORE
    )
    step = STEP if lod < 2 or overlaps_core else 12
    wet = False

    def node(x: float, z: float) -> int:
        nonlocal wet
        key = x, z
        if key in ids:
            return ids[key]
        sample = world.node(x, z)
        wet |= sample.water > sample.height
        dx = (world.node(x + STEP, z).height - world.node(x - STEP, z).height) / (
            2 * STEP
        )
        dz = (world.node(x, z + STEP).height - world.node(x, z - STEP).height) / (
            2 * STEP
        )
        n = Position(x=-dx, y=1, z=-dz)
        n = n.scaled(1 / n.length())
        coverage, moss = woodland_weights(world, x, z, hypot(dx, dz))
        i = ids[key] = len(ground.vertices)
        ground.vertices.append(
            Vertex(
                x=x - x0,
                y=sample.height,
                z=z - z0,
                color=Color(1.0, leaf_cover(world, x, z), 1.0),
                u=coverage,
                v=moss,
                normal=n,
            )
        )
        return i

    for z in range(z0, z0 + CHUNK, step):
        for x in range(x0, x0 + CHUNK, step):
            yield_stream()
            if -CORE <= x < CORE and -CORE <= z < CORE:
                continue
            if step == STEP:
                for tri in cell_triangles(x, z):
                    ground.indices.extend(node(i, j) for i, j in tri)
                continue
            # Every LOD shares identical vertices along its chunk perimeter.
            left = STEP if x == x0 else step
            right = STEP if x + step == x0 + CHUNK else step
            bottom = STEP if z == z0 else step
            top = STEP if z + step == z0 + CHUNK else step
            ring = (
                [(x, j) for j in range(z, z + step, left)]
                + [(i, z + step) for i in range(x, x + step, top)]
                + [(x + step, j) for j in range(z + step, z, -right)]
                + [(i, z) for i in range(x + step, x, -bottom)]
            )
            center = node(x + step / 2, z + step / 2)
            indices = [node(i, j) for i, j in ring]
            for ia, ib in zip(indices, indices[1:] + indices[:1]):
                ground.indices.extend((center, ia, ib))
    creek_here = x0 <= 44 and x0 + CHUNK >= 12 and z0 <= 24 and z0 + CHUNK >= -72
    if not wet and not creek_here:
        return ground, water

    # Clip each triangle at its zero-depth contour. Adjacent triangles use the
    # same two endpoints, giving water and ground coincident bank positions.
    def water_vertex(x: float, z: float, y: float, depth: float) -> int:
        key = round(x, 7), round(z, 7)
        if key in wids:
            return wids[key]
        if max(abs(x), abs(z)) <= CORE:
            stream = True
            t = 5 / 14 * cos(z / 14) + 2.4 / 31 * cos(z / 31)
            flow = (-t / hypot(1, t), -1 / hypot(1, t))
        else:
            b = world.basin(*world.region(x, z))
            _, _, _, stream, slope = b.fields(x, z)
            norm = hypot(1, slope)
            flow = (
                (
                    (-b.axis_x - b.axis_z * slope) / norm,
                    (-b.axis_z + b.axis_x * slope) / norm,
                )
                if stream
                else (0.0, 0.0)
            )
        i = wids[key] = len(water.vertices)
        water.vertices.append(
            Vertex(
                x=x - x0,
                y=y,
                z=z - z0,
                color=Color(min(1.0, max(0.0, depth) / 2), float(stream), 1),
                u=flow[0],
                v=flow[1],
                normal=_UP,
            )
        )
        return i

    fields = []
    for v in ground.vertices:
        wx, wz = v.x + x0, v.z + z0
        h = world.node(wx, wz).water
        fields.append((wx, wz, h, h - v.y))
    faces = list(ground.indices)
    if creek_here:
        # The protected reserve keeps its fine original render and collision mesh.
        # Clip water against those same vertices and the same quad diagonal.
        xs = [u for u in _AXIS if max(x0, 12) <= u <= min(x0 + CHUNK, 46)]
        zs = [u for u in _AXIS if max(z0, -72) <= u <= min(z0 + CHUNK, 24)]
        start = len(fields)
        for zz in zs:
            yield_stream()
            for xx in xs:
                p = world.node(xx, zz)
                fields.append((xx, zz, p.water, p.water - p.height))
        for jz, zz in enumerate(zs[:-1]):
            for ix, xx in enumerate(xs[:-1]):
                if abs(xx - creek_axis(zz)) > 11:
                    continue
                ia = start + jz * len(xs) + ix
                ib = ia + len(xs)
                faces.extend((ia, ib, ib + 1, ia, ib + 1, ia + 1))
    for j in range(0, len(faces), 3):
        if j % 96 == 0:
            yield_stream()
        polygon = []
        corners = [fields[i] for i in faces[j : j + 3]]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            if a[3] > 0:
                polygon.append(water_vertex(*a))
            if (a[3] > 0) != (b[3] > 0):
                t = a[3] / (a[3] - b[3])
                polygon.append(
                    water_vertex(
                        a[0] + t * (b[0] - a[0]),
                        a[1] + t * (b[1] - a[1]),
                        a[2] + t * (b[2] - a[2]),
                        0.0,
                    )
                )
        for k in range(1, len(polygon) - 1):
            water.indices.extend((polygon[0], polygon[k], polygon[k + 1]))
    return ground, water


def _scatter(
    world: World, cx: int, cz: int
) -> tuple[tuple[_Plant, ...], tuple[Disc, ...]]:
    from .wilderness_art import DEADWOOD, ROCKS, habitat_assets

    plants: list[_Plant] = []
    discs: list[Disc] = []
    rng = Random(mix(world.seed, cx, cz, 721))
    x0, z0 = cx * CHUNK, cz * CHUNK
    local_places = world.nearby_discoveries(x0 + CHUNK / 2, z0 + CHUNK / 2, 55)
    for j in range(6):
        for i in range(6):
            yield_stream()
            x = x0 + 8 * i + rng.uniform(1.3, 6.7)
            z = z0 + 8 * j + rng.uniform(1.3, 6.7)
            if max(abs(x), abs(z)) < 65 or world.water_at(x, z) is not None:
                continue
            if any(
                hypot(p.x - x, p.z - z)
                < (
                    13.0
                    if p.kind == "clearing"
                    else 7
                    if p.kind in ("outcrop", "grove")
                    else 4
                )
                for p in local_places
            ):
                continue
            habitat = world.habitat_at(x, z)
            canopy, floor_set = habitat_assets(habitat)
            chance = {
                "old_growth": 0.77,
                "upland": 0.67,
                "shore": 0.38,
                "storm_gap": 0.35,
            }[habitat]
            y = world.height_at(x, z)
            dx = world.height_at(x + 1, z) - y
            dz = world.height_at(x, z + 1) - y
            if hypot(dx, dz) > 1.05:
                continue
            tint = Color(
                rng.uniform(0.86, 1), rng.uniform(0.91, 1), rng.uniform(0.83, 0.98)
            )
            if rng.random() < chance:
                name = rng.choice(canopy)
                size = rng.uniform(0.63, 1.12)
                plants.append(
                    _Plant(name, x, y - 0.05, z, rng.random() * 360, size, True, tint)
                )
                discs.append((x, z, (0.31 if "alder" in name else 0.48) * size))
            if rng.random() < 0.71:
                # Ground cover grows in patches; the understory species can
                # share a light/moisture pocket under an established tree.
                name = rng.choice(floor_set)
                fx = x + rng.uniform(-2.6, 2.6)
                fz = z + rng.uniform(-2.6, 2.6)
                if world.water_at(fx, fz) is not None or any(
                    hypot(p.x - fx, p.z - fz) < 2.8 for p in local_places
                ):
                    continue
                size = rng.uniform(0.67, 1.24)
                yaw = rng.random() * 360
                plants.append(
                    _Plant(
                        name,
                        fx,
                        world.height_at(fx, fz) - 0.04,
                        fz,
                        yaw,
                        size,
                        False,
                        tint,
                    )
                )
                if name in DEADWOOD or name in ROCKS:
                    if name in ("windfall", "nurse_log"):
                        for k in (-1.8, 0.0, 1.8):
                            discs.append(
                                (
                                    fx + k * size * sin(radians(yaw)),
                                    fz + k * size * cos(radians(yaw)),
                                    0.59 * size,
                                )
                            )
                    elif name not in ("cobbles", "gravel_bar"):
                        discs.append((fx, fz, 0.59 * size))
    for site in local_places:
        if site.kind not in ("grove", "clearing", "outcrop"):
            continue
        names = {
            "grove": (
                "western_hemlock",
                "douglas_fir",
                "western_hemlock",
                "nurse_log",
                "sword_fern",
                "moss_boulder",
                "deer_fern",
            ),
            "clearing": (
                "snag",
                "broken_fir",
                "root_plate",
                "windfall",
                "splintered_stump",
                "fir_seedling",
            ),
            "outcrop": (
                "granite_slab",
                "granite_slab",
                "moss_boulder",
                "cobbles",
                "granite_slab",
            ),
        }
        from .wilderness_art import TALL

        stamp = Random(mix(world.seed, round(site.x), round(site.z), 10914))
        for i, name in enumerate(names[site.kind]):
            angle = 6.2831853 * (i + stamp.random() * 0.4) / len(names[site.kind])
            r = stamp.uniform(4.0, 11.0)
            fx, fz = site.x + r * cos(angle), site.z + r * sin(angle)
            scale = stamp.uniform(1.18, 1.75)
            yaw = stamp.random() * 360
            if not (x0 <= fx < x0 + CHUNK and z0 <= fz < z0 + CHUNK) or world.water_at(
                fx, fz
            ):
                continue
            tall = name in TALL
            plants.append(
                _Plant(
                    name,
                    fx,
                    world.height_at(fx, fz) - 0.04,
                    fz,
                    yaw,
                    scale,
                    tall,
                    WHITE,
                    True,
                )
            )
            if tall or name in ROCKS or name in DEADWOOD:
                discs.append((fx, fz, (0.45 if tall else 0.65) * scale))
    return tuple(plants), tuple(discs)


def _patches(world: World, cx: int, cz: int) -> list[_Plant]:
    plants = [
        _Plant(
            p.name,
            p.x,
            p.y,
            p.z,
            p.yaw,
            p.size,
            False,
            Color(0.88, 0.95, 0.80),
            patch=True,
        )
        for bar in bars(cx, cz)
        for p in bar.plants
    ]
    x0, z0 = cx * CHUNK, cz * CHUNK
    local_places = world.nearby_discoveries(x0 + CHUNK / 2, z0 + CHUNK / 2, 55)
    # Establish patches where moisture and light support them. Reeds can
    # root in shallow water while woodland shrubs only occupy the dry ground.
    pockets = Random(mix(world.seed, cx, cz, 4823))
    for j in range(12):
        for i in range(12):
            yield_stream()
            bx = x0 + 4 * i + pockets.uniform(0.55, 3.45)
            bz = z0 + 4 * j + pockets.uniform(0.55, 3.45)
            bank = world.bank_distance(bx, bz)
            wetbank = -1.7 < bank < 9.0
            if max(abs(bx), abs(bz)) < 65 and not wetbank:
                continue
            noise = value_noise(bx / 9 + 43, bz / 12 + 59)
            kinds: tuple[str, ...]
            if wetbank:
                chance = 0.85 if bank < 3 else 0.65
                kinds = (
                    ("rush", "reed_clump", "sedge", "cobbles", "gravel_bar")
                    if bank < 2.8
                    else ("sedge", "deer_fern", "salal", "cobbles", "huckleberry")
                )
                count = pockets.randint(3, 6)
                if any(
                    d.kind == "ford" and hypot(bx - d.x, bz - d.z) < 6
                    for d in local_places
                ):
                    kinds = ("cobbles", "sedge")
                    count = 2
            else:
                habitat = world.habitat_at(bx, bz)
                chance = {
                    "old_growth": 0.57,
                    "storm_gap": 0.58,
                    "upland": 0.28,
                    "shore": 0.42,
                }[habitat]
                kinds = {
                    "old_growth": (
                        "sword_fern",
                        "sword_fern",
                        "deer_fern",
                        "salal",
                        "fir_seedling",
                    ),
                    "storm_gap": (
                        "salal",
                        "huckleberry",
                        "fir_seedling",
                        "sedge",
                        "deer_fern",
                    ),
                    "upland": ("salal", "huckleberry", "sedge", "fir_seedling"),
                    "shore": ("sedge", "salal", "rush"),
                }[habitat]
                count = pockets.randint(3, 6)
            if pockets.random() > chance + 0.32 * noise:
                continue
            species = pockets.choice(kinds)
            for member in range(count):
                name = (
                    species
                    if member < 3 or pockets.random() < 0.55
                    else pockets.choice(kinds)
                )
                if member > 1 and name in ("gravel_bar", "cobbles"):
                    name = "rush" if wetbank else "sedge"
                angle = pockets.uniform(0, 6.2831853)
                radius = pockets.uniform(0.05, 1.85)
                fx = min(x0 + CHUNK - 0.15, max(x0 + 0.15, bx + radius * cos(angle)))
                fz = min(z0 + CHUNK - 0.15, max(z0 + 0.15, bz + radius * sin(angle)))
                water = world.water_at(fx, fz)
                if water is not None and (
                    water.depth > 0.37
                    or name
                    not in ("reed_clump", "sedge", "rush", "cobbles", "gravel_bar")
                ):
                    continue
                size = pockets.uniform(0.68, 1.30) * (1.14 if wetbank else 1.0)
                tint = Color(
                    pockets.uniform(0.86, 1),
                    pockets.uniform(0.87, 1),
                    pockets.uniform(0.79, 0.95),
                )
                plants.append(
                    _Plant(
                        name,
                        fx,
                        world.height_at(fx, fz) - 0.025,
                        fz,
                        pockets.random() * 360,
                        size,
                        False,
                        tint,
                        False,
                        True,
                    )
                )
    return plants


class _PlantBatch:
    """Write directly into the native vertex layout as each rigid plant is placed."""

    def __init__(self, part: SceneObject) -> None:
        self.part = part
        self.data = bytearray()
        self.indices: list[int] = []
        self.bounds = (float("inf"),) * 3 + (-float("inf"),) * 3

    def add(
        self, part: SceneObject, p: _Plant, x: float, z: float, co: float, si: float
    ) -> None:
        source = part.mesh
        assert isinstance(source, PreparedMesh)
        start = len(self.data) // _VERTEX.size
        self.indices.extend(start + i for i in source.indices)
        pack = _VERTEX.pack
        append = self.data.extend
        scale = p.size
        red, green, blue = p.tint
        for index, (vx, vy, vz, r, g, b, u, v, nx, ny, nz) in enumerate(
            _VERTEX.iter_unpack(source.vertex_bytes())
        ):
            if index and index % 192 == 0:
                yield_stream()
            append(
                pack(
                    x + scale * (vx * co + vz * si),
                    p.y + scale * vy,
                    z + scale * (vz * co - vx * si),
                    r * red,
                    g * green,
                    b * blue,
                    u,
                    v,
                    nx * co + nz * si,
                    ny,
                    nz * co - nx * si,
                )
            )
        # Rotating the source AABB is conservative and avoids rescanning the batch.
        x0, y0, z0, x1, y1, z1 = source.bounds
        center_x = x + scale * ((x0 + x1) * co + (z0 + z1) * si) * 0.5
        center_z = z + scale * ((z0 + z1) * co - (x0 + x1) * si) * 0.5
        half_x = scale * ((x1 - x0) * abs(co) + (z1 - z0) * abs(si)) * 0.5
        half_z = scale * ((z1 - z0) * abs(co) + (x1 - x0) * abs(si)) * 0.5
        xa, ya, za, xb, yb, zb = self.bounds
        self.bounds = (
            min(xa, center_x - half_x),
            min(ya, p.y + scale * y0),
            min(za, center_z - half_z),
            max(xb, center_x + half_x),
            max(yb, p.y + scale * y1),
            max(zb, center_z + half_z),
        )

    def finish(self, anchor: Transform) -> SceneObject:
        mat = self.part.material
        if isinstance(mat, ForestMaterial) and mat.casts:
            mat = replace(mat, casts=False)
        xa, ya, za, xb, yb, zb = self.bounds
        mesh = PreparedMesh.from_packed(
            bytes(self.data), self.indices, (xa, ya, za, xb, yb, zb)
        )
        return SceneObject(
            mesh=mesh,
            position=Position(),
            transform=anchor,
            texture=self.part.texture,
            material=mat,
        )


def _plant_objects(
    plants: tuple[_Plant, ...], cx: int, cz: int, lod: int, anchor: Transform
) -> list[SceneObject]:
    from .wilderness_art import asset_parts

    result = []
    batches: dict[tuple[int, int], _PlantBatch] = {}
    groups: list[_PlantBatch] = []
    for p in plants:
        yield_stream()
        if p.patch and lod > 0:
            continue
        if not p.tree and lod >= 1 and not p.featured:
            continue
        # Stand geometry stays detailed around the walker. Large fir hero
        # variants are reserved for the authored opening.
        tier = 2 if lod or p.patch else 1
        if (
            (not p.tree or (p.featured and p.name != "douglas_fir"))
            and lod == 0
            and not p.patch
        ):
            tier = 0
        yaw = radians(p.yaw)
        co, si = cos(yaw), sin(yaw)
        px, pz = p.x - cx * CHUNK, p.z - cz * CHUNK
        for part in asset_parts(p.name, tier):
            if lod == 0 and not p.patch:
                result.append(
                    replace(
                        part,
                        position=Position(x=px, y=p.y, z=pz),
                        transform=anchor,
                        rotation_y_degrees=p.yaw,
                        scale=Scale(x=p.size, y=p.size, z=p.size),
                        tint=p.tint,
                    )
                )
                continue
            key = id(part.texture), id(part.material)
            batch = batches.get(key)
            if (
                batch is None
                or len(batch.data) // _VERTEX.size + len(part.mesh.vertices) > 65000
            ):
                batch = batches[key] = _PlantBatch(part)
                groups.append(batch)
            batch.add(part, p, px, pz, co, si)
    result.extend(batch.finish(anchor) for batch in groups)
    return result


@dataclass(slots=True)
class _Tile:
    lod: int
    anchor: Transform
    ground: tuple[SceneObject, ...]
    water: tuple[SceneObject, ...]
    plants: tuple[SceneObject, ...]


@dataclass(slots=True)
class _Backdrop:
    ground: SceneObject
    sectors: dict[Sector, tuple[SceneObject, ...]]


def _near_sector(x: int, z: int, side: int, cx: int, cz: int) -> bool:
    return (
        x <= cx + _RADIUS
        and x + side > cx - _RADIUS
        and z <= cz + _RADIUS
        and z + side > cz - _RADIUS
    )


class WildernessStream:
    """At most a seven-by-seven ring plus a lightweight outer mountain mesh."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.origin = (0, 0)
        self._tiles: dict[TileKey, _Tile] = {}
        self._center: TileKey | None = None
        self._queue: list[tuple[int, int, int]] = []
        self._required: dict[TileKey, int] = {}
        self._jobs = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="alderwatch-terrain",
            initializer=start_stream_worker,
        )
        self._pending: tuple[int, int, int, Future[_Tile]] | None = None
        self._backdrop: tuple[TileKey, Future[_Backdrop]] | None = None
        self._horizon_anchor = Transform()
        self._ready: dict[TileKey, _Tile] = {}
        self._publish_after = 0.0
        self._scatter = lru_cache(maxsize=98)(lambda x, z: _scatter(world, x, z))
        self._field = lru_cache(maxsize=68)(self._field_layout)
        self._field_mesh = lru_cache(maxsize=35)(
            lambda x, z, lod: field_mesh(world, x, z, self._field(x, z), lod)
        )

        def geometry(x: int, z: int, lod: int) -> tuple[MeshData, MeshData]:
            floor_mesh, water_mesh = _terrain(world, x, z, lod)
            return PreparedMesh.from_mesh(floor_mesh), PreparedMesh.from_mesh(
                water_mesh
            )

        self._geometry = lru_cache(maxsize=86)(geometry)
        self.terrain: list[SceneObject] = []
        self.water: list[SceneObject] = []
        self.plants: list[SceneObject] = []
        self.obstacles: tuple[Disc, ...] = ()
        self._horizon: _Backdrop | None = None
        self._outer_stand = lru_cache(maxsize=360)(self._far_trees)
        self._sector = lru_cache(maxsize=88)(self._crown_sector)
        self._debris_cell = lru_cache(maxsize=34)(self._make_debris_cell)
        self._debris_center: TileKey | None = None
        self._debris: tuple[SceneObject, ...] = ()
        self._debris_job: tuple[TileKey, Future[tuple[SceneObject, ...]]] | None = None

    def _make_debris_cell(self, cx: int, cz: int) -> tuple[SceneObject, ...]:
        from .root_beds import root_bed
        from .trail_materials import trail_texture
        from .vegetation import trunk_obstacles
        from .wilderness_art import asset_parts

        x, z = cx * FLOOR_CELL, cz * FLOOR_CELL
        field = self._scatter(x // CHUNK, z // CHUNK)[0]
        trunks = [
            (p.x, p.z, (0.31 if "alder" in p.name else 0.48) * p.size)
            for p in field
            if p.tree
        ]
        if -CORE - FLOOR_CELL < x <= CORE and -CORE - FLOOR_CELL < z <= CORE:
            trunks.extend(trunk_obstacles())
        mesh = debris_mesh(self.world, cx, cz, trunks)
        base = asset_parts("granite_slab", 2)[0]
        assert isinstance(base.material, ForestMaterial)
        roots = root_bed(self.world, x, z, FLOOR_CELL, trunks)
        return tuple(
            SceneObject(
                mesh=part,
                position=Position(x=x, z=z),
                transform=self._horizon_anchor,
                texture=tex,
                material=material,
            )
            for part, tex, material in (
                (mesh, base.texture, replace(base.material, casts=False)),
                (
                    roots,
                    trail_texture("fir_bark"),
                    ForestMaterial(kind="root_bark", casts=True),
                ),
            )
            if part is not None
        )

    def _field_layout(self, cx: int, cz: int) -> StoneField:
        from .vegetation import trunk_obstacles

        field = self._scatter(cx, cz)[0]
        trunks = [
            (p.x, p.z, (0.31 if "alder" in p.name else 0.48) * p.size)
            for p in field
            if p.tree
        ]
        if -CORE - CHUNK < cx * CHUNK <= CORE and -CORE - CHUNK < cz * CHUNK <= CORE:
            trunks.extend(trunk_obstacles())
        wood = tuple(
            (p.x, p.z)
            for p in field
            if p.name in ("nurse_log", "windfall", "root_plate")
        )
        return field_layout(self.world, cx, cz, tuple(trunks), wood)

    def _near_debris(self, cx: int, cz: int) -> tuple[SceneObject, ...]:
        return tuple(
            obj
            for j in range(cz - 1, cz + 2)
            for i in range(cx - 1, cx + 2)
            for obj in self._debris_cell(i, j)
        )

    def _update_debris(self, x: float, z: float, initial: bool) -> bool:
        center = floor(x / FLOOR_CELL), floor(z / FLOOR_CELL)
        if initial:
            if self._debris_job is not None:
                self._debris_job[1].cancel()
                self._debris_job = None
            self._debris = self._near_debris(*center)
            self._debris_center = center
            return True
        if self._debris_job is not None and self._debris_job[1].done():
            target, job = self._debris_job
            self._debris_job = None
            stand = job.result()
            if center == target:
                self._debris = stand
                self._debris_center = center
                return True
        if center != self._debris_center and self._debris_job is None:
            self._debris_job = center, self._jobs.submit(self._near_debris, *center)
        return False

    def _tile(self, cx: int, cz: int, lod: int) -> _Tile:
        x0, z0 = cx * CHUNK, cz * CHUNK
        anchor = Transform(
            position=Position(x=x0 - self.origin[0], z=z0 - self.origin[1])
        )
        ground, water = self._geometry(cx, cz, 2 if lod == 2 else 0)
        g = (
            (
                SceneObject(
                    position=Position(),
                    transform=anchor,
                    mesh=ground,
                    texture=shore_texture(),
                    material=_FLOOR,
                ),
            )
            if ground.indices
            else ()
        )
        w = (
            (
                SceneObject(
                    position=Position(), transform=anchor, mesh=water, material=_WATER
                ),
            )
            if water.indices
            else ()
        )
        field = self._scatter(cx, cz)[0]
        if lod == 0:
            field = (*field, *_patches(self.world, cx, cz))
        plants = _plant_objects(field, cx, cz, lod, anchor)
        if lod == 0:
            from .fine_ground_plants import fine_ground_plants

            plants.extend(
                fine_ground_plants(
                    self.world, cx, cz, anchor, self._field(cx, cz).obstacles
                )
            )
        if lod < 2:
            stones = self._field_mesh(cx, cz, lod)
            if stones is not None:
                from .wilderness_art import asset_parts

                surface = asset_parts("granite_slab", 2)[0]
                assert isinstance(surface.material, ForestMaterial)
                material = (
                    surface.material
                    if lod == 0
                    else replace(surface.material, casts=False)
                )
                plants.append(
                    replace(surface, mesh=stones, transform=anchor, material=material)
                )
        return _Tile(lod, anchor, g, w, tuple(plants))

    def _far_trees(self, ix: int, iz: int) -> tuple[_Plant, ...]:
        """Four-triangle species crowns rooted to the distant 48 m terrain triangles."""
        from .wilderness_art import habitat_assets

        world = self.world
        x0, z0 = ix * CHUNK, iz * CHUNK
        a, b, c, d = (
            world.height_at(x0 + i, z0 + j)
            for i, j in ((0, 0), (0, CHUNK), (CHUNK, CHUNK), (CHUNK, 0))
        )
        rng = Random(mix(world.seed, ix, iz, 1351))
        stand = []
        for j in range(4):
            yield_stream()
            for i in range(4):
                u = (i + rng.uniform(0.07, 0.93)) / 4
                v = (j + rng.uniform(0.07, 0.93)) / 4
                x, z = x0 + u * CHUNK, z0 + v * CHUNK
                habitat = world.habitat_at(x, z)
                if (
                    rng.random() > (0.6 if habitat == "storm_gap" else 0.88)
                    or world.bank_distance(x, z) < 0
                ):
                    continue
                species = rng.choice(habitat_assets(habitat)[0])
                y = (
                    (1 - v) * a + (v - u) * b + u * c
                    if v >= u
                    else (1 - u) * a + (u - v) * d + v * c
                )
                shade = rng.uniform(0.78, 0.97)
                stand.append(
                    _Plant(
                        species,
                        x,
                        y - 0.18,
                        z,
                        rng.uniform(0, 360),
                        rng.uniform(0.65, 1.18),
                        True,
                        Color(shade * 0.86, shade, shade * 0.89),
                    )
                )
        return tuple(stand)

    def _crown_sector(self, x: int, z: int, side: int) -> tuple[SceneObject, ...]:
        plants = tuple(
            p
            for j in range(z, z + side)
            for i in range(x, x + side)
            for p in self._outer_stand(i, j)
        )
        position = Position(x=x * CHUNK, z=z * CHUNK)
        return tuple(
            replace(obj, position=position)
            for obj in _plant_objects(plants, x, z, 2, self._horizon_anchor)
        )

    def _mountains(self, cx: int, cz: int) -> _Backdrop:
        # Far ground closes the horizon outside the streamed forest. The
        # unshared inner edge has a short vertical skirt facing the camera.
        extent = 11
        x0, z0 = cx * CHUNK, cz * CHUNK
        mesh = MeshData([], [])
        shared: dict[tuple[int, int], int] = {}

        def point(i: int, j: int) -> int:
            key = i, j
            if key in shared:
                return shared[key]
            x, z = x0 + i * CHUNK, z0 + j * CHUNK
            y = self.world.height_at(x, z)
            shade = 0.16 + 0.07 * value_noise(x / 67, z / 77)
            idx = shared[key] = len(mesh.vertices)
            mesh.vertices.append(
                Vertex(
                    x=i * CHUNK,
                    y=y,
                    z=j * CHUNK,
                    color=Color(shade, shade * 1.38, shade * 1.17),
                    normal=_UP,
                )
            )
            return idx

        for j in range(-extent, extent + 1):
            yield_stream()
            for i in range(-extent, extent + 1):
                if max(abs(i), abs(j)) <= _RADIUS:
                    # A lower, coarse floor also covers incoming terrain while
                    # its detailed replacement is still being prepared.
                    quad = []
                    for a, b in ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)):
                        v = mesh.vertices[point(a, b)]
                        quad.append(len(mesh.vertices))
                        mesh.vertices.append(replace(v, y=v.y - 60))
                    mesh.indices.extend(
                        (quad[0], quad[1], quad[2], quad[0], quad[2], quad[3])
                    )
                    continue
                a, b, c, d = (
                    point(i, j),
                    point(i, j + 1),
                    point(i + 1, j + 1),
                    point(i + 1, j),
                )
                mesh.indices.extend((a, b, c, a, c, d))
        # Stitch the horizon's inner boundary to the same three-metre samples
        # as the streamed terrain. Even steep mountain shoulders stay closed.
        r = _RADIUS
        for i in range(-r, r + 1):
            for ax, az, bx, bz in (
                (i, -r, i + 1, -r),
                (i, r + 1, i + 1, r + 1),
                (-r, i, -r, i + 1),
                (r + 1, i, r + 1, i + 1),
            ):
                yield_stream()
                v0, v1 = mesh.vertices[point(ax, az)], mesh.vertices[point(bx, bz)]
                for k in range(CHUNK // STEP):
                    t0, t1 = k * STEP / CHUNK, (k + 1) * STEP / CHUNK
                    start = len(mesh.vertices)
                    for t in (t0, t1):
                        xx = v0.x + t * (v1.x - v0.x)
                        zz = v0.z + t * (v1.z - v0.z)
                        height = v0.y + t * (v1.y - v0.y)
                        actual = self.world.height_at(x0 + xx, z0 + zz)
                        for yy in (height, actual):
                            mesh.vertices.append(
                                Vertex(x=xx, y=yy, z=zz, color=v0.color, normal=_UP)
                            )
                    mesh.indices.extend(
                        (start, start + 1, start + 2, start + 2, start + 1, start + 3)
                    )
        terrain = SceneObject(
            position=Position(x=x0, z=z0),
            transform=self._horizon_anchor,
            mesh=PreparedMesh.from_mesh(mesh),
            material=_DISTANT,
        )
        # Cache world-aligned stands. Only squares along the live chunk edge
        # have to subdivide; the rest retain their native buffers and transforms.
        sectors: dict[Sector, tuple[SceneObject, ...]] = {}

        def add(x: int, z: int, side: int) -> None:
            yield_stream()
            if not _near_sector(x, z, side, cx, cz):
                sectors[x, z, side] = self._sector(x, z, side)
            elif side > 1 and not (
                cx - _RADIUS <= x
                and x + side <= cx + _RADIUS + 1
                and cz - _RADIUS <= z
                and z + side <= cz + _RADIUS + 1
            ):
                half = side // 2
                for dx, dz in ((0, 0), (0, half), (half, 0), (half, half)):
                    add(x + dx, z + dz, half)

        left = ((cx - 8 + 2) // 4) * 4
        top = ((cz - 8 + 2) // 4) * 4
        for j in range(top, top + 16, 4):
            for i in range(left, left + 16, 4):
                add(i, j, 4)
        return _Backdrop(terrain, sectors)

    @property
    def resident_count(self) -> int:
        return len(self._tiles)

    def chunk_obstacles(self, cx: int, cz: int) -> tuple[Disc, ...]:
        """Absolute metre coordinates, available independently from render residency."""
        return (*self._scatter(cx, cz)[1], *self._field(cx, cz).obstacles)

    def close(self) -> None:
        self._jobs.shutdown(wait=True, cancel_futures=True)

    def update(self, x: float, z: float) -> bool:
        center = floor(x / CHUNK), floor(z / CHUNK)
        changed = center != self._center
        initial = (
            self._center is None
            or max(abs(center[i] - self._center[i]) for i in (0, 1)) > 1
        )
        if changed:
            self._center = center
            cx, cz = center
            previous_origin = self.origin
            self.origin = (floor((x + 192) / 384) * 384, floor((z + 192) / 384) * 384)
            if self.origin != previous_origin:
                self._horizon_anchor.position = Position(
                    x=-self.origin[0], z=-self.origin[1]
                )
            required = self._required = {
                (cx + i, cz + j): (
                    0
                    if max(abs(i), abs(j)) <= 1
                    else 1
                    if max(abs(i), abs(j)) == 2
                    else 2
                )
                for j in range(-_RADIUS, _RADIUS + 1)
                for i in range(-_RADIUS, _RADIUS + 1)
            }
            self._tiles = {
                key: tile for key, tile in self._tiles.items() if key in required
            }
            if self.origin != previous_origin:
                for key, tile in self._tiles.items():
                    tile.anchor.position = Position(
                        x=key[0] * CHUNK - self.origin[0],
                        z=key[1] * CHUNK - self.origin[1],
                    )
            self._ready = {
                key: t for key, t in self._ready.items() if required.get(key) == t.lod
            }
            self._queue = sorted(
                (
                    (i, j, lod)
                    for (i, j), lod in required.items()
                    if ((i, j) not in self._tiles or self._tiles[i, j].lod != lod)
                    and (i, j) not in self._ready
                ),
                key=lambda v: (v[2], (v[0] - cx) ** 2 + (v[1] - cz) ** 2),
                reverse=True,
            )
            self.obstacles = tuple(
                disc
                for i in range(cx - 1, cx + 2)
                for j in range(cz - 1, cz + 2)
                for disc in self.chunk_obstacles(i, j)
            )
            if initial:
                self._horizon = self._mountains(cx, cz)
            elif self._backdrop is None:
                self._backdrop = (center, self._jobs.submit(self._mountains, cx, cz))
        if initial:
            while self._queue:
                i, j, lod = self._queue.pop()
                self._tiles[i, j] = self._tile(i, j, lod)
        else:
            if self._backdrop is not None and self._backdrop[1].done():
                hc, back = self._backdrop
                obj = back.result()
                self._backdrop = None
                if hc == center:
                    self._horizon = obj
                    changed = True
                else:
                    self._backdrop = (
                        center,
                        self._jobs.submit(self._mountains, *center),
                    )
            if self._pending is not None and self._pending[3].done():
                i, j, lod, job = self._pending
                ready = job.result()
                self._pending = None
                if self._required.get((i, j)) == lod:
                    self._ready[i, j] = ready
            if self._pending is None:
                while self._queue:
                    i, j, lod = self._queue.pop()
                    if (i, j) not in self._tiles or self._tiles[i, j].lod != lod:
                        self._pending = (
                            i,
                            j,
                            lod,
                            self._jobs.submit(self._tile, i, j, lod),
                        )
                        break
        # Coalesce successive small arrivals into one scene/GPU replacement.
        # Cap the accumulated work so a later frame never receives a whole ring.
        if self._ready and (
            changed
            or monotonic() >= self._publish_after
            or len(self._ready) >= 4
            or (not self._queue and self._pending is None)
        ):
            for (i, j), ready in self._ready.items():
                ready.anchor.position = Position(
                    x=i * CHUNK - self.origin[0], z=j * CHUNK - self.origin[1]
                )
                self._tiles[i, j] = ready
            self._ready.clear()
            self._publish_after = monotonic() + 0.1
            changed = True
        changed = self._update_debris(x, z, initial) or changed
        if changed:
            self.terrain = [o for t in self._tiles.values() for o in t.ground]
            self.water = [o for t in self._tiles.values() for o in t.water]
            self.plants = [o for t in self._tiles.values() for o in t.plants]
            self.plants.extend(self._debris)
            if self._horizon is not None:
                self.terrain.append(self._horizon.ground)
                self.plants.extend(
                    obj
                    for sector, stand in self._horizon.sectors.items()
                    if not _near_sector(*sector, *center)
                    for obj in stand
                )
        return changed
