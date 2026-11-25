"""Pooled world-space effects and positional audio driven by combat events."""

from dataclasses import replace
from math import cos, radians, sin
from pathlib import Path

from engine import Audio
from engine.assets import AssetDirectory, TextureData
from engine.geometry import MeshData, Position, Scale, Transform
from engine.scene import Camera, Material, Scene, SceneObject

from . import shrine
from .duel import TICK, Event, Mission, Stage

EFFECTS = Path(__file__).with_name("assets") / "effects"


class Flipbook:
    def __init__(
        self, scene: Scene, tex: TextureData, opacity: float = 1.0, *, row: int = 0
    ) -> None:
        rows = tex.height / (tex.width / 4)
        self.root = Transform(visible=False)
        self.pages = []
        panel = MeshData.panel(width=1, height=1)
        for frame in range(4):
            pose = Transform(visible=False)
            pose.reparent(self.root)
            mesh = MeshData(
                [
                    replace(
                        v,
                        u=(frame + 0.004 + 0.992 * v.u) / 4,
                        v=(row + 0.004 + 0.992 * v.v) / rows,
                    )
                    for v in panel.vertices
                ],
                panel.indices,
            )
            scene.add(
                SceneObject(
                    position=Position(),
                    mesh=mesh,
                    texture=tex,
                    transform=pose,
                    material=Material(
                        blend=True,
                        casts_shadow=False,
                        receives_shadow=False,
                        opacity=opacity,
                        sampling="linear",
                    ),
                )
            )
            self.pages.append(pose)
        self.age = self.length = 0.0
        self.flat = False

    def page(self, index: int) -> None:
        for i, p in enumerate(self.pages):
            p.visible = i == index

    def start(
        self,
        pos: Position,
        size: float,
        duration: float,
        roll: float = 0.0,
        flat: bool = False,
    ) -> None:
        self.age, self.length, self.flat = 0.0, duration, flat
        self.root.position = pos
        self.root.scale = Scale(x=size, y=size, z=size)
        self.root.roll_degrees = roll
        self.root.visible = True
        self.page(0)

    def advance(self, camera: Camera) -> None:
        if not self.root.visible:
            return
        self.age += TICK
        if self.age >= self.length:
            self.root.visible = False
            return
        self.root.rotation_y_degrees = (
            camera.rotation_y_degrees if not self.flat else 0.0
        )
        self.root.pitch_degrees = 90 if self.flat else camera.pitch_degrees
        self.page(min(3, int(4 * self.age / self.length)))


