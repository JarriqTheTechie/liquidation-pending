"""The courier's field HUD, encounter prompts and end card in reference pixels."""

import json
from pathlib import Path

from engine.assets import TextureData, load_png
from engine.geometry import Color, Position
from engine.input import Controls, InputDevice
from engine.mesh_builder import AtlasRegion
from engine.scene import Camera, Scene
from engine.ui import Anchor, FilledRect, FontAtlas, Image, Label, Overlay, ScreenLayout

from .duel import Mission, Stage

ART = Path(__file__).with_name("assets") / "interface"
CREAM = Color(0.97, 0.92, 0.81)
GOLD = Color(0.91, 0.76, 0.50)
INK = Color(0.047, 0.073, 0.115)
TEAL = Color(0.39, 0.86, 0.84)
RED = Color(0.89, 0.33, 0.30)
TL, TR, BL, BR, CENTER = (
    Anchor.TOP_LEFT,
    Anchor.TOP_RIGHT,
    Anchor.BOTTOM_LEFT,
    Anchor.BOTTOM_RIGHT,
    Anchor.CENTER,
)
AREAS = {
    Stage.ASCENT: "Lantern Stair",
    Stage.BRIDGE: "Covered Bridge",
    Stage.APPROACH: "Pilgrim's Seal",
    Stage.BOSS: "Bell Court",
    Stage.BELL: "The Silent Summit",
}


