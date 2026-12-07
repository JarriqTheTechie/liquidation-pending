import { useEffect, useState } from "react";
import { errorText, invoke, type Level, type Project, type Rig } from "./data";
import { type Controllers, type Controller, editingController, type AnimationLocation } from "./animation";
import { AnimationTransitions, type EditController } from "./AnimationTransitions";
import { AnimationBindings } from "./AnimationBindings";
import { AnimationPreview, AnimationTrace, type RenderMotionPreview } from "./AnimationPreview";
import { AnimationDraft } from "./AnimationDraft";
import { PurposeTabs } from "./WorkflowShell";
import { Icon } from "./Icon";
import {AnimationDeleteControl,animationAssetUses} from "./AnimationDeletion";
import "./animation.css";

type Props={
  project:Project;doc:Level;rigs:Record<string,Rig>;controllers:Controllers;visible:boolean;dirty:boolean;
  location:AnimationLocation;setLocation:(v:AnimationLocation)=>void;
  change:(fn:(doc:Level,controllers:Controllers)=>void)=>void;changeRoom:(id:string)=>Promise<void>;
  playDebug:()=>Promise<void>;save:()=>Promise<void>;history:(back:boolean)=>Promise<void>;canUndo:boolean;canRedo:boolean;
  notice:(text:string)=>void;activity:(value:boolean)=>void;
  onEditClips:(index:number,clip?:string)=>void;
  renderPreview?:RenderMotionPreview;
};
function actorName(name:string|undefined,index:number) { return name??"Actor "+(index+1); }
export function AnimationWorkspace(p:Props) {
  const {doc,project,controllers,location}=p;
  const actors=doc.world2d.entities.map((node,index)=>({node,index,name:actorName(node.name,index)}))
    .filter(({node})=>node.kind==="rig" || node.kind==="sprite");
  const actor=actors.find(a=>a.name===location.actor)??actors.find(a=>a.node.animation_controller)??
    actors.find(a=>a.node.kind==="rig" || Object.keys(a.node.clips??{}).length)??actors[0];
  const node=actor?.node,rig=node?.rig?p.rigs[node.rig]:undefined;
  const path=node?.animation_controller, raw=path?controllers[path]:undefined;
  const graph=raw?editingController(raw):undefined;
  const clips=Object.keys(rig?.clips??node?.clips??{});
  const [assetName,setAssetName]=useState(""),[issue,setIssue]=useState(""),[busy,setBusy]=useState(false),[drafting,setDrafting]=useState(false);
  const [filesOpen,setFilesOpen]=useState(false);
  const [managedAsset,setManagedAsset]=useState("");
  useEffect(()=>{setFilesOpen(false);setAssetName("");setIssue("");},[actor?.name,doc.id,path]);
  async function run(fn:()=>Promise<void>){
    if(busy)return;
    setBusy(true);setIssue("");
    try{await fn();}catch(e){setIssue(errorText(e));}finally{setBusy(false);}
  }
  const edit:EditController=fn=>{
    if(path)p.change((_d,files)=>{files[path]=editingController(files[path]);fn(files[path]);});
  };
  function create() {
    const name=assetName.trim()||(actor?.name??"actor").toLowerCase().replace(/[^a-z0-9_.-]+/g,"-");
    if(!actor||!name||!clips.length)return;
    if(!/^[a-zA-Z0-9_-][\w.-]*$/.test(name)){setIssue("Use letters, digits, underscores, hyphens or periods for the filename.");return;}
    const file="controllers/"+name.replace(/\.json$/i,"")+".json";
    if(controllers[file]){setIssue("A controller already uses this filename. Select it or choose another name.");return;}
    const isPlayer=actor.name===(project.definition?.player??(project.config.starter==="depot"?"player":"courier"));
    const platformer=project.config.starter!=="depot";
    const g:Controller={version:1,initial:clips.includes("idle")?"idle":clips[0],states:Object.fromEntries(clips.map(c=>[c,c])),
      inputs:isPlayer?{grounded:"bool",speed:"number",verticalSpeed:"number"}:{},
      events:isPlayer?(platformer?["landed","jumped","respawned",...(clips.includes("air-bloom")?["airBloom"]:[])]:["respawned"]):[],transitions:[]};
    p.change((d,files)=>{files[file]=g;d.world2d.entities[actor.index].animation_controller=file;});
    p.setLocation({actor:actor.name,section:"Transitions"});
  }
  function attach(file:string){
    if(!actor)return;
    if(file && Object.values(controllers[file].states).some(clip=>!clips.includes(clip))){setIssue("This actor is missing one or more clips used by that controller.");return;}
    setIssue("");
    p.change(d=>{if(file)d.world2d.entities[actor.index].animation_controller=file; else delete d.world2d.entities[actor.index].animation_controller;});
    p.setLocation({...location,actor:actor.name});
  }
  const references=path?Object.values({...project.documents,[doc.id]:doc}).reduce((n,d)=>n+d.world2d.entities.filter(v=>v.animation_controller===path).length,0):0;
  const managed = controllers[managedAsset] ? managedAsset : path && controllers[path] ? path : Object.keys(controllers)[0];
  const art=node?{node,rig,project}:undefined,locked=busy||drafting;
  const editing=location.section!=="Preview" && location.section!=="Playtest trace";
  return <div className="animation-workspace" hidden={!p.visible} aria-label="Animation controllers">
    <header className="animation-header">
      <div><h2>{editing?"Animation controller":location.section==="Preview"?"Simulate animation":"Animation trace"}</h2>{editing&&path&&<small>{path}</small>}</div>
      <label className="field">Room<select aria-label="Animation room" disabled={locked} value={doc.id}
        onChange={e=>run(()=>p.changeRoom(e.target.value))}>{project.config.levels.map(l=><option key={l.id} value={l.id}>{project.documents?.[l.id]?.name??l.id}</option>)}</select></label>
      <label className="field">Actor<select aria-label="Animation actor" disabled={locked||!actor} value={actor?.name??""}
        onChange={e=>p.setLocation({...location,actor:e.target.value,clip:undefined})}>{actors.map(a=><option key={a.index}>{a.name}</option>)}</select></label>
      <div className="grow"/><small className={"save-state "+(p.dirty?"dirty":"")}>{p.dirty?"Unsaved changes":"Saved"}</small>
      <button title="Undo controller edit" aria-label="Undo controller edit" disabled={!p.canUndo||locked} onClick={()=>run(()=>p.history(true))}><Icon name="undo"/></button>
      <button title="Redo controller edit" aria-label="Redo controller edit" disabled={!p.canRedo||locked} onClick={()=>run(()=>p.history(false))}><Icon name="redo"/></button>
    </header>
    {actor && editing && <div className="animation-file"><label>Controller asset<select aria-label="Controller asset" value={path??""} disabled={locked} onChange={e=>attach(e.target.value)}>
      <option value="">Unassigned</option>{Object.keys(controllers).map(f=><option key={f}>{f}</option>)}</select></label>
      {references>0&&<small>{references} {references===1?"binding":"bindings"} in this project</small>}
      <button disabled={locked} onClick={()=>setFilesOpen(!filesOpen)} aria-expanded={filesOpen}>Manage controller</button>
    </div>}
    {issue&&<p className="warning animation-warning" role="alert">{issue}</p>}
    {editing && (filesOpen||!path) && <div className="animation-files">
      {managed && <><label className="field">Manage saved controller
        <select value={managed} onChange={event=>setManagedAsset(event.target.value)} disabled={locked}>
          {Object.keys(controllers).map(file=><option key={file}>{file}</option>)}
        </select></label>
        <AnimationDeleteControl label="Delete controller asset" name={managed} disabled={locked}
          uses={animationAssetUses(project,doc,"animation_controller",managed)}
          remove={()=>{p.change((_d,files)=>{delete files[managed];});setManagedAsset("");}}
          openUse={use=>{if(use.room)void run(async()=>{
            await p.changeRoom(use.room!);
            p.setLocation({actor:use.actor??"Actor "+((use.index??0)+1),section:"States & inputs"});
          });}}/></>}
      <label className="field">New asset name<input aria-label="New controller name" placeholder={actor?.name}
        disabled={locked} value={assetName} onChange={e=>setAssetName(e.target.value)}/></label>
      <button disabled={locked||!clips.length} onClick={create}><Icon name="plus"/>Create controller</button>
      {graph&&path&&<>
        <button disabled={locked} onClick={()=>run(async()=>{
          const imported=await invoke<Controller|null>("importController",{clips});if(imported)p.change((_d,files)=>{files[path]=imported;});
        })}>Import controller…</button>
        <button disabled={locked} onClick={()=>run(async()=>{
          const written=await invoke<string|null>("exportController",{path,graph:raw,clips});if(written)p.notice("Controller exported to "+written);
        })}>Export controller…</button>
        <button disabled={locked} onClick={()=>run(async()=>{
          await p.save();
          const written=await invoke<string|null>("shareController",{path,graph:raw});if(written)p.notice("Controller applied to "+written);
        })}>Apply to another project…</button></>}
    </div>}
    {(!actor||!clips.length)&&<div className="empty animation-empty">
      <p>{actor?"This actor has no animation clips.":"This room has no sprite or cutout rig."}</p>
      <button onClick={()=>p.onEditClips(actor?.index??-1)}>{actor?"Add a clip":"Add animated artwork"}</button></div>}
    {location.section==="Preview"&&p.visible&&art&&actor&&clips.length>0&&
      <div className="animation-body" key={doc.id+"/"+actor.name}><AnimationPreview graph={graph} art={art} clips={clips} renderPreview={p.renderPreview}
        initialClip={location.clip} onClip={clip=>p.setLocation({...location,actor:actor.name,clip})}
        editClip={clip=>p.onEditClips(actor.index,clip)}/></div>}
    {path&&!graph&&<p role="alert" className="warning animation-empty">The assigned controller could not be loaded.</p>}
    {graph&&art&&actor&&path&&<>
      {editing && <PurposeTabs label="Controller tools" items={["Transitions","States & inputs","AI draft"] as const}
        getLabel={section=>section==="Transitions"?"State graph":section}
        value={location.section as "Transitions"|"States & inputs"|"AI draft"} onChange={section=>p.setLocation({...location,actor:actor.name,section})}/>}
      <div className="animation-body" hidden={location.section==="Preview"} key={doc.id+"/"+actor.name+"/"+path}>
        {location.section==="Transitions"&&<AnimationTransitions graph={graph} edit={edit} clips={clips} layoutKey={project.path+"|"+path}/>}
        {location.section==="States & inputs"&&<AnimationBindings graph={graph} clips={clips} edit={edit}/>}
        {location.section==="Playtest trace"&&p.visible&&<AnimationTrace graph={graph} room={doc.id} actor={actor.name} play={p.playDebug}/>}
        <AnimationDraft graph={graph} art={art} clips={clips} visible={p.visible&&location.section==="AI draft"}
          activity={value=>{setDrafting(value);p.activity(value);}} apply={g=>p.change((_d,files)=>{files[path]=g;})}/>
      </div>
    </>}
  </div>;
}
