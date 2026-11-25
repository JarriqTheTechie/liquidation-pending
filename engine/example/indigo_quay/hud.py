"""The market's objective, conversations, sword meters and illustrated pause menu."""

from __future__ import annotations

import json
from pathlib import Path

from engine.assets import load_png
from engine.geometry import WHITE, Color, Position
from engine.input import Controls, InputDevice
from engine.mesh_builder import AtlasRegion
from engine.scene import Camera, Scene
from engine.ui import Anchor, FilledRect, FontAtlas, Image, Label, ScreenLayout

from .mission import Mission, Stage

CREAM = Color(0.99, 0.96, 0.86)
GOLD = Color(1, 0.80, 0.53)
INDIGO = Color(0.06, 0.13, 0.19)
INK = Color(0.19, 0.14, 0.105)
UMBER = Color(0.38, 0.23, 0.12)
TL, BL, TR, CENTER = (
    Anchor.TOP_LEFT,
    Anchor.BOTTOM_LEFT,
    Anchor.TOP_RIGHT,
    Anchor.CENTER,
)


class Interface:
    def __init__(self, scene: Scene) -> None:
        self.layers: dict[str, list[ScreenLayout]] = {}
        self.active: set[str] = set()
        source = Path(__file__).parent / "assets/interface"
        data = json.loads((source / "type_metrics.json").read_text())
        font = FontAtlas(
            load_png(source / "wash_type.png"),
            {
                chr(i + 32): AtlasRegion(
                    i % 16 * 64 + 3, i // 16 * 64 + 6, max(6, round(a * 0.05) + 3), 49
                )
                for i, a in enumerate(data)
            },
        )

        def layout(
            group: str,
            anchor: Anchor,
            x: float,
            y: float,
            w: float | None,
            h: float,
            tint: Color = WHITE,
        ) -> ScreenLayout:
            item = ScreenLayout(
                anchor=anchor,
                inset_x=x,
                inset_y=y,
                width=w,
                height=h,
                tint=tint,
                visible=False,
                reference_height=1080,
            )
            self.layers.setdefault(group, []).append(item)
            return item

        def picture(
            group: str,
            anchor: Anchor,
            x: float,
            y: float,
            w: float,
            h: float,
            image: str,
        ) -> ScreenLayout:
            panel = layout(group, anchor, x, y, w, h)
            scene.add(Image("interface/" + image + ".png", layout=panel))
            return panel

        def label(
            group: str,
            anchor: Anchor,
            x: float,
            y: float,
            h: float,
            text: str = "",
            color: Color = CREAM,
        ) -> Label:
            item = Label(
                text,
                font=font,
                spacing=-2,
                layout=layout(group, anchor, x, y, None, h, color),
            )
            scene.add(item)
            return item

        def bar(
            group: str,
            anchor: Anchor,
            x: float,
            y: float,
            w: float,
            h: float,
            color: Color,
        ) -> ScreenLayout:
            rect = layout(group, anchor, x, y, w, h, color)
            scene.add(FilledRect(layout=rect))
            return rect

        self.paper_edge = picture("paper", CENTER, 0, 0, 1920, 1080, "paper_edge")
        self.objective_card = picture("route", TL, 15, 39, 520, 119, "parchment")
        bar("route", TL, 38, 60, 3, 75, UMBER)
        self.place = label("route", TL, 57, 53, 38, color=INK)
        self.goal = label("route", TL, 57, 103, 27, color=INK)
        self.help_strip = picture("help", BL, -6, 12, 1260, 70, "shade")
        self.hint = label("help", BL, 45, 40, 26)
        picture("title", BL, 0, 159, 650, 192, "shade")
        picture("title", BL, 40, 184, 548, 108, "wordmark")
        label("title", BL, 56, 164, 22, "MORNING AT THE FERRY", GOLD)
        picture("combat", BL, 0, 108, 530, 92, "shade")
        label("combat", BL, 43, 159, 22, "REN")
        bar("combat", BL, 44, 140, 230, 8, INDIGO)
        self.health = bar("combat", BL, 44, 140, 230, 8, Color(0.77, 0.35, 0.27))
        bar("combat", BL, 44, 128, 230, 4, INDIGO)
        self.guard = bar("combat", BL, 44, 128, 230, 4, GOLD)
        picture("lock", TL, 18, 163, 295, 65, "shade")
        self.foe = label("lock", TL, 50, 168, 24, color=CREAM)
        bar("lock", TL, 51, 203, 178, 5, INDIGO)
        self.enemy_hp = bar("lock", TL, 51, 203, 178, 5, Color(0.40, 0.77, 0.76))
        self.aim = label("target", TL, 0, 0, 28, "+", GOLD)
        self.dialogue_card = picture("talk", BL, 17, 24, 1560, 182, "parchment")
        self.name = label("talk", BL, 53, 145, 28, color=UMBER)
        self.lines = label("talk", BL, 53, 87, 30, color=INK)
        self.cont = label("talk", BL, 53, 42, 21, color=UMBER)
        picture("menu", CENTER, 0, 0, 1920, 1080, "closing")
        self.menu_edge = picture("menu_paper", CENTER, 0, 0, 1920, 1080, "paper_edge")
        picture("menu", TL, 78, 185, 770, 152, "wordmark")
        picture("menu", TL, 71, 346, 640, 345, "parchment")
        self.head = label("menu", TL, 99, 364, 45, color=INK)
        self.sub = label("menu", TL, 100, 442, 26, color=INK)
        self.resume = label("menu", TL, 100, 580, 30, color=UMBER)
        self.exit = label("menu", TL, 100, 640, 25, color=INK)

    def update(
        self,
        m: Mission,
        controls: Controls,
        camera: Camera,
        hidden: bool = False,
        *,
        watercolor: bool = True,
    ) -> None:
        groups: set[str] = set()
        self.paper_edge.width = self.menu_edge.width = 1080 * controls.viewport.aspect
        pad = controls.active_device is InputDevice.GAMEPAD
        enter = "D-pad down" if pad else "Enter"
        if not hidden and (m.paused or m.stage in (Stage.DEFEAT, Stage.COMPLETE)):
            groups.add("menu")
            if watercolor:
                groups.add("menu_paper")
            self.head.text = {
                Stage.DEFEAT: "Ren falls",
                Stage.COMPLETE: "The market reopens",
            }.get(m.stage, "Paused")
            self.sub.text = m.objective
            self.resume.text = (
                (("Start" if pad else "Esc") + "    Resume")
                if m.paused
                else enter
                + (
                    "    Visit again"
                    if m.stage == Stage.COMPLETE
                    else "    Retry from checkpoint"
                )
            )
            self.exit.text = (
                "D-pad left" if pad else "Backspace"
            ) + "    Leave the quay"
        elif not hidden:
            groups.add("route")
            if watercolor:
                groups.add("paper")
            z = m.player.position.z
            self.place.text = (
                "Ferry Landing"
                if z < 22
                else "Indigo Lane"
                if z < 62
                else "Canal Crossing"
                if z < 84
                else "Customs Square"
            )
            self.goal.text = m.objective
            self.objective_card.width = (
                max(
                    self.place.rectangle(1920, 1080)[2],
                    self.goal.rectangle(1920, 1080)[2],
                )
                + 78
            )
            if m.dialogue:
                groups.add("talk")
                self.name.text = m.speaker.upper()
                self.lines.text = ascii_type(m.dialogue)
                self.dialogue_card.width = max(
                    420, self.lines.rectangle(1920, 1080)[2] + 90
                )
                self.cont.text = enter + "    Continue"
            else:
                hint = m.hint
                if m.interaction_point:
                    hint = enter + "    " + hint
                elif m.stage == Stage.LANDING and m.stage_time < 13:
                    hint = (
                        "Left stick    Walk      Right stick    Look"
                        if pad
                        else "WASD    Walk      Mouse    Look      Ctrl    Jog"
                    )
                if hint:
                    groups.add("help")
                    self.hint.text = ascii_type(hint)
                    self.help_strip.width = (
                        self.hint.rectangle(1920, 1080)[2] * 1.20 + 99
                    )
            if m.stage == Stage.LANDING and m.stage_time < 4 and not m.dialogue:
                groups.add("title")
            if m.in_combat:
                groups.add("combat")
                self.health.width = 230 * max(0, m.player.hp / m.player.max_hp)
                self.guard.width = 230 * min(1, m.player.posture / m.player.max_posture)
                target = m.target
                if target and target.alive:
                    groups.add("lock")
                    self.foe.text = target.name
                    self.enemy_hp.width = 178 * max(0, target.hp / target.max_hp)
                    pt = camera.project(
                        target.position + Position(y=target.height * 0.77),
                        controls.viewport,
                    )
                    if pt:
                        scale = 1080 / controls.viewport.window_size[1]
                        self.aim.layout.inset_x = pt.x * scale - 7
                        self.aim.layout.inset_y = pt.y * scale - 14
                        groups.add("target")
        for key in groups.symmetric_difference(self.active):
            for item in self.layers[key]:
                item.visible = key in groups
        self.active = groups


_PUNCTUATION = {
    ord("’"): "'",
    ord("“"): '"',
    ord("”"): '"',
    ord("—"): " - ",
    ord("–"): "-",
    ord("…"): "...",
}


def ascii_type(line: str) -> str:
    return line.translate(_PUNCTUATION)
