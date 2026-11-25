"""Rebuild the four skinned fighters and their six standalone props. Offline dependency: Pillow."""
# mypy: disable-error-code="import-not-found"

import io
import json
import struct
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PIL import Image

from ..duel_moves import CLIPS
from .cast_costume import bones_for, character, scale_for
from .cast_mesh import Surface, V, sub, unit
from .cast_motion import IDENTITY, pose, times
from .cast_props import EQUIPMENT, prop

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent / "assets" / "models"
PAINT = HERE / "cast_paint"


def _texture(key: str) -> bytes:
    if key == "travel_cloth":
        atlas = Image.new("RGB", (1024, 512))
        for i, name in enumerate(("brocade", "haori_crest")):
            with Image.open(PAINT / f"{name}.png") as im:
                tile = im.convert("RGB").resize((512, 512), Image.Resampling.LANCZOS)
                if i == 0:
                    tile = tile.point(lambda x: min(255, round(18 + 1.48 * x)))
                atlas.paste(tile, (512 * i, 0))
        data = io.BytesIO()
        atlas.save(data, format="PNG", optimize=True)
        return data.getvalue()
    with Image.open(PAINT / f"{key}.png") as im:
        face = key in ("courier_face", "guardian_mask")
        tile = im.convert("RGB").resize(
            (1024, 1024) if face else (512, 512), Image.Resampling.LANCZOS
        )
        if not face:
            # Preserve the photographed pigment variation in shade at normal play distance.
            tile = tile.point(lambda x: min(255, round(18 + 1.48 * x)))
        out = io.BytesIO()
        tile.save(out, format="PNG", optimize=True)
        return out.getvalue()


