import {clone, uid, type Level, type RoomCollider, type XY} from "./data";
import {appendMechanicCopy, mechanicClonePosition, roomIds} from "./mechanics";
import {sceneSlot} from "./roomPhysics";
import {sceneIds} from "./scenePaths";
import type {StoryRoom} from "./storyData";
import {isMechanicItem, mechanicTarget, type ViewportSelection} from "./viewportItems";

export type RoomCopy = {source:Level; items:ViewportSelection[]; depth?:StoryRoom["depth"]};

export function canCopyRoomItem(level:Level, item:ViewportSelection | null) {
  if (item?.kind==="entity") {
    const node=level.world2d.entities[item.index];
    return !!node && !!level.world2d.transforms[node.transform];
  }
  if (isMechanicItem(item)) return !!mechanicClonePosition(level,item);
  return item?.kind==="object" && level.objects.some(row=>row.id===item.id && !["spawn","goal"].includes(row.kind));
}

// Copy each transform once so selected relatives and owned collider shapes keep their hierarchy.
function pasteArtwork(source:Level, target:Level, assets:Map<number,XY>, ids:Set<string>) {
  const origin=source.world2d, world=target.world2d;
  const newPoses=new Map<number,number>(), pasted=new Map<number,number>(), offsets=new Map<number,XY>();
  const owned=new Map<number,RoomCollider[]>();
  for (const [index,delta] of assets) {
    const root=origin.entities[index].transform;
    offsets.set(root,delta);
    const colliders=origin.colliders?.filter(row=>row.entity===sceneSlot(source,index))??[];
    owned.set(index,colliders);
    for (const row of colliders) offsets.set(row.transform,delta);
  }
  function ancestorToMove(index:number):boolean {
    const seen=new Set([index]);
    let parent=origin.transforms[index]?.parent;
    while (parent!==undefined) {
      if (seen.has(parent) || !origin.transforms[parent]) throw Error("The artwork has an invalid transform hierarchy.");
      seen.add(parent);
      if (offsets.has(parent)) return true;
      parent=origin.transforms[parent].parent;
    }
    return false;
  }
  const originalEntities=new Map(world.entities.filter(row=>row.name).map(row=>[row.name,row]));
  const copying=new Set<number>();
  function copyPose(index:number):number {
    const known=newPoses.get(index);
    if (known!==undefined) return known;
    const original=origin.transforms[index];
    if (!original || copying.has(index)) throw Error("The artwork has an invalid transform hierarchy.");
    const movesWithParent=ancestorToMove(index);
    const delta=offsets.get(index);
    if (!delta && !movesWithParent && source.id===target.id) {
      const owner=origin.entities.find(row=>row.transform===index && row.name);
      const parent=owner && originalEntities.get(owner.name);
      if (parent) return parent.transform;
    }
    copying.add(index);
    const pose=clone(original);
    if (original.parent!==undefined) pose.parent=copyPose(original.parent);
    if (delta && !movesWithParent) pose.position={x:(pose.position?.x??0)+delta.x,y:(pose.position?.y??0)+delta.y};
    const placed=world.transforms.push(pose)-1;
    copying.delete(index);
    newPoses.set(index,placed);
    return placed;
  }
  for (const index of assets.keys()) {
    const node=clone(origin.entities[index]);
    node.name=uid(node.name??node.kind,[...ids]);
    ids.add(node.name);
    delete node.scene_index;
    node.transform=copyPose(node.transform);
    const placed=world.entities.push(node)-1;
    pasted.set(index,placed);
    for (const row of owned.get(index)??[]) {
      (world.colliders??=[]).push({...clone(row),entity:sceneSlot(target,placed),transform:copyPose(row.transform)});
    }
  }
  return pasted;
}

