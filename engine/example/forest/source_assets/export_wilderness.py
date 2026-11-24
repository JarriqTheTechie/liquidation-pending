"""Export the reserve models and their three detail tiers as portable glTF 2.0 scenes."""
# mypy: disable-error-code="import-not-found"

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
from PIL import Image

from ..wilderness_art import DEADWOOD, NAMES, ROCKS, TALL, UNDERSTORY, asset_meshes
from .export_models import _CLAMP_TO_EDGE, _Glb, _leaf_material

_HERE = Path(__file__).resolve().parent
_ASSETS = _HERE.parent / "assets"


def _write(names: tuple[str, ...], path: Path, scratch: Path) -> None:
    glb = _Glb()
    gallery: list[int] = []
    glb.scenes.append({"name": "Collection in metres", "nodes": gallery})
    solid, leaves = (
        any(asset_meshes(n, 0)[0].indices for n in names),
        any(asset_meshes(n, 0)[1].indices for n in names),
    )
    files: list[tuple[Path, int]] = []
    mats: list[dict[str, Any]] = []
    if solid:
        files.extend(
            (p, _CLAMP_TO_EDGE)
            for p in (
                _ASSETS / "wilderness_surfaces.png",
                scratch / "normal.png",
                scratch / "roughness.png",
            )
        )
        mats.append(
            {
                "name": "Wood, stone and forest floor",
                "doubleSided": True,
                "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": 0},
                    "metallicRoughnessTexture": {"index": 2},
                    "metallicFactor": 0,
                },
                "normalTexture": {"index": 1},
            }
        )
    if leaves:
        mats.append(_leaf_material("Botanical cutouts", len(files)))
        files.append((_ASSETS / "wilderness_leaves.png", _CLAMP_TO_EDGE))
    crown_material = len(mats)
    if any(n in TALL for n in names):
        mats.append(_leaf_material("Distant crown silhouettes", len(files)))
        files.append((_ASSETS / "wilderness_crowns.png", _CLAMP_TO_EDGE))
    for index, name in enumerate(names):
        label = name.replace("_", " ").title()
        for lod, tier in enumerate(("Close", "Stand", "Far")):
            children = []
            for k, mesh in enumerate(asset_meshes(name, lod)):
                if mesh.indices:
                    children.append(
                        glb.mesh(
                            f"{label} | {tier} | {('Surface', 'Foliage')[k]}",
                            mesh,
                            crown_material
                            if name in TALL and lod == 2
                            else k
                            if solid
                            else 0,
                            normal_mapped=k == 0,
                        )
                    )
            root = len(glb.nodes)
            glb.nodes.append({"name": label, "children": children})
            glb.scenes.append({"name": f"{label} / {tier}", "nodes": [root]})
            if lod == 0:
                instance = len(glb.nodes)
                spacing = 13.0 if names[0] in TALL else 5.6
                # Each glTF node has a single parent. The gallery reuses the same meshes.
                gallery_children = list(
                    range(instance + 1, instance + 1 + len(children))
                )
                glb.nodes.append(
                    {
                        "name": label,
                        "children": gallery_children,
                        "translation": [
                            (index % 4) * spacing,
                            0,
                            (index // 4) * spacing,
                        ],
                    }
                )
                glb.nodes.extend(dict(glb.nodes[child]) for child in children)
                gallery.append(instance)
    glb.write(path, tuple(files), mats)
    print(
        f"{path.name}: {len(names)} assets, {len(glb.scenes)} scenes, {path.stat().st_size:,} bytes",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--asset", choices=NAMES, help="Export one named model with its detail tiers"
    )
    parser.add_argument(
        "--output", type=Path, default=_HERE / "models", help="Destination folder"
    )
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        with Image.open(_ASSETS / "wilderness_surface_detail.png") as img:
            r, g, rough, _ = img.convert("RGBA").split()
            xy = np.asarray(img, dtype=np.float32)[:, :, :2] / 127.5 - 1
            blue = np.rint(
                127.5 * (1 + np.sqrt(np.clip(1 - np.sum(xy * xy, axis=2), 0, 1)))
            ).astype(np.uint8)
            Image.merge("RGB", (r, g, Image.fromarray(blue))).save(
                folder / "normal.png"
            )
            rough.save(folder / "roughness.png")
        if args.asset:
            _write((args.asset,), args.output / f"{args.asset}.glb", folder)
        else:
            _write(TALL, args.output / "wilderness_canopy.glb", folder)
            _write(
                DEADWOOD + ROCKS + UNDERSTORY,
                args.output / "wilderness_floor.glb",
                folder,
            )


if __name__ == "__main__":
    main()
