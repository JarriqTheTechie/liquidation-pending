"""A keyboard and controller pause menu shared by the two native 2D starters."""

from collections.abc import Callable
import engine
from .control_prompts import ControlPrompt, PromptRow
from .geometry import Color
from .input import Controls, GamepadButton, Key
from .rule_sources import RuleSources


class RulePauseMenu:
    def __init__(self, simulation: engine.Simulation, audio: engine.Audio | None) -> None:
        self.simulation, self.audio = simulation, audio
        self.opened = self.confirming = False
        self.selected = 0
        self.toggle_buttons = (Key.P, GamepadButton.NORTH)
        self.controls = {"up": (Key.UP, GamepadButton.DPAD_UP), "down": (Key.DOWN, GamepadButton.DPAD_DOWN),
                         "confirm": (Key.ENTER, GamepadButton.SOUTH), "cancel": (Key.ESCAPE, GamepadButton.WEST)}

    def bind(self, scene: engine.Scene) -> None:
        def layout(y: float, h: float) -> engine.ScreenLayout:
            return engine.ScreenLayout(anchor=engine.Anchor.CENTER, inset_y=y, height=h, reference_height=240, visible=False)
        self.panel = engine.FilledRect(layout=layout(0, 83))
        self.panel.layout.width, self.panel.layout.tint = 239, Color(.075, .11, .15)
        self.title = engine.Label("Paused", layout=layout(-27, 12))
        self.options = [engine.Label("", layout=layout(y, 8)) for y in (-5, 9, 23)]
        scene.add(self.panel)
        scene.add(self.title)
        for label in self.options:
            scene.add(label)
        self.guide = PromptRow(scene, layout(34, 5))
        self.guide.label.layout.fit = (.85, 5 / 240)

    def frame(self, controls: Controls, sources: RuleSources, abandon: Callable[[], None], actor: str) -> None:
        if not self.opened and (self.simulation.paused or not controls.pressed(*self.toggle_buttons)):
            return
        opened = self.opened
        toggle = controls.pressed(*self.toggle_buttons)
        if not opened:
            self.opened = True
            self.confirming = False
            self.selected = 0
            self.simulation.pause()
            sources.runtime.emit("game.paused", data={"reason": "player"})
            sources.menu("pause", True)
            sources.ui_focus("gameplay")
            sources.setting("muted", self.audio is None or self.audio.bus("default").muted)
        menu = "abandon" if self.confirming else "pause"
        choices = ("back", "quit") if self.confirming else ("resume", "sound", "abandon")
        cancel = opened and (toggle or controls.pressed(*self.controls["cancel"]))
        confirm = opened and controls.pressed(*self.controls["confirm"])
        direction = int(controls.pressed(*self.controls["down"])) - int(controls.pressed(*self.controls["up"]))
        if opened:
            self.selected = (self.selected + direction) % len(choices)
        choice = choices[self.selected]
        sources.input(controls, self.controls, context=menu)
        sources.ui_focus(choice)
        sources.selection(menu, choice, confirm=confirm)
        if confirm:
            sources.button(choice)
        if self.confirming:
            if cancel or (confirm and choice == "back"):
                sources.runtime.emit("interaction.canceled", source="abandon", data={"actor":actor, "reason":"player"})
                sources.menu("abandon", False)
                self.confirming = False
                self.selected = 0
            elif confirm and choice == "quit":
                sources.menu("abandon", False)
                sources.menu("pause", False)
                abandon()
        elif cancel or (confirm and choice == "resume"):
            self.opened = False
            sources.menu("pause", False)
            sources.ui_focus("gameplay")
            self.simulation.resume()
            sources.runtime.emit("game.resumed", data={"reason":"player"})
        elif confirm and choice == "sound" and self.audio is not None:
            bus = self.audio.bus("default")
            bus.muted = not bus.muted
            sources.setting("muted", bus.muted)
        elif confirm and choice == "abandon":
            sources.runtime.emit("interaction.attempted", source="abandon", data={"actor":actor})
            self.confirming = True
            self.selected = 0
            sources.menu("abandon", True)
        self.panel.layout.visible = self.title.layout.visible = self.opened
        self.title.text = "Abandon your saved run?" if self.confirming else "Paused"
        sound = ("Sound unavailable" if self.audio is None else
                 "Sound off" if self.audio.bus("default").muted else "Sound on")
        labels = ("Keep playing", "Abandon and quit") if self.confirming else ("Resume", sound, "Abandon run")
        for i, label in enumerate(self.options):
            label.layout.visible = self.opened and i < len(labels)
            if i < len(labels):
                label.text = ("> " if self.selected == i else "") + labels[i]
        prompts = (ControlPrompt("Select", "Up/Down", (GamepadButton.DPAD_UP, GamepadButton.DPAD_DOWN)),
                   ControlPrompt.from_bindings("Confirm", self.controls["confirm"]),
                   ControlPrompt.from_bindings("Back", self.controls["cancel"]))
        self.guide.show(controls, prompts if self.opened else ())
        # Menu inputs have been consumed in render time while fixed ticks were paused.
        controls._finish_frame()
