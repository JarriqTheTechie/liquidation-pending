"""Rooftop scenery, parallax, sprite animation, and the courier's delivery receipt."""

from dataclasses import dataclass
from math import atan2, cos, degrees, floor, hypot, pi, sin
from typing import TYPE_CHECKING

import engine
from engine import Vec2
from engine.assets import AssetDirectory, TextureData
from engine.checkpoint_art import INACTIVE_FLAG, bellhop_flag
from engine.control_prompts import ControlPrompt, PromptRow
from engine.input import Controls, InputDevice, StickSource
from engine.geometry import Color

if TYPE_CHECKING or __package__:
    from .game import Game
else:
    from game import Game


INK = Color(.105, .18, .22)
CREAM = Color(1., .94, .75)
GOLD = Color(1., .77, .33)
TOP_LEFT = Vec2(0, 0)


def _door_sign() -> TextureData:
    # A brass handle and lit transom keep authored doors legible against the rooftops.
    colors = {"b": "573e38", "g": "daaa68", "l": "fff1a8", "d": "243b40", "t": "576f70"}
    rows = ("bggggggggb", "bgllllllgb", "bggggggggb", "bgddddddgb", "bgdttttdgb",
            "bgdttttdgb", "bgdttttdgb", "bgddddlggb", "bgddddddgb",
            "bgdttttdgb", "bgdttttdgb", "bgddddddgb", "bggggggggb", "bbbbbbbbbb")
    return TextureData(width=10, height=len(rows), rgba=b"".join(bytes.fromhex(colors[c]+"ff") for r in rows for c in r))


@dataclass(slots=True)
class Spark:
    sprite: engine.Sprite
    velocity: Vec2 = Vec2()
    life: float = 0


def _frames(assets: AssetDirectory, texture: str, width: int, height: int,
            count: int) -> tuple[tuple[engine.AtlasRegion | None, ...], Vec2]:
    """Recognize the template strip, or fit one replacement image into the role's footprint."""
    image = assets.texture(texture)
    if (image.width, image.height) == (width * count, height):
        return tuple(engine.AtlasRegion(i*width, 0, width, height) for i in range(count)), Vec2(width, height)
    scale = min(width / image.width, height / image.height)
    return (None,), Vec2(image.width * scale, image.height * scale)


