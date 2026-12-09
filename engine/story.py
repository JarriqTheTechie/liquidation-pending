"""Data-authored interactions, conversations and sequences for side-view adventures."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import re
from typing import Any, cast
import unicodedata
import wave

import engine
from .control_prompts import ControlPrompt, PromptRow, prompt_text
from .geometry import Color
from .input import Controls
from .rule_assets import load_rule_rooms
from .rule_play import presentation_step, StarterRulePlay
from .sideview_battle import CombatProject
from .sideview_shooter import PickupSpec, PlayPath, ShooterProject, ShootingRoom, TargetSpec, WeaponSpec
from .starters import Course, SIDEVIEW_ADVENTURE_STARTERS
from .story_view import validate_view, validate_view_action
from .world2d import Vec2

type Record = dict[str, Any]

_ID = re.compile(r"[a-zA-Z0-9_.-]+\Z")
_VIEW_ACTIONS = frozenset({"camera", "light", "weather", "gust", "shake", "fade"})
_PUNCTUATION: dict[str, str | int | None] = {
    "’": "'", "‘": "'", "“": '"', "”": '"', "—": "-", "–": "-", "…": "...",
}


def _record(value: Any, path: str) -> Record:
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected an object")
    return value


def _list(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{path}: expected a list")
    return value


def _id(value: Any, path: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{path}: expected an ID containing letters, numbers, periods, underscores, or hyphens")
    return value


def _number(value: Any, path: str, minimum: float = -math.inf, maximum: float = math.inf) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"{path}: invalid numeric value")
    return float(value)


def _text(value: Any, path: str, limit: int) -> None:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{path}: enter between 1 and {limit} characters")
    if any(ch != "\n" and (ord(ch) < 32 or ord(ch) == 127) for ch in value):
        raise ValueError(f"{path}: contains a control character")


def _condition(row: Record, flags: set[str], path: str) -> None:
    if "flag" in row:
        if _id(row["flag"], f"{path}.flag") not in flags:
            raise ValueError(f"{path}.flag: unknown boolean Rules variable {row['flag']!r}")
        if type(row.get("value", True)) is not bool:
            raise ValueError(f"{path}.value: expected a boolean")
    elif "value" in row:
        raise ValueError(f"{path}.value: choose a flag first")


def _point(row: Record, label: str, room: Course) -> Vec2:
    return Vec2(_number(row.get("x"), f"{label}.x", 0, room.width),
                _number(row.get("y"), f"{label}.y", 0, room.height))


def _integer(value: Any, label: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{label}: enter a whole number from {minimum} to {maximum}")
    return value


def _path(value: Any, label: str) -> PlayPath:
    if value not in ("near", "far"):
        raise ValueError(f"{label}: choose the near or far path")
    return cast(PlayPath, value)


def _placed_id(row: Record, label: str, used: set[str]) -> str:
    identity = _id(row.get("id"), f"{label}.id")
    if identity in used:
        raise ValueError(f"{label}: duplicate placement ID {identity!r}")
    used.add(identity)
    return identity


def _validate_depth(value: Any, room: Course, entities: dict[str | None, Record],
                    interactions: set[str], used: set[str]) -> None:
    label = f"{room.id}.depth"
    depth = _record(value, label)
    for key in ("nearLayer", "farLayer"):
        if key in depth:
            _integer(depth[key], f"{label}.{key}", -1_000_000, 1_000_000)
    if "nearLayer" in depth and "farLayer" in depth and depth["nearLayer"] <= depth["farLayer"]:
        raise ValueError(f"{label}: the near draw layer must be above the far draw layer")
    choices = {
        "objects": {item.id for item in room.objects},
        "tiles": {name for name, entity in entities.items() if entity.get("kind") == "tile_layer"},
        "interactions": interactions,
    }
    for key, known in choices.items():
        for identity, path in _record(depth.get(key, {}), f"{label}.{key}").items():
            if identity not in known:
                raise ValueError(f"{label}.{key}: missing room entry {identity!r}")
            _path(path, f"{label}.{key}.{identity}")
    for row in _list(depth.get("crossings", []), f"{label}.crossings"):
        item = _record(row, f"{label}.crossings")
        item_id = _placed_id(item, f"{label}.crossings", used)
        prefix = f"{label}.crossings.{item_id}"
        near = _point(_record(item.get("near"), f"{prefix}.near"), f"{prefix}.near", room)
        far = _point(_record(item.get("far"), f"{prefix}.far"), f"{prefix}.far", room)
        if near == far:
            raise ValueError(f"{prefix}: place distinct endpoints")
        _number(item.get("radius", 40), f"{prefix}.radius", 1, 512)
        _number(item.get("seconds", .35), f"{prefix}.seconds", .05, 10)
        if "label" in item:
            _text(item["label"], f"{prefix}.label", 100)


def _weapon_data(value: Any) -> tuple[dict[str, WeaponSpec], str | None]:
    shooter = _record(value, "story.shooter")
    weapons = {}
    for identity, row in _record(shooter.get("weapons", {}), "story.shooter.weapons").items():
        _id(identity, "weapon ID")
        label = "weapon " + identity
        weapon = _record(row, label)
        name = weapon.get("name", identity)
        _text(name, f"{label}.name", 80)
        weapons[identity] = WeaponSpec(
            identity, name, _number(weapon.get("damage"), f"{label}.damage", .01, 100000),
            _number(weapon.get("range"), f"{label}.range", 1, 100000),
            _integer(weapon.get("magazine"), f"{label}.magazine", 1, 10000),
            _integer(weapon.get("reserve"), f"{label}.reserve", 0, 100000),
            _number(weapon.get("reloadSeconds"), f"{label}.reloadSeconds", .01, 60),
            _number(weapon.get("fireInterval", .25), f"{label}.fireInterval", 0, 60),
        )
    starting = shooter.get("startingWeapon")
    if starting is not None and _id(starting, "starting weapon") not in weapons:
        raise ValueError(f"Unknown starting weapon {starting!r}")
    return weapons, starting


def _shooting_room(value: Any, room: Course, entities: dict[str | None, Record], used: set[str]) -> ShootingRoom:
    label = f"{room.id}.shooting"
    data = _record(value, label)
    targets = []
    pickups = []
    visuals = {"player"}
    for key in ("targets", "pickups"):
        for row in _list(data.get(key, []), f"{label}.{key}"):
            item = _record(row, f"{label}.{key}")
            item_id = _placed_id(item, f"{label}.{key}", used)
            prefix = f"{label}.{key}.{item_id}"
            position = _point(item, prefix, room)
            path = _path(item["path"], f"{prefix}.path") if "path" in item else None
            entity = item.get("entity")
            if entity is not None:
                _id(entity, f"{prefix}.entity")
                if entities.get(entity, {}).get("kind") not in ("sprite", "rig") or entity in visuals:
                    raise ValueError(f"{prefix}.entity: choose an unused room sprite or rig")
                visuals.add(entity)
            if key == "targets":
                size = Vec2(_number(item.get("width"), f"{prefix}.width", 1, room.width),
                            _number(item.get("height"), f"{prefix}.height", 1, room.height))
                health = _number(item.get("health"), f"{prefix}.health", .01, 100000)
                targets.append(TargetSpec(item_id, position, size, health, path, entity))
            else:
                amount = _integer(item.get("amount"), f"{prefix}.amount", 1, 100000)
                radius = _number(item.get("radius", 32), f"{prefix}.radius", 1, 512)
                pickups.append(PickupSpec(item_id, position, amount, radius, path, entity))
    return ShootingRoom(tuple(targets), tuple(pickups))


@dataclass(frozen=True, slots=True)
class Story:
    rooms: dict[str, Record]
    conversations: dict[str, Record]
    sequences: dict[str, list[Record]]
    files: tuple[str, ...]
    combat: CombatProject
    shooter: ShooterProject = field(default_factory=ShooterProject)

    @classmethod
    def load(cls, root: Path, rooms: Mapping[str, Course]) -> Story:
        root = root.resolve()
        config = json.loads((root / "game.json").read_bytes())
        rule_path = (root / config.get("rules", "rules.json")).resolve()
        if not rule_path.is_relative_to(root):
            raise ValueError("Expected a rule sheet inside the project")
        rule_sheet = json.loads(rule_path.read_bytes()) if rule_path.exists() else {}
        return cls.read(json.loads((root / "story.json").read_bytes()), root, rooms,
                        load_rule_rooms(root, config), rule_sheet, starter=config["starter"])

    @classmethod
    def read(cls, document: Any, root: Path, rooms: Mapping[str, Course], scene_documents: Mapping[str, Record],
             rules: Record, *, starter: str = "sideview-action") -> Story:
        document = _record(document, "story.json")
        if type(document.get("version")) is not int or document["version"] != 1:
            raise ValueError("story.json: expected version 1")
        settings = _record(document.get("rooms", {}), "story rooms")
        conversations = _record(document.get("conversations", {}), "story conversations")
        sequences = _record(document.get("sequences", {}), "story sequences")
        variables = _list(rules.get("variables", []), "Rules variables")
        flags = {variable["id"] for variable in variables
                 if isinstance(variable, dict) and variable.get("type") == "bool" and isinstance(variable.get("id"), str)}
        combat = CombatProject.read(document.get("combat", {}), rooms, scene_documents, flags)
        if "shooter" in document and starter != "sideview-action":
            raise ValueError("Weapons require a Side-view Action Adventure project")
        weapons, starting_weapon = _weapon_data(document.get("shooter", {}))
        shooting_rooms: dict[str, ShootingRoom] = {}
        for name, conversation in conversations.items():
            _validate_conversation(_id(name, "conversation ID"), _record(conversation, name), flags)
        files = {"story.json"}
        for label, name in combat.sounds:
            files.add(_sound_path(root, name, label))
        validated: dict[str, list[Record]] = {}
        for name, actions in sequences.items():
            path = f"sequence {name}"
            validated[_id(name, "sequence ID")] = [
                _validate_action(_record(step, path), f"{path}, step {index + 1}", root, conversations, files, combat)
                for index, step in enumerate(_list(actions, path))
            ]
            if not validated[name]:
                raise ValueError(f"{path}: add at least one action")

        def check_sequence(sequence: str, room: str, path: str) -> None:
            if sequence not in validated:
                raise ValueError(f"{path}: missing sequence {sequence!r}")
            actors = {row.get("name"): row for row in scene_documents[room].get("world2d", {}).get("entities", [])}
            for index, step in enumerate(validated[sequence]):
                scope = f"{path}, sequence {sequence}, step {index + 1}"
                if step["kind"] in _VIEW_ACTIONS:
                    validate_view_action(step, settings.get(room, {}), scope)
                if step["kind"] in ("animation", "move"):
                    actor = actors.get(step["target"], {})
                    if actor.get("kind") not in ("sprite", "rig", "transform"):
                        raise ValueError(f"{scope}: target {step['target']!r} is not a room actor")
                    if step["kind"] == "animation" and step["clip"] not in actor.get("clips", ()):
                        raise ValueError(f"{scope}: {step['target']} has no {step['clip']} clip")

        for room, data in settings.items():
            if room not in rooms:
                raise ValueError(f"story room {room!r}: no matching project room")
            data = _record(data, f"story room {room}")
            if type(data.get("jump", False)) is not bool:
                raise ValueError(f"story room {room}.jump: expected a boolean")
            entities = {entry.get("name"): entry for entry in scene_documents[room].get("world2d", {}).get("entities", [])}
            validate_view(data, f"story room {room}", {key for key, entry in entities.items()
                                                       if isinstance(key, str) and entry.get("kind") == "sprite"},
                          room_size=Vec2(rooms[room].width, rooms[room].height))
            seen: set[str] = set()
            for item in _list(data.get("interactions", []), f"{room}.interactions"):
                item = _record(item, f"{room}.interactions")
                name = _id(item.get("id"), f"{room}.interactions.id")
                path = f"{room}/{name}"
                if name in seen:
                    raise ValueError(f"{path}: duplicate interaction")
                seen.add(name)
                _number(item.get("x"), f"{path}.x", 0, rooms[room].width)
                _number(item.get("y"), f"{path}.y", 0, rooms[room].height)
                _number(item.get("radius", 40), f"{path}.radius", 1, 512)
                _condition(item, flags, path)
                if "label" in item:
                    _text(item["label"], f"{path}.label", 100)
                if item.get("target") is not None and (
                    not isinstance(item["target"], str) or item["target"] not in entities
                ):
                    raise ValueError(f"{path}.target: choose an entity in this room")
                conversation, sequence = item.get("conversation"), item.get("sequence")
                if conversation is not None and _id(conversation, f"{path}.conversation") not in conversations:
                    raise ValueError(f"{path}: missing conversation {conversation!r}")
                if (conversation is None) == (sequence is None):
                    raise ValueError(f"{path}: choose one conversation or sequence")
                if sequence is not None:
                    check_sequence(_id(sequence, f"{path}.sequence"), room, path)
            course = rooms[room]
            used = {item.id for item in course.objects} | seen | {name for name in entities if name is not None}
            if "depth" in data:
                if starter not in SIDEVIEW_ADVENTURE_STARTERS:
                    raise ValueError(f"{room}: path crossings require a Side-view Adventure project")
                _validate_depth(data["depth"], course, entities, seen, used)
            if "shooting" in data:
                if starter != "sideview-action":
                    raise ValueError(f"{room}: targets and ammo require a Side-view Action Adventure project")
                shooting_rooms[room] = _shooting_room(data["shooting"], course, entities, used)
        for rule in rules.get("rules", ()):
            if not isinstance(rule, dict) or not rule.get("enabled", True):
                continue
            for action in (*rule.get("then", ()), *rule.get("else", ())):
                if not isinstance(action, dict):
                    continue
                scope = f"Rule {rule.get('id', '')}"
                if action.get("type") == "sequence.play":
                    when = rule.get("when", {})
                    sources = [when["source"]] if when.get("source") else when.get("sources", ())
                    active_rooms = {rule["room"]} if rule.get("room") else {ref.split("/", 1)[0] for ref in sources} or rooms
                    for room in active_rooms:
                        if room not in rooms:
                            raise ValueError(f"{scope}: missing room {room!r}")
                        check_sequence(_id(action.get("target"), scope), room, f"{scope} in {room}")
                if not {"type", "target", "value"} <= action.keys():
                    continue
                presentation = presentation_step(action)
                if presentation is None:
                    continue
                if presentation["room"] not in rooms:
                    raise ValueError(f"{scope}: missing room {presentation['room']!r}")
                validate_view_action(presentation, settings.get(presentation["room"], {}), scope)
        return cls(settings, conversations, validated, tuple(sorted(files)), combat,
                   ShooterProject(weapons, starting_weapon, shooting_rooms))


def _validate_conversation(name: str, conversation: Record, flags: set[str]) -> None:
    path = f"conversation {name}"
    nodes = _record(conversation.get("nodes"), f"{path}.nodes")
    start = _id(conversation.get("start"), f"{path}.start")
    if start not in nodes:
        raise ValueError(f"{path}: missing starting node {start!r}")
    edges: dict[str, set[str]] = {}
    terminal: set[str] = set()
    choice_ids: set[str] = set()
    for key, node in nodes.items():
        _id(key, f"{path}.node ID")
        location = f"{path}/{key}"
        node = _record(node, location)
        _text(node.get("speaker"), f"{location}.speaker", 60)
        _text(node.get("text"), f"{location}.text", 640)
        choices = _list(node.get("choices", []), f"{location}.choices")
        if len(choices) > 4:
            raise ValueError(f"{location}: use at most four choices")
        for choice in choices:
            choice = _record(choice, f"{location}.choice")
            identity = _id(choice.get("id"), f"{location}.choice ID")
            if identity in choice_ids:
                raise ValueError(f"{location}: duplicate choice ID {identity!r}")
            choice_ids.add(identity)
            _text(choice.get("text"), f"{location}/{identity}.text", 100)
            _condition(choice, flags, f"{location}/{identity}")
        guaranteed_choice = any("flag" not in choice for choice in choices)
        if choices and not guaranteed_choice and "next" not in node:
            raise ValueError(f"{location}: add a fallback for when all choices are hidden")
        options = [choice.get("next") for choice in choices]
        if not guaranteed_choice:
            options.append(node.get("next"))
        destinations: set[str] = set()
        for dest in options:
            if dest is None:
                terminal.add(key)
            else:
                dest = _id(dest, f"{location}.next")
                if dest not in nodes:
                    raise ValueError(f"{location}: missing next node {dest!r}")
                destinations.add(dest)
        if guaranteed_choice and node.get("next") is not None and _id(node["next"], f"{location}.next") not in nodes:
            raise ValueError(f"{location}: missing fallback node {node['next']!r}")
        edges[key] = destinations
    reachable, remaining = set(), [start]
    while remaining:
        key = remaining.pop()
        if key not in reachable:
            reachable.add(key)
            remaining.extend(edges[key])
    while True:
        able_to_close = terminal | {key for key, links in edges.items() if links & terminal}
        if able_to_close == terminal:
            break
        terminal = able_to_close
    if stranded := reachable - terminal:
        raise ValueError(f"{path}/{min(stranded)}: this reachable branch cannot end")


def _validate_action(step: Record, path: str, root: Path, conversations: Record, files: set[str],
                     combat: CombatProject) -> Record:
    kind = _id(step.get("kind"), f"{path}.kind")
    if "seconds" in step:
        _number(step["seconds"], f"{path}.seconds", 0, 60)
    if kind in _VIEW_ACTIONS:
        return step
    if kind == "wait":
        _number(step.get("seconds"), f"{path}.seconds", 0, 60)
    elif kind == "dialogue":
        if _id(step.get("target"), f"{path}.target") not in conversations:
            raise ValueError(f"{path}: missing conversation {step['target']!r}")
    elif kind == "battle":
        target = _id(step.get("target"), f"{path}.target")
        if target not in combat.encounters:
            raise ValueError(f"{path}: missing encounter {target!r}")
    elif kind == "move":
        _text(step.get("target"), f"{path}.target", 128)
        _number(step.get("x"), f"{path}.x")
        _number(step.get("y"), f"{path}.y")
    elif kind == "animation":
        _text(step.get("target"), f"{path}.target", 128)
        _text(step.get("clip"), f"{path}.clip", 128)
    elif kind == "sound":
        files.add(_sound_path(root, step.get("target"), path))
    else:
        raise ValueError(f"{path}: unknown sequence action {kind!r}")
    return step


def _sound_path(root: Path, name: Any, label: str) -> str:
    _text(name, label, 512)
    relative = Path(name)
    root = root.resolve()
    absolute = (root / relative).resolve()
    if relative.anchor or relative.suffix.lower() != ".wav" or not absolute.is_relative_to(root) or any(
        part.lower() in ("..", ".studio") for part in relative.parts
    ):
        raise ValueError(f"{label}: choose a project-relative WAV")
    try:
        with wave.open(str(absolute), "rb") as audio:
            if audio.getnframes() < 1:
                raise ValueError(f"{label}: WAV does not contain audio frames")
    except (OSError, wave.Error, EOFError) as error:
        raise ValueError(f"{label}: could not load WAV {relative}") from error
    return relative.as_posix()


def dialogue_text(value: str) -> str:
    """Convert authored text for the runtime's built-in bitmap font."""
    value = value.translate(str.maketrans(_PUNCTUATION))
    return "".join(ch if ch == "\n" or 32 <= ord(ch) <= 126 else "?"
                   for ch in unicodedata.normalize("NFKD", value) if not unicodedata.combining(ch))


