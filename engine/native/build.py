"""From the project root, run python -m engine.native.build."""

from importlib.util import find_spec
from pathlib import Path
from shutil import which
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import COLLISION_LIBRARY, VECTOR_LIBRARY


def _compile(destination: Path, sources: list[Path], *, external: bool) -> None:
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    include = sources[0].parent / "vector_vendor/libtess2/Include"
    with TemporaryDirectory(dir=destination.parent,ignore_cleanup_errors=True) as temporary:
        output = Path(temporary) / destination.name
        if sys.platform == "win32" and which("cl"):
            command = ["cl", "/nologo", "/std:c11", "/O2", *([] if external else ["/W4","/WX"]), "/LD",
                       *(["/I"+str(include)] if external else []), *map(str,sources), "/link", f"/OUT:{output}"]
        else:
            if sys.platform != "win32" and which("cc"):
                compiler = ["cc"]
            elif which("zig"):
                compiler = ["zig", "cc"]
            elif find_spec("ziglang"):
                compiler = [sys.executable, "-m", "ziglang", "cc"]
            else:
                raise SystemExit("Use an x64 MSVC developer prompt or install ziglang==0.14.1 in this Python environment.")
            shared = "-dynamiclib" if sys.platform == "darwin" else "-shared"
            command = [*compiler, "-std=c11", "-O2", *([] if external else ["-Wall","-Wextra","-Werror"]), shared]
            if sys.platform != "win32":
                command.append("-fPIC")
            if external:
                command.extend(["-I",str(include)])
            command.extend([*map(str,sources), "-o", str(output)])
            if external and sys.platform != "win32":
                command.append("-lm")
        subprocess.run(command, cwd=temporary, check=True)
        output.replace(destination)
    print(f"Built {destination}")


def build_library(destination: Path) -> None:
    _compile(destination, [Path(__file__).with_name("collision.c").resolve()], external=False)


def build_vector_library(destination: Path) -> None:
    root = Path(__file__).resolve().parent
    _compile(destination, [root / "vector.c", *sorted((root / "vector_vendor/libtess2/Source").glob("*.c"))], external=True)


if __name__ == "__main__":
    build_library(COLLISION_LIBRARY)
    build_vector_library(VECTOR_LIBRARY)
