"""Native controls, actual cast sword paths and the market's persistent quest state."""

import unittest
from collections import Counter
from math import hypot

from engine.example.indigo_quay.controls import read_command
from engine.example.indigo_quay.market_stories import ERRANDS
from engine.example.indigo_quay.mission import Command, Fighter, Mission, Stage
from engine.example.indigo_quay.replay import demonstration
from engine.example.indigo_quay.sword import CLIPS, STRIKES, traces
from engine.geometry import Position
from engine.input import Controls, GamepadButton, InputFrame, Key, MouseButton, Stick


class IndigoQuayMissionTests(unittest.TestCase):
    def test_keyboard_and_controller_edges_movement_and_guard_hold(self) -> None:
        c = Controls()
        InputFrame(
            held=frozenset({Key.W, Key.D, Key.LEFT_CTRL, Key.E, MouseButton.LEFT})
        ).apply(c)
        cmd = read_command(c, 90)
        self.assertAlmostEqual(cmd.move_x, 2**-0.5)
        self.assertAlmostEqual(cmd.move_z, -(2**-0.5))
        self.assertTrue(cmd.light and cmd.run and cmd.guard and cmd.parry)
        c._finish_frame()
        InputFrame(held=frozenset({Key.E})).apply(c)
        cmd = read_command(c, 0)
        self.assertTrue(cmd.guard)
        self.assertFalse(cmd.parry)
        InputFrame(
            held=frozenset(
                {GamepadButton.EAST, GamepadButton.NORTH, GamepadButton.DPAD_DOWN}
            ),
            left_stick=Stick(0.7, 0),
        ).apply(c)
        cmd = read_command(c, 0)
        self.assertEqual(cmd.move_x, 0.7)
        self.assertTrue(cmd.guard and cmd.heavy and cmd.interact)
        self.assertFalse(cmd.run)
        InputFrame(
            held=frozenset({GamepadButton.SOUTH, GamepadButton.DPAD_LEFT}),
            left_stick=Stick(0, 1),
        ).apply(c)
        cmd = read_command(c, 0)
        self.assertTrue(cmd.journal and cmd.dodge and cmd.run)

    def test_every_fighter_has_three_forward_cast_socket_tracks(self) -> None:
        measured = traces()
        for model in ("ren", "bandit_1", "bandit_2", "bandit_3", "bandit_4"):
            for clip in STRIKES:
                path = measured[model, clip]
                self.assertGreaterEqual(len(path.poses), 18)
                self.assertAlmostEqual(path.start, CLIPS[clip].active_start)
                base, tip = path.at((path.start + path.end) / 2)
                self.assertGreater((tip - base).length(), 0.60)
                self.assertGreater(tip.z, 1.05)
                self.assertGreater((path.poses[0][1] - path.poses[-1][1]).length(), 0.6)

    def pair(self) -> tuple[Mission, Fighter]:
        game = Mission()
        enemy = game.enemies[0]
        game.player = game._make_hero(enemy.position + Position(z=-1.13))
        game._begin_fight(Stage.FIRST_FIGHT)
        game.enemies[1].engaged = False
        game._initiative = 20
        enemy.yaw = 180
        enemy.start("Light1")
        return game, enemy

    def test_sword_hits_once_and_facing_and_timing_distinguish_defenses(self) -> None:
        for mode in ("unready", "back", "deflect", "guard", "dodge"):
            game, foe = self.pair()
            if mode == "back":
                game.target = None
                game.player.yaw = 180
            events: Counter[str] = Counter()
            for tick in range(38):
                cmd = Command(
                    guard=mode in ("guard", "back"),
                    parry=mode == "deflect" and tick == 14,
                    dodge=mode == "dodge" and tick == 14,
                    move_x=0.1 if mode == "dodge" and tick == 14 else 0,
                )
                events.update(e.kind for e in game.step(cmd))
                if foe.clip_time < 0.25 and tick < 16:
                    self.assertEqual(game.player.hp, 100)
            if mode in ("unready", "back"):
                self.assertEqual((events["impact"], game.player.hp), (1, 90), mode)
            elif mode == "deflect":
                self.assertEqual((events["deflect"], game.player.hp), (1, 100))
                self.assertGreater(foe.stagger, 0)
            elif mode == "guard":
                self.assertEqual((events["guard"], game.player.hp), (1, 100))
                self.assertGreater(game.player.posture, 0)
            else:
                self.assertEqual((events["dodge"], game.player.hp), (1, 100))

    def test_hitstop_preserves_input_and_pause_preserves_combat_time(self) -> None:
        game, _ = self.pair()
        game.hitstop = 3
        start = game.player.position
        game.step(Command(dodge=True))
        game.step()
        game.step()
        self.assertEqual(game.player.position, start)
        game.step()
        self.assertEqual(game.player.clip, "Dodge")
        game.step(Command(pause=True))
        snapshot = (game.ticks, game.player.clip_time, game.enemies[0].clip_time)
        game.step(Command(heavy=True))
        self.assertEqual(
            snapshot, (game.ticks, game.player.clip_time, game.enemies[0].clip_time)
        )
        game.step(Command(pause=True))
        self.assertFalse(game.paused)

    def test_actual_dialogue_rewards_and_restores_damaged_street(self) -> None:
        game = Mission()
        self.assertEqual(len(game.crowd), 24)
        self.assertEqual(len({p.model for p in game.crowd}), 8)
        self.assertTrue(any(c.clip == "Work" for c in game.crowd))
        self.assertTrue(any(c.clip == "Walk" for c in game.crowd))
        for stop in ERRANDS[0].stops:
            person = game.vendor(stop.person)
            game.player.body = game._body(
                person.position.x, person.position.z - 0.8, game.player.height
            )
            self.assertIn(stop.prompt, game.hint)
            game.step(Command(interact=True))
            self.assertEqual(game.speaker, person.name)
            for _ in stop.lines:
                game.step(Command(interact=True))
        self.assertEqual((game.jobs[0], game.player.max_hp), (4, 103))
        while game.stage != Stage.CROSSING and game.ticks < 3000:
            game.step(demonstration(game))
        self.assertEqual(game.stage, Stage.CROSSING)
        self.assertEqual(game.damage, 1)
        self.assertTrue(any(p.mode == "shelter" for p in game.crowd))
        post = game._checkpoint
        for _ in range(25):
            game.step()
        game.stage = Stage.DEFEAT
        game.step(Command(retry=True))
        self.assertEqual(game.stage, Stage.CROSSING)
        self.assertEqual(game.player.position.z, post.feet.z)
        self.assertEqual(
            (game.player.hp, game.player.max_hp, game.jobs[0], game.damage),
            (103, 103, 4, 1),
        )
        self.assertEqual(
            [p.position for p in game.crowd], [p.position for p in post.crowd]
        )
        self.assertIsNot(game.crowd[0], post.crowd[0])

    def test_direct_route_resolves_all_three_fights_and_returns_to_aya(self) -> None:
        m = Mission()
        counts: Counter[str] = Counter()
        encounters = []
        focused = set()
        for _ in range(13000):
            events = m.step(demonstration(m))
            counts.update(e.kind for e in events)
            if any(e.kind == "encounter" for e in events):
                encounters.append(m.stage)
            if m.target:
                focused.add(m.target.model)
            if m.stage == Stage.LAST_FIGHT:
                captain = m.enemies[-1]
                if captain.engaged:
                    self.assertFalse(any(a.alive for a in m.enemies[-3:-1]))
            if m.stage == Stage.COMPLETE:
                break
        self.assertEqual(m.stage, Stage.COMPLETE)
        self.assertEqual(
            encounters, [Stage.FIRST_FIGHT, Stage.SECOND_FIGHT, Stage.LAST_FIGHT]
        )
        self.assertEqual(focused, {"bandit_1", "bandit_2", "bandit_3", "bandit_4"})
        self.assertEqual(
            (counts["yield"], counts["captain"], counts["surrender"], m.damage),
            (7, 1, 1, 2),
        )
        self.assertGreater(counts["deflect"], 0)
        self.assertGreater(counts["counter"], 0)
        self.assertEqual(counts["defeat"], 0)
        self.assertTrue(all(p.mode != "shelter" for p in m.crowd))
        aya = m.vendor("aya")
        self.assertLess(
            hypot(
                aya.position.x - m.player.position.x,
                aya.position.z - m.player.position.z,
            ),
            2.5,
        )
        m.step(Command(interact=True))
        self.assertEqual((m.stage, m.damage, m.ticks), (Stage.LANDING, 0, 0))