class Interface:
    def __init__(self, scene: Scene) -> None:
        self.layers: dict[str, list[ScreenLayout]] = {}
        self.group = "play"
        sheet = load_png(ART / "hud.png")
        advances = json.loads((ART / "type.json").read_text())
        regions = {
            chr(i + 32): AtlasRegion(
                i % 16 * 64 + 3, 512 + i // 16 * 64 + 6, max(6, round(a * 0.05) + 3), 49
            )
            for i, a in enumerate(advances)
        }
        regions["\u00b7"] = regions["."]
        font = FontAtlas(sheet, regions)

        def add(item: Overlay) -> None:
            scene.add(item)
            if not hasattr(item, "layout"):
                raise TypeError("Stormbell HUD requires screen-space layout")
            self.layers.setdefault(self.group, []).append(item.layout)

        def box(
            anchor: Anchor,
            x: float,
            y: float,
            w: float,
            h: float,
            color: Color,
            opacity: float = 1.0,
        ) -> ScreenLayout:
            layout = ScreenLayout(
                anchor=anchor,
                inset_x=x,
                inset_y=y,
                width=w,
                height=h,
                reference_height=1080,
                tint=color,
                opacity=opacity,
            )
            add(FilledRect(layout=layout))
            return layout

        def image(
            source: str | TextureData,
            anchor: Anchor,
            x: float,
            y: float,
            w: float,
            h: float,
            region: tuple[int, int, int, int] | None = None,
        ) -> ScreenLayout:
            layout = ScreenLayout(
                anchor=anchor,
                inset_x=x,
                inset_y=y,
                width=w,
                height=h,
                reference_height=1080,
            )
            add(
                Image(
                    source,
                    region=AtlasRegion(*region) if region else None,
                    layout=layout,
                )
            )
            return layout

        def title(
            content: str,
            anchor: Anchor,
            x: float,
            y: float,
            height: float,
            color: Color = CREAM,
        ) -> Label:
            label = Label(
                content,
                font=font,
                spacing=-2,
                layout=ScreenLayout(
                    anchor=anchor,
                    inset_x=x,
                    inset_y=y,
                    height=height,
                    reference_height=1080,
                    tint=color,
                ),
            )
            add(label)
            return label

        self.group = "play"
        image(sheet, TL, 34, 35, 385, 83, (0, 0, 416, 77))
        image("interface/courier_portrait.png", TL, 41, 41, 63, 63)
        title("THE COURIER", TL, 116, 41, 24)
        box(TL, 118, 72, 254, 8, INK)
        self.health = box(TL, 118, 72, 254, 8, RED)
        box(TL, 118, 87, 254, 3, INK)
        self.posture = box(TL, 118, 87, 254, 3, GOLD)
        image(sheet, TR, 0, 0, 655, 120, (512, 369, 512, 80))
        image(sheet, BL, 0, 0, 1100, 111, (0, 369, 512, 80))
        self.area = title("", TR, 44, 37, 37)
        self.goal = title("", TR, 44, 79, 23, GOLD)
        self.help = title("", BL, 41, 36, 24)
        self.tip = title("", BL, 41, 67, 24, GOLD)
        self.group = "target"
        self.reticle = image(sheet, TL, 0, 0, 33, 33, (594, 20, 52, 52))
        self.group = "enemy"
        image(sheet, TR, 39, 125, 294, 48, (0, 92, 566, 62))
        self.enemy_name = title("", TR, 62, 129, 21)
        box(TR, 60, 157, 235, 4, INK)
        self.enemy_hp = box(TR, 60, 157, 235, 4, TEAL)
        self.group = "boss"
        image(sheet, CENTER, 0, 426, 575, 67, (0, 92, 566, 62))
        image("interface/guardian_portrait.png", CENTER, -252, 423, 54, 54)
        self.boss_name = title("", CENTER, 12, 415, 25)
        box(CENTER, 0, 439, 404, 6, INK)
        self.boss_hp = box(CENTER, 0, 439, 404, 6, RED)
        self.boss_posture = box(CENTER, 0, 450, 404, 3, GOLD)
        self.group = "open"
        image(sheet, BL, 77, 181, 558, 168, (0, 161, 560, 169))
        title("THE SILENT SUMMIT", BL, 88, 140, 32, GOLD)
        title("Carry the lost clapper to the mountain bell.", BL, 88, 97, 26)
        self.open_skip = title("", BR, 42, 34, 23)
        self.group = "menu"
        self.menu_paint = image("interface/summit.png", CENTER, 0, 0, 1920, 1080)
        box(TL, 0, 0, 1920, 1080, INK, 0.41)
        image(sheet, TL, 104, 234, 560, 169, (0, 161, 560, 169))
        self.head = title("", TL, 115, 447, 51)
        self.desc = title("", TL, 117, 516, 30, GOLD)
        self.choice = title("", TL, 118, 626, 28)
        self.more = title("", TL, 118, 674, 23, GOLD)
        self.group = "closing"
        title("The bell finds its voice.", CENTER, 0, 338, 47)
        self.group = ""
        self._visible: set[str] = set()
        for layouts in self.layers.values():
            for item in layouts:
                item.visible = False

    def update(
        self, game: Mission, controls: Controls, camera: Camera, *, hidden: bool = False
    ) -> None:
        pad = controls.active_device is InputDevice.GAMEPAD
        enter = "D-pad down" if pad else "Enter"
        stage = game.stage
        groups = set()
        if hidden:
            pass
        elif game.paused or stage in (Stage.VICTORY, Stage.DEFEAT):
            groups.add("menu")
            self.head.text = (
                "Mission complete"
                if stage == Stage.VICTORY
                else "The bell falls silent"
                if stage == Stage.DEFEAT
                else "Paused"
            )
            self.desc.text = (
                "The clapper is home. The valley answers."
                if stage == Stage.VICTORY
                else "Return to the last shrine seal."
                if stage == Stage.DEFEAT
                else game.objective
            )
            self.choice.text = (
                (("Start" if pad else "Esc") + "    Resume")
                if game.paused
                else enter
                + ("    Replay the duel" if stage == Stage.VICTORY else "    Retry")
            )
            self.more.text = (
                "D-pad left" if pad else "Backspace"
            ) + "    Leave the shrine"
        elif stage == Stage.OPENING:
            groups.add("open")
            self.open_skip.text = enter + "    Skip opening"
        elif stage == Stage.ENDING:
            groups.add("closing")
        else:
            groups.add("play")
            self.area.text = (
                game.trial.title if game.trial else AREAS.get(stage, "Stormbell")
            )
            self.goal.text = game.objective
            self.health.width = 254 * max(0, game.player.hp / game.player.max_hp)
            self.posture.width = 254 * min(
                1, game.player.posture / game.player.max_posture
            )
            self.help.text = (
                "West  Cut    North  Heavy    East  Parry    South  Dodge    D-pad up  Lock    Right  Cycle    Down  Interact"
                if pad
                else "LMB  Cut     RMB  Heavy     E  Parry     Space  Dodge     Tab  Lock     C  Cycle     Enter  Interact"
            )
            self.tip.text = (
                enter + "    Return the clapper"
                if stage == Stage.BELL
                else game.hint.replace("Interact", enter)
            )
            target = game.target
            if target and target.alive:
                aim = camera.project(
                    target.position + Position(y=target.height * 0.66),
                    controls.viewport,
                )
                if aim:
                    _, h = controls.viewport.window_size
                    self.reticle.inset_x = aim.x * 1080 / h - 16.5
                    self.reticle.inset_y = aim.y * 1080 / h - 16.5
                    groups.add("target")
                if target is not game.guardian:
                    groups.add("enemy")
                    self.enemy_name.text = (
                        "Spear Warden" if target.model == "warden" else "Blade Sentinel"
                    )
                    self.enemy_hp.width = 235 * max(0, target.hp / target.max_hp)
            if stage == Stage.BOSS or (
                game.trial and target is game.guardian and target.alive
            ):
                groups.add("boss")
                b = game.guardian
                self.boss_name.text = (
                    "Guardian of the Bell"
                    if b.phase == 1
                    else "Guardian of the Tempest"
                )
                self.boss_hp.width = 404 * max(0, b.hp / b.max_hp)
                self.boss_posture.width = 404 * min(1, b.posture / b.max_posture)
        for key in groups.symmetric_difference(self._visible):
            for layout in self.layers[key]:
                layout.visible = key in groups
        self._visible = groups
