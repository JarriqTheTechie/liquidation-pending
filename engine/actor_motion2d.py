"""Scene-local movement components for authored actors in any room starter."""
from dataclasses import asdict, dataclass, replace
from heapq import heappop, heappush
from math import hypot, isfinite

from .character2d import (MobilitySettings2D, PlatformerController2D, PlatformerSettings2D,
                          TopDownController2D, TopDownSettings2D)
from .collision2d import Box2D
from .world2d import Transform2D, Vec2


@dataclass(frozen=True, slots=True)
class ActorMotion2D:
    mode: str
    input: str = "player"
    speed: float = 140
    target: str = ""
    cell: float = 32

    def __post_init__(self):
        if self.mode not in ("top-down", "platformer") or self.input not in ("player", "follow", "idle"):
            raise ValueError("Choose a movement mode and controller input")
        for value in (self.speed, self.cell):
            if type(value) not in (float, int) or not isfinite(value) or value <= 0:
                raise ValueError("Movement speed and navigation cell size must be positive")
        if not isinstance(self.target, str) or self.input == "follow" and not self.target:
            raise ValueError("Choose a named actor to follow")

    def document(self):
        return asdict(self)


def grid_path(body, goal: Vec2, cell: float) -> list[Vec2]:
    """Four-connected A* using the actor's collision shape and mask."""
    start = body.position
    offset = body.collider.transform.transform_point(Vec2()) - start
    end = (round((goal.x-start.x)/cell), round((goal.y-start.y)/cell))
    def point(key):
        return Vec2(start.x + key[0]*cell, start.y + key[1]*cell)
    def distance(key):
        return abs(key[0]-end[0]) + abs(key[1]-end[1])
    origin = (0, 0)
    queue = [(distance(origin), 0, origin)]
    costs = {origin: 0}
    parents = {}
    while queue and len(costs) < 2048:
        _, cost, key = heappop(queue)
        if costs[key] != cost:
            continue
        if key == end:
            route = [goal]
            while key != origin:
                route.append(point(key))
                key = parents[key]
            return list(reversed(route))
        for dx, dy in ((1,0), (0,1), (-1,0), (0,-1)):
            child = key[0]+dx, key[1]+dy
            if costs.get(child, float("inf")) <= cost+1:
                continue
            dest = point(child) + offset
            nav=body.scene.navigation2d
            if nav and nav.regions and nav.region(point(child)) is None:
                continue
            if not (body.world.can_place(body.collider, dest) and
                    body.world.can_place(body.collider, dest - Vec2(dx*cell/2,dy*cell/2))):
                continue
            parents[child], costs[child] = key, cost+1
            heappush(queue, (cost+1+distance(child), cost+1, child))
    return []


