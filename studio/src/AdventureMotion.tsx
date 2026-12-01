import {useRef,useState} from "react";
import type {Level,Project,Rig} from "./data";
import {editingController,type Controller,type Controllers} from "./animation";
import {AnimationBindings} from "./AnimationBindings";
import {AnimationTransitions} from "./AnimationTransitions";
import {AnimationPreview} from "./AnimationPreview";
import {RigPanel} from "./RigPanel";
import {object,str,type RecordData} from "./adventureData";
import {AnimationDeleteControl,type AnimationUse} from "./AnimationDeletion";
import "./animation.css";

type Assets={rigs:Record<string,Rig>;controllers:Controllers};
function assetsOf(p:Project):Assets{return {rigs:p.rigs||{},controllers:p.controllers||{}};}
export function playerMotion(data:RecordData,assets:Assets){
  const settings=object(data.presentation)?data.presentation:{};
  const file=str(settings.rig??(assets.rigs["rigs/banker.json"]?"rigs/banker.json":""));
  const controller=str(settings.controller??(assets.controllers["controllers/banker.json"]?"controllers/banker.json":""));
  const raw={rig:assets.rigs[file],controller:assets.controllers[controller]};
  return {file,controller,raw,document:raw as unknown as RecordData};
}
export function useAdventureMotion(project:Project){
  const key="studio-actor-draft:"+project.path,baseline=useRef(assetsOf(project));
  const [assets,setAssets]=useState<Assets>(()=>{
    try{const saved=JSON.parse(localStorage.getItem(key)||"null");
      if(saved&&saved.base===JSON.stringify(baseline.current))return saved.draft;
    }catch{/* Ignore damaged local recovery data. */}
    return baseline.current;
  });
  const current=useRef(assets),undo=useRef<Assets[]>([]),redo=useRef<Assets[]>([]);
  function update(a:Assets){current.current=a;setAssets(a);
    try{const base=JSON.stringify(baseline.current);
      if(JSON.stringify(a)===base)localStorage.removeItem(key);else localStorage.setItem(key,JSON.stringify({base,draft:a}));
    }catch{/* Explicit disk saves remain available when the local cache is full. */}
  }
  function edit(fn:(a:Assets)=>void){const next=structuredClone(current.current);fn(next);
    if(JSON.stringify(next)===JSON.stringify(current.current))return;
    undo.current.push(current.current);if(undo.current.length>50)undo.current.shift();redo.current=[];update(next);}
  function history(back:boolean){const a=back?undo:redo,b=back?redo:undo;const next=a.current.pop();
    if(next){b.current.push(current.current);update(next);}}
  function changes(){
    return (["rigs","controllers"] as const).flatMap(type=>[...new Set([...Object.keys(current.current[type]),
      ...Object.keys(baseline.current[type])])].filter(name=>
      JSON.stringify(current.current[type][name])!==JSON.stringify(baseline.current[type][name])).map(name=>({
      name,before:baseline.current[type][name]??null,after:current.current[type][name]??null})));
  }
  function accept(saved:Assets){baseline.current=saved;update(current.current);}
  function reset(p:Project){baseline.current=assetsOf(p);undo.current=[];redo.current=[];update(baseline.current);}
  return {assets,current,edit,history,changes,accept,reset,dirty:JSON.stringify(assets)!==JSON.stringify(baseline.current),
    canUndo:!!undo.current.length,canRedo:!!redo.current.length};
}

export function AdventureMotion({project,data,motion,section,select,art,onSetup,selectedClip,onClip}:{project:Project;data:RecordData;motion:ReturnType<typeof useAdventureMotion>;
  section:string;select:(s:string)=>void;art:(name:string)=>void;onSetup:()=>void;selectedClip?:string;onClip:(clip:string)=>void}){
  const {file,controller,raw}=playerMotion(data,motion.assets);
  const rig=raw.rig,graph=raw.controller&&editingController(raw.controller);
  const doc:Level={version:1,id:"player",name:"Player",width:1280,height:720,objects:[],
    world2d:{transforms:[{}],entities:[{name:"Player",kind:"rig",rig:file,transform:0,animation_controller:controller}]}};
  const [stage,setStage]=useState<HTMLDivElement|null>(null);
  const [selectedAsset,setSelectedAsset]=useState("");
  const files=[...Object.keys(motion.assets.rigs),...Object.keys(motion.assets.controllers)].sort();
  const managed=files.includes(selectedAsset)?selectedAsset:files[0];
  const uses:AnimationUse[]=managed===file||managed===controller
    ? [{kind:"actor",label:"Campaign presentation · Player "+(managed===file?"rig":"controller")}] : [];
  const actor={node:doc.world2d.entities[0],project,rig};
  function editGraph(fn:(g:Controller)=>void){motion.edit(d=>{d.controllers[controller]=editingController(d.controllers[controller]);fn(d.controllers[controller]);});}
  return <div className="adv-motion" role="tabpanel" id="adventure-purpose-panel" aria-label={section}>{["Transitions","States & inputs"].includes(section)&&<aside className="adv-browser"><div className="adv-pane-title"><h2>Player animation</h2></div>
    <nav aria-label="Animation tools">{["Transitions","States & inputs"].map(s=><button key={s}
      aria-current={section===s?"page":undefined} onClick={()=>select(s)}>{s}</button>)}</nav></aside>}
    {section==="Poses & clips"&&rig?<div className="adv-motion-rig"><div className="adv-motion-pose">
      <div className="adv-sheet-head"><div><h2>Player rig</h2><p>{file}</p></div></div>
      <div ref={setStage}/></div>
      <aside className="adv-motion-tools"><RigPanel assetOnly project={{...project,rigs:motion.assets.rigs}} doc={doc} index={0}
        select={()=>{}} art={art} previewHost={stage} initialClip={selectedClip} onClip={onClip} change={fn=>motion.edit(d=>fn(doc,d.rigs))}
        openAnimationUse={use=>{if(use.kind==="controller")select("States & inputs");}}/></aside></div>:
      graph&&rig&&section==="Transitions"?<AnimationTransitions graph={graph} edit={editGraph}/>:
      graph&&rig&&section==="States & inputs"?<AnimationBindings graph={graph} clips={Object.keys(rig.clips)} edit={editGraph}/>:
      rig&&section==="Preview"&&Object.keys(rig.clips).length>0?<AnimationPreview graph={graph} clips={Object.keys(rig.clips)} art={actor}
        initialClip={selectedClip} onClip={onClip} editClip={clip=>{onClip(clip);select("Poses & clips");}}/>:
      <div className="empty"><p>{rig&&section==="Preview"?"The player has no animation clips.":!rig?"Choose a player rig to edit its animation.":"Choose a player controller to edit animation behavior."}</p>
        <button onClick={rig&&section==="Preview"?()=>select("Poses & clips"):onSetup}>{rig&&section==="Preview"?"Add a clip":"Choose animation assets"}</button></div>}
    {managed&&<details className="adv-motion-tools"><summary>Manage animation assets</summary>
      <label className="field">Animation asset<select value={managed} onChange={event=>setSelectedAsset(event.target.value)}>
        {files.map(name=><option key={name}>{name}</option>)}
      </select></label>
      <AnimationDeleteControl label="Delete animation asset" name={managed} uses={uses} openUse={onSetup}
        remove={()=>motion.edit(assets=>{delete assets[managed.startsWith("rigs/")?"rigs":"controllers"][managed];})}/>
    </details>}
  </div>;
}
