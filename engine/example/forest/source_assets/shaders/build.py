"""Rebuild the inspection material for Direct3D, Vulkan and Metal."""

import argparse
import subprocess
from pathlib import Path


def build(dxc: str, spirv_cross: str) -> None:
    folder = Path(__file__).resolve().parent
    entry = "material_fragment"
    compiler = [dxc, "-WX", "-O3", "-T", "ps_6_0", "-E", entry, "material.hlsl"]
    subprocess.run([*compiler, "-Fo", entry + ".dxil"], cwd=folder, check=True)
    subprocess.run([*compiler, "-spirv", "-Fo", entry + ".spv"], cwd=folder, check=True)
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
    args = parser.parse_args()
    build(args.dxc, args.spirv_cross)
