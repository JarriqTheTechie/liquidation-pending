"""Resolve the campaign, its authored assets and its native rule and screen bindings."""

from __future__ import annotations

import json
import wave
from pathlib import Path
from typing import Any

from .adventure_data import AdventureCampaign, relative_file
from .adventure_rules import adventure_sheet
from .adventure_ui import validate_screens
from .animation2d import validate_animation_controller
from .assets import AssetDirectory
from .cutout import CutoutRig
from .mesh_builder import AtlasRegion
from .rules import RuleRuntime
from .ui import FontAtlas


def inspect_adventure(
    root: Path, config: dict[str, Any], draft: dict[str, Any] | None = None, loose_files: tuple[str, ...] = ()
) -> tuple[AdventureCampaign, set[str]]:
    root = root.resolve()
    name = relative_file(root, config.get("adventure", "campaign.json"))
    data = draft if draft is not None else json.loads((root / name).read_bytes())
    from .mechanic_bindings import MechanicBindings
    MechanicBindings.read(data.get("projectInputs",config.get("mechanicBindings")), "adventure")
    campaign = AdventureCampaign(data, root)
    from .adventure_spatial import AdventureSpatial,spatial_section
    if "timeline" in data:
        from .adventure_view import AdventureView
        AdventureView(campaign,AssetDirectory(root),config,None,resume=False)
    elif section:=spatial_section(campaign):
        AdventureSpatial(campaign,section)
    validate_screens(data)
    RuleRuntime(adventure_sheet(data), starter="adventure")
    files = campaign.dependencies() | {name, "game.json", *loose_files}
    assets = AssetDirectory(root)
    rigs: dict[str, set[str]] = {}
    controllers: dict[str, dict[str, Any]] = {}

    for path in sorted(files):
        relative_file(root, path)
        if path.endswith(".material.json"):
            assets.material(path)
            continue
        suffix = Path(path).suffix.lower()
        if suffix == ".json" and path not in (name, "game.json"):
            source = json.loads((root / path).read_bytes())
            if isinstance(source, dict) and {"bones", "parts", "clips"} <= source.keys():
                rig = CutoutRig(assets, path)
                rigs[path] = set(rig.clips)
                for part in source["parts"]:
                    files.update(relative_file(root,part[key]) for key in ("texture","normal_map","material") if part.get(key))
                    if part.get("material"):
                        material=assets.material(part["material"])
                        files.update(name for name in material.textures if name)
                        for shader,expected in material.source_hashes:
                            material.check_source(shader,assets._path(shader),expected)
                            files.add(relative_file(root,shader))
            elif isinstance(source, dict) and {"states", "transitions", "initial"} <= source.keys():
                controllers[path] = source
        elif suffix == ".wav":
            try:
                with wave.open(str(root / path), "rb") as audio:
                    if audio.getnframes() < 1 or not audio.readframes(1):
                        raise ValueError(f"Empty sound asset {path}")
            except (wave.Error, EOFError) as error:
                raise ValueError(f"Invalid sound asset {path}: {error}") from error
    for path in sorted(files):
        if Path(path).suffix.lower() in (".svg", ".png"):
            assets.artwork(path)
    spec = data.get("presentation", {}).get("font", {})
    if spec.get("metrics") and spec.get("art"):
        metrics = json.loads((root / spec["metrics"]).read_bytes())
        if isinstance(metrics, dict):
            regions = {character: AtlasRegion(*rect) for character, rect in metrics["glyphs"].items()}
            FontAtlas(assets.texture(spec["art"]), regions)

    bindings: dict[str, list[set[str]]] = {}

    def find_pairs(value: object) -> None:
        if isinstance(value, dict):
            rig_path = value.get("rig")
            controller = value.get("controller", value.get("animation_controller"))
            if isinstance(rig_path, str) and isinstance(controller, str):
                if rig_path not in rigs or controller not in controllers:
                    raise ValueError(f"Invalid rig/controller pair: {rig_path}, {controller}")
                bindings.setdefault(controller, []).append(rigs[rig_path])
            for child in value.values():
                find_pairs(child)
        elif isinstance(value, list):
            for child in value:
                find_pairs(child)

    find_pairs(data)
    for path, graph in controllers.items():
        # Explicit rig bindings are authoritative. A standalone graph can also
        # be used by sprite sheets whose named clips live in the renderer.
        targets = bindings.get(path, [set(graph["states"].values())])
        for clips in targets:
            validate_animation_controller(graph, clips)
    return campaign, files
