"""Carryable objects, sockets, and area effects for authored 2D rooms."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from math import hypot, isfinite

from .assets import TextureData
from .character2d import CharacterController2D, MotionEnvironment2D, PlatformerController2D
from .collision2d import Box2D, Collider2D
from .geometry import Color
from .input import Controls, Key
from .scene import Scene
from .vector import VectorArtwork
from .world2d import Sprite, Vec2


CARRY_BUTTON = Key.C
THROW_BUTTON = Key.V
_REACH = 10.
_PIXEL = TextureData(width=1, height=1, rgba=bytes((255, 255, 255, 255)))
_STRENGTHS = {"conveyor": 1., "ice": .22, "mud": .55, "water": .62,
              "buoyancy": 1.2, "bounce": 320., "gravity": .5}
_COLORS = {"conveyor": Color(.96, .61, .18), "ice": Color(.52, .85, 1.),
           "mud": Color(.63, .37, .20), "water": Color(.22, .53, .96),
           "buoyancy": Color(.16, .80, .78), "bounce": Color(.93, .80, .16),
           "gravity": Color(.70, .48, .96)}
_EMPTY_SOCKET = Color(.71, .59, .24)


def _number(row: Mapping[str, object], key: str, default: float | None = None) -> float:
    value = row.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{key} must be a finite number")
    return float(value)


def _positive(row: Mapping[str, object], key: str, default: float) -> float:
    value = _number(row, key, default)
    if value <= 0:
        raise ValueError(f"{key} must be positive")
    return value


def _flag(row: Mapping[str, object], key: str, default: bool) -> bool:
    value = row.get(key, default)
    if not isinstance(value, bool):
        raise ValueError(f"{key} must be a boolean")
    return value


@dataclass(frozen=True, slots=True)
class _Rect:
    id: str
    position: Vec2
    size: Vec2

    @property
    def center(self) -> Vec2:
        return self.position + self.size * .5

    def includes(self, point: Vec2, margin: Vec2 = Vec2()) -> bool:
        left, top = self.position.x, self.position.y
        return (left - margin.x <= point.x <= left + self.size.x + margin.x
                and top - margin.y <= point.y <= top + self.size.y + margin.y)


@dataclass(frozen=True, slots=True)
class ObjectSpec:
    area: _Rect
    carryable: bool
    breakable: bool
    stackable: bool
    throw_speed: float
    break_speed: float


@dataclass(frozen=True, slots=True)
class SocketSpec:
    area: _Rect
    accepts: str | None


@dataclass(frozen=True, slots=True)
class SurfaceSpec:
    area: _Rect
    kind: str
    strength: float
    flow: Vec2


@dataclass(frozen=True, slots=True)
class RoomObjectSpec:
    objects: tuple[ObjectSpec, ...]
    sockets: tuple[SocketSpec, ...]
    surfaces: tuple[SurfaceSpec, ...]

    @classmethod
    def read(cls, mechanics: Mapping[str, object], room_size: Vec2,
             reserved: set[str] | None = None) -> RoomObjectSpec | None:
        used = set(reserved or ())

        def areas(key: str, default_size: float) -> list[tuple[_Rect, Mapping[str, object]]]:
            source = mechanics.get(key, [])
            if not isinstance(source, list):
                raise ValueError(f"mechanics.{key} must be an array")
            result = []
            for row in source:
                identity = row.get("id") if isinstance(row, Mapping) else None
                if not isinstance(identity, str) or not identity.strip() or "/" in identity or identity in used:
                    raise ValueError(f"Each mechanics.{key} entry needs a unique local ID")
                position = Vec2(_number(row, "x"), _number(row, "y"))
                size = Vec2(_positive(row, "width", default_size), _positive(row, "height", default_size))
                if (min(position.x, position.y) < 0 or position.x + size.x > room_size.x
                        or position.y + size.y > room_size.y):
                    raise ValueError(f"{identity}: the whole {key.rstrip('s')} must fit inside the room")
                used.add(identity)
                result.append((_Rect(identity, position, size), row))
            return result

        objects = tuple(ObjectSpec(area, _flag(row, "carryable", True), _flag(row, "breakable", False),
                                   _flag(row, "stackable", True), _positive(row, "throwSpeed", 300.),
                                   _positive(row, "breakSpeed", 190.))
                        for area, row in areas("objects", 20.))
        names = {obj.area.id for obj in objects}
        sockets = []
        for area, row in areas("sockets", 28.):
            accepts = row.get("accepts")
            if accepts == "":
                accepts = None
            if accepts is not None and (not isinstance(accepts, str) or accepts not in names):
                raise ValueError(f"{area.id}: socket accepts must name an authored room object")
            sockets.append(SocketSpec(area, accepts))
        surfaces = []
        for area, row in areas("surfaces", 48.):
            kind = row.get("kind")
            if not isinstance(kind, str) or kind not in _STRENGTHS:
                raise ValueError(f"{area.id}: choose a supported surface kind")
            strength = _number(row, "strength", _STRENGTHS[kind])
            if kind != "gravity" and strength <= 0:
                raise ValueError(f"{area.id}: {kind} strength must be positive")
            default_current = {"conveyor": 70., "water": 35.}.get(kind, 0.)
            flow = Vec2(_number(row, "vx", default_current), _number(row, "vy", 0.))
            surfaces.append(SurfaceSpec(area, kind, strength, flow))
        return cls(objects, tuple(sockets), tuple(surfaces)) if objects or sockets or surfaces else None


def _box_art(breakable: bool) -> TextureData:
    palette = ((41, 26, 28, 255), (146, 88, 52, 255), (223, 155, 83, 255),
               (248, 199, 113, 255) if breakable else (187, 120, 64, 255))
    rows = ("0000000000", "0222222220", "0211111120", "0213333120", "0213131120",
            "0211131120", "0211311120", "0211111120", "0222222220", "0000000000")
    return TextureData(width=10, height=10, rgba=bytes(c for row in rows for cell in row for c in palette[int(cell)]))


def body_sprite(size: Vec2, *, breakable: bool = False) -> Sprite:
    return Sprite(_box_art(breakable), size=size, sampling="nearest")


def socket_sprite(size: Vec2) -> Sprite:
    return Sprite(_PIXEL, size=size, opacity=.6, tint=_EMPTY_SOCKET, sampling="nearest")


def surface_sprite(kind: str, size: Vec2) -> Sprite | None:
    tint = _COLORS.get(kind)
    if tint is None:
        return None
    return Sprite(_PIXEL, size=size, opacity=.32, tint=tint, sampling="nearest")


@dataclass(slots=True)
class _Body:
    spec: ObjectSpec
    art: Sprite
    collider: Collider2D
    velocity: Vec2 = Vec2()
    broken: bool = False
    thrown: bool = False
    socket: str | None = None
    stacked_on: str | None = None

    @property
    def position(self) -> Vec2:
        return self.art.transform.position


@dataclass(slots=True)
class _Socket:
    spec: SocketSpec
    art: Sprite
    occupant: str | None = None
    custom_art: bool = False


class RoomObjects:
    """Run room-local objects and apply terrain effects to the existing character motor."""

    def __init__(self, spec: RoomObjectSpec, scene: Scene, body: CharacterController2D, room_size: Vec2,
                 layer: int, emit: Callable[..., None], saved: Mapping[str, object] | None = None, *,
                 enabled: Callable[[str], bool] | None = None,
                 visible: Callable[[str], bool] | None = None,
                 graphics: Mapping[str, str | TextureData | VectorArtwork] | None = None) -> None:
        self.spec, self.body, self.room_size, self.emit = spec, body, room_size, emit
        self.world = body.world
        self.platform = body if isinstance(body, PlatformerController2D) else None
        self._enabled = enabled
        self._visible = visible
        self._overrides: dict[str, bool] = {}
        self._gameplay = False
        self.facing = Vec2(1., 0.)
        self._held: _Body | None = None
        self._touching: set[str] = set()
        self._bounced: set[str] = set()
        self._prior_environment = body.environment
        self.objects: dict[str, _Body] = {}
        self.sockets: dict[str, _Socket] = {}
        self.sprites: dict[str, Sprite] = {}
        self.colliders: dict[str, Collider2D] = {}
        self._by_collider: dict[Collider2D, _Body] = {}
        self._surface_ids = {surface.area.id for surface in spec.surfaces}
        artwork = graphics or {}
        player_collider = body.collider
        crate_layer = player_collider.layer | (player_collider.mask & -player_collider.mask)

        def sprite(area: _Rect, built_in: Sprite, depth: int) -> Sprite:
            custom = artwork.get(area.id)
            art = Sprite(custom, size=area.size) if custom else built_in
            art.transform.position = area.center
            art.layer = depth
            scene.add(art, name=area.id)
            self.sprites[area.id] = art
            return art

        for surface in spec.surfaces:
            built_in = surface_sprite(surface.kind, surface.area.size)
            assert built_in is not None
            sprite(surface.area, built_in, layer - 1)
        for socket in spec.sockets:
            art = sprite(socket.area, socket_sprite(socket.area.size), layer - 1)
            self.sockets[socket.area.id] = _Socket(socket, art, custom_art=bool(artwork.get(socket.area.id)))
        for obj in spec.objects:
            art = sprite(obj.area, body_sprite(obj.area.size, breakable=obj.breakable), layer)
            collider = self.world.add(scene.entity(obj.area.id), art.transform,
                                      Box2D(obj.area.size.x, obj.area.size.y), layer=crate_layer)
            instance = _Body(obj, art, collider)
            self.objects[obj.area.id] = instance
            self.colliders[obj.area.id] = collider
            self._by_collider[collider] = instance
        for name in self.sprites:
            self._sync_state(name)
        self._restore(saved or {})

    def close(self) -> None:
        self._gameplay = False
        self.body.environment = self._prior_environment

    def _allowed(self, identity: str) -> bool:
        if identity in self._overrides:
            return self._overrides[identity]
        return self._enabled is None or self._enabled(identity)

    def _sync_state(self, identity: str) -> None:
        enabled = self._allowed(identity)
        obj = self.objects.get(identity)
        self.sprites[identity].visible = (enabled and (self._visible is None or self._visible(identity))
                                          and (obj is None or not obj.broken))
        if obj is not None:
            if not enabled:
                if obj is self._held:
                    self._held = None
                obj.velocity, obj.thrown, obj.stacked_on = Vec2(), False, None
            solid = enabled and not obj.broken and obj is not self._held
            if self.world.is_enabled(obj.collider) != solid:
                self.world.set_enabled(obj.collider, solid)
            if not enabled:
                self._empty(obj)
        socket = self.sockets.get(identity)
        if not enabled and socket is not None and socket.occupant is not None:
            self._empty(self.objects[socket.occupant])

    def set_object_enabled(self, identity: str, enabled: bool) -> bool:
        """Apply a committed Rules change to a managed object, socket, or surface."""
        if identity not in self.sprites:
            return False
        if self._enabled is not None and self._enabled(identity) == enabled:
            self._overrides.pop(identity, None)
        else:
            self._overrides[identity] = enabled
        self._sync_state(identity)
        if self._gameplay and identity in self._surface_ids:
            self.body.environment = self._environment(self._terrain(self.body.position, self._body_half()))
        return True

    def snapshot(self) -> dict[str, dict[str, object]]:
        return {name: dict(x=obj.position.x, y=obj.position.y, broken=obj.broken, socket=obj.socket)
                for name, obj in self.objects.items()}

    def _restore(self, saved: Mapping[str, object]) -> None:
        for name, obj in self.objects.items():
            entry = saved.get(name)
            if not isinstance(entry, Mapping):
                continue
            try:
                obj.art.transform.position = self._clamp(obj.spec.area, Vec2(_number(entry, "x"), _number(entry, "y")))
            except ValueError:
                continue
            if entry.get("broken") is True and obj.spec.breakable:
                self._break(obj, announce=False)
                continue
            socket_id = entry.get("socket")
            socket = self.sockets.get(socket_id) if isinstance(socket_id, str) else None
            if socket is not None and self._accepts(socket, obj):
                self._fill(socket, obj, announce=False)

    def _accepts(self, socket: _Socket, obj: _Body) -> bool:
        size = obj.spec.area.size
        aperture = socket.spec.area.size
        return (self._allowed(socket.spec.area.id) and self._allowed(obj.spec.area.id) and not obj.broken
                and socket.occupant is None and socket.spec.accepts in (None, obj.spec.area.id)
                and size.x <= aperture.x and size.y <= aperture.y)

    def _fill(self, socket: _Socket, obj: _Body, *, announce: bool = True) -> None:
        name = obj.spec.area.id
        socket.occupant, obj.socket = name, socket.spec.area.id
        if not socket.custom_art:
            socket.art.tint = Color(.38, .85, .48)
        obj.art.transform.position = socket.spec.area.center
        obj.velocity, obj.thrown = Vec2(), False
        if announce:
            self.emit("socket.filled", socket.spec.area.id, target=name)

    def _empty(self, obj: _Body) -> None:
        if obj.socket is None:
            return
        identity, obj.socket = obj.socket, None
        socket = self.sockets[identity]
        socket.occupant = None
        if not socket.custom_art:
            socket.art.tint = _EMPTY_SOCKET
        self.emit("socket.emptied", identity, target=obj.spec.area.id)

    def _break(self, obj: _Body, *, announce: bool = True) -> None:
        obj.broken, obj.art.visible = True, False
        self.world.set_enabled(obj.collider, False)
        self._empty(obj)
        if announce:
            self.emit("object.broken", obj.spec.area.id)

    def _clamp(self, area: _Rect, position: Vec2) -> Vec2:
        half = area.size * .5
        return Vec2(max(half.x, min(self.room_size.x - half.x, position.x)),
                    max(half.y, min(self.room_size.y - half.y, position.y)))

    def _body_half(self) -> Vec2:
        shape = self.body.collider.shape
        return Vec2(shape.width * .5, shape.height * .5) if isinstance(shape, Box2D) else Vec2(shape.radius, shape.radius)

    def _terrain(self, position: Vec2, half: Vec2) -> list[SurfaceSpec]:
        feet = position + Vec2(0., half.y) if self.platform is not None else position
        return [row for row in self.spec.surfaces
                if self._allowed(row.area.id) and (row.area.includes(position) or row.area.includes(feet, Vec2(0., .25)))]

    @staticmethod
    def _environment(terrain: list[SurfaceSpec]) -> MotionEnvironment2D:
        speed = traction = gravity = 1.
        flow = Vec2()
        for surface in terrain:
            kind, strength = surface.kind, surface.strength
            if kind == "ice":
                traction *= strength
            elif kind in ("mud", "water"):
                speed *= strength
            if kind == "conveyor":
                flow += surface.flow * strength
            elif kind == "water":
                flow += surface.flow
            elif kind == "buoyancy":
                gravity *= 1. - strength
            elif kind == "gravity":
                gravity *= strength
        return MotionEnvironment2D(speed, traction, traction, gravity, flow)

    def begin(self, controls: Controls | None) -> None:
        self._gameplay = controls is not None
        for name in self.sprites:
            self._sync_state(name)
        if controls is None:
            self.body.environment = self._prior_environment
            return
        self.body.environment = self._environment(self._terrain(self.body.position, self._body_half()))
        x = int(controls.action_held("move.right")) - int(controls.action_held("move.left"))
        y = int(controls.action_held("move.down")) - int(controls.action_held("move.up"))
        aim = Vec2(x, y) if x or y else Vec2(controls.left_stick.x, -controls.left_stick.y)
        if self.platform is not None:
            aim = Vec2(aim.x, 0.)
        length = hypot(aim.x, aim.y)
        if length > .15:
            self.facing = aim * (1. / length)
        if controls.action_pressed("throw") and self._held is not None:
            self._release(throw=True)
        elif controls.action_pressed("carry"):
            if self._held is not None:
                self._release(throw=False)
            else:
                self._pick()

    def _pick(self) -> None:
        center, half = self.body.position, self._body_half()
        best: tuple[float, _Body] | None = None
        for obj in self.objects.values():
            if not obj.spec.carryable or not self.world.is_enabled(obj.collider):
                continue
            offset = obj.position - center
            reach = obj.spec.area.size * .5 + half
            gap = hypot(max(0., abs(offset.x) - reach.x), max(0., abs(offset.y) - reach.y))
            if gap > _REACH:
                continue
            obstruction = self.world.sweep(self.body.collider, offset)
            if obstruction is not None and obstruction.collider is not obj.collider:
                continue
            distance = hypot(offset.x, offset.y)
            if best is None or distance < best[0]:
                best = (distance, obj)
        if best is None:
            return
        _, obj = best
        self._empty(obj)
        caught = obj.thrown and hypot(obj.velocity.x, obj.velocity.y) > 8.
        obj.velocity, obj.thrown, obj.stacked_on = Vec2(), False, None
        self._held = obj
        self.world.set_enabled(obj.collider, False)
        obj.art.transform.position = self._placement(obj, carrying=True)
        self.emit("object.caught" if caught else "object.carried", obj.spec.area.id)

    def _placement(self, obj: _Body, *, carrying: bool = False) -> Vec2:
        player_half, object_half = self._body_half(), obj.spec.area.size * .5
        reach = player_half + object_half + Vec2(1., 1.)
        offset = Vec2(self.facing.x * reach.x, self.facing.y * reach.y)
        if self.platform is not None:
            offset = Vec2(offset.x, 0. if carrying else player_half.y - object_half.y)
        return self._clamp(obj.spec.area, self.body.position + offset)

    def _release(self, *, throw: bool) -> None:
        obj = self._held
        if obj is None:
            return
        position = self._placement(obj)
        if not throw:
            aperture = next((slot for slot in self.sockets.values()
                             if self._accepts(slot, obj) and slot.spec.area.includes(position)
                             and self.world.can_place(obj.collider, slot.spec.area.center)), None)
            if aperture is not None:
                self._fill(aperture, obj)
                self._complete_release(obj, "object.dropped")
                return
        if not self.world.can_place(obj.collider, position):
            # A side-view box can be placed atop another box while the player stands beside the stack.
            if self.platform is None or throw or not obj.spec.stackable:
                return
            support = next((other for other in self.objects.values()
                            if other is not obj and other.spec.stackable and self.world.is_enabled(other.collider)
                            and abs(other.position.x - position.x) <= other.spec.area.size.x * .5), None)
            if support is None:
                return
            height = (support.spec.area.size.y + obj.spec.area.size.y) * .5
            position = Vec2(support.position.x, support.position.y - height)
            if self._clamp(obj.spec.area, position) != position or not self.world.can_place(obj.collider, position):
                return
        obj.art.transform.position = position
        if throw:
            speed = obj.spec.throw_speed
            obj.velocity = self.facing * speed + Vec2(0., -speed * .28 if self.platform is not None else 0.)
            obj.thrown = True
        self._complete_release(obj, "object.thrown" if throw else "object.dropped")

    def _complete_release(self, obj: _Body, event: str) -> None:
        self._held = None
        self._sync_state(obj.spec.area.id)
        self.emit(event, obj.spec.area.id)

    def finish(self, seconds: float) -> None:
        if self._held is not None:
            self._held.art.transform.position = self._placement(self._held, carrying=True)
        active = self._terrain(self.body.position, self._body_half())
        touching = {row.area.id for row in active}
        for row in active:
            if row.area.id not in self._touching:
                self.emit("surface.entered", row.area.id, kind=row.kind)
        for row in self.spec.surfaces:
            if row.area.id in self._touching - touching:
                self.emit("surface.exited", row.area.id, kind=row.kind)
        self._touching = touching
        self._bounced.intersection_update(touching)
        for row in active:
            if row.kind != "bounce" or row.area.id in self._bounced:
                continue
            velocity = self.body.velocity
            if self.platform is not None:
                if not self.body.grounded and velocity.y <= 0:
                    continue
                impulse = Vec2(velocity.x + row.flow.x, -row.strength)
            else:
                direction = row.flow if row.flow != Vec2() else self.facing
                impulse = direction * (row.strength / hypot(direction.x, direction.y))
            self.body.launch(impulse)
            self._bounced.add(row.area.id)
            self.emit("bounce.activated", row.area.id)
            break
        travel: dict[str, Vec2] = {}
        for obj in sorted(self.objects.values(), key=lambda item: -item.position.y):
            if not self.world.is_enabled(obj.collider) or obj.socket is not None:
                continue
            previous = obj.position
            if carried := travel.get(obj.stacked_on or ""):
                self.world.move_and_slide(obj.collider, carried)
            self._step_object(obj, seconds)
            travel[obj.spec.area.id] = obj.position - previous

    def _step_object(self, obj: _Body, seconds: float) -> None:
        if seconds <= 0:
            return
        zone = self._environment(self._terrain(obj.position, obj.spec.area.size * .5))
        velocity = obj.velocity
        drag = max(0., 1. - seconds * (4. / max(.1, zone.speed)))
        if self.platform is not None:
            settings = self.platform.settings
            fall = velocity.y + settings.gravity * zone.gravity * seconds
            velocity = Vec2(velocity.x * drag, max(-settings.max_fall_speed, min(settings.max_fall_speed, fall)))
        else:
            velocity *= drag
        displacement = (velocity + zone.flow) * seconds
        destination = self._clamp(obj.spec.area, obj.position + displacement)
        requested = destination - obj.position
        hit = self.world.sweep(obj.collider, requested)
        if hit is not None:
            impact = abs(velocity.x * hit.normal.x + velocity.y * hit.normal.y)
            target = self._by_collider.get(hit.collider)
            if obj.spec.breakable and impact >= obj.spec.break_speed:
                self._break(obj)
                return
            if obj.thrown and target is not None and target.spec.breakable and impact >= target.spec.break_speed:
                self._break(target)
        actual = self.world.move_and_slide(obj.collider, requested)
        velocity = Vec2(0. if abs(actual.x - displacement.x) > 1e-6 else velocity.x,
                        0. if abs(actual.y - displacement.y) > 1e-6 else velocity.y)
        obj.velocity = velocity
        if hypot(velocity.x, velocity.y) <= 8.:
            obj.thrown = False
        if self.platform is None:
            return
        ground = self.world.sweep(obj.collider, Vec2(0., .15))
        support = self._by_collider.get(ground.collider) if ground is not None and ground.normal.y < -.5 else None
        if support is None:
            obj.stacked_on = None
        elif obj.spec.stackable and support.spec.stackable:
            if obj.stacked_on != support.spec.area.id:
                obj.stacked_on = support.spec.area.id
                self.emit("object.stacked", obj.spec.area.id, target=support.spec.area.id)
        else:
            obj.stacked_on = None
            side = 1. if obj.position.x >= support.position.x else -1.
            slide = self._clamp(obj.spec.area, obj.position + Vec2(side * 26. * seconds, 0.)) - obj.position
            self.world.move_and_slide(obj.collider, slide)
