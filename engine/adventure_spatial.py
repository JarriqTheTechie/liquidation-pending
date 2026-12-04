"""Bridge campaign placements to the same scene branches, colliders and controllers used by rooms."""
from copy import deepcopy
from pathlib import Path

from .actor_motion2d import ActorMotion2D
from .assets import AssetDirectory
from .character2d import TopDownController2D, TopDownSettings2D
from .collision2d import Box2D
from .scene import Scene, SceneFile
from .scene_branches import expand_scene_branches
from .scene_file import _load_world2d
from .world2d import Transform2D, Vec2


def spatial_section(campaign):
    entities,transforms,colliders=[],[],[]
    placements=campaign.instances
    player=campaign.data.get("presentation",{})
    keys={*placements,"player"}
    features=("motion","physics","scene_asset")
    if not any(any(row.get(k) for k in features) for row in [player,*placements.values()]) and not player.get("hudScene") and "navigation" not in campaign.data:
        return None
    if "player" in placements:
        raise ValueError("The actor name player is reserved for the campaign player")
    def add(name,row,x,y):
        slot=len(entities);pose={"position":{"x":x,"y":y},"rotation_degrees":row.get("angle",0)}
        if size:=row.get("scene_size"):
            if not isinstance(size,list) or len(size)!=2 or any(type(n) not in (float,int) or n<=0 for n in size):
                raise ValueError("Branch source size requires a positive width and height")
            pose["scale"]={"x":row["width"]/size[0],"y":row["height"]/size[1]}
        transforms.append(pose)
        entities.append({"kind":"transform","name":name,"transform":slot})
        if source:=row.get("scene_asset"):
            entities[-1].update(kind="scene_instance",scene_asset=source,overrides=row.get("branch_overrides",{}))
        spec=ActorMotion2D(**row["motion"]) if row.get("motion") else None
        if spec and spec.input=="follow" and spec.target not in keys:
            raise ValueError(f"{name}: unknown movement target {spec.target!r}")
        physics=row.get("physics")
        if physics:
            if not isinstance(physics,dict) or "shape" not in physics:raise ValueError(f"{name}: choose a collision shape")
            collider={**physics,"entity":slot,"transform":slot}
            if spec and (physics.get("sensor") or physics.get("body") or physics.get("one_way")):
                raise ValueError(f"{name}: a movement controller requires a solid character shape")
            colliders.append(collider)
        elif row.get("solid") and not spec and not row.get("scene_asset"):
            colliders.append({"entity":slot,"transform":slot,"shape":{"kind":"box","width":row["width"],"height":row["height"]},"layer":2,"mask":1})
    add("player",player,*campaign.start)
    for name,row in placements.items():add(name,row,row["x"],row["y"])
    if source:=player.get("hudScene"):
        position=player.get("hudPosition",{})
        add("@hud",{"scene_asset":source},position.get("x",0),position.get("y",0))
    section={"entities":entities,"transforms":transforms,"colliders":colliders}
    if "navigation" in campaign.data:
        section["navigation"]=campaign.data["navigation"]
    return section


