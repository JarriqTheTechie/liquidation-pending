"""World-space box and circle queries and swept kinematic motion, measured in pixels."""

from __future__ import annotations

from dataclasses import dataclass
from math import copysign, hypot, inf, isclose, isfinite, isnan, sqrt
from typing import TYPE_CHECKING, NamedTuple

from .world2d import Transform2D, Vec2
from .dynamics2d import DynamicBody2D
from .polygon2d import Capsule2D, ConvexPolygon2D, Polygon2D, RoundedOutline, cast_outlines

if TYPE_CHECKING:
    from .scene import Entity


@dataclass(frozen=True, slots=True)
class Box2D:
    """A centered rectangle with full local dimensions."""

    width: float
    height: float

    def __post_init__(self) -> None:
        if not all(isfinite(n) and n > 0 for n in (self.width, self.height)):
            raise ValueError("Box2D dimensions must be positive and finite")


@dataclass(frozen=True, slots=True)
class Circle2D:
    radius: float

    def __post_init__(self) -> None:
        if not (isfinite(self.radius) and self.radius > 0):
            raise ValueError("Circle2D radius must be positive and finite")


type Shape2D = Box2D | Circle2D | Capsule2D | ConvexPolygon2D | Polygon2D


def shape_half_extents(shape: Shape2D) -> Vec2:
    if isinstance(shape,Box2D):
        return Vec2(shape.width/2,shape.height/2)
    if isinstance(shape,Circle2D):
        return Vec2(shape.radius,shape.radius)
    if isinstance(shape,Capsule2D):
        return Vec2(shape.radius,shape.height/2)
    return Vec2(max(abs(p.x) for p in shape.points),max(abs(p.y) for p in shape.points))


@dataclass(frozen=True, slots=True, eq=False)
class Collider2D:
    entity: Entity
    transform: Transform2D
    shape: Shape2D
    sensor: bool = False
    layer: int = 1
    mask: int = -1
    one_way: bool = False
    character_root: Transform2D | None = None

    def __post_init__(self) -> None:
        if type(self.layer) is not int or self.layer < 0 or type(self.mask) is not int:
            raise ValueError("Expected a nonnegative layer bitset and an integer collision mask")
        if self.one_way and (self.sensor or not isinstance(self.shape, Box2D)):
            raise ValueError("A one-way platform requires a solid box")
        if self.character_root is not None:
            if self.sensor or self.one_way:
                raise ValueError("A character body must be solid in every direction")
            pose = self.transform
            while pose is not self.character_root:
                if pose.parent is None:
                    raise ValueError("A character shape must use its actor transform or a child transform")
                pose = pose.parent


@dataclass(frozen=True, slots=True)
class Hit2D:
    collider: Collider2D
    distance: float
    normal: Vec2

    @property
    def entity(self) -> Entity:
        return self.collider.entity


@dataclass(frozen=True, slots=True)
class SensorEvent2D:
    sensor: Collider2D
    other: Collider2D
    entered: bool


class _Disk(NamedTuple):
    center: Vec2
    radius: float


class _Box(NamedTuple):
    center: Vec2
    x: Vec2
    y: Vec2
    half_x: float
    half_y: float

    def radius_on(self, axis: Vec2) -> float:
        return abs(_dot(self.x, axis)) * self.half_x + abs(_dot(self.y, axis)) * self.half_y


type _Shape = _Box | _Disk | RoundedOutline
type _Contact = tuple[float, Vec2]
_EPS = 1e-9


def _dot(a: Vec2, b: Vec2) -> float:
    return a.x * b.x + a.y * b.y


def _length(v: Vec2) -> float:
    return hypot(v.x, v.y)


