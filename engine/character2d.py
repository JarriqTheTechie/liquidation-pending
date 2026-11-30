"""Fixed-tick character motion in world pixels, with positive Y pointing down."""

from dataclasses import dataclass
from collections.abc import Callable
from math import floor, hypot, isfinite

from .collision2d import Collider2D, CollisionWorld2D, Hit2D
from .world2d import Transform2D, Vec2


def _check_seconds(seconds: float) -> None:
    if not isfinite(seconds) or seconds < 0:
        raise ValueError("seconds must be finite and nonnegative")


@dataclass(frozen=True, slots=True)
class CharacterMotion2D:
    """Total world travel, velocity relative to the support, and contact hits for a tick."""

    travel: Vec2 = Vec2()
    velocity: Vec2 = Vec2()
    contacts: tuple[Hit2D, ...] = ()
    floor: Hit2D | None = None

    @property
    def grounded(self) -> bool:
        return self.floor is not None

    @property
    def support(self) -> Collider2D | None:
        return self.floor.collider if self.floor else None

    @property
    def wall(self) -> Hit2D | None:
        return next((h for h in self.contacts if abs(h.normal.x) > abs(h.normal.y)), None)

    @property
    def ceiling(self) -> Hit2D | None:
        return next((h for h in self.contacts if h.normal.y >= abs(h.normal.x)), None)


class CharacterController2D:
    """Move an existing collider by velocity. Update translating platforms before their riders."""

    def __init__(self, world: CollisionWorld2D, collider: Collider2D) -> None:
        if not world.contains(collider) or collider.sensor:
            raise ValueError("A character needs a registered solid collider in this world")
        self.world = world
        self.collider = collider
        self._support_position = Vec2()
        self._last_position = self.position
        self._platform_positions = self._read_platforms()
        self._motion = CharacterMotion2D()
        self._finish(Vec2(), Vec2(), [], self._probe(Vec2()))

    @property
    def position(self) -> Vec2:
        return self.collider.transform.transform_point(Vec2())

    @property
    def motion(self) -> CharacterMotion2D:
        return self._motion

    @property
    def velocity(self) -> Vec2:
        return self.motion.velocity

    @property
    def support(self) -> Collider2D | None:
        support = self.motion.support
        return support if support is not None and self.world.is_enabled(support) else None

    @property
    def grounded(self) -> bool:
        return self.support is not None

    def _probe(self, velocity: Vec2) -> Hit2D | None:
        floor = self.world.sweep(self.collider, Vec2(0, .05))
        if floor is None or -floor.normal.y < abs(floor.normal.x):
            return None
        # A jump can depart a supporting face even on the first tick of motion.
        if velocity.x * floor.normal.x + velocity.y * floor.normal.y > 1e-9:
            return None
        return floor

    def _finish(self, travel: Vec2, velocity: Vec2, contacts: list[Hit2D],
                floor: Hit2D | None) -> CharacterMotion2D:
        if floor is not None:
            self._support_position = floor.collider.transform.transform_point(Vec2())
            if not any(h.collider is floor.collider and h.normal == floor.normal for h in contacts):
                contacts.append(floor)
        self._last_position = self.position
        self._motion = CharacterMotion2D(travel, velocity, tuple(contacts), floor)
        return self._motion

    def _place(self, position: Vec2) -> None:
        pose = self.collider.transform
        pose.position = pose.parent.inverse_transform_point(position) if pose.parent else position

    def _read_platforms(self) -> dict[Collider2D, Vec2]:
        return {c: c.transform.transform_point(Vec2()) for c in self.world._platforms}

    def teleport(self, position: Vec2) -> None:
        """Reset motion at a world position and check the surface under the character."""
        self._place(position)
        self._platform_positions = self._read_platforms()
        self._finish(Vec2(), Vec2(), [], self._probe(Vec2()))

    def launch(self, velocity: Vec2, *, position: Vec2 | None = None) -> None:
        """Detach from the current support and set an outward velocity, for example after a bounce."""
        if position is not None:
            self._place(position)
        self._platform_positions = self._read_platforms()
        self._finish(Vec2(), velocity, [], None)

    def move(self, velocity: Vec2, seconds: float) -> CharacterMotion2D:
        """Sweep support travel and requested travel, then resolve the final standing surface."""
        _check_seconds(seconds)
        if seconds == 0:
            return self.motion
        if not self.world.contains(self.collider):
            raise ValueError("Moving collider does not belong to this world")
        start = self.position
        contacts: list[Hit2D] = []
        current = self._read_platforms()
        moving = {}
        for platform, position in current.items():
            previous = self._platform_positions.get(platform, self.world._platforms[platform])
            if previous != position:
                moving[platform] = position - previous
        self._platform_positions = current
        support = self.support
        if support is not None and start == self._last_position:
            carry = support.transform.transform_point(Vec2()) - self._support_position
            if carry != Vec2():
                self.world._slide(self.collider, carry, contacts=contacts, exclude=support)
            moving.pop(support, None)
        first = len(contacts)
        self.world._slide(self.collider, velocity * seconds, contacts=contacts, moving=moving)
        for hit in contacts[first:]:
            component = velocity.x * hit.normal.x + velocity.y * hit.normal.y
            # A catching surface can also cancel a slower outward velocity at impact.
            if component < 0 or hit.collider in moving:
                velocity = velocity - hit.normal * component
        return self._finish(self.position - start, velocity, contacts, self._probe(velocity))

    def _separate_horizontally(self, distance: float) -> float:
        """Resolve a horizontal pushbox displacement against terrain without advancing time."""
        if not distance:
            return 0.
        start = self.position
        contacts = list(self.motion.contacts)
        self.world._slide(self.collider, Vec2(distance, 0.), contacts=contacts)
        delta = self.position - start
        vx, vy = self.velocity.x, self.velocity.y
        velocity = Vec2(0. if vx * distance < 0. else vx, vy)
        self._finish(self.motion.travel + delta, velocity, contacts, self._probe(velocity))
        return delta.x


