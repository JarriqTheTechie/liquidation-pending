import type { Level, XY } from "./data";
import type { PlacedStage } from "./placedMechanics";
import { objectFrame, type ViewportSelection } from "./viewportItems";

const stops = new Set(["waypoint-route","vehicle","elevator"]);
const endpoints = new Set(["camera-rail","zipline","puzzle-pulley"]);
const receivers = new Set(["puzzle-hinge","puzzle-rope","puzzle-bridge","puzzle-swing","puzzle-pulley",
  "puzzle-device","puzzle-emitter"]);
const sources = new Set([...receivers,"puzzle-switch","puzzle-receiver"]);
const blue = "#8fd0ff", violet = "#cfb4ff", amber = "#ffda9b", green = "#9ce7a7";

type Stop = {offset:XY; fields:string[]; targets:number[]};
export type StageHandle = {stage:string; point:XY; index?:number; color:string; label:string};
type Line = {from:XY; to:XY; color:string; selected:boolean; dashed?:boolean; arrow?:boolean;
  owner:string; target?:ViewportSelection};
type StageGraph = {lines:Line[]; handles:StageHandle[]; hint?:{point:XY; label:string; color:string}};

const center=(row:{x:number;y:number;width:number;height:number}):XY=>({x:row.x+row.width/2,y:row.y+row.height/2});
const clamp=(value:number,low:number,high:number)=>Math.min(high,Math.max(low,value));
const number=(value:number|string|undefined, fallback:number)=>typeof value==="number"&&Number.isFinite(value)?value:fallback;
const stage=(doc:Level,id:string)=>doc.mechanics?.stages?.find(row=>row.id===id);
const stagePick=(id:string):ViewportSelection=>({kind:"stage",id});
const powerInputs=(row:PlacedStage)=>new Set(String(row.powerInput??"manual").split(",").map(value=>value.trim())
  .filter(id=>id&&id!=="manual"));

function fit(doc:Level, point:XY, half:XY = {x:0,y:0}):XY {
  return {x:clamp(point.x,half.x,doc.width-half.x),y:clamp(point.y,half.y,doc.height-half.y)};
}

function offsetAt(doc:Level, row:PlacedStage, point:XY, keepInside:boolean) {
  const origin=center(row);
  const half=keepInside?{x:row.width/2,y:row.height/2}:{x:0,y:0};
  return {
    x:clamp(Math.round(point.x-origin.x),half.x-origin.x,doc.width-half.x-origin.x),
    y:clamp(Math.round(point.y-origin.y),half.y-origin.y,doc.height-half.y-origin.y),
  };
}

function waypoints(row:PlacedStage):Stop[] {
  const text=row.waypoints ?? (row.kind==="elevator"?"0,0,.4;0,-88,.7":"0,0,.4;96,0,.5");
  if(typeof text!=="string") return [];
  const output:Stop[]=[];
  for(const entry of text.split(";").filter(value=>value.trim())) {
    const fields=entry.split(",").map(value=>value.trim());
    const [x,y,wait,next]=fields;
    const targets=next?next.split("/").map(value=>Number(value)-1):[];
    if(fields.length<2||fields.length>4||!x||!y||!Number.isFinite(Number(x))||!Number.isFinite(Number(y))||
      wait&&(!Number.isFinite(Number(wait))||Number(wait)<0)||targets.length>2||targets.some(value=>!Number.isInteger(value))) return [];
    output.push({fields,offset:{x:Number(x),y:Number(y)},targets});
  }
  return output.length>=2&&output.every((point,index)=>point.targets.every(target=>target>=0&&target<output.length&&target!==index))
    ?output:[];
}

function stopPosition(doc:Level,row:PlacedStage,offset:XY) {
  const start=center(row);
  return fit(doc,{x:start.x+offset.x,y:start.y+offset.y},{x:row.width/2,y:row.height/2});
}

function endPosition(doc:Level,row:PlacedStage) {
  const start=center(row), pulley=row.kind==="puzzle-pulley";
  const end={x:start.x+number(pulley?row.travelX:row.endX,pulley?0:128),
    y:start.y+number(pulley?row.travelY:row.endY,pulley?-64:row.kind==="zipline"?48:0)};
  return fit(doc,end,pulley?{x:row.width/2,y:row.height/2}:undefined);
}

function powerSource(doc:Level,id:string):{point:XY; item:ViewportSelection}|undefined {
  const other=stage(doc,id);
  if(other&&sources.has(other.kind)) return {point:center(other),item:stagePick(id)};
  const object=doc.objects.find(row=>row.id===id&&row.kind==="switch");
  if(object) return {point:center(objectFrame(object)),item:{kind:"object",id}};
}

