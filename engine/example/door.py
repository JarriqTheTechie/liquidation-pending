"""Hinged door, sign placement, and interaction rules for the room example."""

from dataclasses import dataclass, replace
from math import isfinite
from typing import Final

from engine.assets import TextureData
from engine.collision import Bounds, BoxCollider
from engine.geometry import WHITE, Color, MeshData, Position, Transform
from engine.scene import SceneObject


DEFAULT_DOOR_SIZE = Bounds(width=1, height=1, depth=0.125)


@dataclass(frozen=True, slots=True, kw_only=True)
class DoorPlacement:
    """The hinge is at mid-height. At zero yaw the leaf extends toward +X."""

    hinge: Position
    size: Bounds = DEFAULT_DOOR_SIZE
    closed_yaw_degrees: float = 0
    swing_degrees: float = 90
    tint: Color = WHITE
    mesh: MeshData | None = None
    mesh_center: Position | None = None
    collider_bounds: Bounds | None = None
    collider_center: Position | None = None
    sign: TextureData | None = None

    def __post_init__(self) -> None:
        if not isfinite(self.closed_yaw_degrees):
            raise ValueError("closed_yaw_degrees must be finite")
        if not isfinite(self.swing_degrees) or self.swing_degrees % 360 == 0:
            raise ValueError("swing_degrees must give the door a distinct open angle")


class Door:
    def __init__(self, placement: DoorPlacement) -> None:
        size = placement.size
        center = Position(x=size.width / 2)
        self._closed_yaw = placement.closed_yaw_degrees % 360
        self._open_yaw = (self._closed_yaw + placement.swing_degrees % 360) % 360
        self.transform: Final = Transform(position=placement.hinge, rotation_y_degrees=self._closed_yaw)
        mesh = placement.mesh
        if mesh is None:
            mesh = MeshData.box(width=size.width, height=size.height, depth=size.depth)
        self.object: Final = SceneObject(mesh=mesh, position=placement.mesh_center or center,
                                         tint=placement.tint, transform=self.transform)
        self.collider: Final = BoxCollider(bounds=placement.collider_bounds or size,
                                           center=placement.collider_center or center, transform=self.transform)
        self.signs: tuple[SceneObject, ...] = ()
        if placement.sign is not None:
            # Fit the label between the handle and vent, preserving its aspect ratio.
            image = placement.sign
            scale = min(0.6 * size.width / image.width, 0.16 * size.height / image.height)
            panel = MeshData.panel(width=image.width * scale, height=image.height * scale)
            face = size.depth / 2 + 0.002
            self.signs = tuple(
                SceneObject(mesh=panel, texture=image, transform=self.transform, rotation_y_degrees=yaw,
                            position=Position(x=0.42 * size.width, y=0.085 * size.height, z=z))
                for z, yaw in ((-face, 0), (face, 180))
            )

    @property
    def is_open(self) -> bool:
        return self.transform.rotation_y_degrees % 360 == self._open_yaw

    def open(self) -> None:
        self.transform.rotation_y_degrees = self._open_yaw

    def close(self) -> None:
        self.transform.rotation_y_degrees = self._closed_yaw

    def try_toggle(self, occupant: Bounds, *, at: Position) -> bool:
        """Snap to the other pose if the leaf will leave the occupant clear."""
        target = self._closed_yaw if self.is_open else self._open_yaw
        pose = replace(self.transform, rotation_y_degrees=target)
        if replace(self.collider, transform=pose).overlaps(occupant, at=at):
            return False
        self.transform.rotation_y_degrees = target
        return True
