"""SDL bindings for Alderwatch's walking controller, field recorder and scene."""

import gc
from dataclasses import replace
from math import atan2, degrees, exp, hypot, sin
from pathlib import Path

import engine
from engine.geometry import Position, Transform
from engine.input import Controls, GamepadButton, Key, MouseButton
from engine.scene import Drawable
from engine.ui import Image, Overlay

from .alpine_backdrop import alpine_divide
from .core_dressing import core_wilderness_objects, core_wilderness_obstacles
from .expedition import TRAILHEAD, Checkpoint, Expedition, Place
from .field_guide import direction, field_notes
from .field_map import field_map
from .forest_floor import survey_floor
from .hollow_floor import hollow_fern_objects
from .landmarks import landmark_objects, landmark_obstacles, sky_objects
from .layout import SUN_DIRECTION
from .renderer import run_forest
from .survey import Command, Survey
from .terrain import ground_objects
from .trail_materials import trail_texture
from .vegetation import forest_objects, trunk_obstacles
from .weather import ForestWeather
from .wilderness import World
from .wilderness_stream import WildernessStream, clip_core_ground
from .wildlife import BirdLife


class ForestGame:
    def __init__(
        self,
        *,
        mute: bool = False,
        expedition: Expedition | None = None,
        seed: int = 0,
        weather: str = "dynamic",
    ) -> None:
        self.expedition = expedition or Expedition.open(seed=seed)
        self.world = World(self.expedition.seed)
        self.weather = ForestWeather(self.expedition.seed, weather)
        self.stream = WildernessStream(self.world)
        self._core_obstacles = (
            *(
                (x, z, r)
                for x, z, r in trunk_obstacles()
                if self.world.water_at(x, z) is None
            ),
            *landmark_obstacles(),
            *core_wilderness_obstacles(),
        )
        self._stream_obstacles: tuple[tuple[float, float, float], ...] | None = None
        self.survey = Survey(self._core_obstacles, world=self.world)
        self.controls = Controls(mouse_look=True)
        self.camera = engine.Camera(
            projection=engine.Perspective(vertical_fov_degrees=61, near=0.16, far=650)
        )
        self.birds = BirdLife()
        self._core_anchor = Transform()
        for bird in self.birds.objects:
            node = bird.transform
            if node is not None and node.parent is None:
                node.reparent(self._core_anchor)
        self.sky_anchor = Transform()
        self.audio = None if mute else engine.Audio()
        self.ambience: str | None = None
        self.eye_bob = 0.0
        self.paused = self.journal = False
        self.notes: tuple[Overlay, ...] = ()
        clipped = survey_floor(self.world, clip_core_ground(ground_objects()))
        self.ground = [replace(o, transform=self._core_anchor) for o in clipped]
        self.plants = [
            replace(o, transform=self._core_anchor)
            for o in (
                *forest_objects(),
                *core_wilderness_objects(),
                *hollow_fern_objects(trail_texture("sword_fern")),
            )
            if self.world.water_at(o.position.x, o.position.z) is None
        ]
        landmarks = [
            replace(o, transform=self._core_anchor) for o in landmark_objects()
        ]
        self.shadow_casters = [*self.plants, *landmarks]
        self._core: list[Drawable] = [
            *self.ground,
            *landmarks,
            *self.plants,
            *self.birds.objects,
        ]
        self.sky = [replace(obj, transform=self.sky_anchor) for obj in sky_objects()]
        self.divide = alpine_divide(self.world, self._core_anchor)
        self.drawables: list[Drawable] = []
        self._show_core = False
        self._scene_dirty = True
        self.scene = engine.Scene()
        self.places = self.expedition.destinations()
        self.bearing = ""
        self.map_index = 0
        self.map_width = 192
        self.map_on_target = False
        self.map_plate: Image | None = None
        self._notice = ""
        self._notice_time = self._save_time = 0.0
        self._last_site = ""
        self._site_name = ""
        player = self.survey
        saved = self.expedition.restore()
        if saved:
            player.x, player.z = saved.x, saved.z
            player.yaw, player.pitch = saved.yaw, saved.pitch
            player.logged, player.distance_walked = saved.logged, saved.walked
            self.weather.clock, self.bearing = saved.clock, saved.bearing
        player.ground = self.world.height_at(player.x, player.z)
        water = self.world.water_at(player.x, player.z)
        player.depth = water.depth if water else 0.0
        self.weather.update(
            0,
            player.x,
            player.z,
            player.ground,
            water_proximity=self.world.water_proximity(player.x, player.z),
            valley_height=self.world.basin(
                *self.world.region(player.x, player.z)
            ).elevation,
        )
        if saved:
            self.weather.wetness = saved.wetness
        self._sync_world()
        if saved and player.settle_checkpoint():
            self._sync_world()
            self.save()
        self.present()

    def save(self) -> None:
        p = self.survey
        self.expedition.save(
            Checkpoint(
                p.x,
                p.z,
                p.yaw,
                p.pitch,
                p.distance_walked,
                p.logged,
                self.weather.clock,
                self.weather.wetness,
                self.bearing,
            )
        )
        self._save_time = 0.0

    def _sync_world(self) -> None:
        p = self.survey
        changed = self.stream.update(p.x, p.z)
        near = max(abs(p.x), abs(p.z)) < 265
        if changed or not self.drawables or near != self._show_core:
            self._show_core = near
            ox, oz = self.stream.origin
            self.weather.origin = ox, oz
            self._core_anchor.position = Position(x=-ox, z=-oz)
            self.drawables = [
                *(self._core if near else ()),
                *self.stream.terrain,
                *self.stream.water,
                *self.stream.plants,
                self.divide,
                *self.sky,
            ]
            self._scene_dirty = True
        if self.stream.obstacles is not self._stream_obstacles:
            self._stream_obstacles = self.stream.obstacles
            self.survey.set_stream_obstacles(self._stream_obstacles)
        self.expedition.explore(p.x, p.z)
        found = self.world.discovery_at(p.x, p.z)
        key = found.key if found else ""
        if found and key != self._last_site:
            place = Place(found.key, found.name, found.x, found.z, found.kind)
            if self.expedition.log(place):
                self.places.append(place)
                self._notice, self._notice_time = f"Discovered  /  {place.name}", 5.0
                self.save()
        self._last_site = key
        self._site_name = found.name if found else ""

    def present(self) -> None:
        player = self.survey
        self.camera.position = Position(
            x=player.x - self.stream.origin[0],
            y=player.ground + 1.69 + self.eye_bob,
            z=player.z - self.stream.origin[1],
        )
        self.camera.rotation_y_degrees, self.camera.pitch_degrees = (
            player.yaw,
            player.pitch,
        )
        self.sky_anchor.position = self.camera.position
        notes: tuple[Overlay, ...] = field_notes(
            player,
            paused=self.paused,
            journal=self.journal,
            tutorial=player.distance_walked < 12,
            habitat=(
                self.world.habitat_at(player.x, player.z)
                if max(abs(player.x), abs(player.z)) > 72
                else ""
            ),
            place_name=self._site_name,
        )
        if self.journal and not self.paused:
            target = self.places[self.map_index]
            if self.map_plate is None:
                self.map_plate = field_map(
                    self.world,
                    self.expedition,
                    player.x,
                    player.z,
                    player.yaw,
                    target,
                    self.places,
                    self.map_width,
                    center_on_target=self.map_on_target,
                )
            notes = (
                self.map_plate,
                *notes,
                engine.Text(
                    f"NORTH UP  /  {self.map_width} m across",
                    engine.Anchor.CENTER,
                    0,
                    -355,
                    2,
                ),
                engine.Text(
                    f"{target.name}  /  {hypot(target.x - player.x, target.z - player.z):.0f} m",
                    engine.Anchor.CENTER,
                    0,
                    325,
                    2,
                ),
                engine.Text(
                    "Arrows select / zoom    C center    E set bearing    Tab close",
                    engine.Anchor.CENTER,
                    0,
                    351,
                    2,
                ),
            )
        elif not self.paused:
            if self.bearing:
                dest = next(
                    (p for p in self.places if p.key == self.bearing), TRAILHEAD
                )
                dx, dz = dest.x - player.x, dest.z - player.z
                notes += (
                    engine.Text(
                        f"{dest.name}  {hypot(dx, dz):.0f} m {direction(degrees(atan2(dx, dz)))}",
                        engine.Anchor.TOP_RIGHT,
                        32,
                        58,
                        2,
                    ),
                )
            if self._notice_time > 0 or player.deep_water:
                text = (
                    "Deep water  /  Follow the bank to a ford"
                    if player.deep_water
                    else self._notice
                )
                notes += (engine.Text(text, engine.Anchor.BOTTOM_RIGHT, 32, 50, 2),)
        if self._scene_dirty or notes != self.notes:
            self.scene.replace([*self.drawables, *notes])
            self.notes = notes
            self._scene_dirty = False

    def _sound(self, name: str, *, channel: str, loop: bool = False) -> None:
        if self.audio:
            try:
                self.audio.play(name, channel=channel, loop=loop)
            except RuntimeError as error:
                print(f"Forest audio unavailable: {error}", flush=True)
                self.audio.stop(channel="ambience")
                self.audio.stop(channel="cue")
                self.audio = None

    def update(self, seconds: float) -> None:
        ctl, player = self.controls, self.survey
        if ctl.pressed(Key.ESCAPE):
            if self.journal:
                self.journal = False
                self.present()
                return
            if self.paused:
                engine.request_quit()
                return
            self.paused = True
            self.save()
            gc.collect(2)
            player.recorded_seconds = 0.0
            if self.audio:
                self.audio.stop(channel="ambience")
                self.audio.stop(channel="cue")
            self.ambience = None
            self.present()
            return
        if self.paused:
            if ctl.pressed(MouseButton.LEFT, Key.E, GamepadButton.SOUTH):
                self.paused = False
            self.present()
            return
        if not ctl.focused:
            player.recorded_seconds = 0.0
            return
        if ctl.pressed(Key.TAB, GamepadButton.NORTH):
            self.journal = not self.journal
            self.map_plate = None
            player.recorded_seconds = 0.0
            self.present()
            return
        if self.journal:
            change = int(ctl.pressed(Key.RIGHT, GamepadButton.EAST)) - int(
                ctl.pressed(Key.LEFT, GamepadButton.WEST)
            )
            zoom = int(ctl.pressed(Key.DOWN)) - int(ctl.pressed(Key.UP))
            recenter = ctl.pressed(Key.C)
            if change or zoom or recenter:
                if recenter:
                    self.map_on_target = not self.map_on_target
                self.map_index = (self.map_index + change) % len(self.places)
                self.map_width = max(96, min(6144, int(self.map_width * 2**zoom)))
                self.map_plate = None
            if ctl.pressed(Key.E, GamepadButton.SOUTH):
                self.bearing = self.places[self.map_index].key
                self.journal = False
                self.save()
            self.present()
            return
        if player.target is None and ctl.pressed(Key.R, GamepadButton.EAST):
            player.restart()
            self.journal = False
            self.eye_bob = 0.0
        was_recording = player.recorded_seconds > 0
        dt = min(seconds, 0.12)
        previous_distance = player.distance_walked
        turn = ctl.held(Key.RIGHT) - ctl.held(Key.LEFT) + ctl.right_stick.x
        tilt = ctl.held(Key.UP) - ctl.held(Key.DOWN) + ctl.right_stick.y
        logged = player.update(
            dt,
            Command(
                forward=ctl.held(Key.W) - ctl.held(Key.S) + ctl.left_stick.y,
                right=ctl.held(Key.D) - ctl.held(Key.A) + ctl.left_stick.x,
                turn=turn * dt * 95 + ctl.mouse_delta_x * 0.12,
                tilt=tilt * dt * 75 - ctl.mouse_delta_y * 0.12,
                run=ctl.held(Key.SPACE, GamepadButton.WEST),
                record=ctl.held(Key.E, GamepadButton.SOUTH),
            ),
        )
        self.weather.update(
            dt,
            player.x,
            player.z,
            player.ground,
            water_proximity=self.world.water_proximity(player.x, player.z),
            valley_height=self.world.basin(
                *self.world.region(player.x, player.z)
            ).elevation,
        )
        self._sync_world()
        self.weather.shelter = player.canopy_shelter()
        self._notice_time -= dt
        self._save_time += dt
        if logged or self._save_time >= 8:
            self.save()
        bob = (
            0.022 * sin(player.distance_walked * 6)
            if player.distance_walked > previous_distance
            else 0.0
        )
        self.eye_bob += (bob - self.eye_bob) * (1 - exp(-dt * 16.0))
        ambience = "rain-woods.wav" if self.weather.rain > 0.28 else "woods.wav"
        if ambience != self.ambience:
            self._sound(ambience, channel="ambience", loop=True)
            self.ambience = ambience
        if logged:
            self._sound("recorder.wav", channel="cue")
        elif not was_recording and player.recorded_seconds > 0:
            self._sound(f"station{player.logged + 1}.wav", channel="cue")
        elif was_recording and not player.recorded_seconds and self.audio:
            self.audio.stop(channel="cue")
        self.birds.update(dt, player.x, player.z)
        self.present()

    def run(self, *, fullscreen: bool = False) -> None:
        # The authored forest contains many long-lived Python mesh vertices.
        # Scanning them on every major collection stalled the walking thread.
        # New streamed objects continue to undergo normal cyclic collection.
        freeze_art = gc.get_freeze_count() == 0
        thresholds = gc.get_threshold()
        try:
            if freeze_art:
                gc.collect()
                gc.freeze()
            # Service old-generation cycles at pauses and exit. Reference counts
            # unload streamed tiles immediately; young cycles still collect as usual.
            gc.set_threshold(max(4500, thresholds[0]), max(16, thresholds[1]), 100000)
            self._run_window(fullscreen)
        finally:
            try:
                self.stream.close()
            finally:
                gc.set_threshold(*thresholds)
                if freeze_art:
                    gc.unfreeze()

    def _run_window(self, fullscreen: bool) -> None:
        run_forest(
            "Alderwatch | Forest Survey",
            scene=self.scene,
            camera=self.camera,
            controls=self.controls,
            audio=self.audio,
            asset_dir=Path(__file__).with_name("assets"),
            light=engine.DirectionalLight(direction=SUN_DIRECTION, ambient=0.63),
            ground=self.ground,
            weather=self.weather,
            sky=self.sky,
            canopy=self.plants,
            casters=self.shadow_casters,
            on_update=self.update,
            window_size=(1920, 1080),
            fullscreen=fullscreen,
        )
