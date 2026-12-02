"""Exercise room routes and traversal with the real character collision motor."""

import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from engine.assets import TextureData
from engine.character2d import PlatformerController2D, TopDownController2D
from engine.collision2d import Box2D
from engine.example.bellhop.main import ROOT, Bellhop
from engine.input import Controls, InputFrame, Key, Viewport
from engine.mechanic_bindings import MechanicBindings
from engine.route_mechanics import ROUTE_CONTROL, RoomRoutes, RouteMechanicsSpec
from engine.rule_play import StarterRulePlay
from engine.scene import Scene
from engine.vector import parse_svg
from engine.world2d import Sprite, Transform2D, Vec2


def _row(kind: str, name: str, x: int, y: int, width: int, height: int, **settings: object) -> dict[str, object]:
    return dict(kind=kind, id=name, x=x, y=y, width=width, height=height, **settings)


class RoomRoutesTests(TestCase):
    def test_grapple_draws_only_the_attached_rope_and_connects_its_endpoints(self) -> None:
        scene = Scene()
        actor = scene.add(Transform2D())
        collider = scene.add_collider(actor, Box2D(12, 12), layer=1, mask=2)
        assert scene.collision2d is not None
        player = PlatformerController2D(scene.collision2d, collider)
        spec = RouteMechanicsSpec.read({"stages": [
            _row("grapple", "raster", 50, 30, 20, 20, reach=100),
            _row("grapple", "vector", 160, 30, 20, 20, reach=100),
            _row("grapple", "builtin", 270, 30, 20, 20, reach=100),
        ]}, Vec2(420, 240))
        assert spec is not None
        raster = TextureData(width=960, height=30, rgba=bytes((230, 90, 40, 255)) * (960 * 30))
        vector = parse_svg('<svg width="8" height="192"><rect width="8" height="192" fill="green"/></svg>')
        room = RoomRoutes(spec, scene, player, 1, lambda *args, **data: None,
                          graphics={"raster/rope": raster, "vector/rope": vector})
        ropes = [art for entity in scene.entities
                 if isinstance(art := scene.get(entity), Sprite) and art.layer == 2]
        controls = Controls()

        def step(*keys: Key) -> None:
            dt = 1 / 64
            InputFrame(held=frozenset(keys)).apply(controls)
            room.begin(dt, controls)
            player.step(dt)
            room.finish(dt, controls)
            controls._finish_frame()

        self.assertEqual(len(ropes), 3)
        self.assertFalse(any(rope.visible for rope in ropes))
        for stage, image, thickness, vertical in zip(spec.stages, (raster, vector, None), (3., 4., 2.), (False, True, False)):
            with self.subTest(stage=stage.id):
                player.teleport(stage.center + Vec2(18, 72))
                step(ROUTE_CONTROL)
                visible = [rope for rope in ropes if rope.visible]
                self.assertEqual(len(visible), 1)
                rope = visible[0]
                if image is not None:
                    self.assertIs(rope.texture, image)
                    self.assertEqual(rope.opacity, 1.)
                else:
                    self.assertEqual(rope.opacity, .78)
                for keys in ((), (Key.RIGHT,)):
                    step(*keys)
                    assert rope.size is not None
                    self.assertEqual(rope.transform.position, stage.center)
                    self.assertEqual(rope.size.x if vertical else rope.size.y, thickness)
                    end = rope.transform.transform_point(Vec2(0., rope.size.y) if vertical else Vec2(rope.size.x, 0.))
                    self.assertAlmostEqual(end.x, player.position.x)
                    self.assertAlmostEqual(end.y, player.position.y)
                step(ROUTE_CONTROL)
                self.assertFalse(any(rope.visible for rope in ropes))
                step()

    def test_remapped_grapple_board_and_jump_control_separate_attachments(self) -> None:
        scene = Scene()
        actor = scene.add(Transform2D(position=Vec2(100, 120)))
        collider = scene.add_collider(actor, Box2D(12, 12), layer=1, mask=2)
        assert scene.collision2d is not None
        player = PlatformerController2D(scene.collision2d, collider)
        spec = RouteMechanicsSpec.read({"stages": [
            _row("vehicle", "train", 110, 110, 24, 20, waypoints="0,0,2;50,0"),
            _row("grapple", "hook", 96, 50, 16, 16),
        ]}, Vec2(420, 240))
        assert spec is not None
        events: list[tuple[str, str]] = []

        def record(name: str, source: str, **data: object) -> None:
            if name.startswith(("grapple.", "vehicle.")):
                events.append((name, source))

        room = RoomRoutes(spec, scene, player, 1, record)
        controls = Controls()
        controls.mechanic_bindings = MechanicBindings.read({
            "board": {"keys": ["Y"]},
            "grapple": {"keys": ["O"]},
            "jump": {"keys": ["B"]},
        }, "bellhop")

        def step(*keys: Key) -> None:
            dt = .025
            InputFrame(held=frozenset(keys)).apply(controls)
            room.begin(dt, controls)
            player.step(dt)
            room.finish(dt, controls)
            controls._finish_frame()

        step(ROUTE_CONTROL)
        self.assertEqual(events, [])
        step(Key.O)
        step(Key.Y)
        self.assertEqual(events, [("grapple.attached", "hook")])
        step(Key.O)
        step(Key.Y)
        step(Key.Y, Key.B)
        self.assertEqual(events, [
            ("grapple.attached", "hook"),
            ("grapple.released", "hook"),
            ("vehicle.boarded", "train"),
            ("vehicle.exited", "train"),
        ])

    def test_bellhop_ladder_renders_when_a_starter_binds_the_controller_on_its_first_tick(self) -> None:
        with TemporaryDirectory() as directory:
            root = copytree(ROOT, Path(directory) / "bellhop")
            filename = root / "levels" / "rooftops.json"
            room = json.loads(filename.read_bytes())
            room["mechanics"] = {"stages": [_row("ladder", "a-ladder", 80, 72, 18, 96)]}
            filename.write_text(json.dumps(room), encoding="utf-8")
            current_open = StarterRulePlay.open

            def open_without_controller(rules, course, scene, actor, **settings):
                settings.pop("controller", None)
                current_open(rules, course, scene, actor, **settings)

            with patch.object(StarterRulePlay, "open", open_without_controller):
                game = Bellhop(root=root, resume=False)
            self.assertIsNone(game.rules.routes)
            game.update(1 / 64)
            sprite = game.scene.get(game.scene.entity("a-ladder"))
            self.assertIsInstance(sprite, Sprite)
            assert isinstance(sprite, Sprite) and isinstance(sprite.texture, TextureData)
            self.assertTrue(sprite.visible)
            self.assertEqual(sprite.opacity, 1.)
            self.assertEqual(sprite.layer, game.game.player.layer)
            self.assertEqual(sprite.size, Vec2(18., 96.))
            texture = sprite.texture
            self.assertEqual(texture.height, 64)
            middle = (texture.rgba[(y * texture.width + 8) * 4 + 3] for y in range(texture.height))
            self.assertEqual(sum(middle), 8 * 4 * 255)

    def test_timed_branch_boarding_camera_and_elevator_support(self) -> None:
        size = Vec2(400, 300)
        scene = Scene()
        scene.viewport = Viewport(window_size=(80, 60))
        actor = scene.add(Transform2D(position=Vec2(51, 90)))
        collider = scene.add_collider(actor, Box2D(12, 12), layer=1, mask=2)
        assert scene.collision2d is not None
        player = TopDownController2D(scene.collision2d, collider)
        spec = RouteMechanicsSpec.read({"stages": [
            _row("vehicle", "train", 60, 80, 20, 20, speed=100, waypoints="0,0,.2,2/3;50,0;0,50,.2", mode="once"),
            _row("camera-rail", "rail", 0, 60, 210, 110, endX=120),
        ]}, size)
        assert spec is not None
        events: list[tuple[str, str, dict[str, object]]] = []
        room = RoomRoutes(spec, scene, player, 1, lambda name, source, **data: events.append((name, source, data)),
                          top_down=True)
        controls = Controls()

        def step(*keys: Key) -> None:
            InputFrame(held=frozenset(keys)).apply(controls)
            room.begin(.1, controls)
            player.step(.1, Vec2(-1., 0.))
            room.finish(.1, controls)
            controls._finish_frame()

        step(ROUTE_CONTROL, Key.LEFT)
        self.assertEqual(player.position, Vec2(51, 90))
        self.assertEqual(room.snapshot()["train"]["wait"], .1)
        step(Key.LEFT)
        self.assertEqual(room.snapshot()["train"]["y"], 90)
        step(Key.LEFT)
        self.assertEqual(player.position, Vec2(51, 100))
        self.assertIn(("route.branched", "train", {"waypoint": 1, "destination": 3}), events)
        self.assertIn(("vehicle.boarded", "train", {}), events)
        step()
        scene.camera2d.position = Vec2()
        room.camera()
        self.assertEqual(scene.camera2d.position, Vec2(65, 85))
        step(ROUTE_CONTROL)
        self.assertIn(("vehicle.exited", "train", {}), events)

        scene = Scene()
        actor = scene.add(Transform2D(position=Vec2(70, 104)))
        collider = scene.add_collider(actor, Box2D(12, 12), layer=1, mask=2)
        assert scene.collision2d is not None
        side = PlatformerController2D(scene.collision2d, collider)
        spec = RouteMechanicsSpec.read({"stages": [
            _row("elevator", "lift", 50, 110, 40, 8, speed=90, waypoints="0,0,.2;0,-50,.2", mode="once"),
        ]}, size)
        assert spec is not None
        room = RoomRoutes(spec, scene, side, 1, lambda *args, **data: None)
        idle = Controls()
        for _ in range(9):
            room.begin(.1, idle)
            side.step(.1)
            room.finish(.1, idle)
        self.assertAlmostEqual(side.position.y, 54)
        self.assertTrue(side.grounded)

    def test_ladder_mantle_wall_jump_zipline_and_grapple(self) -> None:
        size = Vec2(420, 240)
        scene = Scene()
        actor = scene.add(Transform2D(position=Vec2(28, 78)))
        collider = scene.add_collider(actor, Box2D(12, 12), layer=1, mask=2)
        wall = scene.add(Transform2D(position=Vec2(125, 90)))
        scene.add_collider(wall, Box2D(30, 64), layer=2, mask=1)
        assert scene.collision2d is not None
        player = PlatformerController2D(scene.collision2d, collider)
        spec = RouteMechanicsSpec.read({"stages": [
            _row("ladder", "ladder", 20, 10, 16, 80),
            _row("ledge", "ledge", 97, 58, 24, 28),
            _row("wall-traversal", "wall", 93, 58, 23, 68),
            _row("zipline", "zip", 165, 20, 18, 14, endX=105, endY=32),
            _row("grapple", "hook", 300, 18, 18, 18, reach=140),
        ]}, size)
        assert spec is not None
        events: list[tuple[str, str]] = []
        room = RoomRoutes(spec, scene, player, 1, lambda name, source, **data: events.append((name, source)))
        controls = Controls()

        def step(*keys: Key) -> None:
            dt = .025
            InputFrame(held=frozenset(keys)).apply(controls)
            room.begin(dt, controls)
            jump = controls.pressed(Key.SPACE, Key.UP)
            player.step(dt, horizontal=float(controls.held(Key.RIGHT)) - float(controls.held(Key.LEFT)),
                        jump_pressed=jump, jump_held=controls.held(Key.SPACE, Key.UP))
            room.finish(dt, controls)
            controls._finish_frame()

        for _ in range(10):
            step(Key.UP)
        self.assertAlmostEqual(player.position.y, 56.75)
        self.assertIn(("ladder.mounted", "ladder"), events)
        step(ROUTE_CONTROL)
        self.assertIn(("ladder.dismounted", "ladder"), events)

        player.teleport(Vec2(99, 72))
        step()
        step(ROUTE_CONTROL)
        step(Key.UP)
        for _ in range(8):
            step()
        self.assertIn(("ledge.grabbed", "ledge"), events)
        self.assertIn(("ledge.mantled", "ledge"), events)
        step()
        self.assertAlmostEqual(player.position.y, 52., places=1)

        player.launch(Vec2(0, 90), position=Vec2(104, 85))
        step(Key.RIGHT)
        self.assertLessEqual(player.velocity.y, 56)
        self.assertIn(("wall.slide_started", "wall"), events)
        step(Key.RIGHT, Key.SPACE)
        self.assertIn(("wall.jumped", "wall"), events)
        self.assertLess(player.velocity.x, 0)
        self.assertLess(player.velocity.y, 0)

        player.teleport(Vec2(174, 27))
        step(ROUTE_CONTROL)
        for _ in range(25):
            step()
        self.assertIn(("zipline.mounted", "zip"), events)
        self.assertIn(("zipline.dismounted", "zip"), events)
        self.assertGreater(player.position.x, 270)

        player.teleport(Vec2(310, 111))
        step(ROUTE_CONTROL, Key.RIGHT)
        for _ in range(14):
            step(Key.RIGHT)
        self.assertIn(("grapple.attached", "hook"), events)
        self.assertGreater(player.position.x, 335)
        step(ROUTE_CONTROL)
        self.assertIn(("grapple.released", "hook"), events)
