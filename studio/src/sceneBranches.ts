import type {Level,Node2D,Pose,RoomCollider} from "./data";
import {sceneSlot} from "./roomPhysics";

type World=Level["world2d"];
export interface SceneAsset {
  version:1;
  catalogSource?:{owner:string;file:string};
  source:{room:string;entity:string};
  placement?:Pick<Pose,"rotation_degrees"|"scale">;
  world2d:World;
}

export function extractSceneBranch(level:Level,index:number):SceneAsset {
  const world=level.world2d,root=world.entities[index];
  if(!root?.name) throw Error("Name the selected scene object before saving its branch.");
  const descends=(pose:number)=>{
    const seen=new Set<number>();
    while(!seen.has(pose) && world.transforms[pose]){
      if(pose===root.transform) return true;
      seen.add(pose);
      const parent=world.transforms[pose].parent;
      if(parent===undefined) break;
      pose=parent;
    }
    return false;
  };
  const members=[index,...world.entities.flatMap((node,i)=>i!==index && node.transform!==root.transform && descends(node.transform)?[i]:[])];
  const transforms:World["transforms"]=[{}],refs=new Map([[root.transform,0]]);
  function poseRef(id:number):number{
    const known=refs.get(id);
    if(known!==undefined)return known;
    const original=world.transforms[id];
    if(original?.parent===undefined || !descends(id))throw Error("An attached shape uses a transform outside the selected branch.");
    const parent=poseRef(original.parent);
    const local=transforms.push({...structuredClone(original),parent})-1;
    refs.set(id,local);
    return local;
  }
  const entities=members.map(i=>{
    const row=structuredClone(world.entities[i]);
    delete row.scene_index;
    row.transform=poseRef(row.transform);
    return row;
  });
  const slots=new Map(members.map((key,local)=>[sceneSlot(level,key),local]));
  const colliders:RoomCollider[]=[];
  for(const collider of world.colliders??[]){
    const entity=slots.get(collider.entity);
    if(entity!==undefined)colliders.push({...structuredClone(collider),entity,transform:poseRef(collider.transform)});
  }
  const {rotation_degrees,scale}=world.transforms[root.transform];
  return {version:1,source:{room:level.id,entity:root.name},placement:{rotation_degrees,scale},
    world2d:{transforms,entities,...(colliders.length?{colliders}:{})}};
}

// Expand only for drawing and picking. Inspector edits and saved rooms retain one placement per instance.
export function previewSceneBranches(level:Level,library:Record<string,SceneAsset>|undefined) {
  const owners=level.world2d.entities.map((_,i)=>i);
  if(!library || !level.world2d.entities.some(n=>n.kind==="scene_instance"))return {level,owners};
  const world={...level.world2d,entities:[...level.world2d.entities],transforms:[...level.world2d.transforms]};
  function expand(row:Node2D,index:number,owner:number,parents:Set<string>) {
    const file=row.scene_asset;
    if(row.kind!=="scene_instance"||!file||parents.has(file))return;
    const local=library![file]?.world2d;
    if(!local?.entities.length || !local.transforms.length)return;
    const start=world.transforms.length, pose=(ref:number)=>ref===0?row.transform:start+ref-1;
    for(const transform of local.transforms.slice(1))world.transforms.push({...transform,parent:pose(transform.parent??0)});
    const branch=new Set([...parents,file]);
    const first=world.entities.length;
    const children=local.entities.map((child,i)=>{
      const record={...child,transform:pose(child.transform),name:i?(row.name+"."+(child.name??i)):row.name,
        visible:row.visible===false?false:child.visible};
      const target=i?world.entities.push(record)-1:index;
      world.entities[target]=record;owners[target]=owner;
      return {record,target};
    });
    for(const {record,target} of children)expand(record,target,owner,branch);
    if(row.overrides || row.visible===false){
      for(const i of [index,...Array.from({length:world.entities.length-first},(_,n)=>first+n)]){
        const node=world.entities[i],key=i===index?"$root":node.name?.slice((row.name?.length??0)+1);
        if(key && row.overrides?.[key])Object.assign(node,row.overrides[key]);
        if(row.visible===false)node.visible=false;
      }
    }
  }
  level.world2d.entities.forEach((row,i)=>expand(row,i,i,new Set()));
  return {level:{...level,world2d:world},owners};
}