// The caller supplies editable drafts. An invalid group is discarded as a single undoable operation.
export function pasteRoomItems({source,items,depth}:RoomCopy, target:Level, room:StoryRoom, number:number) {
  const ids=new Set([...roomIds(target),...sceneIds(target,room)]);
  const result:ViewportSelection[]=[], assets=new Map<number,XY>(), linkedEnemies=new Map<number,string[]>();
  const renamed=new Map<string,string>();
  const distance=number*12;
  for (const item of items) {
    if (item.kind==="entity") {
      if (!assets.has(item.index)) assets.set(item.index,{x:distance,y:distance});
      result.push(item);
      continue;
    }
    if (item.kind!=="object" && !isMechanicItem(item)) continue;
    const id=uid(item.id,[...ids]);
    ids.add(id);
    renamed.set(item.id,id);
    if (item.kind==="object") {
      const object=clone(source.objects.find(row=>row.id===item.id)!);
      if ((object.width??0)>target.width || (object.height??0)>target.height) throw Error("The object is larger than this room.");
      object.id=id;
      object.x=Math.max(0,Math.min(target.width-(object.width??0),object.x+distance));
      object.y=Math.max(0,Math.min(target.height-(object.height??0),object.y+distance));
      target.objects.push(object);
      const member=depth?.objects?.[item.id];
      if (member && room.depth) (room.depth.objects??={})[id]=member;
    } else {
      const original=mechanicTarget(source,item)!;
      const position=mechanicClonePosition(target,item,source,distance);
      if (!position) throw Error("There is no available placement for this mechanic in this room.");
      appendMechanicCopy(target,item,original,position,id);
      if (item.kind==="enemy" && "entity" in original && original.entity) {
        const index=source.world2d.entities.findIndex(node=>node.name===original.entity);
        if (index>=0) {
          assets.set(index,{x:position.x-original.x,y:position.y-original.y});
          linkedEnemies.set(index,[...linkedEnemies.get(index)??[],id]);
        }
      }
    }
    for (const [key,file] of Object.entries(source.mechanics?.graphics??{})) {
      if (key===item.id || key.startsWith(item.id+"/")) ((target.mechanics??={}).graphics??={})[id+key.slice(item.id.length)]=file;
    }
    result.push({...item,id});
  }
  const pasted=pasteArtwork(source,target,assets,ids);
  for (const [from,to] of pasted) {
    const original=source.world2d.entities[from], node=target.world2d.entities[to];
    if (original.name && node.name) renamed.set(original.name,node.name);
    const member=original.name && depth?.tiles?.[original.name];
    if (member && room.depth && node.name) (room.depth.tiles??={})[node.name]=member;
  }
  for (const [index,enemies] of linkedEnemies) {
    const entity=target.world2d.entities[pasted.get(index)!];
    for (const id of enemies) target.mechanics!.enemies!.find(enemy=>enemy.id===id)!.entity=entity.name;
  }
  function reference(id:string, exists:(value:string)=>boolean) {
    const mapped=renamed.get(id)??id;
    if (source.id!==target.id && !exists(mapped)) throw Error("Include "+id+" in the selection or place it in the destination room first.");
    return mapped;
  }
  for (const to of pasted.values()) {
    const motion=target.world2d.entities[to].motion;
    if (motion?.input==="follow" && motion.target)
      motion.target=reference(motion.target,id=>target.world2d.entities.some(node=>node.name===id));
  }
  for (const item of result) {
    const mechanics=target.mechanics;
    if (item.kind==="socket") {
      const socket=mechanics?.sockets?.find(row=>row.id===item.id);
      if (socket?.accepts) socket.accepts=reference(socket.accepts,id=>!!mechanics?.objects?.some(row=>row.id===id));
    } else if (item.kind==="stage") {
      const stage=mechanics!.stages!.find(row=>row.id===item.id)!;
      if (stage.kind==="npc-schedule") stage.target=reference(String(stage.target??"guard"),id=>!!mechanics?.enemies?.some(row=>row.id===id));
      if (stage.kind==="restock") stage.target=reference(String(stage.target??"shop"),id=>
        !!mechanics?.stages?.some(row=>row.id===id&&row.kind==="shop")||!!mechanics?.features?.some(row=>row.id===id&&["loot","resource"].includes(row.kind)));
      if (typeof stage.powerInput==="string") stage.powerInput=stage.powerInput.split(",").map(part=>{
        const input=part.trim();
        return !input || input==="manual" ? input : reference(input,id=>!!mechanics?.stages?.some(row=>row.id===id)||target.objects.some(row=>row.id===id&&row.kind==="switch"));
      }).join(",");
    } else if (item.kind==="feature" && mechanics?.features?.find(row=>row.id===item.id)?.kind==="race-split" &&
        !mechanics.features.some(row=>row.kind==="race-start")) throw Error("Place a race start in the destination room first.");
  }
  return result.map(item=>item.kind==="entity" ? {...item,index:pasted.get(item.index)!} : item);
}
