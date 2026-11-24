"""Export the self-contained fir and fern GLBs. Run python -m engine.example.forest.source_assets.export_models."""

import json
import struct
from math import sqrt
from pathlib import Path
from typing import Any

from engine.geometry import MeshData

from .hero_tree import tree_parts

_HERE = Path(__file__).resolve().parent
_REPEAT = 10497
_CLAMP_TO_EDGE = 33071
_LABELS = {
    "bark": "Stem, buttress roots and branches",
    "heartwood": "Exposed heartwood",
    "needles": "Needle sprays",
}


def _tangents(geometry: MeshData) -> list[tuple[float, float, float, float]]:
    """UV-aligned tangent frames for the glTF tangent-space bark normal map."""
    vertices, indices = geometry
    tangents = [[0.0, 0.0, 0.0] for _ in vertices]
    bitangents = [[0.0, 0.0, 0.0] for _ in vertices]
    for slot in range(0, len(indices), 3):
        corner = indices[slot : slot + 3]
        a, b, c = (vertices[i] for i in corner)
        e1, e2 = (b.x - a.x, b.y - a.y, b.z - a.z), (c.x - a.x, c.y - a.y, c.z - a.z)
        u1, u2, v1, v2 = b.u - a.u, c.u - a.u, b.v - a.v, c.v - a.v
        det = u1 * v2 - v1 * u2
        if abs(det) < 1e-12:
            continue
        for j in range(3):
            tangent_component = (e1[j] * v2 - e2[j] * v1) / det
            bitangent_component = (e2[j] * u1 - e1[j] * u2) / det
            for i in corner:
                tangents[i][j] += tangent_component
                bitangents[i][j] += bitangent_component
    frames = []
    for vertex, t, bitangent in zip(vertices, tangents, bitangents, strict=True):
        assert vertex.normal is not None
        n = vertex.normal
        dot = n.x * t[0] + n.y * t[1] + n.z * t[2]
        x, y, z = t[0] - dot * n.x, t[1] - dot * n.y, t[2] - dot * n.z
        length = sqrt(x * x + y * y + z * z)
        if length < 1e-10:
            x, y, z = (
                (-n.y, n.x, 0.0) if abs(n.x) + abs(n.y) > 0.001 else (1.0, 0.0, 0.0)
            )
            length = sqrt(x * x + y * y + z * z)
        x, y, z = x / length, y / length, z / length
        orientation = (
            (n.y * z - n.z * y) * bitangent[0]
            + (n.z * x - n.x * z) * bitangent[1]
            + (n.x * y - n.y * x) * bitangent[2]
        )
        # The bark map encodes positive green toward decreasing image V.
        frames.append((x, y, z, 1.0 if orientation < 0 else -1.0))
    return frames


