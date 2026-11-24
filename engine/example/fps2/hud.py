"""Velvet Voltage readouts on a 1080p design grid."""

from typing import TYPE_CHECKING

from engine.assets import AssetDirectory
from engine.mesh_builder import AtlasRegion
from engine.ui import Anchor, Image, ScreenLayout

if TYPE_CHECKING:
    from .gameplay import Game


# The art was generated at 2x these coordinates. The central 4:3 area of the
# 1920x1080 frame holds all essential information, including at 960x540.
LEFT = -680
TOP = -497
BOTTOM = 424


class Hud:
    def __init__(self, assets: AssetDirectory) -> None:
        self.objects: list[Image] = []
        self._layouts: dict[str, ScreenLayout] = {}
        self._texture = assets.texture("hud.png")
        self._add("ready", (0, 600, 760, 308), -380, -154)
        self._add("won", (0, 200, 612, 180), -306, -90)
        self._add("lost", (0, 390, 612, 180), -306, -90)

        self._add("attack", (0, 0, 360, 78), LEFT, TOP)
        self._add("exit", (0, 86, 360, 78), LEFT, TOP)
        self._add("vitals", (390, 0, 306, 74), LEFT, BOTTOM)
        self._add("aim", (760, 24, 50, 50), -25, -25)
        self._add("hit", (816, 24, 50, 50), -25, -25)
        self._add("hurt", (874, 80, 128, 128), -64, -64)

        for index in range(10):
            self._add(f"bar-{index}", (760, 0, 20, 11), LEFT + 74 + 21 * index,
                      BOTTOM + 48)
        self._number_sprites("hp", 100, LEFT + 268, BOTTOM + 9, 1.0)
        self._number_sprites("enemies", 99, LEFT + 108, TOP + 44, 0.76)

    def _number_sprites(self, name: str, maximum: int, right_digit_x: float,
                        top: float, scale: float) -> None:
        for place in range(len(str(maximum))):
            largest = min(9, maximum // 10 ** place)
            for digit in range(largest + 1):
                self._add(f"{name}-{place}-{digit}", (390 + 22 * digit, 88, 20, 31),
                          right_digit_x - place * 20 * scale, top, scale=scale)

    def _add(self, key: str, rect: tuple[int, int, int, int], left: float, top: float,
             *, scale: float = 1.0) -> None:
        width, height = rect[2] * scale, rect[3] * scale
        layout = ScreenLayout(anchor=Anchor.CENTER, inset_x=left + width / 2, inset_y=top + height / 2,
                              width=width, height=height, reference_height=1080, visible=False)
        self._layouts[key] = layout
        self.objects.append(Image(self._texture, region=AtlasRegion(*(2 * value for value in rect)), layout=layout))

    def update(self, game: "Game", *, ready: bool = False) -> None:
        if ready:
            visible = {"ready"}
        elif game.state != "playing":
            visible = {game.state}
        else:
            visible = {"attack" if game.remaining else "exit", "vitals", "hit" if game.hit_time else "aim"}
            if game.hurt_time > 0:
                visible.add("hurt")
            segments = (game.health + 9) // 10
            visible.update(f"bar-{index}" for index in range(segments))
            visible.update(f"hp-{place}-{digit}" for place, digit in enumerate(reversed(str(game.health))))
            if game.remaining:
                digits = reversed(f"{game.remaining:02d}")
                visible.update(f"enemies-{place}-{digit}" for place, digit in enumerate(digits))

        for key, pose in self._layouts.items():
            pose.visible = key in visible
