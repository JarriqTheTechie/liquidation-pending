"""Validate authored rules as data, including inactive drafts, without importing project code."""

from collections.abc import Mapping
from math import isfinite
from pathlib import PurePosixPath
import re
from typing import Any

from .rule_catalog import MOVEMENT_ABILITIES, Record, VALUE_TYPES, action_catalog, catalog


def empty_rules() -> Record:
    return {
        "version": 1,
        "groups": [],
        "variables": [],
        "rules": [],
        "initial": {"doors": {}},
        "hooks": [],
        "capabilities": [],
        "persistence": "session",
    }


def value_matches(value: Any, kind: str) -> bool:
    if kind == "bool":
        return isinstance(value, bool)
    if kind == "int":
        return type(value) is int
    if kind == "number":
        return type(value) in (int, float) and isfinite(value)
    if kind in ("string", "object"):
        return isinstance(value, str) and (kind == "string" or bool(value.strip()))
    return kind == "scalar" and (isinstance(value, (bool, str)) or value_matches(value, "number"))


def room_objects(rooms: Mapping[str, Any] | None, starter: str = "depot") -> dict[str, Record]:
    result: dict[str, Record] = {}
    for room, level in (rooms or {}).items():
        if starter != "empty-2d":
            actor = "courier" if starter == "bellhop" else "player"
            result[f"{room}/{actor}"] = dict(id=actor, kind="actor")
        for row in level.get("world2d", {}).get("entities", []):
            if row.get("name"):
                result[f"{room}/{row['name']}"] = row
        for row in level.get("objects", []):
            if row.get("id"):
                result[f"{room}/{row['id']}"] = row
        mechanics = level.get("mechanics", {})
        if isinstance(mechanics, Mapping):
            player = mechanics.get("player", {})
            for key, kind in (("props", "prop"), ("enemies", "enemy"), ("objects", "room-object"),
                              ("sockets", "socket"), ("surfaces", "surface"), ("features", "feature"),
                              ("powerUps", "power-up"), ("stages", "stage")):
                rows = player.get(key, []) if key == "powerUps" and isinstance(player, Mapping) else mechanics.get(key, [])
                for row in rows if isinstance(rows, list) else ():
                    if isinstance(row, Mapping) and isinstance(identity := row.get("id"), str) and identity:
                        result.setdefault(f"{room}/{identity}", dict(id=identity, kind=kind))
                        if key == "stages" and row.get("kind") == "local-coop":
                            result.setdefault(f"{room}/player-two", dict(id="player-two", kind="actor"))
    return result


def _valid_id(key: Any) -> bool:
    return (
        isinstance(key, str) and bool(key.strip()) and len(key) <= 200 and not any(ord(c) < 32 for c in key)
    )


