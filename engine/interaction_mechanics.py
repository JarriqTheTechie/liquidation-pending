"""Solid room props that the player can push or pull while holding Grab."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from math import hypot, inf, isfinite

from .assets import TextureData
from .character2d import CharacterController2D, PlatformerController2D
from .collision2d import Box2D, Collider2D
from .geometry import Color
from .input import GamepadButton, Key
from .scene import Scene
from .vector import VectorArtwork
from .world2d import Sprite, Transform2D, Vec2


GRAB_BUTTONS = (Key.G, GamepadButton.RIGHT_SHOULDER)
_REACH = 8.
_EPSILON = 1e-6
_GRIP_TINT = Color(1., .95, .75)
_RELEASED_TINT = Color(1., 1., 1.)


@dataclass(frozen=True, slots=True)
class PushableSpec:
    id: str
    position: Vec2
    size: Vec2
    speed: float

    @classmethod
    def read(cls, mechanics: Mapping[str, object], room_size: Vec2, reserved: set[str]) -> tuple[PushableSpec, ...]:
        rows = mechanics.get("props", [])
        if not isinstance(rows, list):
            raise ValueError("mechanics.props must be an array")
        parsed = []
        used = set(reserved)
        for row in rows:
            identity = row.get("id") if isinstance(row, dict) else None
            if not isinstance(identity, str) or not identity.strip() or "/" in identity or identity in used:
                raise ValueError("Each pushable prop needs a unique local ID")
            x, y = row.get("x"), row.get("y")
            width, height, speed = row.get("width", 24), row.get("height", 24), row.get("speed", 70)
            if any(type(value) not in (float, int) or not isfinite(value) for value in (x, y, width, height, speed)):
                raise ValueError(f"{identity}: prop position, dimensions, and speed must be finite numbers")
            if min(width, height, speed) <= 0:
                raise ValueError(f"{identity}: prop dimensions and speed must be positive")
            if min(x, y) < 0 or x + width > room_size.x or y + height > room_size.y:
                raise ValueError(f"{identity}: the whole prop must fit inside the room")
            used.add(identity)
            parsed.append(cls(identity, Vec2(x, y), Vec2(width, height), speed))
        return tuple(parsed)


def pushable_texture() -> TextureData:
    palette = {"#": (48, 30, 25, 255), "b": (139, 78, 43, 255),
               "l": (194, 125, 70, 255), "h": (240, 170, 99, 255)}
    rows = ("############", "#hlhhhhhlhh#", "#lhbbbbbhll#", "#lbhbbbhbll#",
            "#lbbhbhbbll#", "#lbbbhbbbll#", "#lbbhbhbbll#", "#lbhbbbhbll#",
            "#lhbbbbbhll#", "#hlhhhhhlhh#", "############")
    return TextureData(width=len(rows[0]), height=len(rows),
                       rgba=bytes(channel for row in rows for pixel in row for channel in palette[pixel]))


@dataclass(slots=True)
class _Crate:
    spec: PushableSpec
    art: Sprite
    body: Collider2D
    fall_speed: float = 0.
    custom_art: bool = False


class RoomProps:
    """Keep a grabbed crate solid and move it together with the native controller."""

    def __init__(self, specs: tuple[PushableSpec, ...], scene: Scene, player: CharacterController2D, room_size: Vec2,
                 layer: int, emit: Callable[..., None], saved: Mapping[str, object] | None = None, *,
                 graphics: Mapping[str, str | TextureData | VectorArtwork] | None = None) -> None:
        self.player = player
        self.world = player.world
        self.room_size = room_size
        self.emit = emit
        self.platformer = isinstance(player, PlatformerController2D)
        self.crates: list[_Crate] = []
        self._grip = False
        self._grabbed: _Crate | None = None
        self._pull: tuple[_Crate, Vec2, float] | None = None
        self._moved: tuple[str, str] | None = None
        self._last_move: tuple[str, str] | None = None
        self._previous_filter = player.motion_filter
        player.motion_filter = self._limit_motion
        art = pushable_texture()
        artwork = graphics or {}
        body = player.collider
        # Existing room collision masks distinguish player and terrain. A prop contacts both.
        crate_layer = body.layer | (body.mask & -body.mask)
        for spec in specs:
            center = spec.position + spec.size * .5
            point = (saved or {}).get(spec.id)
            if isinstance(point, list) and len(point) == 2 and all(
                type(value) in (int, float) and isfinite(value) for value in point
            ):
                half = spec.size * .5
                center = Vec2(max(half.x, min(room_size.x - half.x, point[0])),
                              max(half.y, min(room_size.y - half.y, point[1])))
            custom = artwork.get(spec.id)
            sprite = Sprite(custom or art, transform=Transform2D(position=center), size=spec.size,
                            layer=layer, sampling="inherit" if custom else "nearest")
            handle = scene.add(sprite, name=spec.id)
            crate = self.world.add(handle, sprite.transform, Box2D(spec.size.x, spec.size.y), layer=crate_layer)
            self.crates.append(_Crate(spec, sprite, crate, custom_art=bool(custom)))

    def snapshot(self) -> dict[str, list[float]]:
        return {crate.spec.id: [crate.art.transform.position.x, crate.art.transform.position.y]
                for crate in self.crates}

    def close(self) -> None:
        if self.player.motion_filter == self._limit_motion:
            self.player.motion_filter = self._previous_filter

    def begin(self, grip: bool) -> None:
        self._grip = grip
        self._pull = None
        self._moved = None
        if not grip:
            self._grab(None)

    def _grab(self, crate: _Crate | None) -> None:
        if crate is self._grabbed:
            return
        if self._grabbed and not self._grabbed.custom_art:
            self._grabbed.art.tint = _RELEASED_TINT
        self._grabbed = crate
        if self._grabbed and not self._grabbed.custom_art:
            self._grabbed.art.tint = _GRIP_TINT

    def _distance(self, crate: _Crate) -> float:
        if not self.world.is_enabled(crate.body):
            return inf
        offset = crate.art.transform.position - self.player.position
        shape = self.player.collider.shape
        half = Vec2(shape.width * .5, shape.height * .5) if isinstance(shape, Box2D) else Vec2(shape.radius, shape.radius)
        reach = crate.spec.size * .5 + half
        if self.platformer and (abs(offset.y) >= reach.y or abs(offset.x) < half.x):
            return inf
        distance = hypot(max(0., abs(offset.x) - reach.x), max(0., abs(offset.y) - reach.y))
        if distance > _REACH:
            return inf
        hit = self.world.sweep(self.player.collider, offset)
        return distance if hit is None or hit.collider is crate.body else inf

    def _available(self, crate: _Crate, axis: Vec2, distance: float, *,
                   exclude: Collider2D | None = None) -> float:
        center = crate.art.transform.position
        half = crate.spec.size * .5
        for position, direction, low, high in ((center.x, axis.x, half.x, self.room_size.x - half.x),
                                               (center.y, axis.y, half.y, self.room_size.y - half.y)):
            if direction:
                distance = min(distance, max(0., ((high if direction > 0 else low) - position) / direction))
        hit = self.world.sweep(crate.body, axis * distance, exclude=exclude)
        return distance if hit is None else min(hit.distance, distance)

    def _limit_motion(self, velocity: Vec2, seconds: float) -> Vec2:
        if self._previous_filter is not None:
            velocity = self._previous_filter(velocity, seconds)
        if not self._grip or self.platformer and (not self.player.grounded or velocity.y < 0):
            self._grab(None)
            return velocity
        crate = self._grabbed
        if crate is None or self._distance(crate) == inf:
            candidate = min(self.crates, key=self._distance)
            crate = candidate if self._distance(candidate) < inf else None
            self._grab(crate)
        planar = Vec2(velocity.x, 0.) if self.platformer else velocity
        speed = hypot(planar.x, planar.y)
        if crate is None or speed <= _EPSILON:
            return velocity
        axis = planar * (1. / speed)
        peer = crate.art.transform.position - self.player.position
        approach = peer.x * axis.x + peer.y * axis.y
        if abs(approach) <= _EPSILON:
            return velocity
        distance = min(speed, crate.spec.speed) * seconds
        obstacle = self.world.sweep(self.player.collider, axis * distance, exclude=crate.body)
        if obstacle is not None:
            distance = min(obstacle.distance, distance)
        if approach > 0:
            distance = self._available(crate, axis, distance)
            travel = self.world.move_and_slide(crate.body, axis * distance, max_slides=1)
            if hypot(travel.x, travel.y) > _EPSILON:
                self._moved = ("object.pushed", crate.spec.id)
        else:
            distance = self._available(crate, axis, distance, exclude=self.player.collider)
            self._pull = (crate, axis, distance)
        limited = axis * (distance / seconds)
        return Vec2(limited.x, velocity.y) if self.platformer else limited

    def finish(self, seconds: float) -> None:
        if self._pull is not None:
            crate, axis, distance = self._pull
            walked = self.player.motion.travel
            length = max(0., min(distance, walked.x * axis.x + walked.y * axis.y))
            travel = self.world.move_and_slide(crate.body, axis * length, max_slides=1)
            if hypot(travel.x, travel.y) > _EPSILON:
                self._moved = ("object.pulled", crate.spec.id)
        self._pull = None
        self._grip = False
        if self._moved is not None and self._moved != self._last_move:
            event, identity = self._moved
            self.emit(event, identity)
        self._last_move = self._moved
        if isinstance(self.player, PlatformerController2D):
            for crate in self.crates:
                if not self.world.is_enabled(crate.body):
                    continue
                settings = self.player.settings
                crate.fall_speed = min(settings.max_fall_speed, crate.fall_speed + settings.gravity * seconds)
                distance = crate.fall_speed * seconds
                down = Vec2(0., 1.)
                fallen = self._available(crate, down, distance)
                self.world.move_and_slide(crate.body, down * fallen, max_slides=1)
                if fallen < distance:
                    crate.fall_speed = 0.
