"""Framing and presentation state for the side-view adventure runtime."""

from unittest import TestCase

from engine import Scene, Sprite, Transform2D, Vec2
from engine.assets import TextureData
from engine.input import Viewport
from engine.story_view import StoryView, validate_view, validate_view_action


class StoryViewTests(TestCase):
    def test_room_follow_and_bounds_can_be_disabled_without_moving_scripted_shots(self) -> None:
        player = Transform2D(position=Vec2(25, 60))
        scene = Scene()
        scene.viewport = Viewport(window_size=(600, 300))
        frame = {"shots": [{"id": "door", "x": 400, "y": 0, "width": 100, "height": 200,
                            "camera": {"mode": "fixed", "x": 200, "width": 600, "height": 300}}]}
        view = StoryView(scene, {"camera": frame}, player, Vec2(1000, 400), {}, camera_view_height=200.,
                         camera_follow_enabled=False, camera_bounds_enabled=False)
        view.update(0., snap=True)
        self.assertEqual(scene.camera2d.position.x, -175.)
        player.position = Vec2(300, 60)
        view.update(.25)
        self.assertEqual(scene.camera2d.position.x, -175.)
        player.position = Vec2(450, 60)
        view.update(.25)
        self.assertEqual(scene.camera2d.position.x, 200.)

    def test_zone_priority_cut_ease_and_restore(self) -> None:
        player = Transform2D(position=Vec2(25, 60))
        scene = Scene()
        scene.viewport = Viewport(window_size=(600, 300))
        camera = {"mode": "fixed", "x": 0, "width": 600, "height": 300, "shots": [
            {"id": "wide", "x": 50, "y": 10, "width": 100, "height": 100, "priority": 1,
             "camera": {"mode": "fixed", "x": 100, "width": 600, "height": 300}},
            {"id": "detail", "x": 80, "y": 10, "width": 50, "height": 100, "priority": 2, "duration": .5,
             "camera": {"mode": "fixed", "x": 200, "width": 600, "height": 300}},
        ]}
        validate_view({"camera": camera}, "yard", room_size=Vec2(1000, 400))
        view = StoryView(scene, {"camera": camera}, player, Vec2(1000, 400), {})
        self.assertEqual(scene.camera2d.position.x, 0)
        player.position = Vec2(100, 60)
        view.update(.25)
        self.assertEqual(scene.camera2d.position.x, 100)
        view.update(.25)
        self.assertEqual(scene.camera2d.position.x, 200)
        player.position = Vec2(170, 60)
        view.update(.5)
        self.assertEqual(scene.camera2d.position.x, 0)
        view.action({"kind": "camera", "target": "wide"})
        view.update(.01)
        self.assertEqual(scene.camera2d.position.x, 100)
        view.release_camera()
        view.update(.01)
        self.assertEqual(scene.camera2d.position.x, 0)

    def test_prop_geometry_and_durable_effects(self) -> None:
        scene = Scene()
        pose = Transform2D(position=Vec2(116, 216))
        sprite = Sprite(TextureData(width=1, height=1, rgba=b"\xff" * 4), transform=pose)
        scene.add(sprite, name="tree")
        state: dict[str, dict[str, float]] = {}
        settings = {"lighting": {"ambient": {"intensity": .2}, "lights": [
            {"id": "lamp", "x": 96, "y": 100, "radius": 72, "enabled": False}]},
            "scenery": [{"entity": "tree", "sway": 15, "pivotY": 24}]}
        validate_view(settings, "yard", {"tree"})
        view = StoryView(scene, settings, Transform2D(), Vec2(900, 540), state)
        authored = pose.world_matrix()
        view.action({"kind": "weather", "target": "wind", "value": .9, "seconds": .5})
        view.action({"kind": "weather", "target": "density", "value": .6})
        view.action({"kind": "light", "target": "lamp", "value": .8, "seconds": 1.})
        view.update(.5)
        assert scene.lighting2d is not None
        self.assertAlmostEqual(scene.lighting2d.lights[0].intensity, .4)
        self.assertEqual(state, {"lights": {"lamp": .8}, "weather": {"wind": .9, "density": .6}})
        self.assertEqual(pose.world_matrix(), authored)
        self.assertNotEqual(sprite._presentation, (1., 0., 0., 1., 0., 0.))
        self.assertGreater(sum(isinstance(obj, Sprite) and obj.visible for obj in scene.objects), 100)
        pool_size = len(scene.objects)
        scene.viewport = Viewport(window_size=(410, 800))
        view.update(1.)
        self.assertEqual(len(scene.objects), pool_size)
        rain = [obj.transform.position for obj in scene.objects
                if isinstance(obj, Sprite) and obj is not sprite and obj.visible]
        self.assertGreater(min(point.y for point in rain), scene.camera2d.position.y - 32.)
        self.assertLess(max(point.y for point in rain), scene.camera2d.position.y + 800 / scene.camera2d.zoom + 32.)
        dry = Scene()
        StoryView(dry, {}, Transform2D(), Vec2(900, 540), {})
        self.assertFalse(any(isinstance(obj, Sprite) for obj in dry.objects))

    def test_reports_invalid_lighting_and_weather(self) -> None:
        with self.assertRaisesRegex(ValueError, "yard.light.bad.radius"):
            validate_view({"lighting": {"lights": [{"id": "bad", "x": 0, "y": 0, "radius": 0}]}}, "yard")
        with self.assertRaisesRegex(ValueError, "unknown weather property"):
            validate_view_action({"kind": "weather", "target": "fog", "value": .5}, {}, "ferry")

    def test_rejects_camera_rectangles_outside_the_room(self) -> None:
        with self.assertRaisesRegex(ValueError, r"pier\.camera bounds"):
            validate_view({"camera": {"x": 250, "width": 60}}, "pier", room_size=Vec2(300, 200))
        shot = {"id": "deck", "x": 280, "y": 0, "width": 30, "height": 25, "camera": {}}
        with self.assertRaisesRegex(ValueError, r"pier\.camera\.deck bounds"):
            validate_view({"camera": {"shots": [shot]}}, "pier", room_size=Vec2(300, 200))
        shot.update(x=0, camera={"height": 250})
        with self.assertRaisesRegex(ValueError, r"pier\.camera\.deck\.camera bounds"):
            validate_view({"camera": {"shots": [shot]}}, "pier", room_size=Vec2(300, 200))