def _world_shape(collider: Collider2D) -> _Shape:
    a, b, c, d, tx, ty = collider.transform.world_matrix()
    center = Vec2(tx, ty)
    x, y = Vec2(a, b), Vec2(c, d)
    sx, sy = _length(x), _length(y)
    if sx == 0 or sy == 0:
        raise ValueError("A 2D collider requires a nonsingular transform")
    ux, uy = x * (1 / sx), y * (1 / sy)
    shape = collider.shape
    if isinstance(shape,(ConvexPolygon2D,Polygon2D)):
        pieces=shape.pieces if isinstance(shape,Polygon2D) else (shape.points,)
        return RoundedOutline(center,tuple(tuple(x*p.x+y*p.y for p in piece) for piece in pieces))
    if abs(_dot(ux, uy)) > 1e-8:
        raise ValueError("Sheared 2D colliders are unsupported")
    if isinstance(shape,Capsule2D):
        if not isclose(sx,sy,rel_tol=1e-8):
            raise ValueError("A capsule collider requires uniform world scale")
        tip=y*(shape.height/2-shape.radius)
        return RoundedOutline(center,((tip*-1,tip),),shape.radius*sx)
    if isinstance(shape, Circle2D):
        if not isclose(sx, sy, rel_tol=1e-8):
            raise ValueError("A circle collider requires uniform world scale")
        return _Disk(center, shape.radius * sx)
    return _Box(center, ux, uy, shape.width * sx / 2, shape.height * sy / 2)


def _initial(normal: Vec2, direction: Vec2, blocking: bool) -> _Contact | None:
    if blocking and _dot(direction, normal) >= -_EPS:
        return None
    return 0.0, normal


def collider_bounds(collider:Collider2D)->tuple[Vec2,Vec2]:
    shape=_world_shape(collider)
    if isinstance(shape,RoundedOutline):
        points=[shape.center+p for piece in shape.pieces for p in piece]
        return (Vec2(min(p.x for p in points)-shape.radius,min(p.y for p in points)-shape.radius),
                Vec2(max(p.x for p in points)+shape.radius,max(p.y for p in points)+shape.radius))
    half=(Vec2(shape.radius,shape.radius) if isinstance(shape,_Disk)
          else Vec2(shape.radius_on(Vec2(1,0)),shape.radius_on(Vec2(0,1))))
    return shape.center-half,shape.center+half


def _disks(moving: _Disk, target: _Disk, d: Vec2, limit: float, blocking: bool) -> _Contact | None:
    delta = moving.center - target.center
    radius = moving.radius + target.radius
    length = _length(delta)
    if length <= radius + _EPS:
        # At coincident centers every nonzero motion reduces penetration.
        if not length and blocking:
            return None
        normal = delta * (1 / length) if length else (d * -1 if _length(d) else Vec2(1, 0))
        return _initial(normal, d, blocking)
    toward = -_dot(delta, d)
    if toward <= 0:
        return None
    # Use perpendicular distance; subtracting squared world distances loses narrow hits.
    across = delta.x * d.y - delta.y * d.x
    discriminant = radius * radius - across * across
    if discriminant < 0:
        return None
    distance = toward - sqrt(discriminant)
    if distance < 0 or distance > limit:
        return None
    offset = delta + d * distance
    normal = offset * (1 / _length(offset))
    return (distance, normal) if not blocking or _dot(d, normal) < -_EPS else None


