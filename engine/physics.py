"""Fixed-tick translational rigid bodies with continuous box contacts and Coulomb friction."""

from dataclasses import dataclass
from math import isfinite, sqrt

from .collision import Bounds, BoxCollider, ColliderRegistration, CollisionWorld, _Contact, _half, _slide, _vector
from .geometry import Position, Scale, Shear, Transform


class RigidBody:
    """An upright, world-aligned box with locked rotation. Impulses act at its center of mass."""

    def __init__(self, collider: BoxCollider, registration: ColliderRegistration, *,
                 mass: float, friction: float, restitution: float) -> None:
        self.collider = collider
        self.registration = registration
        self._mass, self._friction, self._restitution = mass, friction, restitution
        self.velocity = Position()

    @property
    def mass(self) -> float:
        return self._mass

    @property
    def friction(self) -> float:
        return self._friction

    @property
    def restitution(self) -> float:
        return self._restitution

    @property
    def transform(self) -> Transform:
        """Shared render and collision pose. Physics owns its translation."""
        return self.collider.transform

    def apply_impulse(self, impulse: Position) -> None:
        """Apply an instantaneous world-space impulse measured in kg m/s."""
        if not isfinite(impulse.length()):
            raise ValueError("impulse must be finite")
        self.velocity = self.velocity + impulse.scaled(1 / self.mass)


@dataclass(frozen=True, slots=True)
class _Impact:
    time: float
    first: RigidBody
    second: RigidBody | None
    normal: Position


