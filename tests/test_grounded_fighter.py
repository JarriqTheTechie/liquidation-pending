from dataclasses import replace
from pathlib import Path
from unittest import TestCase

import engine
from engine.combat2d import ArenaCombat, CombatInput, MoveSpec
from engine.combat_timeline import CombatTimeline
from engine.control_prompts import StickPrompt, binding_glyph, prompt_text
from engine.controller_settings import ControllerSettings
from engine.input import GamepadButton as Pad, GamepadFamily, GamepadState, Key, Stick, Viewport
from engine.platformfighter import fighter_input
from engine.platformfighter_game import FighterGame, TrainingMove
from engine.world2d import Vec2
from tests.test_combat2d import NEUTRAL, TICK, _arena, _step


ROOT = Path(__file__).resolve().parents[1] / "engine" / "example" / "grounded_fighter"


def _grounded(*, rival_x: float = 90.) -> ArenaCombat:
    existing = _arena(rival_x=rival_x)
    return ArenaCombat(existing.player, existing.rival, existing.world, ai=False, grounded=True)


def _change_moves(arena: ArenaCombat, *moves: MoveSpec, low: str | None = None, throw: str | None = None) -> None:
    spec = arena.player.spec
    arena.player.spec = replace(spec, moves={**spec.moves, **{move.id: move for move in moves}},
                                low=spec.low if low is None else low, throw=spec.throw if throw is None else throw)


def _press_pad(game: FighterGame, pad: GamepadState, button: Pad) -> None:
    pad._press(button)
    game.controls._press(button)
    game.update(TICK)
    pad._release(button)
    game.controls._release(button)
    game.controls._finish_frame()