export function stageGraph(doc:Level, selection:ViewportSelection|null|undefined):StageGraph {
  const graph:StageGraph={lines:[],handles:[]};
  const picked=selection?.kind==="stage"?selection.id:"";
  for(const row of doc.mechanics?.stages??[]) {
    const selected=picked===row.id, start=center(row), owner=row.id;
    if(stops.has(row.kind)){
      const defined=waypoints(row), points=defined.map(point=>stopPosition(doc,row,point.offset));
      for(const [index,pt] of defined.entries()){
        const targets=pt.targets.length?pt.targets:index+1<defined.length?[index+1]:row.mode==="loop"?[0]:[];
        for(const [alternative,target] of targets.entries()) graph.lines.push({from:points[index],to:points[target],
          color:blue,owner,selected,arrow:true,dashed:alternative>0});
        if(selected) graph.handles.push({stage:row.id,index,point:points[index],color:blue,label:String(index+1)});
      }
      if(selected&&defined.length) graph.hint={point:start,label:"Drag stops · Shift-click to add",color:blue};
    }
    if(endpoints.has(row.kind)){
      const color=row.kind==="camera-rail"?violet:row.kind==="zipline"?amber:green;
      const end=endPosition(doc,row);
      graph.lines.push({from:start,to:end,color,owner,selected,arrow:true,dashed:row.kind==="camera-rail"});
      if(selected) {
        graph.handles.push({stage:row.id,point:end,color,label:"End"});
        graph.hint={point:start,label:"Drag the endpoint",color};
      }
    }
    if(!receivers.has(row.kind)) continue;
    const missing:string[]=[];
    for(const input of powerInputs(row)){
      const from=powerSource(doc,input);
      if(!from) {missing.push(input);continue;}
      const sourceSelected=selection?.kind===from.item.kind&&"id" in selection&&selection.id===input;
      graph.lines.push({from:from.point,to:start,color:green,owner,selected:selected||sourceSelected,dashed:true,arrow:true,
        target:selected?from.item:stagePick(owner)});
    }
    if(selected) graph.hint={point:start,color:green,label:missing.length?"Missing power: "+missing.join(", "):
      endpoints.has(row.kind)?"Drag endpoint · Shift-click source":"Shift-click a power source"};
  }
  const source=selection&&"id" in selection?powerSource(doc,selection.id):undefined;
  if(source&&!graph.hint) graph.hint={point:source.point,color:green,label:"Shift-click a powered piece"};
  return graph;
}

export function pickStageHandle(graph:StageGraph, point:XY, zoom:number) {
  return [...graph.handles].reverse().find(handle=>Math.hypot(handle.point.x-point.x,handle.point.y-point.y)*zoom<=10);
}

export function pickStageLink(graph:StageGraph, point:XY, zoom:number) {
  for(const line of [...graph.lines].reverse()){
    const dx=line.to.x-line.from.x, dy=line.to.y-line.from.y, length=dx*dx+dy*dy;
    if(length<.001) continue;
    const t=clamp(((point.x-line.from.x)*dx+(point.y-line.from.y)*dy)/length,0,1);
    if(Math.hypot(line.from.x+dx*t-point.x,line.from.y+dy*t-point.y)*zoom<=6)
      return line.target??stagePick(line.owner);
  }
  return null;
}

export function moveStageHandle(doc:Level, handle:StageHandle, point:XY) {
  const row=stage(doc,handle.stage);
  if(!row) return false;
  if(handle.index===undefined){
    const pulley=row.kind==="puzzle-pulley";
    const {x,y}=offsetAt(doc,row,point,pulley);
    if(!pulley&&!x&&!y) return false;
    const keyX=pulley?"travelX":"endX",keyY=pulley?"travelY":"endY";
    if(row[keyX]===x&&row[keyY]===y) return false;
    row[keyX]=x;
    row[keyY]=y;
    return true;
  }
  const points=waypoints(row),stop=points[handle.index];
  if(!stop) return false;
  const {x,y}=offsetAt(doc,row,point,true);
  if(stop.offset.x===x&&stop.offset.y===y) return false;
  stop.fields[0]=String(x);
  stop.fields[1]=String(y);
  row.waypoints=points.map(point=>point.fields.join(",")).join(";");
  return true;
}

