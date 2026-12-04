"""Numeric property tracks sampled from the scene's fixed simulation clock."""
from bisect import bisect_right
from dataclasses import dataclass, replace
from math import isfinite
from .world2d import Sprite, Transform2D, Vec2


@dataclass(frozen=True, slots=True)
class PropertyTrack:
    target: str
    property: str
    times: tuple[float, ...]
    values: tuple[float, ...]
    interpolation: str

    def sample(self,time):
        index=bisect_right(self.times,time)-1
        if index<0:return self.values[0]
        if self.interpolation=="step" or index+1==len(self.times):return self.values[index]
        fraction=(time-self.times[index])/(self.times[index+1]-self.times[index])
        return self.values[index]+fraction*(self.values[index+1]-self.values[index])


def _finite(value):
    return type(value) in (int,float) and isfinite(value)


class PropertyAnimation2D:
    def __init__(self, document):
        self.document=document
        self.duration=document["duration"]
        self.loop=document.get("loop",True)
        if not _finite(self.duration) or self.duration<=0 or type(self.loop) is not bool:
            raise ValueError("A property timeline needs a positive duration and a loop setting")
        self.tracks=[]
        destinations=set()
        for row in document["tracks"]:
            target,prop=row["target"],row["property"]
            if not isinstance(target,str) or not isinstance(prop,str) or (target,prop) in destinations:
                raise ValueError("Use one property track per target and property")
            destinations.add((target,prop))
            keys=sorted(row["keys"],key=lambda key:key["time"])
            times=tuple(k["time"] for k in keys)
            values=tuple(k["value"] for k in keys)
            mode=row.get("interpolation","linear")
            if not keys or any(not _finite(t) or not 0<=t<=self.duration for t in times) or len(set(times))!=len(keys):
                raise ValueError("Use unique key times within the timeline")
            if mode not in ("linear","step") or not all(_finite(v) for v in values):
                raise ValueError("Choose linear or step interpolation with finite key values")
            if prop in ("opacity","intensity") and not all(0<=v<=1 for v in values):
                raise ValueError(f"{prop} must be between 0 and 1")
            if prop in ("zoom","radius") and min(values)<=0:
                raise ValueError(f"{prop} must stay positive")
            self.tracks.append(PropertyTrack(target,prop,times,values,mode))

    def apply(self,scene,seconds,targets=None):
        time=seconds%self.duration if self.loop else min(seconds,self.duration)
        for track in self.tracks:
            value=track.sample(time)
            target,prop=track.target,track.property
            if target.startswith("@light/"):
                index=int(target.split("/")[1])
                group=scene.rendering2d
                if group is None or group.lighting is None or not 0<=index<len(group.lighting.lights) or prop not in ("radius","intensity"):
                    raise ValueError(f"Missing light property {target}/{prop}")
                lights=list(group.lighting.lights)
                lights[index]=replace(lights[index],**{prop:value})
                group.lighting=replace(group.lighting,lights=tuple(lights))
                scene.lighting2d=group.lighting
                continue
            if target=="@camera":
                owner=scene.camera2d
                if prop=="zoom":
                    owner.zoom=value
                    continue
            else:
                if targets is not None and target in targets:
                    node=targets[target]
                    if node is None:  # A campaign placement may be collected or temporarily unloaded.
                        continue
                else:
                    node=scene.get(scene.entity(target))
                if prop=="opacity" and isinstance(node,Sprite):
                    node.opacity=value
                    continue
                if prop.startswith("parameter.") and isinstance(node,Sprite) and prop[-1:] in ("0","1","2","3"):
                    node.animated_parameters[int(prop.removeprefix("parameter."))]=value
                    continue
                owner=node if isinstance(node,Transform2D) else node.transform
                if prop.startswith("bone/"):
                    _,bone,prop=prop.split("/",2)
                    owner=node.bones[bone]
            if prop=="rotation" and isinstance(owner,Transform2D):
                owner.rotation_degrees=value
            elif prop in ("position.x","position.y","scale.x","scale.y"):
                field,axis=prop.split(".")
                previous=getattr(owner,field)
                setattr(owner,field,Vec2(value,previous.y) if axis=="x" else Vec2(previous.x,value))
            else:
                raise ValueError(f"Unknown property track {target}/{prop}")
