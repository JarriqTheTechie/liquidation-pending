"""Load the example's room file and assemble its blocks, walls, and doors."""

from collections.abc import Callable
from dataclasses import dataclass, field
import json
from math import isfinite
from pathlib import Path

from engine.assets import AssetDirectory
from engine.collision import Bounds, CollisionWorld, Wall
from engine.geometry import WHITE, Color, MeshData, Position
from engine.scene import SceneObject

from .door import DEFAULT_DOOR_SIZE, Door, DoorPlacement


@dataclass(slots=True, kw_only=True)
class BlockGroup:
    """A centered grid of cubes. Columns run along X and rows along Z."""

    position: Position
    colors: tuple[Color, ...]
    solid: bool
    columns: int = 1
    rows: int = 1


@dataclass(slots=True)
class RoomLayout:
    objects: list[SceneObject]
    walls: list[Wall]
    doors: dict[str, Door] = field(default_factory=dict)

    def collision_world(self) -> CollisionWorld:
        return CollisionWorld(self.walls, colliders=(door.collider for door in self.doors.values()))


@dataclass(slots=True)
class RoomScene:
    player_start: Position
    groups: dict[str, BlockGroup]
    doors: dict[str, DoorPlacement] = field(default_factory=dict)

    def build(self) -> RoomLayout:
        """Create a fresh room with its own live doors and shared block mesh."""
        bounds = Bounds(width=1, height=1, depth=1)
        cube = MeshData.cube(side_length=bounds.width)
        layout = RoomLayout(objects=[], walls=[])
        for group in self.groups.values():
            left = group.position.x - (group.columns - 1) / 2
            front = group.position.z - (group.rows - 1) / 2
            for row in range(group.rows):
                for column in range(group.columns):
                    center = Position(x=left + column, y=group.position.y, z=front + row)
                    tint = group.colors[(row + column) % len(group.colors)]
                    layout.objects.append(SceneObject(mesh=cube, position=center, tint=tint))
                    if group.solid:
                        layout.walls.append(Wall(center=center, bounds=bounds))
        for name, placement in self.doors.items():
            door = Door(placement)
            layout.doors[name] = door
            layout.objects.append(door.object)
            layout.objects.extend(door.signs)
        return layout


class RoomFileError(ValueError):
    """A room could not be read or a scene field was invalid."""


def _object(value: object, field: str, *allowed: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{field}: expected a JSON object")
    if allowed:
        for key in value:
            if key not in allowed:
                raise ValueError(f"{field}.{key}: unknown field")
    return value


def _number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError(f"{field}: expected a finite number")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"{field}: number is too large") from error
    if not isfinite(number):
        raise ValueError(f"{field}: expected a finite number")
    return number


def _position(value: object, field: str) -> Position:
    axes = _object(value, field, "x", "y", "z")
    return Position(**{axis: _number(number, f"{field}.{axis}") for axis, number in axes.items()})


def _count(value: object, field: str) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"{field}: expected a positive integer")
    return value


def _color(value: object, field: str) -> Color:
    channels = _object(value, field, "red", "green", "blue")
    rgb: dict[str, float] = {}
    for channel in ("red", "green", "blue"):
        number = _number(channels.get(channel), f"{field}.{channel}")
        if not 0 <= number <= 1:
            raise ValueError(f"{field}.{channel}: expected an intensity between 0 and 1")
        rgb[channel] = number
    return Color(**rgb)


def _group(value: object, field: str, palette: dict[str, Color]) -> BlockGroup:
    data = _object(value, field, "position", "colors", "solid", "columns", "rows")
    colors = data.get("colors")
    if not isinstance(colors, list) or not colors:
        raise ValueError(f"{field}.colors: expected a nonempty list of palette names")
    resolved = []
    for index, name in enumerate(colors):
        if not isinstance(name, str) or name not in palette:
            raise ValueError(f"{field}.colors[{index}]: unknown palette color {name!r}")
        resolved.append(palette[name])
    solid = data.get("solid")
    if not isinstance(solid, bool):
        raise ValueError(f"{field}.solid: expected true or false")
    return BlockGroup(position=_position(data.get("position"), f"{field}.position"),
                      colors=tuple(resolved), solid=solid,
                      columns=_count(data.get("columns", 1), f"{field}.columns"),
                      rows=_count(data.get("rows", 1), f"{field}.rows"))


def _asset[T](value: object, field: str, read: Callable[[str], T]) -> T:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: expected an asset-relative filename")
    try:
        return read(value)
    except (OSError, ValueError) as error:
        raise ValueError(f"{field}: {error}") from error


def _door(value: object, field: str, palette: dict[str, Color], assets: AssetDirectory) -> DoorPlacement:
    data = _object(value, field, "hinge", "size", "color", "model", "sign", "closed_yaw_degrees", "swing_degrees")
    hinge = _position(data.get("hinge"), f"{field}.hinge")
    size = DEFAULT_DOOR_SIZE
    if "size" in data:
        dimensions = _object(data["size"], f"{field}.size", "width", "height", "depth")

        def dimension(axis: str) -> float:
            size_field = f"{field}.size.{axis}"
            number = _number(dimensions.get(axis), size_field)
            if number <= 0:
                raise ValueError(f"{size_field}: expected a positive dimension")
            return number

        size = Bounds(width=dimension("width"), height=dimension("height"), depth=dimension("depth"))
    tint = WHITE
    if "color" in data:
        name = data["color"]
        if not isinstance(name, str) or name not in palette:
            raise ValueError(f"{field}.color: unknown palette color {name!r}")
        tint = palette[name]
    closed = _number(data.get("closed_yaw_degrees", 0), f"{field}.closed_yaw_degrees")
    swing = _number(data.get("swing_degrees", 90), f"{field}.swing_degrees")
    mesh = _asset(data["model"], f"{field}.model", assets.mesh) if "model" in data else None
    sign = _asset(data["sign"], f"{field}.sign", assets.texture) if "sign" in data else None
    try:
        return DoorPlacement(hinge=hinge, size=size, tint=tint, closed_yaw_degrees=closed, swing_degrees=swing,
                             mesh=mesh, mesh_center=Position() if mesh is not None else None, sign=sign)
    except ValueError as error:
        raise ValueError(f"{field}.{error}") from error


def load_room(path: str | Path, *, asset_dir: str | Path = "assets") -> RoomScene:
    """Read a room and its models. Relative asset directories start beside the room file."""
    source = Path(path).resolve()
    assets = AssetDirectory(source.parent / asset_dir)

    try:
        root = _object(json.loads(source.read_text(encoding="utf-8-sig")), "scene",
                       "player_start", "palette", "groups", "doors")
        start = _position(root.get("player_start"), "player_start")
        palette = {name: _color(value, f"palette.{name}")
                   for name, value in _object(root.get("palette"), "palette").items()}
        groups = {name: _group(value, f"groups.{name}", palette)
                  for name, value in _object(root.get("groups"), "groups").items()}
        doors = {name: _door(value, f"doors.{name}", palette, assets)
                 for name, value in _object(root.get("doors", {}), "doors").items()}
        return RoomScene(start, groups, doors)
    except (OSError, ValueError) as error:
        raise RoomFileError(f"{source}: {error}") from error
