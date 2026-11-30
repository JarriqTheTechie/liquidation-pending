from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import engine
from engine.example.bellhop.campaign import Campaign, Placement, ROOT
from engine.example.bellhop.game import Game
from engine.example.bellhop.main import Bellhop
from engine.example.bellhop.presentation import View
from engine.input import Key, Keyboard
from tests.bellhop_route import JUMPS, complete_route


STEP = 1 / 64


def course(level_id: str = "rooftops") -> tuple[engine.Scene, Game]:
    campaign = Campaign.load()
    level, definition = campaign.open(level_id)
    return level.scene, Game(level.scene, definition, campaign)


def replay(ticks: int, *, last_hold: int = 30, jumps: tuple[int, ...] = JUMPS) -> Game:
    scene, game = course()
    keys = Keyboard()

    def inputs(tick: int) -> engine.InputFrame:
        jumping = any(0 <= tick - start < (last_hold if start == JUMPS[-1] else 30) for start in jumps)
        held = frozenset((Key.RIGHT, Key.SPACE)) if jumping else frozenset((Key.RIGHT,))
        return engine.InputFrame(held=held)

    def update(seconds: float) -> None:
        game.update(seconds, horizontal=int(keys.held(Key.RIGHT)),
                    jump_pressed=keys.pressed(Key.SPACE), jump_held=keys.held(Key.SPACE))

    scene.on_update = update
    engine.run_headless(scene=scene, fixed_step=engine.FixedStep(hz=64), ticks=ticks, controls=keys, inputs=inputs)
    return game


