"""Data-authored interactive stations, races and room variants for 2D exploration."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from math import isfinite
from random import Random
from typing import Any

from .assets import TextureData
from .character2d import CharacterController2D
from .collision2d import Box2D, Collider2D
from .input import Controls
from .scene import Scene
from .ui import Anchor, Label, ScreenLayout
from .vector import VectorArtwork
from .world2d import Sprite, Transform2D, Vec2


STATIONS = frozenset(("hold", "charge", "timing", "resource", "craft", "build", "loot"))
GATES = frozenset(("race-start", "race-split"))
KINDS = STATIONS | GATES | {"spawn", "variant"}
_OPTIONS: dict[str, dict[str, float]] = {
    "hold": {"duration": 1.2},
    "charge": {"duration": 1.2, "minimum": .35},
    "timing": {"period": 1.4, "window": .3},
    "resource": {"amount": 1},
    "craft": {"cost": 2, "costB": 1, "amount": 1},
    "build": {"cost": 2},
    "loot": {"weight": 3, "weightB": 1, "amount": 1},
    "spawn": {"weight": 1},
    "variant": {"seed": 1, "alternateX": 64},
    "race-start": {"laps": 3},
    "race-split": {"order": 1},
}
_TEXT: dict[str, dict[str, str]] = {
    "resource": {"item": "scrap"},
    "craft": {"costItem": "scrap", "costItemB": "fiber", "item": "tool"},
    "build": {"costItem": "scrap"},
    "loot": {"item": "scrap", "itemB": "rare-part"},
}
_INTEGER = frozenset(("amount", "cost", "costB", "seed", "laps", "order"))


@dataclass(frozen=True, slots=True)
class Feature:
    id: str
    kind: str
    label: str
    position: Vec2
    size: Vec2
    options: dict[str, float]
    items: dict[str, str]

    def contains(self, point: Vec2) -> bool:
        return (self.position.x <= point.x < self.position.x + self.size.x
                and self.position.y <= point.y < self.position.y + self.size.y)

    @classmethod
    def read(cls, mechanics: Mapping[str, Any], room: Vec2, reserved: set[str]) -> tuple["Feature", ...]:
        rows = mechanics.get("features", [])
        if not isinstance(rows, list):
            raise ValueError("mechanics.features must be a list")
        features: list[Feature] = []
        used = set(reserved)

        def number(row: dict[str, Any], name: str, default: float, *, minimum: float = 0) -> float:
            value = row.get(name, default)
            if type(value) not in (int, float) or not isfinite(value) or not minimum <= value <= 100000:
                raise ValueError(f"Feature {row.get('id', '')} needs a finite {name} from {minimum:g} to 100000")
            if name in _INTEGER and int(value) != value:
                raise ValueError(f"Feature {row.get('id', '')} needs a whole {name}")
            return float(value)

        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Expected an authored room feature")
            identity, kind = row.get("id"), row.get("kind")
            if not isinstance(identity, str) or not identity.strip() or "/" in identity or identity in used:
                raise ValueError("Room feature IDs must be unique local names")
            if not isinstance(kind, str) or kind not in KINDS:
                raise ValueError(f"Unknown room feature {kind!r}")
            used.add(identity)
            label = row.get("label", identity.replace("-", " ").title())
            if not isinstance(label, str) or not label.strip():
                raise ValueError(f"Feature {identity} needs a label")
            position = Vec2(number(row, "x", 0), number(row, "y", 0))
            size = Vec2(number(row, "width", 24, minimum=1), number(row, "height", 24, minimum=1))
            if position.x + size.x > room.x or position.y + size.y > room.y:
                raise ValueError(f"Feature {identity} must fit inside the room")
            options = {name: number(row, name, default, minimum=0 if name in ("alternateX", "seed", "minimum", "costB")
                       else (1 if name in _INTEGER else .001)) for name, default in _OPTIONS[kind].items()}
            if kind == "variant" and options["alternateX"] + size.x > room.x:
                raise ValueError(f"Alternate position of {identity} must fit inside the room")
            if kind == "timing" and options["window"] >= options["period"]:
                raise ValueError(f"Press window of {identity} must be shorter than its period")
            if kind == "charge" and options["minimum"] > options["duration"]:
                raise ValueError(f"Minimum charge of {identity} exceeds its full charge")
            items = {name: row.get(name, default) for name, default in _TEXT.get(kind, {}).items()}
            if any(not isinstance(item, str) or not item.strip() for item in items.values()):
                raise ValueError(f"Feature {identity} needs item names")
            features.append(cls(identity, kind, label, position, size, options, items))
        starts = sum(feature.kind == "race-start" for feature in features)
        splits = [feature.options["order"] for feature in features if feature.kind == "race-split"]
        if starts > 1 or (splits and not starts) or len(splits) != len(set(splits)):
            raise ValueError("A room race needs one start and uniquely numbered split gates")
        return tuple(features)


def _art(color: tuple[int, int, int], filled: bool = False) -> TextureData:
    return TextureData(width=8, height=8, rgba=bytes(
        channel for y in range(8) for x in range(8)
        for channel in (*color, 220 if filled or x in (0, 7) or y in (0, 7) else 34)))


def feature_texture(kind: str, solid: bool = False) -> TextureData:
    color = (224, 174, 103) if kind in ("build", "variant") else (100, 220, 220)
    return _art(color, solid)


class RoomFeatures:
    """Operate room stations and gates using the resolved player position."""

    def __init__(self, features: tuple[Feature, ...], scene: Scene, body: CharacterController2D,
                 room: str, layer: int, *, emit: Callable[..., None],
                 exchange: Callable[[Mapping[str, int], Mapping[str, int], str], bool],
                 enabled: Callable[[str], bool], rng: Random, saved: object = None,
                 graphics: Mapping[str, str | TextureData | VectorArtwork] | None = None) -> None:
        self.rows, self.scene, self.body, self.layer = features, scene, body, layer
        self.emit, self.exchange, self.enabled, self.rng = emit, exchange, enabled, rng
        self._artwork = graphics or {}
        self.completed = {key for key in saved if isinstance(key, str)} if isinstance(saved, list) else set()
        self.art: dict[str, Sprite] = {}
        self.barriers: dict[str, Collider2D] = {}
        self.focus = ""
        self.progress = self.feedback_time = 0.
        self.feedback = ""
        self.activated = False
        self.start = next((item for item in features if item.kind == "race-start"), None)
        self.splits = sorted((item for item in features if item.kind == "race-split"), key=lambda item:item.options["order"])
        self.racing = self.won = False
        self.lap = self.split = 0
        self.elapsed = self.lap_start = 0.
        self.inside: set[str] = set()
        self.pending_builds: set[str] = set()
        self.prompt = Label("", layout=ScreenLayout(anchor=Anchor.BOTTOM_LEFT,
            inset_x=10, inset_y=21, height=8, reference_height=240, fit=(.75, 8/240)))
        self.race = Label("", layout=ScreenLayout(anchor=Anchor.TOP_LEFT,
            inset_x=10, inset_y=46, height=8, reference_height=240, fit=(.7, 8/240)))
        scene.add(self.prompt)
        scene.add(self.race)
        for feature in features:
            if feature.kind == "spawn":
                continue
            position = feature.position
            if feature.kind == "variant":
                choice = Random(f"{room}:{feature.id}:{feature.options['seed']}").randrange(2)
                if choice:
                    position = Vec2(feature.options["alternateX"], position.y)
            built = feature.kind == "build" and feature.id in self.completed
            if built and self._near_build(feature):
                self.pending_builds.add(feature.id)
            solid = feature.kind == "variant" or (built and feature.id not in self.pending_builds)
            custom = self._artwork.get(feature.id)
            sprite = Sprite(custom or feature_texture(feature.kind, solid), size=feature.size,
                            transform=Transform2D(position=position + feature.size * .5), layer=layer,
                            sampling="inherit" if custom else "nearest")
            scene.add(sprite, name=feature.id)
            self.art[feature.id] = sprite
            if solid:
                self._solid(feature)

    def _solid(self, feature: Feature) -> None:
        sprite = self.art[feature.id]
        collider = self.body.collider
        self.barriers[feature.id] = self.body.world.add(self.scene.entity(feature.id), sprite.transform,
            Box2D(feature.size.x, feature.size.y), layer=collider.layer | (collider.mask & -collider.mask))
        if not self.enabled(feature.id):
            self.body.world.set_enabled(self.barriers[feature.id], False)

    def snapshot(self) -> list[str]:
        return sorted(self.completed)

    def station_at(self, position: Vec2) -> Feature | None:
        return next((feature for feature in self.rows if feature.kind in STATIONS and feature.contains(position)
                     and self.enabled(feature.id)), None)

    def _near_build(self, feature: Feature) -> bool:
        position = self.body.position
        shape = self.body.collider.shape
        x, y = (shape.width * .5, shape.height * .5) if isinstance(shape, Box2D) else (shape.radius, shape.radius)
        return (feature.position.x - x <= position.x <= feature.position.x + feature.size.x + x
                and feature.position.y - y <= position.y <= feature.position.y + feature.size.y + y)

    def _record(self, name: str, feature: Feature, feedback: str, **data: Any) -> None:
        self.feedback, self.feedback_time = feedback, 1.5
        self.emit("mechanic." + name, feature.id, **data)

    def _station(self, feature: Feature, dt: float, controls: Controls) -> str:
        kind, opt, items = feature.kind, feature.options, feature.items
        held, pressed = controls.action_held("interact"), controls.action_pressed("interact")
        interaction = controls.action_label("interact")
        if kind == "hold":
            if held and not self.activated:
                self.progress += dt
                if self.progress >= opt["duration"]:
                    self.activated = True
                    self._record("completed", feature, "Completed", seconds=self.progress)
            elif not held:
                self.progress, self.activated = 0., False
            return f"Hold {interaction} • {min(100, int(100*self.progress/opt['duration']))}%"
        if kind == "charge":
            if held:
                self.progress = min(opt["duration"], self.progress + dt)
            elif self.progress:
                if controls.action_released("interact") and self.progress >= opt["minimum"]:
                    ratio = self.progress / opt["duration"]
                    self._record("charged", feature, f"Released at {ratio:.0%}", charge=ratio, seconds=self.progress)
                self.progress = 0.
            return f"Hold and release {interaction} • {self.progress/opt['duration']:.0%}"
        if kind == "timing":
            self.progress = (self.progress + dt) % opt["period"]
            ready = self.progress >= opt["period"] - opt["window"]
            if pressed:
                self._record("timed", feature, "Good timing" if ready else "Missed the window", success=ready)
                self.progress = 0.
            return f"Press {interaction} now" if ready else "Wait for the window"
        if feature.id in self.completed:
            return "Built" if kind == "build" else "Collected"
        if not pressed:
            return f"Press {interaction}"
        cost: dict[str, int] = {}
        if kind in ("craft", "build"):
            cost[items["costItem"]] = int(opt["cost"])
            if kind == "craft" and opt["costB"]:
                second = items["costItemB"]
                cost[second] = cost.get(second, 0) + int(opt["costB"])
        item = items.get("item", "")
        if kind == "loot":
            item = self.rng.choices([item, items["itemB"]], [opt["weight"], opt["weightB"]])[0]
        amount = int(opt.get("amount", 0))
        if not self.exchange(cost, {item: amount} if item else {}, feature.id):
            self._record("denied", feature, "Need materials", reason="materials")
            return "Need materials"
        if kind != "craft":
            self.completed.add(feature.id)
        if kind == "build":
            self.pending_builds.add(feature.id)
        event = {"resource":"gathered","craft":"crafted","build":"built","loot":"loot"}[kind]
        self._record(event, feature, f"+{amount} {item}" if item else "Construction complete",
                     **({"item":item, "amount":amount} if item else {}))
        return "Built" if kind == "build" else ""

    def _race(self, position: Vec2, dt: float) -> None:
        if self.start is None:
            return
        course = [self.start, *self.splits]
        inside = {gate.id for gate in course if gate.contains(position) and self.enabled(gate.id)}
        entered = inside - self.inside
        self.inside = inside
        if self.racing:
            self.elapsed += dt
        start = self.start
        laps = int(start.options["laps"])
        if self.racing and self.split < len(self.splits) and self.splits[self.split].id in entered:
            gate = self.splits[self.split]
            self.split += 1
            self.emit("race.split", gate.id, lap=self.lap + 1, elapsed=self.elapsed, seconds=self.elapsed-self.lap_start)
        if start.id in entered:
            if not self.racing:
                self.racing, self.won = True, False
                self.lap = self.split = 0
                self.elapsed = self.lap_start = 0.
                self.emit("race.started", start.id)
            elif self.split == len(self.splits):
                self.lap += 1
                self.emit("race.lap_completed", start.id, lap=self.lap, elapsed=self.elapsed, seconds=self.elapsed-self.lap_start)
                self.split = 0
                self.lap_start = self.elapsed
                if self.lap >= laps:
                    self.racing, self.won = False, True
                    self.emit("race.completed", start.id, lap=self.lap, elapsed=self.elapsed, seconds=self.elapsed)
        self.race.text = (f"Finish • {self.elapsed:.2f}s" if self.won else
                          f"Lap {self.lap+1}/{laps} • {self.elapsed:.2f}s" if self.racing else
                          "Cross the start gate")

    def step(self, dt: float, controls: Controls, *, allow_station: bool = True) -> None:
        position = self.body.position
        self._race(position, dt)
        for feature in self.rows:
            if feature.id in self.pending_builds and not self._near_build(feature):
                self._solid(feature)
                art = self.art[feature.id]
                if not self._artwork.get(feature.id):
                    art.texture = feature_texture(feature.kind, True)
                self.pending_builds.remove(feature.id)
        self.feedback_time = max(0, self.feedback_time - dt)
        nearby = self.station_at(position) if allow_station else None
        current = nearby.id if nearby else ""
        if current != self.focus:
            self.focus, self.progress, self.activated = current, 0., False
        text = self._station(nearby, dt, controls) if nearby else ""
        self.prompt.text = self.feedback if self.feedback_time else f"{nearby.label} • {text}" if nearby and text else ""
