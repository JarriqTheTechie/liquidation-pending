"""Placeable mechanisms and signal puzzles for fixed-tick 2D exploration rooms."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, isfinite, pi, radians, sin, sqrt
from typing import Any

from .assets import TextureData
from .character2d import CharacterController2D, PlatformerController2D
from .collision2d import Box2D, Collider2D
from .geometry import Color, WHITE
from .input import Controls
from .scene import Scene
from .ui import Anchor, Label, ScreenLayout
from .vector import VectorArtwork
from .world2d import Sprite, Transform2D, Vec2


_PIXEL = TextureData(width=1, height=1, rgba=b"\xff" * 4)
_IDLE = Color(.53, .77, .97)
_POWERED = Color(.64, .95, .46)
_HINGES = frozenset(("puzzle-hinge", "puzzle-bridge"))
_PENDULUMS = frozenset(("puzzle-rope", "puzzle-swing"))
_MOTION = _HINGES | _PENDULUMS | {"puzzle-pulley"}
_MANUAL = _MOTION | {"puzzle-emitter", "puzzle-device"}
_KINDS = _MOTION | {"puzzle-spring", "puzzle-switch", "puzzle-device", "puzzle-emitter", "puzzle-mirror", "puzzle-receiver"}
_OPTIONS: dict[str, dict[str, tuple[float, float, float]]] = {
    "puzzle-hinge": {"restAngle": (0, -180, 180), "activeAngle": (-75, -180, 180), "duration": (.6, .05, 20)},
    "puzzle-bridge": {"restAngle": (-65, -180, 180), "activeAngle": (0, -180, 180), "duration": (1, .05, 20)},
    "puzzle-rope": {"length": (56, 8, 800), "arc": (35, 1, 85), "period": (2.4, .25, 30)},
    "puzzle-swing": {"length": (76, 8, 800), "arc": (42, 1, 85), "period": (3, .25, 30)},
    "puzzle-pulley": {"travelX": (0, -2000, 2000), "travelY": (-64, -2000, 2000), "duration": (1.5, .05, 20)},
    "puzzle-spring": {"strength": (360, 1, 2000), "launchAngle": (0, -180, 180)},
    "puzzle-emitter": {"angle": (0, -180, 180), "beamRange": (480, 8, 4000)},
    "puzzle-mirror": {"angle": (45, -180, 180), "turn": (45, 1, 180)},
}


def _puzzle_sprite(kind: str, size: Vec2, *, center: Vec2 = Vec2(), layer: int = 0,
                   image: str | TextureData | VectorArtwork | None = None) -> Sprite:
    marker = kind not in _MOTION and kind != "puzzle-device"
    return Sprite(image or _PIXEL, size=size, tint=WHITE if image else _IDLE,
                  opacity=1. if image or not marker else .64,
                  transform=Transform2D(position=center), layer=layer)


@dataclass(frozen=True, slots=True)
class PuzzleSpec:
    id: str
    kind: str
    label: str
    position: Vec2
    size: Vec2
    inputs: tuple[str, ...]
    match_all: bool
    settings: dict[str, float]

    @property
    def center(self) -> Vec2:
        return self.position + self.size * .5

    @classmethod
    def read(cls, mechanics: Mapping[str, Any], size: Vec2, reserved: Iterable[str] = ()) -> tuple["PuzzleSpec", ...]:
        stages = mechanics.get("stages", [])
        if not isinstance(stages, list):
            raise ValueError("mechanics.stages must be an array")
        used = set(reserved)
        puzzles = []

        def number(row: dict[str, Any], key: str, bounds: tuple[float, float, float]) -> float:
            default, low, high = bounds
            value = row.get(key, default)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value) or not low <= value <= high:
                raise ValueError(f"Puzzle {row.get('id', '')} needs a finite {key} between {low:g} and {high:g}")
            return float(value)

        for row in stages:
            if not isinstance(row, dict):
                continue
            kind = row.get("kind")
            if not isinstance(kind, str) or kind not in _KINDS:
                continue
            key, label = row.get("id"), row.get("label", kind.removeprefix("puzzle-").title())
            if not isinstance(key, str) or not key.strip() or "/" in key or key in used:
                raise ValueError("Puzzle pieces need distinct local IDs")
            if not isinstance(label, str) or not label.strip():
                raise ValueError(f"Puzzle {key} needs a label")
            used.add(key)
            position = Vec2(number(row, "x", (0, 0, size.x)), number(row, "y", (0, 0, size.y)))
            extent = Vec2(number(row, "width", (24, 1, size.x)), number(row, "height", (18, 1, size.y)))
            if position.x + extent.x > size.x or position.y + extent.y > size.y:
                raise ValueError(f"Puzzle {key} must fit inside the room")
            inputs, mode = row.get("powerInput", "manual"), row.get("signalMode", "all")
            if not isinstance(inputs, str) or mode not in ("all", "any"):
                raise ValueError(f"Puzzle {key} needs local power source IDs and an all or any signal mode")
            sources = tuple(part.strip() for part in inputs.split(",") if part.strip() and part.strip() != "manual")
            if any("/" in source or source == key for source in sources):
                raise ValueError(f"Puzzle {key} power inputs must name other local pieces or switches")
            settings = {name: number(row, name, bounds) for name, bounds in _OPTIONS.get(kind, {}).items()}
            if kind == "puzzle-pulley":
                end = position + Vec2(settings["travelX"], settings["travelY"])
                if min(end.x, end.y) < 0 or end.x + extent.x > size.x or end.y + extent.y > size.y:
                    raise ValueError(f"Puzzle {key} pulley endpoint must fit inside the room")
            puzzles.append(cls(key, kind, label, position, extent, sources, mode == "all", settings))
        return tuple(puzzles)


@dataclass(slots=True)
class _Piece:
    spec: PuzzleSpec
    art: Sprite
    body: Collider2D | None = None
    cable: Sprite | None = None
    setting: bool = False
    powered: bool = False
    progress: float = 0.
    phase: float = 0.
    angle: float = 0.
    indicator: Sprite | None = None


def _unit(angle: float) -> Vec2:
    turn = radians(angle)
    return Vec2(cos(turn), sin(turn))


def _dot(a: Vec2, b: Vec2) -> float:
    return a.x * b.x + a.y * b.y


def _cross(a: Vec2, b: Vec2) -> float:
    return a.x * b.y - a.y * b.x


class RoomPuzzles:
    """Run local circuits, trace mirrors and animate kinematic puzzle colliders."""

    def __init__(self, rows: tuple[PuzzleSpec, ...], scene: Scene, body: CharacterController2D, layer: int,
                 *, emit: Callable[..., None], enabled: Callable[[str], bool],
                 read_switch: Callable[[str], bool], saved: object = None,
                 graphics: Mapping[str, str | TextureData | VectorArtwork] | None = None) -> None:
        self.scene, self.body, self.layer = scene, body, layer
        self.emit, self.enabled, self.read_switch = emit, enabled, read_switch
        self.pieces: dict[str, _Piece] = {}
        self.beams: list[Sprite] = []
        self.lit: set[str] = set()
        self._springs: set[str] = set()
        self.interaction_used = False
        self.prompt = Label("", layout=ScreenLayout(anchor=Anchor.BOTTOM_LEFT, inset_x=10, inset_y=33,
                            height=8, reference_height=240, fit=(.8, 8/240)))
        scene.add(self.prompt)
        state: Mapping[str, Any] = saved if isinstance(saved, dict) else {}
        images = graphics or {}
        for spec in rows:
            marker = spec.kind not in _MOTION and spec.kind != "puzzle-device"
            image = images.get(spec.id)
            art = _puzzle_sprite(spec.kind, spec.size, center=spec.center, layer=layer, image=image)
            entity = scene.add(art, name=spec.id)
            collider = None
            if not marker:
                player_collider = body.collider
                collider = body.world.add(entity, art.transform, Box2D(spec.size.x, spec.size.y),
                    layer=player_collider.mask & -player_collider.mask or player_collider.layer,
                    mask=player_collider.layer)
            cable = self._line_sprite(Color(.86, .69, .46)) if spec.kind in _PENDULUMS or spec.kind=="puzzle-pulley" else None
            defaults_on = spec.kind in _PENDULUMS or spec.kind == "puzzle-emitter"
            indicator = None
            if image and spec.kind not in ("puzzle-mirror", "puzzle-spring"):
                indicator = Sprite(_PIXEL, size=Vec2(5, 5), tint=_POWERED if defaults_on and not spec.inputs else _IDLE,
                                   transform=Transform2D(position=Vec2(spec.size.x*.5, -spec.size.y*.5),
                                                         parent=art.transform), layer=layer + 2)
                scene.add(indicator)
            former = state.get(spec.id)
            piece = _Piece(spec, art, collider, cable, defaults_on, angle=spec.settings.get("angle", 0.), indicator=indicator)
            if isinstance(former, dict):
                value = former.get("setting")
                if isinstance(value, bool):
                    piece.setting = value
                for field in ("angle", "progress", "phase"):
                    value = former.get(field)
                    if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value):
                        if field == "angle":
                            piece.angle = value % 360.
                        elif field == "progress":
                            piece.progress = max(0., min(1., value))
                        else:
                            piece.phase = value % (2*pi)
            self.pieces[spec.id] = piece
            self._pose(piece, 0.)
            if collider is not None and spec.kind in _MOTION:
                body.world.track_platform(collider)

    def snapshot(self) -> dict[str, Any]:
        return {key: {"setting": piece.setting, "angle": piece.angle, "progress": piece.progress, "phase": piece.phase}
                for key, piece in self.pieces.items()}

    def _line_sprite(self, tint: Color) -> Sprite:
        art = Sprite(_PIXEL, size=Vec2(1, 1), visible=False, tint=tint, layer=self.layer + 1)
        self.scene.add(art)
        return art

    @staticmethod
    def _line(sprite: Sprite, first: Vec2, last: Vec2, width: float) -> None:
        offset = last - first
        length = hypot(offset.x, offset.y)
        sprite.visible = length > .001
        if sprite.visible:
            sprite.size = Vec2(length, width)
            sprite.transform.position = first + offset * .5
            sprite.transform.rotation_degrees = degrees(atan2(offset.y, offset.x))

    def _signal(self, key: str) -> bool:
        piece = self.pieces.get(key)
        if piece is None:
            return self.read_switch(key)
        if not self.enabled(key):
            return False
        if piece.spec.kind == "puzzle-receiver":
            return key in self.lit
        return piece.powered if piece.spec.inputs else piece.setting

    def _contains(self, row: PuzzleSpec, point: Vec2, inset: float = 0.) -> bool:
        return (row.position.x - inset <= point.x <= row.position.x + row.size.x + inset and
                row.position.y - inset <= point.y <= row.position.y + row.size.y + inset)

    def _device_blocked(self, spec: PuzzleSpec) -> bool:
        shape = self.body.collider.shape
        padding = max(shape.width, shape.height)*.5 if isinstance(shape, Box2D) else shape.radius
        return self._contains(spec, self.body.position, padding)

    def _pose(self, piece: _Piece, elapsed: float) -> None:
        spec, art = piece.spec, piece.art
        kind, settings = spec.kind, spec.settings
        if kind in _HINGES or kind == "puzzle-pulley":
            previous = piece.progress
            target = 1. if piece.powered else 0.
            step = elapsed / settings["duration"]
            piece.progress += max(-step, min(step, target - previous))
            if piece.progress != previous and piece.progress == target:
                self.emit("puzzle.arrived", spec.id, active=piece.powered)
        if kind in _HINGES:
            angle = settings["restAngle"] + (settings["activeAngle"] - settings["restAngle"]) * piece.progress
            art.transform.position = spec.position + Vec2(0, spec.size.y*.5) + _unit(angle) * (spec.size.x*.5)
            art.transform.rotation_degrees = angle
        elif kind in _PENDULUMS:
            if piece.powered:
                piece.phase = (piece.phase + 2*pi * elapsed / settings["period"]) % (2*pi)
            angle = 90. + sin(piece.phase) * settings["arc"]
            anchor = spec.center - Vec2(0, settings["length"])
            art.transform.position = anchor + _unit(angle) * settings["length"]
            if piece.cable:
                self._line(piece.cable, anchor, art.transform.position, 2.)
        elif kind == "puzzle-pulley":
            art.transform.position = spec.center + Vec2(settings["travelX"], settings["travelY"]) * piece.progress
            if piece.cable:
                anchor = spec.center + Vec2(0, min(0., settings["travelY"]) - 28.)
                self._line(piece.cable, anchor, art.transform.position, 2.)
        elif kind == "puzzle-mirror":
            art.transform.rotation_degrees = piece.angle

    def _light(self) -> None:
        lit: set[str] = set()
        count = 0
        mirrors = [piece for piece in self.pieces.values() if piece.spec.kind == "puzzle-mirror" and self.enabled(piece.spec.id)]
        receivers = [piece.spec for piece in self.pieces.values()
                     if piece.spec.kind == "puzzle-receiver" and self.enabled(piece.spec.id)]
        for piece in self.pieces.values():
            if piece.spec.kind != "puzzle-emitter" or not piece.powered:
                continue
            start = piece.spec.center
            ray = _unit(piece.angle)
            remaining = piece.spec.settings["beamRange"]
            for _ in range(8):
                wall = self.body.world.raycast(start, ray, max_distance=remaining, layers=self.body.collider.mask,
                                               include_sensors=False, exclude=self.body.collider)
                distance = wall.distance if wall else remaining
                normal = None
                for mirror in mirrors:
                    tangent = _unit(mirror.angle)
                    cross = _cross(ray, tangent)
                    if abs(cross) < .00001:
                        continue
                    offset = mirror.spec.center - start
                    along = _cross(offset, tangent) / cross
                    across = _cross(offset, ray) / cross
                    if .01 < along < distance and abs(across) <= mirror.spec.size.x*.5:
                        distance, normal = along, Vec2(-tangent.y, tangent.x)
                for receiver in receivers:
                    offset = receiver.center - start
                    along = _dot(offset, ray)
                    side = abs(_cross(offset, ray))
                    radius = min(receiver.size.x, receiver.size.y)*.5
                    if side <= radius:
                        reach = sqrt(max(0., radius*radius - side*side))
                        if along+reach >= 0. and along-reach <= distance:
                            lit.add(receiver.id)
                end = start + ray * distance
                if count == len(self.beams):
                    self.beams.append(self._line_sprite(Color(1., .91, .48)))
                self._line(self.beams[count], start, end, 1.5)
                count += 1
                if normal is None:
                    break
                ray = ray - normal * (2 * _dot(ray, normal))
                start = end + ray * .02
                remaining -= distance + .02
                if remaining <= 0.:
                    break
        for art in self.beams[count:]:
            art.visible = False
        for key in sorted(self.lit ^ lit):
            self.emit("puzzle.light_changed", key, active=key in lit)
        self.lit = lit

    def begin(self, controls: Controls | None, seconds: float) -> None:
        """Apply input and move puzzle platforms before the character moves."""
        self.interaction_used = False
        focus = next((piece for piece in self.pieces.values() if self.enabled(piece.spec.id) and
            (piece.spec.kind in ("puzzle-switch", "puzzle-mirror") or
             not piece.spec.inputs and piece.spec.kind in _MANUAL) and
             self._contains(piece.spec, self.body.position, 12.)), None)
        self.prompt.text = f"E / X  {focus.spec.label}" if focus is not None and controls is not None else ""
        if focus is not None and controls is not None and controls.action_pressed("interact"):
            self.interaction_used = True
            if focus.spec.kind == "puzzle-mirror":
                focus.angle = (focus.angle + focus.spec.settings["turn"]) % 360.
            else:
                focus.setting = not focus.setting
                self.emit("puzzle.switch_changed", focus.spec.id, active=focus.setting)
        available = {key for key in self.pieces if self.enabled(key)}
        signals = {source: self._signal(source) for entry in self.pieces.values() for source in entry.spec.inputs}
        for key, piece in self.pieces.items():
            spec = piece.spec
            compare = all if spec.match_all else any
            powered = key in available and (compare(signals[source] for source in spec.inputs) if spec.inputs else piece.setting)
            if powered != piece.powered:
                piece.powered = powered
                self.emit("puzzle.power_changed", key, active=powered)
            self._pose(piece, seconds)
            if piece.cable and key not in available:
                piece.cable.visible = False
            if piece.body:
                closed = spec.kind != "puzzle-device" or not powered and not self._device_blocked(spec)
                self.body.world.set_enabled(piece.body, key in available and closed)
            piece.art.visible = key in available
            if spec.kind == "puzzle-device":
                piece.art.opacity = .21 if powered or not closed else 1.
        self._light()
        for key, piece in self.pieces.items():
            tone = _POWERED if piece.powered or key in self.lit else _IDLE
            if piece.art.texture is _PIXEL:
                piece.art.tint = tone
            if piece.indicator is not None:
                piece.indicator.visible = piece.art.visible
                piece.indicator.tint = tone

    def finish(self) -> None:
        """Activate spring pieces once per entry after resolving character contact."""
        shape = self.body.collider.shape
        platform = isinstance(self.body, PlatformerController2D)
        feet = self.body.position + (Vec2(0, shape.height*.5 if isinstance(shape, Box2D) else shape.radius)
                                     if platform else Vec2())
        springs = {key for key, piece in self.pieces.items() if piece.spec.kind == "puzzle-spring"
                   and self.enabled(key) and self._contains(piece.spec, feet, 2.)}
        entered = sorted(springs - self._springs)
        self._springs = springs
        if entered:
            key = entered[0]
            params = self.pieces[key].spec.settings
            launch = _unit(params["launchAngle"]) * params["strength"]
            if platform:
                launch = Vec2(self.body.velocity.x, -params["strength"])
            self.body.launch(launch)
            self.emit("puzzle.spring_activated", key)