class GroundedCombatTests(TestCase):
    def test_pushboxes_separate_on_the_ground_and_allow_air_crossover(self) -> None:
        arena = _grounded()
        _step(arena, 36, player=CombatInput(horizontal=1.), rival=CombatInput(horizontal=-1.))
        self.assertGreaterEqual(arena.rival.position.x - arena.player.position.x + 1e-5, 20.)
        self.assertTrue(arena.player.controller.grounded and arena.rival.controller.grounded)
        arena.player.controller.teleport(Vec2(arena.rival.position.x - 1., 22.))
        _step(arena, 5, player=CombatInput(horizontal=1.))
        self.assertGreater(arena.player.position.x, arena.rival.position.x)
        self.assertEqual(arena.player.facing, -1)

    def test_forward_dash_backstep_and_momentum_attack(self) -> None:
        arena = _grounded(rival_x=200.)
        strike = replace(arena.player.spec.moves["strike"], carry_momentum=True)
        _change_moves(arena, strike)
        start = arena.player.position.x
        events = _step(arena, 1, player=CombatInput(dash=True))
        self.assertIn("actor.dashed", {event.name for event in events})
        self.assertGreater(arena.player.position.x, start)
        start = arena.player.position.x
        events = _step(arena, 1, player=CombatInput(attack=True))
        self.assertIn("attack.started", {event.name for event in events})
        self.assertGreater(arena.player.position.x, start)
        _step(arena, 40)
        start = arena.player.position.x
        events = _step(arena, 1, player=CombatInput(horizontal=-1., dash=True))
        self.assertIn("actor.backstep", {event.name for event in events})
        self.assertLess(arena.player.position.x, start)

    def test_high_and_low_blocks_and_throws(self) -> None:
        for level, crouching, expected_damage in (("low", False, 20.), ("low", True, 4.),
                                                   ("high", True, 20.), ("high", False, 4.)):
            with self.subTest(level=level, crouching=crouching):
                move = MoveSpec.read("strike", {"damage": 20., "startup": 0., "knockback": 0., "guardLevel": level})
                arena = _grounded()
                _change_moves(arena, move, low="strike")
                _step(arena, 1, player=CombatInput(attack=True, crouch=level == "low"),
                      rival=CombatInput(guard=True, crouch=crouching))
                self.assertEqual(arena.rival.health, 100. - expected_damage)
                self.assertEqual(arena.rival.block_stun, move.block_stun if expected_damage == 4. else 0.)
        move = MoveSpec("clinch", "Clinch", "throw", damage=25., startup=0., knockback=0.)
        for jumping in (False, True):
            arena = _grounded()
            _change_moves(arena, move, throw="clinch")
            events = _step(arena, 1, player=CombatInput(throw=True),
                           rival=CombatInput(guard=not jumping, jump_pressed=jumping, jump_held=jumping))
            self.assertEqual(arena.rival.health, 100. if jumping else 75.)
            self.assertEqual(any(event.name == "throw.connected" for event in events), not jumping)

    def test_meter_cancel_requires_contact_and_respects_window(self) -> None:
        move = MoveSpec("strike", "Strike", startup=0., active=2 * TICK, recovery=5 * TICK, knockback=0.,
                        meter_gain=10., cancels={"special": "burst"}, cancel_start=2 * TICK, cancel_end=4 * TICK)
        burst = MoveSpec("burst", "Burst", startup=TICK, meter_cost=15.)
        for rival_x, early_press, expected in ((90., True, True), (90., False, False), (220., True, False)):
            with self.subTest(rival_x=rival_x, early=early_press):
                arena = _grounded(rival_x=rival_x)
                arena.player.meter = 10.
                _change_moves(arena, move, burst)
                _step(arena, 1, player=CombatInput(attack=True))
                if not early_press:
                    _step(arena, 4)
                events = _step(arena, 1, player=CombatInput(special=True))
                self.assertEqual(any(event.name == "attack.canceled" for event in events), expected)
                self.assertEqual(arena.player.meter, 5. if expected else 20. if rival_x == 90. else 10.)
                if expected:
                    self.assertEqual(arena.player.move, burst)
                    self.assertEqual(arena.player.last_contact.phase_frames if arena.player.last_contact else (), (0, 2, 5))

    def test_drawn_timeline_boxes_mirror_and_freeze_the_exact_contact_frame(self) -> None:
        timeline = CombatTimeline.read([
            {"phase": "startup", "ticks": 1, "pose": 0},
            {"phase": "active", "ticks": 1, "pose": 1, "hitstop": 2,
             "hitboxes": [{"x": 28, "y": -8, "width": 18, "height": 16}]},
            {"phase": "recovery", "ticks": 1, "pose": 2},
        ], "strike")
        move = MoveSpec("strike", "Strike", clip="attack", timeline=timeline, reach=1., knockback=0.)
        arena = _grounded()
        arena.player.controller.teleport(Vec2(90., 80.))
        arena.rival.controller.teleport(Vec2(50., 80.))
        _change_moves(arena, move)
        _step(arena, 1, player=CombatInput(attack=True))
        self.assertEqual(arena.player.pose_segment, timeline.segments[0])
        self.assertEqual(arena.rival.health, 100.)
        _step(arena, 1)
        self.assertEqual(arena.player.pose_segment, timeline.segments[1])
        self.assertEqual(arena.player.active_hitboxes[0].x, 44.)
        self.assertEqual(arena.rival.health, 88.)
        _step(arena, 2, player=CombatInput(horizontal=1.))
        self.assertEqual(arena.player.pose_segment, timeline.segments[1])
        self.assertEqual(arena.advanced, 0.)
        _step(arena, 1)
        self.assertEqual(arena.player.pose_segment, timeline.segments[2])
        _step(arena, 1)
        self.assertIsNone(arena.player.move)