export function addStageStop(doc:Level, selection:ViewportSelection|null|undefined, point:XY) {
  const row=selection?.kind==="stage"?stage(doc,selection.id):undefined;
  if(!row||!stops.has(row.kind)) return false;
  const defined=waypoints(row), tail=defined.at(-1);
  if(!tail) return false;
  const {x,y}=offsetAt(doc,row,point,true);
  if(defined.some(stop=>stop.offset.x===x&&stop.offset.y===y)) return false;
  const fields=[String(x),String(y),"0"];
  if(tail.targets.length){
    // Preserve the original destination by inserting the new stop before it.
    fields.push(String(tail.targets[0]+1));
    tail.fields[3]=[defined.length+1,...tail.targets.slice(1).map(target=>target+1)].join("/");
  }
  row.waypoints=[...defined.map(stop=>stop.fields.join(",")),fields.join(",")].join(";");
  return true;
}

export function toggleStageLink(doc:Level, selection:ViewportSelection|null|undefined, clicked:ViewportSelection|null) {
  if(!selection||!clicked||!("id" in selection)||!("id" in clicked)||selection.id===clicked.id) return false;
  for(const [consumer,source] of [[selection,clicked],[clicked,selection]]){
    if(consumer.kind!=="stage"||(source.kind!=="stage"&&source.kind!=="object")) continue;
    const row=stage(doc,consumer.id);
    if(!row||!receivers.has(row.kind)||!powerSource(doc,source.id)) continue;
    const inputs=powerInputs(row);
    if(inputs.has(source.id)) inputs.delete(source.id);
    else inputs.add(source.id);
    row.powerInput=[...inputs].join(", ")||"manual";
    return true;
  }
  return false;
}

export function stageTravel(doc:Level,id:string):XY {
  const row=stage(doc,id);
  return row?.kind==="puzzle-pulley"
    ? {x:number(row.travelX,0),y:number(row.travelY,-64)}
    : {x:0,y:0};
}

export function drawStageLinks(ctx:CanvasRenderingContext2D,graph:StageGraph,zoom:number) {
  ctx.save();
  for(const line of graph.lines){
    const dx=line.to.x-line.from.x,dy=line.to.y-line.from.y,len=Math.hypot(dx,dy);
    if(len<.001) continue;
    ctx.globalAlpha=line.selected ? .95 : .42;
    ctx.strokeStyle=line.color;
    ctx.lineWidth=(line.selected?2:1.4)/zoom;
    ctx.setLineDash(line.dashed?[5/zoom,4/zoom]:[]);
    ctx.beginPath();
    ctx.moveTo(line.from.x,line.from.y);
    ctx.lineTo(line.to.x,line.to.y);
    ctx.stroke();
    const arrow=5/zoom,x=dx/len*arrow,y=dy/len*arrow;
    const tx=line.from.x+dx*.66,ty=line.from.y+dy*.66;
    if(line.arrow&&len*zoom>20){
      ctx.setLineDash([]);
      ctx.beginPath();
      ctx.moveTo(tx-x-y*.6,ty-y+x*.6);
      ctx.lineTo(tx,ty);
      ctx.lineTo(tx-x+y*.6,ty-y-x*.6);
      ctx.stroke();
    }
  }
  ctx.restore();
}

export function drawStageHandles(ctx:CanvasRenderingContext2D,graph:StageGraph,zoom:number) {
  ctx.save();
  ctx.lineWidth=1.7/zoom;
  const face="system-ui, sans-serif";
  for(const handle of graph.handles){
    const {x,y}=handle.point;
    ctx.beginPath();
    ctx.arc(x,y,7/zoom,0,Math.PI*2);
    ctx.fillStyle="#172128";
    ctx.strokeStyle=handle.color;
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle=handle.color;
    ctx.font="600 "+9/zoom+"px "+face;
    ctx.textAlign=handle.index===undefined?"left":"center";
    ctx.textBaseline="middle";
    ctx.fillText(handle.label,x+(handle.index===undefined?11/zoom:0),y);
  }
  if(graph.hint){
    const {point,label,color}=graph.hint;
    ctx.font="500 "+10/zoom+"px "+face;
    ctx.textBaseline="middle";
    ctx.textAlign="left";
    const labelX=point.x+9/zoom,labelY=point.y+21/zoom;
    ctx.fillStyle="#172128";
    ctx.fillRect(labelX-4/zoom,labelY-8/zoom,ctx.measureText(label).width+8/zoom,16/zoom);
    ctx.fillStyle=color;
    ctx.fillText(label,labelX,labelY);
  }
  ctx.restore();
}
