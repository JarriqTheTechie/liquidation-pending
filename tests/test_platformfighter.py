import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

from engine.combat2d import CombatInput
from engine.controller_settings import ControllerSettings
from engine.input import Controls, GamepadButton as Pad, GamepadState, Key
from engine.platformfighter import LocalSeats, fighter_input
from engine.platformfighter_game import FighterGame, TrainingMove


ROOT = Path(__file__).resolve().parents[1] / "engine" / "example" / "platformfighter"
TICK = 1 / 64


class PlatformFighterTests(TestCase):
    def test_project_movement_bindings_apply_to_matches_and_each_assigned_seat(self) -> None:
        with TemporaryDirectory() as folder:
            root = copytree(ROOT, Path(folder) / "fighter")
            manifest = root / "game.json"
            data = json.loads(manifest.read_bytes())
            data["mechanicBindings"] = {"move.right": {"keys": ["Y"], "gamepad": ["RIGHT_STICK"]},
                                       "jump": {"keys": ["T"], "gamepad": ["LEFT_STICK"]}}
            manifest.write_text(json.dumps(data))
            game = FighterGame(root, "yard-duel")
            controls = game.controls
            controls._press(Key.D)
            controls._press(Key.SPACE)
            neutral = fighter_input(controls)
            self.assertEqual((neutral.horizontal, neutral.jump_pressed), (0., False))
            controls._press(Key.Y)
            controls._press(Key.T)
            active = fighter_input(controls)
            self.assertEqual((active.horizontal, active.jump_pressed, active.jump_held), (1., True, True))
            hint = game.hint.label.text
            self.assertIn("[Y] Right", hint)
            self.assertIn("[T] Jump", hint)
            first, second = GamepadState(), GamepadState()
            controls._gamepads.update({1: first, 2: second})
            seats = LocalSeats.start(controls.gamepads)
            assert seats is not None
            first._press(Pad.DPAD_RIGHT)
            first._press(Pad.SOUTH)
            second._press(Pad.RIGHT_STICK)
            second._press(Pad.LEFT_STICK)
            p1, p2 = seats.inputs(controls)
            self.assertEqual((p1.horizontal, p1.jump_pressed), (0., False))
            self.assertEqual((p2.horizontal, p2.jump_pressed), (1., True))

    def test_focused_practice_uses_the_selected_fighter_and_encounter_without_a_preset(self) -> None:
        game = FighterGame(ROOT, training=TrainingMove("catwalks", "ivo", "sweep"))
        session = game.session
        assert session is not None
        self.assertEqual(session.spec.mode, "training")
        self.assertEqual(session.battle.spec.room, "signal-catwalks")
        player = session.battle.combat.player
        self.assertEqual(player.spec.id, "ivo")
        self.assertIn(player.spec.moves["sweep"].name, game.clock.text)
        game.controls._press(Key.F4)
        game.update(TICK)
        self.assertEqual(player.move, player.spec.moves["sweep"])
        game.controls._press(Key.ESCAPE)
        game.update(TICK)
        self.assertIsNone(game.session)
        self.assertEqual(game.training_move, "")
        game._edit("preset", 1)

    def test_roster_can_swap_and_stages_use_different_geometry(self) -> None:
        game = FighterGame(ROOT)
        first = game.stage
        pair = (first.player.id, first.rival.id)
        game._edit("player", 1)
        self.assertEqual((game.stage.player.id, game.stage.rival.id), pair[::-1])
        game._edit("stage", 1)
        self.assertNotEqual(first.room, game.stage.room)
        first_platforms = game.project.course(first.room).matching("oneway")
        second_platforms = game.project.course(game.stage.room).matching("oneway")
        self.assertNotEqual(len(first_platforms), len(second_platforms))

    def test_timeout_uses_health_percentage_and_rematch_resets_state(self) -> None:
        game = FighterGame(ROOT, "yard-duel")
        session = game.session
        assert session is not None
        battle = session.battle
        player, rival = battle.combat.player, battle.combat.rival
        self.assertNotEqual(player.spec.health, rival.spec.health)
        player.health = player.spec.health * .5
        rival.health = rival.spec.health * .5
        player.energy = 0.
        session.remaining = TICK
        game.update(TICK)
        self.assertEqual(battle.result, "draw")
        self.assertTrue(session.timed_out)
        game.controls._press(Key.ENTER)
        game.update(TICK)
        replay = game.session
        assert replay is not None
        self.assertIsNot(replay.battle, battle)
        self.assertEqual(replay.remaining, session.spec.seconds)
        self.assertEqual(replay.battle.combat.player.health, player.spec.health)
        self.assertEqual(replay.battle.combat.player.energy, player.spec.energy)
        self.assertIsNone(replay.battle.combat.winner)

    def test_training_dummy_settings_and_reset(self) -> None:
        game = FighterGame(ROOT, "training")
        session = game.session
        assert session is not None
        rival = session.battle.combat.rival
        session.step(TICK, CombatInput())
        self.assertTrue(rival.controller.grounded)
        game._edit("dummy", 1)
        game._play(game.stage)
        game.update(TICK)
        session = game.session
        assert session is not None
        self.assertTrue(session.battle.combat.rival.guarding)
        game._edit("dummy", 1)
        game._play(game.stage)
        game.update(TICK)
        session = game.session
        assert session is not None
        self.assertFalse(session.battle.combat.rival.controller.grounded)
        self.assertIsNone(session.remaining)
        game.controls._press(Key.R)
        game.update(TICK)
        self.assertIsNot(game.session, session)

    def test_local_assignment_keeps_players_separate_and_waits_for_confirmation(self) -> None:
        controls = Controls()
        first, second = GamepadState(), GamepadState()
        controls._gamepads.update({31: first, 82: second})
        seats = LocalSeats.start(controls.gamepads)
        assert seats is not None
        first._press(Pad.NORTH)
        second._press(Pad.WEST)
        player, rival = seats.inputs(controls)
        self.assertTrue(player.heavy)
        self.assertFalse(player.attack)
        self.assertTrue(rival.attack)
        self.assertFalse(rival.heavy)
        del controls._gamepads[31]
        self.assertFalse(seats.check(controls.gamepads))
        controls._gamepads[97] = GamepadState()
        self.assertFalse(seats.check(controls.gamepads))
        self.assertTrue(seats.check(controls.gamepads, confirm=True))
        self.assertEqual((seats.first, seats.second), (97, 82))

        del controls._gamepads[97]
        mixed = LocalSeats.start(controls.gamepads)
        assert mixed is not None
        controls._press(Key.J)
        controls._press(Pad.NORTH)
        player, rival = mixed.inputs(controls)
        self.assertTrue(player.attack)
        self.assertFalse(player.heavy)
        self.assertTrue(rival.attack)

    def test_explicit_keyboard_and_pad_assignment_works_in_either_seat(self) -> None:
        controls = Controls()
        pad = GamepadState()
        pad.identity = "a" * 32
        controls._gamepads[31] = pad
        controls._press(Key.J)
        pad._press(Pad.NORTH)
        for choices, expected in ((('keyboard', pad.identity), (None, 31)),
                                  ((pad.identity, 'keyboard'), (31, None)),
                                  ((pad.identity, 'auto'), (31, None)),
                                  (('auto', pad.identity), (None, 31)),
                                  (('auto', 'auto'), (None, 31))):
            with self.subTest(choices=choices):
                settings = ControllerSettings(player1=choices[0], player2=choices[1])
                seats = LocalSeats.start(controls.gamepads, settings=settings)
                assert seats is not None
                self.assertEqual((seats.first, seats.second), expected)
                for state, seat in zip(seats.inputs(controls), expected, strict=True):
                    self.assertEqual(state.heavy, seat == 31)
                    self.assertEqual(state.attack, seat is None)

    def test_reconnect_reserves_the_matching_pad_before_replacing_auto_seat(self) -> None:
        first, assigned, alternate = GamepadState(), GamepadState(), GamepadState()
        first.identity = "a" * 32
        assigned.identity = "b" * 32
        alternate.identity = "c" * 32
        settings = ControllerSettings(player2=assigned.identity)
        seats = LocalSeats.start({2: assigned, 1: first}, settings=settings)
        assert seats is not None
        self.assertEqual((seats.first, seats.second), (1, 2))
        self.assertFalse(seats.check({5: alternate, 7: first}, confirm=True))
        self.assertEqual((seats.first, seats.second), (1, 2))
        self.assertFalse(seats.check({7: assigned, 5: alternate}))
        self.assertTrue(seats.check({7: assigned, 5: alternate}, confirm=True))
        self.assertEqual((seats.first, seats.second), (5, 7))
