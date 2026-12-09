"""Trusted data-only definitions, validation and room travel for editable 2D starters."""

from dataclasses import dataclass, field
import json
from math import exp, isfinite
from pathlib import Path
from typing import Self

import engine
from engine import Vec2
from .interaction_mechanics import PushableSpec
from .world2d import ArtProfile, art_profile
from .advanced_mechanics import Feature
from .object_mechanics import RoomObjectSpec
from .room_mechanics import RoomCombatSpec
from .coop_mechanics import CoopSpec
from .mechanic_stages import Stage
from .puzzle_mechanics import PuzzleSpec
from .route_mechanics import RouteMechanicsSpec
from .turn_mechanics import TurnSpec
from .world_mechanics import WorldSpec


@dataclass(frozen=True, slots=True)
class Starter:
    id: str
    label: str
    player: str
    clips: tuple[str, ...]
    kinds: tuple[str, ...]
    art_roles: tuple[str, ...]
    family: str


STORY_STARTERS = frozenset(("sideview", "sideview-action", "platformfighter"))
SIDEVIEW_ADVENTURE_STARTERS = frozenset(("sideview", "sideview-action"))

_SIDEVIEW_OBJECTS = ("spawn", "solid", "oneway", "lift", "door", "arrival", "zone", "switch", "plate")

STARTERS = {s.id: s for s in (
    Starter("empty-2d", "Empty 2D", "player", (), ("spawn", "solid", "door", "arrival", "zone", "switch", "plate"), (), "topdown"),
    Starter("bellhop", "Bellhop on the Breeze", "courier", ("idle", "walk", "jump"),
            ("spawn", "chime", "checkpoint", "goal", "beetle", "solid", "oneway", "hazard", "lift", "door", "arrival",
             "zone", "switch", "plate"),
            ("sky", "skyline", "platform", "chime", "vent", "beetle", "bell_tower", "logo"), "platformer"),
    Starter("depot", "Parcel Depot", "player", ("idle", "walk"), ("spawn", "pickup", "solid", "door", "arrival",
            "zone", "switch", "plate", "hazard", "checkpoint", "goal"),
            ("pickup", "door"), "topdown"),
    Starter("sideview", "Side-view Adventure", "player", ("idle", "walk", "jump"),
            _SIDEVIEW_OBJECTS, (), "platformer"),
    Starter("platformfighter", "Platform Fighter", "player", ("idle", "walk", "jump"),
            ("spawn", "solid", "oneway", "lift", "arrival"), (), "platformer"),
    Starter("sideview-action", "Side-view Action Adventure", "player", ("idle", "walk", "jump"),
            _SIDEVIEW_OBJECTS, (), "platformer"),
)}


_STUDIO_CATALOG = (
    ("bellhop", "Platformer", "Climb rooftops, ride lifts, and deliver bells.", "Create from starter",
     "My Platformer", "pixel-art", "bellhop", "Bellhop on the Breeze"),
    ("depot", "Top-down adventure", "Explore linked rooms, collect parcels, and chart a route.",
     "Create from Depot", "My Depot", "pixel-art", "depot", "Parcel Depot"),
    ("sideview", "Side-view adventure", "Build a story with camera shots, conversations, and scripted scenes.",
     "Create side-view adventure", "My Story Adventure", "vector", "sideview", "The Last Crossing"),
    ("platformfighter", "Platform fighter", "Author fighters, stages, training, and local versus matches.",
     "Create platform fighter", "My Platform Fighter", "pixel-art", "platformfighter", "Signal Yard"),
    ("sideview-action", "Side-view action adventure", "Explore, challenge a rival, and change the story through combat.",
     "Create action adventure", "My Action Adventure", "vector", "sideview-action", "The Harbor Trial"),
    ("adventure", "Continuous top-down adventure", "Build districts, contacts, missions, and campaign progression.",
     "Create continuous adventure", "My District Adventure", "vector", "adventure", "Beacon Route"),
)

_HOLLOWMERE_CATALOG = (
    ("hollowmere-lantern-post", "bellhop", "The Lantern Post", "Platformer",
     "Carry a lantern past wind and moving lifts to ring the hilltop bell."),
    ("hollowmere-underbriar", "sideview", "Underbriar", "Metroidvania",
     "Find the Rootwell ward and use its dodge to cross the chasm."),
    ("hollowmere-ashwake", "sideview-action", "Ashwake", "Soulslike",
     "Attune a shrine and read the warden’s attack patterns."),
    ("hollowmere-crooked-ferry", "sideview-action", "The Crooked Ferry", "2D action-adventure",
     "Follow the ferryman’s warning and fight through a haunted boathouse."),
    ("hollowmere-ledger", "adventure", "The Hollowmere Ledger", "2D adventure",
     "Investigate missing records and decide where the ledger belongs."),
)


