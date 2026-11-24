from collections.abc import Sequence
from contextlib import ExitStack, redirect_stderr
from copy import deepcopy
from io import StringIO
import json
from math import cos, radians, sin, sqrt
from pathlib import Path
from shutil import copytree
from struct import pack
from tempfile import TemporaryDirectory
from threading import Event
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, patch
import zlib

import engine
from engine import _gpu_types as t, _handles as h, _mesh, sdl
from engine._runtime import _Loop
from engine.assets import AssetError, _chunks
from engine.example.model_workshop import COURSE
from engine.collision import Bounds, BoxCollider, Wall
from engine.geometry import Color, Position, Scale
from engine.raycast import Ray
from engine.scene import SceneObject, _GeometryScene
from engine.validate_scene import main
from tests.verify_models import replay


class ModelFixture(TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.assets = engine.AssetDirectory(copytree(COURSE.parent / "gates", root / "gates"))
        self.path = self.assets.root / "barrier.glb"
        self.scene = root / "course.json"
        self.scene.write_bytes(COURSE.read_bytes())
        doc, binary = _chunks(self.path.read_bytes())
        self.doc: dict[str, Any] = dict(doc)
        self.binary = bytes(binary)

    def omit_workshop_colliders(self) -> None:
        # These importer fixtures intentionally replace or duplicate the prefab's named Bar.
        prefab = self.assets.root / "barrier.prefab.json"
        definition = json.loads(prefab.read_bytes())
        del definition["colliders"]
        prefab.write_text(json.dumps(definition), encoding="utf-8")

    def write(self) -> None:
        self.doc["buffers"][0]["byteLength"] = len(self.binary)
        meta = json.dumps(self.doc).encode()
        meta += b" " * (-len(meta) % 4)
        blob = self.binary + bytes(-len(self.binary) % 4)
        self.path.write_bytes(pack("<4sII", b"glTF", 2, 28 + len(meta) + len(blob))
                              + pack("<I4s", len(meta), b"JSON") + meta
                              + pack("<I4s", len(blob), b"BIN\0") + blob)


class ModelImportTests(ModelFixture):
    def test_gates_and_same_descriptor_have_independent_poses(self) -> None:
        self.assertEqual(len(replay(None)), 128)
        model = engine.Model("barrier.glb")
        scene = engine.Scene([model, model])
        first, second = (scene.model(entity, self.assets) for entity in scene.entities)
        first.part("Hinge").roll_degrees = 45
        self.assertEqual(second.part("Hinge").roll_degrees, 0)
        objects, _ = scene._resolve(self.assets)
        draws = [obj for obj in objects if isinstance(obj, SceneObject)]
        self.assertEqual(len(draws), 6)
        self.assertIs(draws[2].mesh, draws[5].mesh)
        self.assertIs(draws[2].texture, draws[5].texture)
        self.assertEqual(draws[0].mesh.vertices[0].color, Color(.22, .49, .69))
        self.assertEqual(draws[1].mesh.vertices[0].color, Color(.62, .7, .74))
        image = draws[2].texture
        assert image is not None
        self.assertEqual((image.width, image.height), (64, 16))
        self.assertEqual(image.rgba[:4], bytes((245, 183, 38, 255)))
        self.assertIn(bytes((37, 42, 49, 255)), image.rgba)

    def test_selected_scene_quaternion_and_column_major_matrix_convert_the_same_way(self) -> None:
        self.doc["nodes"].append({"name": "Unused", "mesh": 0})
        self.doc["scenes"].insert(0, {"nodes": [4]})
        self.doc["scene"] = 1
        hinge = self.doc["nodes"][2]
        hinge.update(translation=[2, 3, 4], rotation=[0, sqrt(.5), 0, sqrt(.5)], scale=[2, 3, 4])
        self.write()
        def positions() -> list[Position]:
            level = engine.load_scene(self.scene)
            model = level.model("left_gate")
            self.assertNotIn("Unused", model.part_names)
            pose = model.part("Hinge")
            return [pose.to_world(p) for p in (Position(), Position(x=1), Position(y=1), Position(z=1))]
        expected = [Position(x=.45, y=3, z=-4), Position(x=.45, y=3, z=-2),
                    Position(x=.45, y=6, z=-4), Position(x=-3.55, y=3, z=-4)]
        trs = positions()
        for key in ("translation", "rotation", "scale"):
            del hinge[key]
        del self.doc["animations"]  # glTF permits matrices on static nodes only.
        hinge["matrix"] = [0,0,-2,0, 0,3,0,0, 4,0,0,0, 2,3,4,1]
        self.write()
        for pose in (trs, positions()):
            for actual, target in zip(pose, expected, strict=True):
                self.assertLess((actual-target).length(), 1e-12)

    def test_flat_mesh_cache_retains_a_combined_mesh_used_by_a_scene_object(self) -> None:
        del self.doc["animations"]
        self.doc["nodes"] = [{"mesh": 0}]
        self.write()
        combined = self.assets.mesh("barrier.glb")
        self.assets._retain({id(combined)}, set())
        self.assertIs(self.assets.mesh("barrier.glb"), combined)
        self.assets.reload("barrier.glb")
        self.assertIsNot(self.assets.mesh("barrier.glb"), combined)

    def test_repeated_mesh_nodes_share_resources_and_duplicate_names_are_diagnosed(self) -> None:
        self.omit_workshop_colliders()
        self.doc["nodes"].append({"name": "Bar", "mesh": 1})
        self.doc["nodes"][0]["children"].append(4)
        self.write()
        level = engine.load_scene(self.scene)
        with self.assertRaisesRegex(ValueError, "ambiguous model part 'Bar'"):
            level.model("left_gate").part("Bar")
        objects, _ = level.scene._resolve(level.assets)
        bar, copy = objects[2], objects[3]
        assert isinstance(bar, SceneObject) and isinstance(copy, SceneObject)
        self.assertIs(bar.mesh, copy.mesh)
        self.assertIs(bar.texture, copy.texture)
        self.assertIsNot(bar.transform, copy.transform)

    def test_opaque_embedded_image_ignores_alpha(self) -> None:
        def chunk(tag: bytes, data: bytes) -> bytes:
            return pack(">I", len(data)) + tag + data + pack(">I", zlib.crc32(tag + data))
        png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", pack(">2I5B", 1, 1, 8, 6, 0, 0, 0)) +
               chunk(b"IDAT", zlib.compress(bytes((0, 127, 64, 32, 0)))) + chunk(b"IEND", b""))
        self.binary += bytes(-len(self.binary) % 4)
        view = self.doc["bufferViews"][self.doc["images"][0]["bufferView"]]
        view.update(byteOffset=len(self.binary), byteLength=len(png))
        self.binary += png
        self.write()
        level = engine.load_scene(self.scene)
        objects, _ = level.scene._resolve(level.assets)
        bar = objects[2]
        assert isinstance(bar, SceneObject) and bar.texture is not None
        self.assertEqual(bar.texture.rgba, bytes((127,64,32,255)))

    def test_validator_and_run_preflight_report_invalid_child_material_and_texture(self) -> None:
        initial = json.dumps(self.doc)
        for label in ("child", "materials", "textures", "images", "cycle"):
            with self.subTest(label=label):
                self.doc = json.loads(initial)
                part = "Bar"
                if label == "child":
                    self.doc["nodes"][2]["children"] = [123]
                    part = "Hinge"
                elif label == "materials":
                    self.doc["meshes"][1]["primitives"][0]["material"] = 123
                elif label == "textures":
                    self.doc["materials"][2]["pbrMetallicRoughness"]["baseColorTexture"]["index"] = 123
                elif label == "images":
                    self.doc["textures"][0]["source"] = 123
                else:
                    self.doc["nodes"][0]["children"] = [1]
                    self.doc["nodes"][3]["children"] = [2]
                    part = "Hinge"
                self.write()
                messages = StringIO()
                with redirect_stderr(messages):
                    self.assertEqual(main([str(self.scene)]), 1)
                for text in (str(self.scene), "left_gate", "barrier.glb", part, label):
                    self.assertIn(text, messages.getvalue())
        scene = engine.Scene()
        scene.add(engine.Model("barrier.glb"), name="gate")
        with patch("engine.scene._run_window") as window, self.assertRaisesRegex(AssetError, "placement 'gate'"):
            engine.run(scene=scene, asset_dir=self.assets)
        window.assert_not_called()

    def test_distinct_samplers_share_an_embedded_image(self) -> None:
        self.doc["samplers"] = [{"wrapS": 33648, "wrapT": 33071, "magFilter": 9728, "minFilter": 9984}]
        self.doc["textures"].append({"source": 0, "sampler": 0})
        self.doc["materials"].append({"pbrMetallicRoughness": {"baseColorTexture": {"index": 1}}})
        primitives = self.doc["meshes"][1]["primitives"]
        primitives.append({**primitives[0], "material": 3})
        self.write()
        level = engine.load_scene(self.scene)
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_CreateGPUSampler.side_effect = [h.Sampler(i) for i in (1, 2, 3)]
        with ExitStack() as resources:
            resources.enter_context(patch.object(_mesh, "create_pipeline", return_value=h.Pipeline(1)))
            resources.enter_context(patch.object(_mesh, "upload_buffer", return_value=t.BufferBinding(buffer=h.Buffer(1))))
            upload = resources.enter_context(patch.object(_mesh, "upload_texture", return_value=h.Texture(7)))
            renderer = _GeometryScene(api, h.Device(1), h.Window(1), resources, objects=(), camera=level.camera,
                                      manager=engine.SceneManager(level), assets=level.assets)
            self.assertEqual(upload.call_count, 2)  # White fallback and one shared PNG.
            first, second = renderer.draws[2], renderer.draws[3]
            self.assertIs(first[0].texture, second[0].texture)
            self.assertNotEqual(first[2].sampler.value, second[2].sampler.value)
            info = api.SDL_CreateGPUSampler.call_args.args[1]
            self.assertEqual((info.address_mode_u, info.address_mode_v, info.min_filter, info.mag_filter), (1,2,0,0))
        self.assertEqual(api.SDL_ReleaseGPUSampler.call_count, 3)

    def test_deep_transform_only_ancestors_reach_the_rendered_leaf(self) -> None:
        self.omit_workshop_colliders()
        count = 1050
        self.doc["nodes"] = [{"translation": [0,1,0], "children": [i+1]} for i in range(count)]
        self.doc["nodes"].append({"mesh": 0, "name": "Leaf"})
        self.write()
        level = engine.load_scene(self.scene)
        leaf = level.model("left_gate").part("Leaf")
        self.assertEqual(leaf.matrix()[13], count)
        self.assertTrue(leaf.world_visible)

    def test_reload_preserves_pose_and_failed_new_layout_rolls_back(self) -> None:
        level = engine.load_scene(self.scene)
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_CreateGPUSampler.return_value = h.Sampler(1)
        with ExitStack() as resources:
            resources.enter_context(patch.object(_mesh, "create_pipeline", return_value=h.Pipeline(1)))
            buffer = resources.enter_context(patch.object(_mesh, "upload_buffer", return_value=t.BufferBinding(buffer=h.Buffer(1))))
            resources.enter_context(patch.object(_mesh, "upload_texture", return_value=h.Texture(1)))
            renderer = _GeometryScene(api, h.Device(1), h.Window(1), resources, objects=(), camera=level.camera,
                                      manager=engine.SceneManager(level), assets=level.assets)
            hinge = level.model("left_gate").part("Hinge")
            collider = level.part_collider("left_gate", "bar").collider
            assert isinstance(collider, BoxCollider)
            old_bar = collider.transform.parent
            player = level.model("left_gate").play("Open")
            player.seek(0.25)
            roll = hinge.roll_degrees
            self.doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"] = [1,0,0,1]
            self.write()
            level.assets.reload("barrier.glb")
            self.assertIs(level.model("left_gate").part("Hinge"), hinge)
            self.assertIs(level.model("left_gate").playback, player)
            self.assertEqual((hinge.roll_degrees, player.time), (roll, 0.25))
            self.assertEqual(renderer.draws[0][0].mesh.vertices[0].color, Color(1,0,0))
            good = renderer.draws
            self.doc["nodes"][2]["name"] = "Pivot"
            self.write()
            buffer.side_effect = RuntimeError("failed transfer")
            with self.assertRaisesRegex(RuntimeError, "failed transfer"):
                level.assets.reload("barrier.glb")
            self.assertIs(renderer.draws, good)
            self.assertIs(collider.transform.parent, old_bar)
            self.assertIs(level.model("left_gate").part("Hinge"), hinge)
            buffer.side_effect = None
            level.assets.reload("barrier.glb")
            self.assertEqual(level.model("left_gate").part("Pivot").roll_degrees, 0)
            self.assertIsNot(collider.transform.parent, old_bar)
            self.assertIs(collider.transform.parent, renderer.draws[2][0].transform)
            good = renderer.draws
            self.doc["nodes"][1]["name"] = "Bar"
            self.write()
            with self.assertRaisesRegex(AssetError, "left_gate.*barrier.glb.*ambiguous.*Bar"):
                level.assets.reload("barrier.glb")
            self.assertIs(renderer.draws, good)
            self.assertIs(collider.transform.parent, level.model("left_gate").part("Bar"))


