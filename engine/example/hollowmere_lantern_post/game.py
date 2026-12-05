"""Fixed-tick movement, rooftop collision, and progress through the bell tower run."""

from dataclasses import dataclass
from collections.abc import Callable
from typing import TYPE_CHECKING

import engine
from engine import Vec2


if TYPE_CHECKING or __package__:
    from .campaign import Campaign, Course, Placement
else:
    from campaign import Campaign, Course, Placement


_PLAYER, _ROOF, _SENSOR = 1, 2, 4
_HALF_HEIGHT = 16.


@dataclass(frozen=True, slots=True)
class Lift:
    placement: Placement
    collider: engine.Collider2D
    motion: engine.PlatformMotion2D


@dataclass(slots=True)
class Critter:
    """A clockwork rooftop walker. Its position is the center of its 20 by 16 body."""

    collider: engine.Collider2D
    origin: Vec2
    distance: float
    speed: float
    phase: float = 0.
    facing: int = 1
    defeated: bool = False

    @property
    def position(self) -> Vec2:
        return self.collider.transform.position

    def advance(self, seconds: float) -> None:
        if self.defeated:
            return
        period = 2 * self.distance
        self.phase = (self.phase + seconds * self.speed) % period
        self.facing = 1 if self.phase < self.distance else -1
        self.collider.transform.position = self.origin + Vec2(min(self.phase, period - self.phase), 0)


class Game:
    def __init__(self, scene: engine.Scene, course: Course, campaign: Campaign,
                 *, enabled: Callable[[Placement], bool] = lambda _: True) -> None:
        self.course, self.campaign = course, campaign
        self.enabled = enabled
        self.last_hazard = ""
        self.colliders: dict[engine.Collider2D, str] = {}
        self.pickup_objects = course.matching("chime")
        self.flag_objects = course.matching("checkpoint")
        self.chimes = tuple(obj.position for obj in course.matching("chime"))
        self.checkpoints = tuple(obj.position for obj in course.matching("checkpoint"))
        self.platforms = course.matching("solid", "oneway")
        self.hazards = course.matching("hazard")
        actor = scene.entity("courier")
        player = scene.get(actor)
        if not isinstance(player, (engine.Sprite, engine.CutoutRig)):
            raise ValueError("The courier placement needs a sprite or an articulated rig")
        self.player = player
        self._actor = scene.character_collider(actor, engine.Box2D(18, 32), layer=_PLAYER, mask=_ROOF | _SENSOR)
        world = scene.collision2d
        assert world is not None
        self.world = world
        self.controller = scene.character_motion(actor, engine.PlatformerController2D, self._actor, settings=campaign.movement,
                                                       mobility=campaign.mobility)

        def place(name: str, position: Vec2, shape: engine.Box2D | engine.Circle2D,
                  *, solid: bool = False, one_way: bool = False) -> engine.Collider2D:
            anchor = scene.add(engine.Transform2D(position=position), name="game/" + name)
            collider = scene.add_collider(anchor, shape, layer=_ROOF if solid else _SENSOR,
                                          mask=_PLAYER, sensor=not solid, one_way=one_way)
            self.colliders[collider] = name
            return collider

        for platform in self.platforms:
            place(platform.id, platform.position + platform.size * .5, engine.Box2D(platform.size.x, platform.size.y),
                  solid=True, one_way=platform.kind == "oneway")
        self.lifts: list[Lift] = []
        for obj in course.matching("lift"):
            collider = place(obj.id, obj.position + obj.size * .5, engine.Box2D(obj.size.x, obj.size.y),
                             solid=True, one_way=True)
            world.track_platform(collider)
            motion = engine.PlatformMotion2D(collider.transform, travel=obj.travel, speed=obj.speed)
            self.lifts.append(Lift(obj, collider, motion))
        for i, x in enumerate((-16, course.width + 16)):
            place(f"boundary-{i}", Vec2(x, 0), engine.Box2D(32, course.height * 4), solid=True)
        self._hazards = {place(obj.id, obj.position + obj.size * .5, engine.Box2D(obj.size.x, obj.size.y)): obj
                         for obj in self.hazards}
        self._chimes = {place(obj.id, obj.position, engine.Circle2D(7)): i
                        for i, obj in enumerate(course.matching("chime"))}
        self._flags = {place(obj.id, obj.position - Vec2(0, 40), engine.Box2D(16, 80)): i
                       for i, obj in enumerate(course.matching("checkpoint"))}
        goal = course.matching("goal")[0]
        self._goal = place(goal.id, goal.position - Vec2(0, 42), engine.Box2D(24, 84))
        self.critters = tuple(Critter(place(obj.id, obj.position, engine.Box2D(20, 16)),
                                      obj.position, obj.patrol, obj.speed) for obj in course.matching("beetle"))
        self.collected: set[int] = set()
        self.restart()

    def restart(self) -> None:
        self.collected.clear()
        self.checkpoint = -1
        self.won = False
        self.deaths = self.ticks = 0
        for lift in self.lifts:
            lift.motion.reset()
        for critter in self.critters:
            critter.defeated = False
            critter.phase = 0.
            critter.advance(0.)
        self._spawn()

    def _spawn(self) -> None:
        spawn = self.course.spawn if self.checkpoint < 0 else self.checkpoints[self.checkpoint] - Vec2(0, _HALF_HEIGHT)
        self.controller.teleport(spawn)
        self.player.flip_x = False

    def _fall(self) -> None:
        self.deaths += 1
        self._spawn()

    @property
    def velocity(self) -> Vec2:
        return self.controller.velocity

    @property
    def grounded(self) -> bool:
        return self.controller.grounded

    def update(self, seconds: float, *, horizontal: float = 0., jump_pressed: bool = False,
               jump_held: bool = False, restart_pressed: bool = False, sprint: bool = False,
               dodge_pressed: bool = False) -> None:
        if restart_pressed:
            self.restart()
            return
        if self.won:
            return
        self.ticks += 1
        self.last_hazard = ""
        for critter in self.critters:
            critter.advance(seconds)
        for lift in self.lifts:
            lift.motion.step(seconds)
        old_feet = self.player.transform.position.y + _HALF_HEIGHT
        self.controller.step(seconds, horizontal=horizontal, jump_pressed=jump_pressed, jump_held=jump_held,
                             sprint=sprint, dodge_pressed=dodge_pressed)
        facing_x = self.controller.dodge_direction.x if self.controller.dodge_direction is not None else horizontal
        if facing_x:
            self.player.flip_x = facing_x < 0
        contacts = self.world.overlap(self._actor)
        danger = next((self._hazards[c] for c in contacts if c in self._hazards and self.enabled(self._hazards[c])), None)
        if self.player.transform.position.y > self.course.height + 32 or danger:
            self.last_hazard = danger.id if danger else ""
            self._fall()
            return
        for critter in self.critters:
            if critter.defeated or critter.collider not in contacts:
                continue
            top = critter.position.y - 8
            if self.velocity.y >= 0 and old_feet <= top + .01:
                critter.defeated = True
                self.controller.launch(Vec2(self.velocity.x, -295.),
                                       position=Vec2(self.player.transform.position.x, top - _HALF_HEIGHT))
            else:
                self._fall()
                return
        for collider in contacts:
            if collider in self._chimes and self.enabled(self.pickup_objects[self._chimes[collider]]):
                self.collected.add(self._chimes[collider])
            elif collider in self._flags and self.enabled(self.flag_objects[self._flags[collider]]):
                self.checkpoint = max(self.checkpoint, self._flags[collider])
            elif collider is self._goal and self.enabled(self.course.matching("goal")[0]):
                self.won = True