def starter_catalog(*, include_empty: bool = False) -> list[dict[str, object]]:
    catalog: list[dict[str, object]] = []
    entries = _STUDIO_CATALOG
    if include_empty:
        entries += (("empty-2d", "2D", "", "Create empty 2D project", "Untitled Game", "pixel-art", "", ""),)
    for identity, category, description, create_label, default_name, profile, cover, example_name in entries:
        starter = STARTERS.get(identity)
        entry: dict[str, object] = dict(
            id=identity, label=starter.label if starter else "Continuous Top-down Adventure",
            player=starter.player if starter else "player", clips=list(starter.clips) if starter else [],
            kinds=list(starter.kinds) if starter else [], artRoles=list(starter.art_roles) if starter else [],
            movementFamily=starter.family if starter else "topdown",
            template=identity.replace("-", "_"), format="rooms" if starter else "continuous",
            category=category, description=description, createLabel=create_label,
            defaultName=default_name, defaultProfile=profile, coverKey=cover, exampleName=example_name,
            modes=["blank", "example"], idea=identity in ("bellhop", "depot"), story=identity in STORY_STARTERS,
            matches=identity == "platformfighter",
        )
        if identity == "adventure":
            from .adventure_ui import BINDINGS
            entry["screenBindings"] = sorted(BINDINGS)
        if identity == "platformfighter":
            entry["fighterRules"] = [
                dict(id="platform", label="Platform", defaultName=default_name, defaultProfile=profile,
                     description="Knockback and ring-outs", exampleName=example_name),
                dict(id="grounded", label="Grounded", template="grounded_fighter",
                     defaultName="My Grounded Fighter", defaultProfile="hand-painted",
                     description="Health and rounds", exampleName="Kiln Duel"),
            ]
        catalog.append(entry)
    base_starters = {entry["id"]: entry for entry in catalog}
    for identity, runtime, title, category, description in _HOLLOWMERE_CATALOG:
        catalog.append(dict(
            base_starters[runtime], id=identity, label=title, category=category,
            description=description, createLabel=f"Create {title}", defaultName=title,
            exampleName=title, template=identity.replace("-", "_"), defaultProfile="hand-painted",
            coverKey=identity, idea=False, tutorial=True, runtimeStarter=runtime,
        ))
    return catalog


Movement = engine.PlatformerSettings2D | engine.TopDownSettings2D


def _record(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(k, str) for k in value):
        raise ValueError("expected a JSON object")
    return value


