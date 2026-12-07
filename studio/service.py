"""Studio's data-only bridge to engine validation, asset discovery, and export."""

import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
import tomllib
from typing import Any

# Embeddable Python isolates sys.path from the directory containing this script.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from engine.project import discover
from engine.starters import STORY_STARTERS, starter_catalog, validate_project
from engine.windows_export import export_windows


def rule_service(command: str, root: Path, config: dict[str, Any], body: dict[str, Any]) -> object:
    from engine.rule_assets import load_rule_rooms, sound_references
    from engine.rule_catalog import action_catalog, catalog
    from engine.rules import diagnose, diagnose_scenarios, empty_rules, instantiate_template, rule_templates, run_scenario
    starter = config.get("starter", "bellhop")
    if config.get("rules", "rules.json") != "rules.json":
        raise ValueError("Expected rules.json as the project's rule file")
    document = body.get("rules")
    if document is None:
        document = json.loads((root / "rules.json").read_text("utf-8")) if config.get("rules") else empty_rules()
    if not isinstance(document, dict):
        raise ValueError("Expected a rule sheet")
    rooms = load_rule_rooms(root, config, body.get("documents"), body.get("rigs"))
    if command == "rule-template":
        return instantiate_template(body["template"], body.get("bindings", {}), body["prefix"])
    problems = diagnose(document, rooms=rooms, starter=starter)
    if command == "rule-scenarios":
        results = []
        for i, scenario in enumerate(body.get("scenarios", [])):
            key = scenario.get("id", f"scenario-{i + 1}") if isinstance(scenario, dict) else f"scenario-{i + 1}"
            name = scenario.get("name", key) if isinstance(scenario, dict) else key
            if body.get("ids") is not None and key not in body["ids"]:
                continue
            try:
                result = run_scenario(document, scenario, rooms=rooms, starter=starter)
            except (KeyError, TypeError, ValueError, RuntimeError) as error:
                result = {"passed": False, "steps": [], "trace": [], "state": {}, "error": str(error)}
            results.append({**result, "id": key, "name": name})
        return {"results": results}
    problems.extend(sound_references(root, document)[1])
    problems.extend(diagnose_scenarios(document, body.get("scenarios", []), rooms, starter))
    sounds: list[str] = []
    for folder, subdirs, files in root.walk():
        subdirs[:] = [name for name in subdirs if not name.startswith(".") and name != "__pycache__"]
        sounds.extend((folder / name).relative_to(root).as_posix() for name in files
                      if name.lower().endswith(".wav") and (folder / name).resolve().is_relative_to(root))
    return {"catalog": catalog(starter, document.get("capabilities", []), document.get("hooks", []),
                               persistence=document.get("persistence", "session")),
            "actions": action_catalog(document.get("hooks", []), starter=starter), "templates": rule_templates(),
            "problems": problems, "sounds": sorted(sounds)}


