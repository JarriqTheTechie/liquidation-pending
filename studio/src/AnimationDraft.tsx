import { useEffect, useRef, useState } from "react";
import { errorText, invoke, type ArtState } from "./data";
import { type Controller, type Transition, transitionText } from "./animation";
import { AnimationPreview, type ActorArt } from "./AnimationPreview";
import { Icon } from "./Icon";
import {TaskDisclosure} from "./TaskDisclosure";

function describe(edge:Transition,priority:number) {
  return `#${priority+1} ${edge.from} → ${edge.to} · ${transitionText(edge)}${edge.restart?" · restart":""}`;
}
function differences(before:Controller,after:Controller) {
  const lines:string[]=[];
  if(before.initial!==after.initial)lines.push("Initial state "+before.initial+" → "+after.initial);
  for(const group of ["inputs","states"] as const){
    for(const key of new Set([...Object.keys(before[group]),...Object.keys(after[group])])){
      const was=before[group][key],next=after[group][key];
      if(was!==next)lines.push(key+" · "+(was??"Unassigned")+" → "+(next??"Removed"));
    }
  }
  for(const e of before.events)if(!after.events.includes(e))lines.push("Remove event "+e);
  for(const e of after.events)if(!before.events.includes(e))lines.push("Add event "+e);
  for(const id of new Set([...after.transitions,...before.transitions].map(t=>t.id))){
    const i=before.transitions.findIndex(t=>t.id===id),j=after.transitions.findIndex(t=>t.id===id);
    const was=i>=0?describe(before.transitions[i],i):"",next=j>=0?describe(after.transitions[j],j):"";
    if(was!==next)lines.push(id+" · "+(next||"Remove "+was)+(was&&next?" (was "+was+")":""));
  }
  return lines;
}
type Draft={graph:Controller;summary:string;base:string};
export function AnimationDraft({graph,art,clips,visible,activity,apply}:{graph:Controller;art:ActorArt;clips:string[];
  visible:boolean;activity:(v:boolean)=>void;apply:(graph:Controller)=>void}) {
  const [models,setModels]=useState<ArtState["models"]>([]),[model,setModel]=useState(""),[effort,setEffort]=useState("");
  const [prompt,setPrompt]=useState(""),[draft,setDraft]=useState<Draft|null>(null),[busy,setBusy]=useState(false);
  const [issue,setIssue]=useState(""),[modelIssue,setModelIssue]=useState(""),[attempt,retry]=useState(0),[preview,setPreview]=useState(false);
  const loaded=useRef(false),alive=useRef(true),lock=useRef(false);
  useEffect(()=>{alive.current=true;return ()=>{alive.current=false;};},[]);
  useEffect(()=>{
    if(!visible||loaded.current)return;
    let active=true;
    invoke<{models:ArtState["models"];defaults:{model:string;effort:string};issue?:string}>("authorModels")
      .then(r=>{
        if(!active)return;
        loaded.current=true;setModels(r.models);
        const m=r.models.find(v=>v.id===r.defaults.model)??r.models[0];
        setModel(m?.id??"");setEffort(m?.efforts.includes(r.defaults.effort)?r.defaults.effort:m?.defaultEffort??"");
        setModelIssue(r.issue??(!m?"No models available from the local Codex installation.":""));
      }).catch(e=>{if(active)setModelIssue(errorText(e));});
    return ()=>{active=false;};
  },[visible,attempt]);
  const base=JSON.stringify(graph),stale=!!draft&&draft.base!==base;
  async function generate(){
    if(lock.current||!prompt.trim()||!model)return;
    lock.current=true;setBusy(true);activity(true);setIssue("");setPreview(false);
    try{
      const result=await invoke<{graph:Controller;summary:string}>("draftController",{
        graph:draft&&!stale?draft.graph:graph,clips,prompt:prompt.trim(),model,effort,
      });
      if(alive.current){setDraft({...result,base});setPrompt("");}
    }catch(e){if(alive.current)setIssue(errorText(e));}
    finally{lock.current=false;activity(false);if(alive.current)setBusy(false);}
  }
  if(!visible)return null;
  const changes=draft?differences(graph,draft.graph):[];
  return <section className="animation-draft"><h3>Draft controller transitions</h3>
    <label className="field">{draft?"Revision request":"Describe the animation behavior"}
      <textarea aria-label="Controller draft instructions" rows={3} value={prompt} onChange={e=>setPrompt(e.target.value)}
        placeholder="Let landing finish before walking resumes, but let a fresh jump interrupt it."/></label>
    <TaskDisclosure scope="classic.animation.draft" name="Generation settings">
    <div className="two-col"><label className="field">Model<select aria-label="Controller draft model" value={model}
      onChange={e=>{const m=models.find(v=>v.id===e.target.value)!;setModel(m.id);setEffort(m.defaultEffort);}}>
      {models.map(m=><option key={m.id}>{m.id}</option>)}</select></label>
      <label className="field">Reasoning effort<select aria-label="Controller draft effort" value={effort} onChange={e=>setEffort(e.target.value)}>
        {models.find(m=>m.id===model)?.efforts.map(v=><option key={v}>{v}</option>)}</select></label></div>
    </TaskDisclosure>
    {modelIssue&&<p className="warning">{modelIssue} <button onClick={()=>{loaded.current=false;retry(n=>n+1);}}>Refresh models</button></p>}
    <div className="inline"><button disabled={busy||!model||!prompt.trim()} onClick={generate}>
      <Icon name="sparks"/>{busy?"Drafting…":draft&&!stale?"Revise draft":"Generate draft"}</button>
      {busy&&<button onClick={()=>invoke("cancelProposal").catch(e=>setIssue(errorText(e)))}>Cancel generation</button>}</div>
    {issue&&<p role="alert" className="warning">{issue}</p>}
    {draft&&<><h3>Review draft</h3><p>{draft.summary}</p>
      {changes.length?<ul className="animation-diff">{changes.map((line,i)=><li key={i}>{line}</li>)}</ul>:<p className="quiet">This draft matches the current controller.</p>}
      {stale&&<p className="warning">The controller changed since this draft was generated. Generate a fresh draft to apply it.</p>}
      <div className="inline"><button onClick={()=>setPreview(!preview)}>{preview?"Close draft preview":"Preview draft"}</button>
        <button className="primary" disabled={stale||busy||!changes.length} onClick={()=>{apply(draft.graph);setDraft(null);setPreview(false);}}>Use draft</button>
        <button disabled={busy} onClick={()=>{setDraft(null);setPreview(false);}}>Discard draft</button></div>
      {preview&&<AnimationPreview key={JSON.stringify(draft.graph)} graph={draft.graph} art={art} clips={clips}/>}
    </>}
  </section>;
}
