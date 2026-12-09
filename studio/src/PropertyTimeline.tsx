import {useEffect,useMemo,useRef,useState} from "react";
import {errorText,invoke,type Node2D,type Project} from "./data";
import {materialParameterNames} from "./ShaderMaterials";
import {TaskDisclosure} from "./TaskDisclosure";

type Key={time:number;value:number};
type Track={target:string;property:string;interpolation?:"linear"|"step";keys:Key[]};
export type PropertyTimelineData={duration:number;loop:boolean;tracks:Track[]};
type Target=Pick<Node2D,"name"|"kind"|"displayName"|"rig"|"material">;
type Preview=(pose:PropertyTimelineData)=>Promise<{image:string}>;
const empty:PropertyTimelineData={duration:2,loop:true,tracks:[]};
const transformProps=["position.x","position.y","rotation","scale.x","scale.y"];
const label=(id:string)=>id.replace(/([a-z])([A-Z])/g,"$1 $2").replace(/[_.-]/g," ").replace(/^./,s=>s.toUpperCase());
const round=(n:number)=>Number(n.toFixed(3));

function sample(track:Track,time:number){
  const keys=track.keys, i=keys.findIndex(k=>k.time>time);
  if(i<0)return keys.at(-1)!.value;
  if(!i)return keys[0].value;
  const a=keys[i-1],b=keys[i];
  return track.interpolation==="step"?a.value:a.value+(b.value-a.value)*(time-a.time)/(b.time-a.time);
}

function TrackLine({track,duration,time}:{track:Track;duration:number;time:number}) {
  const values=track.keys.map(key=>key.value), low=Math.min(...values), span=Math.max(...values)-low;
  const y=(v:number)=>span?21-18*(v-low)/span:12;
  const points=track.keys.map(k=>[100*k.time/duration,y(k.value)]);
  const path=points.map(([x,h])=>track.interpolation==="step"?`H${x}V${h}`:`L${x} ${h}`).join(" ");
  return <svg viewBox="0 0 100 24" preserveAspectRatio="none" width="100%" height="24" aria-hidden="true">
    <path d={`M0 ${points[0][1]} ${path} H100`} fill="none" stroke="currentColor" vectorEffect="non-scaling-stroke"/>
    <line x1={100*time/duration+"%"} x2={100*time/duration+"%"} y1="0" y2="24" stroke="var(--teal)" vectorEffect="non-scaling-stroke"/>
  </svg>;
}

// Render one native frame at a time. Scrubbing coalesces requests; playback samples the track graphs locally.
function SceneFrame({pose,time,playing,render}:{pose:PropertyTimelineData;time:number;playing:boolean;render:Preview}){
  const [frame,setFrame]=useState<{pose:PropertyTimelineData;time:number;image?:string;error?:string}>();
  const [busy,setBusy]=useState(false);
  useEffect(()=>{
    if(playing||busy||frame?.pose===pose&&frame.time===time)return;
    const timer=window.setTimeout(async()=>{
      setBusy(true);
      try{
        const tracks=pose.tracks.map(track=>({...track,keys:[{time:0,value:sample(track,time)}]}));
        const {image}=await render({...pose,loop:false,tracks});
        setFrame({pose,time,image});
      }catch(error){setFrame({pose,time,error:errorText(error)});}
      finally{setBusy(false);}
    },150);
    return ()=>window.clearTimeout(timer);
  },[pose,time,playing,busy,frame,render]);
  return <figure className="property-scene-frame">{frame?.image&&<img src={frame.image} alt="Scene at property playhead"/>}
    <figcaption>{playing?"Pause to render the scene at the playhead.":frame?.pose!==pose||frame.time!==time?"Rendering scene…":
      frame.error??`Scene at ${round(frame.time)} s`}</figcaption></figure>;
}

