"""Viewport selection, local-axis translation and reversible placement edits."""

from dataclasses import dataclass, replace
from enum import StrEnum
from math import hypot, isfinite

from .collision import BoxCollider, MeshCollider, _BoxFrame
from .debug import CollisionDebug
from .geometry import Color, Position, Scale, Transform, _inverse_affine, _transform_point
from .input import Controls, InputFrame, Key, MouseButton, PointerPosition
from .picking import PickHit
from .raycast import Ray
from .scene import Entity, Model, SceneFile


class LocalAxis(StrEnum):
    X = "x"
    Y = "y"
    Z = "z"


_UNITS = {LocalAxis.X: Position(x=1), LocalAxis.Y: Position(y=1), LocalAxis.Z: Position(z=1)}
_COLORS = {LocalAxis.X: Color(1,.35,.27), LocalAxis.Y: Color(.33,.95,.35), LocalAxis.Z: Color(.3,.65,1)}
_LENGTH = 1.35


@dataclass(frozen=True, slots=True)
class _Pose:
    position: Position
    scale: Scale
    pitch: float
    yaw: float
    roll: float

    @classmethod
    def read(cls, pose: Transform) -> "_Pose":
        return cls(pose.position, pose.scale, pose.pitch_degrees, pose.rotation_y_degrees, pose.roll_degrees)

    def apply(self, pose: Transform) -> None:
        pose.position, pose.scale = self.position, self.scale
        pose.pitch_degrees, pose.rotation_y_degrees, pose.roll_degrees = self.pitch, self.yaw, self.roll


@dataclass(frozen=True, slots=True)
class _Edit:
    entity: Entity
    before: _Pose
    after: _Pose


@dataclass(frozen=True, slots=True)
class _Drag:
    before: _Pose
    origin: Position
    direction: Position
    first: float


def _axis_distance(ray: Ray, origin: Position, axis: Position) -> float | None:
    # Closest points on a unit axis and a pointer ray. A view down the axis has no stable drag.
    offset = ray.origin - origin
    cosine = axis.dot(ray.direction)
    denominator = 1 - cosine*cosine
    if denominator < 1e-5:
        return None
    distance = (offset.dot(axis) - cosine*offset.dot(ray.direction)) / denominator
    return distance if distance*cosine - offset.dot(ray.direction) >= 0 else None


