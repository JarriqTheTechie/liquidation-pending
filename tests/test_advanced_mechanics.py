"""Exercise authored room features through a game, including rules and saves."""

import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

from engine.example.depot.main import ROOT, Depot
from engine.example.rule_examples import install_demo
from engine.input import InputFrame, Key
from engine.world2d import Vec2


class RoomFeatureTests(TestCase):
    def test_live_economy_and_race(self) -> None:
        with TemporaryDirectory() as directory:
            work = Path(directory)
            root = copytree(ROOT, work / "depot")
            install_demo(root)
            filename = root / "levels/dispatch.json"
            room = json.loads(filename.read_bytes())

            def feature(identity: str, kind: str, x: int, **settings: object) -> dict:
                return dict(id=identity, kind=kind, x=x, y=123, width=17, height=25, **settings)

            room["mechanics"] = {"features": [
                feature("spare-spawn", "spawn", 42),
                feature("supplies", "resource", 60, amount=4),
                feature("station", "craft", 80, costB=0),
                feature("repair", "build", 100),
                feature("lock", "hold", 128, duration=.05),
                feature("coil", "charge", 152, duration=.25, minimum=.04),
                feature("concert", "timing", 173, period=.2, window=.03),
                feature("cache", "loot", 195),
                feature("line", "race-start", 220, laps=2),
                feature("split", "race-split", 245, order=1),
                feature("seeded", "variant", 272, seed=41, alternateX=295),
            ]}
            filename.write_text(json.dumps(room), encoding="utf-8")
            saves = work / "saves"
            game = Depot(root, save_directory=saves)
            assert game.rules.room_features is not None
            self.assertEqual(game.controller.position, Vec2(50.5, 135.5))

            def tick(x: int, pressed: bool = False, times: int = 1) -> None:
                game.controller.teleport(Vec2(x, 136))
                for _ in range(times):
                    InputFrame(held=frozenset((Key.E,)) if pressed else frozenset()).apply(game.controls)
                    game.update(1 / 64)
                    game.controls._finish_frame()

            inventory = game.rules.runtime.state["inventory"]
            tick(87, True)
            self.assertFalse(inventory)
            tick(68)
            tick(68, True)
            self.assertEqual(inventory["scrap"], 4)
            tick(87)
            tick(87, True)
            self.assertEqual((inventory["scrap"], inventory["tool"]), (2, 1))
            tick(105)
            tick(105, True)
            self.assertEqual(inventory["scrap"], 0)
            tick(135)
            tick(135, True, 5)
            tick(158, False)
            tick(158, True, 5)
            tick(158, False)
            tick(178)
            tick(178, True)
            tick(199)
            tick(199, True)
            for x in (224, 250, 224, 250, 224):
                tick(x)

            traces = {row["event"]: row["data"] for row in game.rules.runtime.trace}
            expected = {
                "mechanic.denied", "mechanic.gathered", "mechanic.crafted", "mechanic.built",
                "mechanic.completed", "mechanic.charged", "mechanic.timed", "mechanic.loot",
                "race.started", "race.split", "race.lap_completed", "race.completed",
            }
            self.assertTrue(expected <= traces.keys(), expected - traces.keys())
            self.assertEqual(traces["race.completed"]["lap"], 2)
            self.assertGreater(traces["race.split"]["seconds"], 0)
            self.assertFalse(traces["mechanic.timed"]["success"])
            variant = game.rules.room_features.art["seeded"].transform.position
            self.assertIn("repair", game.rules.room_features.barriers)
            game.rules.checkpoint(game.controller.position)
            reopened = Depot(root, save_directory=saves)
            assert reopened.rules.room_features is not None
            self.assertEqual(reopened.rules.room_features.art["seeded"].transform.position, variant)
            self.assertEqual(reopened.rules.room_features.snapshot(), ["cache", "repair", "supplies"])
            self.assertIn("repair", reopened.rules.room_features.barriers)
