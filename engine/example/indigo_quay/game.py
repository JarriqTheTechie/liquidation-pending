"""Bring the playable ferry road, crowd and sword mission into the native SDL GPU window."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from math import atan2, cos, degrees, exp, hypot, radians, sin
import engine
from engine.geometry import Position, Transform
from engine.input import Controls, GamepadButton, Key
from engine.scene import Material, ModelInstance, SceneFile
from . import market
from .controls import read_command
from .crowd import Citizen
from .effects import Atmosphere
from .hud import Interface
from .mission import Command, Event, Fighter, Mission, Stage
from .renderer import run_window
from .sword import LOOPS, TICK


@dataclass
class Performer:
    root: Transform
    model: ModelInstance
    far: Transform | None
    blade: Transform | None
    action: int = -1

    def sync(self, actor: Citizen | Fighter, detailed: bool, frozen: bool, armed: bool) -> None:
        shown = detailed and actor.visible
        self.root.visible=shown
        if self.far:
            self.far.visible=actor.visible and not detailed
            if self.far.visible:
                stride=sin(actor.clip_time*9.8) if actor.clip in ("Run","Walk") else 0
                self.far.position=actor.position+Position(y=.022*abs(stride))
                self.far.roll_degrees=1.8*stride
                self.far.rotation_y_degrees=actor.yaw
        if self.blade:self.blade.visible=armed
        playback=self.model.playback
        if not shown:
            if playback and playback.playing:playback.pause()
            self.action=-1
            return
        self.root.position=actor.position
        self.root.rotation_y_degrees=actor.yaw
        if self.action!=actor.action_id or playback is None or playback.name!=actor.clip:
            if self.action==-1:
                playback=self.model.play(actor.clip,loop=actor.clip in LOOPS)
            else:
                playback=self.model.crossfade(actor.clip,seconds=.085 if actor.clip in LOOPS else .035,loop=actor.clip in LOOPS)
            self.action=actor.action_id
        t=actor.clip_time%playback.duration if playback.loop else min(actor.clip_time,playback.duration)
        if abs(t-playback.time)>TICK*.66:playback.seek(t)
        if frozen:playback.pause()
        elif not playback.playing and (playback.loop or t<playback.duration-TICK*.5):playback.play()


class IndigoQuay:
    def __init__(self, *, cinematic: bool=True, mute: bool=False,watercolor:bool=True) -> None:
        self.cinematic=cinematic
        self.watercolor=watercolor
        m=self.mission=Mission()
        self.scene=engine.Scene()
        self.controls=Controls(mouse_look=True)
        self.audio=None if mute else engine.Audio()
        self.focus=Transform(position=m.player.position+Position(y=1.15))
        self.camera=engine.ThirdPersonCamera(m.world,self.focus,preferred_distance=4.15,
            direction=Position(y=.16,z=-1),radius=.18,layers=1,
            projection=engine.Perspective(vertical_fov_degrees=49,near=.38,far=520))
        self.level=SceneFile(scene=self.scene,camera=self.camera,collision=m.world,assets=engine.AssetDirectory(market.ASSETS))
        market.populate(self.scene,cinematic)
        self.cast={}
        surface=Material(lit=True,sampling="mipmap",casts_shadow=True,receives_shadow=True)
        for actor in (m.player,*m.enemies,*m.crowd):
            root=Transform(position=actor.position,rotation_y_degrees=actor.yaw)
            path="models/cast/"+actor.model
            self.scene.add(engine.Model(path+".glb",transform=root,material=surface),name=actor.id)
            instance=self.level.model(actor.id)
            far=None
            if isinstance(actor,Citizen):
                far=Transform(position=actor.position,rotation_y_degrees=actor.yaw)
                self.scene.add(engine.Model(path+"_far.glb",transform=far,material=surface))
            weapon=instance.part("Blade") if actor is m.player else None
            self.cast[actor.id]=Performer(root,instance,far,weapon)
        self.fx=Atmosphere(self.scene,self.audio)
        self.hud=Interface(self.scene)
        self.yaw=-30.
        self.landing_pan=True
        self.tilt=8.
        self.elapsed=0.
        self.shake=0.
        self.hidden_hud=False
        self.present((),initial=True)
        self.scene.on_update=self.update

    def _camera(self, initial: bool=False) -> None:
        m=self.mission
        if m.paused:return
        p=m.player.position
        target=m.target if m.in_combat else None
        controls=self.controls
        if target and target.alive:
            v=target.position-p
            separation=hypot(v.x,v.z)
            angle=degrees(atan2(v.x,v.z))
            self.yaw+=((angle-self.yaw+180)%360-180)*(1-exp(-8*TICK))
            self.tilt+=(10-self.tilt)*(1-exp(-5*TICK))
            desired=p+v.scaled(.33)+Position(y=1.10)
            orbit=self.yaw+max(22.,48.-separation*3.4)
            distance=min(5.6,3.80+separation*.22)
        else:
            look_input=controls.mouse_delta_x or controls.mouse_delta_y or controls.right_stick.x or controls.right_stick.y or controls.held(Key.LEFT,Key.RIGHT,Key.UP,Key.DOWN)
            if look_input or m.stage!=Stage.LANDING:
                self.landing_pan=False
            if self.landing_pan and m.player.clip in ("Walk","Run"):
                self.yaw+=(1.5-self.yaw)*(1-exp(-1.3*TICK))
            self.yaw+=controls.mouse_delta_x*.13+controls.right_stick.x*2.75+(controls.held(Key.RIGHT)-controls.held(Key.LEFT))*1.86
            self.tilt=max(-25,min(49,self.tilt+controls.mouse_delta_y*.105-controls.right_stick.y*1.75+
                                   (controls.held(Key.DOWN)-controls.held(Key.UP))*1.1))
            right=Position(x=cos(radians(self.yaw)),z=-sin(radians(self.yaw)))
            desired=p+Position(y=1.20)+right.scaled(.45)
            distance=4.15
            orbit=self.yaw
        if initial or (self.focus.position-desired).length()>7:self.focus.teleport(desired)
        else:self.focus.position+=(desired-self.focus.position).scaled(1-exp(-16*TICK))
        a,b=radians(orbit),radians(self.tilt)
        self.camera.direction=Position(x=-sin(a)*cos(b),y=sin(b),z=-cos(a)*cos(b))
        self.camera.preferred_distance=distance
        self.camera.update(TICK)
        self.camera.pitch_degrees+=self.shake*sin(self.elapsed*77)*.36

    def present(self, events: tuple[Event,...], *, initial: bool=False) -> None:
        m=self.mission
        if not m.paused:self.elapsed+=TICK
        self.shake=(1. if any(e.kind in ("deflect","break") for e in events) else self.shake*.76)
        near=sorted(((c.position-m.player.position).length(), c.id) for c in m.crowd if c.visible)
        detailed={key for distance,key in near[:5 if self.cinematic else 2] if distance<(15 if self.cinematic else 9)}
        for f in (m.player,*m.enemies):
            self.cast[f.id].sync(f,f is m.player or f.engaged or (f.position-m.player.position).length()<27,
                                 m.paused or bool(m.hitstop),m.in_combat)
        for c in m.crowd:
            self.cast[c.id].sync(c,c.id in detailed or bool(m.dialogue and c.name==m.speaker),m.paused,False)
        self._camera(initial)
        market.animate(self.scene,self.elapsed,m.damage)
        if not initial:self.fx.update(m,self.camera,events)
        self.hud.update(m,self.controls,self.camera,self.hidden_hud,watercolor=self.watercolor)

    def advance(self, cmd: Command) -> None:
        self.present(self.mission.step(cmd))

    def update(self, dt: float) -> None:
        if self.controls.pressed(Key.V):
            self.watercolor=not self.watercolor
        if self.controls.pressed(Key.BACKSPACE,GamepadButton.DPAD_LEFT) and (self.mission.paused or self.mission.stage in (Stage.COMPLETE,Stage.DEFEAT)):
            engine.request_quit()
            return
        self.advance(read_command(self.controls,self.yaw))

    def run(self, *, size: tuple[int,int]=(1920,1080), fullscreen: bool=False,
            on_frame: Callable[[float],None]|None=None) -> None:
        run_window(self.level,self.controls,self.audio,market.light(self.cinematic),
                   lambda:self.mission.player.position,cinematic=self.cinematic,
                   size=size,fullscreen=fullscreen,on_frame=on_frame,watercolor=lambda:self.watercolor,
                   wind_clock=lambda:self.elapsed)

