import {transform, type Level, type XY} from "./data";
import {editableEntityPose} from "./roomPhysics";
import {isMechanicItem, mechanicTarget, type ViewportSelection} from "./viewportItems";
import {stageTravel} from "./stageViewport";
import {transformSelectionPoint, type GroupTransform} from "./ViewportSelectionTools";

function ancestors(level:Level,index:number):number[] {
  const result:number[]=[];
  let parent=level.world2d.transforms[index]?.parent;
  while(parent!==undefined && !result.includes(parent)) {
    result.push(parent);parent=level.world2d.transforms[parent]?.parent;
  }
  return result;
}

export function sceneArtworkRows(level:Level) {
  const world=level.world2d;
  const rows=world.entities.map((node,index)=>({node,index})).filter(({node})=>
    ["sprite","rig","tile_layer","transform","scene_instance"].includes(node.kind));
  const owners=new Map<number,number>();
  for(const {node,index} of rows) if(!owners.has(node.transform)) owners.set(node.transform,index);
  const children=new Map<number,typeof rows>();
  for(const row of rows) {
    const parent=ancestors(level,row.node.transform).map(t=>owners.get(t)).find(i=>i!==undefined)??-1;
    if(!children.has(parent)) children.set(parent,[]);
    children.get(parent)!.push(row);
  }
  const ordered:{index:number;depth:number}[]=[];
  function visit(parent:number,depth:number) {
    for(const child of children.get(parent)??[]) {ordered.push({index:child.index,depth});visit(child.index,depth+1);}
  }
  visit(-1,0);return ordered;
}

function writeLocal(level:Level,index:number,parent:number|undefined,m:DOMMatrix) {
  const sx=Math.hypot(m.a,m.b),sy=(m.a*m.d-m.b*m.c)/sx;
  if(!Number.isFinite(sy)||sx<1e-8||Math.abs(sy)<1e-8||Math.abs(m.a*m.c+m.b*m.d)>1e-6*sx*Math.hypot(m.c,m.d))
    throw Error("This transform would shear the artwork. Use a parent with uniform scale.");
  const pose=editableEntityPose(level,index);
  pose.position={x:m.e,y:m.f};pose.scale={x:sx,y:sy};pose.rotation_degrees=Math.atan2(m.b,m.a)*180/Math.PI;
  if(parent===undefined) delete pose.parent;else pose.parent=parent;
}

export function reparentArtwork(level:Level,index:number,parentIndex:number|null) {
  const world=level.world2d,node=world.entities[index],target=parentIndex===null?undefined:world.entities[parentIndex];
  if(!node || (parentIndex!==null&&!target)) throw Error("The selected artwork has changed.");
  if(target && (node.transform===target.transform||ancestors(level,target.transform).includes(node.transform)))
    throw Error("Choose a parent outside this branch.");
  if(world.transforms[node.transform].parent===target?.transform) return;
  const absolute=transform(level,node.transform);
  const local=target?transform(level,target.transform).inverse().multiply(absolute):absolute;
  writeLocal(level,index,target?.transform,local);
}

export function transformRoomSelection(level:Level,items:ViewportSelection[],change:GroupTransform) {
  const world=level.world2d, selectedTransforms=new Set(items.flatMap(i=>i.kind==="entity"?[world.entities[i.index].transform]:[]));
  const operations=items.flatMap(item=>{
    if(item.kind!=="entity") return [];
    const node=world.entities[item.index],parent=world.transforms[node.transform].parent;
    if(ancestors(level,node.transform).some(p=>selectedTransforms.has(p)))return [];
    const absolute=transform(level,node.transform),g=new DOMMatrix();
    if(change.mode==="move")g.translateSelf(change.delta.x,change.delta.y);
    else g.translateSelf(change.center.x,change.center.y).rotateSelf(change.degrees).scaleSelf(change.scale).translateSelf(-change.center.x,-change.center.y);
    const updated=g.multiply(absolute);
    if(node.kind==="tile_layer" && change.mode!=="move")throw Error("Tile layers support translation only.");
    return [{index:item.index,parent,local:parent===undefined?updated:transform(level,parent).inverse().multiply(updated)}];
  });
  for(const operation of operations)writeLocal(level,operation.index,operation.parent,operation.local);
  for(const item of items) {
    const record=item.kind==="object"?level.objects.find(o=>o.id===item.id):isMechanicItem(item)?mechanicTarget(level,item):undefined;
    if(!record) continue;
    const original:XY={x:record.x,y:record.y};
    const next=transformSelectionPoint(original,change);
    const size=record as XY & {width?:number;height?:number};
    if(change.mode==="scale") {
      if(size.width!==undefined)size.width=Math.max(1,Math.round(size.width*change.scale));
      if(size.height!==undefined)size.height=Math.max(1,Math.round(size.height*change.scale));
    }
    record.x=Math.round(next.x);record.y=Math.round(next.y);
    if(isMechanicItem(item)) {
      const travel=item.kind==="stage"?stageTravel(level,item.id):{x:0,y:0};
      if(record.x<Math.max(0,-travel.x) || record.y<Math.max(0,-travel.y) ||
        record.x+(size.width??0)+Math.max(0,travel.x)>level.width || record.y+(size.height??0)+Math.max(0,travel.y)>level.height)
        throw Error("Keep the selected mechanics inside the room.");
    }
  }
}
