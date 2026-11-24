"""Compile Alderwatch's sun and surface shaders for the engine's three GPU backends."""

import argparse
import subprocess
from pathlib import Path


def build(dxc: str, spirv_cross: str) -> None:
    folder = Path(__file__).resolve().parent
    for render_pass in ("forest", "trail", "rain", "water", "bank"):
        for stage, target in (("vertex", "vs_6_0"), ("fragment", "ps_6_0")):
            entry = f"{render_pass}_{stage}"
            source = (
                f"{render_pass}.hlsl"
                if render_pass in ("trail", "rain", "water", "bank")
                else "forest.hlsl"
            )
            compiler = [dxc, "-WX", "-O3", "-T", target, "-E", entry, source]
            subprocess.run([*compiler, "-Fo", entry + ".dxil"], cwd=folder, check=True)
            subprocess.run(
                [*compiler, "-spirv", "-Fo", entry + ".spv"], cwd=folder, check=True
            )
            subprocess.run(
                [
                    spirv_cross,
                    entry + ".spv",
                    "--msl",
                    "--msl-version",
                    "20100",
                    "--msl-decoration-binding",
                    "--output",
                    entry + ".metal",
                ],
                cwd=folder,
                check=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dxc", default="dxc")
    parser.add_argument("--spirv-cross", default="spirv-cross")
    options = parser.parse_args()
    build(options.dxc, options.spirv_cross)
