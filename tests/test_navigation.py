import json
from math import inf, nan
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.collision import Bounds, CollisionWorld, Wall
from engine.example.navigation_workshop import COURSE
from engine.geometry import Position, Transform
from engine.navigation import NavigationStatus as Status


class WaypointTests(TestCase):
    def test_discounted_detour_costs_and_closed_links(self) -> None:
        graph = engine.WaypointGraph({"start": Position(), "exit": Position(x=2), "ridge": Position(z=10)})
        graph.connect("start", "exit")
        graph.connect("start", "ridge", cost=.05)
        graph.connect("exit", "ridge", cost=.05)
        path = graph.find_path("start", "exit")
        assert path
        self.assertEqual(path.waypoints, ("start", "ridge", "exit"))
        self.assertAlmostEqual(path.cost, .05*(10 + (Position(z=10)-Position(x=2)).length()))
        graph.set_cost("ridge", "start", 2)
        self.assertEqual(graph.find_path("exit", "start"), engine.NavigationPath(("exit", "start"), 2))
        graph.set_enabled("exit", "start", False)
        graph.set_enabled("start", "ridge", False)
        self.assertIsNone(graph.find_path("start", "exit"))
        self.assertEqual(graph.find_path("start", "start"), engine.NavigationPath(("start",), 0))

    def test_invalid_edits_leave_the_graph_unchanged(self) -> None:
        graph = engine.WaypointGraph({"start": Position(), "end": Position(x=2)})
        with self.assertRaises(KeyError):
            graph.connect("start", "missing")
        with self.assertRaises(ValueError):
            graph.connect("start", "start")
        graph.connect("start", "end")
        original = graph.connections
        with self.assertRaises(ValueError):
            graph.connect("end", "start")
        for cost in (0, -1, inf, nan, True):
            with self.assertRaises(ValueError):
                graph.set_cost("start", "end", cost)
        self.assertEqual(graph.connections, original)

    def test_parented_markers_and_equal_cost_ties(self) -> None:
        mount = Transform(position=Position(x=7))
        finish = Transform(position=Position(x=2))
        finish.reparent(mount)
        markers: dict[str, Position | Transform] = {
            "start": Position(x=7), "a": Position(x=8, z=1), "b": Position(x=8, z=-1), "end": finish}
        for order in (("a", "b"), ("b", "a")):
            graph = engine.WaypointGraph(markers)
            for name in order:
                graph.connect("start", name)
                graph.connect(name, "end")
            path = graph.find_path("start", "end")
            assert path
            self.assertEqual(path.waypoints, ("start", "a", "end"))
            self.assertAlmostEqual(path.cost, 2 * 2**.5)
        mount.position = Position(x=9)
        moved = graph.find_path("start", "end")
        assert moved
        self.assertGreater(moved.cost, 2 * 2**.5)

    def test_scene_round_trip_validation_and_older_version(self) -> None:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "course.json"
            level = engine.load_scene(COURSE)
            level.navigation.set_cost("Junction", "Exit", .75)
            level.navigation.set_enabled("Exit", "Junction", False)
            engine.save_scene(source, level)
            restored = engine.load_scene(source)
            self.assertEqual(restored.navigation.connections, level.navigation.connections)
            self.assertEqual(restored.navigation.find_path("Start", "Exit"), level.navigation.find_path("Start", "Exit"))
            doc = json.loads(source.read_bytes())
            self.assertEqual(doc["version"], 9)
            doc["navigation"][0]["end"] = "missing"
            source.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, r"navigation\[0\].*missing"):
                engine.load_scene(source)
            doc["version"] = 8
            source.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "format 9"):
                engine.load_scene(source)
            del doc["navigation"]
            source.write_text(json.dumps(doc))
            self.assertEqual(engine.load_scene(source).navigation.connections, ())


def character(position: Position = Position(y=.5)) -> engine.CharacterController:
    floor = Wall(center=Position(y=-.5), bounds=Bounds(width=30, height=1, depth=20))
    return engine.CharacterController(CollisionWorld([floor]), position=position,
                                      bounds=Bounds(width=.5, height=1, depth=.5))


