"""Compile project sprite materials offline using Studio's fixed HLSL shader ABI."""

from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import shutil
import re
from uuid import uuid4

from engine.assets import AssetDirectory
from engine.material2d import Material2D
from shader_source import resolve_sources


def compiler_tools() -> Path:
    studio = Path(__file__).resolve().parent
    packed = studio / "shader-tools"
    if packed.is_dir():
        return packed
    cached = studio / ".pack" / "shader-tools"
    if not (cached / "spirv-cross.exe").is_file():
        from shader_tools import install
        install(cached)
    for name in ("sprite.hlsl", "vector.hlsl", "lighting2d.hlsl"):
        source = studio.parent / "engine" / "shaders" / name
        if source.read_bytes() != (cached / name).read_bytes():
            shutil.copyfile(source, cached / name)
    return cached


def uniform_aliases(schema) -> str:
    if not isinstance(schema,list):
        raise ValueError("Expected a list of shader uniforms")
    widths={"float":1,"int":1,"bool":1,"vec2":2,"vec3":3,"vec4":4,"color":4}
    used=set()
    aliases=[]
    cursor=0
    for field in schema:
        if not isinstance(field,dict):
            raise ValueError("Expected a shader uniform")
        name,kind=field.get("name"),field.get("type")
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,39}",name) or name in used:
            raise ValueError("Uniform names must be unique HLSL identifiers")
        if kind not in widths or widths[kind]+cursor>4:
            raise ValueError("Material uniforms share four numeric channels")
        width=widths[kind]
        value="params."+"xyzw"[cursor:cursor+width]
        hlsl={"bool":"bool","int":"int"}.get(kind,"float"+(str(width) if width>1 else ""))
        if kind=="bool":value+=" != 0"
        if kind=="int":value=f"(int)round({value})"
        aliases.append(f"{hlsl} {name} = {value};")
        used.add(name)
        cursor+=width
    return "\n".join(aliases)


def source_for(program: str, body: str, tools: Path, aliases: str, file: str, headers: str) -> str:
    native = (tools / f"{program}.hlsl").read_text("utf8")
    native = native.replace('#include "lighting2d.hlsl"', (tools / "lighting2d.hlsl").read_text("utf8"))
    native = native.replace("float4 fragment_main(Surface input)", "float4 studio_sample(Surface input)")
    uv = "input.local" if program == "vector" else "(input.uv - input.bounds.xy) / max(input.bounds.zw - input.bounds.xy, 1e-8)"
    lookup = "" if program == "vector" else '''uint iw, ih; image.GetDimensions(iw, ih);
    float2 inset = 0.5 / float2(iw, ih);
    input.uv = clamp(lerp(input.bounds.xy, input.bounds.zw, saturate(uv)), input.bounds.xy+inset, input.bounds.zw-inset);'''
    texel = "float2(0, 0)" if program == "vector" else "rcp(float2(iw,ih) * max(material_input.bounds.zw-material_input.bounds.xy, 1e-8))"
    setup = "" if program == "vector" else "uint iw, ih; image.GetDimensions(iw, ih);"
    resources = "" if program=="sprite" else "\n#ifdef __spirv__\n#define COMBINED [[vk::combinedImageSampler]]\n#else\n#define COMBINED\n#endif\n"
    for index, name in enumerate(("a", "b"), start=2 if program=="sprite" else 0):
        resources += f"""
COMBINED Texture2D<float4> texture_{name} : register(t{index}, space2);
COMBINED SamplerState sampler_{name} : register(s{index}, space2);
float4 sample_{name}(float2 uv) {{ return texture_{name}.SampleLevel(sampler_{name}, saturate(uv), 0); }}
"""
    return native + resources + '''
cbuffer MaterialData : register(b1, space3) { float4 material_parameters; float4 material_clock; };
float4 sample_material(Surface input, float2 uv) {
    ''' + lookup + '''
    return studio_sample(input);
}
#define sample_at(uv) sample_material(material_input, (uv))
''' + headers + '''
#line 1 "sprite-material-wrapper.hlsl"
float4 effect(Surface material_input, float4 color, float2 uv, float time, float4 params) {
    ''' + setup + " float2 texel_size = " + texel + ";\n" + ("    float4 source_bounds = material_input.bounds;\n" if program=="sprite" else "    float4 source_bounds = float4(0,0,1,1);\n") + '''
''' + aliases + '''
#line 1 "''' + file + '''"
''' + body + '''
#line 1 "sprite-material-wrapper.hlsl"
}
float4 fragment_main(Surface input) : SV_Target0 {
    return effect(input, studio_sample(input), ''' + uv + ''', material_clock.x, material_parameters);
}
'''


