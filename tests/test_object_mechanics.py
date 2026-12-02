"""Run authored objects and surfaces through real 2D collision and controls."""

from unittest import TestCase

from engine.character2d import PlatformerController2D, TopDownController2D
from engine.collision2d import Box2D
from engine.input import Controls, InputFrame, Key
from engine.object_mechanics import CARRY_BUTTON, THROW_BUTTON, RoomObjectSpec, RoomObjects
from engine.scene import Scene
from engine.world2d import Transform2D, Vec2


class RoomObjectsTests(TestCase):
    def test_rule_gates_control_collisions_sockets_visibility_and_surface_flow(self) -> None:
        size = Vec2(140, 80)
        spec = RoomObjectSpec.read({
            "objects": [
                {"id": "crate", "x": 28, "y": 14, "width": 12, "height": 12},
                {"id": "broken", "x": 78, "y": 14, "breakable": True},
            ],
            "sockets": [{"id": "tray", "x": 26, "y": 9, "width": 20, "height": 22}],
            "surfaces": [{"id": "belt", "kind": "conveyor", "x": 0, "y": 0, "width": 70, "height": 45, "vx": 20}],
        }, size)
        assert spec is not None
        scene = Scene()
        actor = scene.add(Transform2D(position=Vec2(20, 20)))
        collider = scene.add_collider(actor, Box2D(12, 12))
        assert scene.collision2d is not None
        player = TopDownController2D(scene.collision2d, collider)
        controls = Controls()
        flags = {"crate": False, "tray": False, "belt": False}
        visibility = {"crate": False}
        room = RoomObjects(spec, scene, player, size, 2, emit=lambda *a, **b: None,
                           saved={"broken": {"x": 88, "y": 24, "broken": True}},
                           enabled=lambda name: flags.get(name, True),
                           visible=lambda name: visibility.get(name, True))

        def switch(name: str, enabled: bool) -> None:
            flags[name] = enabled
            self.assertTrue(room.set_object_enabled(name, enabled))

        def grab_or_drop() -> None:
            InputFrame(held=frozenset({CARRY_BUTTON})).apply(controls)
            room.begin(controls)
            controls._finish_frame()
            InputFrame().apply(controls)
            controls._finish_frame()

        grab_or_drop()
        self.assertFalse(player.world.is_enabled(room.colliders["crate"]))
        self.assertFalse(room.sprites["belt"].visible)
        player.move(Vec2(40, 0), .25)
        self.assertEqual(player.position, Vec2(30, 20))
        player.teleport(Vec2(20, 20))
        switch("crate", True)
        self.assertTrue(player.world.is_enabled(room.colliders["crate"]))
        self.assertFalse(room.sprites["crate"].visible)
        visibility["crate"] = True
        switch("crate", True)
        self.assertTrue(room.sprites["crate"].visible)
        grab_or_drop()
        self.assertFalse(player.world.is_enabled(room.colliders["crate"]))
        grab_or_drop()
        self.assertIsNone(room.sockets["tray"].occupant)
        self.assertTrue(player.world.is_enabled(room.colliders["crate"]))
        switch("tray", True)
        grab_or_drop()
        grab_or_drop()
        self.assertEqual(room.sockets["tray"].occupant, "crate")
        switch("tray", False)
        self.assertIsNone(room.sockets["tray"].occupant)

        switch("belt", True)
        player.step(.1)
        self.assertEqual(player.position.x, 22)
        switch("belt", False)
        player.step(.1)
        self.assertEqual(player.position.x, 22)
        switch("broken", True)
        self.assertFalse(player.world.is_enabled(room.colliders["broken"]))
        self.assertFalse(room.sprites["broken"].visible)

    def test_carry_socket_catch_throw_break_and_stack(self) -> None:
        size = Vec2(120, 100)
        spec = RoomObjectSpec.read({
            "objects": [
                {"id": "parcel", "x": 27, "y": 63, "width": 12, "height": 12,
                 "breakable": True, "breakSpeed": 70},
                {"id": "base", "x": 89, "y": 63, "width": 12, "height": 12},
                {"id": "upper", "x": 89, "y": 23, "width": 12, "height": 12},
            ],
            "sockets": [{"id": "tray", "x": 25, "y": 59, "width": 20, "height": 20, "accepts": "parcel"}],
        }, size)
        assert spec is not None
        events: list[tuple[str, str, str]] = []

        def make(saved: dict[str, object] | None = None) -> tuple[PlatformerController2D, RoomObjects]:
            scene = Scene()
            actor = scene.add(Transform2D(position=Vec2(20, 69)), name="player")
            collider = scene.add_collider(actor, Box2D(12, 12), layer=1, mask=2)
            floor = scene.add(Transform2D(position=Vec2(60, 80)))
            scene.add_collider(floor, Box2D(120, 10), layer=2, mask=1)
            wall = scene.add(Transform2D(position=Vec2(66, 48)))
            scene.add_collider(wall, Box2D(4, 56), layer=2, mask=1)
            assert scene.collision2d is not None
            player = PlatformerController2D(scene.collision2d, collider)
            system = RoomObjects(spec, scene, player, size, 2,
                                 emit=lambda event, source, target="": events.append((event, source, target)),
                                 saved=saved)
            return player, system

        player, room = make()
        controls = Controls()

        def tick(*keys: Key) -> None:
            dt = 1 / 64
            InputFrame(held=frozenset(keys)).apply(controls)
            room.begin(controls)
            player.step(dt)
            room.finish(dt)
            controls._finish_frame()

        tick(CARRY_BUTTON)
        self.assertFalse(player.world.is_enabled(room.colliders["parcel"]))
        tick()
        tick(CARRY_BUTTON)
        self.assertEqual(room.sockets["tray"].occupant, "parcel")
        self.assertTrue(player.world.is_enabled(room.colliders["parcel"]))
        _, restored = make(dict(room.snapshot()))
        self.assertEqual(restored.sockets["tray"].occupant, "parcel")
        tick()
        tick(CARRY_BUTTON)
        self.assertIsNone(room.sockets["tray"].occupant)
        tick(THROW_BUTTON)
        tick(CARRY_BUTTON)
        self.assertFalse(player.world.is_enabled(room.colliders["parcel"]))
        tick(THROW_BUTTON)
        for _ in range(90):
            tick()
        self.assertTrue(room.snapshot()["parcel"]["broken"])
        self.assertFalse(room.sprites["parcel"].visible)
        self.assertEqual(room.objects["upper"].stacked_on, "base")
        self.assertTrue({
            ("object.carried", "parcel", ""), ("object.dropped", "parcel", ""),
            ("object.thrown", "parcel", ""), ("object.caught", "parcel", ""),
            ("socket.filled", "tray", "parcel"), ("socket.emptied", "tray", "parcel"),
            ("object.broken", "parcel", ""), ("object.stacked", "upper", "base"),
        }.issubset(events))

    def test_surface_trajectories_and_bounce(self) -> None:
        size = Vec2(260, 200)
        controls = Controls()
        events: list[str] = []
        scene = Scene()
        actor = scene.add(Transform2D(position=Vec2(20, 20)))
        collider = scene.add_collider(actor, Box2D(12, 12))
        assert scene.collision2d is not None
        actor_top = TopDownController2D(scene.collision2d, collider)
        spec = RoomObjectSpec.read({"surfaces": [
            {"id": "belt", "kind": "conveyor", "x": 0, "y": 0, "width": 180, "height": 38, "vx": 40},
            {"id": "clay", "kind": "mud", "x": 0, "y": 40, "width": 180, "height": 38, "strength": .25},
            {"id": "frost", "kind": "ice", "x": 0, "y": 80, "width": 180, "height": 38, "strength": .2},
            {"id": "current", "kind": "water", "x": 0, "y": 120, "width": 180, "height": 38, "vx": 20, "vy": 5},
        ]}, size)
        assert spec is not None
        room = RoomObjects(spec, scene, actor_top, size, 2, emit=lambda event, source, **_: events.append(event))
        for _ in range(5):
            room.begin(controls)
            actor_top.step(.05)
            room.finish(.05)
        self.assertEqual(actor_top.position, Vec2(30, 20))
        self.assertEqual(actor_top.velocity, Vec2())
        actor_top.teleport(Vec2(20, 60))
        room.begin(controls)
        actor_top.step(.5, Vec2(1, 0))
        room.finish(.5)
        self.assertEqual(actor_top.velocity.x, 35)
        actor_top.teleport(Vec2(20, 100))
        actor_top.launch(Vec2(60, 0))
        room.begin(controls)
        actor_top.step(.05)
        self.assertGreater(actor_top.velocity.x, 45)
        actor_top.teleport(Vec2(20, 140))
        room.begin(controls)
        actor_top.step(.2)
        room.finish(.2)
        self.assertEqual(actor_top.position, Vec2(24, 141))
        self.assertIn("surface.exited", events)

        side = Scene()
        player = side.add(Transform2D(position=Vec2(20, 20)))
        player_collider = side.add_collider(player, Box2D(12, 12))
        floor = side.add(Transform2D(position=Vec2(130, 80)))
        side.add_collider(floor, Box2D(260, 10))
        assert side.collision2d is not None
        actor_side = PlatformerController2D(side.collision2d, player_collider)
        spec = RoomObjectSpec.read({"surfaces": [
            {"id": "low", "kind": "gravity", "x": 0, "y": 0, "width": 60, "height": 60, "strength": .25},
            {"id": "lift", "kind": "buoyancy", "x": 64, "y": 0, "width": 60, "height": 60, "strength": 1.5},
            {"id": "pad", "kind": "bounce", "x": 128, "y": 70, "width": 60, "height": 8, "strength": 275},
        ]}, size)
        assert spec is not None
        room = RoomObjects(spec, side, actor_side, size, 2, emit=lambda event, source, **_: events.append(event))
        room.begin(controls)
        actor_side.step(.05)
        self.assertEqual(actor_side.velocity.y, 11.25)
        actor_side.teleport(Vec2(80, 30))
        room.begin(controls)
        actor_side.step(.05)
        self.assertEqual(actor_side.velocity.y, -22.5)
        actor_side.teleport(Vec2(150, 69))
        room.begin(controls)
        actor_side.step(.05)
        room.finish(.05)
        self.assertEqual(actor_side.velocity.y, -275)
        self.assertEqual(events.count("bounce.activated"), 1)
