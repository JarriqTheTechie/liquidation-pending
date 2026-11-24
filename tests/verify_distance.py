"""Verify Group 5 using GPU pixels and the real SDL indexed draw arguments."""
from collections.abc import Callable
from dataclasses import replace
import json
import os
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zlib

import engine
from engine import _gpu_types as t, _handles as h, sdl
from engine.example import distance_workshop as workshop
from engine.geometry import Color, MeshData, Position
from engine.scene import Camera, Scene, SceneObject, _GeometryScene
from tests.gpu_readback import pixels

type Draws = list[tuple[int, int]]


def replay(scene: Scene, camera: Camera, frames: int, size: tuple[int, int],
           inspect: Callable[[int, bytes, Draws], None], assets: Path | None = None) -> None:
    api = sdl.load()
    original = api.SDL_DrawGPUIndexedPrimitives
    prepare = _GeometryScene.depth_target
    calls: Draws = []
    index = 0

    def draw(render: h.RenderPass, n: int, count: int, first: int, offset: int, base: int) -> None:
        calls.append((n, count))
        original(render, n, count, first, offset, base)

    def read(renderer: _GeometryScene, w: int, hgt: int) -> t.DepthStencilTargetInfo:
        nonlocal index
        depth = prepare(renderer, w, hgt)
        calls.clear()
        data, stride = pixels(renderer, w, hgt, depth)
        assert (w, hgt) == size
        packed = b"".join(data[4*y*stride:4*(y*stride+w)] for y in range(hgt))
        inspect(index, packed, calls)
        index += 1
        if index == frames:
            engine.request_quit()
        return depth

    with patch.object(api, "SDL_DrawGPUIndexedPrimitives", draw), patch.object(_GeometryScene, "depth_target", read):
        engine.run("Distance acceptance", scene=scene, camera=camera, window_size=size, asset_dir=assets or "assets")
    assert index == frames


def instances() -> None:
    width, height = 500, 400
    cube = MeshData.cube(side_length=.45)
    copies = [SceneObject(mesh=cube, position=Position(x=i%25-12, y=i//25-9.5, z=10),
                          tint=Color(0, .45, 0)) for i in range(500)]
    scene = Scene(copies)
    before = b""

    def inspect(frame: int, data: bytes, draws: Draws) -> None:
        nonlocal before
        assert draws == [(36, 500)], draws
        def at(x: int, y: int) -> int:
            return data[4*(y*width+x)+1]
        for i in range(1,500):
            assert 110 <= at(10+20*(i%25), height-10-20*(i//25)) <= 118, i
        if frame == 0:
            before = data
            copies[0] = replace(copies[0], position=Position(x=-11.5, y=-9.5, z=10), tint=Color(0,.8,0))
            scene.replace(copies)
        else:
            assert at(10,390) == 255 and 201 <= at(20,390) <= 207
            changed = [i for i in range(width*height) if data[4*i:4*i+4] != before[4*i:4*i+4]]
            assert changed and all(4 <= i%width <= 26 and 384 <= i//width <= 396 for i in changed)
            print("crate draws and instances", draws, "unchanged crates", 499, "changed pixels", len(changed))

    replay(scene, Camera(projection=engine.Orthographic(view_height=20)), 2, (width,height), inspect)


def glass_file(path: Path) -> None:
    # Embedded alpha .75, green VEC4 vertex alpha .8 and material alpha .5.
    def chunk(tag: bytes, data: bytes) -> bytes:
        return pack(">I", len(data)) + tag + data + pack(">I", zlib.crc32(tag+data))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", pack(">IIBBBBB", 1,1,8,6,0,0,0)) +
           chunk(b"IDAT", zlib.compress(bytes((0,255,255,255,192)))) + chunk(b"IEND", b""))
    parts = [pack("<12f", -2,2,0, 2,2,0, 2,-2,0, -2,-2,0), bytes((0,255,0,204))*4,
             pack("<8f", 0,0,1,0,1,1,0,1), pack("<6H", 0,1,2,0,2,3), png]
    binary = b"".join(parts)
    doc = dict(asset={"version":"2.0"}, buffers=[dict(byteLength=len(binary))],
               bufferViews=[dict(buffer=0, byteOffset=sum(map(len,parts[:i])), byteLength=len(part))
                            for i,part in enumerate(parts)],
               accessors=[dict(bufferView=0,componentType=5126,count=4,type="VEC3"),
                          dict(bufferView=1,componentType=5121,count=4,type="VEC4",normalized=True),
                          dict(bufferView=2,componentType=5126,count=4,type="VEC2"),
                          dict(bufferView=3,componentType=5123,count=6,type="SCALAR")],
               images=[dict(bufferView=4,mimeType="image/png")], textures=[dict(source=0)],
               materials=[dict(alphaMode="BLEND",pbrMetallicRoughness=dict(baseColorFactor=[1,1,1,.5],
                                                                          baseColorTexture=dict(index=0)))],
               meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,COLOR_0=1,TEXCOORD_0=2),
                                             indices=3,material=0)])])
    description = json.dumps(doc).encode()
    description += b" " * (-len(description)%4)
    binary += bytes(-len(binary)%4)
    path.write_bytes(pack("<4sII", b"glTF",2,28+len(description)+len(binary)) +
                     pack("<I4s",len(description),b"JSON")+description+
                     pack("<I4s",len(binary),b"BIN\0")+binary)


