"""Drive rules through the same starter updates that ship in Windows game exports."""

import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.example.bellhop.main import Bellhop
from engine.example.depot.main import Depot
from engine.example.rule_examples import install_demo
from engine.input import Key
from engine.rules import run_scenario


class NativeRulesTests(TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.slots = self.base / "progress"

    def project(self, starter: str) -> Path:
        root = self.base / starter
        copytree(Path(__file__).resolve().parents[1] / "engine" / "example" / starter, root)
        install_demo(root)
        return root

    def tick(self, game: Depot | Bellhop, *keys: Key) -> None:
        engine.InputFrame(held=frozenset(keys)).apply(game.controls)
        game.update(1 / 64)
        game.controls._finish_frame()

    def test_player_enters_and_exits_the_union_of_an_objects_attached_triggers(self) -> None:
        root = self.project("depot")
        path = root / "levels" / "dispatch.json"
        room = json.loads(path.read_bytes())
        world = room["world2d"]
        actors = {row["name"]: index for index, row in enumerate(world["entities"])}
        sign = actors["station-sign"]
        player = actors["player"]
        poses = world["transforms"]
        world["colliders"] = []
        poses[world["entities"][sign]["transform"]] = {"position": {"x": 52, "y": 150}}

        def box(owner: int, x: int, y: int, width: int, height: int, **fields: object) -> None:
            poses.append({"parent": world["entities"][owner]["transform"], "position": {"x": x, "y": y}})
            world["colliders"].append({"entity": owner, "transform": len(poses)-1,
                "shape": {"kind": "box", "width": width, "height": height}, **fields})

        # The player's feet are fourteen pixels below the sprite center. Only the feet touch the strip.
        box(player, 0, 14, 8, 4, layer=1, mask=2, role="character")
        box(sign, 0, 0, 20, 6, layer=2, mask=1, sensor=True)
        box(sign, 18, 0, 20, 6, layer=2, mask=1, sensor=True)
        box(sign, 38, 0, 20, 6, layer=4, mask=1, sensor=True)
        path.write_text(json.dumps(room), encoding="utf-8")
        path = root / "rules.json"
        sheet = json.loads(path.read_bytes())
        for event in ("trigger.entered", "trigger.exited"):
            sheet["rules"].append({"id": event, "name": event,
                "when": {"event": event, "source": "dispatch/station-sign", "filters": {"actor": "dispatch/player"}},
                "then": []})
        path.write_text(json.dumps(sheet), encoding="utf-8")

        game = Depot(root, save_directory=self.slots)
        def edges() -> list[str]:
            return [row["event"] for row in game.rules.runtime.trace if row.get("matched") and row["event"].startswith("trigger.")]

        self.assertEqual(edges(), ["trigger.entered"])
        for x in (52, 61, 70, 78):
            game.controller.teleport(engine.Vec2(x, 136))
            self.tick(game)
        self.assertEqual(edges(), ["trigger.entered"])
        for x in (90, 91, 70):
            game.controller.teleport(engine.Vec2(x, 136))
            self.tick(game)
        self.assertEqual(edges(), ["trigger.entered", "trigger.exited", "trigger.entered"])
        game._open("dispatch")
        self.assertEqual(edges(), ["trigger.entered", "trigger.exited", "trigger.entered", "trigger.entered"])

    def test_last_pickup_and_use_same_tick_return_restore_and_new_game(self) -> None:
        root = self.project("depot")
        path = root / "levels" / "dispatch.json"
        first = json.loads(path.read_bytes())
        # Put the final required pickup just inside the exit. A single tick must resolve both.
        next(obj for obj in first["objects"] if obj["id"] == "parcel-3").update(x=354, y=130)
        path.write_text(json.dumps(first), encoding="utf-8")
        game = Depot(root, save_directory=self.slots)
        for obj in game.pickup_objects[:2]:
            game.controller.teleport(obj.position)
            self.tick(game)
        game.controller.teleport(engine.Vec2(342, 147))
        self.tick(game, Key.E)
        self.assertEqual(game.room.id, "dispatch")
        self.assertIn("locked", game.prompt.text.lower())
        self.assertTrue(any(e["event"] == "interaction.denied" and e["data"]["reason"] == "locked"
                            for e in game.rules.runtime.trace))
        self.tick(game)
        game.controller.teleport(game.pickup_objects[2].position)
        self.tick(game, Key.E)
        self.assertEqual(game.room.id, "sorting")
        self.assertEqual(game.rules.runtime.state["collected"], [f"dispatch/parcel-{n}" for n in range(1, 4)])
        resumed = Depot(root, save_directory=self.slots)
        self.assertEqual((resumed.room.id, resumed.controller.position), ("sorting", game.controller.position))
        self.assertFalse(any(e["event"] == "pickup.collected" for e in resumed.rules.runtime.trace))
        resumed.controller.teleport(resumed.pickup_objects[0].position)
        self.tick(resumed)
        self.assertIn("sorting/parcel-1", resumed.rules.runtime.state["collected"])
        back = resumed.room.matching("door")[0]
        resumed.controller.teleport(back.position + back.size * .5)
        self.tick(resumed, Key.E)
        self.assertEqual(resumed.room.id, "dispatch")
        self.assertFalse(any(s.visible for s in resumed.pickups))
        self.assertTrue(resumed.rules.runtime.is_unlocked("dispatch", "to-sorting"))
        self.tick(resumed, Key.R)
        self.assertEqual(resumed.rules.runtime.state["collected"], [])
        self.assertFalse(resumed.rules.runtime.is_unlocked("dispatch", "to-sorting"))
        self.assertEqual(Depot(root, save_directory=self.slots).saved.collected, set())

    def test_timed_switch_disables_and_restores_an_actual_hazard(self) -> None:
        root = self.project("depot")
        game = Depot(root, level_id="sorting", save_directory=self.slots)
        switch, hazard = (game.room.matching(kind)[0] for kind in ("switch", "hazard"))
        game.controller.teleport(switch.position + switch.size * .5)
        self.tick(game, Key.E)
        self.assertFalse(game.rules.enabled(hazard))
        crossing = hazard.position + hazard.size * .5
        game.controller.teleport(crossing)
        for _ in range(191):
            self.tick(game)
        self.assertEqual(game.controller.position, crossing)
        self.assertFalse(game.mechanisms[hazard.id].visible)
        self.tick(game)
        self.assertTrue(game.rules.enabled(hazard))
        self.assertEqual(game.controller.position, game.room.spawn)
        self.assertEqual(sum(e["event"] == "hazard.triggered" for e in game.rules.runtime.trace), 1)

    def test_restored_timer_finishes_on_the_original_tick_and_newer_slot_survives_failed_load(self) -> None:
        root = self.project("depot")
        game = Depot(root, level_id="sorting", save_directory=self.slots)
        switch = game.room.matching("switch")[0]
        game.controller.teleport(switch.position + switch.size * .5)
        self.tick(game, Key.E)
        for _ in range(40):
            self.tick(game)
        at = game.rules.runtime.tick
        game.rules.checkpoint(game.controller.position)
        restored = Depot(root, save_directory=self.slots)
        hazard = restored.room.matching("hazard")[0]
        self.assertEqual(restored.rules.runtime.tick, at)
        self.assertFalse(restored.rules.enabled(hazard))
        for _ in range(151):
            self.tick(restored)
        self.assertFalse(restored.rules.enabled(hazard))
        self.tick(restored)
        self.assertTrue(restored.rules.enabled(hazard))
        slot = next(self.slots.rglob("slot-checkpoint.json"))
        newer = b'{"version":100,"progress":{}}'
        slot.write_bytes(newer)
        failed = Depot(root, save_directory=self.slots)
        self.assertEqual(slot.read_bytes(), newer)
        self.assertEqual(failed.room.id, failed.project.start_level)
        self.assertTrue(any(e["event"] == "load.failed" for e in failed.rules.runtime.trace))

    def test_saved_pickup_follows_authored_rename_in_native_progress_and_rules(self) -> None:
        root = self.project("depot")
        game = Depot(root, save_directory=self.slots)
        game.controller.teleport(game.pickup_objects[0].position)
        self.tick(game)
        game.rules.checkpoint(game.controller.position)
        path = root / "levels" / "dispatch.json"
        doc = json.loads(path.read_bytes())
        next(o for o in doc["objects"] if o["id"] == "parcel-1")["id"] = "moon-rock"
        path.write_text(json.dumps(doc), encoding="utf-8")
        path = root / "rules.json"
        rules = json.loads(path.read_text(encoding="utf-8").replace("dispatch/parcel-1","dispatch/moon-rock"))
        rules["aliases"] = {"dispatch/parcel-1":"dispatch/moon-rock"}
        path.write_text(json.dumps(rules), encoding="utf-8")
        restored = Depot(root, save_directory=self.slots)
        self.assertEqual(restored.rules.runtime.state["collected"], ["dispatch/moon-rock"])
        self.assertEqual(restored.saved.collected, {0})
        self.assertFalse(restored.pickups[0].visible)
        self.tick(restored)
        self.assertFalse(any(r["event"] == "pickup.collected" for r in restored.rules.runtime.trace))

    def test_bellhop_uses_the_same_gate_template_and_reports_actual_jumps(self) -> None:
        root = self.project("bellhop")
        bellhop = Bellhop(root=root, save_directory=self.slots)
        game = bellhop.game
        door = game.course.matching("door")[0]
        game.controller.teleport(door.position + door.size * .5)
        self.tick(bellhop, Key.E)
        self.assertEqual(bellhop.game.course.id, "rooftops")
        self.assertIn("three", bellhop.rules.notice)
        for target in game.pickup_objects[:3]:
            game.controller.teleport(target.position)
            self.tick(bellhop)
        self.assertTrue(bellhop.rules.runtime.is_unlocked(game.course.id, door.id))
        game.controller.teleport(door.position + door.size * .5)
        self.tick(bellhop, Key.E)
        self.assertEqual(bellhop.game.course.id, "tower")
        for _ in range(24):
            self.tick(bellhop)
        self.tick(bellhop, Key.SPACE)
        for _ in range(65):
            self.tick(bellhop)
        trace = [e["event"] for e in bellhop.rules.runtime.trace]
        self.assertEqual(trace.count("jump.launched"), 1)
        self.assertIn("jump.apex", trace)
        self.assertIn("movement.landed", trace)

    def test_published_scenarios_pass_in_both_starters(self) -> None:
        for starter in ("depot", "bellhop"):
            root = self.project(starter)
            rules = json.loads((root / "rules.json").read_bytes())
            rooms = {p.stem: json.loads(p.read_bytes()) for p in (root / "levels").glob("*.json")}
            for case in json.loads((root / ".studio" / "rule-tests.json").read_bytes()):
                with self.subTest(starter=starter, scenario=case["id"]):
                    result = run_scenario(rules, case, rooms, starter)
                    self.assertTrue(result["passed"], result["steps"])

    def test_pause_menu_emits_real_ui_changes_and_stops_fixed_time(self) -> None:
        root = self.project("depot")
        game = Depot(root, audio=engine.Audio(), save_directory=self.slots)
        frame = game.rules.run_frame(controls=game.controls)
        self.tick(game)
        for key in (Key.P, None, Key.DOWN, None, Key.ENTER, None, Key.P):
            engine.InputFrame(held=frozenset([key] if key else [])).apply(game.controls)
            with game.controls._draw_input():
                frame(.1)
        self.assertFalse(game.rules.simulation.paused)
        self.assertEqual(game.rules.runtime.tick, 1)
        trace = [e["event"] for e in game.rules.runtime.trace]
        for event in ("game.paused","menu.opened","input.context_changed","selection.changed","selection.confirmed",
                      "button.activated","setting.changed","ui.focus_changed","menu.closed","game.resumed"):
            self.assertIn(event, trace)

    def test_sprite_fade_reverses_and_restores_the_original_draw_order(self) -> None:
        root = self.project("depot")
        path = root / "rules.json"
        book = json.loads(path.read_bytes())
        target = "dispatch/station-sign"
        for event, opacity, options in (("zone.entered", .6, {"abovePlayer": True}),
                                        ("zone.exited", 1., {}), ("room.entered", .9, {"seconds": 0})):
            book["rules"].append({"id": event, "name": event, "room": "dispatch", "when": {"event": event},
                                  "then": [{"type": "sprite.fade", "target": target, "value": opacity, "data": options}]})
        path.write_text(json.dumps(book), encoding="utf-8")
        game = Depot(root, save_directory=self.slots)
        sign = game.rules.sprites[target]
        self.assertIsInstance(sign, engine.Sprite)
        self.assertEqual((sign.opacity, sign.layer), (.9, 1))
        game.rules.emit("zone.entered", "awning", actor="player")
        self.assertEqual((sign.opacity, sign.layer), (.9, game.player.layer + 1))
        game.update(.1)
        self.assertAlmostEqual(sign.opacity, .75)
        game.rules.emit("zone.exited", "awning", actor="player")
        game.update(.1)
        self.assertAlmostEqual(sign.opacity, .875)
        self.assertGreater(sign.layer, game.player.layer)
        game.rules.emit("zone.entered", "awning", actor="player")
        game.update(.2)
        self.assertEqual(sign.opacity, .6)
        game.rules.emit("zone.exited", "awning", actor="player")
        game.update(.2)
        self.assertEqual((sign.opacity, sign.layer), (1., 1))
        game.rules.emit("zone.entered", "awning", actor="player")
        game.update(.1)
        game._open("sorting")
        game.update(.2)
        self.assertEqual((sign.opacity, sign.layer), (1., 1))
        game._open("dispatch")
        self.assertEqual(game.rules.sprites[target].opacity, .9)
        game.rules.emit("zone.entered", "awning", actor="player")
        game.rules.restart()
        self.assertEqual((game.rules.sprites[target].opacity, game.rules.sprites[target].layer), (1., 1))