class GroundedSessionTests(TestCase):
    def test_authored_match_rounds_restore_positions_and_carry_meter(self) -> None:
        game = FighterGame(ROOT, "solo")
        session = game.session
        assert session is not None
        battle = session.battle
        player, rival = battle.combat.player, battle.combat.rival
        self.assertTrue(battle.combat.grounded)
        self.assertTrue(player.controller.grounded and rival.controller.grounded)
        self.assertEqual(player.hurtbox.height, 70.)
        player.meter = 24.
        for index in range(2):
            rival.health *= .5
            session.remaining = TICK
            session.step(TICK, NEUTRAL, NEUTRAL)
            self.assertEqual(session.round_wins, {"player": index + 1, "rival": 0})
            if not index:
                self.assertGreater(session.intermission, 0.)
                self.assertIsNone(session.result)
                session.step(session.intermission, NEUTRAL, NEUTRAL)
                self.assertEqual(session.round_number, 2)
                self.assertEqual(session.remaining, session.spec.seconds)
                self.assertEqual(rival.health, rival.spec.health)
                self.assertEqual(player.position, battle.spec.player_position)
                self.assertEqual(player.meter, 24.)
        self.assertEqual(session.result, "player")

    def test_training_pause_step_overlay_and_reset_through_game_controls(self) -> None:
        game = FighterGame(ROOT, "training")
        session = game.session
        assert session is not None
        start = session.battle.combat.player.position
        game.controls._press(Key.F1)
        game.update(TICK)
        game.controls._release(Key.F1)
        game.controls._finish_frame()
        self.assertTrue(session.training_paused)
        game.controls._press(Key.D)
        game.update(TICK)
        self.assertEqual(session.training_frame, 0)
        self.assertEqual(session.battle.combat.player.position, start)
        game.controls._press(Key.F2)
        game.controls._press(Key.F3)
        game.update(TICK)
        game.controls._release(Key.F2)
        game.controls._release(Key.F3)
        game.controls._finish_frame()
        self.assertEqual(session.training_frame, 1)
        self.assertGreater(session.battle.combat.player.position.x, start.x)
        self.assertTrue(session.battle.debug_boxes)
        self.assertTrue(all(sprite.visible for sprite in session.battle._hurtboxes))
        game.controls._set_sticks(Stick(), Stick(0., 1.))
        game.update(TICK)
        self.assertFalse(session.battle.debug_boxes)
        game.update(TICK)
        self.assertFalse(session.battle.debug_boxes)
        game.controls._press(Key.R)
        game.update(TICK)
        self.assertIsNot(game.session, session)

    def test_focused_practice_can_start_the_selected_drawn_move_while_paused(self) -> None:
        game = FighterGame(ROOT, "training", training=TrainingMove("kiln-yard", "tess", "uppercut"))
        session = game.session
        assert session is not None
        session.toggle_training_pause()
        game.controls._press(Key.F4)
        game.update(TICK)
        self.assertTrue(session.training_paused)
        self.assertEqual(session.training_frame, 1)
        player = session.battle.combat.player
        self.assertEqual(player.move, player.spec.moves["uppercut"])
        self.assertIn(player.spec.moves["uppercut"].name, game.frame_detail.text)
        with self.assertRaises(ValueError):
            FighterGame(ROOT, "training", "solo", training=TrainingMove("kiln-yard", "tess", "uppercut"))

    def test_sample_walks_into_range_and_plays_drawn_attack(self) -> None:
        game = FighterGame(ROOT, "training")
        session = game.session
        assert session is not None
        player, rival = session.battle.combat.player, session.battle.combat.rival
        game.controls._press(Key.D)
        for _ in range(160):
            game.update(TICK)
            game.controls._finish_frame()
            if rival.position.x - player.position.x < 45.:
                break
        self.assertLess(rival.position.x - player.position.x, 45.)
        game.controls._release(Key.D)
        game.controls._press(Key.J)
        for _ in range(30):
            game.update(TICK)
            game.controls._finish_frame()
        self.assertLess(rival.health, rival.spec.health)
        self.assertGreater(player.meter, player.spec.starting_meter)
        self.assertIsNotNone(player.last_contact)

    def test_gamepad_navigates_from_setup_to_training_and_solo_and_back(self) -> None:
        game = FighterGame(ROOT)
        pad = GamepadState()
        game.controls._gamepads[31] = pad
        game.controls.gamepad_connected = True

        def press(button: Pad) -> None:
            _press_pad(game, pad, button)

        press(Pad.DPAD_RIGHT)
        press(Pad.DPAD_RIGHT)
        press(Pad.DPAD_UP)
        press(Pad.SOUTH)
        session = game.session
        assert session is not None
        self.assertEqual(session.spec.mode, "training")
        press(Pad.EAST)
        self.assertIs(game.session, session)
        press(Pad.START)
        self.assertTrue(session.training_paused)
        self.assertIn("Setup", game.rival_hint.label.text)
        press(Pad.RIGHT_STICK)
        self.assertEqual(session.training_frame, 2)
        press(Pad.EAST)
        self.assertIsNone(game.session)

        press(Pad.DPAD_DOWN)
        press(Pad.DPAD_RIGHT)
        press(Pad.DPAD_UP)
        press(Pad.SOUTH)
        session = game.session
        assert session is not None
        self.assertEqual(session.spec.mode, "solo")
        press(Pad.START)
        self.assertTrue(game.focus_paused)
        self.assertIn("Setup", game.status_hint.label.text)
        press(Pad.EAST)
        self.assertIsNone(game.session)

    def test_gamepad_crouches_when_the_stick_points_down(self) -> None:
        pad = GamepadState()
        pad.left_stick = Stick(0., 1.)
        self.assertFalse(fighter_input(pad, keyboard=False, grounded=True).crouch)
        pad.left_stick = Stick(0., -1.)
        self.assertTrue(fighter_input(pad, keyboard=False, grounded=True).crouch)

    def test_setup_stick_navigation_deadzones_and_repeats(self) -> None:
        game = FighterGame(ROOT)
        game.controls._set_sticks(Stick(.26, -.32), Stick())
        game.update(TICK)
        self.assertEqual(game.row, 0)
        game.controls._set_sticks(Stick(0., -.8), Stick())
        game.update(TICK)
        self.assertEqual(game.row, 1)
        for index in range(20):
            game.controls._set_sticks(Stick(0., -.48 if index % 2 else -.57), Stick())
            game.update(TICK)
        self.assertEqual(game.row, 1)
        for _ in range(4):
            game.update(TICK)
        self.assertEqual(game.row, 2)
        for _ in range(8):
            game.update(TICK)
        self.assertEqual(game.row, 3)
        game.controls._set_sticks(Stick(), Stick())
        game.update(TICK)
        game.controls._set_sticks(Stick(0., .85), Stick())
        game.update(TICK)
        self.assertEqual(game.row, 2)
        game.controls._set_sticks(Stick(), Stick())
        game.update(TICK)
        game.controls._set_sticks(Stick(0., .85), Stick())
        game.update(TICK)
        self.assertEqual(game.row, 1)
        game.controls._set_sticks(Stick(.82, 0.), Stick())
        game.update(TICK)
        self.assertEqual(game.match.mode, "local")

    def test_start_uses_selected_match_and_face_confirm_edits_the_selected_row(self) -> None:
        game = FighterGame(ROOT)
        pad = GamepadState()
        game.controls._gamepads[31] = pad
        game.controls.gamepad_connected = True
        _press_pad(game, pad, Pad.SOUTH)
        self.assertIsNone(game.session)
        self.assertEqual(game.match.mode, "local")
        self.assertIn("1 controller detected", game.setup_device.text)
        self.assertIn("P1 Keyboard", game.setup_device.text)
        self.assertIn("P2 Controller", game.setup_device.text)
        _press_pad(game, pad, Pad.START)
        session = game.session
        seats = game.seats
        assert session is not None and seats is not None
        self.assertEqual(session.spec.mode, "local")
        self.assertIsNone(seats.first)
        self.assertEqual(seats.second, 31)
        self.assertIn("P1 Keyboard", game.hint.label.text)
        self.assertIn("P2 Controller", game.rival_hint.label.text)

    def test_setup_stop_on_missing_local_pad_and_start_from_any_connected_pad(self) -> None:
        game = FighterGame(ROOT)
        game._edit("preset", 1)
        self.assertEqual(game.match.mode, "local")
        game.controls._press(Pad.START)
        game.update(TICK)
        game.controls._clear()
        self.assertIsNone(game.session)
        self.assertIn("Connect one for local versus", game.setup_device.text)
        first, second = GamepadState(), GamepadState()
        game.controls._gamepads.update({31: first, 82: second})
        first._press(Pad.START)
        game.update(TICK)
        seats = game.seats
        assert game.session is not None and seats is not None
        self.assertEqual((seats.first, seats.second), (31, 82))

    def test_local_setup_waits_for_the_assigned_controller(self) -> None:
        game = FighterGame(ROOT)
        game.controls.controller_settings = ControllerSettings(player1="a" * 32, player2="keyboard")
        game._edit("preset", 1)
        nearby = GamepadState()
        nearby.identity = "b" * 32
        game.controls._gamepads[31] = nearby
        _press_pad(game, nearby, Pad.START)
        self.assertIsNone(game.session)
        self.assertIn("Connect the assigned controller", " ".join(game.setup_device.text.splitlines()))

        wanted = GamepadState()
        wanted.identity = "a" * 32
        game.controls._gamepads[82] = wanted
        game._render_setup()
        self.assertIn("P1 Controller 2", game.setup_device.text)
        self.assertIn("P2 Keyboard", game.setup_device.text)
        _press_pad(game, wanted, Pad.START)
        seats = game.seats
        assert game.session is not None and seats is not None
        self.assertEqual((seats.first, seats.second), (82, None))


