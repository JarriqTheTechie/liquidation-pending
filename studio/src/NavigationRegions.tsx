import {useState} from "react";
import type {XY} from "./data";
import {TaskDisclosure} from "./TaskDisclosure";
import {useMapDrawing} from "./MapDrawing";

type Region={id:string;points:XY[]};
type Link={kind:"walk"|"jump"|"drop"|"ladder";start:XY;end:XY;bidirectional:boolean};
export type NavigationData={regions:Region[];links:Link[]};
export function drawNavigation(ctx:CanvasRenderingContext2D,data:NavigationData,zoom:number){
  ctx.save();ctx.lineWidth=1.4/zoom;ctx.strokeStyle="#6bdaba";ctx.fillStyle="rgba(66,187,147,.14)";
  for(const region of data.regions){
    ctx.beginPath();region.points.forEach((pt,i)=>i?ctx.lineTo(pt.x,pt.y):ctx.moveTo(pt.x,pt.y));
    ctx.closePath();ctx.fill();ctx.stroke();
  }
  ctx.setLineDash([5/zoom,3/zoom]);
  for(const link of data.links){
    ctx.beginPath();ctx.moveTo(link.start.x,link.start.y);ctx.lineTo(link.end.x,link.end.y);ctx.stroke();
  }
  ctx.restore();
}
const empty:NavigationData={regions:[],links:[]};
export function NavigationRegions({data=empty,bounds,update}:{
  data?:NavigationData;bounds:XY&{width:number;height:number};update:(fn:(draft:NavigationData)=>void)=>void;
}){
  const [regionIndex,setRegion]=useState(0),[linkIndex,setLink]=useState(0);
  const region=data.regions[regionIndex],link=data.links[linkIndex];
  const draw=useMapDrawing(region);
  function add(points:XY[]){
    const index=data.regions.length;
    let number=index+1;while(data.regions.some(r=>r.id==="region-"+number))number++;
    update(d=>d.regions.push({id:"region-"+number,points}));setRegion(index);
  }
  const xy=(name:string,point:XY,set:(v:XY)=>void)=><div className="two-col" key={name}>{(["x","y"] as const).map(axis=>
    <label className="field" key={axis}>{name+" "+axis.toUpperCase()}<input type="number" value={point[axis]}
      onChange={e=>{if(Number.isFinite(e.target.valueAsNumber))set({...point,[axis]:e.target.valueAsNumber});}}/></label>)}</div>;
  return <TaskDisclosure scope="scene.navigation" name="Walkable regions and links">
    <button onClick={()=>draw({kind:"region",points:[],apply:add})}>Draw walkable region</button>
    <button onClick={()=>{const index=data.regions.length;
      const x=bounds.x+Math.min(index*32,bounds.width/2),y=bounds.y+Math.min(index*32,bounds.height/2);
      add([{x,y},{x:x+96,y},{x:x+96,y:y+64},{x,y:y+64}]);
    }}>Add walkable region</button>
    {region&&<><label className="field">Walkable region<select value={regionIndex} onChange={e=>setRegion(+e.target.value)}>
      {data.regions.map((r,i)=><option key={r.id} value={i}>{r.id}</option>)}</select></label>
      <button onClick={()=>draw({kind:"region",points:region.points,apply:points=>update(d=>{d.regions[regionIndex].points=points;})})}>Edit vertices on map</button>
      {region.points.map((p,i)=>xy("Vertex "+(i+1),p,v=>update(d=>{d.regions[regionIndex].points[i]=v;})))}
      <button onClick={()=>update(d=>{const points=d.regions[regionIndex].points,last=points.at(-1)!;
        points.push({x:(last.x+points[0].x)/2,y:(last.y+points[0].y)/2});})}>Add vertex</button>
      <button disabled={region.points.length<=3} onClick={()=>update(d=>{d.regions[regionIndex].points.pop();})}>Remove last vertex</button>
      <button onClick={()=>{update(d=>{d.regions.splice(regionIndex,1);});setRegion(0);}}>Remove region</button></>}
    {data.regions.length>0&&<button onClick={()=>{
      const center=(r:Region)=>r.points.reduce((p,n)=>({x:p.x+n.x/r.points.length,y:p.y+n.y/r.points.length}),{x:0,y:0});
      setLink(data.links.length);update(d=>d.links.push({kind:"walk",start:center(d.regions[0]),end:center(d.regions.at(-1)!),bidirectional:true}));
    }}>Add navigation link</button>}
    {link&&<><label className="field">Navigation link<select value={linkIndex} onChange={e=>setLink(+e.target.value)}>
      {data.links.map((l,i)=><option key={i} value={i}>{i+1} · {l.kind}</option>)}</select></label>
      <label className="field">Traversal<select value={link.kind} onChange={e=>update(d=>{d.links[linkIndex].kind=e.target.value as Link["kind"];})}>
        {["walk","jump","drop","ladder"].map(kind=><option key={kind}>{kind}</option>)}</select></label>
      {xy("Start",link.start,v=>update(d=>{d.links[linkIndex].start=v;}))}
      {xy("End",link.end,v=>update(d=>{d.links[linkIndex].end=v;}))}
      <label className="check"><input type="checkbox" checked={link.bidirectional} onChange={e=>update(d=>{d.links[linkIndex].bidirectional=e.target.checked;})}/>Allow return travel</label>
      <button onClick={()=>{update(d=>{d.links.splice(linkIndex,1);});setLink(0);}}>Remove link</button></>}
  </TaskDisclosure>;
}
