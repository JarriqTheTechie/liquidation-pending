"""Play the painted Harlem artwork pilot."""

from argparse import ArgumentParser
from dataclasses import replace
import json
import os
from pathlib import Path

import engine
from engine.control_prompts import ControlPrompt, PromptRow
from engine.geometry import Color
from engine.input import GamepadButton, Key, MouseButton, StickSource
from engine.sideview_game import Sideview


ROOT = Path(__file__).resolve().parent
PLAY_SIZE = (1920, 1080)
PREVIEW_SIZE = (1280, 720)
STEP_HZ = 64


class PaintedHarlem(Sideview):
    def __init__(self, root: Path = ROOT, *, level_id=None, preset=None):
        self.aiming = False
        project = json.loads((root / "game.json").read_text(encoding="utf-8"))
        self.pose_registration = project.get("poseRegistration", {})
        super().__init__(root, level_id=level_id, preset=preset, resume=False)

    def _open(self, room_id, arrival, arrival_id="", *, path=None):
        level = super()._open(room_id, arrival, arrival_id, path=path)
        self.walk = self.movement
        self.run = replace(self.walk, speed=self.walk.speed * 1.72)
        self.aim = replace(self.walk, speed=self.walk.speed * .45)
        self.scene.viewport = engine.Viewport(window_size=PLAY_SIZE, drawable_size=PLAY_SIZE)
        self.view.update(0., snap=True)
        self.prompt.layout.visible = False

        title_panel = engine.ScreenLayout(inset_x=24, inset_y=20, width=272, height=40,
                                           reference_height=1080, tint=Color(.035, .030, .026), opacity=.82)
        self.scene.add(engine.FilledRect(layout=title_panel))
        title = engine.ScreenLayout(inset_x=40, inset_y=31, height=18,
                                     reference_height=1080, tint=Color(.98, .79, .51))
        self.scene.add(engine.Label("HARLEM / 1994", layout=title))
        help_panel = engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT,
                                           width=2500, height=48, reference_height=1080,
                                           tint=Color(.035, .030, .026), opacity=.88)
        self.scene.add(engine.FilledRect(layout=help_panel))
        layout = engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT, inset_x=40, inset_y=15,
                                      height=20, reference_height=1080, tint=Color(.98, .91, .75))
        self.controls_bar = PromptRow(self.scene, layout)
        self.commands = (
            ControlPrompt("Move", "ARROWS / A D", StickSource.LEFT),
            ControlPrompt("Run", "SHIFT", GamepadButton.LEFT_SHOULDER),
            ControlPrompt("Aim", "Q / RMB", GamepadButton.RIGHT_SHOULDER),
        )
        self.controls_bar.show(self.controls, self.commands)
        return level

    def _tick(self, seconds):
        controls = self.controls
        self.aiming = controls.held(Key.Q, MouseButton.RIGHT, GamepadButton.RIGHT_SHOULDER)
        running = controls.held(Key.LEFT_SHIFT, Key.RIGHT_SHIFT, GamepadButton.LEFT_SHOULDER)
        self.controller.settings = self.aim if self.aiming else self.run if running else self.walk
        super()._tick(seconds)
        self.prompt.layout.visible = False
        self.controls_bar.show(controls, self.commands)

    def _animate_player(self):
        speed = abs(self.controller.velocity.x)
        clip = "idle"
        if self.aiming:
            clip = "aim"
            pointer = self.controls.pointer
            if pointer is not None and self.controls.held(MouseButton.RIGHT):
                target = self.scene.camera2d.screen_to_world(pointer, self.scene.viewport)
                if abs(target.x - self.controller.position.x) > 1:
                    self.player.flip_x = target.x < self.controller.position.x
        elif speed > self.walk.speed + 2:
            clip = "run"
        elif speed > 4:
            clip = "walk"
        if self.player.animation_controller is None and self.player.clip_name != clip:
            self.player.play(clip)
        region = self.player.region
        if region and (pose := self.pose_registration.get(
                f"{region.x},{region.y},{region.width},{region.height}")):
            self.player.size = engine.Vec2(pose["width"], pose["height"])
            self.player.pivot = engine.Vec2(.5, pose["pivotY"])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--level", metavar="ID", help="start in this room")
    parser.add_argument("--smoke", action="store_true", help="render six frames and exit")
    parser.add_argument("--windowed", action="store_true", help="use a resizable 1920 x 1080 window")
    parser.add_argument("--mute", action="store_true", help="start with sound muted")
    parser.add_argument("--new-game", action="store_true", help="start at the beginning of the scene")
    args = parser.parse_args()
    preview = args.smoke or os.environ.get("STUDIO_FOCUS_PLAYTEST") == "1"
    preset_text = os.environ.get("STUDIO_STORY_PRESET") if os.environ.get("STUDIO_RULE_SAVE_DIR") else None
    preset = json.loads(preset_text) if preset_text and not args.new_game else None
    game = PaintedHarlem(level_id=args.level, preset=preset)
    frames = 0

    def smoke(_):
        nonlocal frames
        frames += 1
        if frames == 6:
            engine.request_quit()

    engine.run(game.project.title, scene=game.manager, controls=game.controls,
               asset_dir=ROOT, fixed_step=engine.FixedStep(hz=STEP_HZ),
               window_size=PREVIEW_SIZE if preview else PLAY_SIZE,
               fullscreen=not (preview or args.windowed), simulation=game.rules.simulation,
               on_frame=game.rules.run_frame(smoke if args.smoke else None, controls=game.controls))


if __name__ == "__main__":
    main()