class FighterGuideLayoutTests(TestCase):
    def assert_within(self, label: engine.Label, layout: engine.ScreenLayout, size: tuple[int, int]) -> None:
        x, y, w, h = label.rectangle(*size)
        left, top, width, height = layout.rectangle(*size, (1, 1))
        self.assertGreaterEqual(x + 1e-6, left)
        self.assertGreaterEqual(y + 1e-6, top)
        self.assertLessEqual(x + w, left + width + 1e-6)
        self.assertLessEqual(y + h, top + height + 1e-6)

    def test_local_guides_keep_device_specific_actions_together_after_resize(self) -> None:
        game = FighterGame(ROOT)
        pad = GamepadState(GamepadFamily.XBOX)
        game.controls._gamepads[31] = pad
        game.controls.gamepad_connected = True
        game._edit("preset", 1)
        game._play(game.stage)
        main, other = game.hint.label, game.rival_hint.label
        self.assertNotEqual(main.layout.tint, other.layout.tint)
        prompts = game._control_prompts(training=False)
        expected_main = "P1 Keyboard  " + prompt_text(game.controls, prompts, gamepad=None).replace("   ", "  ")
        expected_other = "P2 Controller  " + prompt_text(game.controls, prompts, gamepad=pad).replace("   ", "  ")
        guide_layouts = []
        for size in ((960, 540), (480, 540)):
            with self.subTest(size=size):
                game.controls.viewport = Viewport(window_size=size, drawable_size=(size[0] * 2, size[1] * 2))
                drawable = game.controls.viewport.drawable_size
                assert drawable is not None
                game._render_prompts()
                for label, panel, expected in zip((main, other), game.guide_panels,
                                                   (expected_main, expected_other), strict=True):
                    lines = label.text.splitlines()
                    self.assertEqual("  ".join(lines), expected)
                    _, _, _, height = label.rectangle(*drawable)
                    self.assertGreaterEqual(height / len(lines), 7.5 * drawable[1] / 320.)
                    self.assert_within(label, panel.layout, drawable)
                p1_x, p1_y, p1_w, p1_h = game.guide_panels[0].layout.rectangle(*drawable, (1, 1))
                p2_x, p2_y, _, _ = game.guide_panels[1].layout.rectangle(*drawable, (1, 1))
                self.assertTrue(p1_x + p1_w < p2_x or p1_y + p1_h < p2_y)
                guide_layouts.append((main.text, other.text, p1_w / drawable[1], p2_x / drawable[1]))
        self.assertNotEqual(guide_layouts[0], guide_layouts[1])

    def test_setup_training_and_pause_guides_fit_narrow_windows(self) -> None:
        game = FighterGame(ROOT)
        pad = GamepadState(GamepadFamily.XBOX)
        game.controls._gamepads[31] = pad
        game.controls.gamepad_connected = True
        game.controls.viewport = Viewport(window_size=(320, 540))
        size = game.controls.viewport.window_size
        game._edit("preset", 1)
        game._render_setup()
        self.assert_within(game.setup_device, game.setup_panel.layout, size)
        self.assert_within(game.setup_hint.label, game.setup_panel.layout, size)
        self.assert_within(game.setup_title, game.setup_panel.layout, size)
        for label in game.rows:
            if label.layout.visible:
                self.assert_within(label, game.setup_panel.layout, size)
        _, device_y, _, device_h = game.setup_device.rectangle(*size)
        _, prompt_y, _, prompt_h = game.setup_hint.label.rectangle(*size)
        self.assertLess(device_y + device_h, prompt_y)
        self.assertLess(prompt_y + prompt_h, size[1])

        game.controls.viewport = Viewport(window_size=(420, 540))
        size = game.controls.viewport.window_size
        game._edit("preset", 1)
        game._play(game.stage)
        session = game.session
        assert session is not None
        session.toggle_training_pause()
        game._render_prompts()
        text = game.rival_hint.label.text
        glyph = binding_glyph(StickPrompt.RIGHT_UP, pad)
        self.assertIn(f"{glyph} Hit and hurtboxes", text)
        self.assertIn("Setup", text)
        self.assert_within(game.rival_hint.label, game.guide_panels[1].layout, size)

        game.controls._focused = False
        game.update(TICK)
        self.assert_within(game.status_hint.label, game.overlay.layout, size)