class _Check:
    def __init__(self, document: Record, rooms: Mapping[str, Any] | None, starter: str, sequences=None) -> None:
        self.doc = document
        self.rooms = rooms
        self.sequences = sequences
        self.objects = room_objects(rooms, starter)
        self.trigger_owners: set[str] = set()
        for room, level in (rooms or {}).items():
            world = level.get("world2d", {})
            sensors = {shape.get("entity") for shape in world.get("colliders", []) if shape.get("sensor")}
            for index, entity in enumerate(world.get("entities", []), start=len(level.get("models", []))):
                if entity.get("name") and entity.get("scene_index", index) in sensors:
                    self.trigger_owners.add(f"{room}/{entity['name']}")
        self.starter = starter
        self.errors: list[Record] = []
        self.rule = ""
        self.severity = "error"
        self.variables: dict[str, Record] = {}
        self.events: dict[str, Record] = {}
        self.hooks: dict[str, Record] = {}
        self.actions = {a["id"]: a for a in action_catalog(starter=starter)}

    def problem(self, path: str, message: str, severity: str | None = None) -> None:
        self.errors.append(
            dict(severity=severity or self.severity, path=path, ruleId=self.rule, message=message)
        )

    def records(self, key: str) -> dict[str, Record]:
        rows = self.doc.get(key, [])
        found: dict[str, Record] = {}
        if not isinstance(rows, list):
            self.problem(key, "Expected an ordered list.")
            return found
        for i, row in enumerate(rows):
            if not isinstance(row, dict) or not _valid_id(row.get("id")):
                self.problem(f"{key}[{i}].id", "Supply a stable nonempty ID.")
            elif row["id"] in found:
                self.problem(f"{key}[{i}].id", "Duplicate ID: " + row["id"])
            else:
                found[row["id"]] = row
        return found

    def ref(self, ref: Any, path: str, kinds: tuple[str, ...] = ()) -> None:
        if not isinstance(ref, str) or "/" not in ref or not all(ref.split("/", 1)):
            self.problem(path, "Use a room-qualified object ID.")
        elif self.rooms is not None:
            obj = self.objects.get(ref)
            if obj is None:
                self.problem(path, "Missing object: " + ref)
            elif kinds and obj.get("kind") not in kinds:
                self.problem(path, f"{ref} must be one of: {', '.join(kinds)}")

    def event_source(self, event: Any, source: Any, path: str) -> None:
        self.ref(source, path)
        if (event in ("trigger.entered", "trigger.exited") and isinstance(source, str)
                and source in self.objects and source not in self.trigger_owners):
            self.problem(path, f"Add a trigger collider to {source} or choose an object that owns one.")

    def operand(self, spec: Any, path: str, event: Record) -> str:
        if not isinstance(spec, dict):
            self.problem(path, "Choose a typed operand.")
            return "unknown"
        kind, key = spec.get("kind"), spec.get("key", "")
        if kind == "literal":
            val = spec.get("value")
            for typ in ("bool", "int", "number", "string"):
                if value_matches(val, typ):
                    return typ
            self.problem(path, "Use a text, number or boolean literal.")
        elif kind == "collected":
            sources = spec.get("sources", [])
            if not isinstance(sources, list):
                self.problem(path, "Provide a list of pickup references.")
            else:
                for i, source in enumerate(sources):
                    self.ref(source, f"{path}.sources[{i}]", ("chime", "pickup"))
            return "int"
        elif kind in (
            "variable",
            "field",
            "inventory",
            "objective",
            "timer",
            "door",
            "enabled",
            "switch",
            "tag",
        ):
            if not _valid_id(key):
                self.problem(path + ".key", "Choose a key.")
            elif kind == "variable":
                if key not in self.variables:
                    self.problem(path, "Missing variable: " + key)
                else:
                    return str(self.variables[key].get("type"))
            elif kind == "field":
                types = {
                    "source": "object",
                    "room": "string",
                    "event": "string",
                    "tick": "int",
                    **event.get("payload", {}),
                }
                if key not in types:
                    self.problem(path, f"Unknown event field: {key}")
                return str(types.get(key, "unknown"))
            elif kind in ("door", "enabled", "switch"):
                self.ref(key, path + ".key", ("door",) if kind == "door" else ())
            return {
                "inventory": "int",
                "timer": "int",
                "objective": "string",
                "switch": "bool",
                "enabled": "bool",
                "door": "bool",
                "tag": "bool",
            }.get(kind, "unknown")
        else:
            self.problem(path, "Unknown operand kind.")
        return "unknown"

    def condition(self, clause: Any, path: str, event: Record, depth: int = 0) -> None:
        if depth > 16 or not isinstance(clause, dict):
            self.problem(path, "Expected a condition with at most 16 nested levels.")
            return
        op = clause.get("op")
        if op in ("all", "any", "not"):
            children = clause.get("conditions")
            if not isinstance(children, list) or (op == "not" and len(children) != 1):
                self.problem(path, "Not takes one condition; All and Any take a list.")
            else:
                for i, child in enumerate(children):
                    self.condition(child, f"{path}.conditions[{i}]", event, depth + 1)
        elif op in ("eq", "ne", "lt", "lte", "gt", "gte"):
            a = self.operand(clause.get("left"), path + ".left", event)
            b = self.operand(clause.get("right"), path + ".right", event)
            numeric = a in ("number", "int") and b in ("number", "int")
            if "unknown" not in (a, b) and "scalar" not in (a, b):
                compatible = a == b or numeric or {a, b} == {"string", "object"}
                if not compatible or (op not in ("eq", "ne") and not numeric):
                    self.problem(path, f"Incompatible comparison: {a} {op} {b}.")
        else:
            self.problem(path, "Unknown condition operator.")

    def abilities(self, values: Any, path: str) -> None:
        if not isinstance(values, dict):
            self.problem(path, "Expected a map of movement ability names to booleans.")
            return
        for name, value in values.items():
            if name not in MOVEMENT_ABILITIES or type(value) is not bool:
                self.problem(f"{path}.{name}", "Choose sprint or dodge and a boolean state.")

    def action(self, act: Any, path: str) -> None:
        if (
            not isinstance(act, dict)
            or not isinstance(act.get("type"), str)
            or act["type"] not in self.actions
        ):
            self.problem(path, "Choose a registered action.")
            return
        op, target = act["type"], act.get("target", "")
        target_type, value_type = self.actions[op]["target"], self.actions[op]["value"]
        if target_type and not _valid_id(target):
            self.problem(path + ".target", f"Choose a {target_type}.")
            return
        if target_type == "variable":
            var = self.variables.get(target)
            if var is None:
                self.problem(path + ".target", "Missing variable: " + target)
            elif op.startswith("flag.") and var.get("type") != "bool":
                self.problem(path, "Flags require a boolean variable.")
            elif op == "variable.add" and var.get("type") not in ("int", "number"):
                self.problem(path, "Addition requires a numeric variable.")
            elif op != "hud.variable":
                value_type = var.get("type", "scalar") if op in ("variable.set", "variable.add") else ""
        elif target_type == "ability" and target not in MOVEMENT_ABILITIES:
            self.problem(path + ".target", "Choose sprint or dodge.")
        elif target_type in ("door", "object", "switch", "sprite"):
            kinds = ("sprite", "rig") if target_type == "sprite" and op != "sprite.fade" else (target_type,)
            self.ref(target, path + ".target", kinds if target_type != "object" else ())
            if (
                op == "clip.play"
                and target in self.objects
                and (self.objects[target].get("kind") != "rig" or "clips" in self.objects[target])
                and act.get("value") not in self.objects[target].get("clips", {})
            ):
                self.problem(path + ".value", "Clip does not exist on the target animation.")
        elif target_type == "sequence" and self.sequences is not None and target not in self.sequences:
            self.problem(path + ".target", f"Missing sequence {target!r}.")
        elif target_type == "sound":
            p = PurePosixPath(target.replace("\\", "/"))
            if (
                p.is_absolute()
                or ".." in p.parts
                or ":" in target
                or p.suffix.lower() != ".wav"
                or ".studio" in p.parts
            ):
                self.problem(path + ".target", "Choose a project-relative runtime WAV.")
        elif target_type == "room" and self.rooms is not None and target not in self.rooms:
            self.problem(path + ".target", "Choose a room in the project.")
        elif target_type == "light":
            room, sep, local = target.partition("/")
            if not sep or not local or (self.rooms is not None and room not in self.rooms):
                self.problem(path + ".target", "Use the room/light ID.")
        elif target_type in ("hook", "event"):
            spec = self.hooks.get(target) if target_type == "hook" else self.events.get(target)
            if (
                not spec
                or (target_type == "hook" and spec.get("kind") != "action")
                or not spec.get("available", True)
            ):
                self.problem(path + ".target", "This hook or event is unavailable.")
            elif target_type == "event" and target not in self.hooks:
                self.problem(path, "Only game-declared custom events can be emitted as actions.")
            else:
                issue = payload_problem(
                    act.get("data", {}), spec.get("payload", {}), list(spec.get("payload", {}))
                )
                if issue:
                    self.problem(path + ".data", issue)
        if value_type and not value_matches(act.get("value"), value_type):
            self.problem(path + ".value", "Expected " + value_type + ".")
        elif op in ("sprite.fade", "light.set", "weather.rain", "wind.gust", "prop.shake"):
            minimum, maximum = {"sprite.fade": (0, 1), "light.set": (0, 1), "weather.rain": (0, 1), "wind.gust": (-4, 4),
                                "prop.shake": (0, 90)}[op]
            if not minimum <= act["value"] <= maximum:
                self.problem(path + ".value", f"Choose a value from {minimum} to {maximum}.")
        elif (
            op in ("inventory.add", "inventory.remove", "inventory.use", "timer.start", "objective.advance",
                   "player.heal", "player.restore_stamina", "player.restore_shield")
            and act["value"] <= 0
        ):
            self.problem(path + ".value", "Choose a positive quantity.")
        if op == "sprite.fade":
            data = act.get("data", {})
            if not isinstance(data, dict):
                self.problem(path + ".data", "Expected fade options.")
            else:
                seconds = data.get("seconds", .2)
                if not value_matches(seconds, "number") or seconds < 0:
                    self.problem(path + ".data.seconds", "Choose a nonnegative fade duration in seconds.")
                if "abovePlayer" in data and type(data["abovePlayer"]) is not bool:
                    self.problem(path + ".data.abovePlayer", "Choose whether to draw above the player.")
        if "repeat" in act and type(act["repeat"]) is not bool:
            self.problem(path + ".repeat", "Choose a boolean repeat setting.")
        if "ticks" in act and (type(act["ticks"]) is not int or act["ticks"] <= 0):
            self.problem(path + ".ticks", "A logical duration is a positive number of ticks.")

    def run(self) -> list[Record]:
        if self.doc.get("version") != 1 or type(self.doc.get("version")) is not int:
            self.problem("version", "Expected rule document version 1.")
        if self.doc.get("persistence", "session") not in ("session", "checkpoint"):
            self.problem("persistence", "Choose session or checkpoint persistence.")
        caps = self.doc.get("capabilities", [])
        if not isinstance(caps, list) or not all(isinstance(c, str) for c in caps):
            self.problem("capabilities", "Expected capability IDs.")
            caps = []
        self.hooks = self.records("hooks")
        for key, hook in self.hooks.items():
            if not re.fullmatch(r"custom\.[a-zA-Z][a-zA-Z0-9_.-]*", key) or hook.get("kind") not in (
                "event",
                "action",
            ):
                self.problem("hooks." + key, "Declare a custom.* event or action.")
            fields = hook.get("payload", {})
            if not isinstance(fields, dict) or any(
                not _valid_id(k) or v not in VALUE_TYPES for k, v in fields.items()
            ):
                self.problem("hooks." + key + ".payload", "Use named typed fields.")
        self.events = {
            e["id"]: e
            for e in catalog(
                self.starter, caps, self.hooks.values(), persistence=self.doc.get("persistence", "session")
            )
        }
        aliases = self.doc.get("aliases", {})
        if not isinstance(aliases, dict):
            self.problem("aliases", "Expected room-qualified old and new object IDs.")
        else:
            for old in aliases:
                chain: set[str] = set()
                target = old
                while isinstance(target, str) and target in aliases and target not in chain:
                    chain.add(target)
                    target = aliases[target]
                if not isinstance(target, str) or target in chain:
                    self.problem(
                        "aliases." + str(old), "Object rename chain contains a cycle or invalid target."
                    )
                else:
                    self.ref(target, "aliases." + str(old))
        groups = self.records("groups")
        self.variables = self.records("variables")
        for key, v in self.variables.items():
            if v.get("type") not in VALUE_TYPES[:-1] or not value_matches(
                v.get("default"), v.get("type", "")
            ):
                self.problem("variables." + key, "The default must match the variable type.")
            if v.get("scope", "project") not in ("project", "room"):
                self.problem("variables." + key + ".scope", "Choose project or room scope.")
        initial = self.doc.get("initial", {})
        if not isinstance(initial, dict):
            self.problem("initial", "Expected a map of initial state.")
        else:
            self.abilities(initial.get("abilities", {}), "initial.abilities")
            for key, kinds in (("doors", ("door",)), ("enabled", ()), ("switches", ("switch",))):
                values = initial.get(key, {})
                if not isinstance(values, dict):
                    self.problem("initial." + key, "Expected object references with boolean values.")
                    continue
                for obj, v in values.items():
                    self.ref(obj, "initial." + key + "." + str(obj), kinds)
                    if type(v) is not bool:
                        self.problem("initial." + key + "." + str(obj), "Expected a boolean state.")
        self.records("rules")
        writes: dict[tuple[str, str, str, str], tuple[str, Any]] = {}
        for i, rule in enumerate(
            self.doc.get("rules", []) if isinstance(self.doc.get("rules", []), list) else []
        ):
            if not isinstance(rule, dict):
                continue
            self.rule = str(rule.get("id", ""))
            self.severity = "warning" if rule.get("enabled") is False else "error"
            path = f"rules[{i}]"
            if not _valid_id(rule.get("name")):
                self.problem(path + ".name", "Name this rule.")
            if type(rule.get("enabled", True)) is not bool or rule.get("policy", "every") not in (
                "every",
                "visit",
                "run",
            ):
                self.problem(path, "Expected a boolean enabled state and a known firing policy.")
            if rule.get("group") and rule["group"] not in groups:
                self.problem(path + ".group", "Group does not exist.")
            if self.rooms is not None and rule.get("room") and rule["room"] not in self.rooms:
                self.problem(path + ".room", "Room does not exist.")
            when = rule.get("when", {})
            if not isinstance(when, dict):
                self.problem(path + ".when", "Choose an event.")
                when = {}
            name = when.get("event")
            event = self.events.get(str(name), {})
            if not event or not event.get("available"):
                self.problem(path + ".when.event", f"Unavailable event {name!r} for this project.")
            if when.get("source"):
                self.event_source(name, when["source"], path + ".when.source")
            sources = when.get("sources", [])
            if not isinstance(sources, list):
                self.problem(path + ".when.sources", "Choose a list of objects.")
            else:
                for j, source in enumerate(sources):
                    self.event_source(name, source, f"{path}.when.sources[{j}]")
            filters = when.get("filters", {})
            if not isinstance(filters, dict):
                self.problem(path + ".when.filters", "Expected typed field filters.")
            else:
                for key, value in filters.items():
                    kind = event.get("payload", {}).get(key)
                    if not kind or not value_matches(value, kind):
                        self.problem(
                            path + ".when.filters." + key, "Unknown or incorrectly typed event filter."
                        )
            if name == "interval.elapsed" and (
                type(when.get("ticks", 1)) is not int or when.get("ticks", 1) <= 0
            ):
                self.problem(path + ".when.ticks", "Interval requires a positive tick count.")
            if "if" in rule:
                self.condition(rule["if"], path + ".if", event)
            for branch in ("then", "else"):
                acts = rule.get(branch, [])
                if not isinstance(acts, list):
                    self.problem(path + "." + branch, "Use an ordered list of actions.")
                    continue
                for j, act in enumerate(acts):
                    sub = f"{path}.{branch}[{j}]"
                    self.action(act, sub)
                    if (
                        isinstance(act, dict)
                        and act.get("type") in ("variable.set", "door.lock", "door.unlock")
                        and self.severity == "error"
                    ):
                        group = (str(name), str(rule.get("room", "")), str(act.get("target", "")), branch)
                        val = act.get("value", act["type"])
                        if group in writes and writes[group][0] != self.rule and writes[group][1] != val:
                            self.problem(
                                sub,
                                f"This event may also write the target in rule {writes[group][0]!r}. Sheet order applies.",
                                "warning",
                            )
                        writes[group] = (self.rule, val)
        return self.errors


