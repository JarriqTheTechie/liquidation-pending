import json
from pathlib import Path
from shutil import copyfile
from struct import pack
from tempfile import TemporaryDirectory
from typing import Any, cast
from unittest import TestCase

import engine
from engine.assets import AssetError, _chunks
from engine.example.skeletal_workshop import WalkerCourse
from engine.geometry import Position, _transform_point
from engine.scene import SceneObject


class SkinTests(TestCase):
    def test_fade_and_deformed_vertex_are_per_placement(self) -> None:
        course = WalkerCourse()
        level = course.level
        objects, _ = level.scene._resolve(level.assets)
        left, right = objects[:2]
        assert isinstance(left, SceneObject) and isinstance(right, SceneObject)
        self.assertIs(left.mesh, right.mesh)
        self.assertIsNot(left._joints[3][0], right._joints[3][0])
        vertex = next(v for v in left.mesh.vertices if v.skin and v.skin.joints[0] == 3)
        assert vertex.skin
        p = Position(x=vertex.x, y=vertex.y, z=vertex.z)
        def probe(obj: SceneObject) -> Position:
            joint, inverse = obj._joints[3]
            return joint.to_world(_transform_point(inverse, p))
        start = probe(left)
        self.assertLess((start - (Position(x=-1, z=4) + p)).length(), 1e-6)
        right_start = probe(right)
        course.left.crossfade("Walk", seconds=.5, loop=True)
        self.assertEqual(probe(left), start)
        level.scene._advance_animations(.25)
        self.assertAlmostEqual(abs(course.left.part("LeftArm").roll_degrees), 26, places=4)
        self.assertGreater((probe(left)-start).length(), .05)
        self.assertEqual(probe(right), right_start)
        before = probe(left)
        course.left.crossfade("Idle", seconds=.1, loop=True)
        self.assertLess((probe(left)-before).length(), 1e-6)
        level.scene._advance_animations(.1)
        self.assertLess((probe(left)-start).length(), 1e-6)

    def test_invalid_reload_preserves_working_skin_and_player(self) -> None:
        course = WalkerCourse()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "walker.glb"
            copyfile(course.level.assets.root / path.name, path)
            assets = engine.AssetDirectory(directory)
            scene = engine.Scene([engine.Model(path.name)])
            actor = scene.model(scene.entities[0], assets)
            player = actor.play("Walk")
            old = assets._model(path.name)
            raw, binary = _chunks(path.read_bytes())
            doc = cast(dict[str, Any], raw)
            doc["skins"][0]["joints"][0] = 999
            meta = json.dumps(doc).encode()
            meta += b" " * (-len(meta)%4)
            data = bytes(binary) + bytes(-len(binary)%4)
            parts = pack("<I4s", len(meta), b"JSON") + meta + pack("<I4s", len(data), b"BIN\0") + data
            path.write_bytes(pack("<4sII", b"glTF", 2, 12+len(parts))+parts)
            with self.assertRaisesRegex(AssetError, "joint nodes"):
                assets.reload(path.name)
            self.assertIs(assets._model(path.name), old)
            scene._advance_animations(.25)
            self.assertAlmostEqual(player.time, .25)
