"""Bay 01 readouts in logical pixels at a reference height of 540."""

from engine.assets import AssetDirectory
from engine.mesh_builder import AtlasRegion
from engine.ui import Anchor, FontAtlas, Image, Label, ScreenLayout, TextAlign

from .gameplay import RangeGame


class Hud:
    def __init__(self, assets: AssetDirectory) -> None:
        self.objects: list[Image | Label] = []
        self._layouts: dict[str, ScreenLayout] = {}
        self._texture = assets.texture("hud.png")

        for hits in range(8):
            rect = (190 * (hits % 2), 30 * (hits // 2), 184, 26)
            self._sprite(f"progress-{hits}", rect, y=242)
        for index, feedback in enumerate(("idle", "hit", "miss")):
            self._sprite(feedback, (index * 32, 478, 30, 30))
        for index, rank in enumerate(("perfect", "precision", "qualified")):
            self._sprite(rank, (0, 122 + 105 * index, 306, 102))

        digits = {str(digit): AtlasRegion(digit * 32, 888, 32, 52) for digit in range(10)}
        self.accuracy = Label("", font=FontAtlas(self._texture, digits), spacing=-4, align=TextAlign.RIGHT,
                              wrap_width=88, layout=ScreenLayout(anchor=Anchor.CENTER, inset_x=96, inset_y=-13,
                                                                 width=44, height=26, reference_height=540,
                                                                 visible=False))
        self.objects.append(self.accuracy)

    def _sprite(self, key: str, rect: tuple[int, int, int, int], *,
                x: int = 0, y: int = 0) -> None:
        layout = ScreenLayout(anchor=Anchor.CENTER, inset_x=x, inset_y=y, width=rect[2], height=rect[3],
                              reference_height=540, visible=False)
        self._layouts[key] = layout
        self.objects.append(Image(self._texture, region=AtlasRegion(*(2 * value for value in rect)), layout=layout))

    def update(self, game: RangeGame, *, feedback: str) -> None:
        if game.complete:
            rank = "perfect" if game.accuracy == 100 else "precision" if game.accuracy >= 75 else "qualified"
            visible = {rank}
            self.accuracy.text = str(game.accuracy)
        else:
            visible = {feedback, f"progress-{game.hits}"}

        self.accuracy.layout.visible = game.complete
        for key, pose in self._layouts.items():
            pose.visible = key in visible