class Effects:
    def __init__(self, scene: Scene, cinematic: bool) -> None:
        atlas = AssetDirectory(EFFECTS)
        self.book = {
            name: Flipbook(scene, atlas.texture(name + ".png"))
            for name in (
                "blade_arc",
                "parry_star",
                "steel_contact",
                "posture_break",
                "shock_seal",
                "bell_wave",
            )
        }
        self.tell = Flipbook(scene, atlas.texture("shock_seal.png"), 0.87)
        self.bolt = Flipbook(scene, atlas.texture("shock_seal.png"), row=1)
        self.weather = [
            Flipbook(scene, atlas.texture("rain.png"), 0.48)
            for _ in range(3 if cinematic else 1)
        ]
        self.paper = Flipbook(scene, atlas.texture("paper.png"), 0.82)

    def update(self, m: Mission, cam: Camera, events: tuple[Event, ...]) -> None:
        actors = {a.id: a for a in (m.player, *m.enemies)}
        for event in events:
            a = actors[event.actor]
            if event.kind in ("swing", "shock"):
                if event.kind == "shock":
                    self.book["shock_seal"].start(
                        event.position + Position(y=0.05), 5.8, 0.48, flat=True
                    )
                    self.bolt.start(event.position + Position(y=3.18), 1, 0.36)
                    self.bolt.root.scale = Scale(x=4.1, y=7.0, z=1)
                else:
                    sign = -1 if a.clip in ("Attack2", "Light2") else 1
                    self.book["blade_arc"].start(
                        event.position,
                        2.2 if a.model == "guardian" else 1.55,
                        0.19,
                        sign * 25,
                    )
            elif event.kind in ("impact", "guard", "deflect", "riposte"):
                parry = event.kind in ("deflect", "riposte")
                if event.kind == "deflect":
                    self.book["blade_arc"].root.visible = False
                self.book["parry_star" if parry else "steel_contact"].start(
                    event.position, 2.0 if parry else 1.17, 0.28 if parry else 0.2
                )
            elif event.kind in ("break", "phase"):
                self.book["posture_break"].start(
                    a.position + Position(y=a.height * 0.61), 2.5, 0.35
                )
            elif event.kind == "bell_ring":
                self.book["bell_wave"].start(shrine.BELL + Position(y=3), 8.0, 1.7)
        for fx in self.book.values():
            fx.advance(cam)
        self.bolt.advance(cam)
        self.bolt.root.pitch_degrees = 0
        g = m.shock_center
        self.tell.root.visible = g is not None and m.shock_progress < 1.0
        if self.tell.root.visible and g is not None:
            self.tell.root.position = g + Position(y=0.035)
            self.tell.root.scale = Scale(x=5.85, y=5.85, z=5.85)
            self.tell.root.pitch_degrees = 90
            self.tell.page(min(3, int(m.shock_progress * 4)))
        yaw = radians(cam.rotation_y_degrees)
        right = Position(x=cos(yaw), z=-sin(yaw))
        front = Position(x=sin(yaw), z=cos(yaw))
        for i, fx in enumerate(self.weather):
            fx.root.visible = m.stage in (Stage.BRIDGE, Stage.BOSS) and not m.paused
            fx.root.position = (
                cam.position + front.scaled(6 + i * 2) + right.scaled((i % 3 - 1) * 3)
            )
            fx.root.scale = Scale(x=7.3, y=6.6, z=1.0)
            fx.root.rotation_y_degrees = cam.rotation_y_degrees
            fx.page((m.ticks // 4 + i) % 4)
        t = m.ticks * TICK
        paper = self.paper
        paper.root.visible = (
            m.stage not in (Stage.DEFEAT, Stage.VICTORY) and t % 7 < 4.1
        )
        paper.root.position = (
            m.player.position
            + front.scaled(5)
            + right.scaled(-4 + (t % 7) * 1.9)
            + Position(y=1.8 + 0.5 * sin(t))
        )
        paper.root.rotation_y_degrees = cam.rotation_y_degrees
        paper.root.scale = Scale(x=1.3, y=1.3, z=1.0)
        paper.page(m.ticks // 7 % 4)


class Soundtrack:
    def __init__(self, audio: Audio | None) -> None:
        self.audio = audio
        self.theme = ""
        self.rain = False
        if audio:
            for bus, level in (("score", 0.36), ("weather", 0.26), ("combat", 0.84)):
                audio.bus(bus).volume = level

    def update(self, m: Mission, events: tuple[Event, ...]) -> None:
        audio = self.audio
        if audio is None:
            return
        theme = "guardian_theme" if m.stage == Stage.BOSS else "ascent_theme"
        if theme != self.theme:
            if not self.theme:
                audio.play("audio/wind.wav", channel="wind", loop=True, bus="weather")
            audio.play(f"audio/{theme}.wav", channel="music", loop=True, bus="score")
            self.theme = theme
        rainy = m.stage in (Stage.BOSS, Stage.BRIDGE)
        if rainy != self.rain:
            if rainy:
                audio.play("audio/rain.wav", channel="rain", loop=True, bus="weather")
            else:
                audio.stop(channel="rain")
            self.rain = rainy
        for e in events:
            if e.kind == "step":
                cue = "wood_step" if 52 <= e.position.z <= 88 else "stone_step"
                volume = 0.32 if e.actor == "courier" else 0.21
            else:
                cue = {
                    "swing": "sword_air",
                    "impact": "impact",
                    "guard": "impact",
                    "deflect": "parry",
                    "break": "break",
                    "shock": "thunder",
                    "phase": "thunder",
                    "bell_ring": "bell",
                }.get(e.kind, "")
                volume = 0.9 if cue == "bell" else 0.70
            if cue:
                audio.play_at(
                    f"audio/{cue}.wav",
                    e.position,
                    min_distance=3.0,
                    max_distance=40.0,
                    volume=volume,
                    bus="combat",
                )
