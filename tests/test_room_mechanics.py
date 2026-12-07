import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.assets import TextureData
from engine.example.depot.main import Depot, ROOT
from engine.input import Controls, Key
from engine.room_mechanics import RoomCombat, RoomCombatSpec
from engine.rules import empty_rules
from engine.starters import validate_project


class RoomCombatTests(TestCase):
    def test_authored_hud_tracks_health_and_scoped_variables_across_rooms(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            copytree(ROOT, root)
            config_path = root / "game.json"
            config = json.loads(config_path.read_bytes())
            config["rules"] = "rules.json"
            config_path.write_text(json.dumps(config))
            sheet = empty_rules()
            sheet["variables"] = [dict(id="wood", name="Wood", type="int", scope="room", default=7)]
            sheet["rules"] = [
                dict(id="show", name="Show wood", when=dict(event="game.ready"),
                     then=[dict(type="hud.variable", target="wood", value="Original")]),
                dict(id="gather", name="Gather wood", when=dict(event="pickup.collected"),
                     then=[dict(type="variable.add", target="wood", value=1)]),
            ]
            (root / "rules.json").write_text(json.dumps(sheet))
            level_path = root / "levels/dispatch.json"
            doc = json.loads(level_path.read_bytes())
            doc["mechanics"] = {"combat": {"health": 6, "meleeDamage": 1}}
            doc["world2d"]["rendering"] = {"hud_labels": [
                dict(binding="health", text="Life", color="#ffeedd"),
                dict(binding="variable", variable="wood", text="Logs", anchor="BOTTOM_LEFT",
                     position={"x": 20, "y": 18}, height=12),
                dict(binding="text", text="Depot"),
            ]}
            level_path.write_text(json.dumps(doc))
            validate_project(root)
            game = Depot(root, save_directory=Path(tmp) / "saves")
            assert game.scene.rendering2d and game.rules.combat
            health, counter, title = (row.label for row in game.scene.rendering2d.hud_labels)
            self.assertEqual([health.text, counter.text, title.text], ["Life 6/6", "Logs 7", "Depot"])
            self.assertEqual(counter.layout.anchor, engine.Anchor.BOTTOM_LEFT)
            game.controller.teleport(game.pickup_objects[0].position)
            game.rules.combat._hurt(2, "test")
            engine.run_headless(scene=game.manager, controls=game.controls, ticks=3)
            self.assertEqual((health.text, counter.text), ("Life 4/6", "Logs 8"))
            self.assertNotIn("HP ", game.rules.combat.hud.text)
            self.assertIn("strike", game.rules.combat.hud.text)
            self.assertFalse(game.rules._hud_labels)

            game.manager.switch_to(game._open("sorting"))
            engine.run_headless(scene=game.manager, controls=game.controls, ticks=2)
            self.assertEqual([label.text for label in game.rules._hud_labels], ["Original 7"])
            game.manager.switch_to(game._open("dispatch"))
            engine.run_headless(scene=game.manager, controls=game.controls, ticks=2)
            assert game.scene.rendering2d
            self.assertEqual(game.scene.rendering2d.hud_labels[1].label.text, "Logs 8")
            self.assertFalse(game.rules._hud_labels)

    def room(self, mechanics: dict):
        spec = RoomCombatSpec.read(mechanics)
        assert spec
        scene = engine.Scene(collision2d=engine.CollisionWorld2D())
        player = engine.Sprite(TextureData(width=1, height=1, rgba=b"\xff"*4))
        collider = scene.add_collider(scene.add(player, name="player"), engine.Box2D(10, 10), layer=1, mask=2)
        assert scene.collision2d is not None
        body = engine.TopDownController2D(scene.collision2d, collider)
        body.teleport(engine.Vec2(100, 100))
        events: list[tuple[str, str, dict]] = []
        combat = RoomCombat(spec, scene, player, "player", engine.Vec2(600, 300), top_down=True,
                            emit=lambda name, source="", **fields: events.append((name, source, fields)))
        return combat, body, events

    def test_patrol_chase_flee_and_guard(self) -> None:
        for behavior, direction in (("patrol", 1), ("chase", -1), ("flee", 1), ("guard", -1)):
            with self.subTest(behavior=behavior):
                game, body, _ = self.room({"enemies": [{"id": "sentry", "behavior": behavior, "x": 145, "y": 100}]})
                enemy = game.enemies[0]
                game.step(.25, Controls(), body, engine.Vec2(5, 5), facing="right", spawn=body.position)
                self.assertEqual(enemy.position.x, 145 + direction*10)
                self.assertEqual(enemy.art.transform.position, enemy.position)
                if behavior == "guard":
                    body.teleport(engine.Vec2(400, 100))
                    game.step(.5, Controls(), body, engine.Vec2(5, 5), facing="right", spawn=body.position)
                    self.assertEqual(enemy.position.x, 145)

    def test_projectile_sweeps_first_target_and_respects_terrain_and_paths(self) -> None:
        game, body, events = self.room({"combat": {"projectileDamage": 2, "knockback": 8, "cooldown": .5},
            "enemies": [{"id": "far", "path": "far", "x": 115, "y": 100, "speed": 0},
                        {"id": "first", "x": 130, "y": 100, "speed": 0},
                        {"id": "last", "x": 150, "y": 100, "speed": 0}]})
        controls = Controls()
        engine.InputFrame(held=frozenset({Key.K})).apply(controls)
        def tick(seconds):
            game.step(seconds, controls, body, engine.Vec2(5,5), facing="right", spawn=body.position, path="near")
        wall = game.scene.add(engine.Transform2D(position=engine.Vec2(111, 100)))
        game.scene.add_collider(wall, engine.Box2D(2, 50), layer=2, mask=1)
        tick(.25)
        self.assertEqual([e.health for e in game.enemies], [3, 3, 3])
        self.assertIn("projectile.expired", [event for event, _, _ in events])
        game.scene.remove(wall)
        tick(.1)
        self.assertEqual(game.shot_count, 1)
        tick(.5)
        self.assertEqual([e.health for e in game.enemies], [3, 1, 3])
        self.assertEqual(game.enemies[1].position.x, 138)
        self.assertEqual(game.shots, [])
        self.assertIn(("projectile.hit", "player", {"projectile":"shot-2", "owner":"player", "target":"first"}), events)

    def test_contact_respawn_uses_checkpoint_and_restores_health_once(self) -> None:
        game, body, events = self.room({"combat": {"health": 2, "respawnDelay": .1},
                                       "enemies": [{"id": "sentry", "x": 100, "y": 100, "speed": 0, "damage": 2}]})
        spawn = engine.Vec2(40, 42)
        for _ in range(16):
            game.step(1/64, Controls(), body, engine.Vec2(5,5), facing="left", spawn=spawn)
        self.assertEqual(body.position, spawn)
        self.assertTrue(game.player.visible)
        self.assertEqual(game.health, 2)
        self.assertEqual([key for key, _, _ in events].count("player.defeated"), 1)
        self.assertEqual([key for key, _, _ in events].count("player.respawned"), 1)

    def test_authored_depot_level_melee_waves_rules_and_checkpoint(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            copytree(ROOT, root)
            gamefile = root / "game.json"
            config = json.loads(gamefile.read_bytes())
            config.update(rules="rules.json", rulesAdapter=1)
            gamefile.write_text(json.dumps(config))
            sheet = empty_rules()
            sheet.update(capabilities=["combat", "weapons", "encounters"], persistence="checkpoint")
            (root/"rules.json").write_text(json.dumps(sheet))
            file = root/"levels/dispatch.json"
            level = json.loads(file.read_bytes())
            level["mechanics"] = {"combat": {"meleeDamage":1}, "waves":{"count":2, "delay":.05},
                "enemies":[{"id":"training-bot","x":76,"y":136,"health":1,"damage":0,"speed":0}]}
            file.write_text(json.dumps(level))
            validate_project(root)
            saves = Path(tmp)/"saves"
            game = Depot(root, save_directory=saves)
            traces = []
            game.rules.runtime.on_trace = traces.append
            engine.run_headless(scene=game.manager, controls=game.controls, ticks=55,
                                inputs=lambda _: engine.InputFrame(held=frozenset({Key.J})))
            assert game.rules.combat is not None
            self.assertEqual(game.rules.combat.wave, 2)
            self.assertTrue(game.rules.combat.cleared)
            events = [item["event"] for item in traces]
            self.assertEqual(events.count("wave.cleared"), 2)
            self.assertEqual(events.count("enemy.defeated"), 2)
            self.assertEqual(events.count("encounter.cleared"), 1)
            game.rules.checkpoint(game.controller.position)
            reopened = Depot(root, save_directory=saves)
            assert reopened.rules.combat is not None
            self.assertTrue(reopened.rules.combat.cleared)
            self.assertEqual(reopened.rules.combat.snapshot(), game.rules.combat.snapshot())
            level["mechanics"]["enemies"][0]["entity"] = "nonexistent"
            file.write_text(json.dumps(level))
            with self.assertRaisesRegex(ValueError, "missing enemy sprite"):
                validate_project(root)

    def test_run_outcomes_show_the_message_stop_movement_and_restart_the_actual_room(self) -> None:
        for action, result, restart in (("run.win", "won", Key.R), ("run.lose", "lost", Key.E)):
            with self.subTest(action=action), TemporaryDirectory() as tmp:
                root = Path(tmp)/"project"
                copytree(ROOT, root)
                gamefile = root/"game.json"
                config = json.loads(gamefile.read_bytes())
                config.update(rules="rules.json", rulesAdapter=1)
                gamefile.write_text(json.dumps(config))
                message = "Delivery completed" if result == "won" else "Delivery failed"
                sheet = empty_rules()
                sheet["rules"] = [
                    {"id":"end-run", "name":"End on a delivery", "when":{"event":"pickup.collected"},
                     "then":[{"type":action, "value":message}]},
                    {"id":"reset-run", "name":"Use to restart", "when":{"event":"input.pressed","filters":{"action":"interact"}},
                     "then":[{"type":"run.restart"}]}]
                (root/"rules.json").write_text(json.dumps(sheet))
                game = Depot(root)
                def tick(count, *keys):
                    engine.run_headless(scene=game.manager, controls=game.controls, ticks=count,
                                        inputs=lambda _: engine.InputFrame(held=frozenset(keys)))
                game.controller.teleport(game.pickup_objects[0].position)
                tick(2)
                before = game.controller.position
                tick(8, Key.D)
                self.assertEqual(game.controller.position, before)
                self.assertEqual(game.rules.runtime.state["runResult"], {"outcome":result, "message":message})
                labels = [v.text for v in game.scene.objects if isinstance(v, engine.Label)]
                self.assertEqual(labels.count(message), 1)
                self.assertEqual(labels.count("R / Start / Options to restart"), 1)
                self.assertEqual([v["event"] for v in game.rules.runtime.trace].count("run."+result), 1)
                tick(1, restart)
                self.assertEqual(game.controller.position, game.room.spawn)
                self.assertEqual(game.rules.runtime.state["runResult"], {})
                self.assertFalse(game.rules.runtime.state["restartRequested"])
                self.assertNotIn(message, [v.text for v in game.scene.objects if isinstance(v, engine.Label)])

    def test_pickup_unlocks_sprint_and_dodge_on_the_player_and_disable_cancels_a_dash(self) -> None:
        for sprint, dodge in ((1., 0.), (1.8, 270.)):
            with self.subTest(sprint=sprint, dodge=dodge), TemporaryDirectory() as tmp:
                root, saves = Path(tmp)/"project", Path(tmp)/"saves"
                copytree(ROOT, root)
                gamefile = root/"game.json"
                config = json.loads(gamefile.read_bytes())
                config.update(rules="rules.json", rulesAdapter=1)
                config["settings"].update(sprintMultiplier=sprint, dodgeSpeed=dodge)
                gamefile.write_text(json.dumps(config))
                sheet = empty_rules()
                abilities = ("sprint", "dodge")
                sheet.update(initial={"abilities": dict.fromkeys(abilities, False)}, persistence="checkpoint")
                sheet["rules"] = [
                    {"id":"unlock", "name":"Pickup unlock", "when":{"event":"pickup.collected"},
                     "then":[{"type":"ability.enable", "target":key} for key in abilities]},
                    {"id":"lock", "name":"Disable on use", "when":{"event":"input.pressed","filters":{"action":"interact"}},
                     "then":[{"type":"ability.disable", "target":key} for key in abilities]}]
                (root/"rules.json").write_text(json.dumps(sheet))
                game = Depot(root, save_directory=saves)
                def tick(count, *keys):
                    engine.run_headless(scene=game.manager, controls=game.controls, ticks=count,
                                        inputs=lambda _: engine.InputFrame(held=frozenset(keys)))
                speed = game.controller.settings.speed
                self.assertEqual(game.controller.mobility.sprint_multiplier, 1)
                self.assertEqual(game.controller.mobility.dodge_speed, 0)
                tick(20, Key.D, Key.LEFT_SHIFT)
                self.assertAlmostEqual(game.controller.velocity.x, speed)
                game.controller.teleport(game.pickup_objects[0].position)
                tick(1)
                self.assertEqual(game.rules.runtime.state["abilities"], dict.fromkeys(abilities, True))
                game.controller.teleport(game.room.spawn)
                game.rules.checkpoint(game.controller.position)
                restored = Depot(root, save_directory=saves)
                self.assertEqual(restored.controller.mobility, game.controller.mobility)
                tick(28, Key.D, Key.LEFT_SHIFT)
                self.assertAlmostEqual(game.controller.velocity.x, speed * (sprint if sprint > 1 else 1.55))
                tick(1, Key.D, Key.LEFT_CTRL)
                self.assertEqual(game.controller.dodge_direction, engine.Vec2(1,0))
                self.assertAlmostEqual(game.controller.velocity.x, dodge or 380.)
                tick(1, Key.D, Key.E)
                self.assertIsNone(game.controller.dodge_direction)
                self.assertEqual(game.rules.runtime.state["abilities"], dict.fromkeys(abilities, False))
                self.assertEqual(game.controller.mobility.dodge_speed, 0)
