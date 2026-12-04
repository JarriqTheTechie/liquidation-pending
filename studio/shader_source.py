"""Resolve project HLSL helper declarations and retain their author-facing file/line mapping."""

from hashlib import sha256
from pathlib import Path, PurePosixPath
import re

from engine.assets import AssetDirectory


def resolve_sources(root: Path, source: str, source_file: str | None, overrides: dict):
    assets=AssetDirectory(root)
    hashes={}
    headers=[]
    included=set()
    active=set()

    def name(path):
        if not isinstance(path,str) or any(ch in path for ch in ('"',':','\\','\0')) or PurePosixPath(path).is_absolute():
            raise ValueError("Choose a project-relative shader source")
        return assets._path(path).relative_to(assets.root).as_posix()

    def visit(file,contents):
        active.add(file)
        hashes[file]=sha256(contents.encode("utf8")).hexdigest()
        if len(hashes)>64 or len(contents)>65536 or "\0" in contents:
            raise ValueError(f"{file}: shader sources allow up to 64 files of 64 KiB")
        lines=[]
        for i,line in enumerate(contents.splitlines(),1):
            directive=re.fullmatch(r'\s*#\s*include\s+"([^"]+)"\s*(?://.*)?',line)
            if directive:
                try:
                    local=directive.group(1)
                    if PurePosixPath(local).is_absolute(): raise ValueError("Expected a relative include")
                    child=name(str(PurePosixPath(file).parent / local))
                    if not child.lower().endswith(".hlsli"):raise ValueError("Choose a project .hlsli helper")
                    if child in active:raise ValueError(f"Circular include of {child}")
                    if child not in included:
                        data=overrides[child] if child in overrides else assets._path(child).read_bytes().decode("utf8")
                        if not isinstance(data,str):raise ValueError("Expected helper source text")
                        headers.append(f'#line 1 "{child}"\n'+visit(child,data))
                        included.add(child)
                except (OSError,ValueError) as error:
                    raise ValueError(f"{file}:{i}: {error}") from error
                lines.append("")
            elif line.strip()=="#pragma once":
                lines.append("")
            elif "#" in line.split("//",1)[0] or line.rstrip().endswith("\\"):
                raise ValueError(f'{file}:{i}: use #include "relative/helper.hlsli" for project helper functions')
            else:
                lines.append(line)
        active.remove(file)
        return "\n".join(lines)

    file=name(source_file) if source_file else "material.hlsl"
    if not file.lower().endswith(".hlsl"):raise ValueError("Choose an .hlsl material source")
    body=visit(file,source)
    if not source_file:hashes.pop(file)
    return file,body,"\n".join(headers),hashes
