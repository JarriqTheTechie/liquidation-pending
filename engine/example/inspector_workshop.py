"""Scene editing mode for the click-to-move course."""

from math import sqrt
from pathlib import Path

import engine
from engine.geometry import Color, Position, Transform
from engine.input import Controls, Key
from .click_to_move import COURSE, ClickCourse, bake_course


class InspectorWorkshop:
    def __init__(self, save_path: Path) -> None:
        self.save_path = save_path
        if save_path.resolve() == COURSE.resolve():
            raise ValueError("Choose a working scene filename distinct from the packaged course")
        if save_path.exists():
            level = engine.load_scene(save_path)
        else:
            level = engine.load_scene(COURSE)
            for name, x, z in (("Door crate", -1., sqrt(3)-1), ("Spare crate", 3., 1.)):
                level.place_prefab("levels/crate.prefab.json", name=name, tint=Color(.85,.62,.35),
                                   transform=Transform(position=Position(x=x, y=.4, z=z), rotation_y_degrees=60))
        self.manager = engine.SceneManager(level)
        self.controls = Controls()
        self.debug = engine.CollisionDebug(level.collision, layers=0, thickness=.035)
        self.play: ClickCourse | None = None
        self._hud: list[engine.Entity] = []
        self._lines: tuple[str, ...] = ()
        self.notice = ""
        self._install(level, bake_course(level))

    def _install(self, level: engine.SceneFile, mesh: engine.NavigationMesh) -> None:
        self.manager.switch_to(level)
        self.level = level
        self.mesh = mesh
        self.editor = engine.SceneInspector(level)
        self._baked_revision = self.editor.revision
        self.debug.world = level.collision
        self.debug.clear()
        self._hud = []
        self._lines = ()
        self.level.scene.on_update = self.update
        self._show_hud()

    def _clear_hud(self) -> None:
        for entity in self._hud:
            self.level.scene.remove(entity)
        self._hud.clear()
        self._lines = ()

    def _show_hud(self) -> None:
        lines: tuple[str, ...]
        if self.play is None:
            lines = ("I play   S save   L reload   B rebake   Ctrl+Z undo   Ctrl+Y redo",
                     "Drag an axis or press X/Y/Z   G move (m)   P position   R angle   K scale",
                     self.editor.description, self.notice)
        else:
            lines = ("I return to editor",)
        if lines == self._lines:
            return
        self._clear_hud()
        self._lines = lines
        for i, line in enumerate(lines):
            if line:
                # Engine text is printable ASCII. Keep file and placement names safe for the HUD.
                label = line.encode("ascii", "backslashreplace").decode("ascii")
                label = "".join(c if 32 <= ord(c) < 127 else " " for c in label)
                y = 12 + i*14 if self.play is None else 28
                self._hud.append(self.level.scene.add(engine.Text(label, inset_x=12, inset_y=y)))

    def _bake(self) -> None:
        self.mesh = bake_course(self.level)
        self._baked_revision = self.editor.revision
        self.notice = "Navigation rebaked"

    def _preview(self) -> None:
        if self._baked_revision != self.editor.revision:
            self._bake()
        self._clear_hud()
        self.play = ClickCourse(self.level, controls=self.controls, mesh=self.mesh)
        self.play.debug = self.debug
        self.level.scene.on_update = self.update
        self.debug.clear()

    def _end_preview(self, play: ClickCourse) -> None:
        self.level.scene.remove(play.actor)
        self.level.scene.remove(play.caption)
        play.door.position = play.open_position
        self.mesh.set_link_enabled("Door", True)
        self.play = None

    def update(self, seconds: float) -> None:
        if self.play is not None:
            if not self.controls.pressed(Key.I):
                self.play.update(seconds)
                return
            self._end_preview(self.play)
        elif self.editor.editing:
            self.editor.update(self.controls)
        elif self.controls.pressed(Key.I):
            self._preview()
        elif self.controls.pressed(Key.S):
            self._clear_hud()
            try:
                engine.save_scene(self.save_path, self.level)
                self.notice = f"Saved {self.save_path.name}"
            except (ValueError, OSError) as error:
                self.notice = str(error)
        elif self.controls.pressed(Key.L):
            try:
                level = engine.load_scene(self.save_path)
                mesh = bake_course(level)
                self._install(level, mesh)
                self.notice = f"Reloaded {self.save_path.name} and rebaked"
            except (ValueError, OSError) as error:
                self.notice = str(error)
        elif self.controls.pressed(Key.B):
            self._bake()
        else:
            self.editor.update(self.controls)
        if self.play is None:
            self.debug.clear()
            self.editor.draw(self.debug)
        self._show_hud()

    def run(self) -> None:
        engine.run("Click to move - scene inspector", scene=self.manager, controls=self.controls,
                   debug=self.debug, fixed_step=engine.FixedStep(hz=64))
