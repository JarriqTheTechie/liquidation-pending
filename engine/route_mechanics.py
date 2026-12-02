"""Moving room routes and traversal constraints for the standard character controllers."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from math import atan2, cos, degrees, hypot, isfinite, sin
from .assets import TextureData
from .character2d import CharacterController2D, PlatformerController2D
from .collision2d import Box2D, Collider2D
from .geometry import Color, WHITE
from .input import Controls, Key
from .scene import Scene
from .vector import VectorArtwork
from .world2d import Sprite, Transform2D, Vec2


ROUTE_CONTROL = Key.Q
_MOVERS = ("waypoint-route", "elevator", "vehicle")
_ATTACH_ACTIONS = {
    **dict.fromkeys(_MOVERS, "board"),
    "ladder": "board",
    "ledge": "ledge",
    "zipline": "zipline",
    "grapple": "grapple",
}
_ROUTE_ACTIONS = frozenset(_ATTACH_ACTIONS.values())
_COLORS = {
    "waypoint-route": Color(.49, .76, .93), "elevator": Color(.97, .69, .30),
    "vehicle": Color(.21, .82, .68), "camera-rail": Color(.53, .60, .91),
    "ladder": Color(.97, .79, .44), "ledge": Color(.82, .60, .93),
    "wall-traversal": Color(.45, .73, .96), "zipline": Color(.93, .86, .51),
    "grapple": Color(.67, .89, .74),
}
_PIXEL = TextureData(width=1, height=1, rgba=bytes((255, 255, 255, 255)))
_REACH = 14.
_ROPE_SAMPLE_LENGTH = 96.
_VERTICAL_SEGMENT_PIVOT = Vec2(.5, 0.)


@lru_cache(maxsize=48)
def _ladder_texture(rungs: int) -> TextureData:
    """Draw two rails and evenly spaced rungs on a transparent surface."""
    width, height = 16, rungs * 8
    clear = (0, 0, 0, 0)
    ink = (55, 36, 26, 255)
    wood = (207, 138, 65, 255)
    light = (255, 209, 130, 255)
    pixels = bytearray()
    for y in range(height):
        rung = y % 8
        for x in range(width):
            if x in (1, 4, 11, 14):
                color = ink
            elif x in (2, 12):
                color = light
            elif x in (3, 13):
                color = wood
            elif 5 <= x <= 10 and 2 <= rung <= 5:
                color = ink if rung in (2, 5) else light if rung == 3 else wood
            else:
                color = clear
            pixels.extend(color)
    return TextureData(width=width, height=height, rgba=bytes(pixels))


def _route_sprite(kind: str, size: Vec2, *, center: Vec2 = Vec2(), layer: int = 0,
                  image: str | TextureData | VectorArtwork | None = None) -> Sprite:
    ladder = kind == "ladder"
    moving = kind in _MOVERS
    ladder_art = _ladder_texture(max(1, min(48, round(size.y / 12)))) if ladder and image is None else None
    return Sprite(image or ladder_art or _PIXEL, transform=Transform2D(position=center), size=size,
                  layer=layer if moving or ladder else layer - 1, opacity=1. if image or ladder else (.82 if moving else .36),
                  tint=WHITE if image or ladder else _COLORS[kind],
                  sampling="nearest" if ladder_art is not None else "inherit")


def grapple_rope_sprite(length: float = _ROPE_SAMPLE_LENGTH, *, layer: int = 0,
                       image: str | TextureData | VectorArtwork | None = None) -> Sprite:
    """Build a rope from anchor to player, using the art's long axis for length."""
    length = max(1., length)
    if image is None:
        return Sprite(_PIXEL, size=Vec2(length, 2.), pivot=Vec2(0., .5), layer=layer,
                      tint=Color(.93, .92, .73), opacity=.78)
    thickness, vertical = 2., False
    if isinstance(image, (TextureData, VectorArtwork)):
        vertical = image.height > image.width
        thickness = _limit(_ROPE_SAMPLE_LENGTH * min(image.width, image.height) / max(image.width, image.height),
                           1., 12.)
    return Sprite(image, size=Vec2(thickness, length) if vertical else Vec2(length, thickness),
                  pivot=_VERTICAL_SEGMENT_PIVOT if vertical else Vec2(0., .5), layer=layer)


