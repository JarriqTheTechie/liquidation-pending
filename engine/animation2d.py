"""Data-authored clip transitions for 2D sprites and articulated rigs."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
import json
from math import isfinite
import operator
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .assets import AssetDirectory
    from .cutout import CutoutRig
    from .world2d import Sprite


type InputValue = bool | int | float
_OPERATORS = {"==": operator.eq, "!=": operator.ne, "<": operator.lt,
              "<=": operator.le, ">": operator.gt, ">=": operator.ge}


def _object(value: object, label: str, *, fields: tuple[str, ...] = ()) -> dict[str, Any]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError(f"{label} must be a JSON object")
    if fields and (unknown := value.keys() - fields):
        raise ValueError(f"{label} has unknown field {min(unknown)!r}")
    return value


def _list(value: object, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be an array")
    return value


def _name(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or value.strip() != value:
        raise ValueError(f"{label} must be a nonempty name without surrounding whitespace")
    return value


def _bool(value: object, label: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{label} must be a boolean")
    return value


def _value(value: object, kind: str, label: str) -> InputValue:
    if kind == "bool":
        return _bool(value, label)
    if type(value) is int:
        return value
    if isinstance(value, float) and isfinite(value):
        return value
    raise ValueError(f"{label} must be a finite number")


@dataclass(frozen=True, slots=True)
class _Condition:
    input: str
    op: str
    value: InputValue

    def description(self, inputs: Mapping[str, InputValue]) -> str:
        return f"{self.input} {self.op} {json.dumps(self.value)} (actual {json.dumps(inputs[self.input])})"


@dataclass(frozen=True, slots=True)
class _Transition:
    id: str
    source: str
    target: str
    event: str | None
    conditions: tuple[_Condition, ...]
    finished: bool
    restart: bool

    def matches(self, inputs: Mapping[str, InputValue], events: frozenset[str], finished: bool) -> bool:
        return ((self.event is None or self.event in events) and (not self.finished or finished)
                and all(_OPERATORS[c.op](inputs[c.input], c.value) for c in self.conditions))

    def reason(self, inputs: Mapping[str, InputValue]) -> str:
        terms = [f"event {self.event}"] if self.event is not None else []
        if self.finished:
            terms.append("clip finished")
        terms.extend(c.description(inputs) for c in self.conditions)
        return " and ".join(terms) if terms else "Unconditional transition"

    def missing(self, inputs: Mapping[str, InputValue], events: frozenset[str], finished: bool) -> str:
        if self.event is not None and self.event not in events:
            return f"event {self.event}"
        if self.finished and not finished:
            return "clip completion"
        return next(c.description(inputs) for c in self.conditions if not _OPERATORS[c.op](inputs[c.input], c.value))


@dataclass(slots=True)
class _Definition:
    initial: str
    states: dict[str, str]
    inputs: dict[str, str]
    events: frozenset[str]
    transitions: tuple[_Transition, ...]

    def sample(self, inputs: Mapping[str, object], events: Iterable[str]) -> tuple[dict[str, InputValue], frozenset[str]]:
        if not isinstance(inputs, Mapping):
            raise ValueError("Controller inputs must be a mapping")
        values: dict[str, InputValue] = {}
        for name, value in inputs.items():
            if name not in self.inputs:
                raise ValueError(f"Unknown controller input {name!r}")
            values[name] = _value(value, self.inputs[name], f"Input {name!r}")
        if isinstance(events, (str, bytes)) or not isinstance(events, Iterable):
            raise ValueError("Controller events must be a collection of names")
        pulses = frozenset(_name(name, "Event") for name in events)
        if unknown := pulses - self.events:
            raise ValueError(f"Unknown controller event {min(unknown)!r}")
        return values, pulses

    def defaults(self) -> dict[str, InputValue]:
        return {name: False if kind == "bool" else 0 for name, kind in self.inputs.items()}

    def candidates(self, state: str) -> Iterator[_Transition]:
        return (edge for edge in self.transitions if edge.source in ("*", state)
                and (edge.target != state or edge.restart))

    def select(self, state: str, inputs: Mapping[str, InputValue], events: frozenset[str], finished: bool) -> _Transition | None:
        return next((edge for edge in self.candidates(state) if edge.matches(inputs, events, finished)), None)


def _parse(data: object, clips: Iterable[str]) -> _Definition:
    doc = _object(data, "Controller", fields=("version", "initial", "states", "inputs", "events", "transitions"))
    if type(doc.get("version")) is not int or doc["version"] != 1:
        raise ValueError("Animation controller version must be 1")
    available = set(clips)
    states: dict[str, str] = {}
    for name, clip in _object(doc.get("states"), "states").items():
        _name(name, "State")
        if name == "*":
            raise ValueError("The '*' name is reserved for transitions from any state")
        states[name] = _name(clip, f"Clip for {name!r}")
        if clip not in available:
            raise ValueError(f"State {name!r} refers to missing clip {clip!r}")
    initial = _name(doc.get("initial"), "Initial state")
    if initial not in states:
        raise ValueError(f"Unknown initial state {initial!r}")
    inputs: dict[str, str] = {}
    for name, kind in _object(doc.get("inputs", {}), "inputs").items():
        _name(name, "Input")
        if kind not in ("bool", "number"):
            raise ValueError(f"Input {name!r} must declare 'bool' or 'number'")
        inputs[name] = kind
    names = [_name(item, "Event") for item in _list(doc.get("events", []), "events")]
    events = frozenset(names)
    if len(names) != len(events):
        raise ValueError("Controller events must have unique names")
    transitions: list[_Transition] = []
    ids: set[str] = set()
    for index, item in enumerate(_list(doc.get("transitions"), "transitions")):
        edge = _object(item, f"transitions[{index}]", fields=("id", "from", "to", "event", "conditions", "finished", "restart"))
        key = _name(edge.get("id"), f"transitions[{index}].id")
        if key in ids:
            raise ValueError(f"Duplicate transition ID {key!r}")
        ids.add(key)
        source, target = _name(edge.get("from"), f"{key}.from"), _name(edge.get("to"), f"{key}.to")
        if (source != "*" and source not in states) or target not in states:
            raise ValueError(f"Transition {key!r} must connect declared states")
        event = _name(edge["event"], f"{key}.event") if "event" in edge else None
        if event is not None and event not in events:
            raise ValueError(f"Transition {key!r} refers to unknown event {event!r}")
        conditions: list[_Condition] = []
        for condition in _list(edge.get("conditions", []), f"{key}.conditions"):
            row = _object(condition, f"Condition in {key!r}", fields=("input", "op", "value"))
            name = _name(row.get("input"), f"{key}.condition.input")
            if name not in inputs:
                raise ValueError(f"Transition {key!r} refers to unknown input {name!r}")
            op = _name(row.get("op"), f"{key}.condition.op")
            if op not in _OPERATORS or (inputs[name] == "bool" and op not in ("==", "!=")):
                raise ValueError(f"Unsupported comparison {op!r} for {name!r} in {key!r}")
            conditions.append(_Condition(name, op, _value(row.get("value"), inputs[name], f"{key}.{name}")))
        transitions.append(_Transition(key, source, target, event, tuple(conditions),
            _bool(edge.get("finished", False), f"{key}.finished"), _bool(edge.get("restart", False), f"{key}.restart")))
    return _Definition(initial, states, inputs, events, tuple(transitions))


def validate_animation_controller(data: object, clips: Iterable[str]) -> None:
    """Raise ValueError if the graph cannot drive an actor with the supplied clips."""
    _parse(data, clips)


def _read(assets: AssetDirectory, path: str | Path, clips: Iterable[str]) -> _Definition:
    source = assets._path(path)
    if source.suffix.lower() != ".json":
        raise ValueError(f"{path}: expected a JSON animation controller")
    try:
        return _parse(json.loads(source.read_bytes()), clips)
    except (OSError, ValueError) as error:
        raise ValueError(f"{path}: {error}") from error


def preview_animation_transition(data: object, clips: Iterable[str], state: str, inputs: Mapping[str, object],
                                 events: Iterable[str] = (), finished: bool = False) -> dict[str, Any]:
    """Evaluate one tick against a proposed graph without mutating a scene or actor."""
    graph = _parse(data, clips)
    if state not in graph.states:
        raise ValueError(f"Unknown preview state {state!r}")
    _bool(finished, "finished")
    values, pulses = graph.sample(inputs, events)
    values = graph.defaults() | values
    edge = graph.select(state, values, pulses, finished)
    if edge is None:
        blocked = [f"{candidate.id} requires {candidate.missing(values, pulses, finished)}"
                   for candidate in graph.candidates(state)]
        reason = ". ".join(blocked) or "No outgoing transitions"
    else:
        reason = edge.reason(values)
    target = edge.target if edge else state
    return dict(state=target, clip=graph.states[target], transition=edge.id if edge else None, reason=reason,
                inputs=values, events=sorted(pulses), finished=finished)


class AnimationController2D:
    """Bind a graph to one actor. Call step after gameplay updates on each fixed tick."""

    def __init__(self, actor: Sprite | CutoutRig, graph: _Definition, path: Path | None) -> None:
        self._actor = actor
        self._graph = graph
        self.path = path
        self.state = graph.initial
        self.tick = 0
        self._inputs = graph.defaults()
        self.inputs: Mapping[str, InputValue] = MappingProxyType(self._inputs)
        self.events = graph.events
        self.last_transition: dict[str, Any] | None = None
        self.on_transition: Callable[[dict[str, Any]], None] | None = None
        actor.play(self.clip, restart=True)
        actor.animation_controller = self

    @classmethod
    def from_data(cls, data: object, actor: Sprite | CutoutRig) -> AnimationController2D:
        return cls(actor, _parse(data, actor.clips), None)

    @classmethod
    def load(cls, assets: AssetDirectory, path: str | Path, actor: Sprite | CutoutRig) -> AnimationController2D:
        """Bind a project-relative JSON asset. Scene saves retain this path."""
        return cls(actor, _read(assets, path, actor.clips), Path(path))

    @property
    def clip(self) -> str:
        return self._graph.states[self.state]

    def step(self, inputs: Mapping[str, object] | None = None, events: Iterable[str] = ()) -> dict[str, Any] | None:
        """Apply at most one transition. Inputs persist, event pulses last one step."""
        values, pulses = self._graph.sample({} if inputs is None else inputs, events)
        self._inputs.update(values)
        self.tick += 1
        finished = self._actor.clip_name == self.clip and self._actor.clip_finished
        edge = self._graph.select(self.state, self._inputs, pulses, finished)
        if edge is None:
            return None
        previous, self.state = self.state, edge.target
        entry = {"tick": self.tick, "id": edge.id, "from": previous, "to": self.state, "clip": self.clip,
                 "inputs": dict(self._inputs), "events": sorted(pulses), "finished": finished,
                 "reason": edge.reason(self._inputs)}
        self.last_transition = entry
        self._actor.play(self.clip, restart=edge.restart)
        if self.on_transition is not None:
            self.on_transition(entry)
        return entry
