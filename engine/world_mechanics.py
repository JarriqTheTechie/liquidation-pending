"""Room-based world schedules and inventory services."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from math import isfinite
from typing import Any, TypeGuard

from .assets import TextureData
from .geometry import Color
from .input import Controls
from .mechanic_stages import Stage
from .scene import Scene
from .ui import Anchor, Label, ScreenLayout
from .vector import VectorArtwork
from .world2d import Lighting2D, Sprite, Transform2D, Vec2


WORLD_KINDS = frozenset(("world-clock", "weather-cycle", "npc-schedule", "restock",
                        "shop", "barter", "storage", "production"))
STATIONS = frozenset(("shop", "barter", "storage", "production"))
WEATHER = ("Clear", "Rain", "Fog")
_MARKER = TextureData(width=3, height=3, rgba=bytes(
    channel for i in range(9) for channel in (149, 211, 174, 28 if i == 4 else 198)))
_RAIN = TextureData(width=1, height=1, rgba=b"\xb7\xda\xf2\x5a")


def station_sprite(size: Vec2, custom: str | TextureData | VectorArtwork | None = None) -> Sprite:
    return Sprite(custom or _MARKER, size=size, sampling="inherit" if custom else "nearest")


def rain_sprite(custom: str | TextureData | VectorArtwork | None = None) -> Sprite:
    return Sprite(custom or _RAIN, size=Vec2(4., 12.) if custom else Vec2(1., 9.),
                  transform=Transform2D(rotation_degrees=-14))


@dataclass(frozen=True, slots=True)
class WorldSpec:
    stages: tuple[Stage, ...]

    @classmethod
    def read(cls, stages: tuple[Stage, ...]) -> "WorldSpec | None":
        rows = tuple(row for row in stages if row.kind in WORLD_KINDS)
        for kind in ("world-clock", "weather-cycle"):
            if sum(row.kind == kind for row in rows) > 1:
                raise ValueError(f"Only one {kind} can be configured in a room")
        for row in rows:
            match row.kind:
                case "world-clock":
                    row.number("daySeconds", 180., minimum=1.)
                    row.number("startHour", 8., maximum=23.99)
                case "weather-cycle":
                    row.number("cycleHours", 4., minimum=.1)
                    row.whole("firstWeather", 0, maximum=2)
                case "npc-schedule":
                    row.text("target", "guard")
                    row.number("opens", 8., maximum=23.99)
                    row.number("closes", 18., maximum=23.99)
                case "restock":
                    row.text("target", "shop")
                    row.whole("everyDays", 1, minimum=1)
                    row.number("atHour", 8., maximum=23.99)
                case "storage":
                    row.text("item", "scrap")
                    row.whole("quantity", 1, minimum=1)
                    row.whole("capacity", 20, minimum=1)
                case "shop" | "barter" | "production":
                    row.text("item", "tool")
                    row.text("costItem", "coins" if row.kind == "shop" else "scrap")
                    row.whole("price", 2, minimum=1)
                    row.whole("quantity", 1, minimum=1)
                    if row.kind == "shop":
                        row.whole("stock", 5, minimum=1)
                    if row.kind == "production":
                        row.number("seconds", 5., minimum=.05)
        return cls(rows) if rows else None


@dataclass(slots=True)
class WorldState:
    elapsed: float = 0.
    hours: float | None = None
    day_seconds: float = 180.
    station: dict[str, float] = field(default_factory=dict)

    def snapshot(self) -> dict[str, Any]:
        return {"elapsed": self.elapsed, "hours": self.hours, "daySeconds": self.day_seconds,
                "station": dict(self.station)}

    def restore(self, data: object) -> None:
        if not isinstance(data, Mapping):
            return
        def number(value: object) -> TypeGuard[int | float]:
            return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) and value >= 0
        elapsed, hours = data.get("elapsed"), data.get("hours")
        day_seconds, stations = data.get("daySeconds"), data.get("station")
        if number(elapsed):
            self.elapsed = float(elapsed)
        if number(hours):
            self.hours = float(hours)
        if number(day_seconds) and day_seconds >= 1.:
            self.day_seconds = float(day_seconds)
        if isinstance(stations, Mapping):
            self.station = {key: float(value) for key, value in stations.items() if isinstance(key, str) and number(value)}


class RoomWorld:
    """Advance the game clock and use authored economy stations through regular inquiry and input."""

    def __init__(self, spec: WorldSpec, scene: Scene, room: str, layer: int, state: WorldState, *,
                 emit: Callable[..., None], enabled: Callable[[str], bool],
                 exchange: Callable[[Mapping[str, int], Mapping[str, int], str], bool],
                 quantity: Callable[[str], int], restock: Callable[[str], bool],
                 graphics: Mapping[str, str | TextureData | VectorArtwork] | None = None) -> None:
        self.spec, self.scene, self.room, self.state = spec, scene, room, state
        self.emit, self.enabled, self.exchange, self.quantity, self.restock_resource = emit, enabled, exchange, quantity, restock
        self.clock = next((row for row in spec.stages if row.kind == "world-clock"), None)
        self.weather = next((row for row in spec.stages if row.kind == "weather-cycle"), None)
        self.stations = {row.id: row for row in spec.stages if row.kind in STATIONS}
        self.schedules = tuple(row for row in spec.stages if row.kind == "npc-schedule")
        self.restockers = tuple(row for row in spec.stages if row.kind == "restock")
        if state.hours is None:
            state.hours = self.clock.number("startHour", 8., maximum=23.99) if self.clock else 8.
        if self.clock:
            state.day_seconds = self.clock.number("daySeconds", 180., minimum=1.)
        self.clock_running = bool(self.clock or self.weather or self.schedules or self.restockers)
        self.current_weather = ""
        self.on_duty: dict[str, bool] = {}
        self.was_on_duty: dict[str, bool] = {}
        self.last_lighting: Lighting2D | None = None
        self.base_lighting = scene.lighting2d
        self.feedback, self.feedback_until = "", 0.
        self.clock_label = Label("", layout=ScreenLayout(anchor=Anchor.TOP_LEFT,
            inset_x=10, inset_y=34, height=8, reference_height=240))
        self.prompt = Label("", layout=ScreenLayout(anchor=Anchor.BOTTOM_LEFT,
            inset_x=10, inset_y=32, height=8, reference_height=240, fit=(.85, 8/240)))
        if self.clock_running:
            scene.add(self.clock_label)
        if self.stations:
            scene.add(self.prompt)
        artwork = graphics or {}
        self.rain = []
        if self.weather is not None:
            rain = artwork.get(f"{self.weather.id}/rain")
            for _ in range(16):
                drop = rain_sprite(rain)
                drop.layer, drop.visible = layer + 20, False
                scene.add(drop)
                self.rain.append(drop)
        for row in spec.stages:
            custom = artwork.get(row.id)
            if row.id not in self.stations and not custom:
                continue
            marker = station_sprite(row.size, custom)
            marker.layer = layer - 1
            marker.transform.position = row.center
            scene.add(marker, name=row.id)
        self._schedules(False)

    def _key(self, stage: str, field_name: str) -> str:
        return f"{self.room}/{stage}:{field_name}"

    def is_on_duty(self, identity: str) -> bool:
        return self.on_duty.get(identity.removeprefix(self.room + "/"), True)

    def _schedules(self, announce: bool) -> None:
        hours = (self.state.hours or 0.) % 24
        self.on_duty.clear()
        for row in self.schedules:
            if not self.enabled(row.id):
                continue
            target = row.text("target", "guard")
            start, end = row.number("opens", 8.), row.number("closes", 18.)
            present = start == end or (start <= hours < end if start < end else hours >= start or hours < end)
            self.on_duty[target] = self.on_duty.get(target, False) or present
            if announce and self.was_on_duty.get(row.id, present) != present:
                self.emit("world.schedule_changed", row.id, target=target, present=present)
            self.was_on_duty[row.id] = present

    def _restocks(self, previous_hours: float) -> None:
        for row in self.restockers:
            if not self.enabled(row.id):
                continue
            hours = self.state.hours or 0.
            period = 24 * row.whole("everyDays", 1, minimum=1)
            offset = row.number("atHour", 8.)
            cycle = (hours - offset) // period
            key = self._key(row.id, "cycle")
            before = self.state.station.get(key, (previous_hours - offset) // period + 1) - 1
            self.state.station[key] = cycle + 1
            if cycle <= before:
                continue
            target = row.text("target", "shop")
            station = self.stations.get(target)
            if station is not None and station.kind == "shop":
                self.state.station.pop(self._key(target, "stock"), None)
            elif not self.restock_resource(target):
                continue
            self.emit("world.restocked", row.id, target=target)

    def station_at(self, point: Vec2) -> Stage | None:
        return next((row for row in self.stations.values() if self.enabled(row.id) and row.contains(point)), None)

    def _message(self, text: str) -> None:
        self.feedback, self.feedback_until = text, self.state.elapsed + 1.7

    def _station(self, row: Stage, controls: Controls) -> str:
        item = row.text("item", "scrap" if row.kind == "storage" else "tool")
        count = row.whole("quantity", 1, minimum=1)
        pressed = controls.action_pressed("interact")
        interaction = controls.action_label("interact")
        if row.kind == "storage":
            key = self._key(row.id, "stored")
            stored = int(self.state.station.get(key, 0))
            take = controls.action_held("storage.modifier")
            modifier = controls.action_label("storage.modifier")
            if pressed:
                capacity = row.whole("capacity", 20, minimum=1)
                amount = min(count, stored) if take else min(count, capacity-stored, self.quantity(item))
                if amount and self.exchange({} if take else {item: amount}, {item: amount} if take else {}, row.id):
                    self.state.station[key] = stored + (-amount if take else amount)
                    self.emit("economy.storage_changed", row.id, item=item, amount=int(self.state.station[key]))
                    self._message("Withdrawn" if take else "Deposited")
                else:
                    self._message("Nothing to withdraw" if take else "No room or supplies to deposit")
            return f"Store {item} ({stored}) | {interaction} deposit / {modifier}+{interaction} withdraw"
        cost_item = row.text("costItem", "coins" if row.kind == "shop" else "scrap")
        cost = row.whole("price", 2, minimum=1)
        if row.kind == "production":
            key = self._key(row.id, "ready")
            ready = self.state.station.get(key)
            if ready is not None:
                if self.state.elapsed < ready:
                    return f"Making {item} | {ready-self.state.elapsed:.1f}s"
                if pressed and self.exchange({}, {item: count}, row.id):
                    del self.state.station[key]
                    self.emit("economy.produced", row.id, item=item, amount=count)
                    self._message(f"Collected {item}")
                return f"{interaction} collect {item}"
            if pressed:
                if self.exchange({cost_item: cost}, {}, row.id):
                    self.state.station[key] = self.state.elapsed + row.number("seconds", 5., minimum=.05)
                    self.emit("economy.production_started", row.id, item=item, amount=count)
                else:
                    self._message(f"Need {cost} {cost_item}")
            return f"{interaction} make {item} for {cost} {cost_item}"
        stock_key = self._key(row.id, "stock")
        stock = int(self.state.station.get(stock_key, row.whole("stock", 5, minimum=1))) if row.kind == "shop" else None
        if stock == 0:
            return f"{item} out of stock"
        if pressed:
            if self.exchange({cost_item: cost}, {item: count}, row.id):
                if stock is not None:
                    self.state.station[stock_key] = stock - 1
                self.emit("economy.traded", row.id, item=item, amount=count)
                self._message(f"Received {count} {item}")
            else:
                self._message(f"Need {cost} {cost_item}")
        stock_note = f" ({stock} in stock)" if stock is not None else ""
        return f"{interaction} trade {cost} {cost_item} for {count} {item}{stock_note}"

    def _present(self, hours: float) -> None:
        time = hours % 24
        day = int(hours // 24) + 1
        hour, minute = int(time), int((time % 1) * 60)
        weather = ""
        if self.weather is not None and self.enabled(self.weather.id):
            row = self.weather
            index = int(hours / row.number("cycleHours", 4., minimum=.1)) + row.whole("firstWeather", 0, maximum=2)
            weather = WEATHER[index % len(WEATHER)]
            if self.current_weather and weather != self.current_weather:
                self.emit("world.weather_changed", row.id, previous=self.current_weather, value=weather)
        self.current_weather = weather
        self.clock_label.text = f"Day {day}  {hour:02d}:{minute:02d}" + (f"  {weather}" if weather else "")
        if self.scene.lighting2d is not self.last_lighting:
            self.base_lighting = self.scene.lighting2d
        base = self.base_lighting or Lighting2D()
        night = time < 6 or time >= 20
        factor = .58 if night else .82 if weather == "Rain" else .90 if weather == "Fog" else 1.
        self.last_lighting = Lighting2D(Color(base.ambient.red*factor, base.ambient.green*factor, base.ambient.blue*factor), base.lights)
        self.scene.lighting2d = self.last_lighting
        camera = self.scene.camera2d
        w, h = self.scene.viewport.window_size
        span_x, span_y = w / camera.zoom, h / camera.zoom
        for i, drop in enumerate(self.rain):
            drop.visible = weather == "Rain"
            if drop.visible:
                drop.transform.position = camera.position + Vec2((i*137 + self.state.elapsed*32) % span_x,
                    (i*83 + self.state.elapsed*(220+i%3*45)) % span_y)

    def step(self, seconds: float, point: Vec2, controls: Controls) -> None:
        self.state.elapsed += seconds
        before = self.state.hours or 0.
        hours = before + 24*seconds/self.state.day_seconds
        self.state.hours = hours
        if self.clock_running:
            if self.clock and int(before//24) != int(hours//24):
                self.emit("world.day_changed", self.clock.id, day=int(hours//24)+1)
            self._schedules(True)
            self._restocks(before)
            self._present(hours)
        station = self.station_at(point)
        help_text = self._station(station, controls) if station else ""
        self.prompt.text = self.feedback if self.state.elapsed < self.feedback_until else help_text
