"""Deterministic fixed-tick 2D rules. All authored instructions are data."""

from collections import deque
from collections.abc import Callable, Mapping
from copy import deepcopy
import json
from typing import Any

from .rule_catalog import MOVEMENT_ABILITIES, Record, action_catalog as action_catalog, catalog
from .rule_templates import rule_templates as rule_templates, instantiate_template as instantiate_template
from .rule_validation import (
    diagnose as diagnose,
    diagnose_scenarios as diagnose_scenarios,
    empty_rules as empty_rules,
    payload_problem,
    room_objects,
    validate_rules as validate_rules,
    value_matches,
)


def _qualified(room: str, source: str) -> str:
    return f"{room}/{source}" if room and source and "/" not in source else source


def _compare(op: str, a: Any, b: Any) -> bool:
    # JSON distinguishes booleans from integers; Python otherwise equates True with 1.
    numeric = value_matches(a, "number") and value_matches(b, "number")
    same = (type(a) is type(b) or numeric) and a == b
    if op == "eq":
        return bool(same)
    if op == "ne":
        return not same
    if not numeric:
        return False
    return bool({"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}.get(op, False))


class RuleRuntime:
    """Run one rule sheet per game session. Published events are processed in FIFO order."""

    def __init__(
        self,
        document: Record,
        rooms: Mapping[str, Any] | None = None,
        *,
        starter: str = "depot",
        on_action: Callable[[Record], None] | None = None,
        on_trace: Callable[[Record], None] | None = None,
        before_rule: Callable[[Record, Record], None] | None = None,
        handlers: Mapping[str, Callable[[Record], None]] | None = None,
    ) -> None:
        validate_rules(document, rooms, starter)
        self.document = deepcopy(document)
        self.starter = starter
        self.objects = room_objects(rooms, starter)
        self.on_action = on_action
        self.on_trace = on_trace
        self.before_rule = before_rule
        self.handlers = dict(handlers or {})
        self._events = {
            e["id"]: e
            for e in catalog(
                starter,
                document.get("capabilities", ()),
                document.get("hooks", ()),
                persistence=document.get("persistence", "session"),
            )
        }
        self._by_event: dict[str, list[Record]] = {}
        for rule in self.document.get("rules", []):
            if rule.get("enabled", True):
                self._by_event.setdefault(rule["when"]["event"], []).append(rule)
        self._variables = {v["id"]: v for v in self.document.get("variables", [])}
        self._collection_for: dict[str, str] = {}
        self._sets: set[tuple[str, ...]] = set()
        for r in self._by_event.get("collection.completed", []):
            selection = r["when"].get("sources") or [
                k
                for k, obj in self.objects.items()
                if obj.get("kind") in ("pickup", "chime")
                and (not r.get("room") or k.split("/", 1)[0] == r["room"])
            ]
            if selection:
                pickups = tuple(sorted(set(selection)))
                self._sets.add(pickups)
                self._collection_for[r["id"]] = json.dumps(pickups)
        self._queue: deque[Record] = deque()
        self._processing = False
        self._event_serial = 0
        self.sound_ticks: dict[str, int] = {}
        initial = self.document.get("initial", {})
        self.state: Record = {
            "tick": 0,
            "room": "",
            "visited": [],
            "visit": 0,
            "collected": [],
            "variables": {k: v["default"] for k, v in self._variables.items() if v.get("scope") != "room"},
            "roomVariables": {},
            "doors": dict(initial.get("doors", {})),
            "enabled": dict(initial.get("enabled", {})),
            "switches": dict(initial.get("switches", {})),
            "abilities": dict(initial.get("abilities", {})),
            "visible": {},
            "inventory": {},
            "objectives": {},
            "progress": {},
            "timers": {},
            "cues": {},
            "firedRun": [],
            "firedVisit": [],
            "tags": {},
            "message": "",
            "score": 0,
            "hud": {},
            "runResult": {},
            "restartRequested": False,
        }
        self.trace: deque[Record] = deque(maxlen=512)
        self._initial = self.snapshot()

    def reset(self) -> None:
        self.state = deepcopy(self._initial)
        self.trace.clear()
        self._queue.clear()
        self._event_serial = 0

    @property
    def tick(self) -> int:
        return int(self.state["tick"])

    @property
    def room(self) -> str:
        return str(self.state["room"])

    def watches(self, event: str) -> bool:
        """Producers can skip expensive observations when no listener or debugger wants them."""
        return bool(self._by_event.get(event) or self.on_trace or self.before_rule)

    def event_available(self, event: str) -> bool:
        spec = self._events.get(event)
        return bool(spec and spec["available"])

    def register_action(self, key: str, handler: Callable[[Record], None]) -> None:
        if not any(h.get("id") == key and h.get("kind") == "action" for h in self.document.get("hooks", [])):
            raise ValueError(f"Undeclared custom action {key}")
        self.handlers[key] = handler

    def snapshot(self) -> Record:
        return deepcopy(self.state)

    def restore(self, snapshot: Record) -> None:
        """Hydrate logical state without replaying historical events. Supports partial scenario seeds."""
        if self._processing:
            raise ValueError("Cannot restore state during rule dispatch.")
        state = deepcopy(self._initial)
        for key, value in snapshot.items():
            if key not in state or type(value) is not type(state[key]):
                raise ValueError(f"Invalid checkpoint field {key!r}")
            if isinstance(value, dict):
                state[key].update(deepcopy(value))
            else:
                state[key] = deepcopy(value)
        if state["tick"] < 0 or state["visit"] < 0:
            raise ValueError("Negative checkpoint tick or visit")
        result = state["runResult"]
        if result and (result.get("outcome") not in ("won", "lost") or not isinstance(result.get("message"), str)):
            raise ValueError("Invalid checkpoint run result.")
        if not all(isinstance(entry, dict) and entry.get("kind") in ("variable", "timer")
                   and all(isinstance(entry.get(key), str) for key in ("target", "label", "room"))
                   for entry in state["hud"].values()):
            raise ValueError("Invalid checkpoint HUD.")
        if any(key not in MOVEMENT_ABILITIES or type(value) is not bool for key, value in state["abilities"].items()):
            raise ValueError("Invalid checkpoint movement ability.")
        for key in ("collected", "visited", "firedRun", "firedVisit"):
            if not all(isinstance(v, str) for v in state[key]):
                raise ValueError(f"Invalid IDs in checkpoint {key}")
            state[key] = list(dict.fromkeys(state[key]))
        for key in ("doors", "enabled", "switches", "visible"):
            if not all(type(v) is bool for v in state[key].values()):
                raise ValueError(f"Invalid flags in checkpoint {key}")
        for variables in [state["variables"], *state["roomVariables"].values()]:
            if not isinstance(variables, dict) or any(
                k not in self._variables or not value_matches(v, self._variables[k]["type"])
                for k, v in variables.items()
            ):
                raise ValueError("Invalid checkpoint variables.")
        if not all(type(q) is int and q >= 0 for q in state["inventory"].values()):
            raise ValueError("Invalid checkpoint inventory.")
        if not all(
            isinstance(tags, list) and all(isinstance(t, str) for t in tags)
            for tags in state["tags"].values()
        ):
            raise ValueError("Invalid checkpoint tags.")
        if not all(v in ("active", "inactive", "complete", "failed") for v in state["objectives"].values()):
            raise ValueError("Invalid checkpoint objective status.")
        if not all(type(n) is int and n >= 0 for n in state["progress"].values()):
            raise ValueError("Invalid checkpoint objective progress.")
        for timer in state["timers"].values():
            if (
                not isinstance(timer, dict)
                or not all(type(timer.get(k)) is int and timer[k] > 0 for k in ("remaining", "period"))
                or not all(isinstance(timer.get(k), bool) for k in ("repeat", "paused"))
                or not isinstance(timer.get("room"), str)
            ):
                raise ValueError("Invalid saved timer.")
        for cue in state["cues"].values():
            if type(cue) is not int or cue < 0:
                raise ValueError("Invalid saved sound cue.")
        aliases = self.document.get("aliases", {})
        if aliases:

            def translated(key: str) -> str:
                while key in aliases:
                    key = aliases[key]
                return key

            state["collected"] = list(dict.fromkeys(translated(s) for s in state["collected"]))
            for field in ("doors", "enabled", "visible", "switches", "tags"):
                saved = snapshot.get(field, {})
                state[field] = {
                    **self._initial[field],
                    **{translated(k): v for k, v in saved.items()},
                    **{k: v for k, v in saved.items() if k not in aliases},
                }
        self.state = state
        self._queue.clear()

    def enter_room(self, room: str) -> list[Record]:
        if not room:
            raise ValueError("Enter a named room.")
        previous = self.room
        records = []
        if previous:
            records.extend(self.emit("room.exited", room=previous, data={"target": room}))
        self.state["room"] = room
        self.state["visit"] += 1
        self.state["firedVisit"] = []
        revisited = room in self.state["visited"]
        if not revisited:
            self.state["visited"].append(room)
        records.extend(
            self.emit("room.entered", room=room, data={"reason": "return" if revisited else "first"})
        )
        if revisited:
            records.extend(self.emit("room.revisited", room=room))
        return records

    def is_unlocked(self, room: str, object_id: str) -> bool:
        return bool(self.state["doors"].get(_qualified(room, object_id), True))

    def is_enabled(self, room: str, object_id: str) -> bool:
        return bool(self.state["enabled"].get(_qualified(room, object_id), True))

    def _var_store(self, key: str, room: str) -> Record:
        if self._variables[key].get("scope") == "room":
            return self.state["roomVariables"].setdefault(room, {})  # type: ignore[no-any-return]
        return self.state["variables"]  # type: ignore[no-any-return]

    def variable_value(self, key: str, room: str) -> Any:
        """Read a scoped variable, including its default before the first assignment."""
        definition = self._variables.get(key)
        if definition is None:
            return 0
        return self._var_store(key, room).get(key, definition["default"])

    def _tags(self, source: str) -> set[str]:
        return set(self.state["tags"].get(source, self.objects.get(source, {}).get("tags", [])))

    def operand(self, spec: Record, event: Record) -> Any:
        kind, key = spec["kind"], spec.get("key", "")
        if kind == "literal":
            return spec.get("value")
        if kind == "field":
            return (
                event[key] if key in ("source", "event", "room", "tick") else event.get("data", {}).get(key)
            )
        if kind == "variable":
            return self.variable_value(key, event["room"])
        if kind == "collected":
            collected = set(self.state["collected"])
            return len(collected.intersection(spec["sources"])) if "sources" in spec else len(collected)
        if kind == "door":
            return self.is_unlocked(event["room"], key)
        if kind == "enabled":
            return self.is_enabled(event["room"], key)
        if kind == "timer":
            return self.state["timers"].get(key, {}).get("remaining", 0)
        if kind == "tag":
            return key in self._tags(event.get("source", ""))
        if kind == "inventory":
            return self.state["inventory"].get(key, 0)
        if kind == "objective":
            return self.state["objectives"].get(key, "inactive")
        if kind == "switch":
            return self.state["switches"].get(key, False)
        raise ValueError(f"Unknown operand {kind}")

    def check(self, clause: Record, event: Record, trace: list[Record], path: str = "if") -> bool:
        op = clause["op"]
        if op in ("all", "any", "not"):
            results = [
                self.check(c, event, trace, f"{path}.conditions[{i}]")
                for i, c in enumerate(clause["conditions"])
            ]
            return all(results) if op == "all" else any(results) if op == "any" else not results[0]
        actual = self.operand(clause["left"], event)
        expected = self.operand(clause["right"], event)
        passed = _compare(op, actual, expected)
        trace.append(dict(path=path, op=op, actual=actual, expected=expected, passed=passed))
        return passed

    def _publish(self, name: str, room: str, source: str = "", /, **data: Any) -> None:
        fields = self._events[name]["payload"]
        for key, value in data.items():
            if fields.get(key) == "object" and isinstance(value, str):
                data[key] = _qualified(room, value)
        self._event_serial += 1
        self._queue.append(
            dict(
                event=name,
                eventSerial=self._event_serial,
                tick=self.tick,
                room=room,
                source=_qualified(room, source),
                data=data,
                origin="derived",
            )
        )

    def thresholds(self, event_id: str) -> tuple[float, ...]:
        return tuple(
            sorted(
                {
                    float(r["when"].get("filters", {}).get("threshold", 0))
                    for r in self._by_event.get(event_id, [])
                }
            )
        )

    def _cross(self, name: str, room: str, source: str, before: float, after: float, **data: Any) -> None:
        for threshold in self.thresholds(name):
            if before < threshold <= after or before > threshold >= after:
                self._publish(
                    name,
                    room,
                    source,
                    previous=before,
                    value=after,
                    threshold=threshold,
                    direction="up" if after > before else "down",
                    **data,
                )

    def exchange_inventory(self, costs: Mapping[str, int], rewards: Mapping[str, int], *,
                           room: str, source: str) -> bool:
        """Commit the whole exchange before inventory rules can react to it."""
        if any(self.state["inventory"].get(item, 0) < count for item, count in costs.items()):
            return False
        event = {"room": room, "source": _qualified(room, source)}
        for action, entries in (("inventory.remove", costs), ("inventory.add", rewards)):
            for item, count in entries.items():
                self._action({"type": action, "target": item, "value": count}, event)
        self._drain()
        return True

    def _action(self, a: Record, e: Record) -> Record:
        op, target, value = a["type"], a.get("target", ""), a.get("value", 0)
        room, source = e["room"], e["source"]
        before: Any = None
        after: Any = value
        if op.startswith(("flag.", "variable.")):
            store = self._var_store(target, room)
            before = store.get(target, self._variables[target]["default"])
            after = (
                before + value
                if op == "variable.add"
                else op == "flag.set"
                if op.startswith("flag.")
                else value
            )
            if not value_matches(after, self._variables[target]["type"]):
                raise ValueError(f"Variable {target!r} exceeds its declared numeric range.")
            if before != after:
                store[target] = after
                self._publish("variable.changed", room, source, key=target, previous=before, value=after)
                if type(after) is bool:
                    self._publish(
                        "flag.set" if after else "flag.cleared",
                        room,
                        source,
                        key=target,
                        previous=before,
                        value=after,
                    )
                elif value_matches(after, "number"):
                    self._cross("value.crossed", room, source, before, after, key=target)
        elif op.startswith("inventory."):
            store = self.state["inventory"]
            before = store.get(target, 0)
            if op != "inventory.add" and before < value:
                after = before
                self._publish(
                    "inventory.denied",
                    room,
                    source,
                    item=target,
                    previous=before,
                    value=before,
                    amount=value,
                    reason="insufficient",
                )
            else:
                after = before + (value if op == "inventory.add" else -value)
                store[target] = after
                outcome = {
                    "inventory.add": "inventory.added",
                    "inventory.remove": "inventory.removed",
                    "inventory.use": "inventory.used",
                }[op]
                for name in (outcome, "inventory.changed"):
                    self._publish(name, room, source, item=target, previous=before, value=after, amount=value)
                self._cross("inventory.crossed", room, source, before, after, item=target)
        elif op.startswith(("door.", "object.", "switch.")):
            key, default, after, name = {
                "door.lock": ("doors", True, False, "door.locked"),
                "door.unlock": ("doors", True, True, "door.unlocked"),
                "object.enable": ("enabled", True, True, "object.enabled"),
                "object.disable": ("enabled", True, False, "object.disabled"),
                "object.show": ("visible", True, True, "object.shown"),
                "object.hide": ("visible", True, False, "object.hidden"),
                "switch.on": ("switches", False, True, "switch.on"),
                "switch.off": ("switches", False, False, "switch.off"),
            }[op]
            store = self.state[key]
            before = store.get(target, default)
            if before != after:
                store[target] = after
                target_room = target.split("/", 1)[0]
                self._publish(name, target_room, target, target=target)
                if key == "enabled" and self.objects.get(target, {}).get("kind") == "hazard":
                    self._publish(
                        "hazard.activated" if after else "hazard.deactivated",
                        target_room,
                        target,
                        target=target,
                    )
        elif op.startswith("objective."):
            store = self.state["objectives"]
            before = store.get(target, "inactive")
            after = {
                "objective.start": "active",
                "objective.complete": "complete",
                "objective.fail": "failed",
                "objective.reset": "inactive",
                "objective.advance": "active",
            }[op]
            if before != after or op == "objective.advance":
                store[target] = after
                progress = self.state["progress"].get(target, 0)
                progress = (
                    progress + value
                    if op == "objective.advance"
                    else 0
                    if op == "objective.reset"
                    else progress
                )
                self.state["progress"][target] = progress
                name = {
                    "objective.start": "started",
                    "objective.advance": "advanced",
                    "objective.complete": "completed",
                    "objective.fail": "failed",
                    "objective.reset": "reset",
                }[op]
                self._publish(
                    "objective." + name,
                    room,
                    source,
                    objective=target,
                    previous=before,
                    value=after,
                    progress=progress,
                )
        elif op.startswith("timer."):
            timers = self.state["timers"]
            before = deepcopy(timers.get(target))
            if op == "timer.start":
                timers[target] = dict(
                    remaining=value, period=value, repeat=a.get("repeat", False), paused=False, room=room
                )
                self._publish("timer.started", room, source, timer=target, ticks=value)
            elif before is not None:
                if op == "timer.cancel":
                    del timers[target]
                    self._publish("timer.canceled", room, source, timer=target, ticks=before["remaining"])
                elif before["paused"] != (op == "timer.pause"):
                    timers[target]["paused"] = op == "timer.pause"
                    self._publish(
                        "timer.paused" if op == "timer.pause" else "timer.resumed",
                        room,
                        source,
                        timer=target,
                        ticks=before["remaining"],
                    )
            after = deepcopy(timers.get(target))
        elif op in ("ability.enable", "ability.disable"):
            before = self.state["abilities"].get(target)
            after = self.state["abilities"][target] = op == "ability.enable"
        elif op in ("hud.variable", "hud.timer"):
            kind = op.removeprefix("hud.")
            identity = kind + ":" + target
            before = self.state["hud"].get(identity)
            after = self.state["hud"][identity] = dict(
                kind=kind, target=target, label=value, room=room if kind == "timer" else "")
        elif op in ("run.win", "run.lose"):
            before = self.state["runResult"]
            if not before:
                outcome = "won" if op == "run.win" else "lost"
                self.state["runResult"] = {"outcome": outcome, "message": value}
                self._publish("run." + outcome, room, source, reason="rule")
            after = self.state["runResult"]
        elif op == "run.restart":
            before = self.state["restartRequested"]
            after = self.state["restartRequested"] = True
        elif op.startswith("message."):
            before = self.state["message"]
            after = value if op == "message.show" else ""
            self.state["message"] = after
            if before != after:
                self._publish(
                    "message.shown" if after else "message.dismissed", room, source, text=after or before
                )
        elif op.startswith("sound."):
            cues = self.state["cues"]
            before = cues.get(target)
            if op == "sound.play":
                after = a.get("ticks", self.sound_ticks.get(target, 0))
                cues[target] = after
                self._publish("sound.started", room, source, cue=target)
            elif before is not None:
                del cues[target]
                self._publish("sound.stopped", room, source, cue=target)
        elif op == "event.emit":
            self._publish(target, room, source, **a.get("data", {}))
        elif op == "custom.call":
            handler = self.handlers.get(target)
            if handler is None:
                raise ValueError(f"Custom action {target!r} has no registered handler or scenario double.")
            handler(deepcopy(a.get("data", {})))
        if self.on_action:
            self.on_action({**a, "room": room, "source": source, "before": before, "after": after})
        return {**a, "before": before, "after": after}

    def _filter(self, rule: Record, e: Record) -> str:
        w = rule["when"]
        if rule.get("room") and rule["room"] != e["room"]:
            return "room"
        if w.get("source") and e["source"] != w["source"]:
            return "source"
        if w.get("sources") and e["source"] not in w["sources"]:
            return "source set"
        if rule["id"] in self._collection_for and e["data"].get("set") != self._collection_for[rule["id"]]:
            return "collection set"
        if w.get("tag") and w["tag"] not in self._tags(e["source"]):
            return "tag"
        if any(not _compare("eq", e["data"].get(k), v) for k, v in w.get("filters", {}).items()):
            return "event filter"
        if e["event"] == "interval.elapsed" and self.tick % w.get("ticks", 1):
            return "interval"
        policy = rule.get("policy", "every")
        if policy != "every" and rule["id"] in self.state["firedRun" if policy == "run" else "firedVisit"]:
            return "already fired"
        return ""

    def _apply_event(self, e: Record) -> bool:
        source, data, name = e["source"], e["data"], e["event"]
        if name == "pickup.collected":
            ledger = self.state["collected"]
            if not source or source in ledger:
                return False
            ledger.append(source)
            for selected in sorted(self._sets):
                if source in selected and set(selected).issubset(ledger):
                    self._publish(
                        "collection.completed",
                        e["room"],
                        source,
                        amount=len(selected),
                        set=json.dumps(selected),
                    )
        elif name in ("tag.added", "tag.removed") and "tag" in data:
            tags = self._tags(source)
            if (data["tag"] in tags) == (name == "tag.added"):
                return False
            if name == "tag.added":
                tags.add(data["tag"])
            else:
                tags.discard(data["tag"])
            self.state["tags"][source] = sorted(tags)
        elif name == "score.changed":
            self.state["score"] = data.get("value", self.state["score"])
        elif name in ("switch.on", "switch.off") and source:
            self.state["switches"][source] = name == "switch.on"
        return True

    def _drain(self) -> list[Record]:
        if self._processing:
            return []
        self._processing = True
        output: list[Record] = []
        recent: deque[str] = deque(maxlen=8)
        try:
            count = 0
            while self._queue:
                e = self._queue.popleft()
                start = len(output)
                count += 1
                if count > 512:
                    raise ValueError(
                        "Rule event cycle exceeded 512 events. Recent rules: " + ", ".join(recent)
                    )
                if not self._apply_event(e):
                    continue
                candidates = self._by_event.get(e["event"], [])
                if not candidates:
                    if self.on_trace or e["event"] not in ("simulation.tick", "interval.elapsed"):
                        output.append({**e, "status": "event", "conditions": [], "actions": []})
                for r in candidates:
                    reason = self._filter(r, e)
                    conditions: list[Record] = []
                    effects: list[Record] = []
                    matched = False
                    if not reason:
                        if self.before_rule:
                            self.before_rule(r, e)
                        matched = "if" not in r or self.check(r["if"], e, conditions)
                        recent.append(r["id"])
                        if matched and r.get("policy", "every") in ("run", "visit"):
                            self.state["firedRun" if r["policy"] == "run" else "firedVisit"].append(r["id"])
                        for act in r.get("then" if matched else "else", []):
                            effects.append(self._action(act, e))
                    output.append(
                        {
                            **e,
                            "ruleId": r["id"],
                            "ruleName": r["name"],
                            "matched": matched,
                            "status": reason or ("matched" if matched else "condition false"),
                            "conditions": conditions,
                            "actions": effects,
                        }
                    )
                # Send completed records in order; breakpoints and callbacks may enqueue later events.
                for row in output[start:]:
                    self.trace.append(row)
                    if self.on_trace:
                        self.on_trace(row)
        finally:
            self._queue.clear()
            self._processing = False
        return output

    def emit(
        self, event: str, *, room: str = "", source: str = "", data: Record | None = None
    ) -> list[Record]:
        spec = self._events.get(event)
        if not spec or not spec["available"]:
            raise ValueError(f"Event {event!r} has no enabled producer for {self.starter}.")
        payload = {} if data is None else dict(data)
        issue = payload_problem(payload, spec["payload"], spec["required"])
        if issue:
            raise ValueError(f"{event}: {issue}")
        self._publish(event, room or self.room, source, **payload)
        self._queue[-1]["origin"] = "derived" if self._processing else "input"
        return self._drain()

    def set_flag(self, key: str, value: bool, *, room: str = "", source: str = "") -> list[Record]:
        """Commit a game-authored outcome and publish the ordinary variable and flag events."""
        if self._variables.get(key, {}).get("type") != "bool" or type(value) is not bool:
            raise ValueError(f"Expected a declared boolean Rules variable: {key!r}")
        room = room or self.room
        self._action({"type": "flag.set" if value else "flag.clear", "target": key},
                     {"room": room, "source": _qualified(room, source)})
        return self._drain()

    def advance(self, ticks: int = 1) -> list[Record]:
        if type(ticks) is not int or not 0 <= ticks <= 100000:
            raise ValueError("Advance between 0 and 100000 fixed ticks.")
        out: list[Record] = []
        for _ in range(ticks):
            self.state["tick"] += 1
            for key, t in list(self.state["timers"].items()):
                if t["paused"]:
                    continue
                t["remaining"] -= 1
                if t["remaining"] <= 0:
                    self._publish("timer.expired", t["room"], timer=key, ticks=t["period"])
                    if t["repeat"]:
                        t["remaining"] = t["period"]
                        self._publish("timer.repeated", t["room"], timer=key, ticks=t["period"])
                    else:
                        del self.state["timers"][key]
                        self._publish("cooldown.ready", t["room"], timer=key, ticks=t["period"])
            for key, n in list(self.state["cues"].items()):
                if n > 0:
                    self.state["cues"][key] -= 1
                    if n == 1:
                        del self.state["cues"][key]
                        self._publish("sound.finished", self.room, cue=key)
            if self.watches("simulation.tick"):
                self._publish("simulation.tick", self.room, tick=self.tick)
            if self.watches("interval.elapsed"):
                self._publish("interval.elapsed", self.room, tick=self.tick)
            out.extend(self._drain())
        return out


def run_scenario(
    document: Record, scenario: Record, rooms: Mapping[str, Any] | None = None, starter: str = "depot"
) -> Record:
    """Run the game's evaluator with isolated state, deterministic time and explicit hook doubles."""
    steps: list[Record] = []
    trace: deque[Record] = deque(maxlen=512)
    game: RuleRuntime | None = None
    path = "scenario"
    try:
        if not isinstance(scenario, dict):
            raise ValueError("Expected a scenario object.")
        problems = diagnose_scenarios(document, [scenario], rooms, starter)
        if problems:
            issue = problems[0]
            path = issue["path"].removeprefix("scenarios[0].")
            raise ValueError(issue["message"])
        game = RuleRuntime(document, rooms, starter=starter)
        for hook, double in scenario.get("doubles", {}).items():

            def perform(data: Record, spec: Record = double) -> None:
                if "error" in spec:
                    raise ValueError(str(spec["error"]))

            game.register_action(hook, perform)
        room = scenario.get("room", "")
        if rooms is not None and room not in rooms:
            raise ValueError("Unknown starting room: " + str(room))
        game.restore(
            {"room": room, "visited": [room] if room else [], "visit": 1, **scenario.get("given", {})}
        )
        last: Record = dict(room=room, event="", source="", data={}, tick=game.tick)
        for i, item in enumerate(scenario.get("when", [])):
            path = f"when[{i}]"
            if "ticks" in item:
                rows = game.advance(item["ticks"])
            elif "enterRoom" in item:
                rows = game.enter_room(item["enterRoom"])
            else:
                source, loc = item.get("source", ""), item.get("room", game.room)
                rows = game.emit(item["event"], room=loc, source=source, data=item.get("data", {}))
                last = next(
                    (r for r in rows if r["origin"] == "input"),
                    dict(
                        event=item["event"],
                        room=loc,
                        source=_qualified(loc, source),
                        data=item.get("data", {}),
                        tick=game.tick,
                    ),
                ).copy()
            trace.extend(rows)
            last.update(room=game.room, tick=game.tick)
            steps.append({"path": f"when[{i}]", "passed": True, "step": item})
        for i, assertion in enumerate(scenario.get("then", [])):
            path = f"then[{i}]"
            checks: list[Record] = []
            ok = game.check(assertion, last, checks, f"then[{i}]")
            steps.append(
                dict(
                    path=f"then[{i}]",
                    passed=ok,
                    conditions=checks,
                    message="" if ok else "Observed value did not meet the expected condition.",
                )
            )
    except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
        steps.append(dict(path=path, passed=False, message=str(exc)))
    return dict(
        id=scenario.get("id", "") if isinstance(scenario, dict) else "",
        passed=all(s["passed"] for s in steps),
        steps=steps,
        trace=list(trace),
        state=game.snapshot() if game is not None else {},
    )