def _dot(a: Vec2, b: Vec2) -> float:
    return a.x * b.x + a.y * b.y


def _length(vector: Vec2) -> float:
    return hypot(vector.x, vector.y)


def _limit(value: float, low: float, high: float) -> float:
    return max(low, min(value, high))


def _number(row: Mapping[str, object], name: str, default: float | None = None, *, positive: bool = False) -> float:
    value = row.get(name, default)
    if (not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value)
            or positive and value <= 0):
        raise ValueError(f"{name} must be a finite {'positive ' if positive else ''}number")
    return float(value)


@dataclass(frozen=True, slots=True)
class Waypoint:
    offset: Vec2
    wait: float
    destinations: tuple[int, ...]


def _waypoints(text: object) -> tuple[Waypoint, ...]:
    if not isinstance(text, str):
        raise ValueError("waypoints must be written as dx,dy[,wait[,next/alternate]] separated by semicolons")
    rows = []
    try:
        for segment in (part for part in text.split(";") if part.strip()):
            fields = [field.strip() for field in segment.split(",")]
            if not 2 <= len(fields) <= 4:
                raise ValueError()
            x, y = float(fields[0]), float(fields[1])
            wait = float(fields[2]) if len(fields) > 2 and fields[2] else 0.
            next_stops = tuple(int(index) - 1 for index in fields[3].split("/")) if len(fields) == 4 and fields[3] else ()
            if not all(isfinite(number) for number in (x, y, wait)) or wait < 0 or len(next_stops) > 2:
                raise ValueError()
            rows.append(Waypoint(Vec2(x, y), wait, next_stops))
    except ValueError as error:
        raise ValueError("Use dx,dy[,wait[,next/alternate]] for each waypoint, separated by semicolons") from error
    if len(rows) < 2:
        raise ValueError("A moving route needs at least two waypoints")
    for index, row in enumerate(rows):
        if any(target < 0 or target >= len(rows) or target == index for target in row.destinations):
            raise ValueError("Waypoint destinations must be valid 1-based stops other than the current one")
    return tuple(rows)


@dataclass(frozen=True, slots=True)
class RouteStage:
    id: str
    kind: str
    position: Vec2
    size: Vec2
    speed: float
    end: Vec2
    camera_offset: Vec2
    points: tuple[Waypoint, ...]
    mode: str
    slide_speed: float
    jump: Vec2
    reach: float
    pump: float

    @property
    def center(self) -> Vec2:
        return self.position + self.size * .5

    def contains(self, point: Vec2, margin: float = 0.) -> bool:
        offset = point - self.center
        return abs(offset.x) <= self.size.x * .5 + margin and abs(offset.y) <= self.size.y * .5 + margin


@dataclass(frozen=True, slots=True)
class RouteMechanicsSpec:
    stages: tuple[RouteStage, ...]
    size: Vec2

    @classmethod
    def read(cls, mechanics: Mapping[str, object], size: Vec2,
             reserved: set[str] | None = None) -> RouteMechanicsSpec | None:
        raw = mechanics.get("stages", [])
        if not isinstance(raw, list):
            raise ValueError("mechanics.stages must be an array")
        used = set(reserved or ())
        stages = []
        for row in raw:
            if not isinstance(row, Mapping):
                raise ValueError("Each mechanics.stages entry must be an object")
            kind = row.get("kind")
            if not isinstance(kind, str) or kind not in _COLORS:
                continue
            identity = row.get("id")
            if not isinstance(identity, str) or not identity.strip() or "/" in identity or identity in used:
                raise ValueError("Each route or traversal stage needs a unique local ID")
            origin = Vec2(_number(row, "x"), _number(row, "y"))
            dimensions = Vec2(_number(row, "width", 30., positive=True), _number(row, "height", 18., positive=True))
            if min(origin.x, origin.y) < 0 or origin.x + dimensions.x > size.x or origin.y + dimensions.y > size.y:
                raise ValueError(f"{identity}: the stage must fit inside its room")
            default_path = "0,0,.4;0,-88,.7" if kind == "elevator" else "0,0,.4;96,0,.5"
            points = _waypoints(row.get("waypoints", default_path)) if kind in _MOVERS else ()
            mode = row.get("mode", "ping-pong")
            if not isinstance(mode, str) or mode not in ("ping-pong", "loop", "once"):
                raise ValueError(f"{identity}: route mode must be ping-pong, loop, or once")
            end = Vec2(_number(row, "endX", 128.), _number(row, "endY", 48. if kind == "zipline" else 0.))
            if kind in ("camera-rail", "zipline") and end == Vec2():
                raise ValueError(f"{identity}: the route endpoint must differ from its start")
            default_speed = {"zipline": 170., "ladder": 85., "ledge": 160.}.get(kind, 80.)
            stages.append(RouteStage(
                identity, kind, origin, dimensions, _number(row, "speed", default_speed, positive=True), end,
                Vec2(_number(row, "offsetX", 0.), _number(row, "offsetY", 0.)), points, mode,
                _number(row, "slideSpeed", 56., positive=True),
                Vec2(_number(row, "jumpX", 180., positive=True), _number(row, "jumpY", 300., positive=True)),
                _number(row, "reach", 150., positive=True), _number(row, "pump", 840., positive=True),
            ))
            used.add(identity)
        return cls(tuple(stages), size) if stages else None


