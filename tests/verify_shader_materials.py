"""Check compiled HLSL, sprite batching, ordered camera passes, HUD isolation and portable export."""

from base64 import b64decode
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import engine
from engine import gpu, sdl
from engine.assets import AssetDirectory, TextureData, load_png
from engine.geometry import Color
from engine.input import Viewport
from engine.mechanic_artwork import _png
from engine.offscreen import pixels
from engine.project import project_manifest
from engine.scene import _GeometryScene
from engine.windows_export import _RUNTIME, export_windows

STUDIO = Path(__file__).resolve().parents[1] / "studio"
sys.path.insert(0, str(STUDIO))
from material_compiler import compile_material
from material_preview import preview


def preview_atlas(root: Path, driver: str) -> None:
    colors = [(255,0,0,255)]*3 + [(0,0,0,0),(0,0,255,255),(0,255,0,255),(0,255,0,255)] + [(255,0,255,255)]*3
    atlas = TextureData(width=10,height=2,rgba=bytes(channel for row in range(2) for pixel in colors for channel in pixel))
    (root / "strip.png").write_bytes(b64decode(_png(atlas).split(",")[1]))
    frame = {"texture":"strip.png","region":{"x":3,"y":0,"width":4,"height":2},"seconds":.5}

    def sample(source):
        rendered = preview(root,{"source":source,**frame},driver)
        path = root / "captured.png"
        path.write_bytes(b64decode(rendered["image"].split(",")[1]))
        image = load_png(path)
        def rgb(x):
            start = 4*(64*image.width+x)
            return tuple(image.rgba[start:start+3])
        return [rgb(x) for x in (0,22,60,132)]

    background,left,middle,right = sample("return color;")
    assert left==background and middle==(0,0,255) and right==(0,255,0),(driver,left,middle,right)
    # Both overlarge offsets must stay within the selected frame, including its transparent left edge.
    effect = """if (abs(texel_size.x - 0.25)>0.001 || abs(source_bounds.x - 0.3)>0.001) return float4(1,0,1,1);
return sample_at(float2(uv.x<0.5 ? -7.0 : 7.0,uv.y));"""
    assert sample(effect)==[background,background,background,right],driver


def render(driver: str, root: Path, scene: engine.Scene) -> None:
    api = sdl.load()
    assets = AssetDirectory(root)
    with ExitStack() as exits:
        api.SDL_Init(sdl.INIT_VIDEO)
        exits.callback(api.SDL_Quit)
        window = api.SDL_CreateWindow(b"Material regression", 80, 64, 8)
        exits.callback(api.SDL_DestroyWindow, window)
        device = api.SDL_CreateGPUDevice(gpu.SHADER_FORMAT_SPIRV | gpu.SHADER_FORMAT_DXIL, False, driver.encode())
        exits.callback(api.SDL_DestroyGPUDevice, device)
        api.SDL_ClaimWindowForGPUDevice(device, window)
        exits.callback(api.SDL_ReleaseWindowFromGPUDevice, device, window)
        manager = engine.SceneManager(scene)
        renderer = _GeometryScene(api, device, window, exits, camera=engine.Camera(), manager=manager, assets=assets, objects=())
        fmt = api.SDL_GetGPUSwapchainTextureFormat(device, window)
        for width, height, effects, expected in (
            (80, 64, (), [255, 200, 255]), (80, 64, ("halve", "invert"), [127, 155, 127]),
            (104, 80, ("invert", "halve"), [0, 27, 0]),
            (80, 64, ("halve", "invert", "halve"), [64, 77, 64]),
        ):
            scene.viewport = Viewport(window_size=(width, height))
            scene.camera2d.effects = tuple("materials/" + name + ".material.json" for name in effects)
            data, stride = pixels(renderer, width, height, renderer.depth_target(width, height))
            def red(x, y):
                return data[(stride * y + x) * 4 + (2 if fmt in (12, 53) else 0)]
            values = [red(x, 32) for x in (15, 40, 65)]
            assert all(abs(a-b)<=2 for a,b in zip(values,expected)), (driver, effects, values, expected)
            assert red(4, 4) == 255, (driver, "camera effect altered HUD")


