"""Runtime files needed by a data-authored rule sheet, including presentation cues."""

import json
from pathlib import Path
from typing import Any


def sound_references(root: Path, document: dict[str, Any]) -> tuple[set[str], list[dict[str, Any]]]:
    paths: set[str] = set()
    problems = []
    root = root.resolve()
    for index, rule in enumerate(document.get("rules", [])):
        if not isinstance(rule, dict):
            continue
        active = rule.get("enabled", True)
        for branch in ("then", "else"):
            actions = rule.get(branch)
            if not isinstance(actions, list):
                continue
            for position, action in enumerate(actions):
                if not isinstance(action, dict) or action.get("type") != "sound.play":
                    continue
                name = action.get("target")
                if not isinstance(name, str):
                    continue
                path = Path(name)
                issue = ""
                if (path.suffix.lower() != ".wav" or path.anchor
                    or any(part.lower() in ("..", ".studio") for part in path.parts)
                    or not (root / path).resolve().is_relative_to(root)):
                    issue = f"Invalid project WAV reference: {name!r}"
                elif not (root / path).is_file():
                    issue = f"Missing project WAV: {name}"
                elif active:
                    paths.add(path.as_posix())
                if issue:
                    problems.append({"ruleId": rule.get("id", ""), "path": f"rules[{index}].{branch}[{position}].target",
                                     "severity": "error" if active else "warning", "message": issue})
    return paths, problems


def rule_files(root: Path, config: dict[str, Any]) -> list[str]:
    if "rules" not in config:
        return []
    if config["rules"] != "rules.json":
        raise ValueError("Expected a project-relative rules.json")
    document = json.loads((root / "rules.json").read_text(encoding="utf-8"))
    paths, problems = sound_references(root, document)
    for problem in problems:
        if problem["severity"] == "error":
            raise ValueError(problem["message"])
    return sorted({"rules.json", *paths})


def load_rule_rooms(root: Path, config: dict[str, Any], documents: dict[str, Any] | None = None,
                    rigs: dict[str, Any] | None = None) -> dict[str, Any]:
    """Attach external rig clip names to the in-memory scene records used by rule validation."""
    root = root.resolve()
    rooms = {}
    for entry in config["levels"]:
        scene = (root / entry["path"]).resolve()
        if not scene.is_relative_to(root):
            raise ValueError("Room path leaves the project")
        doc = documents[entry["id"]] if documents is not None else json.loads(scene.read_bytes())
        section = doc.get("world2d", {})
        if any(entity.get("kind")=="scene_instance" for entity in section.get("entities",())):
            from .assets import AssetDirectory
            from .scene_branches import expand_scene_branches
            section = expand_scene_branches(section,AssetDirectory((scene.parent / doc["asset_root"]).resolve()),len(doc.get("models",[])))
        entities = []
        for node in section.get("entities", []):
            if node.get("kind") == "rig":
                asset_root = (scene.parent / doc["asset_root"]).resolve()
                path = (asset_root / node["rig"]).resolve()
                if (Path(node["rig"]).anchor or not asset_root.is_relative_to(root) or not path.is_relative_to(asset_root)
                        or path.suffix.lower() != ".json"):
                    raise ValueError(f"Invalid rig asset {node['rig']!r}")
                key = path.relative_to(root).as_posix()
                rig = rigs[key] if rigs is not None and key in rigs else json.loads(path.read_bytes())
                node = {**node, "clips": rig["clips"]}
            entities.append(node)
        rooms[entry["id"]] = {**doc, "world2d": {**section, "entities": entities}}
    return rooms


def validate_sheet(root: Path, config: dict[str, Any]) -> list[str]:
    from .rules import validate_rules
    if "rules" not in config:
        return []
    if config["rules"] != "rules.json":
        raise ValueError("Expected rules.json as the project's rule file")
    sheet = json.loads((root / "rules.json").read_text(encoding="utf-8"))
    if not isinstance(sheet, dict):
        raise ValueError("Expected a rule sheet in rules.json")
    rooms = load_rule_rooms(root, config)
    validate_rules(sheet, rooms=rooms, starter=config.get("starter", "bellhop"))
    if config.get("rulesAdapter") != 1 and any(r.get("enabled", True) for r in sheet.get("rules", [])):
        raise ValueError("Bind engine.rule_play.StarterRulePlay in the gameplay scripts and set rulesAdapter to 1 in game.json.")
    return rule_files(root, config)
