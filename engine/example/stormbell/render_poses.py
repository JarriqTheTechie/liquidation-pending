"""Sample each Stormbell skeleton once for its cloth, hair, face, shadow and ink."""

from collections.abc import Callable
from math import hypot

from engine import _visibility as visibility
from engine.geometry import Matrix, MeshData, Transform, _axes, _inverse_affine, compose
from engine.scene import _WorldPlacement

type Joints = tuple[tuple[Transform, Matrix], ...]


def affine(left: Matrix, right: Matrix) -> Matrix:
    """Multiply joint transforms with their fixed homogeneous row."""
    a, b, c, _, d, e, f, _, g, h, i, _, x, y, z, _ = left
    j, k, l, _, m, n, o, _, p, q, r, _, u, v, w, _ = right
    return (
        a * j + d * k + g * l,
        b * j + e * k + h * l,
        c * j + f * k + i * l,
        0,
        a * m + d * n + g * o,
        b * m + e * n + h * o,
        c * m + f * n + i * o,
        0,
        a * p + d * q + g * r,
        b * p + e * q + h * r,
        c * p + f * q + i * r,
        0,
        a * u + d * v + g * w + x,
        b * u + e * v + h * w + y,
        c * u + f * v + i * w + z,
        1,
    )


def joint_local(node: Transform) -> Matrix:
    # All character clips use local TRS; the full engine path handles a
    # reparented attachment carrying nonzero shear.
    if node.shear.xy or node.shear.xz or node.shear.yz:
        return node._local_matrix()
    cp, sp = _axes(node.pitch_degrees)
    cy, sy = _axes(node.rotation_y_degrees)
    cr, sr = _axes(node.roll_degrees)
    sx, sy_scale, sz = node.scale.x, node.scale.y, node.scale.z
    roll_x, roll_y = cr * sx, sr * sx
    across_x, across_y = -sr * sy_scale, cr * sy_scale
    at = node.position
    return (
        cy * roll_x - sy * sp * roll_y,
        cp * roll_y,
        -sy * roll_x - cy * sp * roll_y,
        0,
        cy * across_x - sy * sp * across_y,
        cp * across_y,
        -sy * across_x - cy * sp * across_y,
        0,
        sy * cp * sz,
        sp * sz,
        cy * cp * sz,
        0,
        at.x,
        at.y,
        at.z,
        1,
    )


def enclose(a: visibility.Bounds, b: visibility.Bounds) -> visibility.Bounds:
    return (
        min(a[0], b[0]),
        min(a[1], b[1]),
        min(a[2], b[2]),
        max(a[3], b[3]),
        max(a[4], b[4]),
        max(a[5], b[5]),
    )


class FramePoses:
    def __init__(self) -> None:
        self.tick = 0
        self.matrices: dict[int, Matrix] = {}
        self.frusta: tuple[list[visibility.Plane], ...] = ()
        # Inverse-bind reach belongs to immutable mesh data and survives HUD and
        # placement revisions. Retaining the mesh prevents an id-reuse collision.
        self.reaches: dict[
            tuple[int, tuple[Matrix, ...]], tuple[MeshData, list[float]]
        ] = {}

    def begin(self) -> None:
        self.tick += 1
        self.matrices.clear()

    def matrix(self, node: Transform) -> Matrix:
        key = id(node)
        result = self.matrices.get(key)
        if result is None:
            result = joint_local(node)
            if node.parent is not None:
                result = affine(self.matrix(node.parent), result)
            self.matrices[key] = result
        return result


