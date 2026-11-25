"""Bake the two local render passes with DXC and SPIRV-Cross."""

import argparse
import subprocess
from pathlib import Path


def build(dxc: str, cross: str) -> None:
    folder = Path(__file__).resolve().parent
    for source, name, stage, defines in (
        ("market_surface", "painted", "ps", []),
        ("../../../shaders/surface", "vertex_main", "vs", ["-D", "SKINNED=1"]),
        (
            "../../../shaders/surface",
            "cutout_vertex",
            "vs",
            ["-D", "vertex_main=cutout_vertex"],
        ),
        ("town_vertex", "town_vertex", "vs", []),
        (
            "town_vertex",
            "instance_vertex",
            "vs",
            ["-D", "INSTANCED=1", "-D", "town_vertex=instance_vertex"],
        ),
        ("resolve", "fullscreen", "vs", []),
        ("resolve", "finish", "ps", []),
        ("wind_shadow", "wind_shadow", "vs", []),
        ("wind_shadow", "pigment_depth", "ps", []),
    ):
        opts = [
            dxc,
            "-WX",
            "-O3",
            *defines,
            "-E",
            name,
            "-T",
            stage + "_6_0",
            source + ".hlsl",
        ]
        subprocess.run([*opts, "-Fo", name + ".dxil"], cwd=folder, check=True)
        subprocess.run([*opts, "-spirv", "-Fo", name + ".spv"], cwd=folder, check=True)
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
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dxc", default="dxc")
    cli.add_argument("--spirv-cross", default="spirv-cross")
    args = cli.parse_args()
    build(args.dxc, args.spirv_cross)
