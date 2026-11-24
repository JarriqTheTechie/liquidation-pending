from contextlib import ExitStack, nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import engine
from engine import _handles as h, _mesh, sdl
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall
from engine.example.level_workshop import LEVELS
from engine.geometry import Position, Transform
from engine.scene import _GeometryScene


SMALL = Bounds(width=0.2, height=0.2, depth=0.2)


def gate(x: float, z: float = 0) -> Wall:
    return Wall(center=Position(x=x, z=z), bounds=Bounds(width=0.04, height=8, depth=0.2))


class TriggerTests(TestCase):
    def test_layered_overlap_handles_and_nonblocking_triggers(self) -> None:
        world = CollisionWorld()
        shape = BoxCollider(bounds=SMALL, transform=Transform(rotation_y_degrees=45))
        first = world.register(shape, layer=1)
        zone = world.add_trigger("sensor", shape, layer=2)
        last = world.register(shape, layer=4)
        self.assertEqual(world.overlap_all(SMALL, at=Position()), (first, zone, last))
        self.assertEqual(world.overlap_all(SMALL, at=Position(), layers=3, include_triggers=False), (first,))
        self.assertFalse(world.would_collide(SMALL, at=Position(), layers=2))
        self.assertIsNone(world.sweep(SMALL, at=Position(x=-2), displacement=Position(x=4), layers=2))
        shape.transform.position = Position(x=3)
        self.assertEqual(world.overlap_all(SMALL, at=Position()), ())
        self.assertEqual(world.overlap_all(SMALL, at=Position(x=3), layers=2), (zone,))
        world.remove(first)
        world.remove(last)
        self.assertFalse(world.contains(shape))
        world.remove(zone)
        self.assertEqual(world.registrations, ())

    def test_thin_crossings_in_path_order_with_independent_characters_and_masks(self) -> None:
        world = CollisionWorld()
        events: list[tuple[str, str, engine.TriggerEvent]] = []
        for name, x in [("far", 2), ("near", 1)]:
            world.add_trigger(name, gate(x), layer=2,
                              on_enter=lambda e: events.append((e.trigger.name, "in", e)),
                              on_exit=lambda e: events.append((e.trigger.name, "out", e)))
        hidden = engine.CharacterController(world, position=Position(), bounds=SMALL, trigger_layers=1)
        visible = engine.CharacterController(world, position=Position(), bounds=SMALL, trigger_layers=2)
        for player in (hidden, visible):
            player.step(0.01, planar_velocity=Position(x=300))
        self.assertEqual([(n, k) for n, k, e in events], [("near", "in"), ("near", "out"), ("far", "in"), ("far", "out")])
        for (_, _, event), boundary_x in zip(events, (0.88, 1.12, 1.88, 2.12), strict=True):
            self.assertIs(event.character, visible)
            self.assertAlmostEqual(event.position.x, boundary_x)

    def test_idle_sixty_ticks_then_exit(self) -> None:
        floor = Wall(center=Position(y=-0.6), bounds=Bounds(width=10, height=1, depth=2))
        world = CollisionWorld([floor])
        entered: list[engine.TriggerEvent] = []
        exited: list[engine.TriggerEvent] = []
        world.add_trigger("occupied", gate(0), on_enter=entered.append, on_exit=exited.append)
        players = [engine.CharacterController(world, position=Position(), bounds=SMALL) for _ in range(2)]
        for player in players:
            player.step(0)
            for _ in range(60):
                player.step(1/64)
        self.assertEqual([e.character for e in entered], players)
        self.assertEqual(exited, [])
        players[0].step(1/64, planar_velocity=Position(x=40))
        self.assertEqual([e.character for e in exited], players[:1])

    def test_triggers_follow_slide_corners_and_walls(self) -> None:
        barrier = Wall(center=Position(x=2), bounds=Bounds(width=0.1, height=20, depth=20))
        world = CollisionWorld([barrier])
        events: list[engine.TriggerEvent] = []
        world.add_trigger("behind-wall", gate(3, 3), on_enter=events.append)
        world.add_trigger("on-endpoint-chord", gate(0.93, 2), on_enter=events.append)
        world.add_trigger("on-slide", gate(1.85, 3), on_enter=events.append)
        player = engine.CharacterController(world, position=Position(), bounds=SMALL)
        player.step(0.01, planar_velocity=Position(x=400, z=400))
        self.assertGreaterEqual(len(player.path), 3)
        self.assertEqual([e.trigger.name for e in events], ["on-slide"])

    def test_platform_carry_and_moving_trigger_pose(self) -> None:
        pose = Transform(position=Position(y=-0.6))
        platform = BoxCollider(transform=pose, bounds=Bounds(width=4, height=1, depth=2))
        world = CollisionWorld(colliders=[platform])
        sensor_pose = Transform(position=Position(x=1))
        sensor = BoxCollider(transform=sensor_pose, bounds=SMALL)
        events: list[str] = []
        zone = world.add_trigger("sensor", sensor, on_enter=lambda event: events.append("enter"),
                                 on_exit=lambda event: events.append("exit"))
        body = engine.CharacterController(world, bounds=SMALL, position=Position())
        self.assertIs(body.support, platform)
        pose.position = Position(x=2, y=-0.6)
        body.step(1/64)
        self.assertAlmostEqual(body.position.x, 2)
        self.assertEqual(events, ["enter", "exit"])
        sensor_pose.position = body.position
        body.step(1/64)
        sensor_pose.position = Position(x=4)
        body.step(1/64)
        world.remove(zone)
        sensor_pose.position = body.position
        body.step(1/64)
        self.assertEqual(events, ["enter", "exit", "enter", "exit"])

    def test_vertical_trigger_crossed_twice_during_one_jump(self) -> None:
        floor = Wall(center=Position(y=-0.6), bounds=Bounds(width=5, height=1, depth=5))
        world = CollisionWorld([floor])
        events: list[str] = []
        world.add_trigger("overhead", Wall(center=Position(y=0.7), bounds=SMALL),
                          on_enter=lambda event: events.append("enter"), on_exit=lambda event: events.append("exit"))
        player = engine.CharacterController(world, bounds=SMALL, position=Position(), jump_speed=5, gravity=10)
        player.step(1.1, jump=True)
        self.assertTrue(player.grounded)
        self.assertEqual(events, ["enter", "exit", "enter", "exit"])

    def test_touching_endpoint_and_grazing_face(self) -> None:
        world = CollisionWorld()
        events: list[engine.TriggerEvent] = []
        size = Bounds(width=1, height=10, depth=1)
        world.add_trigger("box", Wall(center=Position(x=2), bounds=size), on_enter=events.append)
        player = engine.CharacterController(world, bounds=Bounds(width=1, height=1, depth=1), position=Position())
        player.step(0.01, planar_velocity=Position(x=100))
        player.step(0.01, planar_velocity=Position(z=100))
        player.step(0.01, planar_velocity=Position(x=200))
        self.assertEqual(events, [])