class StoryPlayer:
    """Run one conversation or sequence against the active room and Rules session."""

    def __init__(self, story: Story, rules: StarterRulePlay, dispatch: Callable[[Record], None],
                 checkpoint: Callable[[], None]) -> None:
        self.story, self.rules, self.dispatch, self.checkpoint = story, rules, dispatch, checkpoint
        self.room = ""
        self._conversation = self._node = self._source = self._sequence = ""
        self._steps: list[Record] = []
        self._index = self._selected = 0
        self._remaining = 0.
        self._choices: list[Record] = []
        self._has_chosen = False
        self._viewport_size = (0, 0)
        self._controls = Controls()

    @property
    def blocked(self) -> bool:
        return bool(self._conversation or self._sequence)

    @property
    def input_context(self) -> str:
        if self._conversation:
            return "dialogue"
        return "sequence" if self._sequence else "gameplay"

    def open(self, room: str, scene: engine.Scene) -> None:
        self.room = room
        self._conversation = self._node = self._source = self._sequence = ""
        self._remaining = 0.
        self.scene = scene
        self._panel = engine.FilledRect(layout=engine.ScreenLayout(
            anchor=engine.Anchor.BOTTOM_LEFT, tint=Color(.055, .081, .12), opacity=.97, visible=False))
        self._speaker = engine.Label("", layout=engine.ScreenLayout(
            anchor=engine.Anchor.BOTTOM_LEFT, tint=Color(.96, .76, .45), visible=False))
        self._body = engine.Label("", layout=engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT, visible=False))
        self._options = [engine.Label("", layout=engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT, visible=False))
                         for _ in range(4)]
        self._overlays: tuple[engine.FilledRect | engine.Label, ...] = (
            self._panel, self._speaker, self._body, *self._options)
        for overlay in self._overlays:
            scene.add(overlay)
        self._guide = PromptRow(scene, engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT, visible=False))
        self._overlays += (self._guide.label,)
        self._viewport_size = (0, 0)

    def _allowed(self, row: Record) -> bool:
        flag = row.get("flag")
        return flag is None or self.rules.runtime.operand({"kind": "variable", "key": flag},
                                                          {"room": self.room}) is row.get("value", True)

    def interaction_at(self, position: Vec2) -> Record | None:
        nearest = None
        distance = math.inf
        for item in self.story.rooms.get(self.room, {}).get("interactions", ()):
            owner = item.get("target") or item["id"]
            if (not self._allowed(item) or not self.rules.visible(owner)
                    or not self.rules.in_scope(item["id"], interaction=True)
                    or not self.rules.in_scope(owner)):
                continue
            actual = math.hypot(item["x"] - position.x, item["y"] - position.y)
            if actual <= item.get("radius", 40) and actual < distance:
                nearest, distance = item, actual
        return nearest

    def near(self, position: Vec2) -> str:
        item = self.interaction_at(position)
        return "" if item is None else str(item.get("label") or item["id"].replace("-", " "))

    def interact(self, position: Vec2) -> bool:
        if self.blocked or (item := self.interaction_at(position)) is None:
            return False
        source = item.get("target") or item["id"]
        if conversation := item.get("conversation"):
            self._source = source
            self._start_dialogue(conversation)
            return True
        return self.play_sequence(item["sequence"], source)

    def play_sequence(self, sequence: str, source: str) -> bool:
        if self.blocked:
            return False
        self._source, self._sequence = source, sequence
        self._steps = self.story.sequences[sequence]
        self._index = 0
        self._remaining = 0.
        self._emit("cutscene.started", sequence)
        return True

    def _emit(self, event: str, identity: str, *, node: str = "") -> None:
        if self.rules.runtime.event_available(event):
            self.rules.emit(event, self._source, id=identity, **({"node": node} if node else {}))

    def _start_dialogue(self, conversation: str) -> None:
        self._conversation = conversation
        self._has_chosen = False
        self._emit("conversation.started", conversation)
        self._show(self.story.conversations[conversation]["start"])

    def _end_dialogue(self, *, completed: bool) -> None:
        finished = self._conversation
        self._conversation = self._node = ""
        for overlay in self._overlays:
            overlay.layout.visible = False
        self._emit("conversation.ended", finished)
        if (completed or self._has_chosen) and not self._sequence:
            self.checkpoint()

    def _show(self, node: str | None) -> None:
        if node is None:
            self._end_dialogue(completed=True)
            return
        self._node = node
        self._selected = 0
        current = self.story.conversations[self._conversation]["nodes"][node]
        self._emit("dialogue.shown", self._conversation, node=node)
        self._choices = [choice for choice in current.get("choices", ()) if self._allowed(choice)]
        for choice in self._choices:
            self._emit("choice.offered", choice["id"], node=node)
        self._present()

    def _guide_text(self) -> str:
        node = self.story.conversations[self._conversation]["nodes"][self._node]
        suffix = "Confirm" if self._choices else "Continue" if node.get("next") else "Close"
        prompts = [ControlPrompt.action(suffix, self._controls, "dialogue.advance")]
        if self._choices:
            prompts[:0] = [ControlPrompt.action("Previous", self._controls, "dialogue.up"),
                           ControlPrompt.action("Next", self._controls, "dialogue.down")]
        if not self._sequence and (self._choices or node.get("next")):
            prompts.append(ControlPrompt.action("Back", self._controls, "dialogue.dismiss"))
        return prompt_text(self._controls, prompts)

    def _present(self) -> None:
        width, height = self.scene.viewport.drawable_size or self.scene.viewport.window_size
        self._viewport_size = (width, height)
        # Size in drawable pixels so narrow windows wrap long lines while all choices remain visible.
        margin = min(30, width // 32, height // 16)
        font_scale = min(3., max(1., height / 320.))
        panel_width = min(int(450 * font_scale), width - 2 * margin)
        inset = (width - panel_width) // 2
        columns = max(12, int((panel_width - 2 * margin) / (8 * font_scale)))
        current = self.story.conversations[self._conversation]["nodes"][self._node]
        self._speaker.text = dialogue_text(current["speaker"])
        self._body.text = dialogue_text(current["text"])
        entries = [("> " if index == self._selected else "  ") + dialogue_text(choice["text"])
                   for index, choice in enumerate(self._choices)]
        self._guide.text(self._guide_text())
        visible = [self._speaker, self._body, *self._options[:len(entries)], self._guide.label]
        for option, entry in zip(self._options, entries):
            option.text = entry
        for label in self._options[len(entries):]:
            label.layout.visible = False
        lines_height = 0.
        for label in visible:
            label.wrap_width = columns * 8
            label.layout.width = None
            lines_height += label.rectangle(width, height)[3] + 6
        scale = min(font_scale, max(1, panel_width - 2 * margin) / (columns * 8),
                    max(1, height - 2 * margin) / (lines_height + 13))
        offset = margin + 9 * scale
        for label in reversed(visible):
            label.layout.width = columns * 8 * scale
            label.layout.inset_x = inset + margin
            label.layout.inset_y = offset
            label.layout.visible = True
            offset += label.rectangle(width, height)[3] + 6 * scale
        self._panel.layout.inset_x = inset
        self._panel.layout.inset_y = margin
        self._panel.layout.width = panel_width
        self._panel.layout.height = offset - margin + 4 * scale
        self._panel.layout.visible = True

    def step(self, seconds: float, controls: Controls) -> bool:
        self._controls = controls
        if not self.blocked:
            return False
        if self._conversation:
            if not self._sequence and controls.action_pressed("dialogue.dismiss"):
                self._end_dialogue(completed=False)
                return True
            size = self.scene.viewport.drawable_size or self.scene.viewport.window_size
            direction = int(controls.action_pressed("dialogue.down")) - int(controls.action_pressed("dialogue.up"))
            if direction and self._choices:
                self._selected = (self._selected + direction) % len(self._choices)
                self._present()
            elif size != self._viewport_size or self._guide_text() != self._guide.label.text:
                self._present()
            if controls.action_pressed("dialogue.advance"):
                current = self.story.conversations[self._conversation]["nodes"][self._node]
                if self._choices:
                    current = self._choices[self._selected]
                    self._has_chosen = True
                    self._emit("choice.selected", current["id"], node=self._node)
                self._emit("dialogue.advanced", self._conversation, node=self._node)
                self._show(current.get("next"))
            return True
        self._remaining = max(0., self._remaining - seconds)
        while self._remaining == 0. and self._index < len(self._steps):
            action = self._steps[self._index]
            self._index += 1
            if action["kind"] == "dialogue":
                self._start_dialogue(action["target"])
                return True
            if action["kind"] == "battle":
                self.dispatch(action)
                return True
            if action["kind"] != "wait":
                self.dispatch(action)
            self._remaining = float(action.get("seconds", .5 if action["kind"] in ("gust", "shake") else 0.))
        if self._remaining == 0. and self._index == len(self._steps):
            finished = self._sequence
            self._sequence = ""
            self.dispatch({"kind": "camera", "target": "", "release": True})
            self._emit("cutscene.finished", finished)
            self.checkpoint()
        return True
