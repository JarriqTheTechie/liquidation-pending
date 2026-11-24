"""Render-only transform history. Simulation and collision always read the current pose."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from .geometry import Matrix, Position, Scale, Shear, Transform, compose, pose_matrix


@dataclass(frozen=True, slots=True)
class _Sample:
    node: Transform
    parent: Transform | None
    epoch: int
    position: Position
    pitch: float
    yaw: float
    roll: float
    scale: Scale
    shear: Shear


def _angle(a: float, b: float, alpha: float) -> float:
    return a + ((b-a+180) % 360 - 180) * alpha


class _RenderPoses:
    def __init__(self) -> None:
        self.sources: Callable[[], Iterable[Transform]] = tuple
        self._previous: dict[int, _Sample] = {}
        self._world: dict[int, Matrix] = {}
        self._alpha = 1.

    def clear(self) -> None:
        self._previous.clear()
        self._world.clear()

    def capture(self) -> None:
        self.clear()
        for source in self.sources():
            node: Transform | None = source
            while node is not None and id(node) not in self._previous:
                self._previous[id(node)] = _Sample(node, node.parent, node._teleport_epoch, node.position,
                                                   node.pitch_degrees, node.rotation_y_degrees, node.roll_degrees,
                                                   node.scale, node.shear)
                node = node.parent

    def blend(self, alpha: float) -> None:
        self._alpha = min(1., max(0., alpha))
        self._world.clear()

    def matrix(self, node: Transform) -> Matrix:
        result = self._world.get(id(node))
        if type(node).matrix is not Transform.matrix:
            # User-defined matrix providers may not store their pose in local TRS fields.
            return node.matrix()
        if result is None:
            local = self._local(node)
            result = local if node.parent is None else compose(self.matrix(node.parent), local)
            self._world[id(node)] = result
        return result

    def _local(self, node: Transform) -> Matrix:
        old = self._previous.get(id(node))
        alpha = self._alpha
        # Snap discontinuities. In particular never interpolate scale through zero.
        if (old is None or alpha >= 1 or old.parent is not node.parent or old.epoch != node._teleport_epoch
                or old.shear != node.shear or min(old.scale.x*node.scale.x, old.scale.y*node.scale.y,
                                                   old.scale.z*node.scale.z) <= 0):
            return node._local_matrix()
        scale = Scale(x=old.scale.x + (node.scale.x - old.scale.x)*alpha,
                      y=old.scale.y + (node.scale.y - old.scale.y)*alpha,
                      z=old.scale.z + (node.scale.z - old.scale.z)*alpha)
        local = pose_matrix(old.position + (node.position-old.position).scaled(alpha),
                            _angle(old.pitch, node.pitch_degrees, alpha),
                            _angle(old.yaw, node.rotation_y_degrees, alpha),
                            _angle(old.roll, node.roll_degrees, alpha), scale)
        s = node.shear
        if s.xy or s.xz or s.yz:
            local = compose(local, (1,0,0,0, s.xy,1,0,0, s.xz,s.yz,1,0, 0,0,0,1))
        return local