class LevelTests(TestCase):
    def test_checkpoint_workshop_replay(self) -> None:
        from tests.verify_levels import replay
        self.assertEqual(len(replay(None)), 212)

    def test_markers_round_trip_shared_parent_orientation_and_validation(self) -> None:
        level = engine.load_scene(LEVELS / "landing.json")
        marker = Transform(position=Position(x=3, y=2.7), rotation_y_degrees=90)
        level.markers["upper_landing"] = marker
        marker.reparent(level.camera)
        level.markers["alias"] = marker
        level.collision.add_trigger("attached", BoxCollider(bounds=SMALL, transform=marker), layer=8)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "course.json"
            engine.save_scene(path, level)
            copy = engine.load_scene(path, required_markers=["alias"])
            pose = copy.marker("alias")
            self.assertIs(pose, copy.marker("upper_landing"))
            self.assertIs(pose.parent, copy.camera)
            self.assertEqual(marker.matrix(), pose.matrix())
            trigger = copy.collision.trigger("attached")
            assert isinstance(trigger.collider, BoxCollider)
            self.assertIs(trigger.collider.transform, pose)
            self.assertEqual(trigger.layer, 8)
            self.assertIsNone(trigger.on_enter)
            with self.assertRaisesRegex(ValueError, "missing scene marker 'elsewhere'"):
                engine.load_scene(path, required_markers=["elsewhere"])
            doc = json.loads(path.read_text())
            self.assertEqual(doc["version"], 3)
            doc["markers"].append(doc["markers"][0])
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "duplicate scene marker"):
                engine.load_scene(path)
            doc["markers"][-1]["transform"] = 10000
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "unknown transform"):
                engine.load_scene(path)

    def test_failed_gpu_upload_preserves_every_active_binding_then_can_retry(self) -> None:
        source, dest = (engine.load_scene(LEVELS / f"{name}.json") for name in ("arrival", "landing"))
        manager = engine.SceneManager(source)
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_CreateGPUSampler.return_value = h.Sampler(1)
        debug, audio = engine.CollisionDebug(source.collision), engine.Audio()
        with ExitStack() as resources:
            resources.enter_context(patch.object(_mesh, "create_pipeline", return_value=h.Pipeline(1)))
            api.SDL_CreateGPUBuffer.side_effect = (h.Buffer(i) for i in range(1, 20))
            resources.enter_context(patch.object(_mesh, "_staged_copy",
                                                 return_value=nullcontext((h.CopyPass(1), h.TransferBuffer(1)))))
            upload = resources.enter_context(patch.object(_mesh, "upload_texture", return_value=h.Texture(1)))
            renderer = _GeometryScene(api, h.Device(1), h.Window(1), resources, objects=(), camera=engine.Camera(),
                                      manager=manager, assets=source.assets, debug=debug, audio=audio)
            draws = renderer.draws
            upload.side_effect = RuntimeError("texture transfer failed")
            with self.assertRaisesRegex(RuntimeError, "texture transfer failed"):
                manager.switch_to(dest)
            self.assertEqual(api.SDL_ReleaseGPUBuffer.call_count, 2)  # Destination vertex and index buffers.
            self.assertIs(renderer.draws, draws)
            self.assertIs(renderer.camera, source.camera)
            self.assertIs(renderer.assets, source.assets)
            self.assertIs(manager.level, source)
            self.assertIs(debug.world, source.collision)
            self.assertIs(audio._assets, source.assets)
            self.assertIsNotNone(source.assets._refresh)
            self.assertIsNone(dest.assets._refresh)
            upload.side_effect = None
            manager.switch_to(dest)
            self.assertIs(renderer.camera, dest.camera)
            self.assertIs(renderer.assets, dest.assets)
            self.assertIs(renderer.draws[0][0].texture, dest.assets.texture("surface.png"))
            self.assertIs(manager.collision, dest.collision)
            self.assertIs(debug.world, dest.collision)
            self.assertIs(audio._assets, dest.assets)
            self.assertIsNone(source.assets._refresh)
        self.assertIsNone(dest.assets._refresh)

    def test_switch_between_levels_sharing_a_scene_runs_both_lifecycles(self) -> None:
        source = engine.load_scene(LEVELS / "arrival.json")
        dest = engine.SceneFile(scene=source.scene, assets=source.assets)
        manager = engine.SceneManager(source)
        entries: list[engine.SceneFile | None] = []
        exits: list[bool] = []
        source.scene.on_enter = lambda: entries.append(manager.level)
        source.scene.on_exit = lambda: exits.append(True)
        source.scene.on_update = lambda dt: manager.switch_to(dest)
        engine.run_headless(scene=manager, ticks=2)
        self.assertEqual(entries, [source, dest])
        self.assertEqual(len(exits), 2)
