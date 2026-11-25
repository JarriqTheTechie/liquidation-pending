"""Build the original Indigo Quay cast and the single-draw distant crowd meshes.

From the checkout: python -m engine.example.indigo_quay.source_assets.cast_export
Pillow is an offline paint-baking dependency. The finished GLBs are self-contained.
"""

# mypy: disable-error-code="import-not-found"
import argparse
import io
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from PIL import Image, ImageDraw

from engine.example.stormbell.source_assets.cast_export import Glb
from engine.example.stormbell.source_assets.cast_mesh import Surface, V, add, mul, sub
from engine.example.stormbell.source_assets.cast_motion import IDENTITY, Q, product, rot

from .cast_heads import sculpt
from .cast_motion import DURATIONS, PEACEFUL, frame, marks, skeleton
from .cast_props import outfit
from .cast_wardrobe import PEOPLE, Model, Person, garments

HERE = Path(__file__).resolve().parent
ART = HERE / "paint"
OUTPUT = HERE.parent / "assets" / "models" / "cast"


@lru_cache
def texture(key: int, size: int) -> bytes:
    with Image.open(
        ART
        / (
            "wash_hair.png"
            if key == -3
            else "wash_folds.png"
            if key == -2
            else "wash_crane.png"
            if key == -1
            else "wash_ren.png"
            if key == 0
            else "wash_faces.png"
        )
    ) as src:
        im = src.convert("RGB")
    if key > 0:
        w, h = im.size
        col = (key - 1) % 2
        row = (key - 1) // 2
        im = im.crop(
            (col * w // 2, row * h // 2, (col + 1) * w // 2, (row + 1) * h // 2)
        )
    im = im.resize((size, size), Image.Resampling.LANCZOS)
    if key == -3:
        im = im.convert("L").point(lambda v: min(255, round(119 + 0.62 * v)))
    if key == -2:
        # Retain the hand-painted compression folds in the dye, including in shadow.
        im = im.convert("L").point(lambda value: min(255, round(40 + 0.89 * value)))
    if key == -1:
        # Fade the unembroidered edges into Ren's own dyed jacket.
        alpha = Image.new("L", (size, size))
        alpha.putdata(
            [
                int(
                    255
                    * min(
                        1.0,
                        max(
                            0.0, min(x, size - 1 - x, y, size - 1 - y) / (size * 0.058)
                        ),
                    )
                )
                for y in range(size)
                for x in range(size)
            ]
        )
        im = Image.composite(im, Image.new("RGB", im.size, (38, 64, 94)), alpha)
    if key >= 0 or key == -2:
        ImageDraw.Draw(im).rectangle(
            (0, 0, 0.030 * size, 0.030 * size),
            fill=255 if key == -2 else (255, 255, 255),
        )
    data = io.BytesIO()
    im.save(data, format="PNG")
    return data.getvalue()


@lru_cache
def crowd_texture(face: int) -> bytes:
    atlas = Image.new("RGB", (512, 256))
    for i, key in enumerate((face, -2)):
        with Image.open(io.BytesIO(texture(key, 256))) as panel:
            atlas.paste(panel.convert("RGB"), (i * 256, 0))
    data = io.BytesIO()
    atlas.save(data, format="PNG")
    return data.getvalue()


def material(g: Glb, label: str, img: bytes | None = None) -> int:
    idx = g.material(label)
    if img:
        images = g.doc.setdefault("images", [])
        tex = g.doc.setdefault("textures", [])
        g.doc["samplers"] = [
            {"minFilter": 9987, "magFilter": 9729, "wrapS": 33071, "wrapT": 33071}
        ]
        images.append(
            {"name": label, "mimeType": "image/png", "bufferView": g.view(img)}
        )
        tex.append({"source": len(images) - 1, "sampler": 0})
        g.doc["materials"][idx]["pbrMetallicRoughness"]["baseColorTexture"] = {
            "index": len(tex) - 1
        }
    if label in ("Metal", "Blade"):
        g.doc["materials"][idx]["pbrMetallicRoughness"].update(
            metallicFactor=0.45, roughnessFactor=0.34
        )
    return idx


def baked(c: Person, parts: list[tuple[str, Surface]], action: str) -> Surface:
    b = skeleton(c)
    pose, movement = frame(c, action, 0.57)
    world: dict[str, tuple[V, Q]] = {}
    for name, (parent, p) in b.items():
        if parent:
            center, q = world[parent]
            pos = add(center, rot(q, sub(p, b[parent][1])))
            world[name] = (pos, product(q, pose.get(name, IDENTITY)))
        else:
            world[name] = (add(p, movement), pose.get(name, IDENTITY))
    whole = Surface()
    for kind, m in parts:
        base = len(whole.positions)
        for i, p in enumerate(m.positions):
            point = (0.0, 0.0, 0.0)
            normal = (0.0, 0.0, 0.0)
            for name, w in m.weights[i]:
                center, q = world[name]
                point = add(point, mul(add(center, rot(q, sub(p, b[name][1]))), w))
                normal = add(normal, mul(rot(q, m.normals[i]), w))
            uv = m.uvs[i] if kind in ("Skin", "Cloth") else (0.010, 0.010)
            uv = (uv[0] * 0.5 + (0.5 if kind == "Cloth" else 0.0), uv[1])
            whole.vertex(
                point,
                m.colors[i],
                "Hips",
                uv,
                normal,
            )
        whole.indices.extend(base + i for i in m.indices)
    return whole


def write(c: Person, far: bool = False) -> Path:
    g = Glb()
    g.doc["asset"]["generator"] = "Indigo Quay character workshop"
    g.doc["asset"]["extras"] = {
        "character": c.role,
        "lod": "crowd" if far else "character",
    }
    m = Model()
    garments(c, m, far)
    outfit(c, m, far)
    sculpt(c, m, far)
    m.cloth.uvs[m.panel_end :] = [(0.010, 0.010)] * (len(m.cloth.uvs) - m.panel_end)
    pieces = [
        ("Cloth", m.cloth),
        ("Hair", m.hair),
        ("Skin", m.skin),
        ("Brocade", m.motif),
        ("Metal", m.metal),
        ("Blade", m.blade),
    ]
    nodes = g.doc["nodes"]
    roots = g.doc["scenes"][0]["nodes"]
    sx, sy, sz = c.scale
    bones = skeleton(c)
    indices = {name: i for i, name in enumerate(bones)}
    if far:
        surf = baked(
            c,
            pieces,
            "Work" if c.gear in ("basket", "apron", "ribbons", "vest") else "Idle",
        )
        idx = g.surface(
            surf, "Crowd", c.scale, material(g, "Crowd", crowd_texture(c.face)), None
        )
        roots.append(0)
        nodes.append({"name": "Cloth", "mesh": idx})
    else:
        inv = []
        for name, (parent, p) in bones.items():
            x, y, z = sub(p, bones[parent][1]) if parent else p
            nodes.append({"name": name, "translation": [sx * x, sy * y, -sz * z]})
            if parent:
                nodes[indices[parent]].setdefault("children", []).append(indices[name])
            inv.append(
                (
                    1,
                    0,
                    0,
                    0,
                    0,
                    1,
                    0,
                    0,
                    0,
                    0,
                    1,
                    0,
                    -p[0] * sx,
                    -p[1] * sy,
                    p[2] * sz,
                    1,
                )
            )
        g.doc["skins"] = [
            {
                "name": c.name + " rig",
                "skeleton": 0,
                "joints": list(indices.values()),
                "inverseBindMatrices": g.accessor(inv, "16f", "MAT4", 5126),
            }
        ]
        roots.append(0)
        for label, mesh in pieces:
            if not mesh.indices:
                continue
            paint = (
                texture(c.face, 1024 if c.face == 0 else 512)
                if label == "Skin"
                else texture(-1, 1024)
                if label == "Brocade"
                else texture(-2, 1024 if c.name == "ren" else 512)
                if label == "Cloth"
                else texture(-3, 512)
                if label == "Hair"
                else None
            )
            idx = g.surface(mesh, label, c.scale, material(g, label, paint), indices)
            roots.append(len(nodes))
            nodes.append({"name": label, "mesh": idx, "skin": 0})
        g.doc["animations"] = []
        for clip in tuple(DURATIONS) if c.length else PEACEFUL:
            clock = marks(clip)
            frames = [frame(c, clip, t) for t in clock]
            anim: dict[str, Any] = {"name": clip, "channels": [], "samplers": []}
            timeline = g.accessor(
                [(t,) for t in clock], "f", "SCALAR", 5126, extent=True
            )
            for name in bones:
                qs = [e.get(name, IDENTITY) for e, _ in frames]
                if all(q == IDENTITY for q in qs):
                    continue
                rotations: list[tuple[float, ...]] = []
                for x, y, z, w in qs:
                    q = (-x, -y, z, w)
                    if (
                        rotations
                        and sum(a * b for a, b in zip(q, rotations[-1], strict=True))
                        < 0
                    ):
                        q = (x, y, -z, -w)
                    rotations.append(q)
                g.add_channel(
                    anim, timeline, indices[name], "rotation", rotations, "VEC4", "4f"
                )
            x, y, z = bones["Hips"][1]
            g.add_channel(
                anim,
                timeline,
                indices["Hips"],
                "translation",
                [
                    ((x + dx) * sx, (y + dy) * sy, -(z + dz) * sz)
                    for _, (dx, dy, dz) in frames
                ],
                "VEC3",
                "3f",
            )
            g.doc["animations"].append(anim)
    path = OUTPUT / (c.name + ("_far" if far else "") + ".glb")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        dir=path.parent, prefix=path.stem + "-", suffix=".part", delete=False
    ) as staging_file:
        stage = Path(staging_file.name)
    try:
        g.write(stage)
        stage.replace(path)
    finally:
        stage.unlink(missing_ok=True)
    print(
        f"{path.name}: {sum(len(s.indices) // 3 for _, s in pieces):,} triangles; {path.stat().st_size:,} bytes",
        flush=True,
    )
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*")
    args = parser.parse_args()
    for key in args.names or PEOPLE:
        if key not in PEOPLE:
            parser.error("No such cast member: " + key)
        c = PEOPLE[key]
        write(c)
        if not c.length:
            write(c, True)


if __name__ == "__main__":
    main()