def verify() -> None:
    with TemporaryDirectory() as temporary:
        root = Path(temporary) / "game"
        folder = root / "materials"
        folder.mkdir(parents=True)
        shader_dir=root/"shaders"
        shader_dir.mkdir()
        helper=shader_dir/"paint.hlsli"
        helper.write_bytes(b"float4 red(float x, float a){return float4(x,0,0,a);}\n")
        entry=shader_dir/"sprite.hlsl"
        entry.write_bytes(b'#include "paint.hlsli"\nreturn red(params.x,color.a);')
        for name, source in {"red":"return float4(params.x, 0, 0, color.a);",
                             "invert":"return float4(1 - color.rgb, color.a);",
                             "halve":"return float4(0.5 * color.rgb, color.a);"}.items():
            args={"source":source} if name!="red" else {"source":entry.read_bytes().decode(),"sourceFile":"shaders/sprite.hlsl"}
            doc = compile_material(root, args)
            cache = root / ".studio/shader-cache" / (doc["revision"] + ".json")
            timestamp = cache.stat().st_mtime_ns
            assert compile_material(root, args) == doc and cache.stat().st_mtime_ns == timestamp
            (folder / (name + ".material.json")).write_text(json.dumps(doc), encoding="utf8")
        try:
            compile_material(root, {"source":"return broken_symbol;"})
        except ValueError as error:
            assert "material.hlsl:1" in str(error) and "broken_symbol" in str(error), error
        else:
            raise AssertionError("invalid fragment compiled")
        png = _png(TextureData(width=1, height=1, rgba=bytes((200, 200, 200, 255))))
        (root / "art.png").write_bytes(b64decode(png.split(",")[1]))
        (root / "art.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
                                       '<rect width="10" height="10" fill="white"/></svg>', encoding="utf8")
        scene = engine.Scene()
        for i, texture in enumerate(("art.png", "art.png", "art.svg")):
            sprite = engine.Sprite(texture, size=engine.Vec2(18, 18),
                transform=engine.Transform2D(position=engine.Vec2(15+i*25, 32)),
                material="materials/red.material.json" if i != 1 else None)
            scene.add(sprite, name="sprite" + str(i))
        scene.add(engine.FilledRect(layout=engine.ScreenLayout(width=9, height=9, tint=Color(1, 0, 0))))
        for driver in ("direct3d12", "vulkan"):
            render(driver, root, scene)
            preview_atlas(root, driver)
            sample = preview(root, {"source":"return color;", "texture":"art.svg"}, driver)
            assert sample["driver"] == driver and sample["image"].startswith("data:image/png;base64,")
        scene.remove(scene.entities[-1])
        level = engine.SceneFile(scene=scene, assets=AssetDirectory(root))
        engine.save_scene(root / "level.json", level)
        (root / "project.toml").write_text('scenes = ["level.json"]\nfiles = ["main.py"]\n', encoding="utf8")
        (root / "main.py").write_text('import engine\nfrom pathlib import Path\n'
            'level=engine.load_scene(Path(__file__).with_name("level.json"))\n'
            'assert len(level.scene.camera2d.effects)==3\n',encoding="utf8")
        manifest = project_manifest(root)
        assert manifest.complete and {entry,helper,*folder.glob("*.json")} <= {dep.path for dep in manifest.files}
        original=helper.read_bytes()
        helper.unlink()
        assert not project_manifest(root).complete
        helper.write_bytes(original+b"\n")
        try:
            project_manifest(root)
        except ValueError as error:
            assert "paint.hlsli changed since the material compiled" in str(error),error
        else:
            raise AssertionError("Changed helper was accepted for export")
        helper.write_bytes(original)
        exported = root.parent / "export"
        export_windows(root, exported, runtime_zip=STUDIO / ".pack" / _RUNTIME)
        assert not list(exported.rglob("dxc.exe")) and not (exported / "game/.studio").exists()
        assert (exported/"game/shaders/paint.hlsli").read_bytes()==original and (exported/"game/shaders/sprite.hlsl").read_bytes()==entry.read_bytes()
        subprocess.run([exported / "runtime/python.exe", "-B", exported / "game/main.py"], check=True)
    print("Native sprite materials, ordered camera effects, diagnostics, cache and portable export passed.")


if __name__ == "__main__":
    verify()
