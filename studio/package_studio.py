"""Bundle the desktop editor, its 2D starters and an offline Windows exporter."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile


STUDIO = Path(__file__).resolve().parent
ROOT = STUDIO.parent
sys.path.insert(0, str(ROOT))
from engine.project import project_manifest
from engine.windows_export import _DIGEST, _RUNTIME, _URL, _install_engine, _install_runtime
from shader_tools import install as install_shader_tools


def _install_template(resources: Path, template: str, identity: str) -> None:
    source = ROOT / "engine" / "example" / template
    target_folder = resources / "templates" / identity
    manifest = project_manifest(source)
    if not manifest.complete:
        raise ValueError(manifest.describe(source))
    for item in [source / "project.toml", *(entry.path for entry in manifest.files)]:
        target = target_folder / item.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(item, target)
    if (source / ".blank").is_dir():
        shutil.copytree(source / ".blank", target_folder / ".blank")
    subprocess.run([resources / "runtime" / "python.exe", "-B", resources / "service.py",
                    "validate", target_folder], cwd=resources, check=True)


def editor_package(destination: Path, runtime_zip: Path | None) -> None:
    destination = destination.resolve()
    archive = destination.with_name(destination.name + ".zip")
    if destination.exists() or archive.exists():
        raise FileExistsError(f"Choose a new package destination: {destination}")
    npm = shutil.which("npm.cmd")
    if sys.platform != "win32" or not npm:
        raise RuntimeError("Packaging requires Windows x64, Node.js and npm.")
    subprocess.run([npm, "run", "build"], cwd=STUDIO, check=True)
    electron = STUDIO / "node_modules" / "electron"
    if not (electron / "dist" / "electron.exe").is_file():
        subprocess.run(["node", electron / "install.js"], cwd=STUDIO, check=True)
    if runtime_zip is None:
        runtime_zip = STUDIO / ".pack" / _RUNTIME
        if not runtime_zip.is_file():
            runtime_zip.parent.mkdir(exist_ok=True)
            with urlopen(_URL, timeout=60) as response:
                data = response.read()
            if sha256(data).hexdigest() != _DIGEST:
                raise ValueError("Downloaded Python runtime checksum mismatch")
            runtime_zip.write_bytes(data)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        folder = Path(temporary) / destination.name
        shutil.copytree(electron / "dist", folder)
        (folder / "electron.exe").rename(folder / "Liquidation Studio.exe")
        shutil.copyfile(STUDIO / "Launch.cmd", folder / "Launch.cmd")
        resources = folder / "resources"
        (resources / "default_app.asar").unlink(missing_ok=True)
        app = resources / "app"
        app.mkdir()
        package = json.loads((STUDIO / "package.json").read_text("utf-8"))
        (app / "package.json").write_text(json.dumps({k: package[k] for k in
            ("name", "productName", "version", "main")}), encoding="utf-8")
        for directory in ("desktop", "dist"):
            shutil.copytree(STUDIO / directory, app / directory)
        shutil.copyfile(STUDIO / "service.py", resources / "service.py")
        shutil.copyfile(STUDIO / "material_compiler.py", resources / "material_compiler.py")
        shutil.copyfile(STUDIO / "material_preview.py", resources / "material_preview.py")
        shutil.copyfile(STUDIO / "shader_source.py", resources / "shader_source.py")
        install_shader_tools(resources / "shader-tools")
        _install_runtime(resources / "runtime", runtime_zip)
        _install_engine(resources / "runtime" / "engine")
        shutil.copyfile(runtime_zip, resources / "python-runtime.zip")
        from engine.starters import starter_catalog
        for starter in starter_catalog(include_empty=True):
            _install_template(resources, str(starter["template"]), str(starter["id"]))
            variants = starter.get("fighterRules")
            if isinstance(variants, list):
                for variant in variants:
                    if "template" in variant:
                        _install_template(resources, variant["template"], variant["template"])
        zipped = Path(temporary) / archive.name
        with ZipFile(zipped, "w", compression=ZIP_DEFLATED, compresslevel=4, strict_timestamps=False) as bundle:
            for file in sorted(folder.rglob("*")):
                if file.is_file():
                    bundle.write(file, Path(folder.name) / file.relative_to(folder))
        folder.rename(destination)
        zipped.rename(archive)
    print(destination / "Liquidation Studio.exe")
    print(archive)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "Liquidation-Studio-Windows-x64")
    parser.add_argument("--runtime-zip", type=Path, help="Official embeddable Windows x64 Python archive")
    options = parser.parse_args()
    editor_package(options.output, options.runtime_zip)
