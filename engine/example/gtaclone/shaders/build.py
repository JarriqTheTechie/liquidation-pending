"""Compile the sample's HLSL for SDL's Direct3D, Vulkan and Metal backends."""
import argparse
from pathlib import Path
import subprocess


def build(dxc: str, spirv_cross: str) -> None:
    folder = Path(__file__).resolve().parent
    for render_pass in ("street", "corona"):
        for stage, target in (("vertex", "vs_6_0"), ("fragment", "ps_6_0")):
            entry = f"{render_pass}_{stage}"
            common = [dxc, "-WX", "-O3", "-T", target, "-E", entry, "street.hlsl"]
            for suffix, flags in (("dxil", []), ("spv", ["-spirv"])):
                subprocess.run([*common, *flags, "-Fo", f"{entry}.{suffix}"], cwd=folder, check=True)
            subprocess.run([spirv_cross, entry + ".spv", "--msl", "--msl-version", "20100",
                            "--msl-decoration-binding", "--output", entry + ".metal"], cwd=folder, check=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dxc", default="dxc")
    cli.add_argument("--spirv-cross", default="spirv-cross")
    options = cli.parse_args()
    build(options.dxc, options.spirv_cross)
