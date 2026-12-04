import {useState} from "react";
import type {Node2D,Project} from "./data";
import {TaskDisclosure} from "./TaskDisclosure";

type Key={time:number;value:number};
type Track={target:string;property:string;interpolation:"linear"|"step";keys:Key[]};
export type PropertyTimelineData={duration:number;loop:boolean;tracks:Track[]};

export function PropertyTimeline({project,timeline={duration:2,loop:true,tracks:[]},entities,lights,update}:{
  project:Project;timeline?:PropertyTimelineData;entities:Pick<Node2D,"name"|"kind"|"rig">[];
  lights?:{name:string}[];update:(change:(d:PropertyTimelineData)=>void)=>void;
}){
  const [target,setTarget]=useState("@camera"),[property,setProperty]=useState("zoom");
  const [time,setTime]=useState(0),[value,setValue]=useState(1);
  const actor=entities.find(n=>n.name===target);
  const props=target==="@camera"?["zoom","position.x","position.y"]:target.startsWith("@light/")?["radius","intensity"]:
    ["position.x","position.y","rotation","scale.x","scale.y",...(actor?.kind==="sprite"?["opacity",...[0,1,2,3].map(slot=>"parameter."+slot)]:[]),
      ...(actor?.rig?project.rigs?.[actor.rig]?.bones.flatMap(b=>["rotation","position.x","position.y"].map(p=>"bone/"+b.id+"/"+p))??[]:[])];
  const activeProp=props.includes(property)?property:props[0];
  const track=timeline.tracks.find(t=>t.target===target&&t.property===activeProp);
  const setKey=()=>{
    update(data=>{
      let current=data.tracks.find(t=>t.target===target&&t.property===activeProp);
      if(!current){current={target,property:activeProp,interpolation:"linear",keys:[]};data.tracks.push(current);}
      current.keys=[...current.keys.filter(key=>key.time!==time),{time,value}].sort((a,b)=>a.time-b.time);
    });
  };
  const valid=Number.isFinite(time)&&Number.isFinite(value)&&time>=0&&time<=timeline.duration&&
    (!["radius","zoom"].includes(activeProp)||value>0)&&(!["intensity","opacity"].includes(activeProp)||value>=0&&value<=1);
  return <TaskDisclosure scope="animation.scene" name="Scene property timeline">
    <div className="two-col"><label className="field">Target<select value={target} onChange={e=>setTarget(e.target.value)}>
      <option value="@camera">Camera</option>{entities.filter(n=>!!n.name).map(n=><option key={n.name} value={n.name}>{n.name}</option>)}
      {lights?.map((light,i)=><option key={i} value={"@light/"+i}>{light.name}</option>)}</select></label>
    <label className="field">Property<select value={activeProp} onChange={e=>setProperty(e.target.value)}>{props.map(p=><option key={p}>{p}</option>)}</select></label></div>
    <div className="two-col"><label className="field">Time (s)<input type="number" step=".05" min="0" max={timeline.duration} value={time} onChange={e=>setTime(e.target.valueAsNumber||0)}/></label>
    <label className="field">Value<input type="number" step=".05" value={value} onChange={e=>setValue(e.target.valueAsNumber||0)}/></label></div>
    <button disabled={!valid} onClick={setKey}>Set keyframe</button>
    {track && <><label className="field">Interpolation<select value={track.interpolation}
      onChange={e=>update(data=>{data.tracks.find(t=>t.target===target&&t.property===activeProp)!.interpolation=e.target.value as Track["interpolation"];})}>
      <option value="linear">Linear</option><option value="step">Step</option></select></label>
      <div className="clip-filmstrip">{track.keys.map(k=><button key={k.time} onClick={()=>{setTime(k.time);setValue(k.value);}}>{k.time}s · {k.value}</button>)}</div>
      <button disabled={!track.keys.some(k=>k.time===time)} onClick={()=>update(data=>{
        const t=data.tracks.find(t=>t.target===target&&t.property===activeProp)!;t.keys=t.keys.filter(k=>k.time!==time);
        if(!t.keys.length)data.tracks=data.tracks.filter(k=>k!==t);
      })}>Remove keyframe</button></>}
    <label className="field">Duration (s)<input type="number" step=".1" min=".01" value={timeline.duration}
      onChange={e=>{const n=e.target.valueAsNumber;if(n>0&&timeline.tracks.every(t=>t.keys.every(k=>k.time<=n)))update(data=>{data.duration=n;});}}/></label>
    <label className="check"><input type="checkbox" checked={timeline.loop} onChange={e=>update(data=>{data.loop=e.target.checked;})}/>Loop timeline</label>
  </TaskDisclosure>;
}