def run(command: str, root: Path, args: list[str], body: dict[str, Any] | None = None) -> object:
    root = root.resolve()
    if command == "material-compile":
        from material_compiler import compile_material
        return compile_material(root, body or {})
    if command == "material-preview":
        from material_preview import preview
        return preview(root, body or {})
    if command == "material-camera":
        from material_preview import camera_preview
        return camera_preview(root, body or {})
    if command == "mechanic-binding-catalog":
        from engine.mechanic_bindings import mechanic_binding_catalog
        return mechanic_binding_catalog(args[0])
    if command == "scene-asset-inspect":
        from engine.assets import AssetDirectory
        from engine.scene import Scene, SceneFile
        from engine.scene_branches import expand_scene_branches
        from engine.scene_file import _load_world2d
        definition = body["definition"]
        world=definition["world2d"]
        if definition.get("version")!=1 or world["entities"][0]["transform"]!=0 or world["transforms"][0]!={}:
            raise ValueError("A reusable scene requires an identity root transform")
        assets = AssetDirectory(root)
        resolved=expand_scene_branches(world,assets,ancestors=(assets._path(body["file"]).as_posix(),))
        _load_world2d(SceneFile(scene=Scene(),assets=assets),resolved,16)
        return True
    if command == "emitter-inspect":
        from engine.rendering2d import ParticleEmitter2D, emitter_settings
        from engine.assets import AssetDirectory
        settings=emitter_settings(body["definition"])
        emitter=ParticleEmitter2D(settings)
        for reference in (emitter.texture,emitter.material):
            if reference and not AssetDirectory(root)._path(reference).is_file():
                raise ValueError(f"Missing emitter dependency: {reference}")
        return True
    if command == "mechanic-preview":
        from engine.mechanic_artwork import preview_builtin
        from engine.world2d import art_profile
        request = body or {}
        kind, slot, level = (request.get(key) for key in ("kind", "slot", "level"))
        values = request.get("values", {})
        if (not isinstance(kind, str) or not isinstance(slot, str) or not isinstance(level, str)
                or not isinstance(values, dict)):
            raise ValueError("Choose a mechanic graphic and room to preview")
        return preview_builtin(kind, slot, values, root, level, profile=art_profile(request.get("profile", "pixel-art")))
    if command == "declared-artwork":
        name = Path(args[0]).as_posix().casefold()
        with (root / "project.toml").open("rb") as handle:
            files = tomllib.load(handle).get("files", [])
        return any(Path(item).as_posix().casefold() == name for item in files)
    if command == "animation-delete-check":
        with (root / "project.toml").open("rb") as handle:
            files = {Path(item) for item in tomllib.load(handle).get("files", [])}
        used = next((name for name in (body or {}).get("removed", []) if Path(name) in files), None)
        if used is not None:
            raise ValueError(f"Animation asset is in use by the export manifest: {used}")
        return True
    if command == "adventure-motion-inspect":
        from engine import AssetDirectory, CutoutRig, validate_animation_controller
        from engine.adventure_data import relative_file
        values = body or {}
        profile = values["data"].get("presentation", {})
        edits = {row["name"]: row["after"] for row in values["edits"]}
        assets = AssetDirectory(root)
        rig_file = profile.get("rig", "rigs/banker.json" if (root / "rigs/banker.json").is_file() else None)
        graph_file = profile.get("controller", "controllers/banker.json" if (root / "controllers/banker.json").is_file() else None)
        removed = {Path(name) for name, value in edits.items() if value is None}
        if removed:
            with (root / "project.toml").open("rb") as handle:
                declared = tomllib.load(handle).get("files", [])

            def reference(value: Any) -> Path | None:
                if isinstance(value, str):
                    return Path(value) if Path(value) in removed else None
                if isinstance(value, dict):
                    return reference(list(value.values()))
                if isinstance(value, list):
                    return next((item for row in value if (item := reference(row)) is not None), None)
                return None

            used = reference([values["data"], rig_file, graph_file, declared])
            if used is not None:
                raise ValueError(f"Animation asset is in use: {used}")
        def asset_data(name: str) -> dict[str, Any]:
            relative_file(root,name)
            record = edits[name] if name in edits else json.loads((root/name).read_bytes())
            if not isinstance(record,dict):raise ValueError(f"Expected an asset document for {name}")
            return record
        rig_files = {p for p, data in edits.items() if p.startswith("rigs/") and data is not None}
        if rig_file:
            rig_files.add(rig_file)
        if rig_files:
            with TemporaryDirectory(prefix=".studio-motion-", dir=root) as temp:
                for name in sorted(rig_files):
                    rig = asset_data(name)
                    staged = Path(temp)/"rig.json"
                    staged.write_text(json.dumps(rig),encoding="utf-8")
                    CutoutRig(assets, staged.relative_to(root))
                    for part in rig["parts"]:
                        assets.artwork(part["texture"])
        graph_files = {p for p, data in edits.items() if p.startswith("controllers/") and data is not None}
        if graph_file:
            graph_files.add(graph_file)
        for name in sorted(graph_files):
            graph = asset_data(name)
            clips = list(asset_data(rig_file)["clips"]) if rig_file and name == graph_file else list(graph["states"].values())
            validate_animation_controller(graph, clips)
        return {"valid":True}
    if command in {"animation-validate", "animation-preview"}:
        from engine import preview_animation_transition, validate_animation_controller
        data = body or {}
        if command == "animation-preview":
            return preview_animation_transition(data["graph"], data["clips"], data["state"], data.get("inputs", {}),
                                                data.get("triggers", []), data.get("finished", False))
        for item in data["items"]:
            try:
                validate_animation_controller(item["graph"], item["clips"])
            except ValueError as error:
                raise ValueError(f"{item['name']}: {error}") from error
        return {"valid": True}
    if command == "vector-inspect":
        from engine.vector import parse_svg
        from xml.etree import ElementTree as ET

        ET.register_namespace("", "http://www.w3.org/2000/svg")
        result = []
        for row in (body or {}).get("files", []):
            source, name = row["source"], row["name"]
            vector = parse_svg(source, name=name)
            element = ET.fromstring(source)
            # Explicit intrinsic size also makes viewBox-only drawings size identically in Chromium.
            element.set("width", str(vector.width))
            element.set("height", str(vector.height))
            if not element.tag.startswith("{"):
                element.set("xmlns", "http://www.w3.org/2000/svg")
            result.append({"width": vector.width, "height": vector.height,
                           "preview": ET.tostring(element, encoding="unicode")})
        return result
    if command == "starters":
        return starter_catalog(include_empty="--include-empty" in args)
    config = json.loads((root / "game.json").read_text(encoding="utf-8"))
    if config.get("starter") == "adventure" and command in {"adventure-inspect","adventure-scenarios","validate","export"}:
        from engine.adventure_assets import inspect_adventure
        from engine.project import project_manifest
        if command.startswith("adventure-"):
            campaign, campaign_files = inspect_adventure(root,config,(body or {}).get("data"))
            if command=="adventure-scenarios":
                from engine.adventure_scenarios import run_scenarios
                return {"results":run_scenarios(campaign)}
            return {"valid":True,"dependencies":sorted(campaign_files),"districts":len(campaign.districts)}
        if command=="export":
            return str(export_windows(root,Path(args[0]),runtime_zip=Path(args[1]) if len(args)>1 else None))
        manifest=project_manifest(root)
        if not manifest.complete: raise ValueError(manifest.describe(root))
        return {"valid":True,"message":f"Campaign validated with {len(manifest.files)} game files."}
    if command in {"rule-inspect", "rule-scenarios", "rule-template"}:
        return rule_service(command, root, config, body or {})
    if config.get("rules"):
        from engine.rule_assets import validate_sheet
        dependencies = validate_sheet(root, config)
    else:
        dependencies = []
    if config.get("starter") in STORY_STARTERS:
        from engine.sideview_project import story_dependencies
        dependencies.extend(path.relative_to(root).as_posix() for path in story_dependencies(root, config))
    scenes = [row["path"] for row in config["levels"]]
    # Studio owns this template manifest. Hand-added game modules and audio are kept.
    manifest_path = root / "project.toml"
    with manifest_path.open("rb") as handle:
        old = tomllib.load(handle)
    files = sorted(set(old.get("files", [])) | {"game.json", *config.get("art", {}).values()})
    manifest = discover((root / scene for scene in scenes),
                        files=[root / "main.py", *(root / f for f in set(files) | set(dependencies))], project=root)
    if not manifest.complete:
        raise ValueError(manifest.describe(root))
    if any(part.lower() == ".studio" for entry in manifest.files for part in entry.path.relative_to(root).parts):
        raise ValueError("Draft artwork must be promoted into the game before export.")
    validate_project(root)
    if scenes != old.get("scenes", []) or files != sorted(old.get("files", [])):
        content = "scenes = " + json.dumps(scenes, ensure_ascii=False) + "\nfiles = " + json.dumps(files, ensure_ascii=False) + "\n"
        with NamedTemporaryFile(mode="w", dir=root, suffix=".tmp", encoding="utf-8", delete=False) as tmp:
            tmp.write(content)
        staged = Path(tmp.name)
        try:
            staged.replace(manifest_path)
        finally:
            staged.unlink(missing_ok=True)
    if command == "validate":
        return {"valid": True, "message": f"{len(scenes)} levels validated; {len(manifest.files)} game files."}
    if command == "export":
        return str(export_windows(root, Path(args[0]), runtime_zip=Path(args[1]) if len(args) > 1 else None))
    raise ValueError("Unknown Studio command")


if __name__ == "__main__":
    try:
        body = json.load(sys.stdin) if sys.argv[1].startswith(("rule-", "animation-","adventure-","material-")) or sys.argv[1] in ("vector-inspect", "mechanic-preview", "scene-asset-inspect","emitter-inspect") else None
        result = run(sys.argv[1], Path(sys.argv[2]).resolve(), sys.argv[3:], body)
        print(json.dumps(result))
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, IndexError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