export function PropertyTimeline({project,timeline=empty,entities,lights=[],update,preview}:{
  project:Project;timeline?:PropertyTimelineData;entities:Target[];lights?:{name:string}[];
  update:(change:(d:PropertyTimelineData)=>void)=>void;preview:Preview;
}){
  const [chosen,setChosen]=useState("@camera"),[property,setProperty]=useState("zoom");
  const [playhead,setPlayhead]=useState(0),[draft,setDraft]=useState<number>(),[playing,setPlaying]=useState(false);
  const [showFrame,setShowFrame]=useState(false),[durationInput,setDurationInput]=useState<string>();
  const slider=useRef<HTMLInputElement>(null),start=useRef(0);
  const pose=useMemo(()=>({...timeline,tracks:timeline.tracks.map(t=>({...t,keys:[...t.keys].sort((a,b)=>a.time-b.time)}))}),[timeline]);
  const {duration,tracks}=pose, loop=pose.loop!==false,time=Math.min(duration,playhead);
  const targets=new Map([["@camera","Camera"],...entities.filter(n=>n.name).map(n=>[n.name!,n.displayName||label(n.name!)] as const),
    ...lights.map((l,i)=>["@light/"+i,l.name||"Light "+(i+1)] as const)]);
  for(const t of tracks)if(!targets.has(t.target))targets.set(t.target,label(t.target));
  const target=targets.has(chosen)?chosen:"@camera",actor=entities.find(n=>n.name===target);
  const files=JSON.stringify([...new Set(entities.filter(n=>n.material&&(n.name===target||tracks.some(t=>t.target===n.name))).map(n=>n.material!))].sort());
  const [channels,setChannels]=useState<Record<string,string[]>>({});
  useEffect(()=>{
    let active=true;
    const materials:string[]=JSON.parse(files);
    void Promise.all(materials.map(async file=>{
      try{const {document}=await invoke<{document:Parameters<typeof materialParameterNames>[0]}>("materialLibrary",{projectPath:project.path,file});
        return [file,materialParameterNames(document)] as const;}catch{return [file,[]] as const;}
    })).then(entries=>{if(active)setChannels(Object.fromEntries(entries));});
    return ()=>{active=false;};
  },[project.path,files]);
  function propertyLabel(id:string,p:string){
    if(p.startsWith("bone/")){const [,bone,key]=p.split("/");return label(bone)+" bone · "+label(key);}
    if(p.startsWith("parameter.")){
      const file=entities.find(n=>n.name===id)?.material,slot=Number(p.slice(10));
      return file&&channels[file]?.[slot]?"Shader · "+label(channels[file][slot]):"Shader channel "+(slot+1);
    }
    return label(p);
  }
  const props=new Set(target==="@camera"?["zoom","position.x","position.y"]:target.startsWith("@light/")?["radius","intensity"]:
    [...transformProps,...(actor?.kind==="sprite"?["opacity",...[0,1,2,3].map(i=>"parameter."+i)]:[]),
      ...(actor?.rig?project.rigs?.[actor.rig]?.bones.flatMap(b=>transformProps.map(p=>"bone/"+b.id+"/"+p))??[]:[])]);
  for(const t of tracks)if(t.target===target)props.add(t.property);
  const prop=props.has(property)?property:[...props][0];
  const track=tracks.find(t=>t.target===target&&t.property===prop),value=draft??(track?sample(track,time):1);
  function seek(t:number){setPlaying(false);setPlayhead(Math.max(0,Math.min(duration,t)));setDraft(undefined);}
  function choose(id:string,p:string){setChosen(id);setProperty(p);setPlaying(false);setDraft(undefined);}
  useEffect(()=>{
    if(!playing)return;
    let raf=0;
    const origin=performance.now(),from=start.current;
    function tick(now:number){
      if(!slider.current?.getClientRects().length){setPlaying(false);return;}
      const elapsed=from+(now-origin)/1000;
      if(!loop&&elapsed>=duration){setPlayhead(duration);setPlaying(false);return;}
      setPlayhead(Math.min(duration,round(elapsed%duration)));raf=requestAnimationFrame(tick);
    }
    raf=requestAnimationFrame(tick);return ()=>cancelAnimationFrame(raf);
  },[playing,duration,loop]);
  function editKey(remove=false){
    update(data=>{
      let t=data.tracks.find(t=>t.target===target&&t.property===prop);
      if(!t){if(remove)return;t={target,property:prop,interpolation:"linear",keys:[]};data.tracks.push(t);}
      t.keys=t.keys.filter(k=>k.time!==time);
      if(!remove)t.keys.push({time,value});
      if(!t.keys.length)data.tracks=data.tracks.filter(row=>row!==t);
      else t.keys.sort((a,b)=>a.time-b.time);
    });
    setDraft(undefined);
  }
  const lastKey=Math.max(0,...tracks.map(t=>t.keys.at(-1)?.time??0));
  const valid=Number.isFinite(value)&&(!["radius","zoom"].includes(prop)||value>0)&&
    (!["intensity","opacity"].includes(prop)||value>=0&&value<=1);
  return <TaskDisclosure scope="animation.scene" name="Scene property timeline">
    <div className="inline"><button disabled={!tracks.length} onClick={()=>{start.current=time>=duration?0:time;setDraft(undefined);setPlaying(!playing);}}>
      {playing?"Pause timeline":"Play timeline"}</button><output>{round(time)} / {duration} s</output></div>
    <input ref={slider} type="range" aria-label="Property playhead" min={0} max={duration} step="any" value={time} onChange={e=>seek(e.target.valueAsNumber)}/>
    {tracks.map(t=><button type="button" className="property-track" key={JSON.stringify([t.target,t.property])} aria-pressed={t===track}
      onClick={()=>choose(t.target,t.property)}><span>{targets.get(t.target)} · {propertyLabel(t.target,t.property)}</span>
      <TrackLine track={t} duration={duration} time={time}/><output>{round(sample(t,time))}</output></button>)}
    <label className="check"><input type="checkbox" checked={showFrame} onChange={e=>setShowFrame(e.target.checked)}/>Preview scene at playhead</label>
    {showFrame&&<SceneFrame pose={pose} time={time} playing={playing} render={preview}/>}
    <div className="two-col"><label className="field">Target<select aria-label="Target" value={target} onChange={e=>choose(e.target.value,property)}>
      {[...targets].map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
    <label className="field">Property<select aria-label="Property" value={prop} onChange={e=>choose(target,e.target.value)}>
      {[...props].map(p=><option key={p} value={p} title={p}>{propertyLabel(target,p)}</option>)}</select></label></div>
    <div className="two-col"><label className="field">Time (s)<input type="number" step="any" min="0" max={duration} value={time} onChange={e=>seek(e.target.valueAsNumber||0)}/></label>
    <label className="field">Value<input type="number" step="any" disabled={playing} value={Number.isFinite(value)?value:""} onChange={e=>setDraft(e.target.valueAsNumber)}/></label></div>
    <button disabled={!valid||playing} onClick={()=>editKey()}>Set keyframe</button>
    {track && <><label className="field">Interpolation<select value={track.interpolation??"linear"}
      onChange={e=>update(data=>{data.tracks.find(t=>t.target===target&&t.property===prop)!.interpolation=e.target.value as Track["interpolation"];})}>
      <option value="linear">Linear</option><option value="step">Step</option></select></label>
      <div className="clip-filmstrip">{track.keys.map(k=><button key={k.time} onClick={()=>seek(k.time)}>{k.time}s · {k.value}</button>)}</div>
      <button disabled={playing||!track.keys.some(k=>k.time===time)} onClick={()=>editKey(true)}>Remove keyframe</button></>}
    <label className="field">Duration (s)<input type="number" step="any" min={lastKey} value={durationInput??duration}
      onBlur={()=>setDurationInput(undefined)} onChange={e=>{const n=e.target.valueAsNumber;setDurationInput(e.target.value);
        if(Number.isFinite(n)&&n>0&&n>=lastKey){seek(Math.min(time,n));update(data=>{data.duration=n;});}}}/></label>
    {durationInput!==undefined&&!(Number(durationInput)>0&&Number(durationInput)>=lastKey)&&<small role="status">
      {lastKey?`The last keyframe is at ${lastKey} s.`:"Enter a duration greater than zero."}</small>}
    <label className="check"><input type="checkbox" checked={loop} onChange={e=>update(data=>{data.loop=e.target.checked;})}/>Loop timeline</label>
  </TaskDisclosure>;
}