@dataclass(frozen=True, slots=True)
class TopDownSettings2D:
    """Planar speed in pixels per second, acceleration and braking in pixels per second squared."""

    speed: float = 140.
    acceleration: float = 850.
    braking: float = 1050.

    def __post_init__(self) -> None:
        for name in ("speed", "acceleration", "braking"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive and finite")


class TopDownController2D(CharacterController2D):
    """Sweep a character across the map using a digital or analog two-axis input."""

    def __init__(self, world: CollisionWorld2D, collider: Collider2D, *,
                 settings: TopDownSettings2D = TopDownSettings2D()) -> None:
        super().__init__(world, collider)
        self.settings = settings

    def _probe(self, velocity: Vec2) -> Hit2D | None:
        # Every direction lies in the ground plane.
        return None

    def step(self, seconds: float, direction: Vec2 = Vec2()) -> CharacterMotion2D:
        _check_seconds(seconds)
        magnitude = hypot(direction.x, direction.y)
        if not isfinite(magnitude):
            raise ValueError("direction must be finite")
        target = direction * (self.settings.speed / max(1., magnitude))
        change = target - self.velocity
        distance = hypot(change.x, change.y)
        rate = self.settings.acceleration if magnitude else self.settings.braking
        velocity = target if distance <= rate * seconds else self.velocity + change * (rate * seconds / distance)
        return self.move(velocity, seconds)


@dataclass(frozen=True, slots=True)
class PlatformerSettings2D:
    """Speeds use px/s, acceleration and gravity use px/s², timing windows use seconds."""

    speed: float = 194.
    jump: float = 366.
    gravity: float = 900.
    acceleration: float = 1180.
    air_acceleration: float = 740.
    braking: float = 1600.
    release_speed: float = 145.
    max_fall_speed: float = 500.
    jump_buffer: float = .13
    coyote_time: float = .095

    def __post_init__(self) -> None:
        for name in ("speed", "jump", "gravity", "acceleration", "air_acceleration", "braking",
                     "max_fall_speed", "release_speed", "jump_buffer", "coyote_time"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
                raise ValueError(f"{name} must be finite")
            if name in ("release_speed", "jump_buffer", "coyote_time"):
                if value < 0:
                    raise ValueError(f"{name} must be nonnegative")
            elif value <= 0:
                raise ValueError(f"{name} must be positive")


class PlatformerController2D(CharacterController2D):
    """Fixed-tick acceleration, variable jump height, early jump input and ledge grace."""

    def __init__(self, world: CollisionWorld2D, collider: Collider2D, *,
                 settings: PlatformerSettings2D = PlatformerSettings2D()) -> None:
        super().__init__(world, collider)
        self.settings = settings
        self._clear_jump()

    def _clear_jump(self) -> None:
        self.jumped = False
        self._buffer = 0.
        self._coyote = 0.
        self._can_shorten = False

    def teleport(self, position: Vec2) -> None:
        super().teleport(position)
        self._clear_jump()

    def launch(self, velocity: Vec2, *, position: Vec2 | None = None) -> None:
        super().launch(velocity, position=position)
        self._clear_jump()

    def step(self, seconds: float, *, horizontal: float = 0., jump_pressed: bool = False,
             jump_held: bool = False) -> CharacterMotion2D:
        """Advance once using a horizontal axis, a jump press edge, and a held jump state."""
        _check_seconds(seconds)
        self.jumped = False
        if not isfinite(horizontal):
            raise ValueError("horizontal must be finite")
        if seconds == 0:
            return self.motion
        settings = self.settings
        grounded = self.grounded
        self._buffer = settings.jump_buffer if jump_pressed else max(0., self._buffer - seconds)
        self._coyote = settings.coyote_time if grounded else max(0., self._coyote - seconds)
        target = max(-1., min(1., horizontal)) * settings.speed
        acceleration = settings.air_acceleration
        if grounded:
            acceleration = settings.acceleration if horizontal else settings.braking
        change = acceleration * seconds
        vx = self.velocity.x + max(-change, min(change, target - self.velocity.x))
        vy = self.velocity.y
        if (jump_pressed or self._buffer > 0) and (grounded or self._coyote > 0):
            self.jumped = True
            vy = -settings.jump
            self._buffer = self._coyote = 0.
            self._can_shorten = True
        if self._can_shorten and not jump_held and not jump_pressed:
            vy = max(vy, -settings.release_speed)
            self._can_shorten = False
        vy = min(settings.max_fall_speed, vy + settings.gravity * seconds)
        return self.move(Vec2(vx, vy), seconds)


class PlatformMotion2D:
    """Translate a shared platform transform back and forth between two local positions."""

    def __init__(self, transform: Transform2D, *, travel: Vec2, speed: float) -> None:
        self._length = hypot(travel.x, travel.y)
        if self._length == 0 or not isfinite(self._length) or not isfinite(speed) or speed <= 0:
            raise ValueError("A platform needs nonzero travel and a positive finite speed")
        self._origin = transform.position
        self._transform = transform
        self._travel = travel
        self._speed = speed
        self._phase = 0.
        self.on_endpoint: Callable[[str], None] | None = None

    def reset(self) -> None:
        self._phase = 0.
        self._transform.position = self._origin

    def step(self, seconds: float) -> None:
        _check_seconds(seconds)
        period = self._length * 2
        previous = self._phase
        distance = previous + self._speed * seconds
        self._phase = distance % period
        fraction = min(self._phase, period - self._phase) / self._length
        self._transform.position = self._origin + self._travel * fraction
        if self.on_endpoint:
            for crossing in range(floor(previous / self._length) + 1, floor(distance / self._length) + 1):
                self.on_endpoint("end" if crossing % 2 else "start")
