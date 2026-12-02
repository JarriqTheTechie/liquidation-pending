"""Parallax garden paintings, luminous mechanisms, and the Seedkeeper's instrument panel."""

from dataclasses import dataclass
import json
from math import cos, exp, pi, sin
from typing import TYPE_CHECKING, Any
import unicodedata

import engine
from engine import Vec2
from engine.assets import AssetDirectory, TextureData
from engine.geometry import Color, WHITE
from engine.input import Controls, InputDevice
from engine.starters import Placement

if TYPE_CHECKING or __package__:
    from .game import Game
else:
    from game import Game


INK = Color(.045, .099, .108)
IVORY = Color(.91, .93, .81)
AMBER = Color(1., .79, .42)
MINT = Color(.55, .92, .79)
ORIGIN = Vec2()
FOOT = Vec2(.5, 1.)
DOT = TextureData(width=1,height=1,rgba=bytes([255,255,255,255]))
PUNCTUATION = {ord("’"):"'",ord("“"):'"',ord("”"):'"',ord("—"):"-",ord("–"):"-",ord("…"):"..."}


def glow() -> TextureData:
    size = 32
    rgba = bytearray()
    for y in range(size):
        for x in range(size):
            radius = ((x + .5 - 16) / 16) ** 2 + ((y + .5 - 16) / 16) ** 2
            alpha = max(0., 1. - radius) ** 2
            rgba.extend((255, 245, 204, round(255 * alpha)))
    return TextureData(width=size, height=size, rgba=bytes(rgba))


def pollen_veil() -> TextureData:
    width, height = 40, 96
    rgba = bytearray()
    for y in range(height):
        t = (y + .5) / height
        edge = min(1., t * 15, (1 - t) * 15)
        for x in range(width):
            u = (x + .5) / width
            core = exp(-20 * (u - .51) ** 2)
            strands = sum(exp(-abs(u - center) * 35) for center in
                          (.27 + .12 * sin(t * 4 * pi), .69 + .13 * cos(t * 3 * pi)))
            alpha = min(1., .33 * core + .67 * strands) * edge
            rgba.extend((round(214 + 40 * core), round(110 + 81 * core), round(62 + 50 * core), round(255 * alpha)))
    return TextureData(width=width, height=height, rgba=bytes(rgba))


GLOW, VEIL = glow(), pollen_veil()


@dataclass
class Particle:
    sprite: engine.Sprite
    velocity: Vec2 = Vec2()
    remaining: float = 0.


