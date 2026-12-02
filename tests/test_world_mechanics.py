"""Focused checks of shared clocks, economy stations and the second local player."""

import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.example.depot.main import Depot, ROOT
from engine.example.rule_examples import install_demo
from engine.input import GamepadButton, GamepadState, InputFrame, Key
from engine.world2d import Vec2


def stage(identity: str, kind: str, x: float = 62., **fields: object) -> dict:
    return dict(id=identity,kind=kind,x=x,y=125,width=20,height=22,**fields)


def project(directory: Path, rows: list[dict]) -> Path:
    root = copytree(ROOT, directory / "depot")
    install_demo(root)
    filename = root / "levels/dispatch.json"
    data = json.loads(filename.read_bytes())
    data["mechanics"] = {"stages": rows, "enemies": [{"id": "sentry", "x": 300, "y": 185, "speed": 0, "damage": 0}]}
    filename.write_text(json.dumps(data), encoding="utf-8")
    return root


def step(game: Depot, *keys: Key, x: float | None = None, ticks: int = 1) -> None:
    if x is not None:
        game.controller.teleport(Vec2(x, 135))
    for _ in range(ticks):
        InputFrame(held=frozenset(keys)).apply(game.controls)
        game.update(1/64)
        game.controls._finish_frame()


class WorldMechanicsTests(TestCase):
    def test_trade_storage_jobs_weather_schedules_and_restore(self) -> None:
        with TemporaryDirectory() as directory:
            work = Path(directory)
            root = project(work, [
                stage("clock", "world-clock", daySeconds=24, startHour=7.9),
                stage("weather", "weather-cycle", cycleHours=1),
                stage("sentry-shift", "npc-schedule", target="sentry", opens=8, closes=12),
                stage("delivery", "restock",target="shop", atHour=8.3),
                stage("shop", "shop", 62, stock=1),
                stage("swap", "barter", 116, item="fiber"),
                stage("store", "storage", 140),
                stage("machine", "production", 170, item="fabric", costItem="fiber", price=1, seconds=.1),
            ])
            game = Depot(root, save_directory=work / "saves")
            rules = game.rules
            rules.runtime.exchange_inventory({}, {"coins":8, "scrap":5}, room="dispatch", source="shop")
            assert rules.room_world is not None
            self.assertFalse(rules.room_world.is_on_duty("sentry"))
            step(game, Key.E, x=68)
            step(game, x=68)
            step(game, Key.E, x=68)
            self.assertEqual(rules.runtime.state["inventory"]["tool"], 1)
            step(game, x=68, ticks=27)
            self.assertTrue(rules.room_world.is_on_duty("sentry"))
            step(game, Key.E, x=68)
            self.assertEqual(rules.runtime.state["inventory"]["tool"], 2)

            step(game, x=121)
            step(game, Key.E, x=121)
            step(game, x=147)
            step(game, Key.E, x=147)
            self.assertEqual(rules.runtime.state["inventory"].get("scrap"), 2)
            step(game, x=147)
            step(game, Key.E, Key.LEFT_SHIFT, x=147)
            self.assertEqual(rules.runtime.state["inventory"].get("scrap"), 3)
            step(game, x=179)
            step(game, Key.E, x=179)
            self.assertEqual(rules.runtime.state["inventory"]["fiber"], 0)
            rules.checkpoint(game.controller.position)
            restored = Depot(root, save_directory=work / "saves")
            step(restored, x=179, ticks=10)
            step(restored, Key.E, x=179)
            self.assertEqual(restored.rules.runtime.state["inventory"]["fabric"], 1)
            self.assertGreater(restored.rules.world_state.hours or 0., rules.world_state.hours or 0.)
            self.assertEqual(restored.rules.world_state.day_seconds,24.)
            start = restored.rules.world_state.hours or 0.
            restored.manager.switch_to(restored._open("sorting"))
            step(restored,ticks=16)
            self.assertAlmostEqual(restored.rules.world_state.hours or 0.,start+.25)
            emitted = {event["event"] for event in rules.runtime.trace}
            self.assertTrue({"world.weather_changed","world.schedule_changed","world.restocked","economy.traded",
                             "economy.storage_changed","economy.production_started"} <= emitted)

    def test_drop_in_split_and_revive(self) -> None:
        with TemporaryDirectory() as directory:
            work = Path(directory)
            game = Depot(project(work,[stage("co-op","local-coop", camera="split",reviveHold=.125)]),
                         save_directory=work/"saves")
            coop = game.rules.coop
            assert coop is not None
            step(game, Key.KP_0)
            self.assertIsNotNone(game.scene.split_cameras)
            self.assertTrue(coop.joined)
            assert coop.second is not None
            x = coop.second.position.x
            step(game,Key.KP_6,ticks=8)
            self.assertGreater(coop.second.position.x,x)
            self.assertEqual(game.controller.position,game.room.spawn)
            combat = game.rules.combat
            assert combat is not None
            combat.dead = True
            combat.respawn = 0.
            coop.second.teleport(game.controller.position+Vec2(24,0))
            step(game,Key.KP_ENTER,ticks=10)
            self.assertFalse(combat.dead)
            self.assertIn("coop.revived",{event["event"] for event in game.rules.runtime.trace})
            step(game)
            step(game,Key.KP_0)
            self.assertFalse(coop.joined)
            self.assertIsNone(game.scene.split_cameras)

    def test_project_bindings_drive_attacks_board_and_only_the_partner_pad(self) -> None:
        with TemporaryDirectory() as directory:
            work = Path(directory)
            root = project(work, [stage("co-op", "local-coop"),
                                  {**stage("board", "tactics-board", x=40), "width": 110, "height": 72}])
            roompath = root / "levels/dispatch.json"
            room = json.loads(roompath.read_bytes())
            room["mechanics"]["combat"] = {"projectileDamage": 1}
            roompath.write_text(json.dumps(room))
            manifest = root / "game.json"
            config = json.loads(manifest.read_bytes())
            config["mechanicBindings"] = {
                "combat.projectile": {"keys": ["F2"]},
                "tactics.toggle": {"keys": ["F3"]}, "tactics.commit": {"keys": ["F4"]},
                "coop.join": {"keys": [], "gamepad": ["EAST"]},
            }
            manifest.write_text(json.dumps(config))
            game = Depot(root, save_directory=work / "saves")
            combat, board, coop = game.rules.combat, game.rules.turns, game.rules.coop
            assert combat is not None and board is not None and coop is not None
            step(game, Key.K)
            self.assertEqual(combat.shot_count, 0)
            step(game, Key.F2)
            self.assertEqual(combat.shot_count, 1)
            self.assertIn("F2", combat.hud.text)
            step(game, Key.TAB)
            self.assertFalse(board.open)
            step(game, Key.F3)
            self.assertTrue(board.open)
            unit = board.active
            step(game, Key.ENTER)
            self.assertEqual(board.active, unit)
            self.assertIn("F4", board.hud.text)
            step(game, Key.F4)
            self.assertNotEqual(board.active, unit)
            step(game, Key.F3)
            step(game, Key.KP_0)
            self.assertFalse(coop.joined)
            first, second = GamepadState(), GamepadState()
            game.controls._gamepads.update({1: first, 2: second})
            first._press(GamepadButton.EAST)
            step(game)
            self.assertFalse(coop.joined)
            second._press(GamepadButton.EAST)
            step(game)
            self.assertTrue(coop.joined)
