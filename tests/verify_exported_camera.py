"""Compare native Studio camera pixels with the portable Windows runtime at the same tick."""

from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zlib import decompress

import engine
from engine.assets import AssetDirectory, TextureData
from engine.input import Viewport
from engine.mechanic_artwork import _png
from engine.rendering2d import Rendering2D
from engine.windows_export import export_windows, _RUNTIME
from tests.verify_shader_materials import STUDIO
import material_preview
from material_compiler import compile_material


def digest(render):
    png = b64decode(render["image"].split(",")[1])
    offset = 8
    chunks = []
    while offset < len(png):
        length = int.from_bytes(png[offset:offset+4], "big")
        if png[offset+4:offset+8] == b"IDAT":
            chunks.append(png[offset+8:offset+8+length])
        offset += length+12
    return sha256(decompress(b"".join(chunks))).hexdigest()


def native_frame(root, driver):
    authored = engine.load_scene(root / "level.json")
    scene = authored.scene
    scene.viewport = Viewport(window_size=(640,360), drawable_size=(640,360))
    scene.split_cameras = (engine.Camera2D(), engine.Camera2D(position=engine.Vec2(320,0)))
    for _ in range(30):
        scene._advance_animations(1/60)
    return digest(material_preview._capture(authored.assets, engine.SceneManager(authored), 640,360,driver, ()))


def verify():
    repo = STUDIO.parent
    with TemporaryDirectory() as scratch:
        root = Path(scratch) / "game"
        materials = root / "materials"
        materials.mkdir(parents=True)
        for name, source, params in (
            ("hit", "return float4(lerp(color.rgb,params.rgb,params.w),color.a);", [1,.4,.2,.7]),
            ("water", "float2 d=float2(sin(uv.y*24+time*2),cos(uv.x*20+time*2))*.009;\n"
                      "return sample_at(uv+d)*float4(.45,.82,1,1);", [0,0,0,0]),
        ):
            material = compile_material(root, {"source":source})
            material["parameters"] = params
            (materials / (name+".material.json")).write_text(json.dumps(material), encoding="utf8")
        texels = bytes(v for y in range(16) for x in range(32) for v in
                       (20, 210 if x < 16 else 10, 40 if x < 16 else 255, 0 if x%16 < 3 or y < 2 else 255))
        (root/"enemy.png").write_bytes(b64decode(_png(TextureData(width=32,height=16,rgba=texels)).split(",")[1]))
        clips = {"walk":engine.SpriteClip([engine.SpriteFrame(engine.AtlasRegion(x,0,16,16),.35) for x in (0,16)])}
        scene = engine.Scene(rendering2d=Rendering2D({"hud":[{"texture":"enemy.png","width":40,"height":20}]}))
        for x in (154,474):
            scene.add(engine.Sprite("enemy.png", clips=clips, initial_clip="walk", size=engine.Vec2(80,80),
                material="materials/hit.material.json", transform=engine.Transform2D(position=engine.Vec2(x,116))))
        scene.camera2d.load_effects({"view_effects":{"right":{"effects":["materials/water.material.json"]}}})
        engine.save_scene(root/"level.json", engine.SceneFile(scene=scene,assets=AssetDirectory(root)))
        (root/"game.json").write_text('{"levels":[{"id":"game","path":"level.json"}]}', encoding="utf8")
        (root/"project.toml").write_text('scenes=["level.json"]\nfiles=["main.py","game.json"]\n', encoding="utf8")
        (root/"main.py").write_text("import engine\n", encoding="utf8")
        exported = root.parent/"Windows"
        export_windows(root,exported,runtime_zip=STUDIO/".pack"/_RUNTIME)
        assert not list(exported.rglob("dxc.exe"))
        capture = material_preview._capture
        for driver in ("direct3d12","vulkan"):
            def on_driver(assets,manager,w,h,ignored,objects):
                return capture(assets,manager,w,h,driver,objects)
            with patch.object(material_preview, "_capture", on_driver):
                preview = digest(material_preview.camera_preview(root, {"level":"game","seconds":.5,"split":True,
                    "document":json.loads((root/"level.json").read_bytes())}))
            assert native_frame(root, driver) == preview, (driver, "Studio preview and fixed-tick game")
            code = ("from pathlib import Path;import sys,engine;"
                    "assert Path(engine.__file__).resolve().is_relative_to(Path(sys.executable).parent);"
                    "sys.path.append(sys.argv[1]);from tests.verify_exported_camera import native_frame;"
                    "print(native_frame(Path.cwd(),sys.argv[2]))")
            portable = subprocess.check_output([exported/"runtime/python.exe","-B","-c",code,str(repo),driver],
                                              cwd=exported/"game",text=True)
            assert portable.strip() == preview, (driver, "exported pixels", portable, preview)
            print(driver, "matched the Studio preview, fixed-tick native scene and exported Windows scene")


if __name__ == "__main__":
    verify()