class View:
    def __init__(self, scene: engine.Scene, game: Game, assets: AssetDirectory, *,
                 zoom: float = 1., controls: Controls | None = None) -> None:
        self.scene, self.game = scene, game
        self.zoom = zoom
        self.time = 0.
        self.has_next = self.near_door = False
        self.campaign_score: tuple[int,int] | None = None
        self.notice_timer = 0.
        self.particle_index = 0
        self.near_switch = False
        self.state: dict[str, Any] = {}
        self.controls = controls if controls is not None else Controls()
        self.camera = Vec2()
        self.room = game.course
        metrics = json.loads((game.campaign.root/"ui/advances.json").read_bytes())
        self.font = engine.FontAtlas(assets.texture("ui/letterforms.png"), {
            chr(i+32): engine.AtlasRegion(i%16*64+3,i//16*64+6,max(6,round(a*.05)+3),49)
            for i,a in enumerate(metrics)})
        self.sprite(DOT,Vec2(-2048,-2048),Vec2(self.room.width+4096,self.room.height+4096),-30,
                    pivot=ORIGIN,tint=INK)
        scenery = scene.get(scene.entity("conservatory"))
        assert isinstance(scenery,engine.Sprite)
        self.scenery = scenery
        art = game.campaign.art
        self.canopies = [(item, item.transform.position) for item in scene.objects
                         if isinstance(item, engine.Sprite) and item.texture == art.get("foliage","art/foliage.png")
                         and item.transform.position.y <= 0]
        self.ledge = art["platform"]
        self.seed_art = art["chime"]
        self.iris_art = art["bell_tower"]
        leaf = art.get("shutter_leaf","art/iris-leaf.png")
        rim = art.get("shutter_frame","art/iris-frame.png")
        halo: str | TextureData = art.get("spark_glow", "") or GLOW
        for p in game.platforms:
            self.catwalk(p)
        # Give each contiguous top edge from the editable tile map a painted lip.
        for layer in scene.objects:
            if not isinstance(layer,engine.TileLayer):
                continue
            rows = layer.rows
            for y,row in enumerate(rows):
                top = [bool(cell and (y == 0 or not rows[y-1][x])) for x,cell in enumerate(row)] + [False]
                start = None
                for x,visible in enumerate(top):
                    if visible and start is None:
                        start = x
                    elif not visible and start is not None:
                        self.deck(Vec2(start*16,y*16),float((x-start)*16),22.)
                        start = None
        for lift in game.lifts:
            p=lift.placement
            center=p.position + p.size*.5
            self.sprite(DOT,center+p.travel*.5,Vec2(2,max(2,abs(p.travel.y))),-1,tint=AMBER,opacity=.53)
            art_pose = engine.Transform2D(parent=lift.collider.transform, position=Vec2(0, -p.size.y/2))
            scene.add(engine.Sprite(self.ledge,transform=art_pose,size=Vec2(p.size.x,22),layer=1,
                                    pivot=Vec2(.5,0)),name=p.id)
        self.seeds = [self.sprite(self.seed_art,p.position,Vec2(15,19),3,name=p.id) for p in game.pickup_objects]
        self.hazards = [self.sprite(art.get("pollen_veil","") or VEIL,p.position,p.size,3,pivot=ORIGIN,name=p.id) for p in game.hazards]
        self.pollen = [[self.sprite(halo,p.position,Vec2(3.5,4.5),4)
                        for _ in range(max(11,round(p.size.y/4.5)))] for p in game.hazards]
        project_art = assets if assets.root == game.campaign.root else AssetDirectory(game.campaign.root)
        self.wells: list[engine.Sprite] = []
        self.well_parts: list[tuple[engine.Sprite, ...]] = []
        for p in game.flag_objects:
            if path := game.course.graphics.get(p.id):
                self.wells.append(self.sprite(project_art.artwork(path), p.position, Vec2(26, 32), 3,
                                              pivot=FOOT, name=p.id, tint=WHITE))
                self.well_parts.append(())
                continue
            self.wells.append(self.sprite(self.seed_art,p.position-Vec2(0,20),Vec2(12,16),3,name=p.id))
            foot = self.sprite(self.ledge,p.position,Vec2(18,5),2,pivot=FOOT)
            stem = self.sprite(leaf,p.position-Vec2(0,3),Vec2(4,10),2,pivot=FOOT)
            cradle = self.sprite(rim,p.position-Vec2(0,10),Vec2(14,5),2,pivot=FOOT)
            aura = self.sprite(halo,p.position-Vec2(0,21),Vec2(26,28),2,opacity=.33)
            self.well_parts.append((foot,stem,cradle,aura))
        self.doors = {p.id:self.sprite(self.iris_art,p.position,p.size,2,pivot=ORIGIN,name=p.id) for p in self.room.matching("door")}
        self.door_lights = {p.id:self.sprite(halo,p.position+Vec2(p.size.x*.5,p.size.y*.39),
                                             Vec2(p.size.x*.29,p.size.x*.29),3)
                            for p in self.room.matching("door")}
        for p in self.room.matching("switch","plate"):
            if p.kind == "switch":
                self.sprite(leaf,p.position+Vec2(p.size.x*.5,p.size.y),
                            Vec2(p.size.x*.47,p.size.y*.85),2,pivot=FOOT)
                self.sprite(rim,p.position+Vec2(p.size.x*.5,p.size.x*.52),
                            Vec2(p.size.x,p.size.x),3,name=p.id)
            else:
                self.sprite(art.get("iris_lens","art/iris-lens.png"),p.position,p.size,3,pivot=ORIGIN,name=p.id)
        self.mechanism = None
        if self.room.id in ("arboretum","lens"):
            name = "crown-mechanism" if self.room.id=="lens" else "shutter-mechanism"
            mechanism = scene.get(scene.entity(name))
            assert isinstance(mechanism, engine.CutoutRig)
            self.mechanism = mechanism
        self.motes=[self.sprite(halo,Vec2(),Vec2(2.8,2.8),-2,tint=MINT,opacity=.42) for _ in range(17)]
        self.sparks = [Particle(self.sprite(art.get("bloom_petal",leaf),Vec2(),Vec2(3.8,7),6)) for _ in range(22)]
        for particle in self.sparks:
            particle.sprite.visible=False
        identity=self.panel(9,9,100,34,engine.Anchor.TOP_LEFT)
        accent=self.panel(9,12,1,28,engine.Anchor.TOP_LEFT)
        accent.layout.tint=AMBER
        wordmark=self.label("LUMENWAKE",17,12,8.5,engine.Anchor.TOP_LEFT,AMBER)
        wordmark.spacing=8
        room_title=self.label(self.room.name,17,22,14,engine.Anchor.TOP_LEFT,IVORY)
        identity.layout.width=max(88.,self.measure(room_title.text,14)+16)
        self.panel(9,9,46,34,engine.Anchor.TOP_RIGHT)
        self.label("LUMEN",16,12,8,engine.Anchor.TOP_RIGHT,AMBER).spacing=5
        self.seeds_meter=self.label("0 / 5",16,21,14,engine.Anchor.TOP_RIGHT,IVORY)
        self.strip=self.panel(9,7,250,18,engine.Anchor.BOTTOM_LEFT)
        self.caption=self.label("",16,11,10.,engine.Anchor.BOTTOM_LEFT,IVORY)
        self.card=self.panel(0,0,285,112,engine.Anchor.CENTER)
        self.end_title=self.label("ORBIT RESTORED",0,-27,23,engine.Anchor.CENTER,AMBER)
        self.end_title.spacing=3
        self.end_story=self.label("Across the dark, the ring gardens answer.",0,-1,12,engine.Anchor.CENTER,IVORY)
        self.end_score=self.label("",0,19,10,engine.Anchor.CENTER,MINT)
        self.end_prompt=self.label("",0,39,9.5,engine.Anchor.CENTER,IVORY)
        self.refresh(0.,snap=True)

    def sprite(self, texture: str | TextureData | engine.VectorArtwork, position: Vec2, size: Vec2, layer: int, *,
               pivot: Vec2 = Vec2(.5,.5), name: str | None = None, tint: Color = IVORY, opacity: float = 1.) -> engine.Sprite:
        s=engine.Sprite(texture,transform=engine.Transform2D(position=position),size=size,layer=layer,
                        tint=tint,opacity=opacity,pivot=pivot)
        self.scene.add(s,name=name)
        return s

    def deck(self, pos: Vec2, width: float, height: float, name: str | None = None) -> None:
        # Segment long platforms so material details keep a consistent scale.
        total=max(1,round(width / 83))
        for i in range(total):
            self.sprite(self.ledge,pos+Vec2(width*i/total,0),Vec2(width/total+.3,height),1,
                        pivot=ORIGIN,name=name if i==0 else None)

    def catwalk(self, p: Placement) -> None:
        self.deck(p.position,p.size.x,max(18,p.size.y),p.id)

    def panel(self,x: int,y: int,w: int,h: int,anchor: engine.Anchor) -> engine.FilledRect:
        box=engine.FilledRect(layout=engine.ScreenLayout(anchor=anchor,inset_x=x,inset_y=y,width=w,height=h,
            reference_height=278,tint=INK,opacity=.87))
        self.scene.add(box)
        return box

    def label(self,text: str,x: int,y: int,h: float,anchor: engine.Anchor,color: Color) -> engine.Label:
        label=engine.Label(text,font=self.font,layout=engine.ScreenLayout(anchor=anchor,inset_x=x,inset_y=y,height=h,
                           reference_height=278,tint=color))
        self.scene.add(label)
        return label

    def measure(self,text: str,height: float) -> float:
        return sum(self.font.glyphs[g].width for g in text)*height/49

    def fit_caption(self) -> None:
        width,height=self.scene.viewport.window_size
        available=max(85.,width/height*278-32)
        words=self.caption.text.replace("\n"," ").split()
        lines: list[str]=[]
        line=""
        for word in words:
            candidate=f"{line} {word}".strip()
            if line and self.measure(candidate,10)>available:
                lines.append(line)
                line=word
            else:
                line=candidate
        lines.append(line)
        self.caption.text="\n".join(lines)
        self.caption.layout.height=10*len(lines)
        self.strip.layout.height=self.caption.layout.height+8
        self.strip.layout.width=max(self.measure(s,10) for s in lines)+14

    def burst(self,position: Vec2, *, count: int = 7, speed: float = 42.) -> None:
        for i in range(count):
            spark=self.sparks[self.particle_index % len(self.sparks)]
            self.particle_index+=1
            angle=2*pi*i/count
            spark.remaining=.54
            spark.velocity=Vec2(speed*cos(angle),speed*sin(angle)-13)
            spark.sprite.visible=True
            spark.sprite.opacity=.95
            spark.sprite.transform.rotation_degrees = angle*180/pi + 90
            spark.sprite.transform.position=position+Vec2(6*cos(angle),6*sin(angle))

    def bloom(self,position: Vec2) -> None:
        self.burst(position+Vec2(0,5),count=14,speed=69.)

    def message(self,text: str) -> None:
        text=text.translate(PUNCTUATION)
        self.caption.text=unicodedata.normalize("NFKD",text).encode("ascii","replace").decode("ascii")
        self.notice_timer=2.6

    def restore_mechanism(self,state: dict[str, Any]) -> None:
        if self.mechanism is None:
            return
        open_on_arrival = (state["enabled"].get("lens/solar-iris",False) if self.room.id=="lens"
                           else not state["enabled"].get("arboretum/pollen-curtain",True))
        if open_on_arrival:
            self.mechanism.play("open")
            self.mechanism.seek(self.mechanism.clips["open"].duration)
            self.mechanism.pause()

    def status(self,state: dict[str, Any]) -> None:
        self.state=state
        self.seeds_meter.text=f"{len(state['collected'])} / 5"
        for key,sprite in self.doors.items():
            identity=f"{self.room.id}/{key}"
            unlocked=state['doors'].get(identity,True)
            sprite.tint=Color(1.,.97,.87) if unlocked else Color(.76,.65,.55)
            lamp=self.door_lights[key]
            lamp.visible=state['visible'].get(identity,True) and state['enabled'].get(identity,True)
            lamp.tint=Color(1.,.84,.56) if unlocked else Color(.72,.39,.21)
            lamp.opacity=(.67+.1*sin(self.time*2)) if unlocked else .25
        if self.game.won:
            self.end_score.text=f"{len(state['collected'])} lumen seeds returned"

    def refresh(self,seconds: float, *, snap: bool = False) -> None:
        self.time+=seconds
        g=self.game
        camera=self.scene.camera2d
        w,h=self.scene.viewport.window_size
        base_zoom = h / g.campaign.camera_view_height
        bounded = g.campaign.camera_bounds_enabled is not False
        if bounded:
            base_zoom = max(base_zoom, w / self.room.width, h / self.room.height)
        camera.zoom = base_zoom * self.zoom
        visible=Vec2(w/camera.zoom,h/camera.zoom)
        location=g.controller.position
        desired = location - Vec2(visible.x * .40, visible.y * .63)
        if bounded:
            desired = Vec2(max(0., min(self.room.width - visible.x, desired.x)),
                           max(0., min(self.room.height - visible.y, desired.y)))
        self.camera += (desired - self.camera) * g.campaign.follow_blend(seconds, snap=snap)
        if bounded:
            self.camera = Vec2(max(0., min(self.room.width - visible.x, self.camera.x)),
                               max(0., min(self.room.height - visible.y, self.camera.y)))
        camera.position=self.camera
        # Cover the view without stretching the painting. Pan a small amount over its overscan.
        ratio=16/9
        picture_w=max(visible.x,visible.y*ratio)*1.15
        picture_h=picture_w/ratio
        pan_x=max(0., min(1., self.camera.x/max(1.,self.room.width-visible.x)))
        pan_y=max(0., min(1., self.camera.y/max(1.,self.room.height-visible.y)))
        self.scenery.size=Vec2(picture_w,picture_h)
        self.scenery.transform.position=camera.position-Vec2((picture_w-visible.x)*(.23+.54*pan_x),
                                                           (picture_h-visible.y)*(.25+.50*pan_y))
        for canopy,rest in self.canopies:
            canopy.transform.position = rest + Vec2(camera.position.x*.12,camera.position.y*.08)
        for i,s in enumerate(self.motes):
            s.transform.position=camera.position+Vec2((i*43.8+self.time*(2+i%4)-camera.position.x*.27)%visible.x,
                (i*19.4-self.time*(3+i%3)-camera.position.y*.19)%visible.y)
            s.opacity=.26+.32*(.5+.5*sin(self.time*1.7+i))
        for i,s in enumerate(self.seeds):
            s.visible=i not in g.collected and g.enabled(g.pickup_objects[i])
            s.transform.position=g.chimes[i]+Vec2(0,2*sin(i+self.time*2.8))
        for i,s in enumerate(self.hazards):
            hazard=g.hazards[i]
            s.visible=g.enabled(hazard) and self.state.get("visible",{}).get(f"{self.room.id}/{hazard.id}",True)
            s.opacity=.65+.15*sin(self.time*2.5)
            spores=self.pollen[i]
            for j,spore in enumerate(spores):
                spore.visible=s.visible
                if not spore.visible:
                    continue
                height=(j/len(spores)-self.time*(.13+.017*(j%4)))%1
                drift=.5+.36*sin(j*2.40 + self.time*1.6 + height*5)
                spore.transform.position=hazard.position+Vec2(drift*hazard.size.x,height*hazard.size.y)
                spore.tint=Color(1.,.83,.49) if j%3 else Color(.86,.49,.29)
                spore.opacity=(.65+.32*sin(j+self.time*2)) * min(1.,height*10,(1-height)*10)
        for i,s in enumerate(self.wells):
            well=g.flag_objects[i]
            attuned=i<=g.checkpoint
            s.visible=g.enabled(well) and self.state.get("visible",{}).get(f"{self.room.id}/{well.id}",True)
            if not self.well_parts[i]:
                s.opacity=1. if attuned else .75
                continue
            s.transform.position=well.position-Vec2(0,21+1.5*sin(self.time*2+i))
            s.tint=Color(.97,1.,.92) if attuned else Color(.83,.80,.65)
            for part in self.well_parts[i]:
                part.visible=s.visible
            aura=self.well_parts[i][-1]
            aura.transform.position=s.transform.position
            aura.tint=MINT if attuned else AMBER
            aura.opacity=(.45 if attuned else .28)+.05*sin(self.time*2+i)
        for particle in self.sparks:
            if particle.remaining>0:
                particle.remaining-=seconds
                particle.sprite.visible=particle.remaining>0
                particle.sprite.opacity=max(0.,particle.remaining/.54)
                particle.sprite.transform.position+=particle.velocity*seconds
                particle.sprite.transform.rotation_degrees+=seconds*76
                particle.velocity+=Vec2(0,25*seconds)
        self.notice_timer=max(0.,self.notice_timer-seconds)
        binding = self.controls.action_label
        if self.notice_timer<=0:
            nearby=next((p for p in self.room.matching("door","switch") if
                         abs(p.position.x+p.size.x*.5-location.x)<32 and abs(p.position.y+p.size.y*.5-location.y)<42),None)
            if nearby:
                self.caption.text=binding("interact")+("   Turn shutter wheel" if nearby.kind=="switch" else "   Enter iris")
            elif self.room.id=="intake":
                move = "Left stick" if self.controls.prompt_device is InputDevice.GAMEPAD else (
                    f"{binding('move.left')}/{binding('move.right')}")
                self.caption.text=f"{move} to move  |  {binding('jump')} jump  |  {binding('interact')} use  |  {binding('pause')} pause"
            elif self.room.id=="arboretum":
                self.caption.text=(f"{binding('jump')} jump  |  {binding('air-bloom')} in air to bloom  |  "
                                   f"{binding('interact')} use  |  {binding('pause')} pause")
            else:
                self.caption.text="Find both filaments, then stand on the focus plate."
        if g.won:
            self.end_prompt.text=f"{binding('restart')} to plant another dawn"
        for item in (self.card,self.end_title,self.end_story,self.end_score,self.end_prompt):
            item.layout.visible=g.won
        self.strip.layout.visible=self.caption.layout.visible=not g.won
        self.fit_caption()
