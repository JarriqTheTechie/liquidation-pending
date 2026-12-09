import { useEffect, useRef, useState, type ReactNode } from "react";
import { invoke, smooth, errorText, type Node2D, type Project, type Rig } from "./data";
import { type AnimationValue, type Controller, transitionText } from "./animation";
import { Choice } from "./AnimationTransitions";
import { Num } from "./Num";
import { RigPreview } from "./RigPreview";
import { SpriteClipPreview,registeredBounds } from "./SpriteClipPreview";
import { Icon } from "./Icon";
import "./controller-editor.css";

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
  const bounds=sheet&&registeredBounds(sheet.frames,art.node.pivot);
  return <SpriteClipPreview src={art.project.assetURLs[frame?.texture??art.node.texture??""]} region={frame?.region??art.node.region} pivot={frame?.pivot??art.node.pivot}
    bounds={bounds} smooth={sampling} flipX={art.node.flip_x} flipY={art.node.flip_y}/>;
}
export type RenderMotionPreview=(artwork:ReactNode,transport:ReactNode)=>ReactNode;
type PreviewProps={graph?:Controller;art:ActorArt;clips:string[];editClip?:(clip:string)=>void;initialClip?:string;
  onClip?:(clip:string)=>void;renderPreview?:RenderMotionPreview};
type Evaluation={state:string;clip:string;transition:string|null;reason:string};
type Playhead={state:string;clip:string;seconds:number;tick:number};
const tickSeconds=1/64; // The engine's default FixedStep.

function previousPoseSeconds(art: ActorArt, clip: string, seconds: number): number | null {
  const rigClip = art.rig?.clips[clip];
  if (rigClip) {
    const duration = rigClip.duration;
    if (duration <= 0) return null;
    const step = Math.min(0.08, Math.max(tickSeconds * 3, duration / 12));
    const t = rigClip.loop ? ((seconds % duration) + duration) % duration : Math.min(seconds, duration);
    if (t >= step) return t - step;
    return rigClip.loop ? duration - (step - t) : 0;
  }
  const sheet = art.node.clips?.[clip];
  if (!sheet || sheet.frames.length < 2) return null;
  const duration = sheet.frames.reduce((n, f) => n + f.seconds, 0);
  if (duration <= 0) return null;
  const t = sheet.loop ? ((seconds % duration) + duration) % duration : Math.min(seconds, duration);
  let elapsed = 0;
  let currentIdx = sheet.frames.length - 1;
  for (let i = 0; i < sheet.frames.length; i++) {
    elapsed += sheet.frames[i].seconds;
    if (elapsed > t) {
      currentIdx = i;
      break;
    }
  }
  const prevIdx = currentIdx > 0 ? currentIdx - 1 : sheet.loop ? sheet.frames.length - 1 : -1;
  if (prevIdx < 0) return null;
  let prevStart = 0;
  for (let i = 0; i < prevIdx; i++) {
    prevStart += sheet.frames[i].seconds;
  }
  return prevStart;
}

