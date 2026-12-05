"""Ink-and-wash scenery and the lantern courier's readable play layer."""

from dataclasses import dataclass
from math import ceil, cos, pi, sin
from typing import TYPE_CHECKING

import engine
from engine import Vec2
from engine.assets import AssetDirectory, TextureData
from engine.control_prompts import ControlPrompt, PromptRow
from engine.geometry import Color
from engine.input import Controls

if TYPE_CHECKING or __package__:
    from .game import Game
else:
    from game import Game


INK = Color(.095, .083, .10)
BONE = Color(.91, .86, .74)
OCHRE = Color(.89, .69, .33)
RUST = Color(.67, .29, .25)


def _cell(texture: TextureData, index: int, *, trimmed: bool = False) -> engine.AtlasRegion:
    width, height = texture.width // 2, texture.height // 2
    x, y = index % 2 * width, index // 2 * height
    if not trimmed:
        return engine.AtlasRegion(x, y, width, height)
    left, top, right, bottom = x + width, y + height, x, y
    for row in range(y, y + height):
        start = (row * texture.width + x) * 4 + 3
        alpha = texture.rgba[start:start + width * 4:4]
        for column, value in enumerate(alpha):
            if value >= 60:
                left, top = min(left, x + column), min(top, row)
                right, bottom = max(right, x + column + 1), max(bottom, row + 1)
    if right <= left or bottom <= top:
        return engine.AtlasRegion(x, y, width, height)
    return engine.AtlasRegion(left, top, right - left, bottom - top)


@dataclass(slots=True)
class Spark:
    sprite: engine.Sprite
    velocity: Vec2 = Vec2()
    life: float = 0.


