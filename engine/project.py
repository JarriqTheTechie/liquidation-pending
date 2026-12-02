"""Create projects and discover the files to ship with a standalone game."""

from collections.abc import Iterable
from dataclasses import dataclass
import json
from os.path import abspath
from pathlib import Path
import tomllib

from .assets import AssetDirectory
from .scene_file import _field, _record, _records, _string, load_scene


_STARTUP = "import engine\nengine.run()\n"
_CONFIG = """# Paths are relative to this file. main.py is always included.
# List scene JSON files to include their referenced prefabs, GLBs and sprite/model textures.
scenes = []
# List any additional game modules, audio, data or licenses loaded by game code.
files = []
"""


def create_project(directory: Path) -> None:
    """Fill in missing starter files, preserving existing project files."""
    directory.mkdir(parents=True, exist_ok=True)
    for name, contents in (("main.py", _STARTUP), ("project.toml", _CONFIG)):
        path = directory / name
        try:
            stream = path.open("x", encoding="utf-8", newline="\n")
        except FileExistsError:
            if not path.is_file():
                raise
        else:
            with stream:
                stream.write(contents)


@dataclass(frozen=True)
class Dependency:
    path: Path
    references: tuple[str, ...]
    size: int | None


@dataclass(frozen=True)
class Manifest:
    files: tuple[Dependency, ...]

    @property
    def size(self) -> int:
        return sum(f.size for f in self.files if f.size is not None)

    @property
    def complete(self) -> bool:
        return all(f.size is not None for f in self.files)

    def describe(self, root: Path) -> str:
        lines: list[str] = []
        for item in self.files:
            size = "missing" if item.size is None else f"{item.size} bytes"
            path = item.path.relative_to(root) if item.path.is_relative_to(root) else item.path
            lines.append(f"{path.as_posix()} ({size})")
            lines.extend(f"  {ref}" for ref in item.references)
        lines.append(f"Total present: {self.size} bytes")
        return "\n".join(lines)


def _check_project_path(path: Path, project: Path | None) -> Path:
    resolved = path.resolve()
    if project is not None:
        if not resolved.is_relative_to(project):
            raise ValueError(f"{path} lies outside project {project}")
        if resolved != Path(abspath(path)):
            raise ValueError(f"Export needs an ordinary project path: {path} redirects to {resolved}")
    return resolved