class PartColliderTests(ModelFixture):
    def test_authored_boxes_and_runtime_boxes_round_trip_in_query_order(self) -> None:
        level = engine.SceneFile(scene=engine.Scene(), assets=self.assets)
        level.place_prefab("barrier.prefab.json", name="gate")
        prefab_bar = level.part_collider("gate", "bar")
        size = Bounds(width=1, height=2, depth=3)
        ordinary = level.collision.register(Wall(center=Position(x=10), bounds=size))
        level.scene.add(engine.Model("barrier.glb"), name="spare")
        offset = Position(x=0.25, z=0.5)
        custom = level.attach_box("spare", "Bar", bounds=size, center=offset, layer=4)
        # Register on the first placement again after the spare. Save must preserve this order.
        latch = level.attach_box("gate", "Bar", name="latch", bounds=size, center=offset, layer=8)
        self.assertEqual(level.collision.registrations, (prefab_bar, ordinary, custom, latch))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            level.attach_box("gate", "Bar", name="latch", bounds=size)
        saved = self.scene.with_name("saved.json")
        engine.save_scene(saved, level)
        doc = json.loads(saved.read_bytes())
        self.assertEqual(doc["version"], 5)
        self.assertEqual(set(doc["models"][0]["part_colliders"]), {"latch"})
        self.assertEqual(doc["colliders"][0], {"instance": "gate", "collider": "bar"})
        loaded = engine.load_scene(saved)
        a, b, c, d = loaded.collision.registrations
        self.assertIs(a, loaded.part_collider("gate", "bar"))
        self.assertEqual(b.collider, ordinary.collider)
        self.assertIs(c, loaded.part_collider("spare", "Bar"))
        self.assertIs(d, loaded.part_collider("gate", "latch"))
        box = c.collider
        assert isinstance(box, BoxCollider)
        self.assertEqual((box.bounds, box.center, c.layer), (size, offset, 4))
        self.assertIs(box.transform.parent, loaded.model("spare").part("Bar"))
        before = box.transform.to_world(offset)
        loaded.model("spare").play("Open").seek(0.5)
        now = box.transform.to_world(offset)
        self.assertGreater((now-before).length(), 0.5)
        self.assertEqual(loaded.collision.overlap_all(size, at=now, layers=4), (c,))
        loaded.collision.remove(a)
        loaded.collision.remove(d)
        engine.save_scene(saved, loaded)
        reopened = engine.load_scene(saved)
        self.assertEqual(len(reopened.collision.registrations), 2)
        for name in ("bar", "latch"):
            with self.assertRaises(KeyError):
                reopened.part_collider("gate", name)
        reopened.scene.replace([])
        self.assertEqual([r.collider for r in reopened.collision.registrations], [ordinary.collider])

    def test_headless_shared_asset_reload_is_atomic_across_levels(self) -> None:
        left = engine.SceneFile(scene=engine.Scene(), assets=self.assets)
        other = engine.SceneFile(scene=engine.Scene(), assets=self.assets)
        left.place_prefab("barrier.prefab.json", name="gate")
        other.scene.add(engine.Model("barrier.glb"), name="second")
        frame_box = other.attach_box("second", "Frame", bounds=Bounds(width=1, height=1, depth=1))
        gate = left.model("gate")
        member = left.part_collider("gate", "bar")
        bar = member.collider
        assert isinstance(bar, BoxCollider)
        ray = Ray(origin=Position(y=1.05,z=-2), direction=Position(z=1))
        hit = left.collision.raycast(ray, max_distance=4)
        assert hit is not None
        self.assertIs(hit.collider, bar)
        self.doc["nodes"][3]["translation"][1] = 2
        self.doc["nodes"][1]["name"] = "Column"
        self.write()
        with self.assertRaisesRegex(AssetError, "second.*barrier.glb.*missing.*Frame"):
            self.assets.reload("barrier.glb")
        self.assertIs(left.model("gate"), gate)
        self.assertIs(bar.transform.parent, gate.part("Bar"))
        self.assertIsNotNone(left.collision.raycast(ray, max_distance=4))
        other.collision.remove(frame_box)
        self.assets.reload("barrier.glb")
        self.assertIsNot(left.model("gate"), gate)
        self.assertIs(left.part_collider("gate", "bar"), member)
        self.assertIs(member.collider, bar)
        self.assertIs(bar.transform.parent, left.model("gate").part("Bar"))
        self.assertIsNone(left.collision.raycast(ray, max_distance=4))

    def test_two_collision_worlds_on_one_scene_follow_the_same_new_pose(self) -> None:
        scene = engine.Scene()
        scene.add(engine.Model("barrier.glb"), name="gate")
        levels = [engine.SceneFile(scene=scene, assets=self.assets) for _ in range(2)]
        size = Bounds(width=1, height=1, depth=1)
        boxes = [level.attach_box("gate", "Bar", bounds=size).collider for level in levels]
        old = levels[0].model("gate").part("Bar")
        self.doc["nodes"][2]["translation"][1] = 2
        self.write()
        self.assets.reload("barrier.glb")
        new = levels[0].model("gate").part("Bar")
        self.assertIsNot(new, old)
        for box in boxes:
            assert isinstance(box, BoxCollider)
            self.assertIs(box.transform.parent, new)

    def test_invalid_prefab_unwinds_every_registration_and_can_retry(self) -> None:
        prefab = self.assets.root / "barrier.prefab.json"
        definition = json.loads(prefab.read_bytes())
        definition["marker"] = True
        definition["trigger"] = {"bounds": {"width": 1, "height": 2, "depth": 3}}
        definition["colliders"]["broken"] = {**definition["colliders"]["bar"], "part": "Absent"}
        prefab.write_text(json.dumps(definition), encoding="utf-8")
        level = engine.SceneFile(scene=engine.Scene(), assets=self.assets)
        with self.assertRaisesRegex(ValueError, "gate.*barrier.prefab.json.*broken.*barrier.glb.*Absent"):
            level.place_prefab(prefab.name, name="gate")
        self.assertEqual((level.scene.entities, level.markers, level.collision.registrations), ((), {}, ()))
        del definition["colliders"]["broken"]
        prefab.write_text(json.dumps(definition), encoding="utf-8")
        gate = level.place_prefab(prefab.name, name="gate")
        self.assertEqual(len(level.collision.registrations), 2)
        level.scene.remove(gate.entity)
        self.assertEqual(level.collision.registrations, ())


