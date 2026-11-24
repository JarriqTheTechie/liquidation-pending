"""Run with python -m engine.example.pause_workshop. Move the amber marker to the striped checkpoint."""

from argparse import ArgumentParser
from collections.abc import Callable
from enum import Enum, auto
import json
from pathlib import Path

import engine
from engine.geometry import Color, MeshData, Position, Scale, Transform
from engine.input import AxisBinding, Binding, Controls, GamepadButton as Pad, Key, MouseButton
from engine.persistence import BusPreferences, JSONValue
from engine.scene import SceneObject
from engine.ui import Anchor, FilledRect, Label, ScreenLayout


class Page(Enum):
    COURSE = auto()
    PAUSED = auto()
    SETTINGS = auto()


class Play(Enum):
    MOVE = auto()
    JUMP = auto()
    PAUSE = auto()


class Menu(Enum):
    UP = auto()
    DOWN = auto()
    CONFIRM = auto()
    CLICK = auto()
    BACK = auto()


def migrate(version: int, payload: JSONValue) -> JSONValue:
    if version == 1 and isinstance(payload, dict):
        return {"position": [payload["x"], 0], "checkpoint": False}
    raise ValueError(f"Unknown checkpoint schema {version}")


class Workshop:
    def __init__(self, directory: Path, effects: BusPreferences, preview: Callable[[], None], *,
                 restore_settings: bool = True) -> None:
        self.controls = Controls()
        self.contexts = engine.InputContexts(self.controls, Page.COURSE)
        self.play = self.contexts.actions(Page.COURSE, {Play.JUMP: (Key.SPACE, Pad.SOUTH),
                                          Play.PAUSE: (Key.ESCAPE, Pad.START)}, axes={Play.MOVE: AxisBinding()})
        navigation: dict[Menu, Binding] = {Menu.UP: (Key.UP, Pad.DPAD_UP), Menu.DOWN: (Key.DOWN, Pad.DPAD_DOWN),
                      Menu.CONFIRM: (Key.ENTER, Key.SPACE, Pad.SOUTH), Menu.CLICK: MouseButton.LEFT,
                      Menu.BACK: (Key.ESCAPE, Pad.EAST)}
        self.navigation = {page: self.contexts.actions(page, navigation) for page in (Page.PAUSED, Page.SETTINGS)}
        self.effects, self.preview = effects, preview
        self.buses = {"Effects": effects}
        self.settings = engine.PlayerSettings(directory / "settings.json")
        if restore_settings:
            self.settings.restore(self.play, self.buses)
        self.slots = engine.SaveSlots(directory, schema_version=2, migrate=migrate)
        self.simulation = engine.Simulation()
        self.player = Transform()
        self.vertical_speed = 0.0
        self.ticks = 0
        self.checkpoint_tick: int | None = None
        self.camera = engine.Camera(position=Position(y=3.5, z=-7), pitch_degrees=-22,
                                    projection=engine.Orthographic(view_height=5))
        cube = MeshData.cube()
        def block(x: float, y: float, z: float, scale: Scale, tint: Color) -> SceneObject:
            return SceneObject(mesh=cube, position=Position(x=x, y=y, z=z), scale=scale, tint=tint)
        self.hint = Label("", layout=ScreenLayout(inset_x=16, inset_y=16, height=16))
        self.scene = engine.Scene([
            block(0, -0.17, 0, Scale(x=9, y=0.3, z=3), Color(0.12, 0.20, 0.25)),
            *(block(1.5, 0, z / 3, Scale(x=0.15, y=0.04, z=0.19), Color(0.80, 0.90, 0.88))
              for z in range(-4, 5)),
            SceneObject(mesh=cube, transform=self.player, position=Position(y=0.2),
                        scale=Scale(x=0.4, y=0.4, z=0.4), tint=Color(1, 0.62, 0.16)), self.hint,
        ], on_update=self.tick)
        self.rows: dict[Page, list[tuple[engine.MenuButton, Label]]] = {}
        self.menus: dict[Page, engine.MenuFocus] = {}
        self.title = Label("", layout=ScreenLayout(anchor=Anchor.CENTER, inset_y=-106, height=20,
                                                   reference_height=540, visible=False))
        self.scene.add(self.title)
        self._page(Page.PAUSED, [("Resume", self.resume), ("Settings", lambda: self.open(Page.SETTINGS)),
                                 ("Save checkpoint", self.save), ("Load checkpoint", self.load)])
        self._page(Page.SETTINGS, [("", self.volume), ("", self.mute), ("", self.rebind),
                                   ("Back", lambda: self.open(Page.PAUSED))])
        self._labels()

    def _page(self, page: Page, entries: list[tuple[str, Callable[[], None]]]) -> None:
        rows = []
        for index, (name, callback) in enumerate(entries):
            y = -55 + index * 40
            layout = ScreenLayout(anchor=Anchor.CENTER, inset_y=y, width=264, height=32,
                                  reference_height=540, visible=False)
            button = engine.MenuButton(layout, callback)
            label = Label(name, layout=ScreenLayout(anchor=Anchor.CENTER, height=14, inset_y=y,
                                                    reference_height=540, visible=False))
            self.scene.add(FilledRect(layout=layout))
            self.scene.add(label)
            rows.append((button, label))
        self.rows[page] = rows
        self.menus[page] = engine.MenuFocus([button for button, label in rows])

    def _labels(self) -> None:
        binding = self.play.binding_label(Play.JUMP)
        self.hint.text = f"Move: WASD / left stick   Jump: {binding}   Pause: Esc / Start"
        settings = self.rows[Page.SETTINGS]
        settings[0][1].text = f"Effects volume: {self.effects.volume:.0%}"
        settings[1][1].text = "Effects muted" if self.effects.muted else "Effects audible"
        settings[2][1].text = f"Jump binding: {binding}"

    def open(self, page: Page) -> None:
        self.contexts.switch(page)
        if page == Page.COURSE:
            self.simulation.resume()
        else:
            self.simulation.pause()
        self.hint.layout.visible = page == Page.COURSE
        self.title.layout.visible = page != Page.COURSE
        self.title.text = "Paused" if page == Page.PAUSED else "Settings"
        for owner, rows in self.rows.items():
            for button, label in rows:
                button.layout.visible = label.layout.visible = page == owner
        if page in self.menus:
            self.menus[page].reset()

    def resume(self) -> None:
        self.open(Page.COURSE)

    def volume(self) -> None:
        self.effects.volume = ((round(self.effects.volume * 4) - 1) % 5) / 4
        self._save_settings()

    def mute(self) -> None:
        self.effects.muted = not self.effects.muted
        self._save_settings()

    def rebind(self) -> None:
        if Key.SPACE in self.play.bindings[Play.JUMP]:
            self.play.rebind(Play.JUMP, (Key.E, Pad.WEST))
        else:
            self.play.rebind(Play.JUMP, (Key.SPACE, Pad.SOUTH))
        self._save_settings()

    def _save_settings(self) -> None:
        self.settings.save(self.play, self.buses)
        self.preview()
        self._labels()

    def save(self) -> None:
        pose = self.player.position
        self.slots.save("course", {"position": [pose.x, pose.z], "checkpoint": self.checkpoint_tick is not None})
        self.title.text = "Checkpoint saved"

    def load(self) -> None:
        try:
            progress = self.slots.load("course")
        except FileNotFoundError:
            self.title.text = "No saved checkpoint"
            return
        if not isinstance(progress, dict) or not isinstance(progress.get("position"), list):
            raise ValueError("Invalid course save")
        position = progress["position"]
        assert isinstance(position, list)
        x, z = position
        if not isinstance(x, (float, int)) or not isinstance(z, (float, int)):
            raise ValueError("Invalid checkpoint coordinates")
        self.player.position = Position(x=x, z=z)
        self.vertical_speed = 0
        self.checkpoint_tick = self.ticks if progress["checkpoint"] else None
        self.title.text = "Checkpoint restored"

    def frame(self, seconds: float) -> None:
        page = self.contexts.current
        if page == Page.COURSE:
            if self.play.pressed(Play.PAUSE):
                self.open(Page.PAUSED)
        else:
            keys = self.navigation[page]
            if keys.pressed(Menu.BACK):
                self.open(Page.PAUSED if page == Page.SETTINGS else Page.COURSE)
            else:
                self.menus[page].update(self.controls, previous=keys.pressed(Menu.UP),
                                        following=keys.pressed(Menu.DOWN), confirm=keys.pressed(Menu.CONFIRM),
                                        click=keys.pressed(Menu.CLICK))
        page = self.contexts.current
        if page in self.rows:
            for button, label in self.rows[page]:
                button.layout.tint = Color(0.15, 0.39, 0.45) if self.menus[page].focused is button else Color(0.08, 0.14, 0.18)
        self._labels()

    def tick(self, seconds: float) -> None:
        move, pose = self.play.axis(Play.MOVE), self.player.position
        if self.play.pressed(Play.JUMP) and pose.y == 0:
            self.vertical_speed = 3.5
        self.vertical_speed -= 9.8 * seconds
        x = max(-4.0, min(4.0, pose.x + move.x * 3 * seconds))
        y = max(0.0, pose.y + self.vertical_speed * seconds)
        z = max(-1.3, min(1.3, pose.z + move.y * 3 * seconds))
        if y == 0:
            self.vertical_speed = 0
        self.player.position = Position(x=x, y=y, z=z)
        if x >= 1.5 and self.checkpoint_tick is None:
            self.checkpoint_tick = self.ticks
        self.ticks += 1


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path.home() / ".pause-workshop")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--record", type=Path, metavar="FILE",
                       help="Record the fixed-step checkpoint course with its default controls")
    modes.add_argument("--replay", type=Path, metavar="FILE", help="Replay that course headlessly")
    args = parser.parse_args()
    audio = engine.Audio()

    def preview() -> None:
        audio.play("selection.wav", bus="Effects")

    replay_mode = args.record is not None or args.replay is not None
    course = Workshop(args.data_dir, audio.bus("Effects"), preview, restore_settings=not replay_mode)
    if replay_mode:
        if args.replay is not None:
            replay = engine.InputReplay.load(args.replay)
            engine.run_headless(scene=course.scene, ticks=len(replay.frames), controls=course.controls,
                                fixed_step=replay.fixed_step, inputs=replay.frames.__getitem__)
        else:
            replay = engine.InputReplay()
            course.hint.text = "Move right to the checkpoint: D / left stick"
            def record(dt: float) -> None:
                replay.record(course.controls)
                course.tick(dt)
                if course.checkpoint_tick is not None:
                    engine.request_quit()
            course.scene.on_update = record
            engine.run("Record the checkpoint course", scene=course.scene, controls=course.controls,
                       camera=course.camera, fixed_step=replay.fixed_step)
            replay.save(args.record)
        pose = course.player.position
        print(json.dumps({"ticks": course.ticks, "checkpoint_tick": course.checkpoint_tick,
                          "position": [pose.x, pose.y, pose.z]}))
        return
    engine.run("Checkpoint course", scene=course.scene, camera=course.camera, simulation=course.simulation,
               controls=course.controls, on_frame=course.frame, audio=audio,
               asset_dir=Path(__file__).with_name("assets"))


if __name__ == "__main__":
    main()

