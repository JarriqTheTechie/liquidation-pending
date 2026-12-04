"""Menu and play loop shared by exported platform fighter projects."""

from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import dataclass, replace
import json
from math import ceil
from pathlib import Path
from textwrap import wrap

import engine
from .combat_timeline import COMBAT_HZ
from .rule_assets import load_rule_rooms
from .rule_sources import RuleSources
from .rules import RuleRuntime
from .control_prompts import ControlPrompt, PromptRow, StickPrompt, prompt_line_height, prompt_lines
from .geometry import Color
from .input import Controls, GamepadButton as Pad, GamepadState, Key, StickSource
from .mechanic_bindings import DEFAULT_BINDINGS, MechanicBindings
from .platformfighter import LocalSeats, MatchSession, fighter_input
from .sideview_battle import Battle, BattleSpec, DummyMode, MatchMode, MatchSpec
from .starters import RoomSession, StarterProject
from .story import Story

_MODES = {"solo": "Solo vs AI", "local": "Local versus", "training": "Training"}
_DUMMIES = {"stand": "Standing", "guard": "Guarding", "crouch-guard": "Crouch blocking", "jump": "Jumping"}
_INK = Color(.91, .96, .97)
_ACCENT = Color(.55, .94, .86)
_PANEL = Color(.075, .11, .15)
_PLAYER_GUIDE = Color(.83, .94, 1.)
_RIVAL_GUIDE = Color(1., .9, .81)
_REFERENCE_HEIGHT = 320.
_GUIDE_MARGIN = 8.
_GUIDE_PADDING = 4.
_GUIDE_SPACING = 3.
_GUIDE_TEXT_HEIGHT = 9.5
_MATCH_GUIDE_TEXT_HEIGHT = 7.5
_MIN_GUIDE_COLUMN = 120.
_STICK_ENTER = .55
_STICK_RELEASE = .33
_STICK_REPEAT_DELAY = .36
_STICK_REPEAT = .11
_FIGHT_PROMPTS = (
    ControlPrompt("Light", Key.J, Pad.WEST), ControlPrompt("Heavy", Key.K, Pad.NORTH),
    ControlPrompt("Projectile", Key.L, Pad.DPAD_DOWN), ControlPrompt("Special", Key.I, Pad.EAST),
    ControlPrompt("Guard", Key.LEFT_SHIFT, Pad.LEFT_SHOULDER), ControlPrompt("Evade", Key.Q, Pad.RIGHT_SHOULDER),
)
_GROUNDED_PROMPTS = (
    ControlPrompt("Crouch", Key.S, Pad.DPAD_DOWN), ControlPrompt("Light", Key.J, Pad.WEST),
    ControlPrompt("Heavy", Key.K, Pad.NORTH), ControlPrompt("Throw", Key.O, Pad.LEFT_STICK),
    ControlPrompt("Projectile", Key.L, Pad.DPAD_UP), ControlPrompt("Special", Key.I, Pad.EAST),
    ControlPrompt("Guard", Key.LEFT_SHIFT, Pad.LEFT_SHOULDER), ControlPrompt("Dash", Key.Q, Pad.RIGHT_SHOULDER),
)
_TRAINING_PROMPTS = (
    ControlPrompt("Pause", Key.F1, Pad.START), ControlPrompt("Step frame", Key.F2, Pad.RIGHT_STICK),
    ControlPrompt("Hit and hurtboxes", Key.F3, StickPrompt.RIGHT_UP), ControlPrompt("Reset", Key.R, Pad.BACK),
)
_SETUP_PROMPTS = (
    ControlPrompt("Navigate", None, StickSource.LEFT),
    ControlPrompt("Select", "Up/Down", (Pad.DPAD_UP, Pad.DPAD_DOWN)),
    ControlPrompt("Change", "Left/Right", (Pad.DPAD_LEFT, Pad.DPAD_RIGHT)),
    ControlPrompt("Confirm", Key.ENTER, Pad.SOUTH),
    ControlPrompt("Start match", None, Pad.START),
)
_RESULT_PROMPTS = (ControlPrompt("Rematch", Key.ENTER, Pad.SOUTH), ControlPrompt("Setup", Key.ESCAPE, Pad.EAST))
_SETUP_BACK = ControlPrompt("Setup", Key.ESCAPE, Pad.EAST)
_PAUSE_PROMPTS = (ControlPrompt("Resume", Key.ENTER, Pad.START), _SETUP_BACK)


