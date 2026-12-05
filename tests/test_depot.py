import json
from math import hypot
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.example.bellhop.main import Bellhop
from engine.example.depot.main import Depot, ROOT
from engine.input import GamepadButton, Key, Stick
from engine.starters import RoomSession, StarterProject, starter_catalog, validate_project


class TopDownTests(TestCase):
    def test_gamepad_stick_up_matches_keyboard_up(self) -> None:
        end = []
        for frame in (engine.InputFrame(left_stick=Stick(0, 1)), engine.InputFrame(held=frozenset({Key.UP}))):
            game = Depot()
            engine.run_headless(scene=game.manager, controls=game.controls, ticks=12, inputs=lambda _: frame)
            end.append(game.controller.position)
        self.assertEqual(end[0], end[1])
        self.assertLess(end[0].y, game.room.spawn.y)

    def test_all_six_parcels_are_reachable_using_normal_controls(self) -> None:
        game = Depot()
        routes = {"dispatch": [(114, 135), (283, 135), (283, 91), (283, 135), (174, 135), (174, 179),
                               (174, 135), (353, 134)],
                  "sorting": [(110, 133), (299, 133), (299, 163), (299, 131), (160, 131), (160, 100)]}
        waypoint = {"dispatch": 0, "sorting": 0}

        def steer(_tick: int) -> engine.InputFrame:
            room = game.room.id
            if waypoint[room] == len(routes[room]):
                return engine.InputFrame(held=frozenset({Key.E}) if room == "dispatch" else frozenset())
            x, y = routes[room][waypoint[room]]
            delta = engine.Vec2(x, y) - game.controller.position
            if max(abs(delta.x), abs(delta.y)) < 4:
                waypoint[room] += 1
                return engine.InputFrame()
            keys = set[Key]()
            if abs(delta.x) >= 3:
                keys.add(Key.RIGHT if delta.x > 0 else Key.LEFT)
            if abs(delta.y) >= 3:
                keys.add(Key.DOWN if delta.y > 0 else Key.UP)
            return engine.InputFrame(held=frozenset(keys))

        engine.run_headless(scene=game.manager, controls=game.controls, ticks=1250, inputs=steer)
        self.assertEqual(game.score.text, "Parcels 6/6")
        self.assertIn("All parcels found", game.prompt.text)

    def test_analog_axis_diagonal_speed_braking_and_wall_slide(self) -> None:
        world = engine.CollisionWorld2D()
        actor = world.add(engine.Entity(), engine.Transform2D(), engine.Box2D(2, 2))
        body = engine.TopDownController2D(world, actor,
            settings=engine.TopDownSettings2D(speed=10, acceleration=8, braking=4))
        self.assertEqual(body.step(.5, engine.Vec2(.5, 0)).velocity, engine.Vec2(4, 0))
        self.assertEqual(body.step(.5, engine.Vec2(.5, 0)).velocity, engine.Vec2(5, 0))
        self.assertEqual(body.step(.5).velocity, engine.Vec2(3, 0))
        body.teleport(engine.Vec2())
        diagonal = body.step(2, engine.Vec2(1, 1))
        self.assertAlmostEqual(hypot(diagonal.velocity.x, diagonal.velocity.y), 10)
        body.teleport(engine.Vec2())
        wall = world.add(engine.Entity(), engine.Transform2D(position=engine.Vec2(6, 0)), engine.Box2D(2, 100))
        result = body.step(2, engine.Vec2(1, 1))
        self.assertAlmostEqual(result.travel.x, 4)
        self.assertGreater(result.travel.y, 14)
        self.assertEqual(result.velocity.x, 0)
        self.assertTrue(any(hit.collider is wall for hit in result.contacts))
        self.assertIsNone(result.support)
        with self.assertRaises(ValueError):
            engine.TopDownSettings2D(braking=-1)

    def test_two_rooms_keep_parcels_and_require_a_new_interact_press(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            copytree(ROOT, root, dirs_exist_ok=True)
            path = root / "levels" / "sorting.json"
            data = json.loads(path.read_bytes())
            marker = next(obj for obj in data["objects"] if obj["id"] == "from-dispatch")
            marker["x"], marker["y"] = 27, 128  # Arrive inside the reciprocal door.
            path.write_text(json.dumps(data), encoding="utf-8")
            game = Depot(root)
            visits: list[tuple[str, engine.Vec2]] = []

            def inputs(tick: int) -> engine.InputFrame:
                if not visits or visits[-1][0] != game.room.id:
                    visits.append((game.room.id, game.controller.position))
                if tick < 155 or 175 <= tick < 235:
                    button: Key | GamepadButton = Key.RIGHT
                elif 160 <= tick < 175:
                    button = Key.E
                elif 235 <= tick < 320:
                    button = Key.LEFT
                elif tick == 325:
                    button = GamepadButton.WEST
                else:
                    return engine.InputFrame()
                return engine.InputFrame(held=frozenset({button}))

            engine.run_headless(scene=game.manager, controls=game.controls, ticks=335, inputs=inputs)
            self.assertEqual(visits, [("dispatch", engine.Vec2(52, 136)), ("sorting", engine.Vec2(27, 128)),
                                      ("dispatch", engine.Vec2(331, 132))])
            self.assertEqual(game.saved.collected, {0})
            self.assertEqual(game.session.progress["sorting"].collected, {0})
            self.assertFalse(game.pickups[0].visible)
            self.assertEqual(game.score.text, "Parcels 2/6")

    def test_registered_starters_and_cross_room_reference_validation(self) -> None:
        catalog = starter_catalog()
        self.assertEqual({entry["id"] for entry in catalog if not entry.get("tutorial")},
                         {"bellhop", "depot", "sideview", "platformfighter", "sideview-action", "adventure"})
        tutorials = {entry["id"]: entry for entry in catalog if entry.get("tutorial")}
        self.assertEqual({identity: entry["runtimeStarter"] for identity, entry in tutorials.items()}, {
            "hollowmere-lantern-post": "bellhop",
            "hollowmere-underbriar": "sideview",
            "hollowmere-ashwake": "sideview-action",
            "hollowmere-crooked-ferry": "sideview-action",
            "hollowmere-ledger": "adventure",
        })
        self.assertTrue(all(entry["defaultProfile"] == "hand-painted" and entry["modes"] == ["blank", "example"]
                            for entry in tutorials.values()))
        with TemporaryDirectory() as temporary:
            project = Path(temporary)
            copytree(ROOT, project, dirs_exist_ok=True)
            self.assertEqual(validate_project(project).starter, "depot")
            path = project / "levels" / "dispatch.json"
            data = json.loads(path.read_bytes())
            door = next(obj for obj in data["objects"] if obj["kind"] == "door")
            for level, marker in (("sorting", "parcel-1"), ("sorting", "unknown"), ("absent", "from-dispatch")):
                with self.subTest(level=level, marker=marker):
                    door.update(targetLevel=level, targetArrival=marker)
                    path.write_text(json.dumps(data), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "dispatch.*to-sorting.*missing arrival"):
                        RoomSession(StarterProject.load(project))

    def test_platformer_door_revisits_keep_checkpoint_chimes_and_stomps(self) -> None:
        bellhop = Bellhop()
        bellhop.game.collected.add(0)
        bellhop.game.checkpoint = 0
        bellhop.game.critters[0].defeated = True
        visits: list[tuple[str, engine.Vec2]] = []

        def inputs(tick: int) -> engine.InputFrame:
            if not visits or visits[-1][0] != bellhop.game.course.id:
                visits.append((bellhop.game.course.id, bellhop.game.controller.position))
            if tick in (1, 5):
                door = bellhop.game.course.matching("door")[0]
                bellhop.game.controller.teleport(door.position + door.size * .5)
                return engine.InputFrame(held=frozenset({Key.E}))
            return engine.InputFrame()

        engine.run_headless(scene=bellhop.manager, controls=bellhop.controls, ticks=9, inputs=inputs)
        self.assertEqual([key for key, _ in visits], ["rooftops", "tower", "rooftops"])
        self.assertEqual(visits[1][1], engine.Vec2(374, 688))
        self.assertEqual(bellhop.game.collected, {0})
        self.assertEqual(bellhop.game.checkpoint, 0)
        self.assertTrue(bellhop.game.critters[0].defeated)
