"""Check world sprites through SDL GPU readback on Direct3D 12 and Vulkan."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import engine
from engine import _gpu_types as t, _handles as h, sdl
from engine.assets import TextureData
from engine.geometry import Color
from engine.scene import _GeometryScene
from engine.world2d import Camera2D, Sprite, Transform2D, Vec2
from engine.polygon_art import PolygonArt
from tests.gpu_readback import pixels


def verify(driver: str) -> None:
    palette = TextureData(width=2, height=1, rgba=bytes((20, 20, 20, 255, 220, 220, 220, 255)))
    grey = TextureData(width=1, height=1, rgba=bytes((100, 100, 100, 255)))
    replacement = TextureData(width=1, height=1, rgba=bytes((180, 180, 180, 255)))
    dark, light = engine.AtlasRegion(0, 0, 1, 1), engine.AtlasRegion(1, 0, 1, 1)
    pose = Transform2D(position=Vec2(100, 80))
    back = Sprite(palette, region=dark, transform=pose, size=Vec2(40, 40))
    middle = Sprite(grey, transform=pose, size=Vec2(30, 30), layer=1, opacity=.5)
    top = Sprite(palette, region=light, transform=pose, size=Vec2(20, 20), layer=1, opacity=.5)
    stripe = Sprite(palette, transform=Transform2D(parent=pose, position=Vec2(60, 0), rotation_degrees=90),
                    pivot=Vec2(0, 0), size=Vec2(20, 10), flip_x=True)
    offscreen = Sprite(grey, transform=Transform2D(position=Vec2(500, 60)))
    hud = engine.FilledRect(layout=engine.ScreenLayout(width=10, height=10, tint=Color(0, 0, 0)))
    camera = Camera2D()
    scene = engine.Scene([hud, middle, back, offscreen, stripe, top], camera2d=camera)
    api = sdl.load()
    create, prepare, indexed = api.SDL_CreateGPUDevice, _GeometryScene.depth_target, api.SDL_DrawGPUIndexedPrimitives
    calls: list[tuple[int, int]] = []
    frame = 0
    palette_binding: t.TextureSamplerBinding | None = None
    resized = False

    def draw(render_pass: h.RenderPass, n: int, count: int, first: int, offset: int, base: int) -> None:
        calls.append((n, count))
        indexed(render_pass, n, count, first, offset, base)

    def read(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal frame, palette_binding, resized
        assert frame < 100, "Timed out waiting for the window resize"
        depth = prepare(renderer, width, height)
        calls.clear()
        data, stride = pixels(renderer, width, height, depth)
        def green(x: int, y: int) -> int:
            return data[4*(y*stride + x) + 1]

        if resized:
            assert not renderer.textures.keys() & {grey, palette, replacement}
            assert not calls and green(5, 5) == 255
            engine.request_quit()
        else:
            assert calls == [(6, 2), (6, 1), (6, 1), (6, 1)], calls
            assert green(5, 5) == 0
            if frame == 0:
                assert abs(green(100, 80)-140) <= 1
                assert green(155, 84) == 220 and green(155, 96) == 20
                palette_binding = renderer.textures[palette].value
                middle.texture = replacement
                top.region = dark
                stripe.flip_x = False
                camera.position, camera.zoom = Vec2(60, 20), 2
                api.SDL_SetWindowSize(renderer.window, 400, 240)
            else:
                assert renderer.textures[palette].value is palette_binding
                assert replacement in renderer.textures and abs(green(80, 120)-60) <= 1
                assert green(190, 128) == 20 and green(190, 152) == 220
                if width == 400:
                    scene.replace([])
                    resized = True
        frame += 1
        return depth

    with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                      create(formats, debug, driver.encode())), patch.object(api, "SDL_DrawGPUIndexedPrimitives", draw), \
            patch.object(_GeometryScene, "depth_target", read):
        engine.run("Sprite verification", scene=scene, window_size=(320, 240))
    assert resized
    print(f"{driver} passed sprite ordering, batching, culling, animation, camera, resize and release checks")


def verify_profiles(driver: str) -> None:
    # Two adjacent atlas frames, followed by a straight-alpha white-to-transparent edge.
    atlas = TextureData(width=4, height=1, rgba=bytes((0, 0, 0, 255, 200, 200, 200, 255,
                                                      255, 255, 255, 255, 0, 0, 0, 0)))
    region = engine.AtlasRegion(0, 0, 2, 1)
    def sprite(y: float) -> Sprite:
        return Sprite(atlas, region=region, transform=Transform2D(position=Vec2(8.25, y)),
                      pivot=Vec2(0, 0), size=Vec2(42, 8))
    smooth, sharp, alpha = sprite(8), sprite(18), sprite(28)
    sharp.sampling = "nearest"
    alpha.region = engine.AtlasRegion(2, 0, 2, 1)
    tiles = engine.TileLayer(engine.TileSet(atlas, 42, 8, [engine.Tile(region)]), [[1]],
                             transform=Transform2D(position=Vec2(8.25, 38)))
    scene = engine.Scene([smooth, sharp, alpha, tiles], art_profile="hand-painted")
    api = sdl.load()
    create, prepare = api.SDL_CreateGPUDevice, _GeometryScene.depth_target
    frames = 0

    def read(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal frames
        depth = prepare(renderer, width, height)
        data, stride = pixels(renderer, width, height, depth)
        def green(x: int, y: int) -> int:
            return data[(y * stride + x) * 4 + 1]
        for y in (10, 40):
            self_sample = green(29, y)
            if frames == 0:
                assert 90 < self_sample < 110, (y, self_sample)
            else:
                assert self_sample == 200, (y, self_sample)
            assert green(49, y) == 200, "Neighboring atlas frame bled through"
        assert green(29, 20) == 200, "Nearest override lost on a shared texture"
        assert green(29, 30) == 255, "Dark transparent fringe on white"
        frames += 1
        if frames == 1:
            scene.art_profile = "pixel-art"
        else:
            engine.request_quit()
        return depth

    with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                      create(formats, debug, driver.encode())), patch.object(_GeometryScene, "depth_target", read):
        engine.run("Sprite sampling verification", scene=scene, window_size=(100, 80))
    assert frames >= 2
    print(f"{driver} passed mixed sampling, alpha, atlas isolation and tile profile changes")


def verify_vectors(driver: str) -> None:
    artwork = """<svg xmlns="http://www.w3.org/2000/svg" width="40" height="32" viewBox="0 0 40 32">
      <defs><linearGradient id="metal" x1="0" x2="1" y1="0" y2="0">
        <stop offset="0" stop-color="#282828"/><stop offset="1" stop-color="#c8c8c8"/>
      </linearGradient></defs>
      <path id="housing" d="M2 2H16V18H2Z M6 6H12V14H6Z" fill="#101010" fill-rule="evenodd"/>
      <rect id="brass" x="20" y="2" width="16" height="6" fill="url(#metal)"/>
      <path id="arch" d="M20 20 Q28 4 36 20" fill="none" stroke="#dddddd" stroke-width="2"/>
      <circle id="lens" cx="10" cy="25" r="4.5" fill="#101010"/>
    </svg>"""
    origin = Vec2(8.25, 5.75)
    def grey(value: int) -> TextureData:
        return TextureData(width=1, height=1, rgba=bytes((value,value,value,255)))

    def place(art: str | TextureData, size: Vec2, offset: Vec2 = Vec2()) -> Sprite:
        return Sprite(art, size=size, pivot=Vec2(), transform=Transform2D(position=origin+offset))

    camera = Camera2D(zoom=1.5)
    scene = engine.Scene([place(grey(80), Vec2(40,32)), place("art.svg", Vec2(40,32)),
                          place(grey(235), Vec2(3,3), Vec2(2,2))], camera2d=camera, art_profile="vector")
    api = sdl.load()
    create, prepare = api.SDL_CreateGPUDevice, _GeometryScene.depth_target
    frames = 0
    def read(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal frames
        depth = prepare(renderer, width, height)
        data, stride = pixels(renderer, width, height, depth)
        scale = camera.zoom
        def sample(x: float, y: float) -> int:
            return data[4*(int((origin.y+y)*scale)*stride+int((origin.x+x)*scale))+1]
        assert sample(3,3) == 235, "The bitmap above the SVG must cover its rim"
        assert abs(sample(4,10)-16) <= 1 and sample(9,10) == 80, "The SVG hole must expose the lower bitmap"
        left, middle, right = (sample(x,5) for x in (22,28,34))
        assert left+35 < middle < right-35, (driver,scale,left,middle,right)
        assert sample(28,12) > 170 and sample(28,17) == 80, "The curved stroke must surround empty space"
        assert abs(sample(10,25)-16) <= 1
        values = {data[4*(y*stride+x)+1]
                  for y in range(int((origin.y+19)*scale),int((origin.y+31)*scale))
                  for x in range(int((origin.x+4)*scale),int((origin.x+16)*scale))}
        assert any(18 < value < 78 for value in values), "Curved edges should include partial coverage"
        frames += 1
        if frames == 1:
            camera.zoom = 4.
        else:
            engine.request_quit()
        return depth

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root/"art.svg").write_text(artwork,encoding="utf-8")
        with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                          create(formats, debug, driver.encode())), patch.object(_GeometryScene, "depth_target", read):
            engine.run("Native SVG readback",scene=scene,asset_dir=root,window_size=(208,160))
    assert frames >= 2
    print(f"{driver} passed SVG fills, holes, gradient, curves, AA and mixed artwork order at 1.5x and 4x")


def verify_polygon(driver: str) -> None:
    mesh=PolygonArt.read({"vertices":[{"x":0,"y":0,"u":1,"v":0},{"x":1,"y":0,"u":0,"v":0},{"x":0,"y":1,"u":1,"v":1}],
                          "triangles":[[0,1,2]]})
    atlas=TextureData(width=2,height=1,rgba=bytes((16,16,16,255,160,160,160,255)))
    sprite=Sprite(atlas,size=Vec2(64,64),pivot=Vec2(),polygon=mesh)
    normal=Sprite(atlas,size=Vec2(12,12),pivot=Vec2(),transform=Transform2D(position=Vec2(80,8)))
    api=sdl.load()
    create,prepare=api.SDL_CreateGPUDevice,_GeometryScene.depth_target
    def read(renderer,width,height):
        depth=prepare(renderer,width,height)
        data,stride=pixels(renderer,width,height,depth)
        def green(x,y):return data[(y*stride+x)*4+1]
        assert (green(8,8),green(48,8),green(48,48),green(81,10))==(160,16,255,16)
        engine.request_quit()
        return depth
    with patch.object(api,"SDL_CreateGPUDevice",lambda formats,debug,_:create(formats,debug,driver.encode())),patch.object(_GeometryScene,"depth_target",read):
        engine.run("Textured polygon readback",scene=engine.Scene([sprite,normal]),window_size=(112,96))
    print(f"{driver} passed textured polygon clipping, independent UVs and adjacent quad rendering")


if __name__ == "__main__":
    for backend in ("direct3d12", "vulkan"):
        verify(backend)
        verify_profiles(backend)
        verify_vectors(backend)
        verify_polygon(backend)