def _label(scene: engine.Scene, text: str, y: float, size: float, *, tint: Color = _INK) -> engine.Label:
    label = engine.Label(text, layout=engine.ScreenLayout(anchor=engine.Anchor.CENTER, inset_y=y, height=size,
                        reference_height=320, tint=tint))
    scene.add(label)
    return label


def _panel(scene: engine.Scene, width: float, height: float, *, y: float = 0.) -> engine.FilledRect:
    panel = engine.FilledRect(layout=engine.ScreenLayout(anchor=engine.Anchor.CENTER, inset_y=y, width=width,
                              height=height, reference_height=320, tint=_PANEL, opacity=.94))
    scene.add(panel)
    return panel


def _plain_lines(text: str | tuple[str, ...], width: float, text_height: float) -> tuple[str, ...]:
    columns = max(1, int(width / text_height))
    if isinstance(text, str):
        return tuple(wrap(text, width=columns))
    lines: list[str] = []
    current = ""
    for part in text:
        combined = f"{current}   {part}" if current else part
        if current and len(combined) > columns:
            lines.append(current)
            current = part
        else:
            current = combined
    if current:
        lines.append(current)
    return tuple(line for group in lines for line in wrap(group, width=columns))


def _set_prompt_lines(row: PromptRow, lines: tuple[str, ...], text_height: float) -> float:
    text = "\n".join(lines)
    row.text(text)
    height = len(lines) * text_height * prompt_line_height(text) / 8
    row.label.layout.height = height
    return height


@dataclass(frozen=True, slots=True)
class TrainingMove:
    encounter: str
    fighter: str
    move: str