class Rig:
    def __init__(self, joints: Joints, bounds: visibility.Bounds) -> None:
        self.joints = joints
        self.extents = bounds
        self.tick = -1
        self.world_joints: tuple[Matrix, ...] = ()
        self.palettes: dict[Matrix, tuple[Matrix, ...]] = {}
        self.bounds = bounds
        self.reach = [0.0] * len(joints)
        self.chain: list[tuple[int, int, Transform]] = []
        self.checked = -1
        self.outside: visibility.Bounds | None = None

    def build_chain(self) -> None:
        indices = {id(node): i for i, (node, _) in enumerate(self.joints)}
        remaining = set(range(1, len(self.joints)))
        while remaining:
            accepted = []
            for index in remaining:
                node = self.joints[index][0]
                parent = indices.get(id(node.parent))
                if parent is not None and parent not in remaining:
                    self.chain.append((index, parent, node))
                    accepted.append(index)
            if not accepted:
                # A skeleton with disconnected roots takes the exact pose path.
                self.chain.clear()
                return
            remaining.difference_update(accepted)

    def rejected(self, frame: FramePoses) -> visibility.Bounds | None:
        if self.checked == frame.tick:
            return self.outside
        self.checked = frame.tick
        self.outside = None
        if not frame.frusta or not self.chain:
            return None
        # A bone cannot reach beyond the sum of its ancestor segment lengths.
        # Include the longest actual weighted vertex offset at every joint.
        distances = [0.0] * len(self.joints)
        stretches = [1.0] * len(self.joints)
        radius = self.reach[0]
        for index, parent, node in self.chain:
            if node.parent is not self.joints[parent][0]:
                return None
            distance = distances[parent] + stretches[parent] * node.position.length()
            scale = node.scale
            stretch = stretches[parent] * max(abs(scale.x), abs(scale.y), abs(scale.z))
            shear = node.shear
            stretch *= 1 + abs(shear.xy) + abs(shear.xz) + abs(shear.yz)
            distances[index], stretches[index] = distance, stretch
            radius = max(radius, distance + stretch * self.reach[index])
        world = frame.matrix(self.joints[0][0])
        # Project the enclosing sphere on each world axis (including root scale).
        dx, dy, dz = (
            radius * hypot(world[k], world[k + 4], world[k + 8]) + 0.002
            for k in range(3)
        )
        x, y, z = world[12:15]
        bounds = x - dx, y - dy, z - dz, x + dx, y + dy, z + dz
        if not any(visibility.visible(bounds, planes) for planes in frame.frusta):
            self.outside = bounds
        return self.outside

    def palette(self, frame: FramePoses, world: Matrix) -> tuple[Matrix, ...]:
        if self.tick != frame.tick:
            self.tick = frame.tick
            self.palettes.clear()
            self.world_joints = tuple(
                affine(frame.matrix(p), bind) for p, bind in self.joints
            )
            # One conservative bound covers the costume, hair and face primitives.
            # Test the actual animated joint transforms, including scale and shear.
            boxes = iter(
                visibility.world_bounds(joint, self.extents)
                for joint in self.world_joints
            )
            bounds = next(boxes)
            for box in boxes:
                bounds = enclose(bounds, box)
            self.bounds = bounds
        palette = self.palettes.get(world)
        if palette is None:
            inverse = _inverse_affine(world)
            palette = tuple(affine(inverse, joint) for joint in self.world_joints)
            self.palettes[world] = palette
        return palette


class SkinnedPlacement(_WorldPlacement):
    __slots__ = ("frame", "last_tick", "rig")

    def __init__(self, base: _WorldPlacement, frame: FramePoses, rig: Rig) -> None:
        super().__init__(
            base.obj,
            base.buffers,
            base.texture,
            base.base_texture,
            base.local,
            base.extents,
        )
        self.frame, self.rig, self.last_tick = frame, rig, -1

    def update_pose(self, matrix: Callable[[Transform], Matrix] | None = None) -> None:
        if self.frame.tick == self.last_tick:
            return
        self.last_tick = self.frame.tick
        outside = self.rig.rejected(self.frame)
        if outside is not None:
            self.bounds, self.palette = outside, ()
            return
        transform = self.obj.transform
        world = (
            compose(self.frame.matrix(transform), self.local)
            if transform
            else self.local
        )
        self.palette = self.rig.palette(self.frame, world)
        self.bounds = self.rig.bounds
        if world != self.world:
            self.world = world
            self.packed_world = None
            self.last_view = ()


def share_rigs(placements: list[_WorldPlacement], frame: FramePoses) -> None:
    rigs: dict[tuple[tuple[int, Matrix], ...], Rig] = {}
    active: set[tuple[int, tuple[Matrix, ...]]] = set()
    for i, base in enumerate(placements):
        joints = base.obj._joints
        if joints:
            # Primitive resolution builds fresh tuples around the same animated nodes.
            signature = tuple((id(node), bind) for node, bind in joints)
            rig = rigs.get(signature)
            if rig is None:
                rig = rigs[signature] = Rig(joints, base.extents)
            else:
                rig.extents = enclose(rig.extents, base.extents)
            binds = tuple(bind for _, bind in joints)
            key = id(base.obj.mesh), binds
            active.add(key)
            if key not in frame.reaches:
                frame.reaches[key] = base.obj.mesh, joint_reaches(base.obj.mesh, binds)
            for j, radius in enumerate(frame.reaches[key][1]):
                rig.reach[j] = max(rig.reach[j], radius)
            placements[i] = SkinnedPlacement(base, frame, rig)
    for rig in rigs.values():
        rig.build_chain()
    for key in frame.reaches.keys() - active:
        del frame.reaches[key]


def joint_reaches(geometry: MeshData, binds: tuple[Matrix, ...]) -> list[float]:
    radii = [0.0] * len(binds)
    for vertex in geometry.vertices:
        skin = vertex.skin
        if skin is None:
            continue
        x, y, z = vertex.x, vertex.y, vertex.z
        for j, weight in zip(skin.joints, skin.weights, strict=True):
            if weight > 0:
                m = binds[j]
                radius = hypot(
                    m[0] * x + m[4] * y + m[8] * z + m[12],
                    m[1] * x + m[5] * y + m[9] * z + m[13],
                    m[2] * x + m[6] * y + m[10] * z + m[14],
                )
                radii[j] = max(radii[j], radius)
    return radii
