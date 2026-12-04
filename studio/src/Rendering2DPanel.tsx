import {useEffect,useRef,useState} from "react";
import {invoke} from "./data";
import type {EmitterResource,EmitterSettings,RenderEmitter,RenderEnvironment} from "./rendering2d";

type Props={projectPath:string;value?:RenderEnvironment; onChange:(value:RenderEnvironment)=>void; assets:string[]; materials?:string[];
  canvas?:string; assign?:(canvas:string)=>void; initialPosition?:{x:number;y:number}};
type Section="layers"|"lights"|"directional"|"occluders"|"emitters"|"hud";
const labels={layers:"Canvas layer",lights:"Point light",directional:"Directional light",occluders:"Light occluder",emitters:"Particle emitter",hud:"HUD graphic"};

type Library=Record<string,EmitterResource>;
const defaults={rate:12,lifetime:1,speed:60,angle:-90,spread:45,gravity:50,size:6,seed:1,color:"#ffc887"};
function emission(row:RenderEmitter):EmitterSettings {
  const {resource,name,position,canvas,order,...settings}=row;
  return settings;
}
function placement(row:RenderEmitter):RenderEmitter {
  return {name:row.name,position:row.position,...(row.canvas?{canvas:row.canvas}:{}),...(row.order===undefined?{}:{order:row.order})};
}
export function Rendering2DPanel({projectPath,value={},onChange,assets,materials=[],canvas="",assign,initialPosition}:Props) {
  const [type,setType]=useState<Section>("layers"), [index,setIndex]=useState(0), [layerName,setLayerName]=useState("");
  const rows=value[type]??[], selected=rows[index];
  const [library,setLibrary]=useState<Library>({}),[resourceName,setResourceName]=useState(""),[issue,setIssue]=useState("");
  const [sourceDraft,setSourceDraft]=useState<EmitterSettings>(),[saving,setSaving]=useState(false);
  const latest=useRef({value,projectPath,index});latest.current={value,projectPath,index};
  useEffect(()=>{let active=true;setLibrary({});invoke<Library>("emitterLibrary",{projectPath})
    .then(data=>{if(active)setLibrary(data);},error=>{if(active)setIssue(String(error));});return()=>{active=false;};},[projectPath]);
  const pos=initialPosition??{x:160,y:100};
  function edit(action:(doc:RenderEnvironment)=>void) {const next=structuredClone(value);action(next);onChange(next);}
  function add(){
    const name=labels[type]+" "+((value[type]?.length??0)+1);
    edit(doc=>{
      if(type==="layers") (doc.layers??=[]).push({name:layerName.trim(),space:"world",order:0,scroll:{x:1,y:1}});
      if(type==="lights") {
        doc.ambient??="#444444";
        (doc.lights??=[]).push({name,position:{...pos},radius:160,color:"#ffe6b8",intensity:1});
      }
      if(type==="occluders") (doc.occluders??=[]).push({name,points:[{...pos},{x:pos.x,y:pos.y+60}]});
      if(type==="directional"){
        doc.ambient??="#444444";(doc.directional??=[]).push({name,direction:{x:-1,y:-1},elevation:.65,color:"#ffffff",intensity:.8});
      }
      if(type==="hud") (doc.hud??=[]).push({name,texture:assets.find(f=>/\.(png|svg)$/i.test(f))??"",anchor:"TOP_LEFT",position:{x:12,y:12},width:64,height:64});
      if(type==="emitters") (doc.emitters??=[]).push({name,position:{...pos},rate:12,lifetime:1,speed:60,angle:-90,spread:45,
        gravity:50,size:6,seed:1,color:"#ffc887",order:0});
    });
    setIndex(rows.length); setLayerName("");
  }
  function remove(){
    edit(doc=>{
      if(type==="layers") for(const e of doc.emitters??[]) if(e.canvas===doc.layers?.[index].name) delete e.canvas;
      doc[type]?.splice(index,1);
    });
    setIndex(Math.max(0,index-1));
  }
  function number(title:string,n:number,change:(n:number)=>void,min?:number,max?:number) {
    return <label key={title}>{title}<input type="number" step="any" min={min} max={max} value={n} onChange={e=>{
      const v=e.currentTarget.valueAsNumber;if(Number.isFinite(v)&&(min===undefined||v>=min)&&(max===undefined||v<=max))change(v);
    }}/></label>;
  }
  const light=type==="lights"?value.lights?.[index]:undefined;
  const sun=type==="directional"?value.directional?.[index]:undefined;
  const hud=type==="hud"?value.hud?.[index]:undefined;
  const instance=type==="emitters"?value.emitters?.[index]:undefined;
  const source=instance?.resource,definition=source?library[source]:undefined;
  const emitter=instance?{...defaults,...(source?sourceDraft??definition?.emitter:emission(instance)),...placement(instance)}:undefined;
  useEffect(()=>{setSourceDraft(undefined);setResourceName("");setIssue("");},[source,index,type,projectPath]);
  function parameters(change:(row:EmitterSettings)=>void){
    if(source){const draft={...sourceDraft??definition?.emitter};change(draft);setSourceDraft(draft);}
    else edit(d=>change(d.emitters![index]));
  }
  async function publish(){
    if(!instance)return;
    const file=source??"emitters/"+resourceName.trim()+".emitter.json", entry={version:1,emitter:sourceDraft??emission(instance)};
    const previous=source?library[file]:null;
    setSaving(true);setIssue("");
    try{
      const updated=await invoke<Library>("saveEmitter",{projectPath,file,definition:entry,previous});
      if(latest.current.projectPath!==projectPath)return;
      setLibrary(updated);
      if(latest.current.value===value && latest.current.index===index){
        if(!source)edit(d=>{d.emitters![index]={...placement(instance),resource:file};});
        setSourceDraft(undefined);setResourceName("");setIssue("Emitter resource saved.");
      }
    }catch(error){setIssue(String(error));}finally{setSaving(false);}
  }
  const layer=type==="layers"?value.layers?.[index]:undefined;
  const occluder=type==="occluders"?value.occluders?.[index]:undefined;
  const atCapacity=rows.length>=({layers:64,lights:8,directional:4,occluders:16,emitters:32,hud:128}[type])||type==="hud"&&!assets.some(f=>/\.(png|svg)$/i.test(f));
  return <section className="render-settings" aria-label="2D rendering settings">
    <label>Edge antialiasing <select value={value.antialiasing??"none"} onChange={e=>edit(d=>{d.antialiasing=e.target.value==="spatial"?"spatial":"none";})}>
      <option value="none">Off</option><option value="spatial">Smooth diagonal edges</option></select></label>
    <label>Ambient light <input type="color" value={value.ambient??"#ffffff"} onChange={e=>edit(d=>{d.ambient=e.target.value;})}/></label>
    <label>Rendering object <select value={type} onChange={e=>{setType(e.target.value as Section);setIndex(0);}}>
      {(Object.entries(labels) as [Section,string][]).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
    <div className="render-buttons">{type==="layers"&&<input placeholder="Layer name" aria-label="New canvas layer name" value={layerName} onChange={e=>setLayerName(e.target.value)}/>}
      <button disabled={atCapacity||type==="layers"&&(!layerName.trim()||value.layers?.some(l=>l.name===layerName.trim()))} onClick={add}>Add {labels[type].toLowerCase()}</button></div>
    {rows.length>0&&<div className="render-buttons"><select aria-label={"Selected "+labels[type].toLowerCase()} value={index} onChange={e=>setIndex(Number(e.target.value))}>
      {rows.map((r,i)=><option key={i} value={i}>{r.name}</option>)}</select><button onClick={remove}>Remove</button></div>}
    {selected&&type!=="layers"&&<label>Name <input value={selected.name} onChange={e=>edit(d=>{d[type]![index].name=e.target.value;})}/></label>}
    {layer&&<><label>Canvas space <select value={layer.space} onChange={e=>edit(d=>{d.layers![index].space=e.target.value as "world"|"screen";})}>
      <option value="world">World</option><option value="screen">Screen</option></select></label>
      {number("Draw order",layer.order,n=>edit(d=>{d.layers![index].order=Math.round(n);}))}
      {layer.space==="world"&&<div className="render-fields">{(["x","y"] as const).map(axis=>number("Scroll "+axis.toUpperCase(),layer.scroll[axis],n=>edit(d=>{d.layers![index].scroll[axis]=n;})))}</div>}
      <div className="render-fields">{(["autoscroll","repeat"] as const).flatMap(key=>(["x","y"] as const).map(axis=>
        number((key==="repeat"?"Repeat spacing ":"Auto-scroll ")+axis.toUpperCase(),layer[key]?.[axis]??0,n=>edit(d=>{
          (d.layers![index][key]??={x:0,y:0})[axis]=n;
        }),key==="repeat"?0:undefined)))}
        {number("Neighbor copies",layer.repeat_count??1,n=>edit(d=>{d.layers![index].repeat_count=Math.round(n);}),1,16)}</div></>}
    {assign&&type==="layers"&&<label>Selected object's canvas<select value={canvas} onChange={e=>assign(e.target.value)}>
      <option value="">Default world</option>{value.layers?.map(l=><option key={l.name}>{l.name}</option>)}</select></label>}
    {(light||emitter)&&<div className="render-fields">{(["x","y"] as const).map(axis=>number("Position "+axis.toUpperCase(),(light??emitter)!.position[axis],n=>edit(d=>{
      (light?d.lights!:d.emitters!)[index].position[axis]=n;
    })))}</div>}
    {light&&<><label>Light color<input type="color" value={light.color} onChange={e=>edit(d=>{d.lights![index].color=e.target.value;})}/></label>
      {number("Radius",light.radius,n=>edit(d=>{d.lights![index].radius=n;}),.1)}
      {number("Light height",light.height??64,n=>edit(d=>{d.lights![index].height=n;}),.01)}
      {number("Intensity",light.intensity,n=>edit(d=>{d.lights![index].intensity=n;}),0,1)}</>}
    {sun&&<><label>Light color<input type="color" value={sun.color} onChange={e=>edit(d=>{d.directional![index].color=e.target.value;})}/></label>
      <div className="render-fields">{(["x","y"] as const).map(axis=>number("Direction "+axis.toUpperCase(),sun.direction[axis],n=>edit(d=>{d.directional![index].direction[axis]=n;})))}</div>
      {number("Elevation",sun.elevation,n=>edit(d=>{d.directional![index].elevation=n;}),.001,10)}
      {number("Intensity",sun.intensity,n=>edit(d=>{d.directional![index].intensity=n;}),0,1)}</>}
    {hud&&<><label>HUD artwork<select value={hud.texture} onChange={e=>edit(d=>{d.hud![index].texture=e.target.value;})}>
      {assets.filter(f=>/\.(png|svg)$/i.test(f)).map(f=><option key={f}>{f}</option>)}</select></label>
      <label>HUD material<select value={hud.material??""} onChange={e=>edit(d=>{if(e.target.value)d.hud![index].material=e.target.value;else delete d.hud![index].material;})}>
        <option value="">Default shader</option>{materials.map(f=><option key={f}>{f}</option>)}</select></label>
      <label>Anchor<select value={hud.anchor} onChange={e=>edit(d=>{d.hud![index].anchor=e.target.value;})}>
        {Object.entries({TOP_LEFT:"Top left",TOP_RIGHT:"Top right",BOTTOM_LEFT:"Bottom left",BOTTOM_RIGHT:"Bottom right",CENTER:"Center"}).map(([v,k])=><option key={v} value={v}>{k}</option>)}</select></label>
      <div className="render-fields">{(["x","y"] as const).map(axis=>number("Inset "+axis.toUpperCase(),hud.position[axis],n=>edit(d=>{d.hud![index].position[axis]=n;})))}
      {(["width","height"] as const).map(key=>number(key==="width"?"Width":"Height",hud[key],n=>edit(d=>{d.hud![index][key]=n;}),.1))}
      {number("Rotation",hud.rotation??0,n=>edit(d=>{d.hud![index].rotation=n;}))}
      {number("Opacity",hud.opacity??1,n=>edit(d=>{d.hud![index].opacity=n;}),0,1)}</div></>}
    {occluder&&<><div className="render-fields">{occluder.points.map((p,i)=>(["x","y"] as const).map(axis=>
      number("Point "+(i+1)+" "+axis.toUpperCase(),p[axis],n=>edit(d=>{d.occluders![index].points[i][axis]=n;}))))}</div>
      <div className="render-buttons"><button onClick={()=>edit(d=>{const last=d.occluders![index].points.at(-1)!;d.occluders![index].points.push({x:last.x+40,y:last.y});})}>Add point</button>
      <button disabled={occluder.points.length<=2} onClick={()=>edit(d=>{d.occluders![index].points.pop();})}>Remove last point</button></div></>}
    {instance&&emitter&&<>
      <label>Emitter resource<select aria-label="Emitter resource" value={source??""} disabled={saving} onChange={e=>{
        const file=e.target.value;
        edit(d=>{d.emitters![index]=file?{...placement(instance),resource:file}:{...definition?.emitter,...placement(instance)};});
      }}><option value="">Local settings</option>{Object.keys(library).map(file=><option key={file}>{file}</option>)}</select></label>
      {source?<div className="render-buttons">{sourceDraft?
        <><button disabled={saving} onClick={()=>void publish()}>Save shared settings</button><button disabled={saving} onClick={()=>setSourceDraft(undefined)}>Cancel</button></>:
        <button disabled={!definition||source.includes("/catalog-shared/")} onClick={()=>setSourceDraft({...definition!.emitter})}>Edit shared settings</button>}</div>:
        <div className="render-buttons"><label>Resource name<input aria-label="Emitter resource name" placeholder="sparks" value={resourceName}
          onChange={e=>setResourceName(e.target.value)}/></label><button disabled={saving||!/^[a-z][a-z0-9-]{0,62}$/.test(resourceName.trim())}
            onClick={()=>void publish()}>Save emitter resource</button></div>}
      {issue&&<p role="status">{issue}</p>}
      <fieldset disabled={saving||!!source&&!sourceDraft}><label>Emission<select aria-label="Emission" value={emitter.mode??"continuous"}
        onChange={e=>parameters(row=>{row.mode=e.target.value as "burst"|"continuous";})}>
        <option value="continuous">Continuous</option><option value="burst">Single burst</option></select></label>
      <div className="render-fields">{emitter.mode==="burst"?
        number("Particles in burst",emitter.count??12,n=>parameters(row=>{row.count=Math.round(n);}),1,512):
        number("Rate / sec",emitter.rate??12,n=>parameters(row=>{row.rate=n;}),.1,120)}
      {([["Lifetime (s)","lifetime",.05,20],["Speed (px/s)","speed",0],
      ["Angle (°)","angle"],["Spread (°)","spread",0,360],["Gravity (px/s²)","gravity"],["Size (px)","size",.1,1024],["Random seed","seed"]] as const)
      .map(([title,key,min,max])=>number(title,emitter[key]??0,n=>parameters(row=>{row[key]=key==="seed"?Math.round(n):n;}),min,max))}</div>
      <label>Particle color<input type="color" value={emitter.color} onChange={e=>parameters(row=>{row.color=e.target.value;})}/></label>
      {([["Texture","texture",assets.filter(f=>/\.(png|svg)$/i.test(f))],["Material","material",materials]] as const)
        .map(([name,key,items])=><label key={key}>{name}<select value={emitter[key]??""} onChange={e=>parameters(row=>{if(e.target.value)row[key]=e.target.value;else delete row[key];})}>
          <option value="">{key==="texture"?"Solid square":"Default shader"}</option>{items.map(f=><option key={f}>{f}</option>)}</select></label>)}</fieldset>
      {number("Draw order",instance.order??0,n=>edit(d=>{d.emitters![index].order=Math.round(n);}))}
      <label>Canvas<select value={instance.canvas??""} onChange={e=>edit(d=>{d.emitters![index].canvas=e.target.value;})}>
        <option value="">Default world</option>{value.layers?.map(layer=><option key={layer.name}>{layer.name}</option>)}</select></label></>}
  </section>;
}
