"""Exercise the playable scene, shipped rigs, HUD and third-person composition together."""

import unittest

from engine.example.indigo_quay import market
from engine.example.indigo_quay.game import IndigoQuay
from engine.example.indigo_quay.hud import Interface
from engine.example.indigo_quay.market_stories import ERRANDS
from engine.example.indigo_quay.mission import Command, Mission, Stage
from engine.example.indigo_quay.replay import demonstration
from engine.geometry import Position
from engine.input import Controls, InputDevice, Viewport
from engine.scene import Camera, Scene
from engine.ui import Label


class IndigoQuayPresentationTests(unittest.TestCase):
    def test_live_cast_lod_weapon_visibility_and_camera_through_first_contact(
        self,
    ) -> None:
        g = IndigoQuay(cinematic=False, mute=True)
        m = g.mission
        ren = g.cast["ren"]
        self.assertIsNotNone(ren.blade)
        assert ren.blade is not None
        self.assertFalse(ren.blade.world_visible)
        self.assertEqual(len(g.cast), 32)
        self.assertTrue(
            {
                "Cloth",
                "Skin",
                "Metal",
                "Hair",
                "Blade",
                "BladeTip",
                "BladeBase",
            }.issubset(ren.model.part_names)
        )
        self.assertTrue({"Light1", "Heavy", "Surrender"}.issubset(ren.model.clip_names))
        self.assertTrue(g.hud.place.layout.visible)
        self.assertIn("Landing", g.hud.place.text)
        view = Viewport(window_size=(1920, 1080))
        touched = False
        dialogue = False
        for tick in range(750):
            events = m.step(demonstration(m))
            g.present(events)
            if m.dialogue:
                dialogue = True
                self.assertEqual(g.hud.lines.text, m.dialogue)
                self.assertEqual(g.hud.name.text, "AYA")
                self.assertTrue(g.hud.name.layout.visible)
            if tick in (0, 175, 500, 670):
                for c in m.crowd:
                    rig = g.cast[c.id]
                    assert rig.far is not None
                    self.assertNotEqual(rig.far.visible, rig.root.visible)
                self.assertGreater(sum(g.cast[c.id].root.visible for c in m.crowd), 0)
                chest = m.player.position + Position(y=1.15)
                projected = g.camera.project(chest, view)
                assert projected is not None
                self.assertTrue(250 < projected.x < 1670 and 200 < projected.y < 850)
            if any(e.kind in ("guard", "impact", "counter", "deflect") for e in events):
                self.assertTrue(ren.blade.world_visible)
                self.assertTrue(g.hud.enemy_hp.visible)
                target = m.target
                assert target is not None
                for actor in (m.player, target):
                    screen = g.camera.project(
                        actor.position + Position(y=actor.height * 0.64), view
                    )
                    assert screen is not None
                    self.assertTrue(40 < screen.x < 1880 and 60 < screen.y < 1000)
                touched = True
        self.assertTrue(touched and dialogue)
        self.assertEqual(m.stage, Stage.FIRST_FIGHT)
        self.assertGreater(m.player.position.z, 28)
        g.advance(Command(pause=True))
        self.assertTrue(g.hud.resume.layout.visible)
        self.assertFalse(g.hud.aim.layout.visible)
        playback = ren.model.playback
        assert playback is not None
        self.assertFalse(playback.playing)
        snapshot = (
            m.ticks,
            m.player.position,
            g.camera.position,
            g.elapsed,
            playback.time,
        )
        g.advance(Command(move_x=1, light=True))
        self.assertEqual(
            snapshot,
            (m.ticks, m.player.position, g.camera.position, g.elapsed, playback.time),
        )
        g.advance(Command(pause=True))
        self.assertFalse(m.paused)
        self.assertTrue(g.hud.health.visible)
        # The spill and rebuilt counter occupy the same native location. Its
        # marks remain visible once the new display is set out.
        states = {
            p.state: root
            for p, root in market._motion[g.scene]
            if p.state in ("spill", "intact", "mended")
        }
        self.assertEqual({k for k, r in states.items() if r.visible}, {"spill"})
        market.animate(g.scene, g.elapsed, 2)
        self.assertEqual(
            {k for k, r in states.items() if r.visible}, {"spill", "mended"}
        )

    def test_conversations_and_menu_shape_at_1080p_and_4k(self) -> None:
        s = Scene()
        hud = Interface(s)
        m, controls, camera = Mission(), Controls(), Camera()
        for device, button in (
            (InputDevice.KEYBOARD, "Enter"),
            (InputDevice.GAMEPAD, "D-pad down"),
        ):
            controls.active_device = device
            for stage in (Stage.LANDING, Stage.COMPLETE, Stage.DEFEAT):
                m.stage = stage
                hud.update(m, controls, camera)
                if stage != Stage.LANDING:
                    self.assertIn(button, hud.resume.text)
                for size in ((1920, 1080), (3840, 2160)):
                    for item in s.objects:
                        if (
                            isinstance(item, Label)
                            and item.layout.visible
                            and item.text
                        ):
                            x, y, w, h = item.rectangle(*size)
                            self.assertTrue(
                                0 <= x < x + w <= size[0] and 0 <= y < y + h <= size[1],
                                item.text,
                            )
        m.stage = Stage.LANE
        for job in ERRANDS:
            for stop in job.stops:
                m.speaker = m.vendor(stop.person).name
                m._lines = stop.lines
                for i, line in enumerate(stop.lines):
                    m._line = i
                    hud.update(m, controls, camera)
                    self.assertTrue(hud.lines.layout.visible)
                    x, _, w, _ = hud.lines.rectangle(1920, 1080)
                    self.assertLessEqual(x + w, 1660, line)
                    self.assertEqual(line, hud.lines.text)
        hud.update(m, controls, camera, hidden=True)
        self.assertFalse(
            any(node.visible for group in hud.layers.values() for node in group)
        )
