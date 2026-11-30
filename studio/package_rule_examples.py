"""Package the playable rule walkthroughs and their editable Studio projects on Windows."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.example.rule_examples import install_demo
from engine.windows_export import export_windows
from studio.service import run


def archive(folder: Path) -> None:
    with ZipFile(folder.with_suffix(".zip"), "x", compression=ZIP_DEFLATED, compresslevel=6) as bundle:
        for file in sorted(folder.rglob("*")):
            if file.is_file():
                bundle.write(file, file.relative_to(folder.parent))


def package(output: Path, moonbase: Path, runtime: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    demos = [("Moonbase-Courier", "depot", moonbase), ("Bellhop", "bellhop", ROOT / "engine/example/bellhop")]
    with TemporaryDirectory(dir=output) as tmp:
        stage = Path(tmp)
        for label, starter, source in demos:
            project = stage / (label + "-Rules-Studio-Project")
            game = stage / (label + "-Rules-Windows-x64")
            shutil.copytree(source, project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            if starter == "depot":
                # Accept the known 0.3 game or an up-to-date script. Protect any custom implementation.
                current = ROOT / "engine/example/depot/main.py"
                old = (project / "main.py").read_text(encoding="utf-8")
                if old != current.read_text(encoding="utf-8") and sha256(old.encode()).hexdigest() != (
                        "09942e37b38afdc0bf649d73a25cb890a0214db28668e5d452fb0e0d6fac6727"):
                    raise ValueError("Expected the original Moonbase Courier 0.3 gameplay script.")
                shutil.copyfile(current, project / "main.py")
            install_demo(project)
            run("validate", project, [])
            scenarios = json.loads((project / ".studio/rule-tests.json").read_bytes())
            results = run("rule-scenarios", project, [], {"scenarios": scenarios})
            if not isinstance(results, dict) or not all(r["passed"] for r in results["results"]):
                raise ValueError(f"{label} failed the walkthrough scenarios: {results}")
            launch = export_windows(project, game, runtime_zip=runtime)
            if not launch.is_file() or (game / "game/.studio").exists():
                raise ValueError(f"Unexpected export contents for {game.name}")
            archive(project)
            archive(game)
        entries = list(stage.iterdir())
        for file in entries:
            if (output / file.name).exists():
                raise FileExistsError(output / file.name)
        for file in entries:
            file.rename(output / file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--moonbase", type=Path, default=ROOT / "dist/Moonbase-Courier-Studio-Project")
    parser.add_argument("--runtime-zip", type=Path, default=ROOT / "studio/.pack/python-3.14.10-embed-amd64.zip")
    options = parser.parse_args()
    package(options.output.resolve(), options.moonbase.resolve(), options.runtime_zip.resolve())