def glass() -> None:
    panel = MeshData.panel(width=4, height=4)
    camera = Camera()
    red = SceneObject(mesh=panel, position=Position(z=4), tint=Color(1,0,0),
                      material=engine.Material(blend=True, opacity=.5))
    green = engine.Model("glass.glb", position=Position(z=6))
    black = SceneObject(mesh=panel, position=Position(z=8), tint=Color(0,0,0))
    blue = replace(black, position=Position(z=9), tint=Color(0,0,1))
    scene = Scene([red,blue,green,black])

    def inspect(frame: int, data: bytes, draws: Draws) -> None:
        offset = 4*(64*128+64)
        color = tuple(data[offset:offset+3])
        red_blue = sorted((color[0],color[2]))
        expected = (128,38) if frame == 0 else (89,77)
        assert red_blue[0] == 0 and abs(red_blue[1]-expected[0]) <= 2 and abs(color[1]-expected[1]) <= 2, color
        print("panes", frame, "native RGB/BGR",color,"expected red/green",expected)
        if frame == 0:
            camera.position = Position(z=10)
            camera.rotation_y_degrees = 180
            scene.replace([red,replace(blue,position=Position(z=1)),green,replace(black,position=Position(z=2))])

    with TemporaryDirectory() as folder:
        glass_file(Path(folder)/"glass.glb")
        replay(scene,camera,2,(128,128),inspect,Path(folder))


def lod_and_sign() -> None:
    high, low = workshop.tree(36), workshop.tree(3)
    camera = Camera()
    lod = engine.MeshLOD(.19, low)
    scene = Scene([SceneObject(mesh=high, lods=(lod,), position=Position(z=24))])
    # The transition is at ~23.25m. Cross each edge of the 5% hysteresis band.
    distances = [21., 23.5, 23., 26., 23.5, 23., 21.]
    camera.position = Position(z=24-distances[0])
    counts: list[int] = []

    def tree(frame: int, data: bytes, calls: Draws) -> None:
        counts.append(calls[0][0]//3)
        if frame+1 < len(distances):
            camera.position = Position(z=24-distances[frame+1])
    replay(scene,camera,len(distances),(128,128),tree)
    assert counts == [72,72,72,6,6,6,72], counts
    sign = replace(workshop.course()[-1], position=Position(z=2))

    def sharp(frame: int, data: bytes, calls: Draws) -> None:
        levels = sorted(set(data[1::4]))
        assert levels == [16,240,255], levels
        print("LOD triangles", counts, "sign texels and background", levels)
    replay(Scene([sign]),Camera(),1,(128,128),sharp)


if __name__ == "__main__":
    print(os.environ["SDL_GPU_DRIVER"])
    instances()
    glass()
    lod_and_sign()
