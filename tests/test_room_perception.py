from copy import deepcopy
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase

import engine
from engine.assets import TextureData
from engine.example.bellhop.campaign import ROOT as BELLHOP_ROOT
from engine.example.bellhop.main import Bellhop
from engine.example.depot.main import Depot, ROOT
from engine.input import Controls, Key
from engine.room_mechanics import RoomCombat, RoomCombatSpec
from engine.rules import empty_rules
from engine.world2d import Vec2


class RoomPerceptionTests(TestCase):
    def room(self, mechanics: object, *, saved: dict[str, Any] | None = None
             ) -> tuple[RoomCombat, engine.TopDownController2D, list[tuple[str, str, dict[str, Any]]]]:
        spec = RoomCombatSpec.read(mechanics)
        assert spec is not None
        world = engine.CollisionWorld2D()
        scene = engine.Scene(collision2d=world)
        player = engine.Sprite(TextureData(width=1, height=1, rgba=b"\xff" * 4))
        collider = scene.add_collider(scene.add(player, name="player"), engine.Box2D(10, 10), layer=1, mask=2)
        body = engine.TopDownController2D(world, collider)
        body.teleport(Vec2(100, 100))
        events: list[tuple[str, str, dict[str, Any]]] = []
        room = RoomCombat(spec, scene, player, "player", Vec2(600, 300), top_down=True, saved=saved,
                          emit=lambda name, source="", **fields: events.append((name, source, fields)))
        return room, body, events

    def tick(self, room: RoomCombat, body: engine.TopDownController2D, seconds: float = .1, *,
             keys: tuple[Key, ...] = (), path: str | None = None) -> None:
        controls = Controls()
        engine.InputFrame(held=frozenset(keys)).apply(controls)
        room.step(seconds, controls, body, Vec2(5, 5), facing="right", spawn=Vec2(100, 100), path=path)

    def test_cover_quiet_stance_suspicion_search_and_return(self) -> None:
        game, body, events = self.room({"enemies": [
            {"id": "scout", "behavior": "guard", "x": 160, "y": 100, "speed": 50,
             "perception": {"sightRange": 100, "hearingRange": 0, "noticeSeconds": .5, "searchSeconds": 1}}]})
        scout = game.enemies[0]
        self.tick(game, body, 1, keys=(Key.B,))
        self.assertEqual(scout.senses.suspicion, 0)
        wall = game.scene.add(engine.Transform2D(position=Vec2(125, 100)))
        game.scene.add_collider(wall, engine.Box2D(8, 36), layer=2, mask=1)
        self.tick(game, body, 1)
        self.assertEqual(scout.senses.suspicion, 0)
        game.scene.remove(wall)
        self.tick(game, body, .25)
        self.assertIn("Detection 50%", game.hud.text)
        self.assertEqual(scout.position, Vec2(160, 100))
        self.tick(game, body, .25)
        self.assertEqual(scout.senses.mode, "alert")
        body.teleport(Vec2(350, 100))
        self.tick(game, body, .3)
        self.assertEqual(scout.senses.mode, "search")
        self.assertEqual(scout.senses.last_known, Vec2(100, 100))
        self.assertLess(scout.position.x, 147.5)
        self.tick(game, body, .71)
        self.tick(game, body, 1)
        self.assertEqual(scout.position, scout.spec.position)
        self.assertEqual(scout.senses.mode, "idle")
        self.assertEqual([n for n, _, _ in events if n.startswith("ai.target")],
                         ["ai.target_acquired", "ai.target_lost"])
        self.assertEqual([d["threshold"] for n, _, d in events if n == "suspicion.crossed" and d["direction"] == "up"],
                         [50, 100])

    def test_hearing_and_calls_for_help_respect_depth_and_actor_enablement(self) -> None:
        game, body, events = self.room({"enemies": [
            {"id": "listener", "behavior": "guard", "x": 145, "y": 100, "speed": 0, "path": "near",
             "perception": {"hearingRange": 85, "sightRange": 0, "noticeSeconds": .1, "helpRange": 100}},
            *[{"id": name, "behavior": "guard", "x": 205, "y": 100, "path": path,
               "perception": {"sightRange": 0, "hearingRange": 0}}
              for name, path in (("ally", "near"), ("far-ally", "far"), ("disabled", "near"))]]})
        game.enabled = lambda name: name != "disabled"
        self.tick(game, body, 1, path="near")
        body.step(.1, Vec2(1, 0))
        self.tick(game, body, 1, path="far")
        self.tick(game, body, 1, keys=(Key.B,), path="near")
        self.assertFalse(any(n == "ai.heard_noise" for n, _, _ in events))
        self.tick(game, body, .2, path="near")
        states = [e.senses.mode for e in game.enemies]
        self.assertEqual(states, ["alert", "search", "idle", "idle"])
        self.assertEqual(game.enemies[1].senses.last_known, body.position)
        self.assertLess(game.enemies[1].position.x, 205)
        self.tick(game, body, .2, path="near")
        self.assertEqual([s for n, s, _ in events if n == "ai.help_called"], ["listener"])
        self.assertEqual([s for n, s, _ in events if n == "ai.heard_noise"], ["listener"])

    def test_escort_remains_safe_during_combat_and_completes_once_across_reload(self) -> None:
        course = {"combat": {"meleeDamage": 4, "projectileDamage": 4}, "enemies": [
            {"id": "traveler", "behavior": "escort", "x": 110, "y": 100, "speed": 100, "followDistance": 18,
             "arrivalRadius": 12, "destination": {"x": 180, "y": 100}},
            {"id": "monster", "behavior": "guard", "x": 130, "y": 100, "speed": 0}]}
        game, body, events = self.room(course)
        ally, monster = game.enemies
        self.tick(game, body, .1, keys=(Key.J,))
        self.assertEqual((ally.joined, ally.health, monster.health, game.health), (True, 3, 0, 5))
        self.assertTrue(game.cleared)
        assert ally.marker is not None
        self.assertTrue(ally.marker.visible)
        body.teleport(Vec2(180, 100))
        self.tick(game, body, .5, keys=(Key.K,))
        self.assertFalse(ally.escorted)
        self.tick(game, body, .5)
        self.assertTrue(ally.escorted)
        self.assertFalse(ally.marker.visible)
        self.assertEqual([s for n, s, _ in events if n == "escort.completed"], ["traveler"])
        restored, player, restored_events = self.room(course, saved=game.snapshot())
        self.tick(restored, player, .5)
        self.assertTrue(restored.enemies[0].escorted)
        self.assertEqual(restored.enemies[0].position, ally.position)
        self.assertFalse(any(n == "escort.completed" for n, _, _ in restored_events))

    def test_follow_stops_at_gap_respects_walls_and_scales_only_hostiles(self) -> None:
        base = {"difficulty": {"enemyHealth": 2, "enemyDamage": .5, "enemySpeed": 2},
                "enemies": [{"id": "ally", "behavior": "follow", "x": 145, "y": 100, "followDistance": 15},
                            {"id": "enemy", "x": 450, "y": 100}]}
        original = deepcopy(base)
        game, body, _ = self.room(base)
        self.assertEqual(base, original)
        ally, enemy = game.enemies
        self.assertEqual((enemy.spec.health, enemy.spec.damage, enemy.spec.speed), (6, .5, 80))
        self.assertEqual((ally.spec.health, ally.spec.damage, ally.spec.speed), (3, 0, 40))
        wall = game.scene.add(engine.Transform2D(position=Vec2(125, 100)))
        game.scene.add_collider(wall, engine.Box2D(4, 40), layer=2, mask=1)
        self.tick(game, body, 1)
        self.assertGreaterEqual(ally.position.x, 136.9)
        game.scene.remove(wall)
        self.tick(game, body, 1)
        self.assertEqual(ally.position, Vec2(115, 100))
        for tuning in [{"enemyHealth": 0}, {"enemyDamage": -1}, {"enemySpeed": True}, {"enemyHealth": float("nan")}]:
            with self.subTest(tuning=tuning), self.assertRaises(ValueError):
                RoomCombatSpec.read({"difficulty": tuning})

    def test_authored_depot_rules_receive_qualified_targets_and_custom_suspicion_threshold(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            copytree(ROOT, root)
            game_file = root / "game.json"
            config = json.loads(game_file.read_bytes())
            config.update(rules="rules.json", rulesAdapter=1)
            game_file.write_text(json.dumps(config))
            level_file = root / "levels" / "dispatch.json"
            level = json.loads(level_file.read_bytes())
            level["mechanics"] = {"enemies": [
                {"id": "scout", "behavior": "guard", "x": 76, "y": 136, "speed": 0,
                 "perception": {"noticeSeconds": .8, "helpRange": 50}},
                {"id": "traveler", "behavior": "escort", "x": 68, "y": 136,
                 "destination": {"x": 64, "y": 136}}]}
            level_file.write_text(json.dumps(level))
            sheet = empty_rules()
            sheet["variables"] = [{"id": "observed", "type": "bool", "default": False}]
            sheet["rules"] = [
                {"id": "noticed", "name": "Notice", "when": {"event": "suspicion.crossed",
                 "filters": {"threshold": 25, "direction": "up"}}, "then": [{"type": "flag.set", "target": "observed"}]}]
            (root / "rules.json").write_text(json.dumps(sheet))
            game = Depot(root, save_directory=Path(tmp) / "saves")
            events: list[dict[str, Any]] = []
            game.rules.runtime.on_trace = events.append
            engine.run_headless(scene=game.manager, controls=game.controls, ticks=56)
            self.assertTrue(game.rules.runtime.state["variables"]["observed"])
            events_by_id = {record["event"]: record for record in events}
            for name in ("ai.target_acquired", "ai.help_called", "escort.completed"):
                row = events_by_id[name]
                actor = "traveler" if name == "escort.completed" else "scout"
                self.assertEqual(row["source"], f"dispatch/{actor}")
                self.assertEqual(row["data"]["actor"], row["source"])
                self.assertEqual(row["data"]["target"], "dispatch/" + game.rules.actor_id)

    def test_bellhop_escort_steps_onto_a_curb_but_respects_tall_walls_and_headroom(self) -> None:
        for height, ceiling, succeeds in ((8, False, True), (24, False, False), (8, True, False)):
            with self.subTest(height=height, ceiling=ceiling), TemporaryDirectory() as tmp:
                root = Path(tmp) / "project"
                copytree(BELLHOP_ROOT, root)
                path = root / "levels" / "rooftops.json"
                level = json.loads(path.read_bytes())
                level["objects"].append({"id": "curb", "kind": "solid", "x": 110, "y": 224 - height,
                                         "width": 24, "height": height})
                if ceiling:
                    level["objects"].append({"id": "overhang", "kind": "solid", "x": 88, "y": 194,
                                             "width": 50, "height": 6})
                level["mechanics"] = {"enemies": [{"id": "traveler", "behavior": "escort", "x": 78, "y": 214,
                    "speed": 80, "followDistance": 12, "destination": {"x": 164, "y": 214}, "arrivalRadius": 8}]}
                path.write_text(json.dumps(level))
                run = Bellhop(root=root, save_directory=Path(tmp) / "saves", resume=False)
                engine.run_headless(scene=run.manager, controls=run.controls, ticks=4)
                run.game.controller.teleport(Vec2(164, 208))
                engine.run_headless(scene=run.manager, controls=run.controls, ticks=90)
                combat = run.rules.combat
                assert combat is not None
                actor = combat.enemies[0]
                self.assertEqual(actor.escorted, succeeds)
                self.assertTrue(combat.world.can_place(actor.body, actor.position))
                if not succeeds:
                    self.assertAlmostEqual(actor.position.x, 100.)
