"""Bake repeatable cold-press paper tooth and fine fibers for the pigment shader."""
from pathlib import Path
import numpy as np
from PIL import Image

def bake() -> None:
    rng=np.random.default_rng(147)
    size=512
    tex=rng.normal(size=(size,size))
    freq=np.fft.fftfreq(size)
    x,y=np.meshgrid(freq,freq)
    spectrum=np.fft.fft2(tex)
    def fibers(sx,sy):
        layer=np.fft.ifft2(spectrum*np.exp(-((x*sx)**2+(y*sy)**2))).real
        return layer/layer.std()
    tooth=fibers(8.5,8.5)*.55+fibers(3,2.5)*.32+fibers(20,18)*.13
    fiber=fibers(2.3,11.5)*.63+fibers(21,3)*.37
    grain=np.stack((tooth,fiber,fibers(32,36)),axis=2)
    image=Image.fromarray(np.uint8(np.clip(127+grain*39,0,255)))
    image.save(Path(__file__).resolve().parents[1]/"assets/materials/watercolor_paper.png",optimize=True)

if __name__=="__main__":
    bake()