@dataclass(slots=True)
class _Mover:
    stage: RouteStage
    art: Sprite
    collider: Collider2D
    stop: int
    target: int | None
    wait: float
    direction: int = 1
    announced: bool = False


class RoomRoutes:
    """Run timed moving routes, carry passengers, and constrain traversal without bypassing collision."""

    def __init__(self, spec: RouteMechanicsSpec, scene: Scene, body: CharacterController2D, layer: int,
                 emit: Callable[..., None], *, enabled: Callable[[str], bool] | None = None,
                 top_down: bool = False, saved: Mapping[str, object] | None = None,
                 graphics: Mapping[str, str | TextureData | VectorArtwork] | None = None) -> None:
        self.spec, self.scene, self.body, self.emit = spec, scene, body, emit
        self.enabled = enabled or (lambda identity: True)
        self.top_down = top_down
        self.world = body.world
        self._prior = body.motion_filter
        body.motion_filter = self._filter
        self._forced: Vec2 | None = None
        self._attached: RouteStage | None = None
        self._slide: RouteStage | None = None
        self._rail: RouteStage | None = None
        self._mantle: tuple[Vec2, Vec2, float] | None = None
        self._angular = self._rope_length = 0.
        self._started = Vec2()
        self._aim = Vec2()
        self.sprites: dict[str, Sprite] = {}
        self.colliders: dict[str, Collider2D] = {}
        self.movers: dict[str, _Mover] = {}
        self._lines: dict[str, Sprite] = {}
        self._ropes: dict[str, Sprite] = {}
        layer_mask = body.collider.layer | (body.collider.mask & -body.collider.mask)
        images = graphics or {}
        for stage in spec.stages:
            moving = stage.kind in _MOVERS
            art = _route_sprite(stage.kind, stage.size, center=stage.center, layer=layer, image=images.get(stage.id))
            handle = scene.add(art, name=stage.id)
            self.sprites[stage.id] = art
            art.visible = self.enabled(stage.id)
            if stage.kind in ("zipline", "camera-rail"):
                self._lines[stage.id] = self._segment(scene, layer - 1, _COLORS[stage.kind])
                self._update_segment(self._lines[stage.id], stage.center, self._endpoint(stage))
            elif stage.kind == "grapple":
                rope = grapple_rope_sprite(layer=layer + 1, image=images.get(f"{stage.id}/rope"))
                rope.visible = False
                scene.add(rope)
                self._ropes[stage.id] = rope
            if moving:
                art.transform.position = self._stop_point(stage, 0)
                collider = self.world.add(handle, art.transform, Box2D(stage.size.x, stage.size.y),
                                          layer=layer_mask, one_way=not self.top_down)
                self.world.set_enabled(collider, self.enabled(stage.id))
                self.colliders[stage.id] = collider
                mover = _Mover(stage, art, collider, 0, None, stage.points[0].wait)
                self._restore(mover, (saved or {}).get(stage.id))
                if not self.top_down:
                    self.world.track_platform(collider)
                self.movers[stage.id] = mover

    @staticmethod
    def _segment(scene: Scene, layer: int, tint: Color) -> Sprite:
        art = Sprite(_PIXEL, size=Vec2(1, 2), layer=layer, tint=tint, opacity=.78,
                     pivot=Vec2(0., .5))
        scene.add(art)
        return art

    @staticmethod
    def _update_segment(art: Sprite, start: Vec2, end: Vec2) -> None:
        delta = end - start
        length = max(1., _length(delta))
        size = art.size or Vec2(1., 2.)
        vertical = art.pivot == _VERTICAL_SEGMENT_PIVOT
        art.transform.position = start
        art.transform.rotation_degrees = degrees(atan2(delta.y, delta.x)) - (90. if vertical else 0.)
        art.size = Vec2(size.x, length) if vertical else Vec2(length, size.y)

    def snapshot(self) -> dict[str, dict[str, object]]:
        return {identity: dict(x=row.art.transform.position.x, y=row.art.transform.position.y, stop=row.stop,
                               target=row.target, wait=row.wait, direction=row.direction)
                for identity, row in self.movers.items()}

    def close(self) -> None:
        if self.body.motion_filter == self._filter:
            self.body.motion_filter = self._prior
        for rope in self._ropes.values():
            rope.visible = False

    def _restore(self, mover: _Mover, data: object) -> None:
        if not isinstance(data, Mapping):
            return
        stop, target = data.get("stop"), data.get("target")
        if type(stop) is not int or not 0 <= stop < len(mover.stage.points):
            return
        if target is not None and (type(target) is not int or not 0 <= target < len(mover.stage.points)):
            return
        try:
            position = self._clamp(Vec2(_number(data, "x"), _number(data, "y")), mover.stage.size * .5)
            wait = max(0., _number(data, "wait"))
        except ValueError:
            return
        mover.stop, mover.target, mover.wait = stop, target, wait
        mover.direction = -1 if data.get("direction") == -1 else 1
        mover.announced = True
        mover.art.transform.position = position

    def _clamp(self, point: Vec2, half: Vec2 = Vec2()) -> Vec2:
        return Vec2(_limit(point.x, half.x, self.spec.size.x - half.x),
                    _limit(point.y, half.y, self.spec.size.y - half.y))

    def _stop_point(self, stage: RouteStage, index: int) -> Vec2:
        return self._clamp(stage.center + stage.points[index].offset, stage.size * .5)

    def _endpoint(self, stage: RouteStage) -> Vec2:
        return self._clamp(stage.center + stage.end)

    def _half(self) -> Vec2:
        shape = self.body.collider.shape
        return Vec2(shape.width * .5, shape.height * .5) if isinstance(shape, Box2D) else Vec2(shape.radius, shape.radius)

    def _filter(self, velocity: Vec2, seconds: float) -> Vec2:
        if self._forced is not None:
            return self._forced - self.body.environment.flow
        if self._prior is not None:
            velocity = self._prior(velocity, seconds)
        if self._slide is not None:
            velocity = Vec2(velocity.x, min(velocity.y, self._slide.slide_speed))
        return velocity

    def _arrive(self, mover: _Mover, target: int) -> None:
        mover.stop, mover.target, mover.wait = target, None, mover.stage.points[target].wait
        mover.announced = True
        self.emit("route.arrived", mover.stage.id, waypoint=target + 1)

    def _near_mover(self, mover: _Mover) -> bool:
        gap = self.body.position - mover.art.transform.position
        half = self._half() + mover.stage.size * .5
        return abs(gap.x) <= half.x + _REACH and abs(gap.y) <= half.y + _REACH

    def _next(self, row: _Mover) -> int | None:
        options = row.stage.points[row.stop].destinations
        if options:
            alternate = len(options) == 2 and self._aim.x < -.25 and (
                self._attached is row.stage or self._near_mover(row))
            destination = options[1] if alternate else options[0]
            if len(options) == 2:
                self.emit("route.branched", row.stage.id, waypoint=row.stop + 1, destination=destination + 1)
            return destination
        candidate = row.stop + row.direction
        if 0 <= candidate < len(row.stage.points):
            return candidate
        if row.stage.mode == "once":
            return None
        if row.stage.mode == "loop":
            return candidate % len(row.stage.points)
        row.direction = -row.direction
        return row.stop + row.direction

    def _move_route(self, mover: _Mover, seconds: float) -> None:
        if not mover.announced:
            self._arrive(mover, mover.stop)
        if mover.target is None:
            remaining = seconds - mover.wait
            mover.wait = max(0., -remaining)
            if remaining <= 0:
                return
            mover.target = self._next(mover)
            if mover.target is None:
                return
            self.emit("route.departed", mover.stage.id, waypoint=mover.stop + 1, destination=mover.target + 1)
            seconds = remaining
        target = mover.target
        offset = self._stop_point(mover.stage, target) - mover.art.transform.position
        distance = _length(offset)
        if distance <= .001:
            self._arrive(mover, target)
            return
        desired = offset * (min(distance, mover.stage.speed * seconds) / distance)
        passenger = self._attached is mover.stage
        exclude = self.body.collider if passenger or not self.top_down else None
        hit = self.world.sweep(mover.collider, desired, exclude=exclude)
        fraction = min(1., hit.distance / _length(desired)) if hit is not None else 1.
        if passenger:
            blocked = self.world.sweep(self.body.collider, desired, exclude=mover.collider)
            if blocked is not None:
                fraction = min(fraction, blocked.distance / _length(desired))
        delta = desired * fraction
        mover.art.transform.position += delta
        if passenger and delta != Vec2():
            self.body.teleport(self.body.position + delta)
        if _length(offset - delta) <= .001:
            self._arrive(mover, target)

    def begin(self, seconds: float, controls: Controls | None) -> None:
        self._forced = None
        self._started = self.body.position
        for stage in self.spec.stages:
            active = self.enabled(stage.id)
            self.sprites[stage.id].visible = active
            if line := self._lines.get(stage.id):
                line.visible = active
            if mover := self.movers.get(stage.id):
                if self.world.is_enabled(mover.collider) != active:
                    self.world.set_enabled(mover.collider, active)
        if self._attached is not None and not self.enabled(self._attached.id):
            self._detach()
        if controls is None or seconds <= 0:
            return
        self._aim = self._input_direction(controls)
        pressed = {action for action in _ROUTE_ACTIONS if controls.action_pressed(action)}
        jump = controls.action_pressed("jump")
        # Platformer defaults also bind Up to jump. On ladders that input climbs first.
        climb_input = controls.action_pressed("move.up") or controls.action_pressed("move.down")
        attached = self._attached
        if attached is not None:
            toggle = _ATTACH_ACTIONS[attached.kind] in pressed
            jump_release = jump and attached.kind != "ledge" and (attached.kind != "ladder" or not climb_input)
            if toggle or jump_release:
                self._detach()
                if jump_release and attached.kind in ("zipline", "grapple"):
                    speed = self.body.velocity
                    self.body.launch(Vec2(speed.x, min(speed.y, -100.)))
        elif pressed:
            self._attach_nearest(pressed)
        for mover in self.movers.values():
            if self.world.is_enabled(mover.collider):
                self._move_route(mover, seconds)
        if (not self.top_down and not pressed and (not jump or climb_input)
                and self._attached is None and abs(self._aim.y) > .25):
            self._try_ladder()
        if attached := self._attached:
            self._set_slide(None)
            self._traverse(attached, seconds, jump)
        else:
            self._wall_jump(jump)

    @staticmethod
    def _input_direction(controls: Controls) -> Vec2:
        horizontal = int(controls.action_held("move.right")) - int(controls.action_held("move.left"))
        vertical = int(controls.action_held("move.down")) - int(controls.action_held("move.up"))
        return Vec2(horizontal, vertical) if horizontal or vertical else Vec2(controls.left_stick.x, -controls.left_stick.y)

    def _attach_nearest(self, pressed: set[str]) -> None:
        candidates = []
        for stage in self.spec.stages:
            action = _ATTACH_ACTIONS.get(stage.kind)
            if action is None or action not in pressed or not self.enabled(stage.id):
                continue
            position = self.body.position
            if mover := self.movers.get(stage.id):
                if self._near_mover(mover) and self._clear_between(mover.art.transform.position, mover.collider):
                    candidates.append((_length(position - mover.art.transform.position), stage))
            elif not self.top_down and stage.kind in ("zipline", "ledge", "grapple"):
                distance = _length(position - stage.center)
                if stage.kind == "grapple":
                    eligible = 12. <= distance <= stage.reach and position.y >= stage.center.y - 6.
                else:
                    eligible = stage.contains(position, _REACH + self._half().y)
                if eligible and (stage.kind != "ledge" or not self.body.grounded) and self._clear_between(stage.center):
                    candidates.append((distance, stage))
        if not candidates:
            return
        stage = min(candidates, key=lambda candidate: candidate[0])[1]
        self._attached = stage
        if stage.kind in _MOVERS:
            self.emit("vehicle.boarded", stage.id)
        elif stage.kind == "ledge":
            self.emit("ledge.grabbed", stage.id)
        elif stage.kind == "zipline":
            self.emit("zipline.mounted", stage.id)
        elif stage.kind == "grapple":
            arm = self.body.position - stage.center
            self._rope_length = _length(arm)
            tangent = Vec2(arm.y, -arm.x) * (1. / self._rope_length)
            self._angular = _dot(self.body.velocity, tangent) / self._rope_length
            rope = self._ropes[stage.id]
            self._update_segment(rope, stage.center, self.body.position)
            rope.visible = True
            self.emit("grapple.attached", stage.id)

    def _clear_between(self, end: Vec2, allowed: Collider2D | None = None) -> bool:
        offset = end - self.body.position
        distance = _length(offset)
        # A ledge or grapple marker can be set directly on a supporting wall.
        reach = max(0., distance - max(self._half().x, self._half().y) - 6.)
        if reach == 0.:
            return True
        hit = self.world.sweep(self.body.collider, offset * (reach / distance))
        return hit is None or hit.collider is allowed

    def _try_ladder(self) -> None:
        position = self.body.position
        for stage in self.spec.stages:
            if stage.kind != "ladder" or not self.enabled(stage.id) or not stage.contains(position, _REACH):
                continue
            low = stage.position.y - self._half().y - .25
            high = stage.position.y + stage.size.y + self._half().y
            if self._aim.y < 0 and position.y <= low + .5 or self._aim.y > 0 and position.y >= high - .5:
                continue
            self._attached = stage
            self.emit("ladder.mounted", stage.id)
            break

    def _detach(self, *, completed: bool = False) -> None:
        stage = self._attached
        self._attached, self._mantle, self._forced = None, None, None
        if stage is None:
            return
        if stage.kind == "grapple":
            self._ropes[stage.id].visible = False
        if stage.kind in _MOVERS:
            event = "vehicle.exited"
        else:
            event = {"ladder": "ladder.dismounted", "ledge": "ledge.mantled" if completed else "ledge.released",
                     "zipline": "zipline.dismounted", "grapple": "grapple.released"}[stage.kind]
        self.emit(event, stage.id)

    def _approach(self, goal: Vec2, speed: float, seconds: float) -> Vec2:
        offset = goal - self.body.position
        distance = _length(offset)
        return offset * (min(distance / seconds, speed) / distance) if distance > .001 else Vec2()

    def _traverse(self, stage: RouteStage, seconds: float, jump: bool) -> None:
        position = self.body.position
        if stage.kind in _MOVERS:
            self._forced = Vec2()
        elif stage.kind == "ladder":
            low = stage.position.y - self._half().y - .25
            high = stage.position.y + stage.size.y + self._half().y
            y = _limit(position.y + self._aim.y * stage.speed * seconds, low, high)
            x = _limit((stage.center.x - position.x) / seconds, -stage.speed, stage.speed)
            self._forced = Vec2(x, (y - position.y) / seconds)
        elif stage.kind == "ledge":
            if self._mantle is None and (jump or self._aim.y < -.25):
                height = max(self._half().y, stage.position.y - self._half().y - .5)
                self._mantle = (Vec2(position.x, height), Vec2(stage.center.x, height), 0.)
            self._forced = Vec2()
            if self._mantle is not None:
                lift, land, elapsed = self._mantle
                goal = lift if abs(position.y - lift.y) > 1. else land
                self._forced = self._approach(goal, stage.speed, seconds)
                self._mantle = lift, land, elapsed + seconds
        elif stage.kind == "zipline":
            self._forced = self._approach(self._endpoint(stage), stage.speed, seconds)
        elif stage.kind == "grapple":
            arm = position - stage.center
            angle = atan2(arm.x, arm.y)
            gravity = self.body.settings.gravity if isinstance(self.body, PlatformerController2D) else 900.
            acceleration = (-gravity * sin(angle) + self._aim.x * stage.pump * cos(angle)) / self._rope_length
            self._angular = (self._angular + acceleration * seconds) * max(0., 1. - .16 * seconds)
            angle += self._angular * seconds
            goal = stage.center + Vec2(sin(angle), cos(angle)) * self._rope_length
            self._forced = (self._clamp(goal, self._half()) - position) * (1. / seconds)

    def _set_slide(self, stage: RouteStage | None) -> None:
        if stage is self._slide:
            return
        if self._slide is not None:
            self.emit("wall.slide_ended", self._slide.id)
        self._slide = stage
        if stage is not None:
            self.emit("wall.slide_started", stage.id)

    def _wall_jump(self, jump: bool) -> None:
        active = None
        toward = 1. if self._aim.x > .25 else -1. if self._aim.x < -.25 else 0.
        if toward and not self.top_down and not self.body.grounded and self.body.velocity.y >= 0.:
            hit = self.world.sweep(self.body.collider, Vec2(toward * 2., 0.))
            if hit is not None and abs(hit.normal.x) > .5:
                active = next((stage for stage in self.spec.stages if stage.kind == "wall-traversal"
                               and self.enabled(stage.id) and stage.contains(self.body.position, self._half().x)), None)
        self._set_slide(active)
        if jump and active is not None:
            self.body.launch(Vec2(-toward * active.jump.x, -active.jump.y))
            self.emit("wall.jumped", active.id)
            self._set_slide(None)

    def finish(self, seconds: float, controls: Controls | None) -> None:
        stage = self._attached
        position = self.body.position
        if stage is not None and controls is not None and seconds > 0:
            if stage.kind == "zipline" and (_length(position - self._endpoint(stage)) < 1.
                                             or _length(position - self._started) < .01):
                self._detach(completed=True)
            elif stage.kind == "ledge" and self._mantle is not None:
                _, landing, elapsed = self._mantle
                if _length(position - landing) < 1.:
                    self._detach(completed=True)
                elif elapsed > 1.:
                    self._detach()
            elif stage.kind == "ladder":
                low = stage.position.y - self._half().y - .25
                high = stage.position.y + stage.size.y + self._half().y
                if self._aim.y < -.25 and position.y <= low + .5 or self._aim.y > .25 and position.y >= high - .5:
                    self._detach(completed=True)
            elif stage.kind == "grapple":
                self._update_segment(self._ropes[stage.id], stage.center, position)
                if abs(_length(position - stage.center) - self._rope_length) > 4.:
                    self._detach()
        rail = next((row for row in self.spec.stages if row.kind == "camera-rail"
                     and self.enabled(row.id) and row.contains(position)), None)
        if rail is not self._rail:
            if self._rail is not None:
                self.emit("camera.rail_exited", self._rail.id)
            self._rail = rail
            if rail is not None:
                self.emit("camera.rail_entered", rail.id)
        self.camera()

    def camera(self) -> None:
        """Apply after the starter's normal camera follow, including on the render frame."""
        rail = self._rail
        if rail is None or not self.enabled(rail.id):
            return
        axis = self._endpoint(rail) - rail.center
        norm = _dot(axis, axis)
        if norm <= .001:
            return
        fraction = _limit(_dot(self.body.position - rail.center, axis) / norm, 0., 1.)
        center = rail.center + axis * fraction + rail.camera_offset
        width, height = self.scene.viewport.window_size
        camera = self.scene.camera2d
        camera.position = center - Vec2(width, height) * (.5 / camera.zoom)
