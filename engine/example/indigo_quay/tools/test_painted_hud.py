"""Parchment layout, alpha reserve and layer ordering across all supported resolutions."""

import unittest

from engine import Camera, Scene
from engine.assets import load_png
from engine.example.indigo_quay.__main__ import SIZES
from engine.example.indigo_quay.hud import Interface
from engine.example.indigo_quay.market import ASSETS
from engine.example.indigo_quay.market_stories import ERRANDS
from engine.example.indigo_quay.mission import Mission, Stage
from engine.input import Controls, Viewport
from engine.ui import Label


class PaperPresentation(unittest.TestCase):
    def test_deckled_border_reserves_the_central_playfield(self) -> None:
        tex = load_png(ASSETS / "interface/paper_edge.png")
        rgba = tex.rgba
        # Use the shipped texture itself. Noise in RGB has no effect where alpha is zero.
        center = [
            rgba[(y * tex.width + x) * 4 + 3]
            for y in range(tex.height // 4, tex.height * 3 // 4, 8)
            for x in range(tex.width // 4, tex.width * 3 // 4, 8)
        ]
        row = tex.height // 100
        edges = [rgba[(row * tex.width + x) * 4 + 3] for x in range(tex.width)]
        self.assertEqual(max(center), 0)
        self.assertGreater(max(edges), 180)
        self.assertNotEqual(min(edges), max(edges))

    def test_all_live_text_fits_inside_its_painted_panel(self) -> None:
        scene = Scene()
        hud = Interface(scene)
        m = Mission()
        c = Controls()
        cam = Camera()

        def within(card, label, size):
            x, y, w, h = card.rectangle(*size, (1, 1))
            lx, ly, lw, lh = label.rectangle(*size)
            self.assertTrue(
                x <= lx and y <= ly and lx + lw <= x + w and ly + lh <= y + h,
                label.text,
            )

        for size in SIZES.values():
            c.viewport = Viewport(window_size=size)
            for stage in Stage:
                m.stage = stage
                hud.update(m, c, cam)
                if hud.place.layout.visible:
                    within(hud.objective_card, hud.place, size)
                    within(hud.objective_card, hud.goal, size)
            m.stage = Stage.LANE
            for job in ERRANDS:
                for stop in job.stops:
                    m.speaker = m.vendor(stop.person).name
                    m._lines = stop.lines
                    for i, line in enumerate(stop.lines):
                        m._line = i
                        hud.update(m, c, cam)
                        self.assertEqual(hud.lines.text, line)
                        for label in (hud.name, hud.lines, hud.cont):
                            self.assertIsInstance(label, Label)
                            within(hud.dialogue_card, label, size)
            m._lines = ()
            m._line = 0
            hud.update(m, c, cam, watercolor=False)
            self.assertFalse(hud.paper_edge.visible)
            hud.update(m, c, cam)
            self.assertTrue(hud.paper_edge.visible)
            self.assertEqual(hud.paper_edge.rectangle(*size, (1, 1)), (0, 0, *size))
        layouts = [getattr(item, "layout", None) for item in scene.objects]

        def position(layout):
            return next(i for i, entry in enumerate(layouts) if entry is layout)

        self.assertLess(position(hud.paper_edge), position(hud.objective_card))
        self.assertLess(position(hud.objective_card), position(hud.goal.layout))
        self.assertLess(position(hud.dialogue_card), position(hud.lines.layout))
        self.assertLess(position(hud.menu_edge), position(hud.resume.layout))


if __name__ == "__main__":
    unittest.main()