def payload_problem(data: Any, fields: Mapping[str, str], required: list[str]) -> str:
    if not isinstance(data, dict):
        return "Event data must be an object."
    for key in required:
        if key not in data:
            return "Missing event field: " + key
    for key, value in data.items():
        if not value_matches(value, fields.get(key, "scalar")):
            return "Invalid event field: " + str(key)
    return ""


def diagnose(document: Any, rooms: Mapping[str, Any] | None = None, starter: str = "depot", *, sequences=None) -> list[Record]:
    if not isinstance(document, dict):
        return [dict(severity="error", path="", ruleId="", message="Expected a rule document.")]
    try:
        return _Check(document, rooms, starter, sequences).run()
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        return [dict(severity="error", path="", ruleId="", message=f"Malformed rule data: {exc}")]


def diagnose_scenarios(
    document: Record, scenarios: Any, rooms: Mapping[str, Any] | None = None, starter: str = "depot"
) -> list[Record]:
    """Check scenario references, predicates and inputs without running the game or calling hooks."""
    check = _Check(document, rooms, starter)
    if not isinstance(scenarios, list):
        check.problem("scenarios", "Expected an ordered scenario list.")
        return check.errors
    check.variables = check.records("variables")
    check.hooks = check.records("hooks")
    check.events = {
        e["id"]: e
        for e in catalog(
            starter,
            document.get("capabilities", []),
            check.hooks.values(),
            persistence=document.get("persistence", "session"),
        )
    }
    seen: set[str] = set()
    for i, scenario in enumerate(scenarios):
        path = f"scenarios[{i}]"
        start = len(check.errors)
        if not isinstance(scenario, dict):
            check.problem(path, "Expected a scenario object.")
            continue
        key = scenario.get("id")
        if not isinstance(key, str) or not _valid_id(key) or key in seen:
            check.problem(path + ".id", "Choose a unique, nonempty scenario ID.")
        else:
            seen.add(key)
        if not _valid_id(scenario.get("name")):
            check.problem(path + ".name", "Name this scenario.")
        room = scenario.get("room", "")
        if not _valid_id(room) or (rooms is not None and room not in rooms):
            check.problem(path + ".room", "Choose an existing starting room.")
        given = scenario.get("given", {})
        if not isinstance(given, dict):
            check.problem(path + ".given", "Expected a map of starting state.")
        else:
            check.abilities(given.get("abilities", {}), path + ".given.abilities")
            for field in ("doors", "enabled", "visible", "switches"):
                values = given.get(field, {})
                if not isinstance(values, dict):
                    check.problem(f"{path}.given.{field}", "Expected object IDs and boolean values.")
                    continue
                for obj, flag in values.items():
                    point = f"{path}.given.{field}.{obj}"
                    check.ref(obj, point, ("door",) if field == "doors" else ())
                    if type(flag) is not bool:
                        check.problem(point, "Expected a boolean state.")
            for var, value in (
                given.get("variables", {}).items() if isinstance(given.get("variables", {}), dict) else ()
            ):
                if var not in check.variables or not value_matches(value, check.variables[var]["type"]):
                    check.problem(
                        f"{path}.given.variables.{var}", "Unknown variable or incorrect initial value."
                    )
        doubles = scenario.get("doubles", {})
        if not isinstance(doubles, dict):
            check.problem(path + ".doubles", "Expected a map of game action test doubles.")
        else:
            for hook, spec in doubles.items():
                if check.hooks.get(hook, {}).get("kind") != "action":
                    check.problem(f"{path}.doubles.{hook}", "Choose a declared custom action.")
                if (
                    not isinstance(spec, dict)
                    or set(spec) - {"error"}
                    or not isinstance(spec.get("error", ""), str)
                ):
                    check.problem(
                        f"{path}.doubles.{hook}", "A test double accepts an optional error message."
                    )
        last_event: Record = {}
        sequence = scenario.get("when")
        elapsed = 0
        if not isinstance(sequence, list):
            check.problem(path + ".when", "Describe the ordered scenario steps.")
            sequence = []
        for j, step in enumerate(sequence):
            point = f"{path}.when[{j}]"
            if not isinstance(step, dict) or len(set(step) & {"event", "ticks", "enterRoom"}) != 1:
                check.problem(point, "Choose exactly one event, clock advance, or room transition.")
                continue
            if "ticks" in step:
                if type(step["ticks"]) is not int or step["ticks"] < 0:
                    check.problem(point + ".ticks", "Use a nonnegative fixed-tick count.")
                else:
                    elapsed += step["ticks"]
                continue
            if "enterRoom" in step:
                room = step["enterRoom"]
                if not _valid_id(room) or (rooms is not None and room not in rooms):
                    check.problem(point + ".enterRoom", "Unknown destination room.")
                continue
            name = step["event"]
            spec = check.events.get(str(name), {})
            if not spec.get("available"):
                check.problem(point + ".event", f"No enabled producer for {name!r}.")
                continue
            last_event = spec
            loc = step.get("room", room)
            if not _valid_id(loc) or (rooms is not None and loc not in rooms):
                check.problem(point + ".room", "Unknown event room.")
            source = step.get("source", "")
            if source:
                if not isinstance(source, str):
                    check.problem(point + ".source", "Use an object ID.")
                else:
                    check.ref(source if "/" in source else f"{loc}/{source}", point + ".source")
            issue = payload_problem(step.get("data", {}), spec["payload"], spec["required"])
            if issue:
                check.problem(point + ".data", issue)
        if elapsed > 100000:
            check.problem(path + ".when", "A scenario can advance up to 100000 fixed ticks.")
        assertions = scenario.get("then")
        if not isinstance(assertions, list) or not assertions:
            check.problem(path + ".then", "Add at least one assertion.")
        else:
            for j, assertion in enumerate(assertions):
                check.condition(assertion, f"{path}.then[{j}]", last_event)
        for problem in check.errors[start:]:
            problem["scenarioId"] = key
    return check.errors


def validate_rules(document: Any, rooms: Mapping[str, Any] | None = None, starter: str = "depot") -> None:
    errors = [p for p in diagnose(document, rooms, starter) if p["severity"] == "error"]
    if errors:
        raise ValueError("\n".join(f"{p['path']}: {p['message']}" for p in errors))
