"""Controller, keyboard and pointer navigation for the campaign's editable screens."""
from __future__ import annotations

import json
from math import atan2, degrees, floor, hypot
from textwrap import wrap

import engine
from engine.adventure_ui import ScreenCanvas, validate_screens
from engine.input import GamepadButton as Pad, InputDevice, Key, MouseButton


if __package__:
    from .chart import CityChart
else:
    from chart import CityChart


CREAM = "#FFEDCB"
AQUA = "#8CE5CD"
MUTED = "#BED0C8"
DARK = "#13353A"
GOLD = "#FFC979"


def money(value):
    return f"${value:,}"


def remaining(seconds):
    seconds = max(0, round(seconds))
    return f"{seconds//60:02d}:{seconds%60:02d}"


class Interface:
    def __init__(self, scene, assets, campaign, game):
        validate_screens(campaign.data)
        self.game, self.scene = game, scene
        self.screens = {r["id"]:r for r in campaign.data["screens"]}
        spec = campaign.data.get("presentation", {}).get("font", {})
        metrics = json.loads((campaign.root/spec.get("metrics", "ui/advances.json")).read_bytes())
        if isinstance(metrics, dict):
            regions = {char:engine.AtlasRegion(*region) for char,region in metrics["glyphs"].items()}
        else:
            regions = {chr(i+32):engine.AtlasRegion(i%16*64+3, i//16*64+6, max(6, round(a*.05)+3), 49)
                       for i,a in enumerate(metrics)}
        font = engine.FontAtlas(assets.texture(spec.get("art", "ui/letterforms.png")), regions)
        self.canvas = ScreenCanvas(scene, font)
        self.chart = CityChart(scene,campaign)
        self.page = ""
        self.target = ""
        self.index = 0
        self.pad = False
        self.stick_delay = 0.
        self.refresh_in = 0.
        start=game.campaign.start
        opening=game.state["tick"]==0 and not game.state["interior"] and hypot(game.state["x"]-start[0],game.state["y"]-start[1])<20
        self.message = game.settings.get("openingText","") if opening else ""
        self.message_time = 10. if self.message else 0.
        self.last_message = ""
        self.rows = []
        if game.state["interior"]:
            self._open_place(game.state["interior"])
        self.refresh(0)

    @property
    def paused(self):
        return self.page in {"pause","ending"} or bool(self.game.state["ending"])

    def _open(self, page, target=""):
        self.page, self.target, self.index = page, target, 0
        self.refresh_in = 0
        self.stick_delay = .19

    def _open_place(self, pid):
        self.target = pid
        place = next((r for r in self.game.nearby() if r["id"]==pid), {})
        kind = place.get("kind","interaction")
        page = {"dock":"garage","vehicle":"garage","surrender":"escape"}.get(kind,kind)
        self._open(page if page in self.screens else "interaction", pid)

    def _back(self):
        if self.page=="ending":
            return
        if self.page=="portfolio":
            self._open("journal")
        elif self.page=="journal" and self.game.state["interior"]:
            self._open_place(self.game.state["interior"])
        elif self.page=="pause" and self.game.state["interior"]:
            self._open_place(self.game.state["interior"])
        elif self.game.state["interior"]:
            self.game.act("outside")
            self._open("")
        else:
            self._open("")

    def _interact(self):
        place = self.game.nearest()
        if self.game.state["vehicle"] and not place:
            self.game.act("exit")
            return
        self._open_place(place["id"] if place else "")
        inside = next((r for r in self.game.options(self.target) if r["id"].startswith("inside:")), None)
        if inside:
            self.game.act(inside["id"], self.target)

    def _options(self):
        g = self.game
        if self.page == "pause":
            options = [{"id":"back","label":"Resume campaign"}]
            if g.slots and (g.slots.directory/"slot-safehouse.json").is_file():
                options.append({"id":"load","label":"Reload safehouse checkpoint"})
            return [*options,{"id":"quit","label":"Quit to desktop"}]
        if self.page=="journal":
            return [{"id":"portfolio","label":"Review holdings and releases"},{"id":"back","label":"Return to the city"}]
        if self.page=="portfolio":
            return [{"id":"back","label":"Back to journal"}]
        if self.page=="ending":
            return g.options()
        actions = g.options(self.target or None)
        actions = [a for a in actions if not a["id"].startswith(("info:","inside:")) and a["id"]!="outside"]
        if not self.target and not self.game.state["vehicle"]:
            actions.append({"id":"journal","label":"Open city map and journal"})
        actions.append({"id":"back","label":"Return to the street"})
        return actions

    def _choose(self, option):
        key = option["id"]
        try:
            if key=="back":
                self._back()
            elif key in {"portfolio","journal"}:
                self._open(key)
            elif key=="load":
                self.game.load()
                self._return_to_game()
            elif key=="quit":
                engine.request_quit()
            else:
                self.game.act(key, None if self.page=="ending" else self.target or None)
                if key.startswith(("enter:", "complete:", "mission:")) or key in ("exit", "retry", "new", "depart"):
                    if self.game.state["interior"] and key not in ("retry","new"):
                        # Keep mission dialogue visible after leaving the office.
                        message = self.game.state["message"]
                        self.game.act("outside")
                        self.game.notice(message)
                    self._return_to_game()
            self.index = 0
        except ValueError as exc:
            self.game.notice(str(exc))
        self.refresh_in = 0

    def _return_to_game(self):
        if self.game.state["interior"]:
            self._open_place(self.game.state["interior"])
        else:
            self._open("")

    def update(self, dt, controls):
        self.pad = controls.active_device is InputDevice.GAMEPAD
        if self.game.state["ending"] and self.page!="ending":
            self._open("ending")
        if controls.pressed(Key.ESCAPE, Pad.START):
            self._back() if self.page else self._open("pause")
            return True
        if controls.pressed(Key.TAB, Pad.BACK) and self.page not in {"pause","ending"}:
            self._back() if self.page in {"journal","portfolio"} else self._open("journal")
            return True
        if not self.page:
            if controls.pressed(Key.E, Pad.WEST):
                self._interact()
                return True
            return False
        if controls.pressed(Key.BACKSPACE, Pad.EAST):
            self._back()
            return True
        options = self._options()
        if not options:
            return True
        self.index = min(self.index,len(options)-1)
        self.stick_delay = max(0.,self.stick_delay-dt)
        stick = controls.left_stick.y
        delta = int(controls.pressed(Key.DOWN, Key.S, Pad.DPAD_DOWN))-int(controls.pressed(Key.UP, Key.W, Pad.DPAD_UP))
        if not delta and abs(stick)>.55 and not self.stick_delay:
            delta = -1 if stick>0 else 1
        if delta:
            self.index = (self.index+delta)%len(options)
            self.stick_delay,self.refresh_in=.18,0
        if self.target and not self.game.state["interior"]:
            direction = int(controls.pressed(Key.RIGHT, Pad.DPAD_RIGHT))-int(controls.pressed(Key.LEFT, Pad.DPAD_LEFT))
            places = [r["id"] for r in self.game.nearby()]
            if direction and self.target in places:
                self._open_place(places[(places.index(self.target)+direction)%len(places)])
        if controls.pressed(Key.ENTER, Key.E, Pad.SOUTH, Pad.WEST):
            self._choose(options[self.index])
        elif controls.pressed(MouseButton.LEFT) and controls.pointer_press:
            p = controls.pointer_press
            w,h = controls.viewport.window_size
            for index, x, y, width, height in self.rows:
                if x<=p.x*1280/w<=x+width and y<=p.y*720/h<=y+height and index<len(options):
                    self._choose(options[index])
                    break
        return True

    def _values(self):
        g,s = self.game,self.game.state
        objective = g.objective()
        hour = floor(g.hour()*60)
        b = g.balances()
        car = g.current_vehicle()
        stages=g.campaign.data.get("stages",[])
        stage=stages[s["stage"]-1]["name"] if 0<s["stage"]<=len(stages) else f"{s['stage']} / {len(stages)}"
        return {"district":g.tables["districts"].get(g.district(),{}).get("name","Nassau"),
                "day":str(s["day"]), "clock":f"{hour//60:02d}:{hour%60:02d}",
                "cash":money(b["cash"]), "fund":money(b["fund"]), "pending":money(b["pending"]),
                "remaining":money(b["portfolio"]), "escapeNet":money(s["endingWealth"] if s["ending"] else g.retained()),
                "countdown":remaining(g.pending_seconds()) if s["pending"] else "No release",
                "health":f"{s['health']:.0f}%", "stamina":f"{s['stamina']:.0f}%",
                "investigation":f"{s['investigation']:.0f}%", "bounty":f"{s['bounty']:.0f}%",
                "mission":objective["name"] if objective else "Explore Nassau","stage":stage,
                "vehicle":car["name"] if car else "On foot","inventory":f"{sum(s['inventory'].values())} items",
                "properties":str(len(s["properties"])), "encounter":s["encounter"]["name"] if s["encounter"] else "Quiet",
                "settled":f"{len(s['settled'])} / {len(g.tables['holdings'])}", "relationships":str(len(s["relationships"])),
                "fare":money(g.settings.get("escapeFare",0))}

    def _map(self, x, y, w, h, detailed=False):
        self.chart.draw(self.canvas,self.game,x,y,w,h,detailed)

    def _hud(self, values):
        c,g=self.canvas,self.game
        for r in self.screens.values():
            if r.get("kind")!="hud" or r.get("visible",True) is False: continue
            key,x,y,w,h=r["id"],r["x"],r["y"],r["width"],r["height"]
            layout=r.get("layout","card")
            c.rect(key+"-card",x,y,w,h,r["background"],.90)
            if layout=="map":
                self._map(x+3,y+3,w-6,h-23)
                c.text(key+"-help","BACK  Journal" if self.pad else "TAB  Map & journal",x+6,y+h-18,14,CREAM,w-12)
                continue
            if layout=="ledger":
                fields=r.get("fields",[])
                line=(h-10)/max(1,len(fields))
                for index,field in enumerate(fields):
                    cy=y+5+index*line
                    c.text(key+str(index)+"-label",field["label"].upper(),x+11,cy+4,14,r["accent"],w*.46)
                    c.text(key+str(index)+"-value",values[field["binding"]],x+w*.52,cy,23,CREAM,w*.46)
                continue
            if layout=="bars":
                fields=r.get("fields",[])
                line=(h-6)/max(1,len(fields))
                for index,field in enumerate(fields):
                    binding=field["binding"]
                    cy=y+3+index*line
                    c.text(key+binding+"-name",field["label"],x+9,cy,12,CREAM,34)
                    c.rect(key+binding+"-bg",x+41,cy+3,w-52,6,"#47605D")
                    reading=g.state.get(binding,0)
                    amount=reading if isinstance(reading,(float,int)) else 0
                    c.rect(key+binding+"-bar",x+41,cy+3,(w-52)*max(0,min(100,amount))/100,6,
                           "#F29670" if binding=="health" else "#76D3B4")
                continue
            if layout in {"line","pressures"}:
                fields=r.get("fields",[])
                if layout=="line":
                    line="  /  ".join(values[field["binding"]] for field in fields)
                else:
                    line="     ".join(field["label"]+" "+values[field["binding"]] for field in fields)
                c.text(key+"-line",line,x+10,y+3,16,MUTED,w-16)
                continue
            c.rect(key+"-edge",x,y,3,h,r["accent"])
            c.text(key+"-title",r["name"],x+12,y+5,13,r["accent"],w-22)
            rows=r.get("fields",[])
            line=min(24,(h-23)/max(1,len(rows)))
            for i,field in enumerate(rows):
                binding=field["binding"]
                val=values[binding]
                if binding in {"district","mission"}:
                    c.text(key+binding,val,x+12,y+21+i*line,23,CREAM,w-24)
                    if binding=="mission" and len(rows)==1 and h>=65 and (goal:=g.objective()):
                        dx,dy=goal["x"]-g.state["x"],goal["y"]-g.state["y"]
                        bearing=("E","SE","S","SW","W","NW","N","NE")[round(degrees(atan2(dy,dx))/45)%8]
                        district=g.campaign.district_at(goal["x"],goal["y"])
                        name=g.tables["districts"].get(district,{}).get("name","")
                        label="Here" if hypot(dx,dy)<45 else bearing
                        c.text(key+"-direction",f"{label}  /  {name}",x+12,y+47,15,MUTED,w-24)
                else:
                    size=min(18,line+1)
                    c.text(key+binding+"key",field["label"],x+12,y+20+i*line,size,MUTED,w*.43)
                    c.text(key+binding,val,x+w*.46,y+20+i*line,size,CREAM,w*.52)
        s=g.state
        hint=self.game.nearest()
        prompt=("X" if self.pad else "E")+"  "+(hint["name"] if hint else ("Leave vehicle" if s["vehicle"] else "Inventory"))
        c.rect("action-card",837,655,421,41,DARK,.94)
        c.text("action-prompt",prompt,849,663,22,CREAM,401)
        if s["encounter"]:
            c.rect("threat-strip",440,19,375,39,"#732F36")
            c.text("active-threat",s["encounter"]["name"],453,27,23,CREAM,350)

    def _lines(self,key,message,x,y,w,h=19,limit=3,tint=CREAM):
        lines=wrap(message,max(15,round(w/(h*.48))),break_long_words=False)[:limit]
        for i,line in enumerate(lines):
            self.canvas.text(key+str(i),line,x,y+i*(h+3),h,tint,w)
        return len(lines)*(h+3)

    def _menu(self, values):
        c,g=self.canvas,self.game
        r=self.screens.get(self.page,self.screens.get("interaction"))
        if not r: return
        x,y,w,h=(r[k] for k in ("x","y","width","height"))
        bg,accent=r["background"],r["accent"]
        c.rect("menu-sheet",x,y,w,h,bg,.97)
        c.rect("menu-edge",x,y,w,4,accent)
        c.text("menu-section",r["name"].upper(),x+22,y+14,17,accent,w-44)
        place = g.campaign.instances.get(self.target,{})
        title=place.get("name",r["name"])
        if self.page=="ending":
            title=g.tables["endings"].get(g.state["ending"],{}).get("name","Campaign concluded")
        c.text("page-title",title,x+22,y+37,33,CREAM,w-44)
        entries=r.get("fields",[])
        cursor=y+86
        for i,field in enumerate(entries):
            colw=(w-46)/2
            px=x+22+(i%2)*colw
            py=cursor+(i//2)*37
            c.text("field-label"+str(i),field["label"].upper(),px,py,12,MUTED,colw-5)
            c.text("field-val"+str(i),values[field["binding"]],px,py+13,18,CREAM,colw-5)
        cursor+=((len(entries)+1)//2)*37+9
        if self.page=="journal":
            chart_width=min((w-44)*.66,500)
            chart_height=chart_width*(self.chart.maxy-self.chart.miny)/(self.chart.maxx-self.chart.minx)
            self._map(x+22,cursor,chart_width,chart_height,True)
            if target:=g.objective():
                tx=x+chart_width+38
                tw=w-chart_width-59
                c.text("brief-title","OBJECTIVE",tx,cursor+1,14,accent,tw)
                self._lines("brief",target["description"],tx,cursor+22,tw,19,6)
            cursor+=chart_height+12
            legend=("Left stick  Move    LB  Sprint    A  Dodge    B  Strike    X  Interact" if self.pad else
                    "WASD  Move    Ctrl  Sprint    Space  Dodge    X  Strike    E  Interact")
            c.text("journal-controls",legend,x+22,cursor+3,16,AQUA,w-44)
            cursor+=29
        elif self.page=="portfolio":
            for index,row in enumerate(g.portfolio()):
                cy=cursor+index*25
                c.text("holding-name"+str(index),row["name"],x+22,cy,18,CREAM,w*.47)
                c.text("holding-value"+str(index),money(row["value"]),x+w*.51,cy,17,CREAM,w*.21)
                c.text("holding-status"+str(index),row["status"].upper(),x+w*.76,cy,15,accent,w*.21)
            cursor+=len(g.portfolio())*25+6
        elif self.page=="ending":
            cursor+=self._lines("ending-story",g.state["epilogue"],x+22,cursor,w-44,22,5)+9
        options=self._options()
        self.index=min(max(0,self.index),max(0,len(options)-1))
        detail=options[self.index].get("detail","") if options else ""
        bottom=y+h-93
        count=max(1,min(8,int((bottom-cursor)/32)))
        start=max(0,min(self.index-count+1,len(options)-count))
        self.rows=[]
        for i,row in enumerate(options[start:start+count],start):
            ry=cursor+(i-start)*32
            selected=i==self.index
            if selected:
                c.rect("selected",x+16,ry,w-32,30,"#356662")
                c.rect("select-rule",x+16,ry,3,30,accent)
            c.text("choice"+str(i-start),row["label"],x+28,ry+4,21,CREAM if selected else MUTED,w-59)
            self.rows.append((i,x+16,ry,w-32,30))
        if len(options)>count:
            c.text("scroll",f"{self.index+1}/{len(options)}",x+w-75,y+14,15,accent,58)
        self._lines("choice-detail",detail,x+22,bottom+4,w-44,17,2)
        controls="D-pad  Choose    A  Confirm    B  Back" if self.pad else "Arrows  Choose    Enter  Confirm    Esc  Back"
        c.text("menu-help",controls,x+22,y+h-32,17,accent,w-44)

    def refresh(self, dt):
        self.message_time=max(0,self.message_time-dt)
        game=self.game
        if game.state["ending"] and self.page!="ending": self._open("ending")
        notice=game.state.get("message","")
        if notice!=self.last_message:
            self.last_message=notice
            self.message=notice
            self.message_time=6.5
            self.refresh_in=0
        self.refresh_in-=dt
        if self.refresh_in>0: return
        self.refresh_in=.1
        self.canvas.begin()
        self.chart.hide()
        values=self._values()
        if self.page: self._menu(values)
        else: self._hud(values)
        rule=game.state.get("ruleNotice","") if game.state.get("ruleNoticeUntil",-1)>game.state["clock"] else ""
        line=(self.message if self.message_time>0 else "") or rule
        venue=game.campaign.instances.get(game.state["interior"],{})
        journal_brief=(game.objective() or {}).get("description") if self.page=="journal" else ""
        if line and self.page!="ending" and line!=venue.get("name") and line!=journal_brief:
            box_x,box_y,box_w=(22,545,641) if not self.page else (20,638,665)
            self.canvas.rect("message-card",box_x,box_y,box_w,73,DARK,.96)
            self._lines("message",line,box_x+12,box_y+5,box_w-24,18,3)
        self.canvas.end()
