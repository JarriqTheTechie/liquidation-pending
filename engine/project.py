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
# List scene JSON files to include their referenced prefabs, GLBs and textures.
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
            for index, entry in enumerate(_records(scene["models"], "models")):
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

    return discover(paths("scenes"), files=[root / "main.py", *paths("files")], project=root)
