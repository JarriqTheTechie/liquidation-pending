import type {Level, RoomCollider} from "./data";

// Scene files identify collider owners in the combined 2D/3D entity order.
export function sceneSlot(level:Level,index:number) {
  const modelCount=(level as Level & {models?:unknown[]}).models?.length??0;
  return level.world2d.entities[index].scene_index??modelCount+index;
}

export function colliderOwner(level:Level, collider:RoomCollider) {
  return level.world2d.entities.findIndex((_,i)=>sceneSlot(level,i)===collider.entity);
}

export function colliderLabel(level:Level,index:number) {
  const collider=level.world2d.colliders![index];
  if (collider.displayName) return collider.displayName;
  const owner=level.world2d.entities[colliderOwner(level,collider)];
  const kind=collider.role==="character"?"Character body":collider.sensor?"Trigger":"Collider";
  return (owner?.displayName??owner?.name??owner?.kind??"Entity")+" · "+kind+" "+(index+1);
}

// Copy only the transform branch connecting an owned shape to its owner's new pose.
function copyBranch(level:Level, source:number, copies:Map<number,number>):number {
  const known=copies.get(source);
  if(known!==undefined) return known;
  const pose=level.world2d.transforms[source];
  if(!pose || pose.parent===undefined) return source;
  const parent=copyBranch(level,pose.parent,copies);
  if(parent===pose.parent) return source;
  const copy=level.world2d.transforms.push({...structuredClone(pose),parent})-1;
  copies.set(source,copy);
  return copy;
}

export function editableEntityPose(level:Level,index:number) {
  const world=level.world2d, node=world.entities[index], root=node.transform;
  if(world.entities.some((other,i)=>i!==index && other.transform===root)) {
    node.transform=world.transforms.push(structuredClone(world.transforms[root]))-1;
    const copies=new Map([[root,node.transform]]);
    for(const collider of world.colliders??[]) if(collider.entity===sceneSlot(level,index))
      collider.transform=copyBranch(level,collider.transform,copies);
  }
  return world.transforms[node.transform];
}

export function duplicateColliders(level:Level,sourceIndex:number,newIndex:number) {
  const world=level.world2d;
  if(!world.colliders) return;
  const root=world.entities[sourceIndex].transform, newRoot=world.entities[newIndex].transform;
  const copies=new Map([[root,newRoot]]);
  const owned=world.colliders.filter(collider=>collider.entity===sceneSlot(level,sourceIndex));
  for(const collider of owned) {
    const transform=copyBranch(level,collider.transform,copies);
    world.colliders.push({...structuredClone(collider),entity:sceneSlot(level,newIndex),transform});
  }
}

export function editableColliderPose(level:Level,index:number) {
  const world=level.world2d, collider=world.colliders![index], source=collider.transform;
  const owner=world.entities[colliderOwner(level,collider)];
  if(owner?.transform===source) collider.transform=world.transforms.push({parent:source})-1;
  else if(world.entities.some(node=>node.transform===source) || world.transforms.some(pose=>pose.parent===source) ||
      world.colliders!.some((other,i)=>i!==index && other.transform===source))
    collider.transform=world.transforms.push(structuredClone(world.transforms[source]))-1;
  return world.transforms[collider.transform];
}
