"""Build the independent Orbital Deco project from Lumenwake's shared game and room data."""

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parent
GARDEN = ROOT.parent / "lumenwake"


def materialize(destination: Path) -> Path:
    """Create an editable project with local sources, art, scenarios and audio."""
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        project = Path(temporary) / "project"
        project.mkdir()
        for name in ("main.py", "game.py", "presentation.py", "campaign.py", "capture.py", "rules.json"):
            shutil.copyfile(GARDEN / name, project / name)
        shutil.copyfile(ROOT / "README.md", project / "README.md")
        for name in ("art", "rigs"):
            shutil.copytree(ROOT / name, project / name)
        for name in ("ui", "sound", "controllers"):
            shutil.copytree(GARDEN / name, project / name)
        (project / ".studio").mkdir()
        for name in ("rule-tests.json", "route-replay.json"):
            shutil.copyfile(GARDEN / ".studio" / name, project / ".studio" / name)
        config = json.loads((GARDEN / "game.json").read_bytes())
        config.update(title="Lumenwake: Orbital Deco", artProfile="vector", saveId="lumenwake-orbital-deco-v1")
        config["art"] = {role: str(Path(name).with_suffix(".svg")).replace("\\", "/")
                         for role, name in config["art"].items()}
        config["art"].update(spark_glow="art/gleam.svg", pollen_veil="art/pollen-veil.svg",
                             bloom_petal="art/bloom-petal.svg")
        (project / "game.json").write_text(json.dumps(config, indent=2)+"\n", encoding="utf-8")
        (project / "levels").mkdir()
        for room in config["levels"]:
            level = json.loads((GARDEN / room["path"]).read_bytes())
            for node in level["world2d"]["entities"]:
                if node.get("name") == "courier":
                    previous = node.copy()
                    node.clear()
                    node.update(kind="rig", name="courier", transform=previous["transform"], layer=previous["layer"],
                                rig="rigs/seedkeeper.json", animation_controller=previous["animation_controller"])
                elif node["kind"] == "tile_layer":
                    node["tileset"]["texture"] = "art/tiles.svg"
                elif node["kind"] == "sprite":
                    node["texture"] = node["texture"].removesuffix(".png") + ".svg"
            (project / room["path"]).write_text(json.dumps(level, indent=2)+"\n", encoding="utf-8")
        scenes = [room["path"] for room in config["levels"]]
        files = sorted(file.relative_to(project).as_posix() for file in project.rglob("*") if file.is_file()
                       and not file.relative_to(project).parts[0].startswith(".")
                       and file.name not in {"main.py", "README.md"} and file.relative_to(project).as_posix() not in scenes)
        (project / "project.toml").write_text(f"scenes = {json.dumps(scenes)}\nfiles = {json.dumps(files)}\n", encoding="utf-8")
        project.rename(destination)
    return destination
