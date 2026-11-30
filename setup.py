"""Build the Windows x64 runtime wheel from this checkout."""

from pathlib import Path
import sys
import sysconfig

from setuptools import Distribution, setup
from setuptools.command.bdist_wheel import bdist_wheel
from setuptools.command.build_py import build_py


class RuntimeDistribution(Distribution):
    def has_ext_modules(self) -> bool:
        return True


class RuntimeBuild(build_py):
    def run(self) -> None:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from engine.native.build import build_library, build_vector_library

        if sysconfig.get_platform() != "win-amd64":
            raise RuntimeError("The bundled SDL3 runtime requires Windows x64")
        super().run()
        root = Path(self.build_lib).resolve() / "engine" / ".native"
        for name in ("SDL3.dll", "LICENSE.txt"):
            if not (root / name).is_file():
                raise RuntimeError(f"Supply engine/.native/{name} from the SDL3 Windows x64 distribution")
        (root / "lp_collision.dll").unlink(missing_ok=True)  # Old build directory from ABI 2.
        build_library(root / "lp_collision_v3.dll")
        build_vector_library(root / "lp_vector_v1.dll")


class RuntimeWheel(bdist_wheel):
    def get_tag(self) -> tuple[str, str, str]:
        return "py3", "none", "win_amd64"


setup(distclass=RuntimeDistribution, cmdclass={"build_py": RuntimeBuild, "bdist_wheel": RuntimeWheel})