class _Glb:
    def __init__(self) -> None:
        self.data = bytearray()
        self.views: list[dict[str, int]] = []
        self.accessors: list[dict[str, Any]] = []
        self.meshes: list[dict[str, Any]] = []
        self.nodes: list[dict[str, Any]] = []
        self.images: list[dict[str, Any]] = []
        self.scenes: list[dict[str, Any]] = []

    def view(self, data: bytes | bytearray, **properties: int) -> int:
        self.data.extend(b"\0" * ((-len(self.data)) % 4))
        self.views.append(
            dict(
                buffer=0, byteOffset=len(self.data), byteLength=len(data), **properties
            )
        )
        self.data.extend(data)
        return len(self.views) - 1

    def accessor(
        self,
        view: int,
        count: int,
        component: int,
        shape: str,
        offset: int = 0,
        **props: Any,
    ) -> int:
        self.accessors.append(
            dict(
                bufferView=view,
                componentType=component,
                count=count,
                type=shape,
                byteOffset=offset,
                **props,
            )
        )
        return len(self.accessors) - 1

    def mesh(
        self,
        name: str,
        geometry: MeshData,
        material: int,
        *,
        normal_mapped: bool = False,
    ) -> int:
        vertices, indices = geometry
        base = struct.Struct("<8f4B")
        stride = base.size + (16 if normal_mapped else 0)
        buf = bytearray(stride * len(vertices))
        frame = _tangents(geometry) if normal_mapped else []
        for j, v in enumerate(vertices):
            n = v.normal
            assert n is not None
            base.pack_into(
                buf,
                stride * j,
                v.x,
                v.y,
                v.z,
                n.x,
                n.y,
                n.z,
                v.u,
                v.v,
                *(round(c * 255) for c in v.color),
                255,
            )
            if normal_mapped:
                struct.pack_into("<4f", buf, stride * j + 36, *frame[j])
        vview = self.view(buf, target=34962, byteStride=stride)
        coords = [(v.x, v.y, v.z) for v in vertices]
        bounds = list(zip(*coords))
        att = {
            "POSITION": self.accessor(
                vview,
                len(vertices),
                5126,
                "VEC3",
                min=[min(a) for a in bounds],
                max=[max(a) for a in bounds],
            ),
            "NORMAL": self.accessor(vview, len(vertices), 5126, "VEC3", 12),
            "TEXCOORD_0": self.accessor(vview, len(vertices), 5126, "VEC2", 24),
            "COLOR_0": self.accessor(
                vview, len(vertices), 5121, "VEC4", 32, normalized=True
            ),
        }
        if normal_mapped:
            att["TANGENT"] = self.accessor(vview, len(vertices), 5126, "VEC4", 36)
        index_view = self.view(struct.pack(f"<{len(indices)}H", *indices), target=34963)
        index_accessor = self.accessor(index_view, len(indices), 5123, "SCALAR")
        self.meshes.append(
            {
                "name": name,
                "primitives": [
                    {"attributes": att, "indices": index_accessor, "material": material}
                ],
            }
        )
        self.nodes.append({"name": name, "mesh": len(self.meshes) - 1})
        return len(self.nodes) - 1

    def write(
        self,
        destination: Path,
        files: tuple[tuple[Path, int], ...],
        materials: list[dict[str, Any]],
    ) -> None:
        wraps = list(dict.fromkeys(wrap for _, wrap in files))
        textures = []
        for index, (path, wrap) in enumerate(files):
            self.images.append(
                {
                    "name": path.stem,
                    "mimeType": "image/png",
                    "bufferView": self.view(path.read_bytes()),
                }
            )
            textures.append({"sampler": wraps.index(wrap), "source": index})
        doc = {
            "asset": {"version": "2.0", "generator": "Alderwatch source assets"},
            "scene": 0,
            "scenes": self.scenes,
            "nodes": self.nodes,
            "meshes": self.meshes,
            "materials": materials,
            "images": self.images,
            "samplers": [
                {"magFilter": 9729, "minFilter": 9987, "wrapS": wrap, "wrapT": wrap}
                for wrap in wraps
            ],
            "textures": textures,
            "accessors": self.accessors,
            "bufferViews": self.views,
            "buffers": [{"byteLength": len(self.data)}],
        }
        header = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode("utf-8")
        header += b" " * ((-len(header)) % 4)
        self.data.extend(b"\0" * ((-len(self.data)) % 4))
        total = 28 + len(header) + len(self.data)
        destination.parent.mkdir(exist_ok=True, parents=True)
        with destination.open("wb") as out:
            out.write(struct.pack("<4sIII4s", b"glTF", 2, total, len(header), b"JSON"))
            out.write(header)
            out.write(struct.pack("<I4s", len(self.data), b"BIN\0"))
            out.write(self.data)


def _leaf_material(name: str, index: int) -> dict[str, Any]:
    return {
        "name": name,
        "alphaMode": "MASK",
        "alphaCutoff": 0.42,
        "doubleSided": True,
        "pbrMetallicRoughness": {
            "baseColorTexture": {"index": index},
            "metallicFactor": 0.0,
            "roughnessFactor": 0.77,
        },
    }


def build_fir(destination: Path) -> None:
    glb = _Glb()
    for lod, label in ((0, "Hero"), (1, "Grove")):
        parts = tree_parts(lod)
        children = [
            glb.mesh(
                f"{label} | {_LABELS[kind]}",
                parts[kind],
                index,
                normal_mapped=kind == "bark",
            )
            for index, kind in enumerate(("bark", "heartwood", "needles"))
        ]
        root = len(glb.nodes)
        glb.nodes.append(
            {"name": f"Douglas-fir / {label} LOD{lod}", "children": children}
        )
        glb.scenes.append({"name": f"LOD{lod} / {label}", "nodes": [root]})
    files = (
        (_HERE / "materials/fir_bark/basecolor.png", _REPEAT),
        (_HERE / "materials/fir_bark/normal_gl.png", _REPEAT),
        (_HERE / "materials/fir_bark/roughness.png", _REPEAT),
        (_HERE / "textures/fir_spray.png", _CLAMP_TO_EDGE),
    )
    materials: list[dict[str, Any]] = [
        {
            "name": "Douglas-fir bark",
            "pbrMetallicRoughness": {
                "baseColorTexture": {"index": 0},
                "metallicFactor": 0.0,
                "roughnessFactor": 1.0,
                "metallicRoughnessTexture": {"index": 2},
            },
            "normalTexture": {"index": 1},
        },
        {
            "name": "Fractured heartwood",
            "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.89},
        },
        _leaf_material("Douglas-fir needles", 3),
    ]
    glb.write(destination, files, materials)


def build_fern(destination: Path) -> None:
    from .fern import fern_mesh

    glb = _Glb()
    root = glb.mesh("Sword fern | arching fronds", fern_mesh(), 0)
    glb.scenes.append({"name": "Sword fern", "nodes": [root]})
    glb.write(
        destination,
        ((_HERE / "textures/sword_fern.png", _CLAMP_TO_EDGE),),
        [_leaf_material("Sword fern leaflets", 0)],
    )


if __name__ == "__main__":
    build_fir(_HERE / "models/douglas_fir.glb")
    build_fern(_HERE / "models/sword_fern.glb")