export function AnimationPreview(props:PreviewProps) {
  // A replaced controller, including undo or a change from another view, starts a new simulation.
  return <Simulation key={JSON.stringify([props.art.project.path,props.art.node.name,props.graph,props.clips])} {...props}/>;
}
function Simulation({graph,art,clips,editClip,initialClip,onClip,renderPreview}:PreviewProps) {
  const initial=initialClip && clips.includes(initialClip)?initialClip:graph?.states[graph.initial]??art.node.initial_clip??clips[0]??"";
  function boundState(clip:string){
    if(graph?.states[graph.initial]===clip)return graph.initial;
    return Object.entries(graph?.states??{}).find(([,c])=>c===clip)?.[0]??"";
  }
  function timing(clip:string) {
    const rigClip=art.rig?.clips[clip],sheet=art.node.clips?.[clip];
    return {length:rigClip?.duration??sheet?.frames.reduce((n,f)=>n+f.seconds,0)??0,loop:rigClip?.loop??sheet?.loop??false};
  }
  const defaults=()=>Object.fromEntries(Object.entries(graph?.inputs??{}).map(([k,v])=>[k,v==="number"?0:false]));
  const [inputs,setInputs]=useState<Record<string,AnimationValue>>(defaults);
  const [pulses,setPulses]=useState<string[]>([]),[finished,setFinished]=useState(false);
  const [playing,setPlaying]=useState(false),[busy,setBusy]=useState(false),[onionSkin,setOnionSkin]=useState(false);
  const [issue,setIssue]=useState(""),[lastMatch,setLastMatch]=useState(""),[reason,setReason]=useState("");
  const [head,setHead]=useState<Playhead>(()=>({state:boundState(initial),clip:initial,seconds:0,tick:0}));
  const live=useRef(head), epoch=useRef(0), pending=useRef(false), cache=useRef(new Map<string,Evaluation>());
  const {length,loop}=timing(head.clip);
  const ended=!loop && length>0 && head.seconds>=length;
  function publish(next:Playhead) { live.current=next;setHead(next); }
  function pause() { ++epoch.current;pending.current=false;setBusy(false);setPlaying(false); }
  function choose(clip:string,state=boundState(clip)) {
    pause();publish({clip,state,seconds:0,tick:0});setReason("");setLastMatch("");setIssue("");
    setFinished(false);setPulses([]);onClip?.(clip);
  }
  async function advance(manual:boolean) {
    if(pending.current)return;
    const before=live.current,stamp=epoch.current;
    let nextClip=before.clip,nextState=before.state,seconds=before.seconds;
    try {
      if(graph && before.state) {
        const t=timing(before.clip),done=finished||(!t.loop&&t.length>0&&seconds>=t.length);
        // The engine evaluator is deterministic. An unchanged tick can reuse
        // its answer while the artwork advances smoothly at the fixed rate.
        const key=JSON.stringify([before.state,inputs,pulses,done]);
        let evaluation=cache.current.get(key);
        if(pulses.length)setPulses([]);
        if(finished)setFinished(false);
        if(!evaluation){
          pending.current=true;if(manual)setBusy(true);
          evaluation=await invoke<Evaluation>("previewController",{graph,state:before.state,clips,inputs,triggers:pulses,finished:done});
          if(stamp!==epoch.current)return;
          if(cache.current.size>=256)cache.current.clear();
          cache.current.set(key,evaluation);
        }
        if(evaluation.transition!==null){
          nextState=evaluation.state;nextClip=evaluation.clip;
          const restart=graph.transitions.find(edge=>edge.id===evaluation.transition)?.restart;
          if(nextClip!==before.clip||restart)seconds=0;
          setLastMatch(evaluation.transition);setReason(evaluation.reason);
        }else if(manual || !lastMatch)setReason(evaluation.reason);
      }
      const target=timing(nextClip);
      seconds+=tickSeconds;
      if(target.length>0)seconds=target.loop?seconds%target.length:Math.min(seconds,target.length);
      publish({state:nextState,clip:nextClip,seconds,tick:before.tick+1});
      if(nextClip!==before.clip)onClip?.(nextClip);
      if(!nextState && !target.loop && seconds>=target.length)setPlaying(false);
    }catch(e){if(stamp===epoch.current){setIssue(errorText(e));setPlaying(false);}}
    finally{if(stamp===epoch.current){pending.current=false;if(manual)setBusy(false);}}
  }
  const tick=useRef(advance);tick.current=advance;
  useEffect(()=>{
    if(!playing)return;
    let active=true,timer:ReturnType<typeof setTimeout>;
    async function play(){
      const start=performance.now();await tick.current(false);
      if(active)timer=setTimeout(play,Math.max(0,1000*tickSeconds-(performance.now()-start)));
    }
    timer=setTimeout(play,0);return()=>{active=false;clearTimeout(timer);};
  },[playing]);
  useEffect(()=>()=>{++epoch.current;},[]);
  const ghostSeconds = onionSkin ? previousPoseSeconds(art, head.clip, head.seconds) : null;
  const artwork=<div className="animation-playback-stage" role="region" aria-label="Animation playback">
    {onionSkin && ghostSeconds !== null && <div className="animation-onion-ghost" aria-hidden="true">
      <ClipPose art={art} clip={head.clip} seconds={ghostSeconds}/></div>}
    <ClipPose art={art} clip={head.clip} seconds={head.seconds}/></div>;
  const transport=<div className="animation-transport">
    <button className="primary" disabled={busy||(!length&&!head.state)} onClick={()=>{
      if(playing){pause();return;}
      if(ended&&!head.state)publish({...live.current,seconds:0});setIssue("");setPlaying(true);
    }}><Icon name={playing?"stop":"play"}/>{head.state?(playing?"Pause simulation":"Play simulation"):
      (playing?"Pause clip":ended?"Replay clip":"Play clip")}</button>
    {graph && head.state && <button disabled={playing||busy} onClick={()=>{setIssue("");void advance(true);}}>Step controller</button>}
    {length>0 && <div className="animation-scrub"><input type="range" aria-label="Preview playhead" min="0" max={length} step=".001"
      value={Math.min(head.seconds,length)} onChange={e=>{pause();publish({...live.current,seconds:+e.target.value});}}/>
      <small>{length.toFixed(2)} s</small></div>}
    <label className="check animation-onion-toggle"><input type="checkbox" checked={onionSkin}
      onChange={e=>setOnionSkin(e.target.checked)}/>Onion skin</label>
  </div>;
  return <div className="simulation-workbench">
    <section className="simulation-preview">{renderPreview?renderPreview(artwork,transport):<>{artwork}{transport}</>}</section>
    <aside className="simulation-controls" aria-label="Simulation controls">
      <div className="simulation-readout"><h3>Playback</h3><small>Tick {head.tick}</small></div>
      {graph && <Choice label="Preview state" value={head.state} options={head.state?Object.keys(graph.states):["",...Object.keys(graph.states)]}
        change={state=>{if(state)choose(graph.states[state],state);}}/>}
      <Choice label="Animation clip" value={head.clip} options={clips} change={clip=>choose(clip)}/>
      {editClip&&<button onClick={()=>editClip(head.clip)}>Edit clip</button>}
      {graph && <>
        <h4>Last transition</h4><div className="animation-result" role="status">{lastMatch||"None yet"}</div>
        {reason && <details><summary>Evaluation details</summary><p>{reason}</p></details>}
        {Object.keys(graph.inputs).length>0 && <h4>Inputs</h4>}
        {Object.entries(graph.inputs).map(([key,type])=>type==="bool"
          ? <label className="check" key={key}><input type="checkbox" aria-label={"Preview "+key} checked={!!inputs[key]}
            onChange={e=>setInputs({...inputs,[key]:e.target.checked})}/>{key}</label>
          : <Num label={"Preview "+key} key={key} value={Number(inputs[key]??0)} step={1}
            change={v=>setInputs({...inputs,[key]:v})}/>)}
        {graph.events.length>0&&<h4>Events on next tick</h4>}
        {graph.events.map(event=><label className="check" key={event}><input type="checkbox" aria-label={"Pulse "+event}
          checked={pulses.includes(event)} onChange={e=>setPulses(e.target.checked?[...pulses,event]:pulses.filter(s=>s!==event))}/>{event}</label>)}
        <label className="check"><input type="checkbox" checked={finished||ended} disabled={ended}
          onChange={e=>setFinished(e.target.checked)}/>Clip finished</label>
        <button onClick={()=>{choose(graph.states[graph.initial],graph.initial);setInputs(defaults());}}>Reset simulation</button>
      </>}
      {issue && <p role="alert" className="warning">{issue}</p>}
    </aside>
  </div>;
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
