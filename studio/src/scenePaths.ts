import {uid, type Level, type XY} from "./data";
import type {RoomPath, StoryRoom} from "./storyData";

export type SceneSelection={crossing:string;target:string;pickup:string};

export type Placement =
  | {kind:"npc"|"inspection"|"light"|"target"|"pickup"}
  | {kind:"move-interaction"|"move-target"|"move-pickup"; id:string}
  | {kind:"crossing"; near?:XY}
  | {kind:"move-endpoint"; id:string; endpoint:RoomPath};

export function placementHint(placement:Placement) {
  if(placement.kind==="crossing") return placement.near ? "Click the far path where the player will arrive." : "Click the near path at the player’s feet.";
  if(placement.kind==="move-endpoint") return "Click the new "+placement.endpoint+" endpoint.";
  return "Click the room canvas to place the marker.";
}

export function sceneIds(doc:Level,room:StoryRoom) {
  return [...doc.objects.map(o=>o.id), ...doc.world2d.entities.flatMap(o=>o.name?[o.name]:[]),
    ...(room.interactions??[]).map(o=>o.id), ...(room.depth?.crossings??[]).map(o=>o.id),
    ...(room.shooting?.targets??[]).map(o=>o.id), ...(room.shooting?.pickups??[]).map(o=>o.id)];
}

export function playerLayer(doc:Level,player?:string) {
  return doc.world2d.entities.find(o=>o.name===(player??"player"))?.layer??0;
}

export function renamePathMember(room:StoryRoom,type:"objects"|"tiles",oldId:string,newId?:string) {
  const paths=room.depth?.[type];
  if(!paths?.[oldId])return;
  if(newId)paths[newId]=paths[oldId];
  delete paths[oldId];
}

export function placeStoryItem(room:StoryRoom, position:XY, placement:Placement, doc:Level, entities:string[], conversation?:string) {
  const id=(prefix:string)=>uid(prefix,sceneIds(doc,room));
  switch(placement.kind) {
    case "crossing": {
      if(!placement.near)return;
      const crossing={id:id("crossing"),near:placement.near,far:position};
      ((room.depth??={crossings:[]}).crossings??=[]).push(crossing);
      return crossing.id;
    }
    case "move-endpoint": {
      const crossing=room.depth?.crossings?.find(row=>row.id===placement.id);
      if(crossing)crossing[placement.endpoint]=position;
      return;
    }
    case "target": {
      const target={id:id("target"),...position,width:Math.min(24,doc.width),height:Math.min(32,doc.height),health:30};
      ((room.shooting??={}).targets??=[]).push(target);
      return target.id;
    }
    case "pickup": {
      const pickup={id:id("ammo"),...position,amount:12};
      ((room.shooting??={}).pickups??=[]).push(pickup);
      return pickup.id;
    }
    case "move-interaction": case "move-target": case "move-pickup": {
      const rows=placement.kind==="move-interaction"?room.interactions:placement.kind==="move-target"?room.shooting?.targets:room.shooting?.pickups;
      const row=rows?.find(item=>item.id===placement.id);
      if(row)Object.assign(row,position);
      return;
    }
    case "light": {
      const lights = (room.lighting ??= {}).lights ??= [];
      if (lights.length < 8) lights.push({...position,id:uid("light",lights.map(light=>light.id)),radius:96,color:[1,0.82,0.65],intensity:0.65});
      return;
    }
    default: {
      const marker={...position,id:id(placement.kind),radius:40,conversation,...(placement.kind==="npc"&&entities.length?{target:entities[0]}:{})};
      (room.interactions??=[]).push(marker);
      return marker.id;
    }
  }
}
