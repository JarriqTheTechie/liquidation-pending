"""Fixed-tick kinematic movement for an upright, world-aligned character box."""

from math import hypot, isfinite, sqrt

from .collision import Bounds, BoxCollider, CollisionWorld, Hit, MotionResult, TriggerVolume, Solid, _walkable_normal_y
from .geometry import Matrix, Position, _inverse_affine, _transform_point, compose


# Clearance in world meters. Only a previously supported character uses the longer ground snap.
_CLEARANCE = 1e-7
_TOUCH = 4 * _CLEARANCE


class CharacterController:
    """Positions are box centers. Planar velocity and jump speed are in meters per second."""

    def __init__(self, world: CollisionWorld, *, position: Position,
                 bounds: Bounds = Bounds(width=0.6, height=1.8, depth=0.6),
                 gravity: float = 9.81, jump_speed: float = 5.0, max_slope_degrees: float = 45,
                 ground_snap_distance: float = 0.12, max_step_height: float = 0., layers: int = -1, trigger_layers: int = -1) -> None:
        if not isfinite(gravity) or gravity <= 0:
            raise ValueError("gravity must be a positive finite downward acceleration")
        if not isfinite(jump_speed) or jump_speed < 0:
            raise ValueError("jump_speed must be finite and nonnegative")
        if not isfinite(ground_snap_distance) or ground_snap_distance < 0:
            raise ValueError("ground_snap_distance must be finite and nonnegative")
        if not isfinite(max_step_height) or max_step_height < 0:
            raise ValueError("max_step_height must be finite and nonnegative")
        self._step_height = max_step_height
        self._trigger_layers = trigger_layers
        self._inside: set[TriggerVolume] = set()
        self._path = [position]
        self._world = world
        self._bounds = bounds
        self._layers = layers
        self._gravity = gravity
        self._jump_speed = jump_speed
        self._slope = max_slope_degrees
        self._min_floor_y = _walkable_normal_y(max_slope_degrees)
        self._snap = ground_snap_distance
        self._relative_planar_speed = 0.0
        self._floor: Hit | None = None
        self._platform_pose: Matrix | None = None
        self._vertical_velocity = 0.0
        bounds._at(position)
        self._position = position
        floor = self._probe(_TOUCH)
        if floor is not None:
            self._land(floor)

    @property
    def position(self) -> Position:
        return self._position

    @property
    def max_step_height(self) -> float:
        """Largest vertical riser the grounded controller may climb in meters."""
        return self._step_height

    @property
    def feet_position(self) -> Position:
        """World-space center of the bottom face of the character box."""
        return self._position - Position(y=self._bounds.height / 2)

    @property
    def path(self) -> tuple[Position, ...]:
        """Ordered world-space centers traveled during the most recent step."""
        return tuple(self._path)

    def _place(self, position: Position) -> None:
        self._position = position
        if self._path[-1] != position:
            self._path.append(position)

    def _follow(self, motion: MotionResult) -> None:
        for point in motion.path[1:]:
            self._place(point)

    @property
    def grounded(self) -> bool:
        return self._floor is not None

    @property
    def ground_surface(self) -> str | None:
        """Surface of the supporting collider at the last resolved contact."""
        return self._floor.surface if self._floor is not None else None

    @property
    def relative_planar_speed(self) -> float:
        """Resolved XZ speed in m/s, excluding displacement carried by the support."""
        return self._relative_planar_speed

    @property
    def ground_normal(self) -> Position | None:
        return self._floor.normal if self._floor else None

    @property
    def support(self) -> Solid | None:
        return self._floor.collider if self._floor else None

    @property
    def vertical_velocity(self) -> float:
        return self._vertical_velocity

    def _probe(self, distance: float) -> Hit | None:
        hit = self._world.sweep(self._bounds, at=self.position, displacement=Position(y=-distance), layers=self._layers)
        if hit is not None and hit.normal == Position():
            # Roundoff on a touching ramp can put the starting box a few ulps inside it.
            raised = self.position + Position(y=_TOUCH)
            hit = self._world.sweep(self._bounds, at=raised, displacement=Position(y=-distance-_TOUCH),
                                    layers=self._layers)
        return hit if hit is not None and self._walkable(hit) else None

    def _walkable(self, hit: Hit) -> bool:
        return hit.normal.y > 0 and hit.normal.y >= self._min_floor_y - 1e-12

    def _land(self, floor: Hit) -> None:
        self._place(floor.position + Position(y=_CLEARANCE))
        self._vertical_velocity = 0
        self._floor = floor
        self._platform_pose = floor.collider.transform.matrix() if isinstance(floor.collider, BoxCollider) else None

    def _radius(self, normal: Position) -> float:
        box = self._bounds
        return (abs(normal.x)*box.width + abs(normal.y)*box.height + abs(normal.z)*box.depth) / 2

    def _carry(self) -> Position:
        """Carry through clear space and return the pose the supporting plane transported us to."""
        floor, old = self._floor, self._platform_pose
        if floor is None or old is None or not isinstance(floor.collider, BoxCollider):
            return self.position
        current = floor.collider.transform.matrix()
        if current == old or not self._world.contains(floor.collider, layers=self._layers):
            return self.position
        change = compose(current, _inverse_affine(old))
        # Transport a point on the supporting plane. The passenger stays upright as the plane tilts.
        normal = floor.normal
        anchor = self.position - normal.scaled(self._radius(normal))
        inverse = _inverse_affine(change)
        def component(k: int) -> float:
            return normal.x * inverse[k] + normal.y * inverse[k+1] + normal.z * inverse[k+2]
        moved_normal = Position(x=component(0), y=component(4), z=component(8))
        moved_normal = moved_normal.scaled(1 / moved_normal.length())
        target = _transform_point(change, anchor) + moved_normal.scaled(self._radius(moved_normal))
        self._follow(self._world.move_and_slide(self._bounds, at=self.position, displacement=target-self.position,
                                                layers=self._layers, exclude=floor.collider))
        return target

    def step(self, seconds: float, *, planar_velocity: Position = Position(), jump: bool = False) -> Position:
        """Advance one simulation tick. Supply jump on a press and update moving platforms first."""
        if not isfinite(seconds) or seconds < 0:
            raise ValueError("seconds must be finite and nonnegative")
        if planar_velocity.y != 0 or not (isfinite(planar_velocity.x) and isfinite(planar_velocity.z)):
            raise ValueError("planar_velocity must be a finite velocity in the XZ plane")
        self._path = [self.position]
        if seconds > 0:
            carried = self._carry()
            self._advance(seconds, planar_velocity, jump)
            delta = self.position - carried
            self._relative_planar_speed = hypot(delta.x, delta.z) / seconds
            self._world._visit_triggers(self, self._bounds, self._path, self._trigger_layers, self._inside)
        return self.position

    def _try_step(self, displacement: Position) -> bool:
        # Test the complete up/across/down path before publishing movement or trigger events.
        lift = Position(y=self.max_step_height + _TOUCH)
        sweep = self._world.sweep
        ceiling = sweep(self._bounds, at=self.position, displacement=lift, layers=self._layers)
        if ceiling is not None:
            lift = Position(y=max(0., ceiling.distance - _CLEARANCE))
        raised = self.position + lift
        if sweep(self._bounds, at=raised, displacement=displacement, layers=self._layers):
            return False
        across = raised + displacement
        floor = sweep(self._bounds, at=across, displacement=Position(y=-lift.y-_TOUCH), layers=self._layers)
        if floor is None or not self._walkable(floor):
            return False
        rise = floor.position.y - self.position.y
        if not _CLEARANCE < rise <= self.max_step_height + _CLEARANCE:
            return False
        self._place(raised)
        self._place(across)
        self._land(floor)
        return True

    def _advance(self, seconds: float, planar_velocity: Position, jump: bool) -> None:
        floor = self._probe(_TOUCH) if self.vertical_velocity <= 0 else None
        self._floor = None
        self._platform_pose = None
        if floor is not None:
            self._place(floor.position + Position(y=_CLEARANCE))
            self._vertical_velocity = self._jump_speed if jump else 0.0

        displacement = planar_velocity.scaled(seconds)
        if displacement != Position():
            motion = self._world.move_and_slide(self._bounds, at=self.position, displacement=displacement,
                                                layers=self._layers, max_slope_degrees=self._slope)
            if (floor is not None and not jump and self.max_step_height and
                    any(abs(hit.normal.y) < 1e-9 for hit in motion.contacts) and self._try_step(displacement)):
                return
            self._follow(motion)
        if floor is not None and self.vertical_velocity == 0:
            # A fast downhill step can span more than the snap distance on the same ramp.
            drop = floor.normal.dot(displacement) / floor.normal.y
            snap = max(_TOUCH, self._snap, self.max_step_height)
            landing = self._probe(max(snap, drop + _TOUCH))
            if landing and (landing.collider is floor.collider or landing.distance <= snap):
                self._land(landing)
                return
        self._air_step(seconds)

    def _air_step(self, seconds: float) -> None:
        speed = self.vertical_velocity
        if speed > 0:
            # Split at the apex so a low ceiling is swept even if the tick spans the whole jump.
            rise_time = min(seconds, speed / self._gravity)
            rise = (speed - 0.5 * self._gravity * rise_time) * rise_time
            ceiling = self._world.sweep(self._bounds, at=self.position, displacement=Position(y=rise), layers=self._layers)
            if ceiling is not None:
                travel = max(0.0, ceiling.distance - _CLEARANCE)
                self._place(self.position + Position(y=travel))
                rise_time = 2 * travel / (speed + sqrt(max(0, speed*speed - 2*self._gravity*travel)))
                self._vertical_velocity = 0
            else:
                self._place(self.position + Position(y=rise))
                self._vertical_velocity = max(0.0, speed - self._gravity*rise_time)
            seconds -= rise_time
            if seconds <= 0:
                return

        fall = Position(y=(self.vertical_velocity - 0.5*self._gravity*seconds)*seconds)
        self._vertical_velocity -= self._gravity*seconds
        # Measure landing against the same clearance used for standing and takeoff.
        reach = Position(y=fall.y - _TOUCH)
        hit = self._world.sweep(self._bounds, at=self.position, displacement=reach, layers=self._layers)
        if hit is None:
            self._place(self.position + fall)
        elif self._walkable(hit):
            self._land(hit)
        else:
            self._follow(self._world.move_and_slide(self._bounds, at=self.position, displacement=fall,
                                                    layers=self._layers))
            floor = self._probe(_TOUCH)
            if floor is not None:
                self._land(floor)
