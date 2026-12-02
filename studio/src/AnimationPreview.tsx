import { useEffect, useRef, useState } from "react";
import { invoke, smooth, errorText, type Node2D, type Project, type Rig } from "./data";
import { type AnimationValue, type Controller, transitionText } from "./animation";
import { Choice } from "./AnimationTransitions";
import { Num } from "./Num";
import { RigPreview } from "./RigPreview";
import { SpriteClipPreview } from "./SpriteClipPreview";
import { Icon } from "./Icon";
import { TaskDisclosure } from "./TaskDisclosure";

export type ActorArt = {node:Node2D;rig?:Rig;project:Project};
export function ClipPose({art,clip,seconds}:{art:ActorArt;clip:string;seconds:number}) {
  const sheet=art.node.clips?.[clip], rigClip=art.rig?.clips[clip];
  const duration=rigClip?.duration??sheet?.frames.reduce((n,f)=>n+f.seconds,0)??0;
  const time=duration>0 && (rigClip?.loop??sheet?.loop) ? seconds%duration : Math.min(seconds,duration);
  const sampling=smooth(art.project.config.artProfile,art.node.sampling);
  if(art.rig)return <RigPreview rig={art.rig} urls={art.project.assetURLs} clip={clip} time={time}
    smooth={sampling} flipX={art.node.flip_x} flipY={art.node.flip_y} stage/>;
  let end=0;
  const frame=sheet?.frames.find(f=>{end+=f.seconds; return end>time;})??sheet?.frames.at(-1);
  const bounds=sheet?.frames.reduce((size,{region})=>({
    width:Math.max(size.width,region.width),height:Math.max(size.height,region.height),
  }),{width:0,height:0});
  return <SpriteClipPreview src={art.project.assetURLs[art.node.texture??""]} region={frame?.region??art.node.region}
    bounds={bounds} smooth={sampling} flipX={art.node.flip_x} flipY={art.node.flip_y}/>;
}
export function AnimationPreview({graph,art,clips,editClip,initialClip,onClip}:{graph?:Controller;art:ActorArt;clips:string[];editClip?:(clip:string)=>void;initialClip?:string;onClip?:(clip:string)=>void}) {
  const [current,setCurrent]=useState(graph?.initial??"");
  const [chosenClip,setChosenClip]=useState(initialClip??graph?.states[graph.initial]??art.node.initial_clip??clips[0]??"");
  const [pulses,setPulses]=useState<string[]>([]);
  const [inputs,setInputs]=useState<Record<string,AnimationValue>>(()=>Object.fromEntries(Object.entries(graph?.inputs??{})
    .map(([key,type])=>[key,type==="number"?0:false])));
  const [finished,setFinished]=useState(false),[playing,setPlaying]=useState(false);
  const [seconds,setSeconds]=useState(0),[result,setResult]=useState(""),[issue,setIssue]=useState(""),[busy,setBusy]=useState(false);
  const elapsed=useRef(0);
  const clip=clips.includes(chosenClip)?chosenClip:clips[0]??"";
  const state=graph?.states[current]===clip?current:Object.keys(graph?.states??{}).find(key=>graph?.states[key]===clip)??"";
  const sheet=art.node.clips?.[clip], rigClip=art.rig?.clips[clip];
  const length=rigClip?.duration??sheet?.frames.reduce((n,f)=>n+f.seconds,0)??0;
  const loop=rigClip?.loop??sheet?.loop;
  const ended=!loop && seconds>=length && length>0;
  useEffect(()=>{
    if(!playing || (ended && !loop))return;
    let frame:number, last=performance.now();
    function render(now:number){elapsed.current+=(now-last)/1000; last=now;setSeconds(elapsed.current);frame=requestAnimationFrame(render);}
    frame=requestAnimationFrame(render); return ()=>cancelAnimationFrame(frame);
  },[playing,ended,loop]);
  function chooseClip(next:string){setChosenClip(next);onClip?.(next);elapsed.current=0;setSeconds(0);setResult("");}
  function enter(next:string){if(graph?.states[next]){setCurrent(next);chooseClip(graph.states[next]);}}
  async function step(){
    if(busy||!graph||!state)return;
    setBusy(true);setIssue("");
    try{
      const r=await invoke<{state:string;transition:string|null;reason:string}>("previewController",{
        graph,state,clips,inputs,triggers:pulses,finished:finished||ended,
      });
      if(r.transition)enter(r.state);
      setResult(r.transition ? r.transition+" · "+r.reason : r.reason || "No transition matched.");
      setFinished(false);setPulses([]);
    }catch(e){setIssue(errorText(e));}finally{setBusy(false);}
  }
  return <div className="animation-playback">
    <div className="animation-playback-head">
      <Choice label="Animation clip" value={clip} options={clips} change={chooseClip}/>
      {editClip&&<button onClick={()=>editClip(clip)}>Edit clips</button>}
    </div>
    <div className="animation-playback-stage" role="region" aria-label="Animation playback">
      <ClipPose art={art} clip={clip} seconds={seconds}/>
    </div>
    <div className="animation-transport">
        <button className="primary" disabled={!length} onClick={()=>{if(ended){elapsed.current=0;setSeconds(0);setPlaying(true);}else setPlaying(!playing);}}>
          <Icon name={playing&&!ended?"stop":"play"}/>{ended?"Replay clip":playing?"Pause clip":"Play clip"}</button>
      {length>0 && <div className="animation-scrub"><input type="range" aria-label="Preview playhead" min="0" max={length} step=".001"
        value={loop?seconds%length:Math.min(seconds,length)} onChange={e=>{elapsed.current=+e.target.value;setSeconds(elapsed.current);setPlaying(false);}}/>
        <small>{length.toFixed(2)} s · {loop?"Loop":"Play once"}</small></div>}
    </div>
    {graph&&<TaskDisclosure scope="animation.simulation" name="Controller simulation">
      <Choice label="Preview state" value={state} options={state?Object.keys(graph.states):["",...Object.keys(graph.states)]} change={enter}/>
      {Object.entries(graph.inputs).map(([key,type])=>type==="bool"
        ? <label className="check" key={key}><input type="checkbox" aria-label={"Preview "+key} checked={!!inputs[key]}
          onChange={e=>setInputs({...inputs,[key]:e.target.checked})}/>{key}</label>
        : <Num label={"Preview "+key} key={key} value={Number(inputs[key]??0)} step={1}
          change={v=>setInputs({...inputs,[key]:v})}/>)}
      {graph.events.length>0&&<h4>Events this tick</h4>}
      {graph.events.map(event=><label className="check" key={event}><input type="checkbox" aria-label={"Pulse "+event}
        checked={pulses.includes(event)} onChange={e=>setPulses(e.target.checked?[...pulses,event]:pulses.filter(s=>s!==event))}/>{event}</label>)}
      <label className="check"><input type="checkbox" checked={finished||ended} disabled={ended}
        onChange={e=>setFinished(e.target.checked)}/>Clip finished</label>
      <button disabled={busy||!state} onClick={step}><Icon name="play"/>Step controller</button>
      {result && <p role="status" className="animation-result">{result}</p>}
      {issue && <p role="alert" className="warning">{issue}</p>}
    </TaskDisclosure>}</div>;
}

