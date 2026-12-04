"""Run a Side-view Adventure or Side-view Action Adventure."""

from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import dataclass
import json
from math import hypot
import os
from pathlib import Path
from typing import Any

import engine
from engine import Vec2
from engine.control_prompts import ControlPrompt, PromptRow
from engine.geometry import Color
from engine.input import Controls, GamepadButton, Key
from engine.rule_menu import RulePauseMenu
from engine.rule_play import StarterRulePlay
from engine.sideview_battle import Battle, FIGHTER_SIZE, add_stage, battle_input
from engine.sideview_shooter import Shooter
from engine.combat2d import CombatEvent
from engine.starters import RoomSession, StarterProject, SIDEVIEW_ADVENTURE_STARTERS
from engine.story import Story, StoryPlayer, dialogue_text
from engine.story_view import StoryView


PLAYER_SIZE = FIGHTER_SIZE
WINDOW_SIZE = (1120, 640)


@dataclass(slots=True)
class ActorMotion:
    transform: engine.Transform2D
    start: Vec2
    end: Vec2
    duration: float
    elapsed: float = 0.

    def step(self, seconds: float) -> bool:
        self.elapsed = min(self.duration, self.elapsed + seconds)
        self.transform.position = self.start + (self.end - self.start) * (self.elapsed / self.duration)
        return self.elapsed == self.duration


@dataclass(slots=True)
class PathCrossing:
    id: str
    path: str
    motion: ActorMotion


