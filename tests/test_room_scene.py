import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from engine.example import room
from engine.example.room_scene import RoomFileError, load_room
from engine.geometry import Color, Position


class RoomSceneTests(TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "edited room.json"
        copytree(room.DEFAULT_SCENE.parent / "assets", self.path.parent / "assets")

    def test_default_layout(self) -> None:
        layout = load_room(room.DEFAULT_SCENE).build()
        door = layout.doors["side_door"]
        blocks = [obj for obj in layout.objects if obj.transform is None]
        self.assertIn(door.object, layout.objects)
        self.assertEqual(len(blocks), 87)
        self.assertEqual(len(layout.walls), 38)
        self.assertEqual(len({id(obj.mesh) for obj in blocks}), 1)
        self.assertEqual({wall.center for wall in layout.walls},
                         {obj.position for obj in blocks if obj.position.y == 0})

    def test_file_edit_moves_mesh_and_collision(self) -> None:
        data = json.loads(room.DEFAULT_SCENE.read_text())
        data["groups"]["north_wall"]["position"]["z"] = 6
        data["groups"]["north_wall"]["colors"] = ["gold"]
        data["player_start"] = {"x": 1}
        self.path.write_text(json.dumps(data))
        scene = load_room(self.path)
        layout = scene.build()
        gold = Color(**data["palette"]["gold"])
        self.assertEqual({obj.position for obj in layout.objects if obj.tint == gold},
                         {Position(x=x, z=6) for x in range(-4, 5)})
        world = layout.collision_world()
        self.assertFalse(world.would_collide(room.PLAYER_BOUNDS, at=Position(z=4)))
        self.assertTrue(world.would_collide(room.PLAYER_BOUNDS, at=Position(z=6)))
        player = room.Player(position=scene.player_start)
        for _ in range(192):
            player.walk(world, room.STEP_SECONDS, sideways=0, forward=1)
        self.assertEqual(player.position, Position(x=1, z=5.25))
        player.reset()
        self.assertEqual(player.position, Position(x=1))
        scene.groups["north_wall"].position = Position(z=5)
        self.assertIn(Position(z=5), {wall.center for wall in scene.build().walls})

    def test_imported_handle_and_collider_share_hinge(self) -> None:
        door = load_room(room.DEFAULT_SCENE).build().doors["side_door"]
        self.assertEqual(door.object.position, Position())  # Model origin is the hinge.
        self.assertEqual(door.collider.center, Position(x=0.5))
        vertices = door.object.mesh.vertices
        self.assertEqual((min(v.x for v in vertices), max(v.x for v in vertices)), (0, 1))
        # Both levers protrude past the flat panel, toward its latch edge.
        for side in (-1, 1):
            lever = [v for v in vertices if side * v.z > 0.14]
            self.assertTrue(lever)
            self.assertTrue(all(0.65 < v.x < 0.9 for v in lever))
        tip = Position(x=lever[0].x, y=lever[0].y, z=lever[0].z)
        hinge = door.transform.position
        closed = door.transform.to_world(tip)
        self.assertAlmostEqual(closed.z, hinge.z - tip.x)
        door.open()
        opened = door.transform.to_world(tip)
        self.assertAlmostEqual(opened.x, hinge.x + tip.x)
        self.assertAlmostEqual(opened.z, hinge.z + tip.z)
        self.assertIs(door.object.transform, door.collider.transform)

    def test_project_assets_share_geometry_and_procedural_doors_still_build(self) -> None:
        data = json.loads(room.DEFAULT_SCENE.read_text())
        data["doors"]["second"] = dict(data["doors"]["side_door"], hinge={"x": -2})
        del data["doors"]["side_door"]["model"]
        data["doors"]["third"] = dict(data["doors"]["second"], hinge={"x": 3})
        self.path.write_text(json.dumps(data))
        assets = self.path.parent / "models-for-this-project"
        (self.path.parent / "assets").rename(assets)
        doors = load_room(self.path, asset_dir=assets.name).build().doors
        self.assertEqual(len(doors["side_door"].object.mesh.vertices), 24)
        self.assertIs(doors["second"].object.mesh, doors["third"].object.mesh)
        self.assertIsNot(doors["second"].transform, doors["third"].transform)
        front, back = doors["second"].signs
        self.assertIs(front.texture, back.texture)
        self.assertIs(front.texture, doors["third"].signs[0].texture)
        self.assertIs(front.mesh, back.mesh)
        self.assertIs(front.transform, doors["second"].transform)
        self.assertLess(front.position.z, 0)
        self.assertGreater(back.position.z, 0)
        self.assertEqual(back.rotation_y_degrees, 180)

    def test_missing_or_malformed_sign_reports_field_before_opening_window(self) -> None:
        data = json.loads(room.DEFAULT_SCENE.read_text())
        for name in ("textures/missing.png", "textures/broken.png", "../outside.png"):
            with self.subTest(name=name):
                data["doors"]["side_door"]["sign"] = name
                self.path.write_text(json.dumps(data))
                (self.path.parent / "assets/textures/broken.png").write_bytes(b"not a PNG")
                with patch.object(room, "show_scene") as show, self.assertRaises(RoomFileError) as failure:
                    room.main(self.path)
                self.assertIn("doors.side_door.sign", str(failure.exception))
                self.assertIn(Path(name).name, str(failure.exception))
                show.assert_not_called()
        del data["doors"]["side_door"]["sign"]
        self.path.write_text(json.dumps(data))
        self.assertEqual(load_room(self.path).build().doors["side_door"].signs, ())

    def test_bad_model_reports_room_field_and_path_before_window_opens(self) -> None:
        data = json.loads(room.DEFAULT_SCENE.read_text())
        for name in ("models/missing.glb", "models/broken.glb", "../outside.glb"):
            with self.subTest(name=name):
                data["doors"]["side_door"]["model"] = name
                self.path.write_text(json.dumps(data))
                (self.path.parent / "assets/models/broken.glb").write_bytes(b"broken model")
                with patch.object(room, "show_scene") as show, self.assertRaises(RoomFileError) as failure:
                    room.main(self.path)
                self.assertIn("doors.side_door.model", str(failure.exception))
                self.assertIn(str(self.path), str(failure.exception))
                self.assertIn(Path(name).name, str(failure.exception))
                show.assert_not_called()

    def test_invalid_fields(self) -> None:
        for key, value, field in (
            ("rows", False, "rows"), ("position", {"z": "six"}, "position.z"),
            ("colors", ["missing"], "colors[0]"), ("columns", 0, "columns"),
            ("solid", "false", "solid"), ("colums", 3, "colums"),
        ):
            with self.subTest(key=key):
                data = json.loads(room.DEFAULT_SCENE.read_text())
                data["groups"]["north_wall"][key] = value
                self.path.write_text(json.dumps(data))
                with self.assertRaises(RoomFileError) as failure:
                    load_room(self.path)
                self.assertIn(str(self.path), str(failure.exception))
                self.assertIn(f"groups.north_wall.{field}", str(failure.exception))

    def test_missing_file_and_syntax_errors(self) -> None:
        with self.assertRaises(RoomFileError) as missing:
            load_room(self.path)
        self.assertIn(str(self.path), str(missing.exception))
        self.path.write_text("{\n invalid")
        with self.assertRaises(RoomFileError) as malformed:
            load_room(self.path)
        self.assertIn(str(self.path), str(malformed.exception))
        self.assertIn("line 2 column", str(malformed.exception))

    def test_optional_doors_and_invalid_authored_fields(self) -> None:
        data = json.loads(room.DEFAULT_SCENE.read_text())
        del data["doors"]
        self.path.write_text(json.dumps(data))
        self.assertEqual(load_room(self.path).build().doors, {})
        for settings, field in (({"hinge": {}, "color": "missing"}, "color"),
                                ({"hinge": {}, "swing_degrees": 0}, "swing_degrees"),
                                ({"hinge": {}, "size": {"width": -1}}, "size.width"),
                                ({"hinge": {"x": False}}, "hinge.x")):
            with self.subTest(field=field):
                data["doors"] = {"side_door": settings}
                self.path.write_text(json.dumps(data))
                with self.assertRaises(RoomFileError) as failure:
                    load_room(self.path)
                self.assertIn(f"doors.side_door.{field}", str(failure.exception))

    def test_walk_through_named_door_from_both_sides(self) -> None:
        scene = load_room(room.DEFAULT_SCENE)
        layout = scene.build()
        world = layout.collision_world()
        door = layout.doors["side_door"]
        player = room.Player(position=scene.player_start)

        def strafe(direction: float, steps: int = 128) -> None:
            for _ in range(steps):
                player.walk(world, room.STEP_SECONDS, sideways=direction, forward=0)

        room.interact_with_nearest_door(layout.doors.values(), player.position)
        self.assertFalse(door.is_open)  # Out of reach at spawn.
        strafe(1)
        self.assertEqual(player.position, Position(x=1.6875))
        room.interact_with_nearest_door(layout.doors.values(), player.position)
        self.assertTrue(door.is_open)
        self.assertFalse(scene.build().doors["side_door"].is_open)
        self.assertTrue(world.would_collide(room.PLAYER_BOUNDS, at=Position(x=2.75, z=0.5)))
        strafe(1, steps=10)
        self.assertEqual(player.position, Position(x=2))
        self.assertFalse(door.try_toggle(room.PLAYER_BOUNDS, at=player.position))
        self.assertTrue(door.is_open)
        strafe(1)
        self.assertEqual(player.position, Position(x=3.25))
        room.interact_with_nearest_door(layout.doors.values(), player.position)
        self.assertFalse(door.is_open)
        strafe(-1)
        self.assertEqual(player.position, Position(x=2.3125))
        door.open()
        strafe(-1, steps=74)
        self.assertEqual(player.position, scene.player_start)

    def test_blocked_spawn(self) -> None:
        data = json.loads(room.DEFAULT_SCENE.read_text())
        data["player_start"] = {"z": 4}
        self.path.write_text(json.dumps(data))
        with patch.object(room, "show_scene") as show, self.assertRaises(RoomFileError) as failure:
            room.main(self.path)
        self.assertIn(str(self.path), str(failure.exception))
        self.assertIn("player_start", str(failure.exception))
        show.assert_not_called()
