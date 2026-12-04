"""Portable compiled sprite fragments stored together with their editable HLSL source."""

from base64 import b64decode
from dataclasses import dataclass, field
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .assets import TextureData


@dataclass(frozen=True, slots=True)
class Material2D:
    digest: str
    parameters: tuple[float, ...]
    programs: dict[str, dict[str, bytes]] = field(compare=False, repr=False)
    textures: tuple[str | None, ...] = ()
    images: tuple["TextureData", ...] = field(default=(),compare=False,repr=False)
    samples_art: bool = False
    normal_slot: bool = False
    source_hashes: tuple[tuple[str,str],...] = ()

    def check_source(self, name: str, file: Path, expected: str) -> None:
        if file.is_file() and sha256(file.read_bytes()).hexdigest()!=expected:
            raise ValueError(f"{name} changed since the material compiled. Compile and save its material before exporting.")

    @classmethod
    def load(cls, path: Path) -> "Material2D":
        try:
            raw = path.read_bytes()
            doc = json.loads(raw)
            if doc["format"] != "sprite-material-1":
                raise ValueError("expected a version 1 sprite material")
            parameters = tuple(doc["parameters"])
            if len(parameters) != 4 or any(type(v) not in (float, int) or not isfinite(v) or abs(v) > 1e30 for v in parameters):
                raise ValueError("expected four finite material parameters")
            programs = {}
            for program in ("sprite", "vector"):
                blobs = {fmt: b64decode(doc["programs"][program][fmt], validate=True) for fmt in ("dxil", "spv", "metal")}
                if not (blobs["dxil"].startswith(b"DXBC") and blobs["spv"].startswith(bytes.fromhex("03022307"))
                        and b"fragment_main(" in blobs["metal"]):
                    raise ValueError(f"invalid compiled {program} shader")
                programs[program] = blobs
            slots=doc.get("textureSlots",0)
            if slots not in (0,2):
                raise ValueError("Unsupported material texture layout")
            textures=doc.get("textures",[None]*slots)
            if not isinstance(textures,list) or len(textures)!=slots or any(
                v is not None and (not isinstance(v,str) or Path(v).suffix.lower() not in (".png",".svg")) for v in textures):
                raise ValueError("Expected material texture inputs as project PNG or SVG references")
            hashes=doc.get("sourceDigests",{})
            if any(k in doc for k in ("sourceFile","sourceDependencies","sourceDigests")):
                helpers=doc.get("sourceDependencies")
                if (not isinstance(doc.get("sourceFile"),str) or not doc["sourceFile"].lower().endswith(".hlsl")
                        or not isinstance(helpers,list) or any(not isinstance(h,str) or not h.lower().endswith(".hlsli") for h in helpers)):
                    raise ValueError("Invalid material shader source or helper name")
                names=[doc["sourceFile"],*helpers]
                if (any(Path(n).is_absolute() or ":" in n or "\\" in n or ".." in n.split("/") for n in names)
                        or not isinstance(hashes,dict) or set(hashes)!=set(names)
                        or any(not isinstance(v,str) or not re.fullmatch("[a-f0-9]{64}",v) for v in hashes.values())):
                    raise ValueError("Invalid material source dependency list")
            samples=doc.get("samplesArt",any(word in doc["source"] for word in ("sample_at","source_bounds","texel_size")))
            return cls(sha256(raw).hexdigest(),parameters,programs,tuple(textures),samples_art=bool(samples),normal_slot=bool(doc.get("normalSlot")),
                source_hashes=tuple(hashes.items()))
        except (ValueError, TypeError, KeyError, OSError) as error:
            raise ValueError(f"{path}: {error}") from error
