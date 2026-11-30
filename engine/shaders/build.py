"""Rebuild the bundled shaders with Microsoft's dxc executable on PATH."""

from pathlib import Path
import subprocess


def main() -> None:
    directory = Path(__file__).resolve().parent
    for program in ("mesh", "instanced", "overlay", "sprite", "vector", "caster", "receiver", "surface", "masked_depth", "skinned_surface", "skinned_masked_depth"):
        compile_program(directory, program)


def compile_program(directory: Path, program: str) -> None:
    for stage, profile in (("vertex", "vs_6_0"), ("fragment", "ps_6_0")):
        for suffix, options in (("dxil", []), ("spv", ["-spirv"])):
            stem = stage if program == "mesh" else f"{program}_{stage}"
            subprocess.run(
                ["dxc", "-WX", "-O3", "-T", profile, "-E", f"{stage}_main",
                 *options, *(["-D", "SKINNED=1"] if program.startswith("skinned_") else []),
                 "-Fo", f"{stem}.{suffix}", f"{program.removeprefix('skinned_')}.hlsl"],
                cwd=directory, check=True,
            )


if __name__ == "__main__":
    main()
