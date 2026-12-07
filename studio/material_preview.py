"""A hidden native render target for previewing the exact exported material shader."""

from contextlib import ExitStack
from dataclasses import replace
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
import json

from engine import Camera, Scene, SceneManager, Sprite, Transform2D, Vec2, gpu, sdl
from engine.assets import AssetDirectory, TextureData
from engine.input import Viewport
from engine.mechanic_artwork import _png
from engine.offscreen import pixels
from engine.scene import _GeometryScene
from engine.world2d import _ResolvedSprite
from material_compiler import compile_material


def preview(root: Path, body: dict, driver: str | None = None) -> dict[str, str]:
    assets = AssetDirectory(root)
    if body.get("compiledMaterial"):
        material=assets.material(body["compiledMaterial"])
    else:
        source = compile_material(root, body)
        material = assets.material(f".studio/shader-cache/{source['revision']}.json")
    parameters = body.get("parameters", material.parameters)
    if len(parameters) != 4 or any(type(v) not in (int, float) or not isfinite(v) or abs(v) > 1e30 for v in parameters):
        raise ValueError("Enter four finite shader parameters")
    material = replace(material, parameters=tuple(parameters))
    textures=body.get("textures",material.textures)
    if len(textures)!=len(material.textures):
        raise ValueError("Expected two material texture slots")
    material=assets.material_inputs(material,tuple(textures))
    texture = body.get("texture")
    if texture:
        art = assets.artwork(texture)
        if material.samples_art:
            art=assets.raster_art(art)
    else:
        swatch = bytearray()
        for y in range(56):
            for x in range(80):
                swatch.extend((32 + x * 2, 52 + y * 3, 220 - x, 255))
        art = TextureData(width=80, height=56, rgba=bytes(swatch))
    w, h = 160, 128
    from engine.scene_file import _region
    region = _region(body["region"]) if body.get("region") else None
    if region:
        region.uv_bounds(art.width, art.height)
    width, height = (region.width, region.height) if region else (art.width, art.height)
    ratio = min((w - 12) / width, (h - 12) / height)
    sprite = Sprite(art, transform=Transform2D(position=Vec2(w / 2, h / 2)),
                    size=Vec2(width * ratio, height * ratio),region=region)
    scene = Scene([sprite])
    time = body.get("seconds",0)
    if type(time) not in (float,int) or not 0 <= time <= 120:
        raise ValueError("Choose a shader preview time between 0 and 120 seconds")
    scene.elapsed_seconds = time
    scene.viewport = Viewport(window_size=(w, h), drawable_size=(w, h))
    manager = SceneManager(scene)
    return _capture(assets, manager, w, h, driver, [_ResolvedSprite(sprite, art, material)])


def camera_preview(root: Path, body: dict) -> dict[str, str]:
    from engine import load_scene
    from engine.adventure_data import AdventureCampaign
    from engine.adventure_view import AdventureView
    seconds = body.get("seconds", 0)
    if type(seconds) not in (int, float) or not 0 <= seconds <= 120:
        raise ValueError("Choose a preview time between 0 and 120 seconds")
    config = json.loads((root / "game.json").read_bytes())
    assets = AssetDirectory(root)
    w, h = 640, 360
    if "campaign" in body:
        campaign = AdventureCampaign(body["campaign"], root)
        with TemporaryDirectory() as tmp:
            view = AdventureView(campaign, assets, config, Path(tmp), resume=False)
            view.scene.viewport = Viewport(window_size=(w, h))
            view.advance_preview(seconds)
            manager = SceneManager(view.scene)
    else:
        level = next((l for l in config["levels"] if l["id"] == body.get("level")), None)
        if level is None:
            raise ValueError("Choose a project level for the camera preview")
        directory = assets._path(level["path"]).parent
        document = body["document"]
        if not (directory / document.get("asset_root", ".")).resolve().is_relative_to(root):
            raise ValueError("Preview assets must be inside the project")
        with NamedTemporaryFile(mode="w", dir=directory, suffix=".json", prefix=".camera-preview-", delete=False,
                                encoding="utf8") as staged:
            temporary = Path(staged.name)
            try:
                json.dump(document, staged)
            except BaseException:
                staged.close()
                temporary.unlink(missing_ok=True)
                raise
        try:
            authored = load_scene(temporary)
        finally:
            temporary.unlink(missing_ok=True)
        assets = authored.assets
        manager = SceneManager(authored)
        rendering = manager.current.rendering2d
        if rendering and rendering.hud_labels:
            from engine.room_mechanics import RoomCombatSpec
            defaults = body.get("hudDefaults", {})
            health = RoomCombatSpec.read(document.get("mechanics", {})) if any(
                row.binding == "health" for row in rendering.hud_labels) else None
            for row in rendering.hud_labels:
                if row.binding == "variable":
                    row.display(str(defaults.get(row.variable, 0)))
                elif row.binding == "health" and health:
                    row.display(f"{health.health:g}/{health.health:g}")
    manager.current.viewport = Viewport(window_size=(w, h), drawable_size=(w, h))
    if "campaign" not in body:
        manager.current._advance_animations(seconds)
    if body.get("split") and manager.current.split_cameras is None:
        from engine import Camera2D
        base = manager.current.camera2d
        manager.current.split_cameras = (Camera2D(position=base.position, zoom=base.zoom),
            Camera2D(position=base.position + Vec2(w/(2*base.zoom),0), zoom=base.zoom))
    return _capture(assets, manager, w, h, None, [])


def _capture(assets, manager, w, h, driver, objects):
    api = sdl.load()
    with ExitStack() as resources:
        api.SDL_Init(sdl.INIT_VIDEO)
        resources.callback(api.SDL_Quit)
        window = api.SDL_CreateWindow(b"Studio shader preview", w, h, 8)  # SDL_WINDOW_HIDDEN
        resources.callback(api.SDL_DestroyWindow, window)
        device = api.SDL_CreateGPUDevice(gpu.SHADER_FORMAT_SPIRV | gpu.SHADER_FORMAT_DXIL | gpu.SHADER_FORMAT_MSL,
                                         False, driver.encode() if driver else None)
        resources.callback(api.SDL_DestroyGPUDevice, device)
        api.SDL_ClaimWindowForGPUDevice(device, window)
        resources.callback(api.SDL_ReleaseWindowFromGPUDevice, device, window)
        renderer = _GeometryScene(api, device, window, resources, objects=objects,
                                  camera=Camera(), manager=manager, assets=assets)
        depth = renderer.depth_target(w, h)
        raw, stride = pixels(renderer, w, h, depth, (.14, .14, .14, 1.))
        fmt = api.SDL_GetGPUSwapchainTextureFormat(device, window)
        driver_name = api.SDL_GetGPUDeviceDriver(device).decode()
    rgba = bytearray(b"".join(raw[y * stride * 4:(y * stride + w) * 4] for y in range(h)))
    # SDL_GPU_TEXTUREFORMAT_B8G8R8A8_UNORM and _SRGB.
    if fmt in (12, 53):
        rgba[0::4], rgba[2::4] = rgba[2::4], rgba[0::4]
    return {"image": _png(TextureData(width=w, height=h, rgba=bytes(rgba))), "driver": driver_name}