def _disk_box(disk: _Disk, box: _Box, d: Vec2, limit: float, blocking: bool) -> _Contact | None:
    """Cast the center against four offset faces joined by exact quarter-circle arcs."""
    offset = disk.center - box.center
    x, y = _dot(offset, box.x), _dot(offset, box.y)
    dx, dy = _dot(d, box.x), _dot(d, box.y)
    hx, hy = box.half_x, box.half_y
    closest_x, closest_y = max(-hx, min(hx, x)), max(-hy, min(hy, y))
    nx, ny = x - closest_x, y - closest_y
    gap = hypot(nx, ny)
    if gap <= disk.radius + _EPS:
        if gap > 0:
            normal = box.x * (nx / gap) + box.y * (ny / gap)
        elif hx - abs(x) <= hy - abs(y):
            normal = box.x * copysign(1, x or dx)
        else:
            normal = box.y * copysign(1, y or dy)
        return _initial(normal, d, blocking)

    closest: _Contact | None = None
    for origin, speed, extent, cross, cross_speed, span, axis in (
        (x, dx, hx, y, dy, hy, box.x), (y, dy, hy, x, dx, hx, box.y)
    ):
        if speed == 0:
            continue
        sign = -1 if speed > 0 else 1
        distance = (sign * (extent + disk.radius) - origin) / speed
        if 0 <= distance <= limit and abs(cross + cross_speed * distance) <= span + _EPS:
            closest = distance, axis * sign
            limit = distance
    if disk.radius:
        for sign_x in (-1, 1):
            for sign_y in (-1, 1):
                corner = box.center + box.x * (sign_x * hx) + box.y * (sign_y * hy)
                contact = _disks(disk, _Disk(corner, 0), d, limit, blocking)
                if contact is not None:
                    distance, normal = contact
                    if sign_x * _dot(normal, box.x) >= -_EPS and sign_y * _dot(normal, box.y) >= -_EPS:
                        closest, limit = contact, distance
    return closest


def _boxes(moving: _Box, target: _Box, d: Vec2, limit: float, blocking: bool) -> _Contact | None:
    """Intersect the time intervals on both rectangles' separating axes."""
    delta = moving.center - target.center
    enter, leave = -inf, limit
    impact_normal = nearest_normal = Vec2(1, 0)
    min_depth = inf
    separating_boundary = False
    for axis in (moving.x, moving.y, target.x, target.y):
        radius = moving.radius_on(axis) + target.radius_on(axis)
        offset, speed = _dot(delta, axis), _dot(d, axis)
        depth = radius - abs(offset)
        outward = axis * copysign(1, offset or speed)
        if depth < min_depth:
            min_depth, nearest_normal = depth, outward
        if abs(depth) <= _EPS and _dot(d, outward) >= -_EPS:
            separating_boundary = True
        if abs(speed) <= 1e-15:
            if depth < -_EPS or (blocking and depth <= _EPS):
                return None
            continue
        t0, t1 = (-radius - offset) / speed, (radius - offset) / speed
        first, last = min(t0, t1), max(t0, t1)
        if first > enter:
            enter, impact_normal = first, axis * (-1 if speed > 0 else 1)
        leave = min(leave, last)
    if min_depth >= -_EPS:
        return None if blocking and separating_boundary else _initial(nearest_normal, d, blocking)
    if 0 <= enter <= leave:
        return enter, impact_normal
    return None


def _cast(moving: _Shape, target: _Shape, d: Vec2, limit: float, blocking: bool = False) -> _Contact | None:
    if isinstance(moving,RoundedOutline) or isinstance(target,RoundedOutline):
        def outline(s: _Shape) -> RoundedOutline:
            if isinstance(s,RoundedOutline):return s
            if isinstance(s,_Disk):return RoundedOutline(s.center,((Vec2(),),),s.radius)
            x,y=s.x*s.half_x,s.y*s.half_y
            return RoundedOutline(s.center,((x+y,x-y,(x+y)*-1,y-x),))
        return cast_outlines(outline(moving),outline(target),d,limit,blocking)
    if isinstance(moving, _Disk):
        if isinstance(target, _Disk):
            return _disks(moving, target, d, limit, blocking)
        return _disk_box(moving, target, d, limit, blocking)
    if isinstance(target, _Disk):
        contact = _disk_box(target, moving, d * -1, limit, blocking)
        return (contact[0], contact[1] * -1) if contact is not None else None
    return _boxes(moving, target, d, limit, blocking)


