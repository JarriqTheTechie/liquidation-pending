"""Resolve reusable 2D scene branches under the room's asset root."""

from collections.abc import Callable
from copy import deepcopy
import json
from pathlib import Path
from typing import Any

from .assets import AssetDirectory


def expand_scene_branches(
    section: dict[str, Any],
    assets: AssetDirectory,
    model_count: int = 0,
    *,
    dependency: Callable[[str], None] | None = None,
    ancestors: tuple[str, ...] = (),
) -> dict[str, Any]:
    if not any(node.get("kind") == "scene_instance" for node in section.get("entities", ())):
        return section
    world = deepcopy(section)
    entities, poses = world["entities"], world["transforms"]
    for index, instance in enumerate(tuple(entities)):
        if instance.get("kind") != "scene_instance":
            continue
        name = instance.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("A scene instance requires a name")
        source = instance.get("scene_asset")
        if (
            not isinstance(source, str)
            or not source.startswith("scenes/")
            or not source.endswith(".scene.json")
        ):
            raise ValueError("Choose a reusable scene asset under scenes/")
        path = assets._path(source)
        if dependency is not None:
            dependency(source)
        identity = path.as_posix()
        if identity in ancestors:
            raise ValueError(f"Recursive scene instance: {source}")
        if dependency is not None and not path.is_file():
            entities[index] = {**instance, "kind": "transform"}
            continue
        asset = json.loads(path.read_bytes())
        if asset.get("version") != 1 or not isinstance(asset.get("world2d"), dict):
            raise ValueError(f"Invalid reusable scene: {source}")
        branch = expand_scene_branches(
            asset["world2d"], assets, dependency=dependency, ancestors=(*ancestors, identity)
        )
        nodes, local = branch.get("entities"), branch.get("transforms")
        if (
            not isinstance(nodes, list)
            or not nodes
            or not isinstance(local, list)
            or not local
            or nodes[0].get("transform") != 0
        ):
            raise ValueError(f"{source}: a scene branch needs a root entity at transform 0")
        if local[0] or any("scene_index" in n and n["scene_index"] != i for i, n in enumerate(nodes)):
            raise ValueError(f"{source}: scene branches use an identity root and local entity order")

        def ref(value: Any, size: int) -> int:
            if type(value) is not int or not 0 <= value < size:
                raise ValueError(f"{source}: invalid local scene reference {value!r}")
            return value

        transforms = [instance["transform"], *range(len(poses), len(poses) + len(local) - 1)]
        for pose in local[1:]:
            poses.append({**pose, "parent": transforms[ref(pose.get("parent", 0), len(local))]})
        slots = [
            instance.get("scene_index", model_count + index),
            *range(model_count + len(entities), model_count + len(entities) + len(nodes) - 1),
        ]
        overrides = instance.get("overrides", {})
        if not isinstance(overrides, dict):
            raise ValueError(f"{name}: instance overrides must be keyed by branch member")
        for i, node in enumerate(nodes):
            key = "$root" if i == 0 else str(node.get("name", i))
            patch = overrides.get(key, {})
            allowed = {"visible", "layer"} | ({"opacity", "texture"} if node["kind"] == "sprite" else set())
            if node["kind"] in ("sprite", "tile_layer"):
                allowed.add("material")
            if not isinstance(patch, dict) or patch.keys() - allowed:
                raise ValueError(f"{name}/{key}: unsupported scene instance override")
            record = {
                **node,
                **patch,
                "name": name if i == 0 else f"{name}.{node.get('name', i)}",
                "scene_index": slots[i],
                "transform": transforms[ref(node["transform"], len(local))],
            }
            if "material" in patch and patch["material"] is None:
                record.pop("material")
            if instance.get("visible") is False:
                record["visible"] = False
            if i == 0:
                entities[index] = record
            else:
                entities.append(record)
        for collider in branch.get("colliders", ()):
            world.setdefault("colliders", []).append(
                {
                    **collider,
                    "entity": slots[ref(collider["entity"], len(nodes))],
                    "transform": transforms[ref(collider["transform"], len(local))],
                }
            )
    return world
