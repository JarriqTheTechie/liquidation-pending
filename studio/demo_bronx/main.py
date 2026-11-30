"""After the Sirens, an original survival game built on the Studio side-view starter."""

from argparse import ArgumentParser
from dataclasses import dataclass
import json
from math import atan2, ceil, degrees, exp, hypot, sin
import os
from pathlib import Path

import engine
from engine.assets import TextureData
from engine.geometry import Color
from engine.input import GamepadButton, Key, MouseButton
from engine.sideview_game import Sideview


ROOT = Path(__file__).resolve().parent
CREAM = Color(.96, .91, .81)
AMBER = Color(1., .71, .4)
COOL = Color(.6, .88, .8)
RED = Color(1., .41, .26)
DARK = Color(.053, .047, .061)
PIXEL = TextureData(width=1, height=1, rgba=b"\xff" * 4)
EXIT_X = 1815
GROUND = {"near": 410, "far": 340}
PATH_NAMES = {"near": "AVENUE SIDE", "far": "SERVICE SIDE"}
PLAY_SIZE = (1920, 1080)
PREVIEW_SIZE = (1280, 720)
HUD_HEIGHT = 116
MAX_STREET_WIDTH = 470
WEAPON_ART = {"compact": "9mm", "revolver": "38", "tec": "tec9", "uzi": "uzi"}
CONFIRM = (Key.ENTER, GamepadButton.SOUTH)
INTERACT = (Key.E, GamepadButton.WEST)


def clock(seconds):
    minutes, remainder = divmod(int(seconds), 60)
    return f"{minutes:02d}:{remainder:02d}"


@dataclass(slots=True)
class Pursuer:
    identity: str
    rig: engine.CutoutRig
    origin: engine.Vec2
    path: str | None
    cool: float
    telegraph: engine.Sprite
    destination: engine.Vec2 | None = None
    countdown: float = 0.
    flash: float = 0.