def _top_contact(mover: _Shape, box: _Box, direction: Vec2, limit: float) -> _Contact | None:
    """Cross the finite local top face from above. Sides and underside are open."""
    downward = _dot(direction, box.y)
    if downward <= _EPS:
        return None
    offset = mover.center - box.center
    extent = (max(_dot(point,box.y) for piece in mover.pieces for point in piece)+mover.radius
              if isinstance(mover,RoundedOutline) else mover.radius if isinstance(mover, _Disk) else mover.radius_on(box.y))
    gap = -box.half_y - _dot(offset, box.y) - extent
    distance = max(0., gap / downward)
    if gap < -_EPS or distance > limit:
        return None
    across = _dot(offset, box.x) + distance * _dot(direction, box.x)
    span = 0.
    if isinstance(mover,RoundedOutline):
        support=[_dot(point,box.x) for piece in mover.pieces for point in piece if abs(_dot(point,box.y)+mover.radius-extent)<=_EPS]
        across+=(max(support)+min(support))*.5
        span=(max(support)-min(support))*.5
    if isinstance(mover, _Box):
        # The supporting feature is an edge for aligned boxes and a corner for rotated boxes.
        for axis, half in ((mover.x, mover.half_x), (mover.y, mover.half_y)):
            depth, width = _dot(axis, box.y), _dot(axis, box.x) * half
            if abs(depth) <= _EPS:
                span += abs(width)
            else:
                across += width * copysign(1, depth)
    if abs(across) > box.half_x + span + _EPS or (span > _EPS and abs(across) >= box.half_x + span):
        return None
    return distance, box.y * -1


