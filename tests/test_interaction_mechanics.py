"""Verify authored crates stay solid while the player pushes and pulls them."""

import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.character2d import PlatformerController2D, TopDownController2D
from engine.collision2d import Box2D
from engine.example.depot.main import ROOT, Depot
from engine.example.rule_examples import install_demo
from engine.input import GamepadButton, Key
from engine.interaction_mechanics import PushableSpec, RoomProps
from engine.rules import instantiate_template
from engine.scene import Scene
from engine.world2d import Sprite, Transform2D, Vec2


class PushablePropsTests(TestCase):
    def test_score_and_countdown_presets_render_live_hud(self) -> None:
        with TemporaryDirectory() as directory:
            work = Path(directory)
            root = copytree(ROOT, work / "depot")
            install_demo(root)
            room = json.loads((root / "levels/dispatch.json").read_bytes())
            pickup = next(obj["id"] for obj in room["objects"] if obj["kind"] == "pickup")
            rules_file = root / "rules.json"
            rules = json.loads(rules_file.read_bytes())
            for fragment in (
                instantiate_template("pickup-score", {"pickups": ["dispatch/" + pickup]}, "points"),
                instantiate_template("countdown", {"room": "dispatch", "ticks": 64}, "clock"),
            ):
                for field in ("rules", "groups", "variables"):
                    rules[field].extend(fragment[field])
            rules_file.write_text(json.dumps(rules), encoding="utf-8")
            depot = Depot(root, save_directory=work / "saves")
            depot.rules.emit("pickup.collected", pickup)
            depot.update(1 / 64)
            def labels() -> set[str]:
                return {label.text for entity in depot.scene.entities
                        if isinstance(label := depot.scene.get(entity), engine.Label) and label.layout.visible}
            self.assertIn("Score 10", labels())
            self.assertIn("Time 1s", labels())
            for _ in range(64):
                depot.update(1 / 64)
            self.assertIn("Time 0s", labels())

    def test_authored_crate_runs_in_depot_and_survives_checkpoint_restore(self) -> None:
        with TemporaryDirectory() as directory:
            work = Path(directory)
            root = copytree(ROOT, work / "depot")
            slots = work / "saves"
            install_demo(root)
            room_file = root / "levels/dispatch.json"
            room = json.loads(room_file.read_bytes())
            room["mechanics"] = {"props": [{"id": "pushable", "x": 61, "y": 128, "width": 16, "height": 16}]}
            room_file.write_text(json.dumps(room), encoding="utf-8")
            rules_file = root / "rules.json"
            rules = json.loads(rules_file.read_bytes())
            fragment = instantiate_template("push-pull-feedback", {"prop": "dispatch/pushable"}, "crate")
            rules["rules"].extend(fragment["rules"])
            rules["groups"].extend(fragment["groups"])
            rules_file.write_text(json.dumps(rules), encoding="utf-8")

            depot = Depot(root, save_directory=slots)
            assert depot.rules.props is not None
            for i in range(36):
                # Both controls exercise the production input context and controller.
                keys = (Key.G, Key.RIGHT) if i < 20 else (GamepadButton.RIGHT_SHOULDER, GamepadButton.DPAD_LEFT)
                engine.InputFrame(held=frozenset(keys)).apply(depot.controls)
                depot.update(1 / 64)
                depot.controls._finish_frame()
            moves = {(event["event"], event["source"]) for event in depot.rules.runtime.trace}
            self.assertIn(("object.pushed", "dispatch/pushable"), moves)
            self.assertIn(("object.pulled", "dispatch/pushable"), moves)
            self.assertEqual(depot.rules.notice, "Crate pulled.")

            saved = depot.rules.props.snapshot()
            depot.rules.checkpoint(depot.controller.position)
            restored = Depot(root, save_directory=slots)
            assert restored.rules.props is not None
            self.assertEqual(restored.rules.props.snapshot(), saved)
            engine.InputFrame(held=frozenset({Key.R})).apply(restored.controls)
            restored.update(1 / 64)
            self.assertEqual(restored.rules.props.snapshot(), {"pushable": [69, 136]})

    def test_top_down_push_pull_resolve_together_against_walls(self) -> None:
        scene = Scene()
        actor = scene.add(Transform2D(position=Vec2(16, 40)), name="player")
        collider = scene.add_collider(actor, Box2D(12, 12), layer=1, mask=2)
        wall = scene.add(Transform2D(position=Vec2(52, 40)))
        scene.add_collider(wall, Box2D(4, 32), layer=2, mask=1)
        assert scene.collision2d is not None
        player = TopDownController2D(scene.collision2d, collider)
        size = Vec2(80, 80)
        specs = PushableSpec.read({"props": [
            {"id": "crate", "x": 22, "y": 32, "width": 16, "height": 16, "speed": 12},
        ]}, size, {"player"})
        events: list[tuple[str, str]] = []
        props = RoomProps(specs, scene, player, size, 1, lambda event, crate: events.append((event, crate)))
        crate = scene.get(scene.entity("crate"))
        assert isinstance(crate, Sprite)
        self.assertTrue(crate.visible)

        def move(x: float, *, grip: bool) -> None:
            props.begin(grip)
            player.move(Vec2(x, 0), .25)
            props.finish(.25)

        move(80., grip=False)
        self.assertEqual(player.position, Vec2(16, 40))
        self.assertEqual(props.snapshot(), {"crate": [30, 40]})
        self.assertEqual(events, [])

        for _ in range(8):
            move(80., grip=True)
        self.assertEqual(props.snapshot(), {"crate": [42, 40]})
        self.assertEqual(player.position, Vec2(28, 40))
        self.assertEqual(events, [("object.pushed", "crate")])

        for _ in range(2):
            move(-80., grip=True)
        self.assertEqual(props.snapshot(), {"crate": [36, 40]})
        self.assertEqual(player.position, Vec2(22, 40))
        self.assertEqual(events, [("object.pushed", "crate"), ("object.pulled", "crate")])
        move(-80., grip=False)
        self.assertEqual(props.snapshot(), {"crate": [36, 40]})
        props.close()
        self.assertIsNone(player.motion_filter)

    def test_side_view_gravity_and_saved_positions_use_room_geometry(self) -> None:
        room_size = Vec2(100, 100)
        specs = PushableSpec.read({"props": [
            {"id": "crate", "x": 24, "y": 30, "width": 16, "height": 16},
        ]}, room_size, {"player"})
        self.assertEqual(specs[0].speed, 70)
        with self.assertRaisesRegex(ValueError, "unique"):
            PushableSpec.read({"props": [{"id": "player", "x": 0, "y": 0}]}, room_size, {"player"})

        scene = Scene()
        actor = scene.add(Transform2D(position=Vec2(18, 64)))
        collider = scene.add_collider(actor, Box2D(12, 12), layer=1, mask=2)
        floor = scene.add(Transform2D(position=Vec2(50, 75)))
        scene.add_collider(floor, Box2D(100, 10), layer=2, mask=1)
        assert scene.collision2d is not None
        player = PlatformerController2D(scene.collision2d, collider)
        props = RoomProps(specs, scene, player, room_size, 1, lambda *_: None, saved={"crate": [34, 42]})
        self.assertEqual(props.snapshot(), {"crate": [34, 42]})
        for _ in range(32):
            props.begin(False)
            player.step(1 / 64)
            props.finish(1 / 64)
        self.assertEqual(props.snapshot(), {"crate": [34, 62]})
        props.begin(True)
        player.move(Vec2(80, 0), .125)
        props.finish(.125)
        self.assertEqual(props.snapshot(), {"crate": [42.75, 62]})
        props.begin(True)
        player.move(Vec2(-80, 0), .125)
        props.finish(.125)
        self.assertEqual(props.snapshot(), {"crate": [34, 62]})