class AfterTheSirens(Sideview):
    def __init__(self, root=ROOT, *, level_id=None, audio=None, preset=None, immediate=False):
        self.stages = json.loads((root / "campaign.json").read_bytes())
        self.stage_lookup = {stage["id"]: index for index, stage in enumerate(self.stages)}
        self.elapsed = 0.
        self.health = 100
        self.stage_seconds = 0.
        self.objective = 0
        self.hurt = 0.
        self.action_clip = ""
        self.action_time = 0.
        self.status = "playing" if immediate or level_id or preset else "title"
        super().__init__(root, level_id=level_id, audio=audio, preset=preset, resume=False)

    def _open(self, room_id, arrival, arrival_id="", *, path=None):
        self.stage_index = self.stage_lookup[room_id]
        self.stage_data = self.stages[self.stage_index]
        self.stage_seconds, self.objective = 0., 0
        self.hurt = self.action_time = 0.
        weapon = self.stage_data["weapon"]
        if not self.shooter.weapon or self.shooter.weapon.id != weapon:
            self.shooter.equip(weapon)
        level = super()._open(room_id, arrival, arrival_id, path=path)
        viewport = self.controls.viewport
        self.scene.viewport = viewport if viewport.drawable_size else engine.Viewport(window_size=PLAY_SIZE)
        self.street_anchor = engine.Transform2D()
        self.camera_lead = 0.
        self.street_height = self.view.camera.get("viewHeight", 220.)
        self.view.camera = dict(self.view.camera)
        self.presented_path = self.active_path
        self._track_street(self.controller.position.x, self.active_path)
        self.view.update(0., snap=True)
        self.player.parts["held-prop"].texture = f"art/hud-{WEAPON_ART[weapon]}.svg"
        world = {item.name: self.scene.get(item) for item in self.scene.entities if item.name}
        self.street_art = {
            path: [world[f"{path}-streetscape"], *(item for name, item in world.items()
                    if name.startswith("crossing-") and name.endswith(f"-{path}"))]
            for path in GROUND
        }
        self.hunters = []
        for index, target in enumerate(self.shooter.room.targets):
            rig = self.shooter._sprites[target.id][0]
            if not isinstance(rig, engine.CutoutRig):
                continue
            telegraph = engine.Sprite(PIXEL, size=engine.Vec2(1, 1), pivot=engine.Vec2(0, .5),
                                      visible=False, tint=RED, layer=26)
            self.scene.add(telegraph)
            self.hunters.append(Pursuer(target.id, rig, target.position, target.path, 2.5 + 1.4 * index, telegraph))
        self.markers = [self.scene.get(self.scene.entity(f"objective-{index + 1}"))
                        for index in range(len(self.stage_data["objectives"]))]
        self.exit = self.scene.get(self.scene.entity("escape-marker"))
        self.crossing_veil = engine.Sprite("art/crossing-veil.svg", layer=90, visible=False)
        self.scene.add(self.crossing_veil)
        self._build_hud()
        self._show_street()
        self._refresh_hud()
        self._place_screen_art()
        return level

    def _track_street(self, x, path, lead=0.):
        width, height = self.scene.viewport.window_size
        view_height = min(self.street_height, MAX_STREET_WIDTH * height / width)
        self.view.camera["viewHeight"] = view_height
        # StoryView puts its follow point 64% down the frame. Put the pavement at 75%.
        self.street_anchor.position = engine.Vec2(x + lead, GROUND[path] - .11 * view_height)
        self.view.player = self.street_anchor

    def _advance_crossing(self, seconds):
        crossing = self.crossing
        motion = crossing.motion
        phase = min(1., (motion.elapsed + seconds) / motion.duration)
        previous = self.presented_path
        self.presented_path = crossing.path if phase >= .5 else self.active_path
        target = motion.end if self.presented_path == crossing.path else motion.start
        self._track_street(target.x, self.presented_path)
        if previous != self.presented_path:
            self.view.update(0., snap=True)
        super()._advance_crossing(seconds)
        if self.crossing is None:
            self.camera_lead = 0.
            self.presented_path = self.active_path
            self._track_street(self.controller.position.x, self.active_path)
            self.view.update(0., snap=True)
        self.crossing_veil.opacity = min(1., phase / .36, (1. - phase) / .36)
        self.crossing_veil.visible = self.crossing_veil.opacity > 0

    def _show_street(self):
        path = self.presented_path
        for side, art in self.street_art.items():
            for item in art:
                item.visible = side == path
        for target in self.shooter.room.targets:
            item, authored_visible = self.shooter._sprites[target.id]
            item.visible = (authored_visible and target.path in (None, path)
                            and self.shooter.target_health(target) > 0)
        picked_up = self.shooter.collected.get(self.room.id, ())
        for pickup in self.shooter.room.pickups:
            item, authored_visible = self.shooter._sprites[pickup.id]
            item.visible = authored_visible and pickup.path in (None, path) and pickup.id not in picked_up

    def _checkpoint(self):
        # This is a single arcade run. Closing it returns to the title on the next launch.
        pass

    def _label(self, text, x, y, size, color=CREAM, anchor=engine.Anchor.TOP_LEFT):
        label = engine.Label(text, layout=engine.ScreenLayout(anchor=anchor, inset_x=x, inset_y=y,
                                                               height=size, reference_height=PLAY_SIZE[1], tint=color))
        self.scene.add(label)
        return label

    def _panel(self, width, height, x, y, opacity, *, anchor=engine.Anchor.TOP_LEFT, color=DARK):
        layout = engine.ScreenLayout(anchor=anchor, inset_x=x, inset_y=y, width=width, height=height,
                                     tint=color, opacity=opacity, reference_height=PLAY_SIZE[1])
        self.scene.add(engine.FilledRect(layout=layout))
        return layout

    def _build_hud(self):
        header = self._panel(6400, HUD_HEIGHT, 0, 0, .9)
        accent = self._panel(6, HUD_HEIGHT, 0, 0, 1., color=AMBER)
        self.heading = self._label(f"{self.stage_index + 1:02d} / 05   {self.stage_data['name'].upper()}",
                                   28, 13, 25, AMBER)
        self.brief = self._label("", 28, 48, 22)
        self.notice = self._label("", 28, 81, 21, COOL)
        self.survival = self._label("", 28, 13, 23, anchor=engine.Anchor.TOP_RIGHT)
        health_track = self._panel(172, 4, 28, 42, 1., anchor=engine.Anchor.TOP_RIGHT, color=Color(.24, .21, .23))
        self.health_bar = self._panel(172, 4, 28, 42, 1., anchor=engine.Anchor.TOP_RIGHT, color=COOL)
        self.weapon_label = self._label(self.shooter.weapon.name.upper(), 28, 53, 19, AMBER,
                                       anchor=engine.Anchor.TOP_RIGHT)
        self.prompt.layout.fit = None
        self.prompt.layout.reference_height = PLAY_SIZE[1]
        self.prompt.layout.height = 23
        self.prompt.layout.inset_x = 28
        self.prompt.layout.inset_y = 18
        self.shooter._hud.layout.visible = False
        self.ammo = self._label("", 28, 81, 19, anchor=engine.Anchor.TOP_RIGHT)
        self.gameplay_hud = (header, accent, health_track, self.health_bar, self.heading.layout, self.brief.layout,
                             self.notice.layout, self.survival.layout, self.weapon_label.layout,
                             self.prompt.layout, self.ammo.layout)
        self.title_art = engine.Sprite("art/title.svg", layer=100, visible=False)
        self.scene.add(self.title_art)
        self.cover = self._panel(6400, 3000, 0, 0, .38)
        self.card = self._panel(1120, 300, 0, 44, .94, anchor=engine.Anchor.CENTER)
        self.card_notch = self._panel(1120, 4, 0, -104, 1., anchor=engine.Anchor.CENTER, color=AMBER)
        self.card_section = self._label("", 0, -62, 22, AMBER, engine.Anchor.CENTER)
        self.card_title = self._label("", 0, -14, 57, CREAM, engine.Anchor.CENTER)
        self.card_text = self._label("", 0, 53, 22, CREAM, engine.Anchor.CENTER)
        self.card_subtitle = self._label("", 0, 87, 21, COOL, engine.Anchor.CENTER)
        self.card_action = self._label("", 0, 150, 22, AMBER, engine.Anchor.CENTER)
        self._show_card()

    def _show_card(self):
        show = self.status != "playing"
        self.title_art.visible = self.status == "title"
        for element in self.gameplay_hud:
            element.visible = not show
        for element in (self.cover, self.card, self.card_notch, self.card_section.layout, self.card_title.layout,
                        self.card_text.layout, self.card_subtitle.layout, self.card_action.layout):
            element.visible = show
        if self.status == "title":
            self.card_section.text = "HARLEM, NEW YORK     /     1994"
            self.card_title.text = "AFTER THE SIRENS"
            self.card_text.text = "Isaiah Cole saw police shoot Marcus Reid."
            self.card_subtitle.text = "Get the evidence to the van. Stay alive."
            self.card_action.text = "ENTER / A    BEGIN"
        elif self.status == "won":
            self.card_section.text = "WITNESS ACCOUNT PRESERVED"
            self.card_title.text = "ISAIAH MADE IT"
            self.card_text.text = "The original tape is on its way to the radio station."
            self.card_subtitle.text = f"Survived {clock(self.elapsed)}. Ruth kept a second copy."
            self.card_action.text = "ENTER / A    PLAY AGAIN"
        elif self.status == "lost":
            self.card_section.text = f"THE CHASE ENDED AT {clock(self.elapsed)}"
            self.card_title.text = "ISAIAH WAS CAUGHT"
            self.card_text.text = "Change paths at pavement arrows to shake the pursuers."
            self.card_subtitle.text = "A flashing red line warns where their next shot will land."
            self.card_action.text = "ENTER / A    RETRY"

    def _place_screen_art(self):
        camera = self.scene.camera2d
        width, height = self.scene.viewport.window_size
        center = camera.position + engine.Vec2(width / 2, height / 2) * (1 / camera.zoom)
        cover = max(width / PLAY_SIZE[0], height / PLAY_SIZE[1]) / camera.zoom
        for item in (self.title_art, self.crossing_veil):
            item.transform.position = center
            item.size = engine.Vec2(*PLAY_SIZE) * cover

    def _restart(self):
        self.status = "playing"
        self.elapsed, self.health = 0., 100
        self.rules.restart()
        self.presentation.clear()
        self.shooter.reset()
        self.manager.switch_to(self._open(self.initial, None))

    def _tick(self, seconds):
        if self.status != "playing":
            if self.controls.pressed(Key.ESCAPE):
                engine.request_quit()
            if self.controls.pressed(*CONFIRM):
                if self.status == "title":
                    self.status = "playing"
                    self._show_card()
                else:
                    self._restart()
            self._place_screen_art()
            return
        if self.rules.menu.opened:
            return
        fired = self.shooter.last_shot
        crossing = self.crossing is not None
        target_lead = max(-36., min(36., self.controller.velocity.x * .21))
        self.camera_lead += (target_lead - self.camera_lead) * (1. - exp(-7. * seconds))
        super()._tick(seconds)
        if self.story_player.blocked:
            return
        self.elapsed += seconds
        self.stage_seconds += seconds
        self.hurt = max(0., self.hurt - seconds)
        self.action_time = max(0., self.action_time - seconds)
        if self.shooter.last_shot is not fired and self.shooter.last_shot is not None:
            shot = self.shooter.last_shot
            if abs(shot.end.x - shot.start.x) > .5:
                self.player.flip_x = shot.end.x < shot.start.x
            self.action_clip, self.action_time = "fire", .21
        changing_sides = crossing or self.crossing is not None
        if changing_sides and self.shooter._trace is not None:
            self.shooter._trace.visible = False
        self._show_street()
        self._update_pursuit(seconds, changing_sides)
        self._animate_demo_player()
        self._refresh_hud()
        if self.health <= 0:
            self.status = "lost"
            self._show_card()
        elif not crossing and self.crossing is None:
            self._interact()
        self._place_screen_art()

    def _pursuer_in_frame(self, hunter):
        viewport = self.scene.viewport
        width, height = viewport.window_size
        chest = hunter.rig.transform.transform_point(engine.Vec2(0, -11))
        screen = self.scene.camera2d.world_to_screen(chest, viewport)
        scale = height / PLAY_SIZE[1]
        margin = 14 * scale
        return (margin <= screen.x <= width - margin
                and HUD_HEIGHT * scale + margin <= screen.y <= height - margin)

    def _update_pursuit(self, seconds, crossing):
        player = self.controller.position
        alive = {target.id for target in self.shooter.room.targets if self.shooter.target_health(target) > 0}
        for index, hunter in enumerate(self.hunters):
            hunter.telegraph.visible = False
            if hunter.identity not in alive:
                continue
            origin = hunter.rig.transform.position
            same_path = not crossing and hunter.path in (None, self.active_path)
            can_fire = same_path and hunter.rig.visible and self._pursuer_in_frame(hunter)
            if not can_fire:
                hunter.destination = None
                hunter.countdown = hunter.flash = 0.
            distance = player.x - origin.x
            if hunter.flash > 0:
                hunter.flash -= seconds
                hunter.telegraph.visible = hunter.flash > 0
                continue
            if hunter.destination is not None:
                hunter.countdown -= seconds
                self._line(hunter, origin, hunter.destination, .46 + .28 * sin(hunter.countdown * 36), 1.8)
                if hunter.countdown > 0:
                    continue
                impact = hunter.destination
                hunter.destination = None
                hunter.flash, hunter.cool = .11, self.stage_data["attack"] + index * .25
                hunter.rig.play("fire", restart=True)
                self._line(hunter, origin, impact, .95, 2.4)
                if abs(impact.x - player.x) < 22 and abs(impact.y - player.y) < 24 and not self.hurt:
                    self.health = max(0, self.health - 18)
                    self.hurt = .75
                    self.action_clip, self.action_time = "hurt", .3
                continue
            hunter.cool = max(0., hunter.cool - seconds)
            if can_fire and 42 < abs(distance) < 315 and not hunter.cool:
                hunter.destination = player
                hunter.countdown = 1.05 - .06 * self.stage_index
                hunter.rig.flip_x = distance < 0
                hunter.rig.play("aim")
                self._line(hunter, origin, player, .46, 1.8)
                continue
            if same_path and abs(distance) <= 385:
                desired = player.x - (84 if distance >= 0 else -84)
                stride = 74 + self.stage_index * 6
            else:
                desired = hunter.origin.x + sin(self.stage_seconds * .35 + index * 2.) * 83
                stride = 35
            desired = max(44, min(1880, max(hunter.origin.x - 268, min(hunter.origin.x + 268, desired))))
            movement = max(-stride * seconds, min(stride * seconds, desired - origin.x))
            hunter.rig.transform.position = origin + engine.Vec2(movement, 0)
            if abs(movement) > .08:
                hunter.rig.flip_x = movement < 0
            clip = ("run" if abs(movement) > 50 * seconds else "walk") if abs(movement) > .08 else "idle"
            if hunter.rig.clip_name != clip:
                hunter.rig.play(clip)

    @staticmethod
    def _line(hunter, start, end, alpha, thickness):
        direction = end - start
        beam = hunter.telegraph
        beam.transform.position = start
        beam.transform.rotation_degrees = degrees(atan2(direction.y, direction.x))
        beam.size = engine.Vec2(hypot(direction.x, direction.y), thickness)
        beam.tint, beam.opacity = Color(1., .32, .22), alpha
        beam.visible = True

    def _animate_player(self):
        self.presented_path = self.active_path
        self._track_street(self.controller.position.x, self.active_path, self.camera_lead)

    def _animate_demo_player(self):
        if self.action_time:
            clip = self.action_clip
        elif self.shooter.reload_remaining:
            clip = "reload"
        elif not self.controller.grounded and self.crossing is None:
            clip = "jump"
        elif abs(self.controller.velocity.x) > 130:
            clip = "run"
        elif self.crossing is not None or abs(self.controller.velocity.x) > 4:
            clip = "walk"
        elif (self.controls.held(MouseButton.RIGHT)
              or hypot(self.controls.right_stick.x, self.controls.right_stick.y) > .2):
            clip = "aim"
        else:
            clip = "idle"
        if self.player.clip_name != clip:
            self.player.play(clip)

    def _ready_at(self, index):
        return self.stage_data["seconds"] * (0., .29, .64)[index]

    def _touches(self, x, path):
        point = self.controller.position
        return self.active_path == path and abs(x - point.x) <= 31 and abs(point.y - GROUND[path] + 24) <= 30

    def _interact(self):
        objectives = self.stage_data["objectives"]
        if self.objective < len(objectives):
            x, path, label = objectives[self.objective]
            if self._touches(x, path) and self.stage_seconds >= self._ready_at(self.objective):
                self.notice.text = f"E / X   {label}"
                if self.controls.pressed(*INTERACT):
                    self.objective += 1
                    self.health = min(100, self.health + 8)
        elif self._touches(EXIT_X, "near") and self.stage_seconds >= self.stage_data["seconds"]:
            self.notice.text = "E / X   Leave this block"
            if not self.controls.pressed(*INTERACT):
                return
            if self.stage_index + 1 >= len(self.stages):
                self.status = "won"
                self._show_card()
            else:
                self.health = min(100, self.health + 20)
                self.manager.switch_to(self._open(self.stages[self.stage_index + 1]["id"], None))

    def _refresh_hud(self):
        self.survival.text = f"{clock(self.elapsed)}   HP {self.health:03d}"
        self.ammo.text = self.shooter._hud.text
        self.health_bar.width = 172 * self.health / 100
        self.health_bar.tint = RED if self.health <= 36 else COOL
        self.heading.layout.tint = AMBER
        for index, marker in enumerate(self.markers):
            marker.visible = index == self.objective and self.stage_data["objectives"][index][1] == self.presented_path
            marker.tint = CREAM if self.stage_seconds >= self._ready_at(index) else Color(.55, .55, .55)
        remaining = max(0, ceil(self.stage_data["seconds"] - self.stage_seconds))
        complete = self.objective == len(self.markers)
        self.exit.visible = complete and remaining == 0 and self.presented_path == "near"
        path = PATH_NAMES[self.presented_path]
        if self.stage_seconds < 7.5:
            self.brief.text = self.stage_data["opening"]
        elif complete and remaining:
            self.brief.text = self.stage_data["after"]
        elif complete:
            self.brief.text = "The route is clear. Head east to the lit gate on the avenue side."
        else:
            x, target_path, label = self.stage_data["objectives"][self.objective]
            destination = PATH_NAMES[target_path].lower()
            direction = "east" if x >= self.controller.position.x else "west"
            delay = max(0, ceil(self._ready_at(self.objective) - self.stage_seconds))
            suffix = f" - ready in {delay}s" if delay else ""
            self.brief.text = f"{label}  /  {direction}, {destination}{suffix}"
        width, height = self.scene.viewport.window_size
        self.brief.layout.height = min(22, width * .73 * PLAY_SIZE[1] / (max(1, len(self.brief.text)) * height))
        steps = f"{self.objective}/{len(self.markers)} TASKS"
        release = f"NEXT BLOCK {clock(remaining)}" if remaining else "GATE READY" if complete else "FINISH TASKS"
        self.notice.text = f"{path}     |     {steps}     |     {release}"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--level", choices=("corner", "march", "printshop", "rail", "shelter"))
    parser.add_argument("--smoke", action="store_true", help="render six frames and exit")
    parser.add_argument("--new-game", action="store_true", help="skip the title")
    parser.add_argument("--windowed", action="store_true", help="use a resizable 1920 x 1080 window")
    parser.add_argument("--mute", action="store_true")
    args = parser.parse_args()
    preview = args.smoke or os.environ.get("STUDIO_FOCUS_PLAYTEST") == "1"
    audio = None if args.mute or args.smoke else engine.Audio()
    preset = os.environ.get("STUDIO_STORY_PRESET") if os.environ.get("STUDIO_RULE_SAVE_DIR") else None
    game = AfterTheSirens(level_id=args.level, audio=audio, preset=json.loads(preset) if preset else None,
                          immediate=args.new_game)
    frames = 0

    def frame(_seconds):
        nonlocal frames
        frames += 1
        if args.smoke and frames == 6:
            engine.request_quit()

    engine.run(game.project.title, scene=game.manager, controls=game.controls, audio=audio, asset_dir=ROOT,
               fixed_step=engine.FixedStep(hz=64), window_size=PREVIEW_SIZE if preview else PLAY_SIZE,
               fullscreen=not (preview or args.windowed), simulation=game.rules.simulation,
               on_frame=game.rules.run_frame(frame if args.smoke else None, controls=game.controls))


if __name__ == "__main__":
    main()