class _ActorDriver:
    def configure(self, scene, actor, spec):
        self.scene, self.actor, self.spec = scene, actor, spec
        self.route, self.replan = [], 0.
        self.passage=None
        self.traversal=""

    def direction(self, seconds, fallback):
        if self.spec.input == "player":
            controls = self.scene.motion_controls
            if controls is None:
                return fallback
            x = int(controls.action_held("move.right")) - int(controls.action_held("move.left"))
            y = int(controls.action_held("move.down")) - int(controls.action_held("move.up"))
            return Vec2(x or controls.left_stick.x, y or -controls.left_stick.y)
        if self.spec.input == "idle":
            return Vec2()
        try:
            target = self.scene.get(self.scene.entity(self.spec.target))
        except KeyError:
            return Vec2()
        pose = target if isinstance(target, Transform2D) else getattr(target, "transform", None)
        if not isinstance(pose, Transform2D):
            return Vec2()
        goal = pose.transform_point(Vec2())
        nav=self.scene.navigation2d
        self.traversal=""
        if nav and nav.regions:
            if self.passage and hypot(self.passage.end.x-self.position.x,self.passage.end.y-self.position.y)<max(5,self.spec.speed*seconds):
                self.passage=None
            if not self.passage:
                passage=nav.passage(self.position,goal)
                if passage and hypot(passage.start.x-self.position.x,passage.start.y-self.position.y)<max(5,self.spec.speed*seconds):
                    self.passage=passage
                elif passage:goal=passage.start
                elif nav.region(self.position)!=nav.region(goal) or nav.region(goal) is None:return Vec2()
            if self.passage:
                goal=self.passage.end
                self.traversal=self.passage.kind
        delta = goal - self.position
        outside=nav and nav.regions and not self.passage and any(nav.region(self.position+delta*(i/8)) is None for i in range(1,9))
        if self.spec.mode == "top-down" and (outside or self.world.sweep(self.collider, delta) is not None):
            self.replan -= seconds
            if self.replan <= 0:
                self.route = grid_path(self, goal, self.spec.cell)
                self.replan = .4
            while self.route and hypot(self.route[0].x-self.position.x,self.route[0].y-self.position.y) < max(2,seconds*self.spec.speed):
                self.route.pop(0)
            delta = self.route[0]-self.position if self.route else Vec2()
        else:
            self.replan = 0.
        length = hypot(delta.x,delta.y)
        return delta.scaled(1/max(length,self.spec.speed*seconds,1))


class _TopDownActor(_ActorDriver, TopDownController2D):
    jumped = False

    def step(self, seconds, direction=Vec2(), *, horizontal=0., sprint=False, dodge_pressed=False, **_):
        intent = self.direction(seconds, direction if direction != Vec2() else Vec2(horizontal,0))
        return super().step(seconds, intent, sprint=sprint, dodge_pressed=dodge_pressed)


class _PlatformActor(_ActorDriver, PlatformerController2D):
    def step(self, seconds, direction=Vec2(), *, horizontal=0., jump_pressed=False, jump_held=False,
             sprint=False, dodge_pressed=False):
        intent = self.direction(seconds, direction if direction != Vec2() else Vec2(horizontal,0))
        controls = self.scene.motion_controls
        if controls is not None and self.spec.input == "player":
            jump_pressed, jump_held = controls.action_pressed("jump"), controls.action_held("jump")
        elif self.spec.input != "player":
            jump_pressed = jump_held = self.spec.input == "follow" and (self.traversal=="jump" or intent.y < -.25)
        if self.traversal=="ladder":
            self.jumped=False
            return self.move(intent*self.spec.speed,seconds)
        if self.traversal=="drop":self.world.dropping.add(self.collider)
        try:
            return super().step(seconds, horizontal=intent.x, jump_pressed=jump_pressed, jump_held=jump_held,
                                sprint=sprint, dodge_pressed=dodge_pressed)
        finally:
            self.world.dropping.discard(self.collider)


def character_motion(scene, entity, default, collider, *, settings, mobility=MobilitySettings2D()):
    spec = scene.actor_motion.get(entity)
    if spec is None:
        return default(scene.collision2d, collider, settings=settings, mobility=mobility)
    if spec.mode == "top-down":
        family, base = _TopDownActor, settings if isinstance(settings, TopDownSettings2D) else TopDownSettings2D()
    else:
        family, base = _PlatformActor, settings if isinstance(settings, PlatformerSettings2D) else PlatformerSettings2D()
    body = family(scene.collision2d, collider, settings=replace(base,speed=spec.speed), mobility=mobility)
    body.configure(scene,entity,spec)
    scene.motion_bodies[entity] = body
    return body


def step_actors(scene, seconds, controls):
    scene.motion_controls = controls
    for entity in scene.actor_motion:
        if entity not in scene.motion_bodies:
            collider = scene.character_collider(entity, Box2D(16,16), layer=1, mask=2)
            character_motion(scene, entity, TopDownController2D, collider, settings=TopDownSettings2D())
            scene.independent_actors.add(entity)
        if entity in scene.independent_actors:
            scene.motion_bodies[entity].step(seconds)
