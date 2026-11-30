"""Verify the public world coordinates and replay the scrolling-room project."""

from unittest import TestCase

import engine
from engine.assets import TextureData
from engine.example.scrolling_room.main import Depot
from engine.input import Key, MouseButton


class World2DTests(TestCase):
    def test_camera_parented_sprite_and_collider_share_world_coordinates(self) -> None:
        sprite = engine.Sprite(TextureData(width=1, height=1, rgba=b"\xff" * 4))
        parent = engine.Transform2D(position=engine.Vec2(100, 75), rotation_degrees=90)
        sprite.transform.parent = parent
        sprite.transform.position = engine.Vec2(5, 8)
        scene = engine.Scene()
        actor = scene.add(sprite, name="actor")
        collider = scene.add_collider(actor, engine.Box2D(8, 6))
        world = scene.collision2d
        assert world is not None
        camera = scene.camera2d
        camera.position = engine.Vec2(12, 10)
        camera.zoom = 2
        for size, density in [((320, 240), 1), ((640, 320), 2)]:
            viewport = engine.Viewport(window_size=size, drawable_size=(size[0]*density, size[1]*density))
            center = sprite.transform.transform_point(engine.Vec2())
            self.assertEqual(center, engine.Vec2(92, 80))
            pointer = camera.world_to_screen(center, viewport)
            self.assertEqual(pointer, engine.PointerPosition(x=160, y=140))
            self.assertEqual(world.point(camera.screen_to_world(pointer, viewport)), (collider,))
        scene.replace([])
        self.assertEqual(world.point(center), ())
        parent.parent = sprite.transform
        with self.assertRaisesRegex(ValueError, "cycle"):
            sprite.transform.world_matrix()

    def test_depot_replay_scrolls_and_picks_door_on_scaled_display(self) -> None:
        depot = Depot()
        first = depot.manager.current
        viewport = engine.Viewport(window_size=(800, 480), drawable_size=(1600, 960))
        # Walk below the crates, then right until the camera reaches the eastern boundary.
        def input_frame(tick: int) -> engine.InputFrame:
            if tick < 28:
                return engine.InputFrame(held=frozenset({Key.DOWN}), viewport=viewport)
            if tick < 347:
                return engine.InputFrame(held=frozenset({Key.RIGHT}), viewport=viewport)
            return engine.InputFrame(held=frozenset({MouseButton.LEFT}), viewport=viewport,
                                     pointer=engine.PointerPosition(x=710, y=160))

        engine.run_headless(scene=depot.manager, controls=depot.controls, ticks=348, inputs=input_frame)
        self.assertEqual(first.camera2d.position, engine.Vec2(240, 0))
        self.assertIs(depot.manager.current, depot.rooms[1].scene)
        self.assertEqual(depot.visits, 1)
