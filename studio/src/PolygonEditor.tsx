import {useEffect,useRef,useState} from "react";
import {loadImage,type PolygonArt,type Region,type XY} from "./data";
import {meshFromOutline,subdivide,traceImage} from "./polygonArt";
import {TaskDisclosure} from "./TaskDisclosure";
import {Num} from "./Num";

type Props={url:string;region?:Region;mesh?:PolygonArt;change:(value?:PolygonArt)=>void;bones?:string[];attached?:string};
type Mode="Vertices"|"UV"|"Weights"|"Outline";

export function PolygonEditor({url,region,mesh,change,bones,attached}:Props){
  const [image,setImage]=useState<HTMLImageElement>(),[mode,setMode]=useState<Mode>("Vertices"),[selected,setSelected]=useState(0);
  const [outline,setOutline]=useState<XY[]>([]),[message,setMessage]=useState(""),[bone,setBone]=useState(attached??"");
  const [radius,setRadius]=useState(.22),[strength,setStrength]=useState(.5),[draft,setDraft]=useState<PolygonArt>();
  const canvas=useRef<HTMLCanvasElement>(null),drag=useRef<{mesh:PolygonArt;index:number;changed:boolean}|null>(null);
  const active=draft??mesh,slot=active?.vertices[selected],target=bones?.includes(bone)?bone:attached??"";
  const r=region??{x:0,y:0,width:image?.width??1,height:image?.height??1};
  useEffect(()=>{let alive=true;setImage(undefined);loadImage(url).then(im=>{if(alive)setImage(im);},()=>{});return()=>{alive=false;};},[url]);
  useEffect(()=>{
    const el=canvas.current,ctx=el?.getContext("2d");if(!el||!ctx)return;
    const scale=Math.min(260/r.width,220/r.height),w=el.width=Math.max(1,Math.round(r.width*scale)),h=el.height=Math.max(1,Math.round(r.height*scale));
    if(image)ctx.drawImage(image,r.x,r.y,r.width,r.height,0,0,w,h);
    const coords=mode==="Outline"?outline:active?.vertices.map(v=>mode==="UV"?{x:v.u,y:v.v}:v)??[];
    ctx.strokeStyle="#f1d28e";ctx.lineWidth=1;
    for(const tri of mode==="Outline"?[coords.map((_,i)=>i)]:active?.triangles??[]){
      ctx.beginPath();tri.forEach((n,i)=>{const v=coords[n];if(i)ctx.lineTo(v.x*w,v.y*h);else ctx.moveTo(v.x*w,v.y*h);});ctx.closePath();ctx.stroke();
    }
    coords.forEach((v,i)=>{
      ctx.beginPath();ctx.arc(v.x*w,v.y*h,i===selected?4:2.6,0,Math.PI*2);
      const weight=active?.vertices[i]?.weights?.[target]??(active?.vertices[i]?.weights?0:Number(target===attached));
      ctx.fillStyle=mode==="Weights"?"rgb("+Math.round(255*weight)+",90,"+Math.round(255*(1-weight))+")":i===selected?"#83f8db":"white";ctx.fill();
    });
  },[active,mode,image,r.x,r.y,r.width,r.height,outline,selected,target,attached]);
  function make(points:XY[]){try{change(meshFromOutline(points));setMode("Vertices");setOutline([]);setMessage("");setSelected(0);}catch(err){setMessage(String(err));}}
  function location(e:React.PointerEvent<HTMLCanvasElement>){const b=e.currentTarget.getBoundingClientRect();
    return {x:Math.max(0,Math.min(1,(e.clientX-b.left)/b.width)),y:Math.max(0,Math.min(1,(e.clientY-b.top)/b.height))};}
  function move(p:XY){
    const stroke=drag.current;if(!stroke)return;
    if(mode==="Weights"&&attached&&target){
      for(const v of stroke.mesh.vertices){
        const distance=Math.hypot(v.x-p.x,v.y-p.y);if(distance>=radius)continue;
        const old=v.weights??{[attached]:1},mix=strength*(1-distance/radius),weights:Record<string,number>={};
        for(const [key,value] of Object.entries(old))if(value*(1-mix)>0)weights[key]=value*(1-mix);
        weights[target]=(weights[target]??0)+mix;v.weights=weights;stroke.changed=true;
      }
    }else{
      const v=stroke.mesh.vertices[stroke.index];if(!v)return;
      if(mode==="UV"){v.u=p.x;v.v=p.y;}else{v.x=p.x;v.y=p.y;}stroke.changed=true;
    }
    setDraft({...stroke.mesh});
  }
  return <TaskDisclosure scope="artwork.polygon" name={bones?"Painted mesh and weights":"Textured polygon"} summary={mesh?mesh.triangles.length+" triangles":undefined}>
    <div className="actions"><button disabled={!image} onClick={()=>{if(image)try{make(traceImage(image,region));}catch(e){setMessage(String(e));}}}>Trace image outline</button>
      <button onClick={()=>{setOutline([]);setMode("Outline");setMessage("");}}>Draw outline</button>
      {mesh&&<button onClick={()=>{change(undefined);setMode("Vertices");}}>Remove mesh</button>}</div>
    {(mesh||mode==="Outline")&&<>
      {mesh&&<label className="field">Mesh tool<select value={mode} onChange={e=>setMode(e.target.value as Mode)}>
        {(["Vertices","UV",...(bones?["Weights"]:[]),...(mode==="Outline"?["Outline"]:[])]).map(name=><option key={name}>{name}</option>)}
      </select></label>}
      <canvas className="checker" ref={canvas} aria-label="Textured polygon editor" style={{display:"block",maxWidth:"100%",touchAction:"none",cursor:"crosshair"}}
        onPointerDown={e=>{if(e.button!==0)return;const p=location(e);
          if(mode==="Outline"){setOutline([...outline,p]);return;}if(!mesh)return;
          const pixel=e.currentTarget.getBoundingClientRect();let index=0,best=Infinity;
          mesh.vertices.forEach((v,i)=>{const d=Math.hypot(((mode==="UV"?v.u:v.x)-p.x)*pixel.width,((mode==="UV"?v.v:v.y)-p.y)*pixel.height);
            if(d<best){index=i;best=d;}});
          if(mode!=="Weights"&&best>14)return;
          setSelected(index);e.currentTarget.setPointerCapture(e.pointerId);drag.current={mesh:structuredClone(mesh),index,changed:false};
          if(mode==="Weights")move(p);
        }} onPointerMove={e=>{if(drag.current)move(location(e));}}
        onPointerCancel={()=>{drag.current=null;setDraft(undefined);}}
        onPointerUp={()=>{const value=drag.current;drag.current=null;setDraft(undefined);if(value?.changed)change(value.mesh);}}/>
      {mode==="Outline"?<><p className="quiet">Click around the image in order to mark the polygon boundary.</p>
        <button disabled={!outline.length} onClick={()=>setOutline(outline.slice(0,-1))}>Undo outline corner</button>
        <button disabled={outline.length<3} onClick={()=>make(outline)}>Create mesh</button></>:
        mode==="Weights"&&bones?<><label className="field">Paint bone<select value={target} onChange={e=>setBone(e.target.value)}>
          {bones.map(id=><option key={id}>{id}</option>)}</select></label>
          <Num label="Brush radius" value={radius} min={.01} max={1} step={.01} change={setRadius}/>
          <Num label="Weight strength" value={strength} min={.01} max={1} step={.05} change={setStrength}/>
          <p className="quiet">Drag over vertices to increase this bone’s influence. Red vertices follow this bone fully.</p></>:
        slot&&mesh&&<div className="two-col">{(mode==="UV"?["u","v"] as const:["x","y"] as const).map(key=><Num key={key}
          label={(mode==="UV"?"Texture ":"Vertex ")+key.toUpperCase()} step={.01} min={0} max={1} value={slot[key]}
          change={value=>{const next=structuredClone(mesh);next.vertices[selected][key]=value;change(next);}}/>)}</div>}
      {mesh&&mode!=="Outline"&&<button onClick={()=>change(subdivide(mesh,attached))}>Subdivide triangles</button>}
    </>}
    {message&&<p role="status">{message}</p>}
  </TaskDisclosure>;
}
