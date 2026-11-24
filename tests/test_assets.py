import json
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest import TestCase
import zlib

from engine.assets import AssetError, load_glb, load_png
from engine.geometry import Color


class GlbTests(TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "triangle.glb"
        # A two-byte index accessor and interleaved positions and byte colors.
        vertices = b"".join(pack("<3f4B", x, y, 2, 255, 128, 0, 255)
                            for x, y in ((0, 0), (1, 0), (0, 1)))
        self.binary = vertices + pack("<3H", 2, 0, 1)
        self.primitive: dict[str, object] = {"attributes": {"POSITION": 0, "COLOR_0": 1}, "indices": 2, "material": 0}
        self.primitives = [self.primitive]
        self.view = {"buffer": 0, "byteLength": len(vertices), "byteStride": 16}
        self.doc: dict[str, object] = {
            "asset": {"version": "2.0"}, "meshes": [{"primitives": self.primitives}],
            "buffers": [{"byteLength": len(self.binary)}],
            "bufferViews": [self.view, {"buffer": 0, "byteOffset": len(vertices), "byteLength": 6}],
            "accessors": [
                {"bufferView": 0, "componentType": 5126, "type": "VEC3", "count": 3,
                 "min": [0, 0, 2], "max": [1, 1, 2]},
                {"bufferView": 0, "byteOffset": 12, "componentType": 5121, "type": "VEC4",
                 "count": 3, "normalized": True},
                {"bufferView": 1, "componentType": 5123, "type": "SCALAR", "count": 3}],
            "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [0.5, 1, 1, 1]}}],
        }

    def write_model(self) -> None:
        def chunk(tag: bytes, data: bytes, padding: bytes) -> bytes:
            aligned = data + padding * (-len(data) % 4)
            return pack("<I4s", len(aligned), tag) + aligned

        chunks = chunk(b"JSON", json.dumps(self.doc).encode(), b" ") + chunk(b"BIN\0", self.binary, b"\0")
        self.path.write_bytes(pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks)

    def test_indexed_and_unindexed_primitives_share_engine_conventions(self) -> None:
        self.primitives.append({key: value for key, value in self.primitive.items() if key != "indices"})
        self.write_model()
        mesh = load_glb(self.path)
        self.assertEqual([v.z for v in mesh.vertices], [-2] * 6)
        self.assertEqual(mesh.indices, [2, 1, 0, 3, 5, 4])
        self.assertEqual(mesh.vertices[1].x, 1)
        self.assertEqual(mesh.vertices[0].color, Color(red=0.5, green=128 / 255, blue=0))

    def test_imported_normals_are_reflected_and_packed_for_the_shader(self) -> None:
        from struct import unpack_from
        views, accessors = self.doc["bufferViews"], self.doc["accessors"]
        assert isinstance(views, list) and isinstance(accessors, list)
        self.binary += bytes(-len(self.binary) % 4)
        views.append({"buffer": 0, "byteOffset": len(self.binary), "byteLength": 36})
        self.binary += pack("<3f", 0, 0, 1) * 3
        self.doc["buffers"] = [{"byteLength": len(self.binary)}]
        accessors.append({"bufferView": len(views)-1, "componentType": 5126, "type": "VEC3", "count": 3})
        self.primitive["attributes"] = {"POSITION": 0, "NORMAL": len(accessors)-1}
        self.write_model()
        self.assertEqual(unpack_from("<3f", load_glb(self.path).vertex_bytes(), 32), (0, 0, -1))

    def test_primary_uv_set_reads_interleaved_normalized_coordinates(self) -> None:
        accessors = self.doc["accessors"]
        assert isinstance(accessors, list)
        accessors.append({"bufferView": 0, "byteOffset": 12, "componentType": 5121,
                          "type": "VEC2", "count": 3, "normalized": True})
        self.primitive["attributes"] = {"POSITION": 0, "TEXCOORD_0": 3}
        self.write_model()
        for vertex in load_glb(self.path).vertices:
            self.assertEqual((vertex.u, vertex.v), (1, 128 / 255))

    def test_png_keeps_rgba_channels_and_top_to_bottom_row_order(self) -> None:
        def chunk(tag: bytes, data: bytes) -> bytes:
            return pack(">I", len(data)) + tag + data + pack(">I", zlib.crc32(tag + data))

        top = bytes([255, 0, 0, 255, 0, 255, 0, 127])
        bottom = bytes([0, 0, 255, 0, 10, 20, 30, 255])
        header = chunk(b"IHDR", pack(">2I5B", 2, 2, 8, 6, 0, 0, 0))
        rows = chunk(b"IDAT", zlib.compress(b"\0" + top + b"\0" + bottom))
        path = self.path.with_suffix(".png")
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + header + rows + chunk(b"IEND", b""))
        image = load_png(path)
        self.assertEqual((image.width, image.height), (2, 2))
        self.assertEqual(image.rgba, top + bottom)

    def test_mask_combines_factor_and_vertex_alpha(self) -> None:
        from engine.assets import _load_model
        self.doc["materials"] = [{"alphaMode": "MASK", "alphaCutoff": 0.3,
                                  "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 0.6]}}]
        raw = bytearray(self.binary)
        raw[15] = 128
        self.binary = bytes(raw)
        self.write_model()
        draw = _load_model(self.path).draws[0]
        self.assertEqual(draw.cutoff, 0.3)
        self.assertAlmostEqual(draw.mesh.vertices[0].alpha, 0.6*128/255)

    def test_short_view_and_corrupt_file_report_asset_path(self) -> None:
        self.view["byteLength"] = 16
        self.write_model()
        with self.assertRaises(AssetError) as truncated_view:
            load_glb(self.path)
        self.assertIn("POSITION", str(truncated_view.exception))
        self.assertIn(str(self.path), str(truncated_view.exception))
        self.path.write_bytes(self.path.read_bytes()[:-1])
        with self.assertRaisesRegex(AssetError, "byte length"):
            load_glb(self.path)

    def test_rejects_unapplied_transform_and_invalid_vertex_reference(self) -> None:
        self.doc["nodes"] = [{"mesh": 0, "translation": [0, 1, 0]}]
        self.write_model()
        with self.assertRaisesRegex(AssetError, "translation"):
            load_glb(self.path)
        del self.doc["nodes"]
        self.binary = self.binary[:-2] + pack("<H", 10)
        self.write_model()
        with self.assertRaisesRegex(AssetError, "vertex reference"):
            load_glb(self.path)