class View:
    def __init__(self, scene: engine.Scene, game: Game, assets: AssetDirectory, controls: Controls | None = None) -> None:
        self.scene, self.game = scene, game
        self.controls = controls or Controls()
        self.blank = game.campaign.blank
        self.has_next = False
        self.campaign_score: tuple[int, int] | None = None
        self.near_door = self.near_switch = False
        self.notice_timer = self.elapsed = 0.
        self._camera = Vec2()
        self._pose = ""
        self._next_spark = 0

        self.atlas = game.campaign.art["platform"]
        texture = assets.texture(self.atlas)
        self.lantern, self.shrine, self.plank, self.ward = tuple(_cell(texture, i, trimmed=True) for i in range(4))
        hillside = game.campaign.art["sky"]
        wash = assets.texture(hillside)
        hillside_cropped = engine.AtlasRegion(0, wash.height * 2 // 3, wash.width * 3 // 4,
                                             wash.height - wash.height * 2 // 3)
        for platform in game.platforms:
            # Repeat the stone caps across the walkable edge. The side of each
            # tall ledge uses a darker portion of the painted hillside.
            count = max(1, ceil(platform.size.x / 93.))
            span = platform.size.x / count
            if platform.size.y > 27:
                face = self.sprite(hillside, platform.position + Vec2(0, 17), 0,
                                   Vec2(platform.size.x, platform.size.y - 17), region=hillside_cropped)
                face.tint = Color(.62, .55, .59)
            for i in range(count):
                self.sprite(self.atlas, platform.position + Vec2(i * span, 0), 0,
                            Vec2(span + .2, min(27., platform.size.y)), region=self.plank)
        for lift in game.lifts:
            item = lift.placement
            scene.add(engine.Sprite(self.atlas, transform=lift.collider.transform,
                                    region=self.plank, size=item.size, layer=1, pivot=Vec2(.5, .5)), name=item.id)
            for end in (item.position, item.position + item.travel):
                self.sprite(self.atlas, end + Vec2(item.size.x * .5, item.size.y), -1,
                            Vec2(29, 48), region=self.ward, pivot=Vec2(.5, 1.))

        self.chimes = [self.sprite(self.atlas, point, 4, Vec2(16, 23), region=self.lantern,
                                   pivot=Vec2(.5, .5), name=obj.id)
                       for point, obj in zip(game.chimes, game.pickup_objects, strict=True)]
        self.flags = [self.sprite(self.atlas, point, 1, Vec2(30, 58), region=self.shrine,
                                  pivot=Vec2(.5, 1.), name=obj.id)
                      for point, obj in zip(game.checkpoints, game.flag_objects, strict=True)]
        self.vents = []
        for obj in game.hazards:
            for offset in range(18, round(obj.size.x), 56):
                sprite = self.sprite(self.atlas, obj.position + Vec2(offset, 10), 2,
                                     Vec2(38, 32), region=self.ward, pivot=Vec2(.5, .75))
                sprite.tint, sprite.opacity = RUST, .48
                self.vents.append((sprite, obj))
        for obj in game.course.matching("door", "switch", "plate"):
            self.sprite(self.atlas, obj.position, 1, obj.size, region=self.ward, name=obj.id)
        self.tower = self.sprite(self.atlas, game.course.goal, 1, Vec2(68, 94), region=self.shrine,
                                 pivot=Vec2(.5, 1.), name=game.course.matching("goal")[0].id)
        self.beetles = [self.sprite(self.atlas, row.position, 3, Vec2(19, 16), region=self.ward,
                                    pivot=Vec2(.5, .5), name=obj.id)
                        for row, obj in zip(game.critters, game.course.matching("beetle"), strict=True)]
        glow = TextureData(width=1, height=1, rgba=bytes.fromhex("e2ae63ff"))
        self.sparks = [Spark(self.sprite(glow, Vec2(), 6, Vec2(2, 2), pivot=Vec2(.5, .5))) for _ in range(20)]
        for spark in self.sparks:
            spark.sprite.visible = False

        self.nameplate = self.box(10, 10, 239, 30, engine.Anchor.TOP_LEFT)
        self.title = self.label("THE LANTERN POST", 17, 15, 9, engine.Anchor.TOP_LEFT, OCHRE)
        self.objective = self.label("Carry the hill lantern to the bell", 17, 27, 6.5, engine.Anchor.TOP_LEFT)
        self.meter = self.box(10, 10, 103, 23, engine.Anchor.TOP_RIGHT)
        self.count = self.label("", 16, 18, 6.8, engine.Anchor.TOP_RIGHT)
        self._hint = PromptRow(scene, engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT,
            inset_x=12, inset_y=12, height=7.2, reference_height=288, tint=BONE))
        self.notice = self.label("", 12, 12, 7.2, engine.Anchor.BOTTOM_LEFT, OCHRE)
        self.end_panel = self.box(0, 0, 216, 79, engine.Anchor.CENTER)
        self.end_title = self.label("THE BELL IS LIT", 0, -18, 11, engine.Anchor.CENTER, OCHRE)
        self.end_score = self.label("", 0, 1, 8, engine.Anchor.CENTER)
        self._end = PromptRow(scene, engine.ScreenLayout(anchor=engine.Anchor.CENTER,
            inset_y=20, height=7.2, reference_height=288, tint=BONE))
        self.refresh(0., snap=True)

    def sprite(self, art: str | TextureData, point: Vec2, layer: int, size: Vec2, *,
               region: engine.AtlasRegion | None = None, pivot: Vec2 = Vec2(),
               name: str | None = None) -> engine.Sprite:
        item = engine.Sprite(art, transform=engine.Transform2D(position=point), region=region,
                             size=size, layer=layer, pivot=pivot)
        self.scene.add(item, name=name)
        return item

    def box(self, x: float, y: float, w: float, h: float, anchor: engine.Anchor) -> engine.FilledRect:
        rect = engine.FilledRect(layout=engine.ScreenLayout(anchor=anchor, inset_x=x, inset_y=y,
            width=w, height=h, reference_height=288, tint=INK, opacity=.92))
        self.scene.add(rect)
        return rect

    def label(self, text: str, x: float, y: float, height: float, anchor: engine.Anchor,
              color: Color = BONE) -> engine.Label:
        label = engine.Label(text, layout=engine.ScreenLayout(anchor=anchor, inset_x=x, inset_y=y,
            height=height, reference_height=288, tint=color))
        self.scene.add(label)
        return label

    def burst(self, point: Vec2) -> None:
        for i in range(5):
            spark = self.sparks[self._next_spark]
            self._next_spark = (self._next_spark + 1) % len(self.sparks)
            angle = i * 2 * pi / 5
            spark.velocity = Vec2(42 * cos(angle), -22 + 36 * sin(angle))
            spark.life = .65
            spark.sprite.transform.position = point
            spark.sprite.visible = True

    def message(self, text: str) -> None:
        self.notice.text = text
        self.notice_timer = 1.8

    def refresh(self, seconds: float, *, snap: bool = False) -> None:
        g, scene = self.game, self.scene
        self.elapsed += seconds
        position = g.controller.position
        width, height = scene.viewport.window_size
        camera = scene.camera2d
        camera.zoom = max(height / g.campaign.camera_view_height, width / 660)
        visible_width, visible_height = width / camera.zoom, height / camera.zoom
        target = position - Vec2(visible_width * .4, visible_height * .67)
        if g.campaign.camera_bounds_enabled is not False:
            target = Vec2(max(0, min(g.course.width - visible_width, target.x)),
                          max(0, min(g.course.height - visible_height, target.y)))
        self._camera += (target - self._camera) * g.campaign.follow_blend(seconds, snap=snap)
        camera.position = self._camera

        if g.player.animation_controller is None:
            pose = "jump" if not g.grounded else "walk" if abs(g.velocity.x) > 5. else "idle"
            if pose != self._pose or not g.player.playing:
                g.player.play(pose)
                self._pose = pose
        for i, sprite in enumerate(self.chimes):
            sprite.visible = i not in g.collected and g.enabled(g.pickup_objects[i])
            sprite.transform.position = g.chimes[i] + Vec2(0, sin(self.elapsed * 4 + i) * 2)
        for i, sprite in enumerate(self.flags):
            sprite.tint = OCHRE if i <= g.checkpoint else BONE
        for sprite, obj in self.vents:
            sprite.visible = g.enabled(obj)
        for sprite, critter in zip(self.beetles, g.critters, strict=True):
            sprite.visible = not critter.defeated
            sprite.transform.position = critter.position
        self.tower.visible = g.enabled(g.course.matching("goal")[0])
        for spark in self.sparks:
            if spark.life > 0:
                spark.life -= seconds
                spark.sprite.visible = spark.life > 0
                spark.sprite.opacity = max(0., min(1., spark.life * 3))
                spark.sprite.transform.position += spark.velocity * seconds

        self.notice_timer = max(0., self.notice_timer - seconds)
        self.notice.layout.visible = self.notice_timer > 0 and not g.won
        self.count.text = f"{len(g.collected)}/{len(g.chimes)} lanterns"
        self.meter.layout.visible = self.count.layout.visible = bool(g.chimes)
        self.objective.text = "Reach the practice bell" if self.blank else "Carry the hill lantern to the bell"
        self.nameplate.layout.visible = self.title.layout.visible = self.objective.layout.visible = not g.won
        if self.notice.layout.visible or g.won:
            self._hint.text("")
        elif self.near_door or self.near_switch:
            self._hint.show(self.controls, (ControlPrompt.action("Use", self.controls, "interact"),))
        else:
            self._hint.show(self.controls, tuple(ControlPrompt.action(label, self.controls, action)
                for label, action in (("Left", "move.left"), ("Right", "move.right"), ("Jump", "jump"))))

        for element in (self.end_panel, self.end_title, self.end_score, self._end.label):
            element.layout.visible = g.won
        if g.won:
            count, total = self.campaign_score or (len(g.collected), len(g.chimes))
            self.end_score.text = f"{count} of {total} lanterns recovered" if total else "Practice route complete"
            self._end.show(self.controls, (ControlPrompt.action("Play again", self.controls, "restart"),))
