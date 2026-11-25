"""Exercise the shipped camera and HUD on CPU, including real atlas text shaping."""

import unittest

from engine.example.stormbell.duel import Command, Mission, Stage
from engine.example.stormbell.duel_trials import VOTIVES
from engine.example.stormbell.game import look_at
from engine.example.stormbell.hud import Interface
from engine.geometry import Position
from engine.input import Controls, InputDevice, Viewport
from engine.scene import Camera, Scene
from engine.ui import Label


class StormbellPresentationTests(unittest.TestCase):
    def test_pitched_camera_centers_a_subject_above_and_below_the_eye(self) -> None:
        camera = Camera()
        viewport = Viewport(window_size=(1280, 720), drawable_size=(1920, 1080))
        eye = Position(x=3.8, y=2.45, z=-5.6)
        for height in (-2.0, 7.0):
            with self.subTest(height=height):
                subject = Position(x=-2.5, y=height, z=9)
                look_at(camera, eye, subject)
                point = camera.project(subject, viewport)
                assert point is not None
                self.assertAlmostEqual(point.x, 640, places=4)
                self.assertAlmostEqual(point.y, 360, places=4)

    def test_visible_hud_survives_mission_transitions_and_device_switches(self) -> None:
        scene, game, controls, camera = Scene(), Mission(), Controls(), Camera()
        hud = Interface(scene)
        viewport = (1920, 1080)
        checks = (
            (Stage.OPENING, hud.open_skip),
            (Stage.ASCENT, hud.goal),
            (Stage.BRIDGE, hud.goal),
            (Stage.APPROACH, hud.goal),
            (Stage.BOSS, hud.boss_name),
            (Stage.BELL, hud.tip),
            (
                Stage.ENDING,
                next(
                    x
                    for x in scene.objects
                    if isinstance(x, Label) and x.layout in hud.layers["closing"]
                ),
            ),
            (Stage.VICTORY, hud.choice),
            (Stage.DEFEAT, hud.choice),
        )
        for device, interact in (
            (InputDevice.KEYBOARD, "Enter"),
            (InputDevice.GAMEPAD, "D-pad down"),
        ):
            controls.active_device = device
            for stage, label in checks:
                with self.subTest(stage=stage, device=device):
                    game.stage = stage
                    hud.update(game, controls, camera)
                    self.assertTrue(label.layout.visible)
                    if stage in (
                        Stage.OPENING,
                        Stage.BELL,
                        Stage.VICTORY,
                        Stage.DEFEAT,
                    ):
                        self.assertIn(interact, label.text)
                    for item in scene.objects:
                        if (
                            isinstance(item, Label)
                            and item.layout.visible
                            and item.text
                        ):
                            x, y, w, h = item.rectangle(*viewport)
                            self.assertTrue(0 <= x < x + w <= viewport[0], item.text)
                            self.assertTrue(0 <= y < y + h <= viewport[1], item.text)
            game.stage, game.paused = Stage.ASCENT, True
            hud.update(game, controls, camera)
            self.assertTrue(hud.choice.layout.visible)
            self.assertIn("Resume", hud.choice.text)
            self.assertFalse(hud.health.visible)
            game.paused = False
            hud.update(game, controls, camera, hidden=True)
            self.assertFalse(
                any(item.visible for group in hud.layers.values() for item in group)
            )

    def test_rack_hint_inscription_and_trial_progress_shape_with_the_shipped_font(
        self,
    ) -> None:
        cases = (
            (0, Stage.ASCENT, InputDevice.KEYBOARD, "Enter"),
            (2, Stage.APPROACH, InputDevice.GAMEPAD, "D-pad down"),
        )
        for index, stage, device, button in cases:
            with self.subTest(stage=stage, device=device):
                game, controls, camera = Mission(), Controls(), Camera()
                hud = Interface(Scene())
                rack = VOTIVES[index]
                controls.active_device = device
                game.stage = stage
                game.player = game._fighter("courier", "courier", rack.location, 0)
                for text in (rack.title, rack.inscription):
                    hud.update(game, controls, camera)
                    self.assertIn(text, hud.tip.text)
                    self.assertIn(button, hud.tip.text)
                    self.assertTrue(hud.tip.layout.visible)
                    self.assertGreater(hud.tip.rectangle(1920, 1080)[2], 0)
                    game.step(Command(interact=True))
                hud.update(game, controls, camera)
                self.assertEqual(hud.area.text, rack.title)
                self.assertIn("1/4", hud.goal.text)
                self.assertGreater(hud.goal.rectangle(1920, 1080)[2], 0)
                self.assertTrue(
                    hud.boss_hp.visible if index == 2 else hud.enemy_hp.visible
                )
                game.step(Command(interact=True))
                hud.update(game, controls, camera)
                self.assertFalse(hud.boss_hp.visible or hud.enemy_hp.visible)
