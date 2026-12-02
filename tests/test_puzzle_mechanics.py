from unittest import TestCase

from engine import Box2D, CollisionWorld2D, InputFrame, Scene, TopDownController2D, Transform2D, Vec2
from engine.input import Controls, Key
from engine.puzzle_mechanics import PuzzleSpec, RoomPuzzles


class RoomPuzzleTests(TestCase):
    def room(self, *rows):
        spec = PuzzleSpec.read({"stages": list(rows)}, Vec2(320, 220))
        scene = Scene(collision2d=CollisionWorld2D())
        world = scene.collision2d
        actor = Transform2D(position=Vec2(25, 30))
        controller = TopDownController2D(world, world.add(scene.add(actor), actor, Box2D(8, 8), layer=1, mask=2))
        events = []
        puzzle = RoomPuzzles(spec, scene, controller, 0, emit=lambda name, source, **data: events.append((name, source, data)),
                             enabled=lambda _: True, read_switch=lambda _: False)
        return puzzle, controller, events

    def test_switches_power_a_drawbridge_gate_and_pulley(self) -> None:
        puzzle, controller, events = self.room(
            {"id": "a", "kind": "puzzle-switch", "x": 20, "y": 25, "width": 10, "height": 10},
            {"id": "b", "kind": "puzzle-switch", "x": 70, "y": 25, "width": 10, "height": 10},
            {"id": "gate", "kind": "puzzle-device", "x": 130, "y": 25, "powerInput": "a, b"},
            {"id": "lift", "kind": "puzzle-pulley", "x": 130, "y": 100, "powerInput": "a", "duration": .5},
            {"id": "bridge", "kind": "puzzle-bridge", "x": 180, "y": 95, "powerInput": "b", "duration": .5},
            {"id": "rope", "kind": "puzzle-rope", "x": 230, "y": 110, "powerInput": "b"},
        )
        gate = puzzle.pieces["gate"]
        rope = puzzle.pieces["rope"].art.transform
        original_rope = rope.position
        puzzle.begin(None, 0)
        self.assertTrue(controller.world.is_enabled(gate.body))
        controls = Controls()
        InputFrame(held=frozenset({Key.E})).apply(controls)
        puzzle.begin(controls, .25)
        self.assertTrue(puzzle.interaction_used)
        self.assertTrue(controller.world.is_enabled(gate.body))
        self.assertEqual(puzzle.pieces["lift"].art.transform.position.y, 77.)
        self.assertEqual(rope.position, original_rope)
        controller.teleport(Vec2(75, 30))
        InputFrame().apply(controls)
        InputFrame(held=frozenset({Key.E})).apply(controls)
        puzzle.begin(controls, .5)
        self.assertFalse(controller.world.is_enabled(gate.body))
        self.assertNotEqual(rope.position, original_rope)
        self.assertIn(("puzzle.arrived", "lift", {"active": True}), events)
        self.assertEqual(puzzle.pieces["bridge"].art.transform.rotation_degrees, 0.)
        self.assertTrue(puzzle.snapshot()["b"]["setting"])

    def test_optical_reflection_and_spring_launch(self) -> None:
        puzzle, controller, events = self.room(
            {"id": "source", "kind": "puzzle-emitter", "x": 10, "y": 40, "width": 10, "height": 10},
            {"id": "mirror", "kind": "puzzle-mirror", "x": 58, "y": 42, "width": 24, "height": 6},
            {"id": "receiver", "kind": "puzzle-receiver", "x": 65, "y": 85, "width": 10, "height": 10},
            {"id": "gate", "kind": "puzzle-device", "x": 140, "y": 40, "powerInput": "receiver"},
            {"id": "spring", "kind": "puzzle-spring", "x": 190, "y": 75, "launchAngle": 90},
        )
        puzzle.begin(None, .1)
        puzzle.begin(None, .1)
        self.assertIn("receiver", puzzle.lit)
        self.assertEqual(len(puzzle.beams), 2)
        self.assertTrue(puzzle.pieces["gate"].powered)
        wall = Transform2D(position=Vec2(40, 45))
        handle = puzzle.scene.add(wall)
        controller.world.add(handle, wall, Box2D(4, 18), layer=2, mask=1)
        puzzle.begin(None, .1)
        self.assertNotIn("receiver", puzzle.lit)
        puzzle.scene.remove(handle)
        puzzle.begin(None, .1)
        self.assertIn("receiver", puzzle.lit)
        controller.teleport(Vec2(70, 45))
        controls = Controls()
        InputFrame(held=frozenset({Key.E})).apply(controls)
        puzzle.begin(controls, .1)
        puzzle.begin(None, .1)
        self.assertNotIn("receiver", puzzle.lit)
        self.assertFalse(puzzle.pieces["gate"].powered)
        self.assertIn(("puzzle.light_changed", "receiver", {"active": False}), events)
        controller.teleport(Vec2(200, 82))
        puzzle.finish()
        puzzle.finish()
        self.assertAlmostEqual(controller.velocity.x, 0.)
        self.assertAlmostEqual(controller.velocity.y, 360.)
        self.assertEqual(events.count(("puzzle.spring_activated", "spring", {})), 1)
