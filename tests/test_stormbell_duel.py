"""Stormbell acceptance fixtures use the rendered rigs' sword paths and shrine collision."""

import unittest
from collections import Counter
from math import hypot

from engine.collision import Bounds, CollisionWorld, Wall
from engine.example.stormbell import shrine
from engine.example.stormbell.controls import read_command
from engine.example.stormbell.duel import Command, Fighter, Mission, Stage
from engine.example.stormbell.duel_blades import traces
from engine.example.stormbell.duel_moves import CLIPS, STRIKES, swept_contact
from engine.example.stormbell.duel_replay import MeasuredWalk, demonstration
from engine.example.stormbell.duel_trials import VOTIVES
from engine.geometry import Position
from engine.input import Controls, GamepadButton, InputFrame, Key, MouseButton, Stick


class StormbellTests(unittest.TestCase):
    def test_cell_filtered_sweeps_match_native_and_keep_new_solids(self) -> None:
        fast = shrine.build_world()
        native = CollisionWorld(
            item.collider
            for item in fast.registrations
            if isinstance(item.collider, Wall)
        )
        bounds = Bounds(width=0.6, height=1.8, depth=0.6)
        # Cast on and across cell boundaries, stair landings and the bridge rails.
        for z in range(-8, 145, 4):
            for x, delta in (
                (0, Position(y=-4)),
                (4.6, Position(x=4)),
                (0, Position(z=32)),
            ):
                p = Position(x=x, y=shrine.ground(x, z) + 1.9, z=z)
                self.assertEqual(
                    fast.sweep(bounds, at=p, displacement=delta),
                    native.sweep(bounds, at=p, displacement=delta),
                )
        gate = Wall(
            center=Position(x=0, y=2, z=64), bounds=Bounds(width=2, height=2, depth=1)
        )
        new = fast.register(gate, layer=2)
        origin, delta = Position(x=-2, y=2, z=64), Position(x=4)
        hit = fast.sweep(bounds, at=origin, displacement=delta, layers=2)
        self.assertIsNotNone(hit)
        assert hit is not None
        self.assertIs(hit.collider, gate)
        self.assertIsNone(
            fast.sweep(
                bounds,
                at=origin,
                displacement=delta,
                layers=2,
                exclude_registrations=frozenset({new}),
            )
        )
        fast.remove(new)
        self.assertIsNone(fast.sweep(bounds, at=origin, displacement=delta, layers=2))

    def test_votive_practice_sequential_goals_reward_and_exit(self) -> None:
        game = Mission()
        game.step(Command(interact=True))
        votive = VOTIVES[0]
        feet = Position(
            x=votive.location.x - 0.45,
            y=shrine.ground(votive.location.x, votive.location.z),
            z=votive.location.z,
        )
        game.player = game._fighter("courier", "courier", feet, 0)
        game.player.hp = 53
        foe = game.enemies[0]
        foe.engaged = True
        self.assertNotIn(
            "inscription", {e.kind for e in game.step(Command(interact=True))}
        )
        foe.engaged = False
        self.assertIn("Interact", game.hint)
        self.assertIn(
            "inscription", {e.kind for e in game.step(Command(interact=True))}
        )
        game.step(Command(interact=True))
        trial = game.trial
        assert trial is not None
        trial.credit("riposte")  # A future lesson only counts once taught.
        self.assertEqual(trial.successes, {})
        self.assertIn(
            "trial_leave", {e.kind for e in game.step(Command(interact=True))}
        )
        self.assertIs(game.enemies[0], foe)
        self.assertEqual(game.player.hp, 53)
        for _ in range(2):
            game.step(Command(interact=True))
        practice = MeasuredWalk()
        events: Counter[str] = Counter()
        for _ in range(8000):
            if game.trial is None:
                break
            # Let the echo win its first assessment. The rematch should keep all
            # completed forms and leave the real courier and encounter intact.
            if game.trial.assessment and not events["training_retry"]:
                command = Command()
            else:
                command = practice(game)
            events.update(e.kind for e in game.step(command))
        self.assertEqual(events["assessment"], 1)
        self.assertEqual(events["training_retry"], 1)
        self.assertEqual(events["trial_complete"], 1)
        self.assertEqual(game.completed_trials, {votive.title})
        self.assertIs(game.enemies[0], foe)
        self.assertEqual((game.player.hp, game.player.max_hp), (59, 106))
        self.assertEqual(game.stage, Stage.ASCENT)
        self.assertFalse(foe.engaged)

    def pair(self, name: str = "Attack1") -> tuple[Mission, Fighter]:
        game = Mission()
        game.step(Command(interact=True))
        foe = game.enemies[0]
        # Use the actual landing, directly in front of the sentinel's starting mark.
        start = foe.position + Position(z=-1.08)
        game.player = game._fighter("courier", "courier", start, 0)
        foe.engaged = True
        foe.start(name)
        game.target = foe
        return game, foe

    def test_native_socket_sweeps_and_controls(self) -> None:
        paths = traces()
        for name in ("Light1", "Light2", "Light3", "Heavy", "Riposte"):
            trace = paths["courier", name]
            self.assertGreater(len(trace.poses), 10)
            self.assertAlmostEqual(trace.start, CLIPS[name].active_start)
            a, b = trace.at((trace.start + trace.end) / 2)
            self.assertGreater((b - a).length(), 0.55)
        before = (Position(x=-1, y=1, z=0.5), Position(x=-1, y=1, z=2.5))
        after = (Position(x=1, y=1, z=0.5), Position(x=1, y=1, z=2.5))
        self.assertIsNotNone(swept_contact(before, after, Position(z=1), 1.8, 0.32))
        self.assertIsNone(swept_contact(before, after, Position(x=3, z=1), 1.8, 0.32))
        c = Controls()
        InputFrame(held=frozenset({Key.W, MouseButton.LEFT})).apply(c)
        human = read_command(c, 90)
        self.assertAlmostEqual(human.move_x, 1)
        self.assertTrue(human.light)
        InputFrame(
            left_stick=Stick(0.7, 0), held=frozenset({GamepadButton.EAST})
        ).apply(c)
        pad = read_command(c, 0)
        self.assertTrue(pad.parry)
        self.assertAlmostEqual(pad.move_x, 0.7)

    def test_attack_window_damage_once_failed_parry_and_pause(self) -> None:
        game, foe = self.pair()
        count: Counter[str] = Counter()
        # This parry expires well before the cut.
        for i in range(65):
            count.update(e.kind for e in game.step(Command(parry=i == 2)))
            if foe.clip == "Attack1" and foe.clip_time < CLIPS["Attack1"].active_start:
                self.assertEqual(game.player.hp, game.player.max_hp)
        self.assertEqual(count["impact"], 1)
        self.assertEqual(game.player.max_hp - game.player.hp, STRIKES["Attack1"].damage)
        game.step(Command(pause=True))
        moment = (game.player.hp, foe.clip_time, game.ticks)
        for _ in range(30):
            self.assertEqual(game.step(Command(light=True)), ())
        self.assertEqual(moment, (game.player.hp, foe.clip_time, game.ticks))
        game.step(Command(pause=True))
        self.assertFalse(game.paused)

    def test_parry_opens_riposte(self) -> None:
        game, foe = self.pair()
        foe.posture = foe.max_posture - 20
        counts: Counter[str] = Counter()
        for _ in range(180):
            cmd = Command(
                parry=foe.clip == "Attack1" and 0.49 < foe.clip_time < 0.52,
                light=foe.clip == "Break",
            )
            counts.update(e.kind for e in game.step(cmd))
            if counts["riposte"]:
                break
        self.assertEqual(game.player.hp, game.player.max_hp)
        self.assertEqual(
            (counts["deflect"], counts["break"], counts["riposte"]), (1, 1, 1)
        )
        self.assertEqual(foe.max_hp - foe.hp, STRIKES["Riposte"].damage)

    def test_full_route_death_checkpoint_phase_and_bell_replay(self) -> None:
        game = Mission()
        seen: Counter[str] = Counter()
        switched = False
        gave_up = False
        retried = False
        for _ in range(18000):
            cmd = demonstration(game)
            if (
                game.stage == Stage.BRIDGE
                and all(e.engaged and e.alive for e in game.enemies[1:3])
                and not switched
            ):
                game.step(Command(lock=game.target is None))
                first = game.target
                game.step(Command(cycle=True))
                self.assertIsNotNone(game.target)
                self.assertIsNot(game.target, first)
                switched = True
            if game.stage == Stage.BOSS and not retried:
                cmd = Command()  # Let the guardian win one attempt.
                gave_up = True
            if game.stage == Stage.DEFEAT and gave_up:
                game.step(Command(interact=True))
                self.assertTrue(game.checkpoint)
                self.assertEqual(game.player.hp, game.player.max_hp)
                self.assertGreater(game.player.position.z, shrine.CHECKPOINT.z - 1)
                self.assertTrue(all(not e.alive for e in game.enemies[:-1]))
                self.assertEqual(game.guardian.hp, game.guardian.max_hp)
                retried = True
                continue
            seen.update(e.kind for e in game.step(cmd))
            if game.stage == Stage.VICTORY:
                break
        self.assertTrue(switched and gave_up and retried)
        self.assertEqual(game.stage, Stage.VICTORY)
        self.assertEqual(seen["checkpoint"], 1)
        self.assertEqual(seen["phase"], 1)
        self.assertGreater(seen["shock"], 0)
        self.assertEqual(seen["bell_ring"], 1)
        game.step(Command(interact=True))
        self.assertEqual(game.stage, Stage.BOSS)
        self.assertTrue(game.guardian.engaged)
        self.assertEqual(game.guardian.phase, 1)
        self.assertLess(
            hypot(game.player.position.x, game.player.position.z - shrine.GUARDIAN.z),
            10,
        )
