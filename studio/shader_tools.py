"""Install the pinned Windows material compiler and its redistribution notices."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import shutil
from urllib.request import urlopen
from zipfile import ZipFile

STUDIO = Path(__file__).resolve().parent
DXC_ARCHIVE = "dxc_2026_09_29.zip"
DXC_URL = "https://github.com/microsoft/DirectXShaderCompiler/releases/download/v1.9.2609/" + DXC_ARCHIVE
DXC_DIGEST = "ad31b1fc8443175d204f77a611fdb3ef2ec42759bdc2f1167368de24a4a7e7f1"


def install(destination: Path) -> None:
    cached = STUDIO / ".pack" / DXC_ARCHIVE
    if cached.exists():
        archive = cached.read_bytes()
    else:
        with urlopen(DXC_URL, timeout=120) as response:
            archive = response.read()
    if sha256(archive).hexdigest() != DXC_DIGEST:
        raise ValueError("DXC archive checksum mismatch")
    if not cached.exists():
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(archive)
    destination.mkdir(parents=True, exist_ok=True)
    with ZipFile(BytesIO(archive)) as release:
        for name in ("bin/x64/dxc.exe", "bin/x64/dxcompiler.dll",
                     "LICENCE-MIT.txt", "LICENSE-LLVM.txt", "LICENSE-MS.txt"):
            (destination / Path(name).name).write_bytes(release.read(name))
    shutil.copyfile(STUDIO / "vendor" / "dxc" / "DXC-ThirdPartyNotices.txt",destination / "DXC-ThirdPartyNotices.txt")
    vendor = STUDIO / "vendor" / "spirv-cross"
    compiler = vendor / "spirv-cross.exe"
    if sha256(compiler.read_bytes()).hexdigest() != "f58ccb6ed1a2d7eaf3a5d615cc83ff3b65438b14979e94097dab847842287fce":
        raise ValueError("SPIRV-Cross checksum mismatch")
    for source in (compiler, *vendor.glob("*.txt")):
        shutil.copyfile(source, destination / source.name)
    for name in ("sprite.hlsl", "vector.hlsl", "lighting2d.hlsl"):
        shutil.copyfile(STUDIO.parent / "engine" / "shaders" / name, destination / name)


if __name__ == "__main__":
    install(STUDIO / ".pack" / "shader-tools")