type TraceEntry={serial:number;room:string;actor:string;from:string;to:string;transition:string;reason:string;
  inputs:Record<string,AnimationValue>;tick:number;clip:string;events?:string[];finished?:boolean};
type TracePage={session:string|null;serial:number;live:boolean;entries:TraceEntry[]};
export function AnimationTrace({graph,room,actor,play}:{graph:Controller;room:string;actor:string;play:()=>Promise<void>}) {
  const [entries,setEntries]=useState<TraceEntry[]>([]),[live,setLive]=useState(false),[issue,setIssue]=useState(""),[starting,setStarting]=useState(false);
  useEffect(()=>{
    let active=true, timer:ReturnType<typeof setTimeout>, after=0,session:string|null=null;
    async function update(){
      try{
        const result=await invoke<TracePage>("controllerTrace",{after,session});
        if(!active)return;
        const fresh=session!==result.session;
        session=result.session;after=result.serial;setLive(result.live);
        setEntries(old=>[...(fresh?[]:old),...result.entries].slice(-800));setIssue("");
      }catch(e){if(active)setIssue(errorText(e));}
      if(active)timer=setTimeout(update,450);
    }
    void update();return ()=>{active=false;clearTimeout(timer);};
  },[]);
  const forActor=entries.filter(e=>e.room===room && e.actor===actor).reverse();
  return <section className="animation-trace"><div className="animation-title"><h3>{live?"Live playtest":"Playtest trace"}</h3>
    <button disabled={starting||live} onClick={async()=>{setStarting(true);try{await play();}catch(e){setIssue(errorText(e));}finally{setStarting(false);}}}>
      <Icon name="play"/>{starting?"Starting…":"Start inspected playtest"}</button></div>
    {issue&&<p role="alert" className="warning">{issue}</p>}
    {!forActor.length&&<p className="empty">{live?"Waiting for this actor to change state.":"Start an inspected playtest to see this actor’s transitions."}</p>}
    {forActor.map(e=><article key={e.serial}><div><code>Tick {e.tick}</code><strong>{e.from?e.from+" → ":""}{e.to}</strong><span>{e.transition}</span></div>
      <p>{e.reason || (graph.transitions.find(t=>t.id===e.transition) && transitionText(graph.transitions.find(t=>t.id===e.transition)!))}</p>
      <small>{Object.entries(e.inputs??{}).map(([k,v])=>k+" = "+String(v)).join(" · ")}{e.events?.length?" · "+e.events.join(", "):""}</small>
    </article>)}</section>;
}