class SceneInspector:
    """One edit history per loaded scene. Call update each fixed tick and draw after clearing debug traces."""

    def __init__(self, level: SceneFile) -> None:
        self.level = level
        self.selected: Entity | None = None
        self.hit: PickHit | None = None
        self.axis = LocalAxis.X
        self._drag: _Drag | None = None
        self._undo: list[_Edit] = []
        self._redo: list[_Edit] = []
        self._field = ""
        self._buffer = ""
        self.message = ""
        self.revision = 0

    @property
    def editing(self) -> bool:
        return self._drag is not None or bool(self._field)

    @property
    def transform(self) -> Transform | None:
        if self.selected is None or self.selected.name is None or self.selected not in self.level.scene.entities:
            return None
        return self.level.placement_transform(self.selected.name)

    def select_at(self, pointer: PointerPosition) -> Entity | None:
        self.cancel()
        hit = self.level.pick_at(pointer)
        entity = hit.entity if hit else None
        if hit is not None and entity is None and isinstance(hit.collider, BoxCollider):
            # Older levels bind a named model and its ordinary solid to the same unique mount.
            owners = [e for e in self.level.scene.entities if e.name and isinstance(m := self.level.scene.get(e), Model)
                      and m.transform is hit.collider.transform]
            if len(owners) == 1:
                entity = owners[0]
        self.selected = entity if entity is not None and entity.name else None
        self.hit = hit if self.selected is not None else None
        self.message = ""
        return self.selected

    def _direction(self, pose: Transform, axis: LocalAxis) -> Position:
        vector = pose.to_world(_UNITS[axis]) - pose.to_world(Position())
        return vector.scaled(1 / vector.length())

    def _record(self, before: _Pose, after: _Pose) -> None:
        if self.selected is not None and before != after:
            self._undo.append(_Edit(self.selected, before, after))
            self._redo.clear()
            self.revision += 1

    def _apply(self, entity: Entity, value: _Pose) -> None:
        assert entity.name is not None
        if self.level.scene.entity(entity.name) is not entity:
            raise ValueError("The edited placement was replaced")
        target = self.level.placement_transform(entity.name)
        original = _Pose.read(target)
        value.apply(target)
        try:
            self.level._refresh_edited_meshes(entity)
        except (ValueError, RuntimeError):
            original.apply(target)
            raise

    def _translate(self, pose: Transform, origin: Position, direction: Position, distance: float) -> None:
        assert self.selected is not None
        target = origin + direction.scaled(distance)
        if pose.parent is not None:
            target = _transform_point(_inverse_affine(pose.parent.matrix()), target)
        if not all(isfinite(n) for n in (target.x, target.y, target.z)):
            raise ValueError("Translation exceeds the finite coordinate range")
        self._apply(self.selected, replace(_Pose.read(pose), position=target))

    def translate_local(self, axis: LocalAxis, meters: float) -> None:
        pose = self.transform
        if pose is None or not isfinite(meters):
            raise ValueError("Select a placement and enter a finite distance")
        before = _Pose.read(pose)
        self._translate(pose, pose.to_world(Position()), self._direction(pose, axis), meters)
        self._record(before, _Pose.read(pose))

    def _handle_at(self, point: PointerPosition, pose: Transform) -> LocalAxis | None:
        origin = pose.to_world(Position())
        camera, view = self.level.camera, self.level.viewport
        nearest: LocalAxis | None = None
        tolerance = 8.
        for axis in LocalAxis:
            direction = self._direction(pose, axis)
            a = camera.project(origin + direction.scaled(.35), view)
            b = camera.project(origin + direction.scaled(_LENGTH), view)
            if a is None or b is None:
                continue
            dx, dy = b.x-a.x, b.y-a.y
            length = dx*dx + dy*dy
            if length < 16:
                continue
            fraction = max(0., min(1., ((point.x-a.x)*dx + (point.y-a.y)*dy) / length))
            gap = hypot(point.x-a.x-fraction*dx, point.y-a.y-fraction*dy)
            if gap < tolerance:
                nearest, tolerance = axis, gap
        return nearest

    def cancel(self) -> None:
        if self._drag is not None and self.selected is not None:
            self._apply(self.selected, self._drag.before)
        self._drag = None
        self._field = self._buffer = ""

    def _history(self, source: list[_Edit], target: list[_Edit], *, forward: bool) -> None:
        self.cancel()
        if source:
            edit = source[-1]
            self._apply(edit.entity, edit.after if forward else edit.before)
            target.append(source.pop())
            self.revision += 1

    def undo(self) -> None:
        self._history(self._undo, self._redo, forward=False)

    def redo(self) -> None:
        self._history(self._redo, self._undo, forward=True)

    def _enter(self) -> None:
        pose, entity = self.transform, self.selected
        assert pose is not None and entity is not None
        value = float(self._buffer)
        if not isfinite(value):
            raise ValueError("Enter a finite number")
        before = _Pose.read(pose)
        if self._field == "Move":
            self.translate_local(self.axis, value)
        else:
            key = self.axis.value
            if self._field == "Position":
                after = replace(before, position=replace(before.position, **{key: value}))
            elif self._field == "Scale":
                after = replace(before, scale=replace(before.scale, **{key: value}))
            else:
                after = replace(before, pitch=value if self.axis is LocalAxis.X else before.pitch,
                                yaw=value if self.axis is LocalAxis.Y else before.yaw,
                                roll=value if self.axis is LocalAxis.Z else before.roll)
            self._apply(entity, after)
            self._record(before, after)
        self._field = self._buffer = self.message = ""

    def _keyboard(self, controls: Controls) -> None:
        for button, held in InputFrame.capture(controls).presses or ():
            if not isinstance(button, Key):
                continue
            if button == Key.ESCAPE:
                self.cancel()
            elif self._field:
                if button == Key.ENTER:
                    try:
                        self._enter()
                    except ValueError as error:
                        self.message = str(error)
                elif button == Key.BACKSPACE:
                    self._buffer = self._buffer[:-1]
                elif button.name.startswith("DIGIT_") and len(self._buffer) < 30:
                    self._buffer += button.name[-1]
                elif button == Key.MINUS and not self._buffer:
                    self._buffer = "-"
                elif button == Key.PERIOD and "." not in self._buffer:
                    self._buffer += "."
            elif Key.LEFT_CTRL in held or Key.RIGHT_CTRL in held:
                if button == Key.Z:
                    self.undo()
                elif button == Key.Y:
                    self.redo()
            elif not self._drag and self.selected:
                if button in (Key.X, Key.Y, Key.Z):
                    self.axis = LocalAxis(button.name.lower())
                elif button in (Key.G, Key.P, Key.R, Key.K):
                    self._field = {Key.G:"Move", Key.P:"Position", Key.R:"Rotation", Key.K:"Scale"}[button]
                    self._buffer = self.message = ""

    def update(self, controls: Controls) -> None:
        if not controls.focused:
            self.cancel()
            return
        self._keyboard(controls)
        if self._field:
            return
        point, pose = controls.pointer, self.transform
        if point is not None and controls.pressed(MouseButton.LEFT):
            axis = self._handle_at(point, pose) if pose is not None else None
            if axis is None or pose is None:
                self.select_at(point)
            else:
                self.axis = axis
                origin, direction = pose.to_world(Position()), self._direction(pose, axis)
                first = _axis_distance(self.level.camera.ray_at(point, self.level.viewport), origin, direction)
                if first is not None:
                    self._drag = _Drag(_Pose.read(pose), origin, direction, first)
        drag = self._drag
        if drag is not None and pose is not None:
            if point is not None:
                current = _axis_distance(self.level.camera.ray_at(point, self.level.viewport), drag.origin, drag.direction)
                if current is not None:
                    self._translate(pose, drag.origin, drag.direction, current - drag.first)
            if not controls.held(MouseButton.LEFT):
                self._record(drag.before, _Pose.read(pose))
                self._drag = None

    @property
    def description(self) -> str:
        pose, hit = self.transform, self.hit
        if pose is None or self.selected is None:
            return "Click a named placement to inspect its collider"
        if self._field:
            return f"{self._field} {self.axis.name}  {self._buffer}_   Enter apply   Esc cancel   {self.message}"
        collider = hit.collider_name or type(hit.collider).__name__ if hit else ""
        size = ""
        if hit is not None and isinstance(hit.collider, BoxCollider):
            bounds = hit.collider.bounds
            size = f" {bounds.width:g}x{bounds.height:g}x{bounds.depth:g}"
        p = pose.position
        return f"{self.selected.name} / {collider}{size}   Position ({p.x:.3f}, {p.y:.3f}, {p.z:.3f})   Local {self.axis.name}"

    def draw(self, debug: CollisionDebug) -> None:
        pose = self.transform
        if pose is None:
            return
        if self.hit is not None:
            collider = self.hit.collider
            shape = collider if isinstance(collider, MeshCollider) else _BoxFrame.from_collider(collider)
            for edge in shape.edges():
                debug.path(edge, color=Color(1,.85,.3))
        origin = pose.to_world(Position())
        for axis in LocalAxis:
            direction = self._direction(pose, axis)
            debug.path((origin, origin + direction.scaled(_LENGTH)), color=_COLORS[axis])
