"""Rasterize Studio's city geometry once and pan a native HUD atlas over the city."""
from __future__ import annotations

from math import atan2, ceil, degrees, hypot

import engine
from engine.adventure_ui import color
from engine.assets import TextureData
from engine.geometry import MeshData, Vertex, WHITE


class CityChart:
    SCALE = .4
    PAD = 420
    WIDTH = 740
    HEIGHT = 540

    def __init__(self, scene, campaign):
        self.scene = scene
        self.minx = min(r["x"] for r in campaign.districts)
        self.miny = min(r["y"] for r in campaign.districts)
        self.maxx = max(r["x"]+r["width"] for r in campaign.districts)
        self.maxy = max(r["y"]+r["height"] for r in campaign.districts)
        self.origin = (self.minx-self.PAD,self.miny-self.PAD)
        self.width = ceil((self.maxx-self.minx+2*self.PAD)*self.SCALE)
        self.height = ceil((self.maxy-self.miny+2*self.PAD)*self.SCALE)
        self.pixels = bytearray(bytes.fromhex("278080FF") * (self.width*self.height))
        for i,d in enumerate(campaign.districts):
            x,y,w,h=d["x"],d["y"],d["width"],d["height"]
            self.box(x,y,w,h,("A5A883","ACAA82","B7AD83","A2A581")[i%4])
            for street in d.get("streets",[]):
                sx,sy,sw,sh=street
                self.box(sx-4,sy-4,sw+8,sh+8,"E3D7AC")
                self.box(sx,sy,sw,sh,"535F5D")
        for route in campaign.routes:
            row = route.row
            if row["kind"]=="water":
                line_width=row.get("width",64)
                for a,b in zip(route.points,route.points[1:]):
                    self.line(a,b,line_width+5,"BDD9B4")
                    self.line(a,b,line_width,"399AA0")
            elif row["kind"]=="road":
                for a,b in zip(route.points,route.points[1:]):
                    self.line(a,b,4,"BBC4A8")
        for i,r in enumerate(campaign.obstacles):
            w,h=r["width"],r["height"]
            x,y=r["x"]-w/2,r["y"]-h/2
            self.box(x+4,y+5,w,h,"7F8372")
            self.box(x,y,w,h,"656F68")
            self.box(x+4,y+4,w-8,h-8,("CB9E78","C99476","B6AB81","CAA784")[i%4])
            self.box(x+10,y+8,w-20,max(3,h*.13),"D9BA91")
        self.texture=TextureData(width=self.width,height=self.height,rgba=bytes(self.pixels))
        del self.pixels
        self.layers={}
        self.arrows={}
        self.visible=[]

    def box(self,x,y,w,h,ink):
        ox,oy=self.origin
        left=max(0,round((x-ox)*self.SCALE))
        top=max(0,round((y-oy)*self.SCALE))
        right=min(self.width,round((x+w-ox)*self.SCALE))
        bottom=min(self.height,round((y+h-oy)*self.SCALE))
        if right<=left or bottom<=top: return
        row=bytes.fromhex(ink+"FF")*(right-left)
        for ypixel in range(top,bottom):
            start=(ypixel*self.width+left)*4
            self.pixels[start:start+len(row)]=row

    def line(self,a,b,width,ink):
        dx,dy=b[0]-a[0],b[1]-a[1]
        if not dx or not dy:
            self.box(min(a[0],b[0])-width/2,min(a[1],b[1])-width/2,abs(dx)+width,abs(dy)+width,ink)
            return
        steps=max(1,ceil(hypot(dx,dy)/max(2,width*.36)))
        for i in range(steps+1):
            self.box(a[0]+dx*i/steps-width/2,a[1]+dy*i/steps-width/2,width,width,ink)

    def _region(self,box):
        x,y,w,h=box
        return engine.AtlasRegion(round((x-self.origin[0])*self.SCALE),round((y-self.origin[1])*self.SCALE),
                                  round(w*self.SCALE),round(h*self.SCALE))

    def _layer(self,full):
        if full not in self.layers:
            if full:
                boxes=[(self.minx,self.miny,self.maxx-self.minx,self.maxy-self.miny)]
            else:
                boxes=[(x-self.WIDTH/2,y-self.HEIGHT/2,self.WIDTH,self.HEIGHT)
                       for x in range(round(self.minx),round(self.maxx)+1,160)
                       for y in range(round(self.miny),round(self.maxy)+1,120)]
            maps=[]
            for box in boxes:
                image=engine.Image(self.texture,region=self._region(box),
                                   layout=engine.ScreenLayout(reference_height=720,visible=False))
                self.scene.add(image)
                maps.append((box,image))
            self.layers[full]=maps
        return self.layers[full]

    def hide(self):
        for widget in self.visible: widget.layout.visible=False
        self.visible.clear()

    def draw(self,canvas,game,x,y,w,h,full):
        maps=self._layer(full)
        wx,wy=game.state["x"],game.state["y"]
        box,image=min(maps,key=lambda entry:
                      (entry[0][0]+entry[0][2]/2-wx)**2+(entry[0][1]+entry[0][3]/2-wy)**2)
        sx=canvas.scale_x
        image.layout.inset_x,image.layout.inset_y=x*sx,y
        image.layout.width,image.layout.height=w*sx,h
        image.layout.visible=True
        self.visible.append(image)
        left,top,span,tall=box
        def point(px,py):
            return x+(px-left)/span*w,y+(py-top)/tall*h
        px,py=point(wx,wy)
        tag="atlas-full" if full else "atlas-local"
        if target:=game.objective():
            gx,gy=point(target["x"],target["y"])
            clipped=not (x+5<=gx<=x+w-5 and y+5<=gy<=y+h-5)
            gx=max(x+5,min(x+w-5,gx))
            gy=max(y+5,min(y+h-5,gy))
            for suffix,size,tint in (("outline",10,"#563D32"),("core",6,"#FFD173")):
                key=tag+suffix
                canvas.rect(key,gx-size/2,gy-size/2,size,size,tint)
                canvas.items[key].layout.rotation_degrees=45
            if clipped:
                key=tag+"bearing"
                canvas.rect(key,gx-3,gy-1,6,2,"#693A2F")
                canvas.items[key].layout.rotation_degrees=-degrees(atan2(target["y"]-wy,target["x"]-wx))
        if full:
            for district in game.campaign.districts:
                dx,dy=point(district["x"],district["y"])
                width=district["width"]/span*w
                canvas.rect(tag+district["id"]+"-caption",dx+2,dy+2,width-4,16,"#203C3E",.88)
                canvas.text(tag+district["id"],district["name"],dx+6,dy+3,12,"#F9EFCF",width-12)
        if full not in self.arrows:
            vertices=[Vertex(x=ax,y=ay,color=WHITE) for ax,ay in ((.55,0),(-.49,.44),(-.25,0),(-.49,-.44))]
            arrow=engine.ScreenMesh(MeshData(vertices,[0,1,2,0,2,3]),
                                    layout=engine.ScreenLayout(reference_height=720,visible=False))
            self.scene.add(arrow)
            self.arrows[full]=arrow
        arrow=self.arrows[full]
        arrow.layout.inset_x,arrow.layout.inset_y=(px-7)*sx,py-7
        arrow.layout.width,arrow.layout.height=14*sx,14
        arrow.layout.rotation_degrees=-degrees(game.state["facing"])
        arrow.layout.tint,arrow.layout.visible=color("#F1FFEC"),True
        self.visible.append(arrow)