class Sideview:
    default_root: Path | None = None

    def __init__(self, root: Path | None = None, *, level_id: str | None = None,
                 audio: engine.Audio | None = None, save_directory: Path | None = None,
                 resume: bool = True, preset: dict[str, Any] | None = None) -> None:
        root = root or self.default_root
        if root is None:
            raise ValueError("Choose a side-view project directory.")
        self.project = StarterProject.load(root)
        if self.project.starter not in SIDEVIEW_ADVENTURE_STARTERS or not isinstance(self.project.movement, engine.PlatformerSettings2D):
            raise ValueError("Expected a Side-view Adventure project.")
        self.movement = self.project.movement
        self.session = RoomSession(self.project)
        self.story = Story.load(root, self.session.courses)
        self.controls = Controls()
        self.view: StoryView | None = None
        self.battle: Battle | None = None
        self._return_level: engine.SceneFile | None = None
        self._return_menu: RulePauseMenu | None = None
        self.rules = StarterRulePlay(self.session, root=root, starter=self.project.starter, audio=audio,
                                     save_directory=save_directory, resume=resume and level_id is None and preset is None,
                                     on_action=self._dispatch)
        self.rules.configure_controls(self.controls)
        self.story_player = StoryPlayer(self.story, self.rules, self._dispatch, self._checkpoint)
        extra = self.rules.saved_extra
        self.presentation: dict[str, dict[str, Any]] = extra.get("presentation", {})
        self.shooter = Shooter(self.story.shooter)
        self.shooter.restore(extra.get("shooter"))
        self._exploration_bindings = dict(self.rules.bindings)
        self.actor_motion: ActorMotion | None = None
        self.initial = level_id or self.project.start_level
        room, point = self.rules.saved_start or (self.initial, None)
        arrival_id = ""
        if preset is not None:
            room, point, arrival_id = self._preset(preset)
        self.manager = engine.SceneManager(self._open(room, point, arrival_id, path=extra.get("path")))

    def _preset(self, preset: dict[str, Any]) -> tuple[str, Vec2 | None, str]:
        room = preset.get("room") or self.initial
        arrival_id = preset.get("arrival") or ""
        if room not in self.session.courses:
            raise ValueError(f"Playtest preset refers to unknown room {room!r}.")
        flags = preset.get("flags", {})
        inventory = preset.get("inventory", {})
        if not isinstance(flags, dict) or not all(type(value) is bool for value in flags.values()):
            raise ValueError("Playtest preset flags must be boolean.")
        if not isinstance(inventory, dict) or not all(type(value) is int and value >= 0 for value in inventory.values()):
            raise ValueError("Playtest preset item counts must be nonnegative integers.")
        self.rules.runtime.restore({"variables": flags, "inventory": inventory})
        arrival = next((obj for obj in self.session.courses[room].matching("arrival") if obj.id == arrival_id), None)
        if arrival_id and arrival is None:
            raise ValueError(f"Playtest preset refers to unknown arrival {room}/{arrival_id}.")
        return room, arrival.position if arrival else None, arrival_id

    def _open(self, room_id: str, arrival: Vec2 | None, arrival_id: str = "", *, path: str | None = None) -> engine.SceneFile:
        level, self.room = self.project.open(room_id)
        self.scene = scene = level.scene
        scene.viewport = self.controls.viewport or engine.Viewport(window_size=WINDOW_SIZE)
        settings = self.story.rooms.get(room_id, {})
        self.can_jump = settings.get("jump", False)
        actor = scene.entity("player")
        player = scene.get(actor)
        if not isinstance(player, (engine.Sprite, engine.CutoutRig)):
            raise ValueError("The player needs a sprite or an articulated rig.")
        self.player = player
        self.actor_motion = None
        self.crossing: PathCrossing | None = None
        self.depth = settings.get("depth", {})
        object_paths = self.depth.get("objects", {})
        self.spawn_path = object_paths.get(self.room.matching("spawn")[0].id, "near")
        entry_path = object_paths.get(arrival_id, "near") if arrival_id else self.spawn_path
        self.active_path = path if self.depth and path in ("near", "far") else entry_path
        near_layer = self.depth.get("nearLayer", player.layer)
        self.path_layers = {"near": near_layer, "far": self.depth.get("farLayer", near_layer - 2)}
        self.rules.configure_paths(self.depth, self.active_path)
        if scene.collision2d is None:
            scene.collision2d = engine.CollisionWorld2D()
        collider = scene.character_collider(actor, engine.Box2D(PLAYER_SIZE.x, PLAYER_SIZE.y), layer=1, mask=2)
        world = scene.collision2d
        assert world is not None
        self.colliders, self.lifts = add_stage(scene, self.room)
        for stage_body, identity in self.colliders.items():
            if identity in object_paths:
                world.set_scope(stage_body.entity, object_paths[identity])
        for entity in scene.entities:
            if entity.name:
                membership = (self.depth.get("tiles", {}) if isinstance(scene.get(entity), engine.TileLayer)
                              else object_paths).get(entity.name)
                if membership:
                    world.set_scope(entity, membership)
        world.set_scope(actor, self.active_path if self.depth else None)
        player.layer = self.path_layers[self.active_path]
        self.controller = scene.character_motion(actor, engine.PlatformerController2D, collider, settings=self.movement,
                                                       mobility=self.project.mobility)
        self.controller.teleport(self.room.spawn if arrival is None else arrival)
        authored_follow = self.project.camera_follow_enabled
        self.view = StoryView(scene, settings, player.transform, Vec2(self.room.width, self.room.height),
                              self.presentation.setdefault(room_id, {}),
                              camera_view_height=self.project.camera_view_height if authored_follow is not None else 360.,
                              camera_follow=self.project.camera_follow if authored_follow is not None else 9.,
                              camera_follow_enabled=authored_follow is not False,
                              camera_bounds_enabled=self.project.camera_bounds_enabled is not False)
        self._prompt_row = PromptRow(scene, engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT,
            inset_x=12, inset_y=8, height=9, reference_height=300, tint=Color(1., .9, .73), fit=(.93, .03)))
        self.prompt = self._prompt_row.label
        self.story_player.open(room_id, scene)
        self.rules.bind_world(self.room, scene)
        self.rules.open(self.room, scene, player, arrival=arrival_id, colliders=self.colliders,
                        controller=self.controller)
        self.shooter.open(room_id, scene, collider, layers=self.path_layers)
        self.rules.bindings = dict(self._exploration_bindings)
        if self.shooter.room is not None and self.shooter.weapon is not None:
            self.rules.bindings.pop("restart", None)
            self.rules.bindings.update(fire=self.controls.action_buttons("fire"), reload=self.controls.action_buttons("reload"))
        if self.rules.active:
            for name, motion in self.lifts.items():
                self.rules.sources.bind_platform(name, motion)
        self.view.update(0., snap=True)
        scene.on_update = self.update
        return level

    def _checkpoint(self) -> None:
        extra: dict[str, Any] = {"presentation": self.presentation}
        if self.depth:
            extra["path"] = self.active_path
        if self.shooter.project.weapons:
            extra["shooter"] = self.shooter.snapshot()
        self.rules.checkpoint(self.controller.position, extra=extra)

    def _near_crossing(self) -> dict[str, Any] | None:
        feet = self.controller.position + Vec2(0, PLAYER_SIZE.y * .5)
        nearest, best = None, float("inf")
        for row in self.depth.get("crossings", ()):
            point = row[self.active_path]
            distance = hypot(point["x"] - feet.x, point["y"] - feet.y)
            if distance <= row.get("radius", 40.) and distance < best and self.rules.visible(row["id"]):
                nearest, best = row, distance
        return nearest

    def _set_path(self, path: str, position: Vec2) -> None:
        self.active_path = self.rules.active_path = path
        self.player.layer = self.path_layers[path]
        self.controller.world.set_scope(self.controller.collider.entity, path if self.depth else None)
        self.controller.teleport(position)

    def _start_crossing(self, row: dict[str, Any]) -> None:
        path = "far" if self.active_path == "near" else "near"
        target = row[path]
        end = Vec2(target["x"], target["y"] - PLAYER_SIZE.y * .5)
        self.rules.emit("interaction.attempted", row["id"], actor="player")
        if not self.controller.world.can_place(self.controller.collider, end, scope=path):
            self._deny_crossing(row["id"])
            return
        start = self.controller.position
        pose = engine.Transform2D(position=start)
        self.crossing = PathCrossing(row["id"], path, ActorMotion(pose, start, end, row.get("seconds", .35)))
        assert self.view is not None
        self.view.player = pose
        self.rules.emit("interaction.accepted", row["id"], actor="player")
        self._prompt_row.text("")

    def _deny_crossing(self, identity: str) -> None:
        self.rules.emit("interaction.denied", identity, actor="player", reason="blocked")
        self._prompt_row.text("Crossing blocked")

    def _advance_crossing(self, seconds: float) -> None:
        crossing = self.crossing
        assert crossing is not None and self.view is not None
        motion = crossing.motion
        finished = motion.step(seconds)
        offset = Vec2() if finished else motion.transform.position - motion.start
        parts = (self.player,) if isinstance(self.player, engine.Sprite) else self.player.parts.values()
        for sprite in parts:
            sprite.render_offset = offset
        if finished:
            source_path = self.active_path
            self.crossing = None
            self.view.player = self.player.transform
            if self.controller.world.can_place(self.controller.collider, motion.end, scope=crossing.path):
                self._set_path(crossing.path, motion.end)
                self.rules.emit("object.teleported", "player", x=motion.end.x, y=motion.end.y)
                self.rules.observe(self.room, self.scene, self.controller, motion.start, PLAYER_SIZE * .5,
                                   facing="left" if self.player.flip_x else "right", colliders=self.colliders,
                                   relocated_from=source_path)
                self._checkpoint()
            else:
                self.player.layer = self.path_layers[source_path]
                self._deny_crossing(crossing.id)
        elif motion.elapsed >= motion.duration * .5:
            self.player.layer = self.path_layers[crossing.path]
        self.view.update(seconds)

    def _dispatch(self, action: dict[str, Any]) -> None:
        kind = action["kind"]
        if kind == "battle":
            self.start_battle(action["target"])
        elif kind == "sound":
            self.rules.sound(action["target"])
        elif kind == "animation":
            drawable = self.scene.get(self.scene.entity(action["target"]))
            if isinstance(drawable, (engine.Sprite, engine.CutoutRig)):
                drawable.play(action["clip"], restart=True)
        elif kind == "move":
            drawable = self.scene.get(self.scene.entity(action["target"]))
            if isinstance(drawable, engine.Transform2D):
                transform = drawable
            elif isinstance(drawable, (engine.Sprite, engine.CutoutRig)):
                transform = drawable.transform
            else:
                raise ValueError(f"Cannot move sequence target {action['target']!r}.")
            destination = Vec2(action["x"], action["y"])
            duration = action.get("seconds", 0.)
            if duration > 0:
                self.actor_motion = ActorMotion(transform, transform.position, destination, duration)
            else:
                transform.position = destination
                if transform is self.player.transform:
                    self.controller.teleport(destination)
        elif self.view is not None:
            room = action.get("room", self.room.id)
            if room == self.room.id:
                self.view.action(action)
            elif kind in ("light", "weather"):
                state = self.presentation.setdefault(room, {})
                channel = "lights" if kind == "light" else "weather"
                state.setdefault(channel, {})[action["target"]] = action["value"]

    def start_battle(self, identity: str) -> None:
        """Suspend the adventure and open a fresh instance of an authored arena."""
        if self.battle is not None:
            raise ValueError("A battle is already in progress.")
        if identity not in self.story.combat.encounters:
            raise ValueError(f"Unknown encounter {identity!r}.")
        spec = self.story.combat.encounters[identity]
        self.battle = battle = Battle(self.project, spec, self.story.rooms.get(spec.room, {}), self.scene.viewport,
                                      lambda obj: self.rules.runtime.is_enabled(spec.room, obj.id), dialogue_text,
                                      audio=self.rules.audio)
        self._return_level = self.manager.level
        self._return_menu = self.rules.menu
        self.rules.menu = RulePauseMenu(self.rules.simulation, self.rules.audio)
        self.rules.menu.bind(battle.scene)
        battle.scene.on_update = self._battle_tick
        self.manager.switch_to(battle.level)
        self.rules.emit("battle.started", id=identity, result="started")

    def _combat_event(self, battle: Battle, event: CombatEvent) -> None:
        if not self.rules.active or not self.rules.runtime.event_available(event.name):
            return
        names = {"player": battle.spec.player_entity, "rival": battle.spec.rival_entity}
        source = names[event.source]
        target = names.get(event.target, names["rival"] if event.source == "player" else names["player"])
        data: dict[str, Any]
        if event.name.startswith("projectile."):
            data = {"projectile": f"projectile-{event.projectile}", "owner": source}
            if event.name == "projectile.hit":
                data["target"] = target
        else:
            data = {"target": target, "amount": event.amount}
            if event.name.startswith(("attack.", "damage.")):
                origin = target if event.name in ("damage.received", "damage.blocked", "damage.parried") else source
                data.update(attack=event.move, sourceActor=origin)
        self.rules.runtime.emit(event.name, room=battle.spec.room, source=source, data=data)

    def _battle_tick(self, seconds: float) -> None:
        battle = self.battle
        assert battle is not None
        try:
            controls = self.controls
            battle.show_controls(controls)
            self.rules.begin(controls, battle.scene, battle.room, input_context="battle")
            for event in battle.step(seconds, battle_input(controls),
                                     retreat=controls.pressed(Key.ESCAPE, GamepadButton.BACK)):
                self._combat_event(battle, event)
            if battle.result and battle.result_time >= .85:
                self._end_battle(battle)
        finally:
            if self.rules.debug:
                self.rules.debug.tick_finished()

    def _end_battle(self, battle: Battle) -> None:
        assert self._return_level is not None and self._return_menu is not None
        self.manager.switch_to(self._return_level)
        self.rules.menu = self._return_menu
        self._return_level = self._return_menu = None
        self.battle = None
        won = battle.result == "player"
        flag = battle.spec.win_flag if won else battle.spec.loss_flag
        if flag:
            self.rules.runtime.set_flag(flag, True, room=self.room.id)
        result = {"player": "victory", "rival": "defeat", "draw": "draw", "retreat": "retreat"}[battle.result]
        self.rules.emit("battle.won" if won else "battle.lost", id=battle.spec.id, result=result)
        self._checkpoint()

    def update(self, seconds: float) -> None:
        try:
            self._tick(seconds)
        finally:
            if self.rules.debug:
                self.rules.debug.tick_finished()

    def _animate_player(self) -> None:
        if self.player.animation_controller is None:
            clip = ("jump" if not self.controller.grounded and self.can_jump
                    else "walk" if abs(self.controller.velocity.x) > 4 else "idle")
            if self.player.clip_name != clip:
                self.player.play(clip)

    def _tick(self, seconds: float) -> None:
        if self.rules.menu.opened:
            return
        if self.controls.action_pressed("quit") and not self.story_player.blocked:
            engine.request_quit()
            return
        assert self.view is not None
        self.rules.begin(self.controls, self.scene, self.room,
                         input_context="crossing" if self.crossing is not None else self.story_player.input_context,
                         seconds=seconds)
        if self.rules.restart_requested(self.controls):
            self.rules.restart()
            self.presentation.clear()
            self.shooter.reset()
            self.story_player = StoryPlayer(self.story, self.rules, self._dispatch, self._checkpoint)
            self.manager.switch_to(self._open(self.initial, None))
            return
        if self.rules.present_run_result(self.scene):
            return
        if self.crossing is not None:
            self._advance_crossing(seconds)
            return
        if self.actor_motion and self.actor_motion.step(seconds):
            if self.actor_motion.transform is self.player.transform:
                self.controller.teleport(self.actor_motion.end)
            self.actor_motion = None
        if self.story_player.step(seconds, self.controls):
            self._prompt_row.text("")
            self.view.update(seconds)
            return
        if self.rules.turn_input(self.controls, self.controller.position):
            return
        for motion in self.lifts.values():
            motion.step(seconds)
        controls = self.controls
        left = controls.action_held("move.left")
        right = controls.action_held("move.right")
        horizontal = int(right) - int(left) if left or right else controls.left_stick.x
        previous, grounded = self.controller.position, self.controller.grounded
        self.controller.step(seconds, horizontal=horizontal, jump_pressed=self.can_jump and controls.action_pressed("jump"),
                             jump_held=self.can_jump and controls.action_held("jump"),
                             sprint=controls.action_held("sprint") and self.rules.allow_sprint(seconds),
                             dodge_pressed=controls.action_pressed("dodge"))
        old_path = None
        if self.controller.position.y > self.room.height + 72:
            old_path = self.active_path
            self._set_path(self.spawn_path, self.room.spawn)
            self.view.update(seconds, snap=True)
        facing_x = self.controller.dodge_direction.x if self.controller.dodge_direction is not None else horizontal
        if facing_x:
            self.player.flip_x = facing_x < 0.
        self._animate_player()
        self.rules.animate(self.controller.velocity, grounded=self.controller.grounded,
                           landed=self.controller.grounded and not grounded, jumped=self.controller.jumped)
        self.view.update(seconds)
        self.rules.observe(self.room, self.scene, self.controller, previous, PLAYER_SIZE * .5,
                           facing="left" if self.player.flip_x else "right", colliders=self.colliders,
                           jumped=self.controller.jumped, relocated_from=old_path, seconds=seconds)
        position = self.controller.position
        pressed = controls.action_pressed("interact")
        interaction = self.story_player.interaction_at(position)
        crossing = self._near_crossing() if interaction is None else None
        pickup = self.shooter.pickup_near(position, self.active_path) if interaction is None and crossing is None else None
        mechanism = self.rules.interaction_target(self.room, position, PLAYER_SIZE)
        label = ""
        if interaction:
            label = interaction.get("label") or interaction["id"].replace("-", " ")
        elif crossing:
            label = crossing.get("label") or ("Cross to far path" if self.active_path == "near" else "Cross to near path")
        elif pickup:
            label = "Collect ammo"
        elif mechanism is not None:
            label = "Operate switch" if mechanism.kind == "switch" else "Use door"
        if self.rules.notice:
            self._prompt_row.text(dialogue_text(self.rules.notice))
        elif label:
            prompt = ControlPrompt.from_bindings(dialogue_text(label), controls.action_buttons("interact"))
            self._prompt_row.show(controls, (prompt,))
        else:
            prompts = [ControlPrompt.from_bindings("Left", controls.action_buttons("move.left")),
                       ControlPrompt.from_bindings("Right", controls.action_buttons("move.right"))]
            if self.can_jump:
                prompts.append(ControlPrompt.from_bindings("Jump", controls.action_buttons("jump")))
            if self.shooter.weapon is not None and self.shooter.room is not None:
                prompts.extend((ControlPrompt.from_bindings("Fire", controls.action_buttons("fire")),
                                ControlPrompt.from_bindings("Reload", controls.action_buttons("reload"))))
            self._prompt_row.show(controls, prompts)
        if interaction:
            if self.rules.active:
                identity = interaction.get("target") or interaction["id"]
                self.rules.sources.focus_target("player", f"{self.room.id}/{identity}")
            if pressed and self.story_player.interact(position):
                self._prompt_row.text("")
                return
        elif crossing is not None or pickup is not None:
            if crossing is not None:
                identity = crossing["id"]
            else:
                assert pickup is not None
                identity = pickup.id
            if self.rules.active:
                self.rules.sources.focus_target("player", f"{self.room.id}/{identity}")
            if pressed:
                if crossing:
                    self._start_crossing(crossing)
                elif pickup:
                    self.rules.emit("interaction.attempted", pickup.id, actor="player")
                    self.rules.emit("interaction.accepted", pickup.id, actor="player")
                    self.shooter.collect(pickup, self.rules.emit)
                    self._checkpoint()
                return
        else:
            target = self.rules.interaction(self.room, position, PLAYER_SIZE, pressed)
            if target:
                self.manager.switch_to(self._open(*self.session.destination(target), target.target_arrival))
                self._checkpoint()
                return
        self.shooter.step(seconds, controls, self.active_path, -1 if self.player.flip_x else 1, self.rules.emit)


