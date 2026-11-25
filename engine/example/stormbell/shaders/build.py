"""Compile the Stormbell character passes using DXC and SPIRV-Cross."""

import argparse
import subprocess
from pathlib import Path


def build(dxc: str, cross: str) -> None:
    folder = Path(__file__).resolve().parent
    for name, stage in (
        ("vertex_main", "vs"),
        ("anime_fragment", "ps"),
        ("ink_vertex", "vs"),
        ("ink_fragment", "ps"),
    ):
        args = [dxc, "-WX", "-O3", "-T", stage + "_6_0", "-E", name, "character.hlsl"]
        subprocess.run([*args, "-Fo", name + ".dxil"], cwd=folder, check=True)
        subprocess.run([*args, "-spirv", "-Fo", name + ".spv"], cwd=folder, check=True)
        subprocess.run(
            [
                cross,
                name + ".spv",
                "--msl",
                "--msl-version",
                "20100",
                "--msl-decoration-binding",
                "--output",
                name + ".metal",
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
