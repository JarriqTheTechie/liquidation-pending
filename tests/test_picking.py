from unittest import TestCase
from unittest.mock import Mock

import engine
from engine import _handles, sdl
from engine.collision import Bounds, Wall
from engine.example.model_workshop import Action, COURSE
from engine.geometry import Position, Scale, Transform
from engine.input import ActionMap, Controls, GamepadButton, InputDevice, InputFrame, Key, MouseButton, _InputDevices
from engine.raycast import Ray
from engine.scene import _view_projection
from tests.verify_picking import replay


class PickingTests(TestCase):
    def test_projection_matches_draw_matrix_for_both_lenses_and_scaled_parent(self) -> None:
        level = engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(COURSE.parent))
        camera = level.camera
        mount = Transform(position=Position(x=8,y=-3,z=4), rotation_y_degrees=41, scale=Scale(x=2,y=3,z=1))
        camera.reparent(mount)
        camera.roll_degrees = 23
        size = Bounds(width=0.02,height=0.02,depth=0.02)
        center = camera.to_world(Position(x=0.48,y=-0.7,z=4))
        solid = level.collision.register(Wall(center=center, bounds=size))
        for lens in (engine.Perspective(), engine.Orthographic(view_height=3.8)):
            camera.projection = lens
            for pixels in ((900,600), (1800,1200), (1400,1000)):
                with self.subTest(lens=lens, pixels=pixels):
                    view = engine.Viewport(window_size=(900,600), drawable_size=pixels)
                    level.viewport = view
                    m = _view_projection(view.aspect, camera.matrix(), lens)
                    x,y,_,w = (m[i]*center.x+m[4+i]*center.y+m[8+i]*center.z+m[12+i] for i in range(4))
                    point = engine.PointerPosition(x=450*(1+x/w), y=300*(1-y/w))
                    hit = level.pick_at(point)
                    assert hit is not None
                    self.assertIs(hit.registration, solid)
                    self.assertIsNone(hit.entity)
                    self.assertLess((center-hit.position).length(), 0.018)
        self.assertIsNone(level.pick_at(engine.PointerPosition(x=900,y=200)))
        self.assertIsNone(level.pick_at(engine.PointerPosition(x=100,y=-1)))

    def test_duplicate_shape_keeps_registration_owner_distance_and_layer(self) -> None:
        level = engine.load_scene(COURSE)
        original = level.part_collider("left_gate", "bar")
        duplicate = level.collision.register(original.collider, layer=2)
        ray = Ray(origin=Position(x=-1.55,y=1.05,z=-2), direction=Position(z=1))
        first, second = level.pick(ray), level.pick(ray, layers=2)
        assert first is not None and second is not None
        self.assertIs(first.registration, original)
        self.assertIs(second.registration, duplicate)
        self.assertEqual((first.entity, first.part, first.collider_name), (level.scene.entity("left_gate"),"Bar","bar"))
        self.assertIsNone(second.entity)
        self.assertEqual((first.position, first.normal, first.distance), (second.position, second.normal, second.distance))
        self.assertIsNone(level.pick(ray, max_distance=0.5))
        self.assertIsNone(level.pick(ray, layers=4))
        log: list[str] = []
        tracker = engine.FocusTracker(on_enter=lambda h: log.append("enter"), on_leave=lambda h: log.append("leave"))
        tracker.update(first)
        level.assets.reload("barrier.glb")
        tracker.update(level.pick(ray))
        self.assertEqual(log, ["enter"])
        assert first.entity is not None
        level.scene.remove(first.entity)
        self.assertEqual(log, ["enter", "leave"])
        tracker.update(first)
        self.assertIsNone(tracker.current)
        tracker.update(level.pick(ray))
        assert tracker.hit is not None
        self.assertIs(tracker.hit.registration, duplicate)
        level.collision.remove(duplicate)
        self.assertIsNone(tracker.hit)

    def test_automatic_focus_loss_and_level_switch_clear_before_callbacks(self) -> None:
        level = engine.load_scene(COURSE)
        manager = engine.SceneManager(level)
        controls = Controls()
        level.camera.position = Position(x=-1.55,y=1.05,z=-6)
        tracker = level.track_focus(controls)
        ticks: list[bool] = []
        events: list[str] = []
        tracker.on_enter = lambda h: events.append("enter")
        tracker.on_leave = lambda h: events.append("leave")
        def update(seconds: float) -> None:
            ticks.append(tracker.current is not None)
            if len(ticks) == 3:
                manager.switch_to(engine.Scene())
                self.assertIsNone(tracker.current)
        level.scene.on_update = update
        engine.run_headless(scene=manager, ticks=5, inputs=lambda i: InputFrame(focused=i != 1))
        self.assertEqual(ticks, [True, False, True])
        self.assertEqual(events, ["enter", "leave", "enter", "leave"])

    def test_record_quick_click_without_prior_motion_and_binding_changes(self) -> None:
        controls = Controls()
        actions = ActionMap({Action.TOGGLE: (Key.E,MouseButton.LEFT,GamepadButton.SOUTH)}, controls=controls)
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_GetWindowFlags.return_value = sdl.WINDOW_INPUT_FOCUS
        devices = _InputDevices(api, _handles.Window(1), controls)
        self.addCleanup(devices.close)
        for kind in (sdl.EVENT_MOUSE_BUTTON_DOWN, sdl.EVENT_MOUSE_BUTTON_UP):
            event = sdl.Event(type=kind)
            event.mouse_button.button = MouseButton.LEFT.value
            event.mouse_button.x, event.mouse_button.y = 156, 123
            devices.handle(event)
        recorded = InputFrame.capture(controls)
        self.assertEqual(recorded.held, frozenset())
        self.assertEqual(recorded.pointer, engine.PointerPosition(x=156,y=123))
        replayed = Controls()
        recorded.apply(replayed)
        self.assertTrue(replayed.pressed(MouseButton.LEFT))
        self.assertEqual(InputFrame.capture(replayed), recorded)
        self.assertEqual(actions.binding_label(Action.TOGGLE), "Left Mouse")
        actions.rebind(Action.TOGGLE, (MouseButton.RIGHT, Key.R))
        self.assertEqual(actions.binding_label(Action.TOGGLE), "Right Mouse")
        controls._press(Key.R)
        self.assertEqual(actions.binding_label(Action.TOGGLE), "R")
        self.assertTrue(controls.aiming_with_pointer)
        controls.active_device = InputDevice.GAMEPAD
        controls._press(Key.R)  # A key already held is not fresh input.
        self.assertIs(controls.active_device, InputDevice.GAMEPAD)
        controls._set_sticks(engine.input.Stick(x=0.5), engine.input.Stick())
        controls.active_device = InputDevice.MOUSE
        controls._set_sticks(engine.input.Stick(x=0.501), engine.input.Stick())
        self.assertIs(controls.active_device, InputDevice.MOUSE)

    def test_workshop_acceptance(self) -> None:
        self.assertEqual(len(replay(None)), 32)
