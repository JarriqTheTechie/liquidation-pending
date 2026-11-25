"""Bind the duel, animated cast, camera, shrine and interface to the custom engine."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from math import atan2, cos, degrees, exp, hypot, radians, sin

import engine
from engine.geometry import Position, Scale, Transform
from engine.input import Controls, GamepadButton, Key
from engine.scene import Material, ModelInstance, SceneFile

from . import shrine
from .controls import read_command
from .duel import TICK, Command, Event, Fighter, Mission, Stage
from .duel_moves import CLIPS, LOCOMOTION
from .effects import Effects, Soundtrack
from .hud import Interface
from .renderer import run_mission


def look_at(camera: engine.Camera, eye: Position, subject: Position) -> None:
    v = subject - eye
    camera.position = eye
    camera.rotation_y_degrees = degrees(atan2(v.x, v.z))
    camera.pitch_degrees = degrees(atan2(v.y, hypot(v.x, v.z)))


@dataclass
class Performer:
    root: Transform
    model: ModelInstance
    state: int = -1

    def sync(self, f: Fighter, near: bool, paused: bool, distant_idle: bool) -> None:
        self.root.visible = f.visible and near
        self.root.position = f.position
        self.root.rotation_y_degrees = f.yaw
        playback = self.model.playback
        if not self.root.visible:
            if playback and playback.playing:
                playback.pause()
            self.state = -1
            return
        if self.state != f.action_id or playback is None or playback.name != f.clip:
            blend = (
                0.105
                if f.clip in LOCOMOTION
                else (0.05 if f.clip in ("Fall", "Hit", "Phase") else 0.025)
            )
            if distant_idle:
                playback = self.model.play(f.clip, loop=True)
            else:
                playback = self.model.crossfade(
                    f.clip, seconds=blend, loop=f.clip in LOCOMOTION
                )
            self.state = f.action_id
        wanted = (
            f.clip_time % playback.duration
            if playback.loop
            else min(f.clip_time, playback.duration)
        )
        if distant_idle:
            # The sentries are just a few pixels high across the far terrace.
            # Their idle poses can be held on sixes until the courier draws near.
            wanted = int(wanted * 10) / 10
        if abs(playback.time - wanted) > TICK * 0.65:
            playback.seek(wanted)
        if paused or distant_idle:
            playback.pause()
        elif not playback.playing and (
            playback.loop or wanted < playback.duration - TICK * 0.5
        ):
            playback.play()


class Stormbell:
    def __init__(self, *, cinematic: bool = False, mute: bool = False) -> None:
        self.cinematic = cinematic
        self.mission = Mission()
        self.scene = engine.Scene()
        self.controls = Controls(mouse_look=True)
        self.audio = None if mute else engine.Audio()
        self.sound = Soundtrack(self.audio)
        self.focus = Transform(position=self.mission.player.position + Position(y=1.13))
        self.camera = engine.ThirdPersonCamera(
            self.mission.world,
            self.focus,
            preferred_distance=3.80,
            direction=Position(y=0.20, z=-1),
            radius=0.18,
            layers=1,
            projection=engine.Perspective(vertical_fov_degrees=49, near=0.12, far=820),
        )
        self.level = SceneFile(
            scene=self.scene,
            camera=self.camera,
            collision=self.mission.world,
            assets=engine.AssetDirectory(shrine.ASSETS),
        )
        self.yaw = 0.0
        self.tilt = 11.0
        self.elapsed = 0.0
        self.hidden_hud = False
        self.shake = 0.0
        self.cast: dict[str, Performer] = {}
        shrine.add_scenery(self.scene, cinematic=cinematic)
        surface = Material(
            lit=True, casts_shadow=True, receives_shadow=True, sampling="mipmap"
        )
        for f in (self.mission.player, *self.mission.enemies):
            pose = Transform(position=f.position, rotation_y_degrees=f.yaw)
            self.scene.add(
                engine.Model(
                    f"models/actors/{f.model}.glb", transform=pose, material=surface
                ),
                name=f.id,
            )
            instance = self.level.model(f.id)
            for name, spec in CLIPS.items():
                if spec.markers:
                    instance.set_clip_events(name, spec.markers)
            self.cast[f.id] = Performer(pose, instance)
        # Training weapons and sheaths left on the offering benches by other travelers.
        for name, x, z, height, pitch, yaw in (
            ("courier_sword", -5.37, 3.6, 0.92, -12, 84),
            ("scabbard", -5.35, 3.87, 0.92, -12, 83),
            ("warden_spear", -6.44, 95.8, 1.12, -73, 14),
            ("sentinel_blade", -5.61, 95.8, 0.82, -54, 17),
            ("guardian_blade", -5.09, 95.6, 0.91, -60, 13),
        ):
            self.scene.add(
                engine.Model(
                    f"models/props/{name}.glb",
                    material=surface,
                    position=Position(x=x, y=shrine.ground(x, z) + height, z=z),
                    pitch_degrees=pitch,
                    rotation_y_degrees=yaw,
                )
            )
        self.clapper = Transform(
            position=Position(x=0.19, y=-0.15, z=-0.16),
            scale=Scale(x=0.56, y=0.56, z=0.56),
        )
        self.clapper.reparent(self.cast["courier"].model.part("Hips"))
        self.scene.add(
            engine.Model(
                "models/props/bell_clapper.glb",
                material=surface,
                transform=self.clapper,
            )
        )
        self.restored = False
        self.effects = Effects(self.scene, cinematic)
        self.hud = Interface(self.scene)
        self.last_events: tuple[Event, ...] = ()
        self.present((), initial=True)
        self.scene.on_update = self.update

    def _camera(self) -> None:
        m = self.mission
        p = m.player.position
        if m.stage == Stage.OPENING:
            t = min(1, m.phase_time / 6)
            look_at(
                self.camera,
                Position(x=4.1 - 6.4 * t, y=2.0 + 0.45 * t, z=-8.6 + 1.15 * t),
                Position(x=-0.35 + 0.7 * t, y=3.65 + 0.75 * t, z=8.0 + 4.0 * t),
            )
            return
        if m.stage in (Stage.ENDING, Stage.VICTORY):
            bell = shrine.BELL
            t = min(1, m.phase_time / 4)
            look_at(
                self.camera,
                bell + Position(x=-5.4 - 0.6 * t, y=2.1 + t, z=-6.8),
                bell + Position(y=2.55, z=-0.2),
            )
            return
        if m.paused:
            return
        camera = self.camera
        target = m.target
        if target and target.alive:
            v = target.position - p
            angle = degrees(atan2(v.x, v.z))
            change = (angle - self.yaw + 180) % 360 - 180
            self.yaw += change * (1 - exp(-9 * TICK))
            self.tilt += (12.0 - self.tilt) * (1 - exp(-4 * TICK))
            # Shoulder framing keeps both fighters apart in projection at blade range.
            right = Position(x=cos(radians(self.yaw)), z=-sin(radians(self.yaw)))
            desired = p + Position(y=1.17) + v.scaled(0.29) + right.scaled(0.27)
            separation = hypot(v.x, v.z)
            distance = min(5.1, 3.36 + separation * 0.20)
            # Turn toward a side view as the blades meet to preserve the opponent's tell.
            orbit = self.yaw + max(18.0, 47.0 - separation * 2.9)
        else:
            controls = self.controls
            self.yaw += controls.mouse_delta_x * 0.13 + controls.right_stick.x * 2.7
            self.tilt = max(
                -17.0,
                min(
                    51.0,
                    self.tilt
                    + controls.mouse_delta_y * 0.11
                    - controls.right_stick.y * 1.8,
                ),
            )
            self.yaw += (
                int(controls.held(Key.RIGHT)) - int(controls.held(Key.LEFT))
            ) * 1.9
            self.tilt = max(
                -17.0,
                min(
                    51.0,
                    self.tilt
                    + (int(controls.held(Key.DOWN)) - int(controls.held(Key.UP))) * 1.0,
                ),
            )
            right = Position(x=cos(radians(self.yaw)), z=-sin(radians(self.yaw)))
            desired = p + Position(y=1.16) + right.scaled(0.31)
            distance = 3.72
            orbit = self.yaw
        self.focus.position += (desired - self.focus.position).scaled(
            1 - exp(-18 * TICK)
        )
        if (self.focus.position - desired).length() > 5:
            self.focus.teleport(desired)
        a, b = radians(orbit), radians(self.tilt)
        camera.direction = Position(x=-sin(a) * cos(b), y=sin(b), z=-cos(a) * cos(b))
        camera.preferred_distance = distance
        camera.update(TICK)
        camera.pitch_degrees += self.shake * sin(self.elapsed * 66) * 0.68
        camera.rotation_y_degrees += self.shake * sin(self.elapsed * 48) * 0.36

    def present(self, events: tuple[Event, ...], *, initial: bool = False) -> None:
        m = self.mission
        if not m.paused:
            self.elapsed += TICK
        self.shake *= 0.83
        if any(e.kind in ("deflect", "phase", "shock", "bell_ring") for e in events):
            self.shake = 1.0
        for f in (m.player, *m.enemies):
            distance = (f.position - m.player.position).length()
            self.cast[f.id].sync(
                f,
                distance < (65 if self.cinematic else 48),
                m.paused or bool(m.hitstop),
                distance > 19 and f.free and not f.engaged,
            )
        self._camera()
        rung = m.stage in (Stage.ENDING, Stage.VICTORY)
        if rung != self.restored:
            self.restored = rung
            self.clapper.reparent(
                None if rung else self.cast["courier"].model.part("Hips")
            )
            self.clapper.position = (
                shrine.BELL + Position(y=2.25)
                if rung
                else Position(x=0.19, y=-0.15, z=-0.16)
            )
            self.clapper.scale = (
                Scale(x=1.25, y=1.25, z=1.25) if rung else Scale(x=0.56, y=0.56, z=0.56)
            )
        shrine.update_scenery(
            self.scene,
            self.elapsed,
            max(0, 1 - m.phase_time / 4) if m.stage == Stage.ENDING else 0,
        )
        if not m.paused:
            self.effects.update(m, self.camera, events)
        self.hud.update(m, self.controls, self.camera, hidden=self.hidden_hud)
        if not initial:
            self.sound.update(m, events)

    def advance(self, cmd: Command) -> None:
        self.last_events = self.mission.step(cmd)
        self.present(self.last_events)

    def update(self, dt: float) -> None:
        if self.controls.pressed(Key.BACKSPACE, GamepadButton.DPAD_LEFT) and (
            self.mission.paused or self.mission.stage in (Stage.VICTORY, Stage.DEFEAT)
        ):
            engine.request_quit()
            return
        self.advance(read_command(self.controls, self.yaw))

    def run(
        self,
        *,
        fullscreen: bool = False,
        on_frame: Callable[[float], None] | None = None,
    ) -> None:
        light = shrine.shrine_light(self.cinematic)
        if light.shadows:
            light = replace(
                light, shadows=replace(light.shadows, width=38, height=36, depth=95)
            )
        run_mission(
            self.level,
            self.controls,
            self.audio,
            light,
            lambda: self.mission.player.position,
            cinematic=self.cinematic,
            fullscreen=fullscreen,
            on_frame=on_frame,
        )