class BellhopTests(TestCase):
    def test_named_and_legacy_movement_presets(self) -> None:
        original = json.loads((ROOT / "game.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "game.json"
            preset = original["movementPresets"]["Bellhop"]
            original["movementPresets"]["Practice"] = {
                **preset, "speed": 128, "jump": 480, "braking": 800, "releaseSpeed": 0,
                "maxFallSpeed": 440, "jumpBuffer": 0, "coyoteTime": 0}
            original["movementPreset"] = "Practice"
            path.write_text(json.dumps(original), encoding="utf-8")
            campaign = Campaign.load(root)
            self.assertEqual(campaign.movement, engine.PlatformerSettings2D(
                speed=128, jump=480, braking=800, release_speed=0, max_fall_speed=440, jump_buffer=0, coyote_time=0))
            level, definition = Campaign.load().open("rooftops")
            game = Game(level.scene, definition, campaign)
            game.update(STEP, jump_pressed=True)
            self.assertAlmostEqual(game.velocity.y, -480 + 900 * STEP)

            original["movementPresets"]["Bellhop"]["braking"] = -1
            path.write_text(json.dumps(original), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Bellhop.*braking"):
                Campaign.load(root)
            del original["movementPresets"], original["movementPreset"]
            original["settings"].update(speed=165, jump=311, gravity=810, acceleration=640, airAcceleration=400)
            original["settings"]["cameraFollow"] = 12
            path.write_text(json.dumps(original), encoding="utf-8")
            legacy = Campaign.load(root)
            self.assertEqual(legacy.movement_preset, "Bellhop")
            self.assertEqual(legacy.movement, engine.PlatformerSettings2D(
                speed=165, jump=311, gravity=810, acceleration=640, air_acceleration=400))
            self.assertEqual(legacy.camera_follow, 12)

    def test_tower_lift_board_ride_reverse_and_jump_to_a_flight(self) -> None:
        bellhop = Bellhop(level_id="tower")
        game = bellhop.game
        lift, = game.lifts
        start = lift.collider.transform.position
        self.assertTrue(any(isinstance(obj, engine.Sprite) and obj.transform is lift.collider.transform
                            for obj in bellhop.scene.objects))
        for tick in range(220):
            game.update(STEP, horizontal=-1 if game.player.transform.position.x > 64 else 0,
                        jump_pressed=tick == 0, jump_held=tick < 30)
            if tick >= 50:
                self.assertIs(game.controller.support, lift.collider)
                self.assertAlmostEqual(game.player.transform.position.y + 16,
                                       lift.collider.transform.position.y - lift.placement.size.y / 2)
            if tick == 200:
                self.assertLess(lift.collider.transform.position.y, start.y - 120)
            if tick == 219:
                self.assertGreater(lift.collider.transform.position.y, start.y - 120)
        game.update(STEP, horizontal=1, jump_pressed=True, jump_held=True)
        self.assertIsNone(game.controller.support)
        for tick in range(80):
            game.update(STEP, horizontal=1 if game.player.transform.position.x < 202 else 0, jump_held=tick < 30)
        self.assertTrue(game.grounded)
        self.assertEqual(game.player.transform.position.y, 608 - 16)
        self.assertEqual(game.deaths, 0)
        game.restart()
        self.assertEqual(lift.collider.transform.position, start)
        self.assertEqual(game.player.transform.position, game.course.spawn)
        self.assertIsNot(game.controller.support, lift.collider)

    def test_invalid_lift_path_or_dimensions(self) -> None:
        valid = dict(id="side-lift", kind="lift", x=32, y=688, width=64, height=12,
                     travelX=-90, travelY=0, speed=40)
        for change in ({"travelX": 0}, {"width": 0}, {"height": -8}, {"speed": 0}, {"travelY": float("nan")}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Placement.read({**valid, **change})

    def test_single_png_replaces_animated_roles_and_chime_hud(self) -> None:
        campaign = Campaign.load()
        level, definition = campaign.open("rooftops")
        image = "art/facade.png"
        texture = level.assets.texture(image)
        self.assertEqual((texture.width, texture.height), (32, 32))
        campaign.art.update(chime=image, beetle=image, vent=image)
        game = Game(level.scene, definition, campaign)
        view = View(level.scene, game, level.assets)
        for elapsed in (.01, .17, .39, .75):
            view.refresh(elapsed)
            self.assertTrue(all(obj.region is None for obj in [*view.chimes, *view.beetles, *view.vents]))
        self.assertEqual(view.chimes[0].size, engine.Vec2(16, 16))
        self.assertTrue(any(isinstance(obj, engine.Image) and obj.texture == image and obj.region is None
                            for obj in level.scene.objects))
        level.scene._preflight(level.assets)

    def test_room_background_draws_above_starter_scenery(self) -> None:
        for blank in (False, True):
            with self.subTest(blank=blank):
                campaign = replace(Campaign.load(), blank=blank)
                level, definition = campaign.open("tower")
                game = Game(level.scene, definition, campaign)
                size = engine.Vec2(definition.width, definition.height)
                background = engine.Sprite("art/facade.png", size=size, layer=-23)
                level.scene.add(background, name="room-background")

                view = View(level.scene, game, level.assets)
                scenery = ([item for item in level.scene.objects
                            if isinstance(item, engine.Sprite) and item.size == size and item is not background]
                           if blank else view.sky + view.skyline)
                self.assertTrue(scenery)
                self.assertTrue(all(item.layer < background.layer for item in scenery))

    def test_separate_jumps_each_play_one_sound(self) -> None:
        audio = engine.Audio()
        game = Bellhop(audio)
        jumps = (0, 96)
        def inputs(tick: int) -> engine.InputFrame:
            return engine.InputFrame(held=frozenset({Key.SPACE}) if tick in jumps else frozenset())
        with patch.object(audio, "play") as play:
            engine.run_headless(scene=game.scene, controls=game.controls, inputs=inputs, ticks=128)
            self.assertEqual(play.call_count, len(jumps))
            play.assert_called_with("sound/jump.wav", channel="jump")

    def test_full_input_replay_collects_every_chime_and_stomps_walker(self) -> None:
        game = replay(640)
        self.assertTrue(game.won)
        self.assertEqual(game.deaths, 0)
        self.assertEqual(game.collected, set(range(8)))
        self.assertEqual(game.checkpoint, 1)
        self.assertTrue(game.critters[0].defeated)
        self.assertGreater(game.player.transform.position.x, 1800)
        game.update(STEP, restart_pressed=True)
        self.assertEqual(game.player.transform.position, engine.Vec2(48, 208))
        self.assertEqual(game.collected, set())
        self.assertEqual((game.checkpoint, game.ticks, game.deaths), (-1, 0, 0))
        self.assertFalse(game.won or game.critters[0].defeated)

    def test_walker_stomp_bounces_and_side_contact_respawns(self) -> None:
        stomp = replay(564)
        self.assertTrue(stomp.critters[0].defeated)
        self.assertLess(stomp.velocity.y, -290)
        self.assertFalse(stomp.grounded)
        # Releasing the final jump early brings the courier into the walker's side.
        missed = replay(565, last_hold=11)
        self.assertFalse(missed.critters[0].defeated)
        self.assertEqual((missed.deaths, missed.checkpoint), (1, 1))
        self.assertEqual(missed.player.transform.position, engine.Vec2(1148, 208))
        self.assertEqual(missed.collected, set(range(7)))

    def test_pit_and_vents_cost_a_life(self) -> None:
        _, game = course()
        furthest_y = 0.
        for _ in range(240):
            game.update(STEP, horizontal=1)
            furthest_y = max(furthest_y, game.player.transform.position.y)
            if game.deaths:
                break
        self.assertGreater(furthest_y, 300)
        self.assertEqual(game.player.transform.position, engine.Vec2(48, 208))
        # Clear the first gap, then run into the first rooftop vent.
        hazard = replay(190, jumps=JUMPS[:2])
        self.assertEqual(hazard.deaths, 1)
        self.assertEqual(hazard.checkpoint, -1)
        self.assertIn(1, hazard.collected)

    def test_coyote_and_buffered_jump(self) -> None:
        _, game = course()
        for _ in range(160):
            game.update(STEP, horizontal=1)
            if not game.grounded:
                break
        self.assertGreater(game.player.transform.position.x, 368)
        for _ in range(3):
            game.update(STEP, horizontal=1)
        game.update(STEP, horizontal=1, jump_pressed=True, jump_held=True)
        self.assertLess(game.velocity.y, -300)

        game.restart()
        game.update(STEP, jump_pressed=True, jump_held=True)
        for _ in range(80):
            game.update(STEP, jump_held=True)
            if game.velocity.y > 0 and game.player.transform.position.y > game.course.spawn.y - 13:
                break
        self.assertFalse(game.grounded)
        game.update(STEP, jump_pressed=True, jump_held=True)
        self.assertGreater(game.velocity.y, 0)
        for _ in range(4):
            game.update(STEP, jump_held=True)
        self.assertLess(game.velocity.y, -280)

    def test_campaign_replay_collects_all_14_chimes_without_a_death(self) -> None:
        bellhop = Bellhop()
        rooftop_deaths, camera_travel = complete_route(bellhop)
        game = bellhop.game
        self.assertEqual(game.course.id, "tower")
        self.assertTrue(game.won)
        self.assertEqual(rooftop_deaths, 0)
        self.assertEqual(bellhop.deliveries, {"rooftops": (8, 8), "tower": (6, 6)})
        self.assertEqual((game.deaths, len(game.collected), game.checkpoint), (0, 6, 0))
        self.assertGreater(camera_travel, 400)

    def test_first_delivery_opens_second_level_and_carries_score(self) -> None:
        bellhop = Bellhop()
        def inputs(tick: int) -> engine.InputFrame:
            if bellhop.game.course.id == "tower":
                return engine.InputFrame()
            jump = any(0 <= tick - first < 30 for first in JUMPS)
            return engine.InputFrame(held=frozenset((Key.RIGHT, Key.SPACE) if jump else (Key.RIGHT,)))

        engine.run_headless(scene=bellhop.manager, controls=bellhop.controls, ticks=705, inputs=inputs)
        self.assertEqual(bellhop.game.course.id, "tower")
        self.assertEqual(bellhop.deliveries, {"rooftops": (8, 8)})
