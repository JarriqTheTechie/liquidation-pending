"""Read back loose PNG frames with different dimensions and anchors through both native renderers."""
from base64 import b64decode
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import engine
from engine.assets import AssetDirectory, TextureData, load_png
from engine.input import Viewport
from engine.mechanic_artwork import _png
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
from material_preview import _capture


def verify(root: Path, driver: str):
    def drawing(name, width, height, green):
        pixels=TextureData(width=width,height=height,rgba=bytes((0,green,0,255))*width*height)
        (root/name).write_bytes(b64decode(_png(pixels).split(",")[1]))
        return engine.AtlasRegion(0,0,width,height)
    first = drawing("a.png",10,8,90)
    second = drawing("b.png",16,12,210)
    clip = engine.SpriteClip([engine.SpriteFrame(first,.1,"step","a.png",engine.Vec2(0,1)),
                              engine.SpriteFrame(second,.1,"land","b.png",engine.Vec2(1,1))])
    scene = engine.Scene()
    actor = engine.Sprite("a.png", transform=engine.Transform2D(position=engine.Vec2(32,32)),
                          clips={"walk":clip},initial_clip="walk")
    scene.add(actor)
    scene.viewport=Viewport(window_size=(64,64),drawable_size=(64,64))
    assets=AssetDirectory(root)
    for x,y,color in ((34,29,90),(20,27,210)):
        image=_capture(assets,engine.SceneManager(scene),64,64,driver,())["image"]
        file=root/"result.png"
        file.write_bytes(b64decode(image.split(",")[1]))
        rgba=load_png(file).rgba
        assert rgba[4*(y*64+x)+1]==color,(driver,x,y,rgba[4*(y*64+x)+1])
        assert rgba[4*(34*64+32)+1]!=color,"The frame must stay above its foot anchor"
        actor._advance(.101)


if __name__=="__main__":
    with TemporaryDirectory() as work:
        for driver in ("direct3d12","vulkan"):
            verify(Path(work),driver)
            print(driver,"passed individual PNG sources, crop dimensions and foot registration")
