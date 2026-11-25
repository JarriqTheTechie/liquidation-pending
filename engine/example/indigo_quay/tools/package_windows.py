"""Build a self-contained, relocatable Windows x64 ZIP of the playable game."""

import argparse
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path
from shutil import copy2, copytree, which
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from engine.windows_export import export_windows

GAME = Path(__file__).resolve().parents[1]
EXAMPLES = GAME.parent
ARCHIVE_NAME = "Indigo-Quay-Windows-x64.zip"
SHARED_MODULES = (
    "__init__",
    "duel",
    "duel_blades",
    "duel_moves",
    "duel_trials",
    "effects",
    "render_poses",
    "renderer",
    "shrine",
)


def install_shaders(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True)
    for binary in sorted(source.glob("*.spv")):
        for suffix in (".spv", ".dxil"):
            copy2(binary.with_suffix(suffix), destination)


def compile_launcher(destination: Path) -> None:
    zig = which("zig")
    if zig:
        compiler = [zig, "cc"]
    elif find_spec("ziglang"):
        compiler = [sys.executable, "-m", "ziglang", "cc"]
    else:
        raise SystemExit(
            "Building the launcher requires Zig or the ziglang Python build dependency."
        )
    subprocess.run(
        [
            *compiler,
            "-target",
            "x86_64-windows-gnu",
            "-Os",
            "-s",
            "-municode",
            "-Wl,--subsystem,windows",
            "-Wall",
            "-Wextra",
            "-Werror",
            str(GAME / "tools/windows/launcher.c"),
            "-o",
            str(destination),
            "-luser32",
        ],
        cwd=destination.parent,
        check=True,
    )


def package(output: Path, runtime_zip: Path | None) -> None:
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix="indigo-pack-") as temporary:
        work = Path(temporary)
        project = work / "bootstrap"
        project.mkdir()
        (project / "project.toml").write_text("files = []\n", encoding="utf-8")
        (project / "main.py").write_text(
            "from engine.example.indigo_quay.__main__ import main\n\nmain()\n",
            encoding="utf-8",
        )
        portable = work / "Indigo Quay"
        # Reuse the engine's pinned interpreter, native DLLs, licenses and shader installer.
        export_windows(project, portable, runtime_zip=runtime_zip)
        examples = portable / "runtime/engine/example"
        examples.mkdir()
        copy2(EXAMPLES / "__init__.py", examples)
        shared = examples / "stormbell"
        shared.mkdir()
        for module in SHARED_MODULES:
            copy2(EXAMPLES / "stormbell" / (module + ".py"), shared)
        install_shaders(EXAMPLES / "stormbell/shaders", shared / "shaders")
        game = examples / "indigo_quay"
        game.mkdir()
        for module_path in sorted(GAME.glob("*.py")):
            copy2(module_path, game)
        copytree(GAME / "assets", game / "assets")
        install_shaders(GAME / "shaders", game / "shaders")
        compile_launcher(portable / "Indigo Quay.exe")
        copy2(GAME / "tools/windows/PLAY.txt", portable / "PLAY.txt")

        # Keep the previously published archive usable until the new one is complete.
        archive = work / ARCHIVE_NAME
        with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=6) as bundle:
            for file in sorted(path for path in portable.rglob("*") if path.is_file()):
                bundle.write(file, file.relative_to(work))
        with ZipFile(archive) as bundle:
            damaged = bundle.testzip()
            if damaged:
                raise ValueError(f"Archive verification failed for {damaged}")
        archive.replace(output)
    print(f"{output} ({output.stat().st_size:,} bytes)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=EXAMPLES.parents[1] / "dist" / ARCHIVE_NAME
    )
    parser.add_argument(
        "--runtime-zip",
        type=Path,
        help="Use the official embeddable runtime ZIP cached for the engine exporter.",
    )
    args = parser.parse_args()
    package(args.output, args.runtime_zip)


if __name__ == "__main__":
    main()
