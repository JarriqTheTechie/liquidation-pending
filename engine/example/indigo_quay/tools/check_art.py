"""Verify original model contracts, including the local exceptions for the silhouette polish."""

from __future__ import annotations

import argparse
import json
import struct
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np


def approved_mesh(path: Path, material: str) -> bool:
    family, model = path.parent.name, path.stem
    if family == "cast":
        if model.endswith("_far"):
            return material == "Crowd"
        return material in {"Cloth", "Skin"} or model == "ren" and material == "Hair"
    if family == "market":
        if model == "wisteria":
            return material == "leaves"
        if model == "willow":
            return material in {"leaves", "surface"}
        groups = ("shop", "wares", "awning")
        decorated = {
            f"{group}_{kit}"
            for group in groups
            for kit in ("fish", "fruit", "dye", "tea")
        }
        decorated.update(("crates", "quay", "standard_dye", "standard_fruit"))
        return model in decorated and material == "surface"
    return False


def check_rebuilt_part(before: Path, after: Path, mesh: int, prim: int) -> None:
    def arrays(path):
        d, buf = chunks(path)
        attributes = d["meshes"][mesh]["primitives"][prim]

        def get(i):
            a = d["accessors"][i]
            view = d["bufferViews"][a["bufferView"]]
            n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
            dtype = np.dtype(
                {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
            )
            return np.ndarray(
                (a["count"], n),
                dtype,
                buffer=buf,
                offset=view.get("byteOffset", 0) + a.get("byteOffset", 0),
                strides=(view.get("byteStride", n * dtype.itemsize), dtype.itemsize),
            )

        result = {key: get(i) for key, i in attributes["attributes"].items()}
        return d, result, get(attributes["indices"])

    prior, old, _ = arrays(before)
    doc, art, idx = arrays(after)
    if set(old) != set(art):
        raise ValueError(f"Changed vertex layout in {after.name}")
    vertices = len(art["POSITION"])
    assert vertices and len(idx) % 3 == 0 and np.max(idx) < vertices, after
    for key, array in art.items():
        assert len(array) == vertices and np.isfinite(array).all(), (after, key)
    assert np.allclose(np.linalg.norm(art["NORMAL"], axis=1), 1, atol=0.002), after
    if "TEXCOORD_0" in art:
        uv = art["TEXCOORD_0"]
        # The same atlas/chart envelope stays in force for the additional loops.
        within = uv
        if after.parent.name == "market":
            primitive = doc["meshes"][mesh]["primitives"][prim]
            material = doc["materials"][primitive["material"]]["name"]
            if material != "leaves":

                def atlas_cells(coords):
                    xy = np.clip(np.floor(coords * 4).astype(int), 0, 3)
                    return xy[:, 0] + 4 * xy[:, 1]

                old_cells = set(atlas_cells(old["TEXCOORD_0"]))
                cells = atlas_cells(uv)
                if after.stem == "quay" or after.stem.startswith("wares_"):
                    # The new curb maps to the limestone quarter of the plaster cell.
                    mineral = uv[cells == 12]
                    assert len(mineral) and (mineral >= (0.125, 0.75)).all(), after
                    assert (mineral <= (0.25, 0.875)).all(), after
                    old_cells.add(12)
                    within = uv[cells != 12]
                assert set(cells) == old_cells, after
            # The two leaf charts each occupy half of a separate image. New middle
            # vertices remain inside the same chart, including its full T range.
            assert uv.min() >= 0 and uv.max() <= 1, after
        assert (within >= np.min(old["TEXCOORD_0"], axis=0) - 0.005).all(), after
        assert (within <= np.max(old["TEXCOORD_0"], axis=0) + 0.005).all(), after
    if "JOINTS_0" in art:
        for k in ("JOINTS_0", "WEIGHTS_0"):
            assert art[k].shape[1] == 4 and art[k].min() >= 0, after
        skins = doc["skins"]
        assert art["JOINTS_0"].max() < len(skins[0]["joints"]), after
        assert np.allclose(art["WEIGHTS_0"].sum(axis=1), 1, atol=0.001), after
        name = doc["meshes"][mesh].get("name")
        if name == "Skin":

            def body_skin(d, a):
                indices = [
                    j
                    for j, n in enumerate(d["skins"][0]["joints"])
                    if d["nodes"][n]["name"] in {"Hand.L", "Hand.R"}
                ]
                keep = ~(
                    np.isin(a["JOINTS_0"], indices) & (a["WEIGHTS_0"] > 0.00001)
                ).any(axis=1)
                # Count complete vertices so duplicate seam corners are compared as well.
                return Counter(
                    row.tobytes()
                    for row in np.column_stack(
                        [
                            a[k][keep]
                            for k in (
                                "POSITION",
                                "NORMAL",
                                "TEXCOORD_0",
                                "JOINTS_0",
                                "WEIGHTS_0",
                            )
                        ]
                    )
                )

            assert body_skin(prior, old) == body_skin(doc, art), (
                f"Non-hand skin changed in {after.name}"
            )


def chunks(path: Path) -> tuple[dict, bytes]:
    with path.open("rb") as stream:
        magic, version, total = struct.unpack("<4sII", stream.read(12))
        assert magic == b"glTF" and version == 2 and total == path.stat().st_size, path
        length, kind = struct.unpack("<I4s", stream.read(8))
        assert kind == b"JSON"
        doc = json.loads(stream.read(length))
        length, kind = struct.unpack("<I4s", stream.read(8))
        assert kind == b"BIN\0"
        return doc, stream.read(length)


def contract(path: Path, counts: Counter) -> tuple[dict, tuple]:
    doc, payload = chunks(path)

    def accessor(index: int) -> tuple:
        a = doc["accessors"][index]
        buf = doc["bufferViews"][a["bufferView"]]
        dim = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
        unit = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}[
            a["componentType"]
        ] * dim
        stride = buf.get("byteStride", unit)
        start = buf.get("byteOffset", 0) + a.get("byteOffset", 0)
        assert a.get("sparse") is None and buf.get("buffer", 0) == 0
        if stride == unit:
            view = payload[start : start + a["count"] * unit]
        else:
            view = b"".join(
                payload[o : o + unit]
                for o in range(start, start + a["count"] * stride, stride)
            )
        assert len(view) == a["count"] * unit
        return (
            a["componentType"],
            a["type"],
            a.get("normalized", False),
            a["count"],
            sha256(view).hexdigest(),
        )

    signature = {
        "scene": doc.get("scene", 0),
        "scenes": doc["scenes"],
        "nodes": doc.get("nodes", []),
        "meshes": [],
        "skins": [],
        "clips": [],
    }
    for mesh in doc["meshes"]:
        parts = []
        for primitive in mesh["primitives"]:
            attrs = primitive["attributes"]
            parts.append(
                (
                    primitive.get("mode", 4),
                    primitive.get("material"),
                    accessor(primitive["indices"]),
                    {
                        key: accessor(i)
                        for key, i in attrs.items()
                        if not key.startswith("COLOR_")
                    },
                )
            )
            counts["primitives"] += 1
            counts["UV0 streams"] += "TEXCOORD_0" in attrs
            counts["weighted streams"] += "WEIGHTS_0" in attrs
        signature["meshes"].append((mesh.get("name"), parts))
    for skin in doc.get("skins", []):
        signature["skins"].append(
            (
                skin.get("name"),
                skin.get("skeleton"),
                skin["joints"],
                accessor(skin["inverseBindMatrices"]),
            )
        )
    for clip in doc.get("animations", []):
        keys = [
            (
                s.get("interpolation", "LINEAR"),
                accessor(s["input"]),
                accessor(s["output"]),
            )
            for s in clip["samplers"]
        ]
        signature["clips"].append((clip.get("name"), clip["channels"], keys))
    materials = doc.get("materials", [])
    signature["materials"] = [
        (
            m.get("name"),
            m.get("alphaMode", "OPAQUE"),
            m.get("alphaCutoff", 0.5),
            m.get("doubleSided", False),
        )
        for m in materials
    ]
    counts.update(
        {
            "models": 1,
            "materials": len(materials),
            "skins": len(signature["skins"]),
            "clips": len(signature["clips"]),
        }
    )

    def image_digest(img):
        if "bufferView" in img:
            v = doc["bufferViews"][img["bufferView"]]
            offset = v.get("byteOffset", 0)
            data = payload[offset : offset + v["byteLength"]]
        else:
            data = (path.parent / img["uri"]).read_bytes()
        return sha256(data).hexdigest()

    return signature, tuple(image_digest(i) for i in doc.get("images", []))


