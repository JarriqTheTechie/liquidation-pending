"""Build a relocatable Windows x64 game folder from the installed engine."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
from shutil import copyfile
import sysconfig
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

from .native import COLLISION_LIBRARY, VECTOR_LIBRARY
from .project import project_manifest


# Published SHA-256 of the unmodified Windows embeddable package (64-bit).
# https://www.python.org/downloads/release/python-31410/
_RUNTIME = "python-3.14.10-embed-amd64.zip"
_URL = f"https://www.python.org/ftp/python/3.14.10/{_RUNTIME}"
_DIGEST = "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"
_LAUNCH = r"""@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0game" || exit /b 1
"%~dp0runtime\python.exe" -B main.py %*
set "status=%ERRORLEVEL%"
popd
exit /b %status%
"""


def _install_runtime(destination: Path, archive: Path | None) -> None:
    if archive is None:
        with urlopen(_URL, timeout=60) as response:
            data = response.read()
    else:
        data = archive.read_bytes()
    if sha256(data).hexdigest() != _DIGEST:
        raise ValueError(f"Runtime checksum mismatch. Supply the official {_RUNTIME}")
    with ZipFile(BytesIO(data)) as bundle:
        bundle.extractall(destination)
    # An embeddable runtime ignores the registry, PYTHONPATH and user site-packages.
    (destination / "python314._pth").write_text("python314.zip\n.\n../game\n", encoding="ascii")


def _install_engine(destination: Path) -> None:
    package = Path(__file__).resolve().parent
    shaders = package / "shaders"
    stages = {"vertex", "fragment"} | {p.stem for p in shaders.iterdir() if p.suffix in {".dxil", ".spv"}}
    required = [shaders / f"{stage}.{suffix}" for stage in sorted(stages) for suffix in ("dxil", "spv")]
    required += [package / ".native" / "SDL3.dll", package / ".native" / "LICENSE.txt", COLLISION_LIBRARY, VECTOR_LIBRARY]
    required.append(package / "control_art" / "default.svg")
    required.append(shaders/"edge_smoothing.material.json")
    required += [package / "native" / "vector_vendor" / library / "LICENSE.txt" for library in ("nanosvg", "libtess2")]
    for source in [*package.glob("*.py"), *(package / "native").glob("*.py"), *required]:
        target = destination / source.relative_to(package)
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(source, target)


def export_windows(project: Path, destination: Path, *, runtime_zip: Path | None = None) -> Path:
    """Publish a new folder only after every project and runtime file has been copied."""
    if sysconfig.get_platform() != "win-amd64":
        raise ValueError("Export requires the Windows x64 engine install")
    project, destination = project.resolve(), destination.resolve()
    if destination.exists():
        raise FileExistsError(f"Export folder already exists: {destination}")
    manifest = project_manifest(project)
    if not manifest.complete:
        raise ValueError(manifest.describe(project))
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        folder = Path(temporary) / "export"
        runtime = folder / "runtime"
        _install_runtime(runtime, runtime_zip)
        _install_engine(runtime / "engine")
        for item in manifest.files:
            target = folder / "game" / item.path.relative_to(project)
            target.parent.mkdir(parents=True, exist_ok=True)
            copyfile(item.path, target)
        launcher = _LAUNCH.replace("-B main.py", "-B -m engine.scene_catalog") if (project/"scene-catalog.json").is_file() else _LAUNCH
        (folder / "Launch.cmd").write_text(launcher, encoding="ascii", newline="\r\n")
        folder.rename(destination)
    return destination / "Launch.cmd"