class Glb:
    def __init__(self) -> None:
        self.data = bytearray()
        self.doc: dict[str, Any] = {
            "asset": {"version": "2.0", "generator": "Stormbell character workshop"},
            "scene": 0,
            "scenes": [{"nodes": []}],
            "nodes": [],
            "meshes": [],
            "materials": [],
            "bufferViews": [],
            "accessors": [],
            "buffers": [],
        }

    def view(self, data: bytes, target: int | None = None) -> int:
        self.data.extend(bytes(-len(self.data) % 4))
        item = {"buffer": 0, "byteOffset": len(self.data), "byteLength": len(data)}
        if target is not None:
            item["target"] = target
        self.data.extend(data)
        self.doc["bufferViews"].append(item)
        return len(self.doc["bufferViews"]) - 1

    def accessor(
        self,
        values: Sequence[Sequence[float | int]],
        fmt: str,
        kind: str,
        component: int,
        target: int | None = None,
        extent: bool = False,
    ) -> int:
        pack = struct.Struct("<" + fmt).pack
        data = b"".join(pack(*row) for row in values)
        item: dict[str, Any] = {
            "bufferView": self.view(data, target),
            "componentType": component,
            "count": len(values),
            "type": kind,
        }
        if extent:
            item["min"] = [min(col) for col in zip(*values, strict=True)]
            item["max"] = [max(col) for col in zip(*values, strict=True)]
        self.doc["accessors"].append(item)
        return len(self.doc["accessors"]) - 1

    def material(self, label: str, paint: str | None = None) -> int:
        mat: dict[str, Any] = {
            "name": label,
            "doubleSided": True,
            "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.78},
        }
        if paint:
            images = self.doc.setdefault("images", [])
            textures = self.doc.setdefault("textures", [])
            samplers = self.doc.setdefault("samplers", [])
            si = len(samplers)
            wrap = 33071 if paint in ("courier_face", "guardian_mask") else 10497
            samplers.append(
                {"minFilter": 9987, "magFilter": 9729, "wrapS": wrap, "wrapT": wrap}
            )
            images.append(
                {
                    "name": paint,
                    "mimeType": "image/png",
                    "bufferView": self.view(_texture(paint)),
                }
            )
            textures.append({"source": len(images) - 1, "sampler": si})
            mat["pbrMetallicRoughness"]["baseColorTexture"] = {
                "index": len(textures) - 1
            }
        self.doc["materials"].append(mat)
        return len(self.doc["materials"]) - 1

    def surface(
        self,
        mesh: Surface,
        label: str,
        scale: V,
        mat: int,
        bones: dict[str, int] | None,
    ) -> int:
        positions = [
            (x * scale[0], y * scale[1], -z * scale[2]) for x, y, z in mesh.positions
        ]
        normals = [
            unit((x / scale[0], y / scale[1], -z / scale[2]))
            for x, y, z in mesh.normals
        ]
        normals = [(0.0, 1.0, 0.0) if n == (0.0, 0.0, 0.0) else n for n in normals]
        attrib = {
            "POSITION": self.accessor(positions, "3f", "VEC3", 5126, 34962, True),
            "NORMAL": self.accessor(normals, "3f", "VEC3", 5126, 34962),
            "COLOR_0": self.accessor(
                [tuple(max(0, min(1, x)) for x in c) for c in mesh.colors],
                "3f",
                "VEC3",
                5126,
                34962,
            ),
        }
        if "baseColorTexture" in self.doc["materials"][mat]["pbrMetallicRoughness"]:
            attrib["TEXCOORD_0"] = self.accessor(mesh.uvs, "2f", "VEC2", 5126, 34962)
        if bones:
            joints = [
                tuple(bones[name] if weight else 0 for name, weight in pairs)
                + (0,) * (4 - len(pairs))
                for pairs in mesh.weights
            ]
            weights = [
                tuple(w for _, w in pairs) + (0.0,) * (4 - len(pairs))
                for pairs in mesh.weights
            ]
            attrib["JOINTS_0"] = self.accessor(joints, "4B", "VEC4", 5121, 34962)
            attrib["WEIGHTS_0"] = self.accessor(weights, "4f", "VEC4", 5126, 34962)
        inds = [
            (i,)
            for a, b, c in zip(
                mesh.indices[::3], mesh.indices[1::3], mesh.indices[2::3], strict=True
            )
            for i in (a, c, b)
        ]
        self.doc["meshes"].append(
            {
                "name": label,
                "primitives": [
                    {
                        "attributes": attrib,
                        "indices": self.accessor(inds, "H", "SCALAR", 5123, 34963),
                        "material": mat,
                    }
                ],
            }
        )
        return len(self.doc["meshes"]) - 1

    def write(self, path: Path) -> None:
        self.doc["buffers"] = [{"byteLength": len(self.data)}]
        txt = json.dumps(self.doc, separators=(",", ":"), allow_nan=False).encode()
        txt += b" " * (-len(txt) % 4)
        self.data.extend(bytes(-len(self.data) % 4))
        total = 28 + len(txt) + len(self.data)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as out:
            out.write(struct.pack("<4sIII4s", b"glTF", 2, total, len(txt), b"JSON"))
            out.write(txt)
            out.write(struct.pack("<I4s", len(self.data), b"BIN\0"))
            out.write(self.data)

    def add_channel(
        self,
        animation: dict[str, Any],
        timeline: int,
        node: int,
        path: str,
        values: Sequence[Sequence[float]],
        kind: str,
        fmt: str,
    ) -> None:
        s = len(animation["samplers"])
        animation["samplers"].append(
            {
                "input": timeline,
                "output": self.accessor(values, fmt, kind, 5126),
                "interpolation": "LINEAR",
            }
        )
        animation["channels"].append(
            {"sampler": s, "target": {"node": node, "path": path}}
        )