def run_sideview(root: Path) -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--level", metavar="ID", help="start in this room")
    parser.add_argument("--smoke", action="store_true", help="render six frames and exit")
    parser.add_argument("--mute", action="store_true", help="disable sound")
    parser.add_argument("--new-game", action="store_true", help="start a fresh story")
    parser.add_argument("--battle", metavar="ID", help="playtest a battle directly")
    args = parser.parse_args()
    audio = None if args.mute else engine.Audio()
    try:
        preset_text = os.environ.get("STUDIO_STORY_PRESET") if os.environ.get("STUDIO_RULE_SAVE_DIR") else None
        preset = json.loads(preset_text) if preset_text else None
        if preset is not None and not isinstance(preset, dict):
            raise ValueError("Expected a playtest preset object.")
        game = Sideview(root, level_id=args.level, audio=audio, resume=not args.new_game and args.battle is None, preset=preset)
        if args.new_game:
            game.rules.restart()
            game.presentation.clear()
            game.shooter.reset()
            game.manager.switch_to(game._open(game.initial, None))
        elif not args.smoke and game.rules.saved_start is None and preset is None and args.level is None and args.battle is None:
            game._checkpoint()
        if args.battle:
            game.start_battle(args.battle)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    frames = 0

    def smoke(_: float) -> None:
        nonlocal frames
        frames += 1
        if frames == 6:
            engine.request_quit()

    engine.run(game.project.title, scene=game.manager, controls=game.controls, audio=audio, asset_dir=root,
               fixed_step=engine.FixedStep(hz=64), window_size=WINDOW_SIZE, simulation=game.rules.simulation,
               on_frame=game.rules.run_frame(smoke if args.smoke else None, controls=game.controls))