class FighterGame:
    def __init__(self, root: Path, preset: str | None = None, mode: MatchMode | None = None, *,
                 audio: engine.Audio | None = None, training: TrainingMove | None = None) -> None:
        self.project = StarterProject.load(root)
        self.story = Story.load(root, RoomSession(self.project).courses)
        self.combat = self.story.combat
        if not self.combat.encounters:
            raise ValueError("Add at least one combat encounter with two fighters and spawn positions")
        self.controls = Controls()
        config = json.loads((self.project.root / "game.json").read_bytes())
        self.controls.mechanic_bindings = MechanicBindings.read(config.get("mechanicBindings"), self.project.starter)
        self.input_rules = None
        if self.controls.mechanic_bindings.project_actions and config.get("rules") == "rules.json":
            sheet = json.loads((self.project.root / "rules.json").read_bytes())
            self.input_rules = RuleRuntime(sheet, load_rule_rooms(self.project.root, config), starter=self.project.starter)
        self.audio = audio
        if preset is not None and preset not in self.combat.matches:
            raise ValueError(f"Unknown match {preset!r}. Choose from {', '.join(self.combat.matches)}")
        self.match = next(iter(self.combat.matches.values()),
                          MatchSpec("", "", next(iter(self.combat.encounters)), 75.))
        if preset is not None:
            self.match = self.combat.matches[preset]
        if mode is not None:
            self.match = replace(self.match, mode=mode)
        self.stage = self.combat.encounters[self.match.encounter]
        self.training_move = ""
        if training is not None:
            if mode not in (None, "training"):
                raise ValueError("Move practice is only available in training")
            self._select_training_move(training, preset)
        self.setup_level, _ = self.project.open(self.stage.room)
        self.manager = engine.SceneManager(self.setup_level)
        self.session: MatchSession | None = None
        self.seats: LocalSeats | None = None
        self.focus_paused = False
        self._box_stick_up = False
        self._setup_stick = (0, 0)
        self._setup_stick_wait = 0.
        self.row = 0
        self._build_setup()
        if preset is not None or mode is not None or training is not None:
            self._play(self.stage)

    def _select_training_move(self, training: TrainingMove, preset: str | None) -> None:
        stage = self.combat.encounters.get(training.encounter)
        if stage is None or preset is not None and self.match.encounter != stage.id:
            raise ValueError("Choose a valid encounter for move training")
        if stage.rival.id == training.fighter:
            stage = self.combat.select(stage.id, stage.rival.id, stage.player.id)
        if stage.player.id != training.fighter or training.move not in stage.player.moves:
            raise ValueError("Choose a move for a fighter in this encounter")
        self.stage = stage
        self.match = (MatchSpec("", "Move practice", stage.id, mode="training") if preset is None else
                      replace(self.match, mode="training"))
        self.training_move = training.move

    @property
    def grounded(self) -> bool:
        return self.stage.style == "grounded"

    @property
    def _viewport_width(self) -> float:
        viewport = self.controls.viewport
        width, height = viewport.drawable_size or viewport.window_size
        return width * _REFERENCE_HEIGHT / height

    def _local_seats(self) -> LocalSeats | None:
        return LocalSeats.start(self.controls.gamepads, settings=self.controls.controller_settings)

    def _controller_is_assigned(self) -> bool:
        settings = self.controls.controller_settings
        return any(choice not in ("keyboard", "auto") for choice in (settings.player1, settings.player2))

    def _build_setup(self) -> None:
        scene = self.setup_level.scene
        self.setup_panel = _panel(scene, 334, 231)
        self.setup_title = _label(scene, self.project.title, -92, 20, tint=_ACCENT)
        self.rows = tuple(_label(scene, "", -61 + index * 18, 10) for index in range(8))
        self.setup_device = _label(scene, "", 84, 7)
        self.setup_device.align = engine.TextAlign.CENTER
        self.setup_hint = PromptRow(scene, engine.ScreenLayout(anchor=engine.Anchor.CENTER, inset_y=101,
            reference_height=_REFERENCE_HEIGHT, tint=_INK))
        self._render_setup()

    def _fields(self) -> list[tuple[str, str]]:
        fields = []
        if self.combat.matches:
            fields.append(("preset", f"Preset   {self.match.name}"))
        fields.extend((("mode", f"Mode   {_MODES[self.match.mode]}"), ("stage", f"Stage   {self.stage.name}"),
                       ("player", f"Player 1   {self.stage.player.name}"), ("rival", f"Player 2   {self.stage.rival.name}")))
        if self.match.mode == "training":
            fields.append(("dummy", f"Dummy   {_DUMMIES[self.match.dummy]}"))
        else:
            timer = self.match.seconds
            fields.append(("timer", f"Timer   {timer:g} seconds" if timer else "Timer   Untimed"))
            if self.grounded or self.match.rounds_to_win > 1:
                fields.append(("rounds", f"Round wins needed   {self.match.rounds_to_win}"))
        fields.append(("start", "Start match"))
        return fields

    def _render_setup(self) -> None:
        fields = self._fields()
        for index, label in enumerate(self.rows):
            label.layout.visible = index < len(fields)
            if label.layout.visible:
                text = fields[index][1]
                label.text = f">  {text}  <" if index == self.row else text
                label.layout.tint = _ACCENT if index == self.row else _INK
        count = len(self.controls.gamepads)
        connected = ("No controller detected" if count == 0 else "1 controller detected" if count == 1 else
                     f"{count} controllers detected")
        device_text: tuple[str, ...]
        if self.match.mode == "local":
            if seats := self._local_seats():
                pads = tuple(self.controls.gamepads)

                def seat_label(name: str, identity: int | None) -> str:
                    if identity is None:
                        return name + " Keyboard"
                    return f"{name} Controller {pads.index(identity) + 1}" if count >= 2 else name + " Controller"

                device_text = (connected, seat_label("P1", seats.first), seat_label("P2", seats.second))
            else:
                message = "Connect the assigned controller" if self._controller_is_assigned() else "Connect one for local versus"
                device_text = (connected, message)
        elif count:
            device_text = (connected, "Keyboard also available")
        else:
            device_text = (connected, "Keyboard ready")
        panel_width = max(1., min(334., self._viewport_width - 2 * _GUIDE_MARGIN))
        content_width = max(1., panel_width - 20.)
        content_fraction = min(1., content_width / self._viewport_width)
        device_lines = _plain_lines(device_text, content_width, 7.)
        device_height = len(device_lines) * 7.
        self.setup_device.text = "\n".join(device_lines)
        self.setup_device.layout.height = device_height
        lines = prompt_lines(self.controls, _SETUP_PROMPTS, max_width_units=content_width * 8 / _GUIDE_TEXT_HEIGHT)
        guide_height = _set_prompt_lines(self.setup_hint, lines, _GUIDE_TEXT_HEIGHT)
        guide_top = 84. + device_height
        panel_bottom = max(115.5, guide_top + guide_height + _GUIDE_MARGIN)
        shift = min(0., _REFERENCE_HEIGHT * .5 - _GUIDE_MARGIN - panel_bottom)
        self.setup_title.layout.inset_y = -92. + shift
        self.setup_title.layout.fit = (content_fraction, 20. / _REFERENCE_HEIGHT)
        for index, label in enumerate(self.rows):
            label.layout.inset_y = -61. + index * 18. + shift
            label.layout.fit = (content_fraction, 10. / _REFERENCE_HEIGHT)
        self.setup_device.layout.inset_y = 79. + device_height * .5 + shift
        self.setup_hint.label.layout.inset_y = guide_top + guide_height * .5 + shift
        self.setup_panel.layout.width = panel_width
        self.setup_panel.layout.height = panel_bottom + 115.5
        self.setup_panel.layout.inset_y = (panel_bottom - 115.5) * .5 + shift

    def _edit(self, field: str, direction: int) -> None:
        def cycle[T](choices: tuple[T, ...], current: T) -> T:
            return choices[(choices.index(current) + direction) % len(choices)]

        if field == "preset":
            self.match = self.combat.matches[cycle(tuple(self.combat.matches), self.match.id)]
            self.stage = self.combat.encounters[self.match.encounter]
        elif field == "mode":
            self.match = replace(self.match, mode=cycle(("solo", "local", "training"), self.match.mode))
        elif field == "dummy":
            dummies: tuple[DummyMode, ...] = (("stand", "guard", "crouch-guard", "jump") if self.grounded
                                             else ("stand", "guard", "jump"))
            value = self.match.dummy if self.match.dummy in dummies else "guard"
            self.match = replace(self.match, dummy=cycle(dummies, value))
        elif field == "timer":
            options = tuple(sorted({0., 30., 60., 75., 99., self.match.seconds}))
            self.match = replace(self.match, seconds=cycle(options, self.match.seconds))
        elif field == "rounds":
            self.match = replace(self.match, rounds_to_win=cycle((1, 2, 3, 4, 5), self.match.rounds_to_win))
        elif field == "stage":
            self.stage = self.combat.encounters[cycle(tuple(self.combat.encounters), self.stage.id)]
            self.match = replace(self.match, encounter=self.stage.id)
        elif field in ("player", "rival"):
            roster = self.combat.rosters[self.stage.room]
            if len(roster) == 2:
                self.stage = self.combat.select(self.stage.id, self.stage.rival.id, self.stage.player.id)
                return
            other = self.stage.rival_entity if field == "player" else self.stage.player_entity
            current = self.stage.player.id if field == "player" else self.stage.rival.id
            choices = tuple(roster)
            for _ in choices:
                current = cycle(choices, current)
                if roster[current][1] != other:
                    player = current if field == "player" else self.stage.player.id
                    rival = current if field == "rival" else self.stage.rival.id
                    self.stage = self.combat.select(self.stage.id, player, rival)
                    break

    def _setup_stick_direction(self, seconds: float) -> tuple[int, int]:
        x, up = self.controls.left_stick
        y = -up
        horizontal, vertical = self._setup_stick
        direction = self._setup_stick
        if horizontal * x + vertical * y < _STICK_RELEASE:
            if abs(x) >= _STICK_ENTER and abs(x) > abs(y):
                direction = (1 if x > 0 else -1, 0)
            elif abs(y) >= _STICK_ENTER:
                direction = (0, 1 if y > 0 else -1)
            else:
                direction = (0, 0)
        if direction != self._setup_stick:
            self._setup_stick = direction
            self._setup_stick_wait = _STICK_REPEAT_DELAY
            return direction
        if direction == (0, 0):
            return direction
        self._setup_stick_wait -= seconds
        if self._setup_stick_wait <= 0.:
            self._setup_stick_wait = _STICK_REPEAT
            return direction
        return (0, 0)

    def _update_setup(self, seconds: float) -> None:
        controls = self.controls
        fields = self._fields()
        can_start = self.match.mode != "local" or self._local_seats() is not None
        if controls.pressed(Pad.START) or any(pad.pressed(Pad.START) for pad in controls.gamepads.values()):
            if can_start:
                self._play(self.stage)
            else:
                self._render_setup()
            return
        vertical = int(controls.pressed(Key.DOWN, Key.S, Pad.DPAD_DOWN)) - int(controls.pressed(Key.UP, Key.W, Pad.DPAD_UP))
        direction = int(controls.pressed(Key.RIGHT, Key.D, Pad.DPAD_RIGHT)) - int(controls.pressed(Key.LEFT, Key.A, Pad.DPAD_LEFT))
        stick_x, stick_y = self._setup_stick_direction(seconds)
        if not direction and not vertical:
            direction, vertical = stick_x, stick_y
        self.row = (self.row + vertical) % len(fields)
        field = fields[self.row][0]
        confirm = controls.pressed(Key.ENTER, Pad.SOUTH)
        if confirm and field == "start":
            if can_start:
                self._play(self.stage)
        elif direction or confirm:
            self._edit(field, direction or 1)
        self._render_setup()

    def _play(self, stage: BattleSpec, *, rematch: bool = False) -> None:
        if not rematch:
            self.seats = self._local_seats() if self.match.mode == "local" else None
        self.focus_paused = False
        self._box_stick_up = self.controls.right_stick.y > .65
        roster = self.combat.rosters[stage.room]
        battle = Battle(self.project, stage, self.story.rooms.get(stage.room, {}), self.controls.viewport,
                        lambda _: True, str, platform_fighter=True,
                        roster_entities=(entity for _, entity in roster.values()), audio=self.audio)
        self.session = MatchSession(battle, self.match)
        self.manager.switch_to(battle.level)
        battle.controls_hint.layout.visible = battle.announcement.layout.visible = False
        self.clock = _label(battle.scene, "", -146, 11, tint=_ACCENT)
        if self.input_rules is not None:
            self.input_sources = RuleSources(self.input_rules)
            self.rule_message = _label(battle.scene, "", 98, 9)
            self.rule_message_until = 0
            self.input_rules.on_action = self._input_action
            self.input_rules.enter_room(stage.room)
        if self.grounded and self.match.mode == "training":
            self.frame_detail = _label(battle.scene, "", -126, 8)
            self.contact_detail = _label(battle.scene, "", -114, 8)
        self.guide_panels = tuple(engine.FilledRect(layout=engine.ScreenLayout(
            anchor=engine.Anchor.BOTTOM_LEFT, inset_x=_GUIDE_MARGIN, reference_height=_REFERENCE_HEIGHT,
            tint=_PANEL, opacity=.85, visible=False)) for _ in range(2))
        for panel in self.guide_panels:
            battle.scene.add(panel)
        self.hint = PromptRow(battle.scene, engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT,
            inset_x=_GUIDE_MARGIN + _GUIDE_PADDING, reference_height=_REFERENCE_HEIGHT, tint=_INK))
        self.rival_hint = PromptRow(battle.scene, engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT,
            inset_x=_GUIDE_MARGIN + _GUIDE_PADDING, reference_height=_REFERENCE_HEIGHT, tint=_INK))
        self.hint.label.align = self.rival_hint.label.align = engine.TextAlign.LEFT
        self.overlay = _panel(battle.scene, 292, 70)
        self.status = _label(battle.scene, "", -11, 15, tint=_ACCENT)
        self.status_hint = PromptRow(battle.scene, engine.ScreenLayout(anchor=engine.Anchor.CENTER, inset_y=15,
            reference_height=_REFERENCE_HEIGHT, tint=_INK))
        self._prompt()
        self._render_match()
        self._render_prompts()

    def _input_action(self, action: dict) -> None:
        if action["type"] == "message.show":
            self.rule_message.text = action["value"]
            self.rule_message_until = self.input_rules.tick + COMBAT_HZ * 3

    def _prompt(self, text: str = "", hint: str | tuple[ControlPrompt, ...] = "") -> None:
        self.overlay.layout.visible = self.status.layout.visible = bool(text)
        self.status.text = text
        self._status_help = hint
        self._render_status_hint()

    def _render_status_hint(self) -> None:
        help_text = self._status_help
        panel_width = max(1., min(292., self._viewport_width - 2 * _GUIDE_MARGIN))
        content_width = max(1., panel_width - 20.)
        lines = (_plain_lines(help_text, content_width, _GUIDE_TEXT_HEIGHT) if isinstance(help_text, str) else
                 prompt_lines(self.controls, help_text, max_width_units=content_width * 8 / _GUIDE_TEXT_HEIGHT))
        guide_height = _set_prompt_lines(self.status_hint, lines, _GUIDE_TEXT_HEIGHT)
        self.status_hint.label.layout.inset_y = 7. + guide_height * .5
        self.overlay.layout.width = panel_width
        self.overlay.layout.height = max(70., 2 * (15. + guide_height))
        self.status.layout.fit = (min(1., content_width / self._viewport_width), 15 / _REFERENCE_HEIGHT)

    def _control_prompts(self, training: bool) -> tuple[ControlPrompt, ...]:
        directions = ("move.left", "move.right")
        movement: tuple[ControlPrompt, ...]
        if all(self.controls.action_buttons(action) == DEFAULT_BINDINGS.buttons(action) for action in directions):
            movement = (ControlPrompt("Move", "A/D", StickSource.LEFT),)
        else:
            movement = tuple(ControlPrompt.from_bindings(label, self.controls.action_buttons(action))
                             for action, label in zip(directions, ("Left", "Right"), strict=True))
        jump = ControlPrompt.from_bindings("Jump", self.controls.action_buttons("jump"))
        prompts = (*movement, jump, *(_GROUNDED_PROMPTS if self.grounded else _FIGHT_PROMPTS))
        if not self.grounded and training:
            prompts = (*prompts, ControlPrompt("Reset", Key.R, Pad.BACK))
        if training and self.training_move:
            prompts = (*prompts, ControlPrompt("Practice move", Key.F4, None))
        return prompts

    def _render_prompts(self) -> None:
        prompts = self._control_prompts(self.match.mode == "training")
        controls = self.controls
        panel_width = max(1., self._viewport_width - 2 * _GUIDE_MARGIN)
        max_width_units = max(1., panel_width - 2 * _GUIDE_PADDING) * 8 / _MATCH_GUIDE_TEXT_HEIGHT
        first_lines: tuple[str, ...]
        second_lines: tuple[str, ...]
        columns = False
        if self.match.mode == "local" and self.seats is not None:
            def player_guide(name: str, identity: int | None, width: float) -> tuple[str, ...]:
                pad = controls.gamepads.get(identity) if identity is not None else None
                if identity is not None and pad is None:
                    return (f"{name} Disconnected",)
                device = "Keyboard" if identity is None else "Controller"
                return prompt_lines(controls, prompts, gamepad=pad, prefix=f"{name} {device}",
                                    max_width_units=width, separator="  ")

            first_lines = player_guide("P1", self.seats.first, max_width_units)
            second_lines = player_guide("P2", self.seats.second, max_width_units)
            column_width = (panel_width - _GUIDE_SPACING) * .5
            column_content = column_width - 2 * _GUIDE_PADDING
            if column_content >= _MIN_GUIDE_COLUMN:
                column_units = column_content * 8 / _MATCH_GUIDE_TEXT_HEIGHT
                left_lines = player_guide("P1", self.seats.first, column_units)
                right_lines = player_guide("P2", self.seats.second, column_units)

                def block_height(lines: tuple[str, ...]) -> float:
                    return prompt_line_height("\n".join(lines)) * len(lines) * _MATCH_GUIDE_TEXT_HEIGHT / 8

                stacked_height = block_height(first_lines) + block_height(second_lines) + 2 * _GUIDE_PADDING + _GUIDE_SPACING
                if max(block_height(left_lines), block_height(right_lines)) <= stacked_height:
                    first_lines, second_lines = left_lines, right_lines
                    panel_width = column_width
                    columns = True
            self.hint.label.layout.tint = _PLAYER_GUIDE
            self.rival_hint.label.layout.tint = _RIVAL_GUIDE
        else:
            first_lines = prompt_lines(controls, prompts, max_width_units=max_width_units, separator="  ")
            second_lines = ()
            self.hint.label.layout.tint = self.rival_hint.label.layout.tint = _INK
            if self.grounded and self.match.mode == "training":
                paused = self.session is not None and self.session.training_paused
                training_prompts = list(_TRAINING_PROMPTS)
                if paused:
                    training_prompts[0] = ControlPrompt("Resume", Key.F1, Pad.START)
                    training_prompts.append(_SETUP_BACK)
                second_lines = prompt_lines(controls, training_prompts, max_width_units=max_width_units, separator="  ")

        bottom = _GUIDE_MARGIN
        for index, row, lines in ((1, self.rival_hint, second_lines), (0, self.hint, first_lines)):
            panel = self.guide_panels[index]
            height = _set_prompt_lines(row, lines, _MATCH_GUIDE_TEXT_HEIGHT)
            panel.layout.visible = bool(lines)
            if lines:
                left = _GUIDE_MARGIN + index * (panel_width + _GUIDE_SPACING) if columns else _GUIDE_MARGIN
                row.label.layout.inset_x = left + _GUIDE_PADDING
                row.label.layout.inset_y = bottom + _GUIDE_PADDING
                panel.layout.inset_x = left
                panel.layout.inset_y = bottom
                panel.layout.width = panel_width
                panel.layout.height = height + 2 * _GUIDE_PADDING
                if not columns:
                    bottom += panel.layout.height + _GUIDE_SPACING
        self._resize_match_labels()
        if self.overlay.layout.visible:
            self._render_status_hint()

    def _resize_match_labels(self) -> None:
        width = self._viewport_width
        content_fraction = max(1., width - 2 * _GUIDE_MARGIN) / width
        below_bars = len(self.clock.text) * 11. > width - 246.
        self.clock.layout.inset_y = -114. if below_bars else -146.
        self.clock.layout.fit = (content_fraction, 11. / _REFERENCE_HEIGHT)
        if self.grounded and self.match.mode == "training":
            self.frame_detail.layout.inset_y = -98. if below_bars else -126.
            self.contact_detail.layout.inset_y = -86. if below_bars else -114.
            self.frame_detail.layout.fit = self.contact_detail.layout.fit = (content_fraction, 8. / _REFERENCE_HEIGHT)

    def _render_match(self) -> None:
        session = self.session
        assert session is not None
        if self.match.mode == "training":
            player = session.battle.combat.player
            self.clock.text = f"{_DUMMIES[self.match.dummy]}   Combo {player.combo_hits}   Best {session.combo_best}"
            if self.training_move:
                practice_move = player.spec.moves[self.training_move]
                self.clock.text = f"{player.spec.name}   {practice_move.name}   |   {self.clock.text}"
            if self.grounded:
                prefix = "Paused" if session.training_paused else "Running"
                text = f"{prefix}   Frame {session.training_frame}"
                move = player.move
                if move:
                    elapsed = player.attack_elapsed
                    segment = player.pose_segment
                    phase = (segment.phase.title() if segment else "Startup" if elapsed < move.startup else
                             "Active" if elapsed < move.startup + move.active else "Recovery")
                    text += f"   {move.name}   {phase} {ceil(elapsed * COMBAT_HZ)}f"
                if session.battle.combat.hitstop:
                    text += f"   Hitstop {ceil(session.battle.combat.hitstop * COMBAT_HZ)}f"
                self.frame_detail.text = text
                contact = player.last_contact
                if contact:
                    startup, active, recovery = contact.phase_frames
                    self.contact_detail.text = (f"{contact.move}   Startup {startup}f   Active {active}f   Recovery {recovery}f"
                                                f"   {contact.result.title()} {contact.advantage:+d}f")
                else:
                    self.contact_detail.text = "Red hitboxes   Blue hurtboxes" if session.battle.debug_boxes else ""
        elif session.remaining is None:
            self.clock.text = "Untimed"
        else:
            self.clock.text = str(ceil(session.remaining))
        if self.match.mode != "training" and (self.grounded or self.match.rounds_to_win > 1):
            first, second = session.round_wins["player"], session.round_wins["rival"]
            self.clock.text = f"{first}   Round {session.round_number}   {second}     {self.clock.text}"

    def _update_match(self, session: MatchSession, seconds: float) -> None:
        controls = self.controls
        mode = session.spec.mode
        battle = session.battle
        start = any(pad.pressed(Pad.START) for pad in controls.gamepads.values())
        confirm = controls.pressed(Key.ENTER)
        escape = controls.pressed(Key.ESCAPE)
        assigned = (self.seats.first, self.seats.second) if self.seats else ()
        remaining_pads = tuple(controls.gamepads[identity] for identity in assigned
                               if identity is not None and identity in controls.gamepads)
        pad_setup = (any(pad.pressed(Pad.EAST) for pad in remaining_pads) if mode == "local"
                     else controls.pressed(Pad.EAST))
        if session.result:
            if escape or pad_setup:
                self._setup()
            elif confirm or start or controls.pressed(Pad.SOUTH) or (mode == "training" and controls.pressed(Key.R, Pad.BACK)):
                self._play(battle.spec, rematch=True)
            return
        if escape:
            self._setup()
            return
        if not controls.focused:
            self.focus_paused = True
            self._prompt("Paused", "Focus this window to continue")
            return
        if mode == "local" and (self.seats is None or not self.seats.check(controls.gamepads)):
            if pad_setup:
                self._setup()
                return
            if self.seats is None and (confirm or start):
                self.seats = self._local_seats()
            if self.seats is None or not self.seats.check(controls.gamepads, confirm=confirm or start):
                if self.seats is None and self._local_seats() is not None:
                    message = "Controller ready"
                elif self._controller_is_assigned():
                    message = "Connect the assigned controller"
                else:
                    message = "Connect a controller"
                self._prompt(message, (
                    ControlPrompt("Continue", Key.ENTER, Pad.START),
                    _SETUP_BACK if remaining_pads else ControlPrompt("Setup", Key.ESCAPE, None),
                ))
            else:
                self.focus_paused = False
                self._prompt()
            return
        if self.focus_paused or start and not (self.grounded and mode == "training"):
            if self.focus_paused and pad_setup:
                self._setup()
                return
            self.focus_paused = not (self.focus_paused and (confirm or start))
            if self.focus_paused:
                self._prompt("Paused", _PAUSE_PROMPTS)
            else:
                self._prompt()
            return
        self._prompt()
        if mode == "training" and controls.pressed(Key.R, Pad.BACK):
            self._play(battle.spec, rematch=True)
            return
        advance = False
        if self.grounded and mode == "training":
            step_frame = controls.pressed(Key.F2, Pad.RIGHT_STICK)
            if session.training_paused and pad_setup and not step_frame:
                self._setup()
                return
            box_stick_up = controls.right_stick.y > .65
            if controls.pressed(Key.F3) or box_stick_up and not self._box_stick_up:
                battle.toggle_debug_boxes()
            self._box_stick_up = box_stick_up
            if start or controls.pressed(Key.F1):
                session.toggle_training_pause()
                self._render_match()
                self._render_prompts()
                return
            if step_frame:
                if not session.training_paused:
                    session.toggle_training_pause()
                    self._render_prompts()
                advance = True
        first, second = (self.seats.inputs(controls, grounded=self.grounded) if mode == "local" and self.seats
                         else (fighter_input(controls, grounded=self.grounded), None))
        if mode == "training" and self.training_move and controls.pressed(Key.F4):
            first = replace(first, practice_move=self.training_move)
            advance = session.training_paused
        if self.input_rules is not None and (not session.training_paused or advance):
            self.input_rules.advance()
            self.input_sources.input(controls, controls.mechanic_bindings.project_actions, spatial_inputs=False)
            self.rule_message.layout.visible = self.input_rules.tick < self.rule_message_until
        session.step(seconds, first, second, frame_advance=advance)
        self._render_match()
        if session.result or session.intermission:
            winner = {"player": battle.spec.player.name, "rival": battle.spec.rival.name, "draw": ""}[battle.result]
            text = f"{winner} wins" if winner else "Draw"
            if session.timed_out:
                text = "Time up   " + text
            self._prompt(text, _RESULT_PROMPTS if session.result else "Next round")

    def _setup(self) -> None:
        self.session = self.seats = None
        if self.training_move and not self.match.id and self.combat.matches:
            self.match = next(iter(self.combat.matches.values()))
            self.stage = self.combat.encounters[self.match.encounter]
        self.training_move = ""
        self._setup_stick = (0, 0)
        self._setup_stick_wait = 0.
        self.row = len(self._fields()) - 1
        self.manager.switch_to(self.setup_level)
        self._render_setup()

    def update(self, seconds: float) -> None:
        if self.session is None:
            self._update_setup(seconds)
        else:
            self._render_prompts()
            self._update_match(self.session, seconds)