class ModelAnimationTests(ModelFixture):
    def accessor(self, shape: str, rows: Sequence[tuple[float, ...]]) -> int:
        self.binary += bytes(-len(self.binary) % 4)
        data = b"".join(pack("<" + "f"*len(row), *row) for row in rows)
        views = self.doc["bufferViews"]
        views.append({"buffer": 0, "byteOffset": len(self.binary), "byteLength": len(data)})
        self.binary += data
        accessors = self.doc["accessors"]
        spec: dict[str, Any] = dict(type=shape, count=len(rows), componentType=5126, bufferView=len(views)-1)
        if shape == "SCALAR":
            spec.update(min=[rows[0][0]], max=[rows[-1][0]])
        accessors.append(spec)
        return len(accessors)-1

    def test_track_times_basis_short_arc_and_clip_switch(self) -> None:
        animation = self.doc["animations"][0]
        # DFS visits the hinge before the frame, so source node indices differ from runtime slots.
        self.doc["nodes"][0]["children"].reverse()
        angle = radians(80)
        turns = [(0, sin(angle), 0, cos(angle)), (0, -sin(angle), 0, cos(angle))]
        animation["samplers"] = [
            dict(input=self.accessor("SCALAR", [(0,), (1,)]), output=self.accessor("VEC4", turns)),
            dict(input=self.accessor("SCALAR", [(0.25,), (0.75,)]),
                 output=self.accessor("VEC3", [(1,2,3), (3,6,9)])),
            dict(input=self.accessor("SCALAR", [(0,), (0.5,)]), interpolation="STEP",
                 output=self.accessor("VEC3", [(2,1,1), (-2,1,1)])),
        ]
        animation["channels"] = [dict(sampler=i, target=dict(node=2, path=path))
                                 for i, path in enumerate(("rotation", "translation", "scale"))]
        self.doc["animations"].append(dict(name="Park",
            channels=[dict(sampler=0, target=dict(node=3, path="translation"))],
            samplers=[dict(input=self.accessor("SCALAR", [(0,)]), output=self.accessor("VEC3", [(3,0,0)]))]))
        self.write()
        level = engine.load_scene(self.scene)
        gate = level.model("left_gate")
        hinge, bar = gate.part("Hinge"), gate.part("Bar")
        original = (hinge.position, hinge.scale, hinge.rotation_y_degrees)
        bar.roll_degrees = 23
        self.assertEqual(gate.clip_names, ("Open", "Park"))
        player = gate.play("Open")
        self.assertEqual(hinge.position, Position(x=1,y=2,z=-3))
        player.seek(0.25)
        self.assertAlmostEqual(hinge.rotation_y_degrees, -170, places=4)
        self.assertEqual(hinge.scale, Scale(x=2))
        player.seek(0.5)
        self.assertEqual(hinge.position, Position(x=2,y=4,z=-6))
        self.assertEqual(hinge.scale, Scale(x=-2))
        self.assertAlmostEqual(abs(hinge.rotation_y_degrees), 180)
        player.seek(1)
        self.assertEqual(hinge.position, Position(x=3,y=6,z=-9))
        self.assertIs(gate.play("Park", loop=True), player)
        self.assertEqual((player.name, player.duration, player.playing), ("Park", 0, False))
        player.update(2)
        self.assertEqual((hinge.position, hinge.scale, hinge.rotation_y_degrees), original)
        self.assertEqual((bar.position, bar.roll_degrees), (Position(x=3), 23))
        self.assertIsNone(level.model("right_gate").playback)

    def test_scene_clock_pause_step_reverse_loop_and_scene_switch(self) -> None:
        level = engine.load_scene(self.scene, required_clips=[("left_gate", "Open"), ("right_gate", "Open")])
        left, right = (level.model(name) for name in ("left_gate", "right_gate"))
        self.assertIsNone(left.playback)
        player, other = left.play("Open", loop=True), right.play("Open")
        other.seek(0.375)
        other.pause()
        manager = engine.SceneManager(level)
        simulation = engine.Simulation()
        frames: list[float] = []
        level.scene.on_update = lambda dt: frames.append(player.time)
        loop = _Loop(manager, None, None, engine.FixedStep(hz=8), simulation, Event())
        loop.frame(0.125)
        self.assertEqual(frames, [0.125])
        player.reverse()
        simulation.pause()
        loop.frame(0.125)
        self.assertEqual(frames, [0.125])
        simulation.step()
        loop.frame(0.125)
        self.assertEqual(frames[-1], 0)
        simulation.step()
        loop.frame(0.125)
        self.assertEqual(frames[-1], 0.375)
        self.assertEqual(other.time, 0.375)
        self.assertFalse(other.playing)
        manager.switch_to(engine.Scene())
        simulation.step()
        loop.frame(0.125)
        self.assertEqual(len(frames), 3)
        self.assertEqual(player.time, 0.375)
        manager.switch_to(level)
        simulation.step()
        loop.frame(0.125)
        self.assertEqual(frames[-1], 0.25)
        loop.close()

    def test_anonymous_identity_node_keeps_its_animated_draw_binding(self) -> None:
        self.omit_workshop_colliders()
        self.doc["nodes"] = [{"mesh": 0}, {"name": "OtherScene"}]
        self.doc["scenes"] = [{"nodes": [0]}, {"nodes": [1]}]
        animation = self.doc["animations"][0]
        animation["channels"][0]["target"]["node"] = 0
        animation["channels"].append(dict(sampler=1, target=dict(node=1, path="translation")))
        animation["samplers"].append(dict(input=self.accessor("SCALAR", [(1,)]),
                                          output=self.accessor("VEC3", [(1,2,3)])))
        self.write()
        with self.assertRaisesRegex(AssetError, "use Model"):
            self.assets.mesh("barrier.glb")
        level = engine.load_scene(self.scene)
        gate = level.model("left_gate")
        self.assertEqual(gate.part_names, ())
        player = gate.play("Open")
        self.assertEqual(player.duration, 1)
        objects, _ = level.scene._resolve(level.assets)
        first = objects[0]
        assert isinstance(first, SceneObject) and first.transform is not None
        player.seek(0.5)
        raised = first.transform.matrix()
        self.assertAlmostEqual(first.transform.roll_degrees, 72, places=4)
        player.seek(1)
        self.assertEqual(first.transform.matrix(), raised)

    def test_quantized_quaternions(self) -> None:
        output = self.doc["accessors"][self.doc["animations"][0]["samplers"][0]["output"]]
        view = self.doc["bufferViews"][output["bufferView"]]
        for component, code, maximum in ((5120,"b",127), (5121,"B",255), (5122,"h",32767), (5123,"H",65535)):
            with self.subTest(component=component):
                output.update(componentType=component, normalized=True)
                value = round(sqrt(0.5) * maximum)
                data = pack("<" + code*8, 0,0,0,maximum, 0,value,0,value)
                view.update(byteOffset=len(self.binary), byteLength=len(data))
                self.binary += data
                self.write()
                gate = engine.load_scene(self.scene).model("left_gate")
                gate.play("Open").seek(0.25)
                self.assertAlmostEqual(gate.part("Hinge").rotation_y_degrees, -45)

    def test_missing_and_ambiguous_clips_and_unnamed_fallback(self) -> None:
        self.doc["animations"].append(deepcopy(self.doc["animations"][0]))
        del self.doc["animations"][1]["name"]
        self.write()
        level = engine.load_scene(self.scene, required_clips=[("right_gate", "animation[1]")])
        self.assertEqual(level.model("right_gate").clip_names, ("Open", "animation[1]"))
        self.doc["animations"][1]["name"] = "Open"
        self.write()
        for name, diagnosis in (("Open", "ambiguous"), ("Typo", "missing")):
            with self.subTest(name=name), redirect_stderr(StringIO()) as message:
                self.assertEqual(main([str(self.scene), "--require-clip", "right_gate", name]), 1)
                for context in (str(self.scene), "right_gate", "barrier.glb", name, diagnosis):
                    self.assertIn(context, message.getvalue())

    def test_invalid_tracks_report_scene_placement_clip_and_channel(self) -> None:
        original = deepcopy(self.doc)
        for problem, diagnosis in (
            ("input", "accessors[999]"), ("node", "nodes[999]"), ("sampler", "samplers[99]"),
            ("weights", "unsupported animation target"), ("mode", "CUBICSPLINE"), ("duplicate", "duplicate"),
            ("count", "one output value"), ("shape", "accessor layout"), ("unit", "unit XYZW"),
            ("infinite", "finite"), ("unordered", "strictly increasing"), ("scale", "pass through zero"),
        ):
            with self.subTest(problem=problem):
                self.doc = deepcopy(original)
                animation = self.doc["animations"][0]
                sampler, channel = animation["samplers"][0], animation["channels"][0]
                if problem == "input":
                    sampler["input"] = 999
                elif problem == "node":
                    channel["target"]["node"] = 999
                elif problem == "sampler":
                    channel["sampler"] = 99
                elif problem == "weights":
                    channel["target"]["path"] = "weights"
                elif problem == "mode":
                    sampler["interpolation"] = "CUBICSPLINE"
                elif problem == "duplicate":
                    animation["channels"].append(channel)
                elif problem == "count":
                    self.doc["accessors"][sampler["output"]]["count"] = 1
                elif problem == "shape":
                    sampler["output"] = sampler["input"]
                elif problem == "unit":
                    sampler["output"] = self.accessor("VEC4", [(0,0,0,1), (0,0,0,2)])
                elif problem == "infinite":
                    sampler["output"] = self.accessor("VEC4", [(0,0,0,1), (0,0,float("inf"),0)])
                elif problem == "unordered":
                    sampler["input"] = self.accessor("SCALAR", [(0.5,), (0.25,)])
                else:
                    channel["target"]["path"] = "scale"
                    sampler["output"] = self.accessor("VEC3", [(1,1,1), (1,-1,1)])
                self.write()
                with self.assertRaises(ValueError) as raised:
                    engine.load_scene(self.scene)
                for context in (str(self.scene), "left_gate", "barrier.glb", "Open", "channels[", diagnosis):
                    self.assertIn(context, str(raised.exception))