def verify(before: Path, after: Path) -> None:
    from PIL import Image

    orig = before / "assets/models"
    new = after / "assets/models"
    paths = {p.relative_to(orig) for p in orig.rglob("*.glb")}
    assert paths == {p.relative_to(new) for p in new.rglob("*.glb")}, (
        "Model inventory differs"
    )
    totals = Counter()
    refreshed = 0
    remodeled = []
    for path in sorted(paths):
        a, a_images = contract(orig / path, Counter())
        b, b_images = contract(new / path, totals)
        different = [key for key in a if key != "meshes" and a[key] != b[key]]
        if different:
            raise ValueError(f"{path}: changed {', '.join(different)}")
        for i, ((name1, parts1), (name2, parts2)) in enumerate(
            zip(a["meshes"], b["meshes"], strict=True)
        ):
            assert name1 == name2, path
            for j, (old, new_part) in enumerate(zip(parts1, parts2, strict=True)):
                if old == new_part:
                    continue
                assert old[:2] == new_part[:2], (
                    f"Changed topology mode or material assignment: {path}"
                )
                material = a["materials"][old[1]][0]
                if not approved_mesh(path, material):
                    raise ValueError(f"Unexpected geometry change: {path}/{material}")
                if path.stem.startswith("awning_") or (
                    path.stem == "ren" and material == "Hair"
                ):
                    assert old[2] == new_part[2], (
                        f"Changed original indices: {path}/{material}"
                    )
                if path.stem == "ren" and material == "Hair":
                    for attr, stream in old[3].items():
                        if attr not in ("POSITION", "NORMAL"):
                            assert new_part[3][attr] == stream, (path, attr)
                check_rebuilt_part(orig / path, new / path, i, j)
                remodeled.append(f"{path}/{material}")
        refreshed += a_images != b_images
    sources = (
        "mission.py",
        "crowd.py",
        "controls.py",
        "market_stories.py",
        "sword.py",
        "replay.py",
        "assets/sword_paths.json",
    )
    for name in sources:
        if (before / name).read_bytes() != (after / name).read_bytes():
            raise ValueError(f"Simulation or input source changed: {name}")
    leaf = "assets/materials/market_foliage.png"
    with Image.open(before / leaf) as original, Image.open(after / leaf) as repaint:
        coverage = original.convert("RGBA").getchannel("A")
        if (
            repaint.size != original.size
            or coverage.tobytes() != repaint.convert("RGBA").getchannel("A").tobytes()
        ):
            raise ValueError("Foliage alpha coverage changed.")
        histogram = coverage.histogram()
        visible = sum(histogram[128:]) / sum(histogram)
        print(f"All foliage alpha texels match; {visible:.1%} coverage at cutoff 0.5.")
    print("Verified", json.dumps(totals, sort_keys=True))
    print(
        f"{len(remodeled)} approved primitive revisions, {totals['primitives'] - len(remodeled)} unchanged."
    )
    if remodeled:
        print(", ".join(remodeled))
    print(
        f"{refreshed}/{len(paths)} models reference changed embedded or external images."
    )
    print(
        "Stage, checkpoint, AI, input, sword contact, errands and replay sources match byte for byte."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument(
        "after", type=Path, nargs="?", default=Path(__file__).resolve().parents[1]
    )
    opts = parser.parse_args()
    verify(opts.before, opts.after)