def main(root: Path) -> None:
    parser = ArgumentParser(description="Play a standalone platform fighter project")
    parser.add_argument("--match", metavar="ID", help="start an authored match directly")
    parser.add_argument("--mode", choices=tuple(_MODES), help="override the match mode")
    parser.add_argument("--train-encounter", metavar="ID", help="encounter for focused move training")
    parser.add_argument("--train-fighter", metavar="ID", help="fighter to control in move training")
    parser.add_argument("--train-move", metavar="ID", help="move to practice with F4")
    parser.add_argument("--validate", action="store_true", help="validate authored combat and stage data")
    parser.add_argument("--smoke", action="store_true", help="render six frames and exit")
    parser.add_argument("--mute", action="store_true", help="disable sound")
    args = parser.parse_args()
    training_args = (args.train_encounter, args.train_fighter, args.train_move)
    training = None
    if any(value is not None for value in training_args):
        if not all(training_args) or args.mode not in (None, "training"):
            parser.error("Move training requires an encounter, fighter and move in training mode")
        training = TrainingMove(*training_args)
    try:
        audio = None if args.mute or args.validate else engine.Audio()
        game = FighterGame(root, args.match, args.mode, audio=audio, training=training)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.validate:
        return
    frames = 0

    def smoke(_: float) -> None:
        nonlocal frames
        frames += 1
        if frames == 6:
            engine.request_quit()

    engine.run(game.project.title, scene=game.manager, controls=game.controls, on_update=game.update, asset_dir=root,
               window_size=(960, 540), fixed_step=engine.FixedStep(hz=COMBAT_HZ),
               on_frame=smoke if args.smoke else None, audio=game.audio)