def run_tool(arguments: list[str | Path], cwd: Path) -> None:
    result = subprocess.run(arguments, cwd=cwd, capture_output=True, encoding="utf8", errors="replace",
                            timeout=45, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise ValueError((result.stderr or result.stdout or "Shader compilation failed").strip()[:8000])


def compile_material(root: Path, body: dict) -> dict:
    source = body.get("source")
    if not isinstance(source, str) or not source.strip() or len(source) > 12000:
        raise ValueError("Enter a shader body of up to 12,000 characters")
    file,expanded,headers,hashes=resolve_sources(root,source,body.get("sourceFile"),body.get("sourceOverrides",{}))
    tools = compiler_tools()
    schema=body.get("uniforms",[])
    aliases=uniform_aliases(schema)
    sources = {p: source_for(p,expanded,tools,aliases,file,headers) for p in ("sprite","vector")}
    digest = sha256(("DXC-1.9.2609/SPIRV-Cross-7affe74/2\n" + json.dumps([schema,hashes],sort_keys=True) + "\n" + "\n".join(sources.values())).encode()).hexdigest()
    cache = AssetDirectory(root)._path(f".studio/shader-cache/{digest}.json")
    if cache.is_file():
        try:
            cached = json.loads(cache.read_bytes())
            Material2D.load(cache)
            if cached.get("revision") == digest and cached.get("source") == source:
                return cached
        except (ValueError, TypeError, OSError):
            pass
    programs = {}
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        for program, text in sources.items():
            (directory / "fragment.hlsl").write_text(text, encoding="utf-8")
            args = [tools / "dxc.exe", "-WX", "-O3", "-T", "ps_6_0", "-E", "fragment_main", "fragment.hlsl"]
            run_tool([*args, "-Fo", "fragment.dxil"], directory)
            run_tool([*args, "-spirv", "-Fo", "fragment.spv"], directory)
            run_tool([tools / "spirv-cross.exe", "fragment.spv", "--msl", "--msl-version", "20100",
                      "--msl-decoration-binding", "--output", "fragment.metal"], directory)
            programs[program] = {fmt: b64encode((directory / f"fragment.{fmt}").read_bytes()).decode("ascii")
                                 for fmt in ("dxil", "spv", "metal")}
    material = {"format": "sprite-material-1", "revision": digest, "source": source,
                "parameters": [1, 1, 1, 1], "programs": programs, "textureSlots":2,"textures":[None,None],"uniforms":schema,"normalSlot":True,
                "samplesArt":bool(re.search(r"\b(sample_at|texel_size|source_bounds)\b",headers+"\n"+expanded))}
    if body.get("sourceFile"):
        material.update(sourceFile=file,sourceDependencies=sorted(set(hashes)-{file}),sourceDigests=hashes)
    cache.parent.mkdir(parents=True, exist_ok=True)
    staged = cache.with_suffix(f".{uuid4().hex}.tmp")
    try:
        staged.write_text(json.dumps(material, separators=(",", ":")), encoding="utf8")
        Material2D.load(staged)
        staged.replace(cache)
    finally:
        staged.unlink(missing_ok=True)
    return material