def _records(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise ValueError("expected a JSON array")
    return [_record(row) for row in value]


def _text(row: dict[str, object], key: str) -> str:
    value = row[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a nonempty string")
    return value


def _number(row: dict[str, object], key: str, *, positive: bool = False) -> float:
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{key} must be a finite number")
    if positive and value <= 0:
        raise ValueError(f"{key} must be positive")
    return float(value)


def _relative(root: Path, name: str) -> str:
    path = Path(name)
    resolved = (root / path).resolve()
    if path.anchor or not resolved.is_relative_to(root):
        raise ValueError(f"{name!r} must be a relative project file")
    return path.as_posix()


def _movement_presets(doc: dict[str, object], settings: dict[str, object], starter: Starter
                      ) -> tuple[str, dict[str, Movement]]:
    family = doc.get("movementFamily", starter.family) if starter.id == "empty-2d" else starter.family
    if family not in ("topdown", "platformer"):
        raise ValueError("Choose topdown or platformer for movementFamily")

    def read(row: dict[str, object]) -> Movement:
        if family == "topdown":
            if "jump" in row:
                raise ValueError("a platformer movement preset cannot be used by a top-down starter")
            return engine.TopDownSettings2D(speed=_number(row, "speed"), acceleration=_number(row, "acceleration"),
                                            braking=_number(row, "braking"))
        return engine.PlatformerSettings2D(
            speed=_number(row, "speed"), jump=_number(row, "jump"), gravity=_number(row, "gravity"),
            acceleration=_number(row, "acceleration"), air_acceleration=_number(row, "airAcceleration"),
            braking=_number(row, "braking"), release_speed=_number(row, "releaseSpeed"),
            max_fall_speed=_number(row, "maxFallSpeed"), jump_buffer=_number(row, "jumpBuffer"),
            coyote_time=_number(row, "coyoteTime"))

    if starter.id == "bellhop" and "movementPresets" not in doc and "movementPreset" not in doc:
        legacy = {**settings, "braking": 1600, "releaseSpeed": 145, "maxFallSpeed": 500,
                  "jumpBuffer": .13, "coyoteTime": .095}
        return "Bellhop", {"Bellhop": read(legacy)}
    active = _text(doc, "movementPreset")
    presets = {}
    for name, value in _record(doc["movementPresets"]).items():
        if not name.strip():
            raise ValueError("movement preset names must be nonempty")
        try:
            presets[name] = read(_record(value))
        except (KeyError, ValueError) as error:
            raise ValueError(f"movement preset {name!r}: {error}") from error
    if active not in presets:
        raise ValueError(f"movementPreset {active!r} is missing from movementPresets")
    return active, presets


@dataclass(frozen=True, slots=True)
class Placement:
    id: str
    kind: str
    position: Vec2
    size: Vec2 = Vec2()
    patrol: float = 0
    speed: float = 0
    travel: Vec2 = Vec2()
    target_level: str = ""
    target_arrival: str = ""

    @classmethod
    def read(cls, row: dict[str, object]) -> "Placement":
        identity, kind = _text(row, "id"), _text(row, "kind")
        point = Vec2(_number(row, "x"), _number(row, "y"))
        if kind in ("solid", "oneway", "hazard", "lift", "door", "zone", "switch", "plate"):
            size = Vec2(_number(row, "width", positive=True), _number(row, "height", positive=True))
            if kind == "door":
                return cls(identity, kind, point, size, target_level=_text(row, "targetLevel"),
                           target_arrival=_text(row, "targetArrival"))
            if kind == "lift":
                travel = Vec2(_number(row, "travelX"), _number(row, "travelY"))
                if travel == Vec2():
                    raise ValueError(f"lift {identity!r} requires nonzero travel")
                return cls(identity, kind, point, size, speed=_number(row, "speed", positive=True), travel=travel)
            return cls(identity, kind, point, size)
        if kind == "beetle":
            return cls(identity, kind, point, patrol=_number(row, "range", positive=True),
                       speed=_number(row, "speed", positive=True))
        if kind not in ("spawn", "chime", "checkpoint", "goal", "pickup", "arrival"):
            raise ValueError(f"unknown gameplay object kind {kind!r}")
        return cls(identity, kind, point)


@dataclass(frozen=True, slots=True)
class Course:
    id: str
    name: str
    width: float
    height: float
    spawn: Vec2
    objects: tuple[Placement, ...]
    combat: RoomCombatSpec | None = None
    props: tuple[PushableSpec, ...] = ()
    room_objects: RoomObjectSpec | None = None
    features: tuple[Feature, ...] = ()
    routes: RouteMechanicsSpec | None = None
    puzzles: tuple[PuzzleSpec, ...] = ()
    turns: TurnSpec | None = None
    world: WorldSpec | None = None
    coop: CoopSpec | None = None
    graphics: dict[str, str] = field(default_factory=dict)

    @property
    def goal(self) -> Vec2:
        return self.matching("goal")[0].position

    def matching(self, *kinds: str) -> tuple[Placement, ...]:
        return tuple(obj for obj in self.objects if obj.kind in kinds)


@dataclass(frozen=True, slots=True)
class StarterProject:
    root: Path
    title: str
    levels: dict[str, str]
    start_level: str
    movement_preset: str
    movement_presets: dict[str, Movement]
    camera_view_height: float
    camera_follow: float
    art: dict[str, str]
    starter: str
    pickup_label: str = "Parcels"
    art_profile: ArtProfile = "pixel-art"
    blank: bool = False
    mobility: engine.MobilitySettings2D = engine.MobilitySettings2D()
    camera_follow_enabled: bool | None = None
    camera_bounds_enabled: bool | None = None

    @property
    def movement(self) -> Movement:
        return self.movement_presets[self.movement_preset]

    def follow_blend(self, seconds: float, *, snap: bool = False) -> float:
        if snap:
            return 1.
        return 0. if self.camera_follow_enabled is False else 1. - exp(-self.camera_follow * seconds)

    @classmethod
    def load(cls, root: Path) -> Self:
        root = root.resolve()
        path = root / "game.json"
        try:
            doc = _record(json.loads(path.read_text(encoding="utf-8")))
            starter_id = _text(doc, "starter") if "starter" in doc else "bellhop"
            if starter_id not in STARTERS:
                raise ValueError(f"unknown starter {starter_id!r}")
            starter = STARTERS[starter_id]
            if "mechanicBindings" in doc:
                from .mechanic_bindings import MechanicBindings
                MechanicBindings.read(doc["mechanicBindings"], starter_id)
            rows = _records(doc["levels"])
            levels = {_text(row, "id"): _relative(root, _text(row, "path")) for row in rows}
            start = _text(doc, "startLevel")
            if start not in levels or len(rows) != len(levels):
                raise ValueError("campaign needs unique level IDs and a listed startLevel")
            settings = _record(doc["settings"])
            active, presets = _movement_presets(doc, settings, starter)
            images = _record(doc["art"])
            art = {key: _relative(root, _text(images, key)) for key in dict.fromkeys((*starter.art_roles, *images))}
            view_height = _number(settings, "cameraViewHeight", positive=True)
            follow = _number(settings, "cameraFollow", positive=True)
            flags: dict[str, bool] = {}
            for key in ("cameraFollowEnabled", "cameraBoundsEnabled"):
                if key in settings:
                    value = _number(settings, key)
                    if value not in (0., 1.):
                        raise ValueError(f"{key} must be zero or one")
                    flags[key] = bool(value)
            defaults = engine.MobilitySettings2D()
            mobility = engine.MobilitySettings2D(
                sprint_multiplier=_number(settings, "sprintMultiplier") if "sprintMultiplier" in settings else defaults.sprint_multiplier,
                dodge_speed=_number(settings, "dodgeSpeed") if "dodgeSpeed" in settings else defaults.dodge_speed,
                dodge_duration=_number(settings, "dodgeDuration") if "dodgeDuration" in settings else defaults.dodge_duration,
                dodge_cooldown=_number(settings, "dodgeCooldown") if "dodgeCooldown" in settings else defaults.dodge_cooldown,
            )
            label = _text(doc, "pickupLabel") if "pickupLabel" in doc else "Parcels"
            blank = doc.get("blank", False)
            if not isinstance(blank, bool):
                raise ValueError("blank must be a boolean")
            return cls(root, _text(doc, "title"), levels, start, active, presets, view_height, follow, art, starter_id,
                       label, art_profile(doc.get("artProfile", "pixel-art")), blank, mobility=mobility,
                       camera_follow_enabled=flags.get("cameraFollowEnabled"),
                       camera_bounds_enabled=flags.get("cameraBoundsEnabled"))
        except (ValueError, OSError, KeyError) as error:
            raise ValueError(f"{path}: {error}") from error

    def course(self, level_id: str) -> Course:
        if level_id not in self.levels:
            raise ValueError(f"Unknown level {level_id!r}; choose from {', '.join(self.levels)}")
        path = self.root / self.levels[level_id]
        try:
            doc = _record(json.loads(path.read_text(encoding="utf-8")))
            if _text(doc, "id") != level_id:
                raise ValueError("level id differs from the campaign entry")
            objects = tuple(Placement.read(row) for row in _records(doc["objects"]))
            for item in objects:
                if item.kind not in STARTERS[self.starter].kinds:
                    raise ValueError(f"{item.kind!r} is not supported by the {self.starter} starter")
            if len({item.id for item in objects}) != len(objects):
                raise ValueError("gameplay object IDs must be unique")
            spawn = [item.position for item in objects if item.kind == "spawn"]
            goal = [item.position for item in objects if item.kind == "goal"]
            if len(spawn) != 1 and not (self.starter == "empty-2d" and not spawn):
                raise ValueError("level requires one spawn")
            if self.starter == "bellhop" and len(goal) != 1:
                raise ValueError("Bellhop level requires one goal")
            size = Vec2(_number(doc, "width", positive=True), _number(doc, "height", positive=True))
            mechanics = _record(doc.get("mechanics", {}))
            graphics = {}
            for key, value in _record(mechanics.get("graphics", {})).items():
                if not key.strip() or not isinstance(value, str) or Path(value).suffix.lower() not in (".png", ".svg"):
                    raise ValueError("Mechanic graphics need named PNG or SVG project artwork")
                graphics[key] = _relative(self.root, value)
            combat = RoomCombatSpec.read(mechanics)
            prop_ids = {obj.id for obj in objects} | {STARTERS[self.starter].player}
            if combat is not None:
                prop_ids.update(enemy.id for enemy in combat.enemies)
            if any(mechanics.get(key) for key in ("props", "objects", "sockets", "surfaces", "features", "player", "stages")):
                artwork = _records(_record(doc.get("world2d", {})).get("entities", []))
                prop_ids.update(str(row["name"]) for row in artwork if row.get("name"))
            player = _record(mechanics.get("player", {}))
            for power_up in _records(player.get("powerUps", [])):
                name = _text(power_up, "id")
                if name in prop_ids:
                    raise ValueError(f"Duplicate room object {name!r}")
                prop_ids.add(name)
            props = PushableSpec.read(mechanics, size, prop_ids)
            prop_ids.update(prop.id for prop in props)
            room_objects = RoomObjectSpec.read(mechanics, size, prop_ids)
            if room_objects is not None:
                prop_ids.update(spec.area.id for spec in room_objects.objects)
                prop_ids.update(spec.area.id for spec in room_objects.sockets)
                prop_ids.update(spec.area.id for spec in room_objects.surfaces)
            features = Feature.read(mechanics, size, prop_ids)
            prop_ids.update(feature.id for feature in features)
            stages = Stage.read(mechanics, size, prop_ids)
            coop = CoopSpec.read(stages)
            if coop and ("player-two" in prop_ids or any(row.id == "player-two" for row in stages)):
                raise ValueError("Local co-op reserves the player-two ID")
            if (props or room_objects or features or stages) and self.starter == "platformfighter":
                raise ValueError("Room mechanics belong to exploration rooms")
            return Course(level_id, _text(doc, "name"), size.x, size.y, spawn[0] if spawn else Vec2(), objects,
                          combat=combat, props=props, room_objects=room_objects, features=features,
                          routes=RouteMechanicsSpec.read(mechanics, size, prop_ids),
                          puzzles=PuzzleSpec.read(mechanics, size, prop_ids),
                          turns=TurnSpec.read(list(row.fields for row in stages)),
                          world=WorldSpec.read(stages), coop=coop, graphics=graphics)
        except (ValueError, OSError, KeyError) as error:
            raise ValueError(f"{path}: {error}") from error

    def open(self, level_id: str) -> tuple[engine.SceneFile, Course]:
        course = self.course(level_id)
        return self._scene(level_id), course

    def _scene(self, level_id: str) -> engine.SceneFile:
        required = [] if self.starter == "empty-2d" else [STARTERS[self.starter].player]
        level = engine.load_scene(self.root / self.levels[level_id], required_entities=required)
        level.scene.art_profile = self.art_profile
        return level


def validate_project(root: Path) -> StarterProject:
    """Check both ends of every door and preflight the starter's scenes, clips and artwork."""
    project = StarterProject.load(root)
    rooms = RoomSession(project)
    definition = STARTERS[project.starter]
    for room_id in rooms.courses:
        level = project._scene(room_id)
        combat = rooms.courses[room_id].combat
        if combat is not None:
            if project.starter == "platformfighter":
                raise ValueError(f"{room_id}: room combat belongs to exploration rooms")
            combat.validate_scene(level.scene, definition.player)
        if definition.clips:
            actor = level.scene.get(level.scene.entity(definition.player))
            if not isinstance(actor, (engine.Sprite, engine.CutoutRig)) or not set(definition.clips).issubset(actor.clips):
                raise ValueError(f"{room_id}: the {definition.player} needs {', '.join(definition.clips)} animation clips")
        try:
            level.scene._preflight(level.assets)
        except (ValueError, RuntimeError) as error:
            raise ValueError(f"{room_id}: {error}") from error
    assets = engine.AssetDirectory(root)
    for image in set(project.art.values()).union(*(room.graphics.values() for room in rooms.courses.values())):
        assets.artwork(image)
    return project


@dataclass(slots=True)
class RoomProgress:
    collected: set[int] = field(default_factory=set)
    defeated: set[int] = field(default_factory=set)
    checkpoint: int = -1
    goals: set[str] = field(default_factory=set)


class RoomSession:
    """Resolve data-authored links and retain each room's progress for one play session."""

    def __init__(self, project: StarterProject) -> None:
        self.courses = {key: project.course(key) for key in project.levels}
        self.progress: dict[str, RoomProgress] = {}
        self._arrivals = {(key, marker.id): marker.position for key, room in self.courses.items()
                          for marker in room.matching("arrival")}
        self._doors = {key: room.matching("door") for key, room in self.courses.items()}
        for key, doors in self._doors.items():
            for door in doors:
                if (door.target_level, door.target_arrival) not in self._arrivals:
                    raise ValueError(f"{key}: door {door.id!r} targets missing arrival "
                                     f"{door.target_level!r}/{door.target_arrival!r}")

    def door_at(self, room_id: str, center: Vec2, actor_size: Vec2) -> Placement | None:
        half = actor_size * .5
        return next((d for d in self._doors[room_id]
                     if d.position.x - half.x <= center.x <= d.position.x + d.size.x + half.x
                     and d.position.y - half.y <= center.y <= d.position.y + d.size.y + half.y), None)

    def destination(self, door: Placement) -> tuple[str, Vec2]:
        return door.target_level, self._arrivals[door.target_level, door.target_arrival]
