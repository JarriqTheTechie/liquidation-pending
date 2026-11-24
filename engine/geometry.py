"""Geometry in model coordinates, measured in meters."""

from array import array
from dataclasses import dataclass, field
from functools import lru_cache
from math import atan2, cos, degrees, hypot, isfinite, radians, sin
from typing import NamedTuple


class Color(NamedTuple):
    """Red, green, and blue intensities, each from 0 to 1."""

    red: float
    green: float
    blue: float


WHITE = Color(red=1, green=1, blue=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Position:
    """Meters from the origin. Positive x is right, y is up, and z is forward."""

    x: float = 0
    y: float = 0
    z: float = 0

    def __add__(self, other: "Position") -> "Position":
        return Position(x=self.x + other.x, y=self.y + other.y, z=self.z + other.z)

    def __sub__(self, other: "Position") -> "Position":
        return Position(x=self.x - other.x, y=self.y - other.y, z=self.z - other.z)

    def scaled(self, factor: float) -> "Position":
        return Position(x=self.x * factor, y=self.y * factor, z=self.z * factor)

    def dot(self, other: "Position") -> float:
        return self.x * other.x + self.y * other.y + self.z * other.z

    def cross(self, other: "Position") -> "Position":
        return Position(x=self.y * other.z - self.z * other.y, y=self.z * other.x - self.x * other.z,
                        z=self.x * other.y - self.y * other.x)

    def length(self) -> float:
        return hypot(self.x, self.y, self.z)


@dataclass(frozen=True, slots=True, kw_only=True)
class Scale:
    x: float = 1
    y: float = 1
    z: float = 1

    def __post_init__(self) -> None:
        if not all(isfinite(n) and n != 0 for n in (self.x, self.y, self.z)):
            raise ValueError("Scale factors must be finite and nonzero")


type Matrix = tuple[float, ...]  # Four consecutive columns, column vectors.


@lru_cache(maxsize=512)
def _axes(degrees: float) -> tuple[float, float]:
    if not isfinite(degrees):
        raise ValueError("Rotation angles must be finite")
    turn = degrees % 360
    if turn % 90 == 0:
        return ((1, 0), (0, 1), (-1, 0), (0, -1))[int(turn // 90)]
    angle = radians(turn)
    return cos(angle), sin(angle)


@lru_cache(maxsize=1024)
def compose(left: Matrix, right: Matrix) -> Matrix:
    return tuple(left[row] * right[column] + left[row + 4] * right[column + 1]
                 + left[row + 8] * right[column + 2] + left[row + 12] * right[column + 3]
                 for column in (0, 4, 8, 12) for row in range(4))


@lru_cache(maxsize=1024)
def pose_matrix(position: Position, pitch: float, yaw: float, roll: float, scale: Scale) -> Matrix:
    # Apply scale, local roll, pitch (positive looks up), then world yaw.
    cp, sp = _axes(pitch)
    cy, sy = _axes(yaw)
    cr, sr = _axes(roll)
    roll_scale = (cr * scale.x, sr * scale.x, 0, 0,
                  -sr * scale.y, cr * scale.y, 0, 0,
                  0, 0, scale.z, 0,
                  0, 0, 0, 1)
    pitch_rotation = (1, 0, 0, 0, 0, cp, -sp, 0, 0, sp, cp, 0, 0, 0, 0, 1)
    yaw_translation = (cy, 0, -sy, 0, 0, 1, 0, 0, sy, 0, cy, 0,
                       position.x, position.y, position.z, 1)
    return compose(yaw_translation, compose(pitch_rotation, roll_scale))


def _column(m: Matrix, start: int) -> Position:
    return Position(x=m[start], y=m[start + 1], z=m[start + 2])


def _transform_point(m: Matrix, p: Position) -> Position:
    return Position(x=m[0]*p.x + m[4]*p.y + m[8]*p.z + m[12],
                    y=m[1]*p.x + m[5]*p.y + m[9]*p.z + m[13],
                    z=m[2]*p.x + m[6]*p.y + m[10]*p.z + m[14])


def _inverse_affine(m: Matrix) -> Matrix:
    x, y, z = (_column(m, offset) for offset in (0, 4, 8))
    det = x.dot(y.cross(z))
    a, b, c = (v.scaled(1 / det) for v in (y.cross(z), z.cross(x), x.cross(y)))
    p = _column(m, 12)
    return (a.x,b.x,c.x,0, a.y,b.y,c.y,0, a.z,b.z,c.z,0, -a.dot(p),-b.dot(p),-c.dot(p),1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Shear:
    """Local XY, XZ and YZ shear retained when changing scaled coordinate systems."""
    xy: float = 0
    xz: float = 0
    yz: float = 0


@dataclass(slots=True, kw_only=True)
class Transform:
    """Translation, Euler angles in degrees, and local scale."""

    position: Position = Position()
    rotation_y_degrees: float = 0
    pitch_degrees: float = 0
    roll_degrees: float = 0
    scale: Scale = Scale()
    visible: bool = True  # Applies to attached drawables. Collision is independent.

    shear: Shear = Shear()
    _parent: "Transform | None" = field(default=None, init=False, repr=False)

    _teleport_epoch: int = field(default=0, init=False, repr=False, compare=False)

    def teleport(self, position: Position) -> None:
        """Set a local position and display the whole new pose immediately on the next draw."""
        self.position = position
        self._teleport_epoch += 1

    @property
    def parent(self) -> "Transform | None":
        return self._parent

    @property
    def world_visible(self) -> bool:
        node: Transform | None = self
        while node is not None:
            if not node.visible:
                return False
            node = node.parent
        return True

    def reparent(self, parent: "Transform | None", *, keep_world: bool = False) -> None:
        """Attach or detach. Optionally preserve the full world-space pose."""
        ancestor = parent
        while ancestor is not None:
            if ancestor is self:
                raise ValueError("A transform cannot be its own ancestor")
            ancestor = ancestor.parent
        if self._parent is parent:
            return
        if keep_world:
            local = self.matrix()
            if parent is not None:
                local = compose(_inverse_affine(parent.matrix()), local)
            self._set_local_matrix(local)
        self._parent = parent

    def _set_local_matrix(self, m: Matrix) -> None:
        # QR decomposition retains shear from rotated, nonuniformly scaled ancestors.
        a, b, c = (_column(m, offset) for offset in (0, 4, 8))
        sx = a.length()
        x = a.scaled(1 / sx)
        xy = x.dot(b)
        y = b - x.scaled(xy)
        sy = y.length()
        y = y.scaled(1 / sy)
        z = x.cross(y)
        sz = z.dot(c)
        scale = Scale(x=sx, y=sy, z=sz)
        self._set_rotation_axes(x, y, z)
        self.position, self.scale = _column(m, 12), scale
        self.shear = Shear(xy=xy/sx, xz=x.dot(c)/sx, yz=y.dot(c)/sy)

    def _set_rotation_quaternion(self, x: float, y: float, z: float, w: float) -> None:
        self._set_rotation_axes(
            Position(x=1-2*(y*y+z*z), y=2*(x*y+z*w), z=2*(x*z-y*w)),
            Position(x=2*(x*y-z*w), y=1-2*(x*x+z*z), z=2*(y*z+x*w)),
            Position(x=2*(x*z+y*w), y=2*(y*z-x*w), z=1-2*(x*x+y*y)),
        )

    def _set_rotation_axes(self, x: Position, y: Position, z: Position) -> None:
        horizontal = hypot(z.x, z.z)
        self.pitch_degrees = degrees(atan2(z.y, horizontal))
        if horizontal > 1e-12:
            self.rotation_y_degrees = degrees(atan2(z.x, z.z))
            self.roll_degrees = degrees(atan2(x.y, y.y))
        else:
            self.rotation_y_degrees = degrees(atan2(-x.z, x.x))
            self.roll_degrees = 0

    def yaw_axes(self) -> tuple[float, float]:
        return _axes(self.rotation_y_degrees)

    def _local_matrix(self) -> Matrix:
        local = pose_matrix(self.position, self.pitch_degrees, self.rotation_y_degrees, self.roll_degrees, self.scale)
        s = self.shear
        if s.xy or s.xz or s.yz:
            local = compose(local, (1,0,0,0, s.xy,1,0,0, s.xz,s.yz,1,0, 0,0,0,1))
        return local

    def matrix(self) -> Matrix:
        local = self._local_matrix()
        if self._parent is None:
            return local
        chain = [local]
        parent: Transform | None = self._parent
        while parent is not None:
            chain.append(parent._local_matrix())
            parent = parent.parent
        world = chain.pop()
        for child in reversed(chain):
            world = compose(world, child)
        return world

    def to_world(self, local: Position) -> Position:
        return _transform_point(self.matrix(), local)


def _world_matrix(transform: Transform) -> Matrix:
    return transform.matrix()


@dataclass(frozen=True, slots=True, kw_only=True)
class MeshInstance:
    """Where and how to draw one copy of a mesh. White preserves its vertex colors."""

    position: Position
    tint: Color = WHITE
    rotation_y_degrees: float = 0
    pitch_degrees: float = 0
    roll_degrees: float = 0
    scale: Scale = Scale()


@dataclass(frozen=True, slots=True)
class SkinWeights:
    joints: tuple[int, int, int, int]
    weights: tuple[float, float, float, float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Vertex:
    """One corner of a shape. X points right, Y points up, and Z points forward."""

    x: float
    y: float
    color: Color
    z: float = 0.0
    u: float = 0.0  # Texture coordinates run right and down from the top left.
    v: float = 0.0
    normal: Position | None = None
    alpha: float = 1.0
    skin: SkinWeights | None = None


class MeshData(NamedTuple):
    vertices: list[Vertex]
    indices: list[int]

    @classmethod
    def triangle(cls, first: Vertex, second: Vertex, third: Vertex) -> "MeshData":
        return cls([first, second, third], [0, 1, 2])

    @classmethod
    def panel(cls, *, width: float, height: float) -> "MeshData":
        """An upright, centered rectangle for displaying an image, facing -Z."""
        if not all(isfinite(size) and size > 0 for size in (width, height)):
            raise ValueError("Panel dimensions must be finite and positive")
        left, right = -width / 2, width / 2
        bottom, top = -height / 2, height / 2
        vertices = [Vertex(x=left, y=top, color=WHITE, u=0, v=0),
                    Vertex(x=right, y=top, color=WHITE, u=1, v=0),
                    Vertex(x=right, y=bottom, color=WHITE, u=1, v=1),
                    Vertex(x=left, y=bottom, color=WHITE, u=0, v=1)]
        return cls(vertices, [0, 1, 2, 0, 2, 3])

    @classmethod
    def cube(cls, *, side_length: float = 1.0) -> "MeshData":
        """Build six flat-shaded square faces around the origin. Side length is in meters."""
        if side_length <= 0:
            raise ValueError("side_length must be positive")
        return cls.box(width=side_length, height=side_length, depth=side_length)

    @classmethod
    def box(cls, *, width: float, height: float, depth: float) -> "MeshData":
        """Build a box centered on the model origin, with dimensions in meters."""
        if not all(isfinite(size) and size > 0 for size in (width, height, depth)):
            raise ValueError("Box dimensions must be finite and positive")
        left, right = -width / 2, width / 2
        bottom, top = -height / 2, height / 2
        front, back = -depth / 2, depth / 2

        front_bottom_left = Position(x=left, y=bottom, z=front)
        front_bottom_right = Position(x=right, y=bottom, z=front)
        front_top_left = Position(x=left, y=top, z=front)
        front_top_right = Position(x=right, y=top, z=front)
        back_bottom_left = Position(x=left, y=bottom, z=back)
        back_bottom_right = Position(x=right, y=bottom, z=back)
        back_top_left = Position(x=left, y=top, z=back)
        back_top_right = Position(x=right, y=top, z=back)

        vertices: list[Vertex] = []
        indices: list[int] = []

        def add_face(a: Position, b: Position, c: Position, d: Position, *, brightness: float) -> None:
            color = Color(red=brightness, green=brightness, blue=brightness)
            first = len(vertices)
            for corner in (a, b, c, d):
                vertices.append(Vertex(x=corner.x, y=corner.y, z=corner.z, color=color))
            # Split the square along the diagonal from its first to its third corner.
            second, third, fourth = first + 1, first + 2, first + 3
            indices.extend((first, second, third, first, third, fourth))

        add_face(front_bottom_left, front_top_left, front_top_right, front_bottom_right, brightness=1.0)
        add_face(back_bottom_left, back_bottom_right, back_top_right, back_top_left, brightness=0.52)
        add_face(front_bottom_left, back_bottom_left, back_top_left, front_top_left, brightness=0.66)
        add_face(front_bottom_right, front_top_right, back_top_right, back_bottom_right, brightness=0.81)
        add_face(front_top_left, back_top_left, back_top_right, front_top_right, brightness=0.91)
        add_face(front_bottom_left, front_bottom_right, back_bottom_right, back_bottom_left, brightness=0.45)
        return cls(vertices, indices)

    def _normal_sums(self) -> list[list[float]]:
        sums = [[0.0, 0.0, 0.0] for _ in self.vertices]
        for k in range(0, len(self.indices) - 2, 3):
            indices = self.indices[k:k + 3]
            a, b, d = (self.vertices[i] for i in indices)
            ux, uy, uz = b.x-a.x, b.y-a.y, b.z-a.z
            vx, vy, vz = d.x-a.x, d.y-a.y, d.z-a.z
            for i in indices:
                sums[i][0] += uy*vz - uz*vy
                sums[i][1] += uz*vx - ux*vz
                sums[i][2] += ux*vy - uy*vx
        return sums

    def vertex_bytes(self) -> bytes:
        """Pack position, color, UV and normal. Generate missing normals from triangle winding."""
        sums = self._normal_sums()
        data = array("f")
        for vertex, generated in zip(self.vertices, sums):
            normal = vertex.normal
            x, y, z = (normal.x, normal.y, normal.z) if normal else generated
            length = hypot(x, y, z) or 1.0
            data.extend((vertex.x, vertex.y, vertex.z, *vertex.color, vertex.u, vertex.v,
                         x/length, y/length, z/length))
        return data.tobytes()