def discover(scenes: Iterable[Path], *, files: Iterable[Path] = (), project: Path | None = None) -> Manifest:
    """Collect every reference before reporting missing files. GLB images are embedded."""
    references: dict[Path, set[str]] = {}

    if project is not None:
        project = project.resolve()

    def add_asset(assets: AssetDirectory, name: Path, origin: str) -> Path:
        source = assets._path(name)
        _check_project_path(assets.root / name, project)
        references.setdefault(source, set()).add(origin)
        return source

    levels = tuple(dict.fromkeys(_check_project_path(p, project) for p in scenes))
    for path in files:
        references.setdefault(_check_project_path(path, project), set()).add("project file")
    for source in levels:
        label = source.relative_to(project).as_posix() if project else str(source)
        references.setdefault(source, set()).add("scene")
        if not source.is_file():
            continue
        with _field(label):
            scene = _record(json.loads(source.read_text(encoding="utf-8")))
            root = Path(_string(scene["asset_root"]))
            if root.anchor:
                raise ValueError("asset_root must be relative to the scene")
            assets = AssetDirectory(_check_project_path(source.parent / root, project))
            mechanics = _record(scene.get("mechanics", {}))
            graphics = _record(mechanics.get("graphics", {}))
            if graphics:
                graphic_assets = AssetDirectory(project) if project is not None and project != assets.root else assets
                for key, name in graphics.items():
                    origin = f"{label} -> mechanic graphic {key!r}"
                    with _field(origin):
                        add_asset(graphic_assets, Path(_string(name)), origin)
            if "world2d" in scene:
                with _field("world2d"):
                    section = _record(scene["world2d"])
                    for index, node in enumerate(_records(section.get("entities", []), "entities")):
                        if "animation_controller" in node:
                            name = node.get("name", f"entities[{index}]")
                            origin = f"{label} -> {node.get('kind')} {name!r} -> animation controller"
                            with _field(origin):
                                add_asset(assets, Path(_string(node["animation_controller"])), origin)
                        if node.get("kind") in ("sprite", "tile_layer"):
                            name = node.get("name", f"entities[{index}]")
                            origin = f"{label} -> {node['kind']} {name!r}"
                            with _field(origin):
                                source_row = _record(node["tileset"]) if node["kind"] == "tile_layer" else node
                                add_asset(assets, Path(_string(source_row["texture"])), origin)
                        elif node.get("kind") == "rig":
                            name = node.get("name", f"entities[{index}]")
                            origin = f"{label} -> rig {name!r}"
                            with _field(origin):
                                definition = add_asset(assets, Path(_string(node["rig"])), origin)
                                if definition.is_file():
                                    rig = _record(json.loads(definition.read_bytes()))
                                    for part in _records(rig["parts"], "parts"):
                                        add_asset(assets, Path(_string(part["texture"])), f"{origin} -> part {part['id']!r}")
            for index, entry in enumerate(_records(scene.get("models", []) if scene.get("version") in (13, 14, 15, 16) else scene["models"], "models")):
                placement = str(entry.get("name", f"models[{index}]"))
                origin = f"{label} -> placement {placement!r}"
                with _field(origin):
                    for i, lod in enumerate(_records(entry.get("lods", []), "lods")):
                        add_asset(assets, Path(_string(lod["path"])), f"{origin} -> lods[{i}]")
                    base = Path()
                    if "prefab" in entry:
                        prefab = _string(entry["prefab"])
                        origin += f" -> prefab {prefab!r}"
                        definition = add_asset(assets, Path(prefab), origin)
                        if not definition.is_file():
                            continue
                        base = definition.parent.relative_to(assets.root)
                        with _field(prefab):
                            entry = _record(json.loads(definition.read_text(encoding="utf-8")))
                            model = _string(entry["model"])
                    else:
                        model = _string(entry["path"])
                    for value in (model, entry.get("texture")):
                        if value is not None:
                            child = Path(_string(value))
                            if child.anchor:
                                raise ValueError(f"expected a relative asset path, got {child}")
                            add_asset(assets, base / child, origin)
    manifest = Manifest(tuple(Dependency(path, tuple(sorted(refs)), path.stat().st_size if path.is_file() else None)
                              for path, refs in sorted(references.items())))
    if manifest.complete:
        for source in levels:
            load_scene(source)
    return manifest


def project_manifest(directory: Path) -> Manifest:
    """Read the generated project's explicit list of levels and additional loose files."""
    root = directory.resolve()
    settings = root / "project.toml"
    with settings.open("rb") as stream:
        config = tomllib.load(stream)
    unknown = config.keys() - {"scenes", "files"}
    if unknown:
        raise ValueError(f"{settings}: unknown field {min(unknown)!r}")
    def paths(key: str) -> list[Path]:
        values = config.get(key, [])
        if not isinstance(values, list):
            raise ValueError(f"{settings}: {key} must be a list of relative file paths")
        result: list[Path] = []
        for value in values:
            relative = Path(_string(value))
            if relative.anchor:
                raise ValueError(f"{settings}: expected a relative project path, got {relative}")
            result.append(root / relative)
        return result

    files = paths("files")
    if root / "game.json" in files:
        from .rule_assets import validate_sheet
        from .starters import STARTERS, STORY_STARTERS
        try:
            game = json.loads((root / "game.json").read_text(encoding="utf-8"))
        except (ValueError, UnicodeError):
            game = None  # Generic projects own the contents of their loose files.
        if isinstance(game, dict) and game.get("starter") in STARTERS and "rules" in game:
            files.extend(root / name for name in validate_sheet(root, game))
        if isinstance(game, dict) and game.get("starter") in STORY_STARTERS:
            from .sideview_project import story_dependencies
            files.extend(story_dependencies(root, game))
        if isinstance(game, dict) and game.get("starter") == "adventure":
            from .adventure_assets import inspect_adventure
            loose = tuple(path.relative_to(root).as_posix() for path in files)
            _, dependencies = inspect_adventure(root,game,loose_files=loose)
            files.extend(root / name for name in dependencies)
    return discover(paths("scenes"), files=[root / "main.py", *files], project=root)