def write_actor(actor: str) -> None:
    g = Glb()
    cast = character(actor)
    sx, sy, sz = scale = scale_for(actor)
    bones = bones_for(actor)
    indices = {name: i for i, name in enumerate(bones)}
    nodes = g.doc["nodes"]
    inv = []
    for name, (parent, p) in bones.items():
        x, y, z = sub(p, bones[parent][1]) if parent else p
        nodes.append({"name": name, "translation": [sx * x, sy * y, -sz * z]})
        if parent:
            nodes[indices[parent]].setdefault("children", []).append(indices[name])
        inv.append(
            (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -p[0] * sx, -p[1] * sy, p[2] * sz, 1)
        )
    g.doc["skins"] = [
        {
            "name": actor.title() + " armature",
            "skeleton": 0,
            "joints": list(indices.values()),
            "inverseBindMatrices": g.accessor(inv, "16f", "MAT4", 5126),
        }
    ]
    roots = g.doc["scenes"][0]["nodes"]
    roots.append(0)
    if cast.hero:
        cloth = cast.brocade
        panel = cast.coat
        cloth.uvs = [(0.002 + 0.496 * u, 0.002 + 0.996 * v) for u, v in cloth.uvs]
        base = len(cloth.positions)
        cloth.positions.extend(panel.positions)
        cloth.normals.extend(panel.normals)
        cloth.weights.extend(panel.weights)
        cloth.colors.extend(panel.colors)
        cloth.uvs.extend((0.502 + 0.496 * u, 0.002 + 0.996 * v) for u, v in panel.uvs)
        cloth.indices.extend(i + base for i in panel.indices)
    for label, surface, paint in (
        ("Costume", cast.fittings, None),
        ("Hair", cast.hair, None),
        ("Brocade", cast.brocade, "travel_cloth" if cast.hero else "brocade"),
        ("Lacquer", cast.lacquer, "lacquer"),
        ("FacePaint", cast.face, "courier_face" if cast.hero else "guardian_mask"),
    ):
        if surface.indices:
            idx = g.surface(surface, label, scale, g.material(label, paint), indices)
            roots.append(len(nodes))
            nodes.append({"name": label, "mesh": idx, "skin": 0})
    g.doc["animations"] = []
    for clip in CLIPS:
        clock = times(clip)
        animation: dict[str, Any] = {"name": clip, "channels": [], "samplers": []}
        frames = [pose(actor, clip, t) for t in clock]
        timeline = g.accessor([(v,) for v in clock], "f", "SCALAR", 5126, extent=True)
        for name in bones:
            qs = [f[0].get(name, IDENTITY) for f in frames]
            if all(q == IDENTITY for q in qs):
                continue
            # q and -q are equivalent; keep signs continuous between authored frames.
            rotations: list[tuple[float, ...]] = []
            for x, y, z, w in qs:
                cur = (-x, -y, z, w)
                if (
                    rotations
                    and sum(a * b for a, b in zip(cur, rotations[-1], strict=True)) < 0
                ):
                    cur = (x, y, -z, -w)
                rotations.append(cur)
            g.add_channel(
                animation, timeline, indices[name], "rotation", rotations, "VEC4", "4f"
            )
        p = bones["Hips"][1]
        g.add_channel(
            animation,
            timeline,
            indices["Hips"],
            "translation",
            [
                ((p[0] + d[0]) * sx, (p[1] + d[1]) * sy, -(p[2] + d[2]) * sz)
                for _, d in frames
            ],
            "VEC3",
            "3f",
        )
        g.doc["animations"].append(animation)
    path = OUTPUT / "actors" / f"{actor}.glb"
    g.write(path)
    print(
        f"{path.name}  {len(bones)} joints, {len(CLIPS)} clips, {path.stat().st_size:,} bytes"
    )


def write_props() -> None:
    for name in (*EQUIPMENT.values(), "bell_clapper", "scabbard"):
        g = Glb()
        idx = g.surface(prop(name), name, (1, 1, 1), g.material(name), None)
        g.doc["nodes"].append({"name": name, "mesh": idx})
        g.doc["scenes"][0]["nodes"].append(0)
        g.write(OUTPUT / "props" / f"{name}.glb")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("actors", nargs="*", help="Optional actor names, or props")
    requested = parser.parse_args().actors or [*EQUIPMENT, "props"]
    for entry in requested:
        if entry == "props":
            write_props()
        elif entry in EQUIPMENT:
            write_actor(entry)
        else:
            parser.error(f"Unknown asset {entry}")