class AgentTests(TestCase):
    def test_workshop_takes_ramp_then_stops_with_both_gates_closed(self) -> None:
        from tests.verify_navigation import check, replay
        check(replay(None))

    def test_mid_edge_closure_blocks_shortcut_and_reopening_resumes(self) -> None:
        body = character()
        graph = engine.WaypointGraph({"start": Position(), "exit": Position(x=4), "unused": Position(x=20)})
        graph.connect("start", "exit")
        agent = engine.NavigationAgent(body, graph, speed=3)
        self.assertEqual(agent.move_to(Position(x=4.5)), Status.MOVING)
        for _ in range(55):
            agent.step(1/60)
        mid = body.position
        self.assertGreater(mid.x, 2)
        graph.set_enabled("exit", "start", False)
        for _ in range(10):
            agent.step(1/60)
        self.assertEqual(agent.status, Status.UNREACHABLE)
        self.assertEqual(mid, body.position)
        self.assertEqual(agent.remaining_points, ())
        graph.set_enabled("start", "exit", True)
        for _ in range(60):
            agent.step(1/60)
        self.assertEqual(agent.status, Status.ARRIVED)
        self.assertAlmostEqual(body.position.x, 4.5, delta=.08)

    def test_repricing_preserves_progress_on_an_unchanged_edge(self) -> None:
        body = character()
        graph = engine.WaypointGraph({"a": Position(), "b": Position(x=4), "c": Position(x=8)})
        graph.connect("a", "b")
        graph.connect("b", "c")
        agent = engine.NavigationAgent(body, graph)
        agent.move_to(Position(x=8))
        for _ in range(20):
            agent.step(.02)
        progress = body.position.x
        graph.set_cost("b", "c", 2)
        agent.step(.02)
        self.assertGreater(body.position.x, progress)

    def test_named_destination_moves_disappears_and_returns(self) -> None:
        body = character()
        markers = {"here": Transform(), "next": Transform(position=Position(x=1))}
        graph = engine.WaypointGraph(markers)
        graph.connect("here", "next")
        agent = engine.NavigationAgent(body, graph)
        agent.move_to("next")
        for _ in range(30):
            agent.step(.02)
        self.assertEqual(agent.status, Status.ARRIVED)
        marker = markers.pop("next")
        agent.step(.02)
        self.assertEqual(agent.status, Status.UNREACHABLE)
        marker.position = Position(x=2)
        markers["next"] = marker
        # Re-enter the graph at the nearest remaining marker, then traverse the relocated link.
        for _ in range(70):
            agent.step(.02)
        self.assertEqual(agent.status, Status.ARRIVED)
        self.assertAlmostEqual(body.position.x, 2, delta=.08)

    def test_new_order_for_current_location_arrives_immediately_mid_edge(self) -> None:
        body = character()
        graph = engine.WaypointGraph({"a": Position(), "b": Position(x=5)})
        graph.connect("a", "b")
        agent = engine.NavigationAgent(body, graph)
        agent.move_to("b")
        agent.step(.5)
        point = body.feet_position
        self.assertEqual(agent.move_to(point), Status.ARRIVED)
        agent.step(.5)
        self.assertEqual(body.feet_position, point)

    def test_collision_blocks_and_retry_advances(self) -> None:
        size = Bounds(width=.5, height=1, depth=.5)
        floor = Wall(center=Position(y=-.5), bounds=Bounds(width=20, height=1, depth=10))
        world = CollisionWorld([floor])
        door = world.register(Wall(center=Position(x=1.5, y=1), bounds=Bounds(width=.2, height=2, depth=4)))
        body = engine.CharacterController(world, bounds=size, position=Position(y=.5))
        graph = engine.WaypointGraph({"door": Position(), "exit": Position(x=4)})
        graph.connect("door", "exit")
        agent = engine.NavigationAgent(body, graph, blocked_timeout=.2)
        goal = Position(x=4)
        agent.move_to(goal)
        for _ in range(60):
            agent.step(1/60)
        self.assertEqual(agent.status, Status.BLOCKED)
        self.assertLess(body.position.x, 1.2)
        world.remove(door)
        agent.move_to(goal)
        for _ in range(90):
            agent.step(1/60)
        self.assertEqual(agent.status, Status.ARRIVED)

    def test_unreachable_keeps_gravity_and_stacked_floors_are_distinct(self) -> None:
        body = character(Position(y=2))
        graph = engine.WaypointGraph({})
        agent = engine.NavigationAgent(body, graph)
        self.assertEqual(agent.move_to(Position(x=4)), Status.UNREACHABLE)
        self.assertLess(agent.step(.1).y, 2)
        for _ in range(60):
            agent.step(1/60)
        self.assertTrue(body.grounded)
        graph = engine.WaypointGraph({"lower": Position(), "upper": Position(y=3)})
        graph.connect("lower", "upper", enabled=False)
        agent = engine.NavigationAgent(body, graph)
        self.assertEqual(agent.move_to(Position(y=3)), Status.UNREACHABLE)
        with self.assertRaises(ValueError):
            agent.move_to(Position(x=nan))
        self.assertEqual(agent.status, Status.UNREACHABLE)

    def test_stop_from_a_trigger(self) -> None:
        world = CollisionWorld()
        world.register(Wall(center=Position(y=-.5), bounds=Bounds(width=20, height=1, depth=10)))
        body = engine.CharacterController(world, bounds=Bounds(width=.5, height=1, depth=.5), position=Position(y=.5))
        graph = engine.WaypointGraph({"a": Position(), "b": Position(x=3)})
        graph.connect("a", "b")
        agent = engine.NavigationAgent(body, graph)
        world.add_trigger("pause", Wall(center=Position(x=1, y=.5), bounds=Bounds(width=.2, height=1, depth=1)),
                          on_enter=lambda event: agent.stop())
        agent.move_to(Position(x=3))
        for _ in range(60):
            agent.step(1/60)
        self.assertEqual(agent.status, Status.IDLE)
        self.assertLess(body.position.x, 1)
