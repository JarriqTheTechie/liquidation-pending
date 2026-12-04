"""Compose authored side-view rooms, fighters and arena presentation."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from math import isfinite
import re
from typing import Any, Literal

import engine
from .assets import TextureData
from .combat2d import ArenaCombat, CombatBox, CombatEvent, CombatInput, Fighter, FighterSpec, Winner
from .combat_presentation import CombatPresentation
from .geometry import Color
from .input import Controls, GamepadButton, InputDevice, Key, Viewport
from .control_prompts import ControlPrompt, PromptRow
from .starters import Course, Placement, StarterProject
from .story_view import StoryView
from .world2d import Vec2

type Record = dict[str, Any]
type Actor = engine.Sprite | engine.CutoutRig
type MatchMode = Literal["solo", "local", "training"]
type DummyMode = Literal["stand", "guard", "crouch-guard", "jump"]
type ArenaStyle = Literal["platform", "grounded"]

FIGHTER_SIZE = Vec2(18, 48)
GROUNDED_FIGHTER_SIZE = Vec2(32, 70)
_PLAYER = Color(.39, .84, .95)
_RIVAL = Color(.99, .55, .4)
_KEY_HINT = "J  Strike   K  Throw   L  Special   Shift  Guard   Q  Evade"
_PAD_HINT = "X  Strike   Y  Throw   B  Special   LB  Guard   RB  Evade"


def _slash_texture() -> TextureData:
    pixels = bytearray()
    for y in range(32):
        for x in range(48):
            u, v = (x + .5) / 48, (y + .5) / 32
            arc = .86 - .56 * u + .30 * (u - .55) ** 2
            width = .16 * (1. - abs(2. * u - 1.))
            alpha = max(0., min(1., (width - abs(v - arc)) * 18.))
            pixels.extend((255, 255, 255, round(alpha * 255)))
    return TextureData(width=48, height=32, rgba=bytes(pixels))


def _projectile_texture() -> TextureData:
    pixels = bytearray()
    for y in range(8):
        for x in range(20):
            u, v = (x + .5) / 10. - 1., (y + .5) / 4. - 1.
            alpha = max(0., min(1., (1. - u * u - v * v) * 5.))
            pixels.extend((255, 255, 255, round(alpha * 255)))
    return TextureData(width=20, height=8, rgba=bytes(pixels))


_SLASH = _slash_texture()
_PROJECTILE = _projectile_texture()
_OVERLAY = TextureData(width=1, height=1, rgba=b"\xff\xff\xff\xff")


def _record(value: Any, scope: str) -> Record:
    if not isinstance(value, dict):
        raise ValueError(f"{scope}: expected an object")
    return value


def _id(value: Any, scope: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]+", value):
        raise ValueError(f"{scope}: enter an ID")
    return value


@dataclass(frozen=True, slots=True)
class BattleSpec:
    id: str
    room: str
    player: FighterSpec
    rival: FighterSpec
    player_entity: str
    rival_entity: str
    player_position: Vec2
    rival_position: Vec2
    win_flag: str = ""
    loss_flag: str = ""
    name: str = ""
    style: ArenaStyle = "platform"


@dataclass(frozen=True, slots=True)
class MatchSpec:
    id: str
    name: str
    encounter: str
    seconds: float = 0.
    mode: MatchMode = "solo"
    dummy: DummyMode = "stand"
    rounds_to_win: int = 1


@dataclass(frozen=True, slots=True)
class CombatProject:
    encounters: dict[str, BattleSpec]
    matches: dict[str, MatchSpec] = field(default_factory=dict)
    rosters: dict[str, dict[str, tuple[FighterSpec, str]]] = field(default_factory=dict)
    sounds: tuple[tuple[str, str], ...] = ()

    def select(self, encounter: str, player: str, rival: str) -> BattleSpec:
        stage = self.encounters[encounter]
        fighters = self.rosters[stage.room]
        first, first_actor = fighters[player]
        second, second_actor = fighters[rival]
        if first_actor == second_actor:
            raise ValueError("Choose fighters with separate sprites or rigs")
        return replace(stage, player=first, player_entity=first_actor, rival=second, rival_entity=second_actor)

    @classmethod
    def read(cls, value: Any, rooms: Mapping[str, Course], documents: Mapping[str, Record],
             flags: set[str]) -> CombatProject:
        data = _record(value, "combat")
        fighters = _record(data.get("fighters", {}), "combat.fighters")
        specs = {key: FighterSpec.read(_id(key, "fighter ID"), _record(row, f"fighter {key}"))
                 for key, row in fighters.items()}
        encounters: dict[str, BattleSpec] = {}
        rosters: dict[str, dict[str, tuple[FighterSpec, str]]] = {}
        for key, raw in _record(data.get("encounters", {}), "combat.encounters").items():
            name = _id(key, "encounter ID")
            scope = f"encounter {name}"
            row = _record(raw, scope)
            room_id = _id(row.get("room"), f"{scope}.room")
            if room_id not in rooms:
                raise ValueError(f"{scope}: missing arena room {room_id!r}")
            course = rooms[room_id]
            entities = {item.get("name"): item for item in documents[room_id].get("world2d", {}).get("entities", [])}
            arrivals = {item.id: item.position for item in course.matching("arrival")}

            def validate_art(spec: FighterSpec, entity: str) -> None:
                node = entities[entity]
                clips = node.get("clips", {})
                for move in spec.moves.values():
                    if move.clip and move.clip not in clips:
                        raise ValueError(f"{scope}: {entity} lacks the {move.clip!r} clip for move {move.id}")
                    if move.timeline is not None:
                        if node["kind"] != "sprite":
                            raise ValueError(f"{scope}: move {move.id} needs a sprite clip for its drawn timeline")
                        frames = clips.get(move.clip, {}).get("frames", [])
                        if any(segment.pose >= len(frames) for segment in move.timeline.segments):
                            raise ValueError(f"{scope}: move {move.id} refers to a drawing outside {entity}/{move.clip}")

            if room_id not in rosters:
                roster: dict[str, tuple[FighterSpec, str]] = {}
                for identity, spec in specs.items():
                    entity = fighters[identity].get("entity") or "player"
                    if not isinstance(entity, str) or entities.get(entity, {}).get("kind") not in ("sprite", "rig"):
                        continue
                    try:
                        validate_art(spec, entity)
                    except ValueError:
                        continue
                    roster[identity] = (spec, entity)
                rosters[room_id] = roster

            def side(role: str, default_entity: str = "") -> tuple[FighterSpec, str, Vec2]:
                identity = _id(row.get(role), f"{scope}.{role}")
                if identity not in specs:
                    raise ValueError(f"{scope}: missing {role} fighter {identity!r}")
                spec = specs[identity]
                entity = fighters[identity].get("entity") or default_entity
                if not isinstance(entity, str) or entities.get(entity, {}).get("kind") not in ("sprite", "rig"):
                    raise ValueError(f"{scope}: {role} must name a sprite or rig in {room_id}")
                validate_art(spec, entity)
                spawn = row.get(f"{role}Spawn") or ""
                if role == "player" and not spawn:
                    return spec, entity, course.spawn
                if not isinstance(spawn, str) or spawn not in arrivals:
                    raise ValueError(f"{scope}: choose a {role} arrival in {room_id}")
                return spec, entity, arrivals[spawn]

            player, player_entity, player_position = side("player", "player")
            rival, rival_entity, rival_position = side("rival")
            if player_entity == rival_entity:
                raise ValueError(f"{scope}: choose distinct fighter sprites or rigs")
            if player_position == rival_position:
                raise ValueError(f"{scope}: choose separate spawn positions")
            outcomes = []
            for field in ("winFlag", "lossFlag"):
                flag = row.get(field) or ""
                if not isinstance(flag, str) or (flag and flag not in flags):
                    raise ValueError(f"{scope}.{field}: choose a declared boolean Rules variable")
                outcomes.append(flag)
            win, loss = outcomes
            if win and win == loss:
                raise ValueError(f"{scope}: choose different win and loss flags")
            title = row.get("name", name)
            style = row.get("style", "platform")
            if style not in ("platform", "grounded"):
                raise ValueError(f"{scope}.style: choose platform or grounded")
            encounters[name] = BattleSpec(name, room_id, player, rival, player_entity, rival_entity,
                                          player_position, rival_position, win, loss,
                                          title if isinstance(title, str) and title.strip() else name, style)
        matches: dict[str, MatchSpec] = {}
        for key, raw in _record(data.get("matches", {}), "combat.matches").items():
            identity = _id(key, "match ID")
            scope = f"match {identity}"
            row = _record(raw, scope)
            encounter = _id(row.get("encounter"), f"{scope}.encounter")
            if encounter not in encounters:
                raise ValueError(f"{scope}: choose an existing encounter")
            title = row.get("name", identity)
            if not isinstance(title, str) or not title.strip():
                raise ValueError(f"{scope}.name: enter a name")
            seconds = row.get("seconds", 0.)
            try:
                duration = float(seconds) if type(seconds) in (int, float) else float("nan")
            except OverflowError:
                duration = float("inf")
            if not isfinite(duration) or duration < 0:
                raise ValueError(f"{scope}.seconds: enter a finite nonnegative duration")
            mode = row.get("mode", "solo")
            if mode not in ("solo", "local", "training"):
                raise ValueError(f"{scope}.mode: choose solo, local or training")
            dummy = row.get("dummy", "stand")
            if dummy not in ("stand", "guard", "crouch-guard", "jump"):
                raise ValueError(f"{scope}.dummy: choose stand, guard, crouch-guard or jump")
            rounds = row.get("roundsToWin", 1)
            if type(rounds) is not int or not 1 <= rounds <= 5:
                raise ValueError(f"{scope}.roundsToWin: choose a whole number from 1 to 5")
            matches[identity] = MatchSpec(identity, title, encounter, duration, mode, dummy, rounds)
        sounds = tuple((f"fighter {identity}, move {move.id}, tick {segment.start_tick}", segment.sound)
                       for identity, spec in specs.items() for move in spec.moves.values() if move.timeline is not None
                       for segment in move.timeline.segments if segment.sound)
        return cls(encounters, matches, rosters, sounds)


def add_stage(scene: engine.Scene, room: Course, enabled: Callable[[Placement], bool] | None = None
              ) -> tuple[dict[engine.Collider2D, str], dict[str, engine.PlatformMotion2D]]:
    """Build the shared side-view solids, moving platforms and room edges."""
    world = scene.collision2d
    assert world is not None
    colliders: dict[engine.Collider2D, str] = {}
    lifts: dict[str, engine.PlatformMotion2D] = {}
    for obj in room.matching("solid", "oneway", "lift"):
        if enabled is not None and not enabled(obj):
            continue
        anchor = scene.add(engine.Transform2D(position=obj.position + obj.size * .5), name="collision/" + obj.id)
        body = scene.add_collider(anchor, engine.Box2D(obj.size.x, obj.size.y), layer=2, mask=1,
                                  one_way=obj.kind != "solid")
        colliders[body] = obj.id
        if obj.kind == "lift":
            world.track_platform(body)
            lifts[obj.id] = engine.PlatformMotion2D(body.transform, travel=obj.travel, speed=obj.speed)
    for index, x in enumerate((-12, room.width + 12)):
        anchor = scene.add(engine.Transform2D(position=Vec2(x, room.height * .5)), name=f"boundary-{index}")
        scene.add_collider(anchor, engine.Box2D(24, room.height * 3), layer=2, mask=1)
    return colliders, lifts


def battle_input(controls: Controls) -> CombatInput:
    left = controls.held(Key.LEFT, Key.A, GamepadButton.DPAD_LEFT)
    right = controls.held(Key.RIGHT, Key.D, GamepadButton.DPAD_RIGHT)
    horizontal = int(right) - int(left) if left or right else controls.left_stick.x
    jump = (Key.SPACE, Key.UP, Key.W, GamepadButton.SOUTH)
    return CombatInput(horizontal=horizontal, jump_pressed=controls.pressed(*jump), jump_held=controls.held(*jump),
                       attack=controls.pressed(Key.J, GamepadButton.WEST),
                       projectile=controls.pressed(Key.K, GamepadButton.NORTH),
                       special=controls.pressed(Key.L, GamepadButton.EAST),
                       guard=controls.held(Key.LEFT_SHIFT, Key.RIGHT_SHIFT, GamepadButton.LEFT_SHOULDER),
                       evade=controls.pressed(Key.Q, GamepadButton.RIGHT_SHOULDER),
                       heavy=controls.pressed(Key.F, GamepadButton.DPAD_UP))


@dataclass(slots=True)
class _Bars:
    health: engine.FilledRect
    energy: engine.FilledRect


class Battle:
    """Build and present a temporary arena while the adventure scene is suspended."""

    def __init__(self, project: StarterProject, spec: BattleSpec, settings: Record, viewport: Viewport,
                 enabled: Callable[[Placement], bool], display_text: Callable[[str], str], *,
                 platform_fighter: bool = False, roster_entities: Iterable[str] = (),
                 audio: engine.Audio | None = None) -> None:
        self.spec = spec
        self.level, self.room = project.open(spec.room)
        self.scene = scene = self.level.scene
        scene.viewport = viewport
        if scene.collision2d is None:
            scene.collision2d = engine.CollisionWorld2D()
        world = scene.collision2d
        movement = project.movement
        assert isinstance(movement, engine.PlatformerSettings2D)
        _, self.lifts = add_stage(scene, self.room, enabled)
        grounded = spec.style == "grounded"
        body_size = GROUNDED_FIGHTER_SIZE if grounded else FIGHTER_SIZE

        def fighter(name: str, data: FighterSpec, entity: str, position: Vec2) -> tuple[Fighter, Actor]:
            handle = scene.entity(entity)
            actor = scene.get(handle)
            if not isinstance(actor, (engine.Sprite, engine.CutoutRig)):
                raise ValueError(f"{entity}: expected a fighter sprite or rig")
            if platform_fighter:
                actor.visible = True
            body = scene.character_collider(handle, engine.Box2D(body_size.x, body_size.y), layer=1, mask=2)
            controller = scene.character_motion(handle, engine.PlatformerController2D, body, settings=movement)
            controller.teleport(position)
            other = spec.rival_position if name == "player" else spec.player_position
            facing = (1 if other.x >= position.x else -1) if platform_fighter or grounded else (1 if name == "player" else -1)
            return Fighter(name, controller, data, facing=facing), actor

        for entity in dict.fromkeys(roster_entities):
            if entity not in (spec.player_entity, spec.rival_entity):
                actor = scene.get(scene.entity(entity))
                if isinstance(actor, (engine.Sprite, engine.CutoutRig)):
                    actor.visible = False
        player, self.player_sprite = fighter("player", spec.player, spec.player_entity, spec.player_position)
        rival, self.rival_sprite = fighter("rival", spec.rival, spec.rival_entity, spec.rival_position)
        self.combat = ArenaCombat(player, rival, world, platform_fighter=platform_fighter, grounded=grounded)
        camera = settings.get("camera", {"mode": "fixed"}) if grounded else {"mode": "follow", "viewHeight": 250}
        view_settings = {**settings, "camera": camera}
        self.camera_focus = engine.Transform2D(position=(player.position + rival.position) * .5)
        self.view = StoryView(scene, view_settings, self.camera_focus, Vec2(self.room.width, self.room.height), {})
        self.projectiles: dict[int, engine.Sprite] = {}
        self.debug_boxes = False
        self._hitboxes: list[engine.Sprite] = []
        self._hurtboxes: list[engine.Sprite] = []
        self.drawings = CombatPresentation(scene, audio)
        self.swings = [engine.Sprite(_SLASH, layer=16, tint=tint, opacity=.8, visible=False) for tint in (_PLAYER, _RIVAL)]
        for sprite in self.swings:
            scene.add(sprite)
        self.hit_flash: dict[str, float] = {}
        self.labels = tuple(self._bars(side, display_text(fighter.spec.name), accent) for side, fighter, accent in (
            (engine.Anchor.TOP_LEFT, player, _PLAYER), (engine.Anchor.TOP_RIGHT, rival, _RIVAL)))
        self.announcement = engine.Label(
            "", layout=engine.ScreenLayout(anchor=engine.Anchor.CENTER, height=19, reference_height=320,
                                           tint=Color(1., .92, .75)))
        scene.add(self.announcement)
        self._control_row = PromptRow(scene, engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT, inset_x=10, inset_y=7,
            height=8, reference_height=320, tint=Color(1., .94, .8), fit=(.93, 8 / 320)))
        self.controls_hint = self._control_row.label
        self._control_row.text(_KEY_HINT)
        self.result = ""
        self.result_time = 0.
        self._refresh(0.)

    def _bars(self, side: engine.Anchor, name: str, accent: Color) -> _Bars:
        def rect(y: float, width: float, height: float, tint: Color) -> engine.FilledRect:
            item = engine.FilledRect(layout=engine.ScreenLayout(anchor=side, inset_x=9, inset_y=y,
                width=width, height=height, reference_height=320, tint=tint))
            self.scene.add(item)
            return item

        dark = Color(.1, .12, .18)
        rect(7, 108, 33, dark)
        label = engine.Label(name, layout=engine.ScreenLayout(anchor=side, inset_x=13, inset_y=10, height=8,
                                                               reference_height=320))
        self.scene.add(label)
        return _Bars(rect(23, 99, 6, accent), rect(32, 99, 4, Color(.95, .74, .32)))

    def _refresh(self, seconds: float) -> None:
        player, rival = self.combat.player, self.combat.rival
        self.camera_focus.position = (player.position + rival.position) * .5
        self.view.follow_points = (player.position, rival.position)
        self.view.update(seconds, snap=not seconds)
        for fighter, actor, swing, bars in zip((player, rival), (self.player_sprite, self.rival_sprite),
                                             self.swings, self.labels, strict=True):
            self.drawings.update(fighter, actor, seconds)
            if isinstance(actor, engine.Sprite):
                self.hit_flash[fighter.id] = max(0., self.hit_flash.get(fighter.id, 0.) - seconds)
                actor.tint = Color(1., .58, .52) if self.hit_flash[fighter.id] else (
                    Color(.63, .87, 1.) if fighter.guarding else Color(1., 1., 1.))
            bars.health.layout.width = 99. * fighter.health / fighter.spec.health
            fraction = (fighter.meter / fighter.spec.meter if self.combat.grounded else
                        fighter.energy / max(fighter.spec.energy, 1))
            bars.energy.layout.width = 99. * fraction
            area = fighter.active_hitbox
            swing.visible = area is not None and (fighter.move is None or fighter.move.timeline is None)
            if area is not None:
                swing.size = Vec2(area.width, area.height)
                swing.flip_x = fighter.facing < 0
                swing.transform.position = Vec2(area.x + area.width * .5, area.y + area.height * .5)
        live = {shot.id for shot in self.combat.projectiles}
        for identity in self.projectiles.keys() - live:
            self.scene.remove(self.projectiles.pop(identity))
        for shot in self.combat.projectiles:
            sprite = self.projectiles.get(shot.id)
            if sprite is None:
                sprite = engine.Sprite(_PROJECTILE, size=Vec2(max(9., shot.move.height * 2), shot.move.height), layer=18,
                                       tint=_PLAYER if shot.owner == "player" else _RIVAL)
                self.scene.add(sprite)
                self.projectiles[shot.id] = sprite
            sprite.transform.position = shot.position
        self._refresh_debug()

    def toggle_debug_boxes(self) -> None:
        self.debug_boxes = not self.debug_boxes
        self._refresh_debug()

    def _refresh_debug(self) -> None:
        fighters = (self.combat.player, self.combat.rival)
        hitboxes = tuple(box for fighter in fighters for box in fighter.active_hitboxes) if self.debug_boxes else ()
        hurtboxes = tuple(box for fighter in fighters for box in fighter.hurtboxes) if self.debug_boxes else ()

        def render(pool: list[engine.Sprite], boxes: tuple[CombatBox, ...], color: Color) -> None:
            while len(pool) < len(boxes):
                sprite = engine.Sprite(_OVERLAY, tint=color, opacity=.38, layer=40)
                self.scene.add(sprite)
                pool.append(sprite)
            for index, sprite in enumerate(pool):
                sprite.visible = index < len(boxes)
                if sprite.visible:
                    box = boxes[index]
                    sprite.size = Vec2(box.width, box.height)
                    sprite.transform.position = Vec2(box.x + box.width * .5, box.y + box.height * .5)

        render(self._hurtboxes, hurtboxes, Color(.2, .7, 1.))
        render(self._hitboxes, hitboxes, Color(1., .28, .18))

    def show_controls(self, controls: Controls | InputDevice) -> None:
        heavy = self.spec.player.heavy or self.spec.player.air_heavy
        if isinstance(controls, InputDevice):
            pad = controls is InputDevice.GAMEPAD
            extra = ("   D-pad Up  Heavy" if pad else "   F  Heavy") if heavy else ""
            self._control_row.text((_PAD_HINT if pad else _KEY_HINT) + extra)
            return
        prompts = [ControlPrompt("Strike", Key.J, GamepadButton.WEST), ControlPrompt("Throw", Key.K, GamepadButton.NORTH),
                   ControlPrompt("Special", Key.L, GamepadButton.EAST), ControlPrompt("Guard", Key.LEFT_SHIFT, GamepadButton.LEFT_SHOULDER),
                   ControlPrompt("Evade", Key.Q, GamepadButton.RIGHT_SHOULDER)]
        if heavy:
            prompts.append(ControlPrompt("Heavy", Key.F, GamepadButton.DPAD_UP))
        self._control_row.show(controls, prompts)

    def step(self, seconds: float, inputs: CombatInput, *, retreat: bool = False,
             rival_input: CombatInput | None = None) -> tuple[CombatEvent, ...]:
        if self.result:
            self.result_time += seconds
            self._refresh(seconds)
            return ()
        events: tuple[CombatEvent, ...] = ()
        if retreat:
            self.result = "retreat"
        else:
            for lift in self.lifts.values():
                lift.step(max(0., seconds - self.combat.hitstop))
            events = self.combat.step(seconds, inputs, rival_input)
            for actor, spawn in ((self.combat.player, self.spec.player_position), (self.combat.rival, self.spec.rival_position)):
                if actor.position.y > self.room.height + 72:
                    if self.combat.platform_fighter:
                        self.combat.reset_fallen(actor, spawn)
                    else:
                        actor.controller.teleport(spawn)
            for evt in events:
                if evt.name == "damage.received":
                    self.hit_flash[evt.source] = .12
            if self.combat.winner is not None:
                self.result = self.combat.winner
        if self.result:
            self.announcement.text = {
                "player": "VICTORY", "rival": "DEFEAT", "draw": "DRAW", "retreat": "WITHDREW",
            }[self.result]
        self._refresh(seconds)
        return events

    def reset_round(self) -> None:
        self.result = ""
        self.result_time = 0.
        self.announcement.text = ""
        self.hit_flash.clear()
        for lift in self.lifts.values():
            lift.reset()
        self.combat.reset_round(self.spec.player_position, self.spec.rival_position)
        self._refresh(0.)

    def pause_art(self, paused: bool, *, advance: float = 0.) -> None:
        for fighter, actor in ((self.combat.player, self.player_sprite), (self.combat.rival, self.rival_sprite)):
            if not fighter.move or fighter.move.timeline is None:
                if not paused or advance:
                    actor.resume()
                if advance:
                    actor._advance(advance)
            if paused:
                actor.pause()

    def finish(self, winner: Winner) -> None:
        """End the bout after the final timed tick."""
        self.result = self.combat.winner = winner
        self.combat.projectiles.clear()
        self._refresh(0.)
