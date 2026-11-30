"""Verify tile pixels, chunk residency, and atlas draw counts on both Windows backends."""

from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

import engine
from engine import _gpu_types as t, _handles as h, sdl
from engine.assets import TextureData
from engine.scene import _GeometryScene
from tests.gpu_readback import pixels


def verify(driver: str) -> None:
    atlas = TextureData(width=2, height=1, rgba=bytes((40, 40, 40, 255, 220, 220, 220, 255)))
    tiles = engine.TileSet(atlas, 8, 8, [engine.Tile(engine.AtlasRegion(i, 0, 1, 1)) for i in range(2)])
    layer = engine.TileLayer(tiles, [[1]*64 for _ in range(4)])
    actor = engine.Sprite(atlas, region=tiles.tiles[1].region, size=engine.Vec2(8, 8),
                          transform=engine.Transform2D(position=engine.Vec2(20, 20)), layer=1)
    scene = engine.Scene([actor, layer])
    api = sdl.load()
    open_device, prepare, indexed = api.SDL_CreateGPUDevice, _GeometryScene.depth_target, api.SDL_DrawGPUIndexedPrimitives
    calls: list[int] = []
    old: dict[int, object] = {}
    frame = 0

    def draw(render_pass: h.RenderPass, n: int, count: int, first: int, offset: int, base: int) -> None:
        calls.append(count)
        indexed(render_pass, n, count, first, offset, base)

    def read(renderer: _GeometryScene, w: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal frame
        depth = prepare(renderer, w, height)
        calls.clear()
        data, stride = pixels(renderer, w, height, depth)
        def green(x: int, y: int) -> int:
            return data[(y * stride + x)*4+1]
        assert renderer._sprite_renderer is not None
        chunks = renderer._sprite_renderer._chunks
        if frame == 0:
            assert calls == [64, 64, 1], calls
            assert green(12, 4) == 40 and green(19, 19) == 220
            assert set(chunks) == {(layer, 0, 0), (layer, 1, 0)}
            old.update((cx, chunks[layer, cx, 0]) for cx in (0, 1))
            layer.set_cell(1, 0, 2)
            layer.set_cell(49, 0, 2)  # Offscreen until frame two.
        elif frame == 1:
            assert calls == [64, 64, 1]
            assert green(12, 4) == 220
            assert len(chunks) == 2 and old[0] is not chunks[layer, 0, 0] and old[1] is chunks[layer, 1, 0]
            scene.camera2d.position = engine.Vec2(256, 0)
        elif frame == 2:
            assert calls == [64, 64]
            assert green(140, 4) == 220
            assert len(chunks) == 4 and old[1] is chunks[layer, 1, 0]
            scene.remove(layer)
        else:
            assert not chunks and not calls
            engine.request_quit()
        frame += 1
        return depth

    with patch.object(api, "SDL_CreateGPUDevice", side_effect=lambda formats, debug, name:
                      open_device(formats, debug, driver.encode())), patch.object(api, "SDL_DrawGPUIndexedPrimitives", draw), \
            patch.object(_GeometryScene, "depth_target", read):
        engine.run("Tile chunk readback", scene=scene, window_size=(256, 128))
    assert frame == 4
    print(f"{driver} rendered two visible chunks, preserved the unedited neighbor, and released removed terrain")


def verify_vector_atlas(driver: str) -> None:
    """An SVG atlas and moving SVG actor share geometry. Reload swaps it once."""
    from engine.world2d import Transform2D,Vec2
    art='<svg viewBox="0 0 32 16"><rect width="16" height="16" fill="#222222"/><rect x="16" width="16" height="16" fill="#aaaaaa"/></svg>'
    rs=[engine.AtlasRegion(i*16,0,16,16) for i in range(2)]
    layer=engine.TileLayer(engine.TileSet("sheet.svg",16,16,[engine.Tile(r) for r in rs]),[[1,2,1,2]])
    pose=Transform2D(position=Vec2(50,32))
    actor=engine.Sprite("sheet.svg",transform=pose,region=rs[1],layer=2)
    scene=engine.Scene([layer,actor],art_profile="vector",camera2d=engine.Camera2D(zoom=1.5))
    api=sdl.load()
    device,prepare=api.SDL_CreateGPUDevice,_GeometryScene.depth_target
    frames=0
    with TemporaryDirectory() as tmp:
        file=Path(tmp)/"sheet.svg"
        file.write_text(art)
        def read(renderer: _GeometryScene,w: int,hgt: int) -> t.DepthStencilTargetInfo:
            nonlocal frames
            depth=prepare(renderer,w,hgt)
            data,stride=pixels(renderer,w,hgt,depth)
            def green(x: int,y: int) -> int:
                return data[4*(stride*y+x)+1]
            assert green(7,10)==34 and green(30,10)==(170 if frames<2 else 221)
            assert green(75,48)==(170 if frames<2 else 221)
            cache=renderer._sprite_renderer
            assert cache is not None
            if frames==0:
                pose.position=Vec2(50.1,32.1)
                pose.rotation_degrees=19
                assert cache.tessellations==1
            elif frames==1:
                assert cache.tessellations==1
                assert renderer.assets is not None
                file.write_text(art.replace("#aaaaaa","#dddddd"))
                renderer.assets.reload("sheet.svg")
            else:
                assert cache.tessellations==2 and len(cache._vectors)==1
                engine.request_quit()
            frames+=1
            return depth
        with patch.object(api,"SDL_CreateGPUDevice",side_effect=lambda formats,debug,name:device(formats,debug,driver.encode())), \
             patch.object(_GeometryScene,"depth_target",read):
            engine.run("Vector atlas and live reload",asset_dir=Path(tmp),scene=scene,window_size=(160,90))
    assert frames>=3
    print(f"{driver} passed vector atlas clipping, animation cache reuse and live geometry reload")


if __name__ == "__main__":
    for backend in ("direct3d12", "vulkan"):
        verify(backend)
        verify_vector_atlas(backend)