class AdventureSpatial:
    def __init__(self,campaign,section):
        self.campaign=campaign
        self.native_ticks=False
        self.scene=Scene()
        assets=AssetDirectory(campaign.root or Path.cwd())
        world=expand_scene_branches(section,assets)
        rendering=deepcopy(campaign.data.get("rendering",{}))
        hud=campaign.data.get("presentation",{}).get("hudScene")
        if hud:
            layer="@campaign-hud"
            if any(row["name"]==layer for row in rendering.get("layers",[])):raise ValueError("Canvas layer name @campaign-hud is reserved")
            rendering.setdefault("layers",[]).append({"name":layer,"space":"screen","order":1000})
            for node in world["entities"]:
                if node["name"]=="@hud" or node["name"].startswith("@hud."):
                    if node["kind"] in ("sprite","tile_layer"):node["canvas_layer"]=layer
            # HUD branches are presentation. Their authored hitboxes do not participate in world movement.
            world["colliders"]=[c for c in world["colliders"] if not world["entities"][c["entity"]]["name"].startswith("@hud")]
        if rendering:world["rendering"]=rendering
        _load_world2d(SceneFile(scene=self.scene,assets=assets),world,16)
        self.poses={}
        self.dynamic={}
        self.branches={}
        self.controllers={}
        for key,row in [("player",campaign.data.get("presentation",{})),*campaign.instances.items()]:
            entity=self.scene.entity(key);node=self.scene.get(entity)
            self.poses[key]=node if isinstance(node,Transform2D) else node.transform
            if self.scene.collision2d:
                dynamic=next((body for coll,body in self.scene.collision2d.bodies.items() if coll.entity==entity),None)
                if dynamic:self.dynamic[key]=dynamic
            if row.get("scene_asset"):
                self.branches[key]=[(child,child.visible,child.layer) for child_entity in self.scene.entities
                    if child_entity.name==key or child_entity.name.startswith(key+".")
                    if hasattr((child:=self.scene.get(child_entity)),"visible")]
            spec=row.get("motion")
            if spec:self.scene.actor_motion[entity]=ActorMotion2D(**spec)
            if entity in self.scene.actor_motion:
                collider=next((c for c in self.scene.collision2d.colliders if c.entity==entity and c.transform==self.poses[key]),
                              None) if row.get("physics") and self.scene.collision2d else None
                if collider is None:collider=self.scene.character_collider(entity,Box2D(16,16),layer=1,mask=2)
                self.controllers[key]=self.scene.character_motion(entity,TopDownController2D,collider,settings=TopDownSettings2D())
        if hud:
            for entity in self.scene.entities:
                node=self.scene.get(entity)
                if (entity.name=="@hud" or entity.name.startswith("@hud.")) and hasattr(node,"parts"):
                    for part in node.parts.values():part.canvas_layer=layer

    def sync(self,state,*,restore=False):
        positions=state.get("actorPositions",{})
        for key,pose in self.poses.items():
            row=state if key=="player" else positions.get(key) or state.get("vehicles",{}).get(key) or self.campaign.instances[key]
            target=Vec2(row["x"],row["y"])
            if key in self.dynamic and not restore:continue
            if pose.position!=target:
                body=self.controllers.get(key)
                if body:body.teleport(target)
                else:pose.position=target
            if key in self.dynamic and "velocity" in row:
                self.dynamic[key].velocity=Vec2(**row["velocity"])

    def capture(self,state):
        for key,body in self.dynamic.items():
            pose=self.poses[key].position
            row=state if key=="player" else state.setdefault("actorPositions",{}).setdefault(key,{})
            row.update(x=pose.x,y=pose.y,velocity={"x":body.velocity.x,"y":body.velocity.y})

    def step(self,state,dt,x,y,sprint,dodge):
        self.sync(state)
        if not self.native_ticks and self.scene.collision2d:self.scene.collision2d.step_dynamics(dt)
        self.capture(state)
        for key,body in self.controllers.items():
            if key=="player" and (state["vehicle"] or state["interior"]):continue
            old=body.position
            controlled=body.spec.input=="player"
            allowed=key!="player" or (state["stamina"]>=18 and not state["dodgeCooldown"])
            body.step(dt,Vec2(x,y) if controlled else Vec2(),sprint=controlled and sprint and (key!="player" or state["stamina"]>=1),
                      dodge_pressed=controlled and dodge and allowed,jump_pressed=controlled and dodge,jump_held=controlled and dodge)
            pos=body.position
            if not self.campaign.district_at(pos.x,pos.y) or self.campaign.water_at(pos.x,pos.y):
                body.teleport(old);pos=old
            if key=="player":
                state.update(x=pos.x,y=pos.y,speed=((pos.x-old.x)**2+(pos.y-old.y)**2)**.5/dt)
            else:state.setdefault("actorPositions",{})[key]={"x":pos.x,"y":pos.y}

    def show(self,key,x,y,visible,layer):
        if key not in self.branches:return False
        self.poses[key].position=Vec2(x,y)
        for child,shown,order in self.branches[key]:
            child.visible=shown and visible;child.layer=layer+order
        return True