class CollisionWorld2D:
    """Query live transforms. Equal-distance hits follow registration order."""

    def __init__(self) -> None:
        self._colliders: dict[Collider2D, None] = {}
        self._scopes: dict[Entity, str] = {}
        self._disabled: set[Collider2D] = set()
        self.dropping: set[Collider2D] = set()
        self._platforms: dict[Collider2D, Vec2] = {}
        self.bodies:dict[Collider2D,DynamicBody2D]={}
        self.debug_contacts:dict[Collider2D,list[tuple[Collider2D,Vec2]]] | None=None
        self._touching: dict[tuple[Collider2D, Collider2D], None] = {}
        self.events: tuple[SensorEvent2D, ...] = ()

    @property
    def colliders(self) -> tuple[Collider2D, ...]:
        return tuple(self._colliders)

    def contains(self, collider: Collider2D) -> bool:
        """Return whether this registration still belongs to the world."""
        return collider in self._colliders

    def set_scope(self, entity: Entity, scope: str | None) -> None:
        """Limit an entity's contacts to its own scope and shared geometry."""
        if scope is None:
            self._scopes.pop(entity, None)
        elif not isinstance(scope, str) or not scope:
            raise ValueError("Expected a nonempty collision scope")
        else:
            self._scopes[entity] = scope

    def _in_scope(self, entity: Entity, scope: str | None) -> bool:
        return scope is None or self._scopes.get(entity, scope) == scope

    def _interacts(self, a: Collider2D, b: Collider2D) -> bool:
        return (a.entity is not b.entity and bool(a.mask & b.layer) and bool(b.mask & a.layer)
                and self._in_scope(b.entity, self._scopes.get(a.entity)))

    def set_enabled(self, collider: Collider2D, enabled: bool) -> None:
        """Suspend collision queries for an object while retaining its registration and transform."""
        if collider not in self._colliders:
            raise ValueError("Collider does not belong to this world")
        if enabled:
            self._disabled.discard(collider)
        else:
            self._disabled.add(collider)

    def is_enabled(self, collider: Collider2D) -> bool:
        return collider in self._colliders and collider not in self._disabled

    def track_platform(self, collider: Collider2D) -> None:
        """Include this translating platform's swept path in character movement each tick."""
        if collider not in self._colliders or collider.sensor:
            raise ValueError("A moving platform needs a registered solid collider")
        self._platforms.setdefault(collider, collider.transform.transform_point(Vec2()))

    def add(self, entity: Entity, transform: Transform2D, shape: Shape2D, *, sensor: bool = False,
            layer: int = 1, mask: int = -1, one_way: bool = False, character_root: Transform2D | None = None) -> Collider2D:
        if character_root is not None and any(c.entity is entity and (c.character_root is not None or c in self.bodies) for c in self._colliders):
            raise ValueError("An actor can have only one character body")
        collider = Collider2D(entity, transform, shape, sensor, layer, mask, one_way, character_root)
        _world_shape(collider)
        self._colliders[collider] = None
        return collider

    def remove(self, entity: Entity | Collider2D) -> None:
        """Detach a registration or every collider owned by an entity."""
        if isinstance(entity, Collider2D):
            if entity not in self._colliders:
                return
            removed = {entity}
        else:
            removed = {c for c in self._colliders if c.entity is entity}
            self._scopes.pop(entity, None)
        for c in removed:
            del self._colliders[c]
            self._disabled.discard(c)
            self._platforms.pop(c, None)
            self.bodies.pop(c,None)
        self._touching = {pair: None for pair in self._touching if not removed.intersection(pair)}
        self.events = tuple(e for e in self.events if e.sensor not in removed and e.other not in removed)

    def point(self, position: Vec2, *, layers: int = -1) -> tuple[Collider2D, ...]:
        """Return every matching collider, including sensors, containing the point."""
        probe = _Disk(position, 0)
        return tuple(c for c in self._colliders if c not in self._disabled and c.layer & layers
                     and _cast(probe, _world_shape(c), Vec2(0, 0), 0) is not None)

    def overlap(self, collider: Collider2D) -> tuple[Collider2D, ...]:
        if collider in self._disabled:
            return ()
        geometry = _world_shape(collider)
        return tuple(c for c in self._colliders if c not in self._disabled and self._interacts(collider, c)
                     and _cast(geometry, _world_shape(c), Vec2(0, 0), 0) is not None)

    def can_place(self, collider: Collider2D, position: Vec2, *, scope: str | None = None) -> bool:
        """Check a destination without moving the body. Standing flush on a surface is allowed."""
        shape = _world_shape(collider)
        if isinstance(shape, _Box):
            shape = shape._replace(center=position, half_x=max(0., shape.half_x - 1.e-6),
                                   half_y=max(0., shape.half_y - 1.e-6))
        else:
            shape = shape._replace(center=position, radius=max(0., shape.radius - 1.e-6))
        return not any(target.entity is not collider.entity and not target.sensor and target not in self._disabled
                       and collider.mask & target.layer and target.mask & collider.layer
                       and self._in_scope(target.entity, scope)
                       and _cast(shape, _world_shape(target), Vec2(), 0.) is not None
                       for target in self._colliders)

    def raycast(self, origin: Vec2, direction: Vec2, *, max_distance: float = inf,
                layers: int = -1, include_sensors: bool = True, scope: str | None = None,
                exclude: Collider2D | None = None) -> Hit2D | None:
        length = _length(direction)
        if length == 0 or isnan(max_distance) or max_distance < 0:
            raise ValueError("A ray needs a nonzero direction and nonnegative maximum distance")
        d = direction * (1 / length)
        result = None
        for target in self._colliders:
            if (target is exclude or target in self._disabled or not target.layer & layers
                    or (target.sensor and not include_sensors) or not self._in_scope(target.entity, scope)):
                continue
            shape = _world_shape(target)
            probe = _Disk(origin, 0)
            contact = (_top_contact(probe, shape, d, max_distance) if target.one_way and isinstance(shape, _Box)
                       else _cast(probe, shape, d, max_distance))
            if contact is not None and (result is None or contact[0] < result.distance):
                result = Hit2D(target, *contact)
                max_distance = result.distance
        return result

    def sweep(self, collider: Collider2D, displacement: Vec2, *, include_sensors: bool = False,
              exclude: Collider2D | None = None) -> Hit2D | None:
        """Return the first blocking contact within the displacement, allowing departure from touch."""
        hit, _, _ = self._motion_hit(collider, displacement, exclude, include_sensors=include_sensors)
        return hit

    def _motion_hit(self, collider: Collider2D, displacement: Vec2, exclude: Collider2D | None, *,
                    include_sensors: bool = False, moving: dict[Collider2D, Vec2] | None = None,
                    time_left: float = 1.) -> tuple[Hit2D | None, float, Vec2]:
        distance = _length(displacement)
        if collider in self._disabled or (distance == 0 and not moving):
            return None, 1., Vec2()
        direction = displacement * (1 / distance) if distance else Vec2()
        geometry = _world_shape(collider)
        fraction = 1.
        surface_travel = Vec2()
        result = None
        for target in self._colliders:
            if target is exclude or target in self._disabled or not self._interacts(collider, target) or (target.sensor and not include_sensors):
                continue
            if target.one_way and collider in self.dropping:
                continue
            shape = _world_shape(target)
            span, axis = distance, direction
            travel = moving.get(target) if moving else None
            if travel is not None:
                # Cast in the translating surface's frame, starting both bodies at the same time.
                travel = travel * time_left
                shape = shape._replace(center=shape.center - travel)
                relative = displacement - travel
                span = _length(relative)
                if span:
                    axis = relative * (1 / span)
            if span == 0:
                continue
            limit = span * fraction
            contact = (_top_contact(geometry, shape, axis, limit) if target.one_way and isinstance(shape, _Box)
                       else _cast(geometry, shape, axis, limit, blocking=True))
            if contact is not None and (result is None or contact[0] < limit):
                fraction = contact[0] / span
                result = Hit2D(target, contact[0] if travel is None else distance * fraction, contact[1])
                surface_travel = travel if travel is not None else Vec2()
        return result, fraction, surface_travel

    def move_and_slide(self, collider: Collider2D, displacement: Vec2, *, max_slides: int = 4) -> Vec2:
        """Translate the collider transform in world pixels, returning the displacement achieved."""
        return self._slide(collider, displacement, max_slides=max_slides)

    def _slide(self, collider: Collider2D, displacement: Vec2, *, max_slides: int = 4,
               contacts: list[Hit2D] | None = None, exclude: Collider2D | None = None,
               moving: dict[Collider2D, Vec2] | None = None) -> Vec2:
        if collider not in self._colliders:
            raise ValueError("Moving collider does not belong to this world")
        if type(max_slides) is not int or max_slides < 1:
            raise ValueError("max_slides must be a positive integer")
        pose = collider.character_root or collider.transform
        start = pose.transform_point(Vec2(0, 0))
        remaining, total = displacement, Vec2(0, 0)
        time_left = 1.
        for _ in range(max_slides):
            if remaining == Vec2() and not moving:
                break
            hit, fraction, surface = self._motion_hit(collider, remaining, exclude, moving=moving, time_left=time_left)
            advance = remaining if hit is None else remaining * fraction
            total = total + advance
            end = start + total
            pose.position = pose.parent.inverse_transform_point(end) if pose.parent else end
            if hit is None:
                break
            if contacts is not None:
                contacts.append(hit)
            if self.debug_contacts is not None:
                self.debug_contacts.setdefault(collider,[]).append((hit.collider,hit.normal))
                self.debug_contacts.setdefault(hit.collider,[]).append((collider,hit.normal*-1))
            time_left *= 1. - fraction
            remaining = remaining - advance
            relative = remaining - surface * (1. - fraction)
            remaining = remaining - hit.normal * min(0.0, _dot(relative, hit.normal))
        return total

    def add_dynamic(self,collider:Collider2D,body:DynamicBody2D)->None:
        if collider not in self._colliders or collider.sensor or collider.one_way or collider.character_root is not None:
            raise ValueError("A dynamic body requires its own registered solid collider")
        if any(other.entity is collider.entity and (other in self.bodies or other.character_root is not None) for other in self._colliders):
            raise ValueError("An entity can have only one dynamic body")
        pose=collider.transform
        while pose is not body.transform:
            if pose.parent is None:
                raise ValueError("A dynamic body must use its owner's transform or a child shape")
            pose=pose.parent
        self.bodies[collider]=body

    def step_dynamics(self,seconds:float)->None:
        if not self.bodies:return
        if not isfinite(seconds) or seconds<0:raise ValueError("Physics timestep must be finite and nonnegative")
        active={c:b for c,b in self.bodies.items() if c not in self._disabled}
        for body in active.values():
            body.velocity=body.velocity+(body.gravity+body.force*(1/body.mass))*seconds
            body.force=Vec2()
        remaining=seconds
        # Sweep relative motion so fast or equally moving bodies share a consistent time of impact.
        for _ in range(max(8,4*len(active))):
            if remaining<=_EPS:return
            contact=None
            fraction=1.
            seen=set()
            for collider,body in active.items():
                seen.add(collider)
                shape=_world_shape(collider)
                for target in self._colliders:
                    if target in seen or target in self._disabled or target.sensor or not self._interacts(collider,target):continue
                    other=active.get(target)
                    relative=body.velocity-(other.velocity if other else Vec2())
                    distance=_length(relative)*remaining
                    if distance<=_EPS:continue
                    axis=relative*(remaining/distance)
                    obstacle=_world_shape(target)
                    hit=(_top_contact(shape,obstacle,axis,distance*fraction) if target.one_way and isinstance(obstacle,_Box)
                         else _cast(shape,obstacle,axis,distance*fraction,True))
                    if hit is not None and _dot(relative,hit[1])<-_EPS:
                        fraction=hit[0]/distance
                        contact=body,other,relative,hit[1],collider,target
            for body in active.values():
                if body.velocity!=Vec2():body.translate(body.velocity*(remaining*fraction))
            if contact is None:return
            body,other,relative,normal,collider,target=contact
            if self.debug_contacts is not None:
                self.debug_contacts.setdefault(collider,[]).append((target,normal))
                self.debug_contacts.setdefault(target,[]).append((collider,normal*-1))
            inverse_mass=1/body.mass+(1/other.mass if other else 0)
            speed=_dot(relative,normal)
            bounce=min(body.restitution,other.restitution) if other else body.restitution
            normal_impulse=-(1+bounce)*speed/inverse_mass
            tangent=Vec2(-normal.y,normal.x)
            friction=min(body.friction,other.friction) if other else body.friction
            amount=max(-friction*normal_impulse,min(friction*normal_impulse,-_dot(relative,tangent)/inverse_mass))
            impulse=normal*normal_impulse+tangent*amount
            body.apply_impulse(impulse)
            if other:other.apply_impulse(impulse*-1)
            remaining*=1-fraction

    def step_sensors(self) -> tuple[SensorEvent2D, ...]:
        """Publish enter/exit events for this tick, in registration order."""
        if not any(c.sensor for c in self._colliders):
            self.events = ()
            return self.events
        active = {c: _world_shape(c) for c in self._colliders if c not in self._disabled}
        touching = {(sensor, other): None for sensor, shape in active.items() if sensor.sensor
                    for other, target in active.items() if self._interacts(sensor, other)
                    and _cast(shape, target, Vec2(0, 0), 0) is not None}
        entered = (SensorEvent2D(*pair, True) for pair in touching if pair not in self._touching)
        exited = (SensorEvent2D(*pair, False) for pair in self._touching if pair not in touching)
        self.events = (*entered, *exited)
        self._touching = touching
        return self.events

    def reset_sensors(self) -> None:
        self._touching.clear()
        self.events = ()
