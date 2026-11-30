"""Build and verify the pixel-art showcase project and its standalone Windows export."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.project import project_manifest
from engine.windows_export import _RUNTIME, export_windows
from studio.package_rule_examples import archive
from studio.service import run


def package(output: Path, runtime: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT / "engine/example/bellhop"
    names = ("Bellhop-Studio-Project", "Bellhop-Windows-x64")
    destinations = [output / (name + suffix) for name in names for suffix in ("", ".zip")]
    if existing := next((path for path in destinations if path.exists()), None):
        raise FileExistsError(existing)
    with TemporaryDirectory(dir=output) as tmp:
        stage = Path(tmp)
        project, game = (stage / name for name in names)
        manifest = project_manifest(source)
        if not manifest.complete:
            raise ValueError(manifest.describe(source))
        for file in [source / "project.toml", *(entry.path for entry in manifest.files)]:
            target = project / file.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
        run("validate", project, [])
        launcher = export_windows(project, game, runtime_zip=runtime)
        subprocess.run([str(launcher), "--smoke", "--mute"], cwd=game, timeout=45, check=True)
        subprocess.run([game / "runtime/python.exe", "-B", ROOT / "tests/bellhop_route.py"],
                       cwd=game, timeout=60, check=True)
        archive(project)
        archive(game)
        for path in destinations:
            (stage / path.name).rename(path)
    print(output / names[1] / "Launch.cmd")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/Painted-2D")
    parser.add_argument("--runtime-zip", type=Path, default=ROOT / "studio/.pack" / _RUNTIME)
    args = parser.parse_args()
    package(args.output.resolve(), args.runtime_zip.resolve())