class View:
    def __init__(self, scene: engine.Scene, game: Game, assets: AssetDirectory, controls: Controls | None = None) -> None:
        self.controls = controls or Controls()
        self.scene, self.game = scene, game
        self.blank = game.campaign.blank
        self.chime_frames, chime_size = _frames(assets, game.campaign.art["chime"], 16, 24, 4)
        self.vent_frames, _ = _frames(assets, game.campaign.art["vent"], 32, 32, 2)
        self.beetle_frames, beetle_size = _frames(assets, game.campaign.art["beetle"], 24, 16, 2)
        self.sky = []
        self.skyline = []
        room_background = next((scene.get(entity) for entity in scene.entities
                                if entity.name == "room-background"), None)
        # Keep the starter scenery behind a Studio background, including transparent pixels.
        sky_layer = min(-10, room_background.layer - 3) if isinstance(room_background, engine.Sprite) else -10
        if self.blank:
            background = TextureData(width=1, height=1, rgba=bytes.fromhex("e5e9edff"))
            self.sprite(background, Vec2(), sky_layer, size=Vec2(game.course.width, game.course.height))
        else:
            self.sky = [self.sprite("sky", Vec2(), sky_layer, size=Vec2(512, 288)) for _ in range(3)]
            self.skyline = [self.sprite("skyline", Vec2(), sky_layer + 2, size=Vec2(480, 180)) for _ in range(3)]
        for platform in game.platforms:
            self.sprite("platform", platform.position, 0, size=Vec2(platform.size.x, max(16., platform.size.y)), name=platform.id)
        for lift in game.lifts:
            obj = lift.placement
            start = obj.position + obj.size * .5
            travel = obj.travel
            length = hypot(travel.x, travel.y)
            spread = Vec2(travel.y * obj.size.x / length, -travel.x * obj.size.y / length)
            # Twin brass guide rails mark both ends of the lift's run.
            brass = TextureData(width=1, height=3, rgba=bytes.fromhex("563e3dff ca995dff 79605aff"))
            for offset in (-.34, .34):
                center = start + spread * offset + travel * .5
                rail = self.sprite(brass, center, -1, size=Vec2(length, 3), pivot=Vec2(.5, .5))
                rail.transform.rotation_degrees = degrees(atan2(travel.y, travel.x))
            scene.add(engine.Sprite(game.campaign.art["platform"], transform=lift.collider.transform,
                                    size=obj.size, layer=1, pivot=Vec2(.5, .5)), name=obj.id)
        self.vents = [self.sprite("vent", obj.position + Vec2(obj.size.x / 2, obj.size.y), 2, pivot=Vec2(.5, 1),
                                  size=Vec2(obj.size.x, max(23., obj.size.y)), region=self.vent_frames[0], name=obj.id)
                      for obj in game.hazards]
        self.chimes = [self.sprite("chime", p, 3, pivot=Vec2(.5, .5),
                                   size=chime_size, region=self.chime_frames[0], name=obj.id)
                       for p, obj in zip(game.chimes, game.pickup_objects, strict=True)]
        flag = bellhop_flag()
        project_art = assets if assets.root == game.campaign.root else AssetDirectory(game.campaign.root)
        self.flags = [
            self.sprite(project_art.artwork(path), p, 1, size=Vec2(22, 38), pivot=Vec2(.5, 1), name=obj.id)
            if (path := game.course.graphics.get(obj.id)) else self.sprite(flag, p - Vec2(3, 38), 1, name=obj.id)
            for p, obj in zip(game.checkpoints, game.flag_objects, strict=True)]
        for door in game.course.matching("door", "switch", "plate"):
            self.sprite(_door_sign(), door.position, 1, size=door.size, name=door.id)
        self.near_door = False
        self.near_switch = False
        self.tower = self.sprite(flag if self.blank else "bell_tower", game.course.goal, 1,
                                 pivot=Vec2(.5, 1), name=game.course.matching("goal")[0].id)
        self.beetles = [self.sprite("beetle", c.position, 3, pivot=Vec2(.5, .5),
                                    size=beetle_size, region=self.beetle_frames[0], name=obj.id)
                        for c, obj in zip(game.critters, game.course.matching("beetle"), strict=True)]
        glint = TextureData(width=3, height=3, rgba=b"".join(
            bytes((255, 235, 157, 255 if i in (1, 3, 4, 5, 7) else 0)) for i in range(9)))
        self.sparks = [Spark(self.sprite(glint, Vec2(), 5, pivot=Vec2(.5, .5))) for _ in range(15)]
        for spark in self.sparks:
            spark.sprite.visible = False
        self._next_spark = 0
        self.elapsed = 0.
        self.has_next = False
        self.campaign_score: tuple[int, int] | None = None
        self._locomotion = ""
        self._camera_x = 0.
        self._camera_y = 0.

        self.logo = engine.Image(game.campaign.art["logo"], layout=engine.ScreenLayout(
            inset_x=16, inset_y=20, height=55, reference_height=288))
        scene.add(self.logo)
        self.meter = self.box(10, 10, 67, 21, anchor=engine.Anchor.TOP_RIGHT)
        self.chime_icon = engine.Image(game.campaign.art["chime"], region=self.chime_frames[0],
                                       layout=engine.ScreenLayout(anchor=engine.Anchor.TOP_RIGHT, inset_x=58, inset_y=12,
                                                                  height=17, reference_height=288))
        scene.add(self.chime_icon)
        self.count = self.label("", 16, 16, 8, anchor=engine.Anchor.TOP_RIGHT)
        self.hint_plate = self.box(12, 10, 205, 16, anchor=engine.Anchor.BOTTOM_LEFT)
        self._hint_row = PromptRow(scene, engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT,
            inset_x=18, inset_y=14, height=6.8, reference_height=288, tint=CREAM))
        self.hint = self._hint_row.label
        self.notice = self.label("", 16, 16, 8, anchor=engine.Anchor.BOTTOM_LEFT, color=GOLD)
        self.notice_timer = 0.
        self.end_panel = self.box(0, 0, 212, 78, anchor=engine.Anchor.CENTER)
        self.end_title = self.label("DELIVERY COMPLETE", 0, -18, 11, anchor=engine.Anchor.CENTER, color=GOLD)
        self.end_score = self.label("", 0, 1, 8, anchor=engine.Anchor.CENTER)
        self._end_row = PromptRow(scene, engine.ScreenLayout(anchor=engine.Anchor.CENTER,
            inset_y=20, height=7, reference_height=288, tint=CREAM))
        self.end_prompt = self._end_row.label
        self.refresh(0.)

    def sprite(self, art: str | TextureData | engine.VectorArtwork, position: Vec2, layer: int, *, size: Vec2 | None = None,
               region: engine.AtlasRegion | None = None, pivot: Vec2 = TOP_LEFT, name: str | None = None) -> engine.Sprite:
        source = self.game.campaign.art[art] if isinstance(art, str) else art
        sprite = engine.Sprite(source, transform=engine.Transform2D(position=position), region=region,
                               size=size, layer=layer, pivot=pivot)
        self.scene.add(sprite, name=name)
        return sprite

    def box(self, x: float, y: float, w: float, h: float, *, anchor: engine.Anchor) -> engine.FilledRect:
        item = engine.FilledRect(layout=engine.ScreenLayout(anchor=anchor, inset_x=x, inset_y=y, width=w, height=h,
                                                            reference_height=288, tint=INK, opacity=.94))
        self.scene.add(item)
        return item

    def label(self, text: str, x: float, y: float, height: float, *, anchor: engine.Anchor,
              color: Color = CREAM) -> engine.Label:
        item = engine.Label(text, layout=engine.ScreenLayout(anchor=anchor, inset_x=x, inset_y=y, height=height,
                                                             reference_height=288, tint=color))
        self.scene.add(item)
        return item

    def burst(self, position: Vec2) -> None:
        for i in range(5):
            item = self.sparks[self._next_spark]
            self._next_spark = (self._next_spark + 1) % len(self.sparks)
            angle = i * 2 * pi / 5
            item.velocity = Vec2(48*cos(angle), -24 + 48*sin(angle))
            item.life = .32
            item.sprite.transform.position = position
            item.sprite.visible = True

    def message(self, text: str) -> None:
        self.notice.text = text
        self.notice_timer = 1.6

    def refresh(self, seconds: float, *, snap: bool = False) -> None:
        g, scene = self.game, self.scene
        self.elapsed += seconds
        player = g.player.transform.position
        width, height = scene.viewport.window_size
        camera = scene.camera2d
        camera.zoom = max(height / g.campaign.camera_view_height, width / 640)
        bounded = g.campaign.camera_bounds_enabled
        if bounded is True:
            camera.zoom = max(camera.zoom, width / g.course.width, height / g.course.height)
        visible_w, visible_h = width / camera.zoom, height / camera.zoom
        target, y = player.x - visible_w * .38, player.y - visible_h * .64
        if bounded is not False:
            target = max(0., min(g.course.width - visible_w, target))
            y = max(0., min(g.course.height - visible_h, y))
        follow = g.campaign.follow_blend(seconds, snap=snap)
        self._camera_x += (target - self._camera_x) * follow
        self._camera_y = y if g.campaign.camera_follow_enabled is None else self._camera_y + (y - self._camera_y) * follow
        if bounded is True:
            self._camera_x = max(0., min(g.course.width - visible_w, self._camera_x))
            self._camera_y = max(0., min(g.course.height - visible_h, self._camera_y))
        camera.position = Vec2(round(self._camera_x), round(self._camera_y))
        for strip, span, depth, top in ((self.sky, 512, .09, 0), (self.skyline, 480, .32, 107)):
            offset = camera.position.x * depth
            start = floor(offset / span) * span
            for i, tile in enumerate(strip):
                tile.transform.position = Vec2(round(camera.position.x + start - offset + i*span), camera.position.y + top)

        if g.player.animation_controller is None:
            clip = "jump" if not g.grounded else "walk" if abs(g.velocity.x) > 5 else "idle"
            if clip != self._locomotion or not g.player.playing:
                g.player.play(clip)
            self._locomotion = clip
        for i, chime in enumerate(self.chimes):
            chime.visible = i not in g.collected and g.enabled(g.pickup_objects[i])
            chime.region = self.chime_frames[int(self.elapsed*7 + i) % len(self.chime_frames)]
            chime.transform.position = g.chimes[i] + Vec2(0, round(2 * sin(self.elapsed*4 + i)))
        for i, vent in enumerate(self.vents):
            vent.visible = g.enabled(g.hazards[i])
            vent.region = self.vent_frames[(int(self.elapsed*5) + i) % len(self.vent_frames)]
        for sprite, critter in zip(self.beetles, g.critters, strict=True):
            sprite.visible = not critter.defeated
            sprite.flip_x = critter.facing < 0
            sprite.transform.position = critter.position
            sprite.region = self.beetle_frames[int(self.elapsed*8) % len(self.beetle_frames)]
        for i, flag in enumerate(self.flags):
            if g.flag_objects[i].id in g.course.graphics:
                flag.opacity = 1. if i <= g.checkpoint else .75
            else:
                flag.tint = CREAM if i <= g.checkpoint else INACTIVE_FLAG
        for spark in self.sparks:
            if spark.life > 0:
                spark.life -= seconds
                spark.sprite.visible = spark.life > 0
                spark.sprite.opacity = max(0., min(1., spark.life * 4))
                spark.sprite.transform.position += spark.velocity * seconds
                spark.velocity += Vec2(0, 90 * seconds)

        self.count.text = f"{len(g.collected):02}/{len(g.chimes):02}"
        self.meter.layout.visible = self.chime_icon.layout.visible = self.count.layout.visible = not self.blank or bool(g.chimes)
        distance = max(abs(player.x - g.course.spawn.x), abs(player.y - g.course.spawn.y))
        intro = max(0., min(1., (167 - distance) / 65))
        self.logo.layout.opacity = intro
        self.logo.layout.visible = not self.blank and intro > 0 and not g.won
        self.notice_timer = max(0., self.notice_timer - seconds)
        self.notice.layout.visible = self.notice_timer > 0 and not g.won
        if (self.near_door or self.near_switch) and not g.won and not self.notice.layout.visible:
            label = "Enter door" if self.near_door else "Operate switch"
            self._hint_row.show(self.controls, (ControlPrompt.action(label, self.controls, "interact"),))
        elif intro > 0 and not self.notice.layout.visible and not g.won:
            keys = [self.controls.action_label(action, InputDevice.KEYBOARD) for action in ("move.left", "move.right")]
            self._hint_row.show(self.controls, (ControlPrompt("Move", "/".join(keys), StickSource.LEFT),
                                                ControlPrompt.action("Jump", self.controls, "jump")))
        else:
            self._hint_row.text("")
        self.hint_plate.layout.visible = self.hint.layout.visible
        for item in (self.end_panel, self.end_title, self.end_score, self.end_prompt):
            item.layout.visible = g.won
        if g.won:
            count, total = self.campaign_score or (len(g.collected), len(g.chimes))
            self.end_score.text = f"{count} of {total} chimes collected" if total or not self.blank else ""
            if self.blank:
                self.end_title.text = "ROOM COMPLETE" if self.has_next else "GAME COMPLETE"
                next_hint = "Entering the next room"
            else:
                self.end_title.text = "ROUTE COMPLETE" if self.has_next else "DELIVERY COMPLETE"
                next_hint = "Departing for the next stop"
            if self.has_next:
                self._end_row.text(next_hint)
            else:
                self._end_row.show(self.controls, (ControlPrompt.action("Play again", self.controls, "restart"),))
