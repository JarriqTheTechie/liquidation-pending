"""Positional marketplace sound and pooled, small-scale blade, dust and timber effects."""
from engine import Audio
from engine.assets import AssetDirectory
from engine.example.stormbell.effects import Flipbook
from engine.geometry import Position
from engine.scene import Camera, Scene
from .market import ASSETS
from .mission import Event, Mission


class Atmosphere:
    def __init__(self,scene:Scene,audio:Audio|None) -> None:
        texture=AssetDirectory(ASSETS).texture("interface/contacts.png")
        self.spark=Flipbook(scene,texture,row=0)
        self.debris=Flipbook(scene,texture,row=1)
        self.dust=Flipbook(scene,texture,row=2)
        self.audio=audio
        self.piece=""
        if audio:
            for bus,vol in (("score",.40),("town",.39),("foley",.78)):audio.bus(bus).volume=vol

    def update(self,m:Mission,cam:Camera,events:tuple[Event,...]) -> None:
        if m.paused:return
        audio=self.audio
        piece="steel" if m.in_combat else "ferry"
        if audio and not self.piece:
            audio.play("audio/water.wav",loop=True,channel="canal",bus="town")
            audio.play("audio/market.wav",loop=True,channel="traders",bus="town")
        if audio and piece!=self.piece:
            self.piece=piece
            audio.play(f"audio/{piece}.wav",loop=True,channel="music",bus="score")
            audio.bus("town").volume=.13 if m.in_combat else .4
        for e in events:
            if e.kind in ("deflect","guard","break"):
                self.spark.start(e.position,.84 if e.kind=="deflect" else .46,.19)
            elif e.kind=="stall":
                self.debris.start(e.position+Position(y=.55),1.48,.42)
            elif e.kind=="dodge":
                self.dust.start(e.position+Position(y=.12),.67,.29)
            if audio:
                cue={"step":"timber" if 63<e.position.z<77 else "step","swing":"swing",
                     "impact":"impact","deflect":"ring","guard":"ring","break":"impact","stall":"splinter"}.get(e.kind)
                if cue:audio.play_at(f"audio/{cue}.wav",e.position,min_distance=2,max_distance=27,
                                     volume=.34 if e.kind=="step" else .76,bus="foley")
        for effect in (self.spark,self.debris,self.dust):effect.advance(cam)