class PhysicsWorld:
    """Advance bodies together in the same collision world as characters and ray queries.

    Attach to Scene(physics=...) for automatic stepping, or call step from a fixed update.
    Box pairs exchange momentum. Static boxes and mesh triangles have infinite mass.
    """

    def __init__(self, collision: CollisionWorld, *, gravity: Position = Position(y=-9.81),
                 layers: int = -1) -> None:
        if not isfinite(gravity.length()):
            raise ValueError("gravity must be finite")
        self.collision = collision
        self.gravity = gravity
        self.layers = layers
        self._bodies: list[RigidBody] = []

    def add_box(self, bounds: Bounds, *, position: Position, mass: float = 1., friction: float = .5,
                restitution: float = 0., surface: str | None = None, layer: int = 1) -> RigidBody:
        if not isfinite(mass) or mass <= 0:
            raise ValueError("mass must be positive and finite")
        if not isfinite(friction) or friction < 0 or not 0 <= restitution <= 1:
            raise ValueError("expected nonnegative finite friction and restitution from 0 to 1")
        if not layer & self.layers:
            raise ValueError("body layer must be included in physics layers")
        if self.collision.would_collide(bounds, at=position, layers=self.layers):
            raise ValueError("a rigid body must start clear of other solids")
        shape = BoxCollider(bounds=bounds, transform=Transform(position=position), surface=surface)
        registration = self.collision.register(shape, layer=layer, dynamic=True)
        body = RigidBody(shape, registration, mass=mass, friction=friction, restitution=restitution)
        self._bodies.append(body)
        return body

    def remove(self, body: RigidBody) -> None:
        self._bodies.remove(body)
        if body.registration in self.collision:
            self.collision.remove(body.registration)

    def _earliest(self, remaining: float, members: frozenset[ColliderRegistration]) -> _Impact | None:
        earliest = None
        limit = remaining
        for index, body in enumerate(self._bodies):
            speed = body.velocity.length()
            if speed > 1e-10:
                hit = self.collision.sweep(body.collider.bounds, at=body.transform.position,
                                           displacement=body.velocity.scaled(limit), layers=self.layers,
                                           exclude_registrations=members)
                if hit is not None and body.velocity.dot(hit.normal) < -1e-10:
                    limit = hit.distance / speed
                    earliest = _Impact(limit, body, None, hit.normal)
            for other in self._bodies[index+1:]:
                relative = body.velocity - other.velocity
                speed = relative.length()
                if speed <= 1e-10:
                    continue
                contact = _Contact()
                if self.collision._queries.cast_box(_vector(body.transform.position), _half(body.collider.bounds),
                                                    _vector(relative.scaled(1 / speed)), speed * limit,
                                                    other.collider._shape(), contact):
                    n = contact.normal
                    normal = Position(x=n.x, y=n.y, z=n.z)
                    if relative.dot(normal) < -1e-10:
                        limit = contact.distance / speed
                        earliest = _Impact(limit, body, other, normal)
        return earliest

    @staticmethod
    def _resolve(impact: _Impact, resting_speed: float, supports: dict[RigidBody, list[Position]]) -> None:
        a, b, normal = impact.first, impact.second, impact.normal
        relative = a.velocity if b is None else a.velocity - b.velocity
        inward = relative.dot(normal)
        # A body resting on a wall cannot accept an impulse through that wall.
        # Propagate this constraint through stacks instead of repeatedly exchanging
        # tiny impulses with the floor while other bodies wait for time to advance.
        def allowed(body: RigidBody, impulse: Position) -> Position:
            normals = supports.get(body)
            return _slide(impulse, normals) if normals else impulse

        opposite = normal.scaled(-1)
        mobility_a = allowed(a, normal).dot(normal) / a.mass
        mobility_b = 0. if b is None else allowed(b, opposite).dot(opposite) / b.mass
        inverse_mass = mobility_a + mobility_b
        if inverse_mass <= 0:
            return
        bounce = a.restitution if b is None else max(a.restitution, b.restitution)
        if -inward <= resting_speed:
            bounce = 0
        normal_impulse = -(1 + bounce) * inward / inverse_mass
        impulse = normal.scaled(normal_impulse)
        tangent = relative - normal.scaled(inward)
        slip = tangent.length()
        if slip > 0:
            friction = a.friction if b is None else sqrt(a.friction * b.friction)
            impulse = impulse - tangent.scaled(min(1 / (1/a.mass + (0 if b is None else 1/b.mass)), friction * normal_impulse / slip))
        a.apply_impulse(allowed(a, impulse))
        if b is not None:
            b.apply_impulse(allowed(b, impulse.scaled(-1)))
        if not bounce:
            if mobility_b == 0:
                supports.setdefault(a, []).append(normal)
            if b is not None and mobility_a == 0:
                supports.setdefault(b, []).append(opposite)

    def step(self, seconds: float) -> None:
        """Apply gravity, sweep to each time of impact and integrate the remaining tick."""
        if not isfinite(seconds) or seconds < 0:
            raise ValueError("seconds must be finite and nonnegative")
        if not seconds:
            return
        self._bodies[:] = [b for b in self._bodies if b.registration in self.collision]
        members = frozenset(body.registration for body in self._bodies)
        for body in self._bodies:
            pose = body.transform
            if (pose.parent is not None or pose.scale != Scale() or pose.shear != Shear()
                    or any(angle % 360 for angle in (pose.pitch_degrees, pose.rotation_y_degrees, pose.roll_degrees))):
                raise ValueError("dynamic boxes require an unparented world-aligned transform at unit scale")
            if not isfinite(body.velocity.length()):
                raise ValueError("body velocity must be finite")
        acceleration = self.gravity.scaled(seconds)
        for body in self._bodies:
            body.velocity = body.velocity + acceleration
        remaining = seconds
        supports: dict[RigidBody, list[Position]] = {}
        # Bound work on mutually constrained stacks. Leave unresolved time unadvanced.
        for _ in range(16 + 16 * len(self._bodies)):
            impact = self._earliest(remaining, members)
            travel = remaining if impact is None else min(remaining, impact.time)
            if travel:
                # Stay on the clear side of the contact plane despite rounding at impact.
                fraction = 1. if impact is None else 1. - 1e-10
                for body in self._bodies:
                    body.transform.position += body.velocity.scaled(travel * fraction)
            if impact is None:
                break
            if travel > 1e-9:
                supports.clear()
            self._resolve(impact, acceleration.length() * 1.01, supports)
            remaining -= travel
            if remaining <= 0:
                break
