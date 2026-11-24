from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.collision import Bounds, BoxCollider
from engine.example.click_to_move import COURSE
from engine.geometry import Position, Scale, Transform
from engine.input import Button, Controls, InputFrame, Key, MouseButton, PointerPosition
from engine.raycast import Ray
from tests.verify_inspector import replay_headless


class InspectorTests(TestCase):
    def test_workshop_input_save_reload_and_rebaked_route(self) -> None:
        with TemporaryDirectory() as folder:
            replay_headless(Path(folder)/"working.json")

    def test_perspective_drag_parent_scale_cancel_exact_fields_and_mesh_undo(self) -> None:
        level = engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(COURSE.parent.parent),
                                 camera=engine.Camera(position=Position(y=3,z=-6),pitch_degrees=-20))
        mount = Transform(rotation_y_degrees=-25, scale=Scale(x=2,y=1,z=.8))
        root = Transform(rotation_y_degrees=50)
        root.reparent(mount)
        level.place_prefab("levels/crate.prefab.json",name="Selected",transform=root)
        level.attach_mesh_collider("Selected","Crate",name="mesh",layer=4)
        editor = engine.SceneInspector(level)
        controls = Controls()

        def point(world: Position) -> PointerPosition:
            result = level.camera.project(world, level.viewport)
            assert result is not None
            return result

        def tick(*buttons: Button, at: Position | None = None, focused: bool = True) -> None:
            InputFrame(held=frozenset(buttons), pointer=point(at) if at is not None else None,
                       focused=focused).apply(controls)
            editor.update(controls)
            controls._finish_frame()

        origin = root.to_world(Position())
        direction = root.to_world(Position(x=1)) - origin
        direction = direction.scaled(1/direction.length())
        tick(MouseButton.LEFT, at=origin)
        tick()
        self.assertIs(editor.selected,level.scene.entity("Selected"))
        handle = origin + direction.scaled(1.1)
        tick(MouseButton.LEFT, at=handle)
        tick(MouseButton.LEFT, at=handle + direction)
        self.assertLess((root.to_world(Position()) - origin - direction).length(),1e-9)
        tick(focused=False)
        self.assertLess((root.to_world(Position()) - origin).length(),1e-9)
        tick()
        # Multiple typed characters in one tick must be consumed in event order.
        order = (Key.X, Key.G, Key.DIGIT_2, Key.PERIOD, Key.DIGIT_2, Key.DIGIT_5, Key.ENTER)
        InputFrame(presses=tuple((key,frozenset()) for key in order)).apply(controls)
        editor.update(controls)
        controls._finish_frame()
        moved = root.to_world(Position())
        self.assertLess((moved - origin - direction.scaled(2.25)).length(),1e-9)

        def mesh_at(where: Position) -> bool:
            ray = Ray(origin=where+Position(y=3),direction=Position(y=-1))
            return level.collision.raycast(ray,layers=4) is not None

        self.assertTrue(mesh_at(moved))
        self.assertFalse(mesh_at(origin))
        editor.undo()
        self.assertFalse(mesh_at(moved))
        self.assertTrue(mesh_at(origin))
        editor.redo()
        self.assertTrue(mesh_at(moved))
        for key in (Key.Y,Key.R,Key.DIGIT_9,Key.DIGIT_0,Key.ENTER):
            tick(key)
        self.assertEqual(root.rotation_y_degrees,90)
        for key in (Key.X,Key.K,Key.DIGIT_0,Key.ENTER):
            tick(key)
        self.assertTrue(editor.editing)
        self.assertEqual(root.scale,Scale())
        for key in (Key.BACKSPACE,Key.DIGIT_3,Key.ENTER):
            tick(key)
        self.assertEqual(root.scale,Scale(x=3))
        for key in (Key.Z,Key.P,Key.MINUS,Key.DIGIT_1,Key.ENTER):
            tick(key)
        self.assertEqual(root.position.z,-1)

    def test_explicitly_shared_prefab_mount_splits_with_marker_and_trigger(self) -> None:
        level = engine.load_scene(COURSE)
        shared = Transform(position=Position(x=2))
        for name in ("First", "Second"):
            level.place_prefab("levels/arrival/gate.prefab.json", name=name, transform=shared)
        level.placement_transform("First").position = Position(x=3)
        for name, x in (("First",3), ("Second",2)):
            placed = level.instance(name)
            assert placed.trigger and isinstance(placed.trigger.collider, BoxCollider)
            self.assertEqual(placed.transform.position.x, x)
            self.assertIs(placed.trigger.collider.transform, placed.transform)
            self.assertIs(level.marker(name), placed.transform)
        first, second = level.instance("First"), level.instance("Second")
        level.scene.remove(first.entity)
        self.assertNotIn("First", level.markers)
        self.assertNotIn(first.trigger, level.collision)
        self.assertIs(level.marker("Second"), shared)
        self.assertIn(second.trigger, level.collision)
        # An independently reassigned marker with the same name belongs to its new owner.
        replacement = Transform(position=Position(x=8))
        level.markers["Second"] = replacement
        level.scene.remove(second.entity)
        self.assertIs(level.marker("Second"), replacement)
        self.assertNotIn(second.trigger, level.collision)

    def test_unique_collider_mount_and_independent_named_model_roots(self) -> None:
        level = engine.load_scene(COURSE)
        editor = engine.SceneInspector(level)
        position = level.camera.project(Position(x=3,z=-1),level.viewport)
        assert position
        selected = editor.select_at(position)
        assert selected
        self.assertEqual(selected.name,"East landing")
        before = level.placement_transform("West landing").position
        editor.translate_local(engine.LocalAxis.X,.25)
        self.assertEqual(level.placement_transform("West landing").position,before)
        source = level.scene.get(level.scene.entity("East landing"))
        assert isinstance(source,engine.Model)
        assert source.transform is not None
        self.assertAlmostEqual(source.transform.position.x,3.5)

        parent = Transform(position=Position(x=-10))
        shared = engine.Model("levels/crate.glb",transform=parent,rotation_y_degrees=90)
        for name in ("One","Two"):
            level.scene.add(shared,name=name)
            level.attach_box(name,"Crate",bounds=Bounds(width=1,height=.8,depth=.8),name="body")
        left = level.placement_transform("One")
        left.position = Position(z=1)
        self.assertEqual(level.model("One").part("Crate").to_world(Position()),Position(x=-10,z=1))
        self.assertEqual(level.model("Two").part("Crate").to_world(Position()),Position(x=-10))
        with TemporaryDirectory() as folder:
            saved = Path(folder)/"edited.json"
            engine.save_scene(saved,level)
            reloaded = engine.load_scene(saved)
            self.assertEqual(reloaded.model("One").part("Crate").to_world(Position()),Position(x=-10,z=1))
