"""From the project root, run python -m engine.native.build."""

from importlib.util import find_spec
from pathlib import Path
from shutil import which
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import COLLISION_LIBRARY


def build_library(destination: Path) -> None:
    source = Path(__file__).with_name("collision.c").resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        output = Path(temporary) / destination.name
        if sys.platform == "win32" and which("cl"):
            command = ["cl", "/nologo", "/std:c11", "/O2", "/W4", "/WX", "/LD",
                       str(source), "/link", f"/OUT:{output}"]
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
            command = [*compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", shared]
            if sys.platform != "win32":
                command.append("-fPIC")
            command.extend([str(source), "-o", str(output)])
        subprocess.run(command, cwd=temporary, check=True)
        output.replace(destination)
    print(f"Built {destination}")


if __name__ == "__main__":
    build_library(COLLISION_LIBRARY)
