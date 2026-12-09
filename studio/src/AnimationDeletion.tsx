import {useState} from "react";
import type {Level, Node2D, Project} from "./data";
import {roomUsesSequence} from "./StoryRemoval";

export type AnimationUse = {
  kind:"actor"|"controller"|"combat"|"sequence"|"rule"|"scenario"|"starter";
  label:string; room?:string; actor?:string; index?:number; id?:string;
};

export function animationAssetUses(project:Project, doc:Level, key:"rig"|"animation_controller", name:string):AnimationUse[] {
  return Object.values({...project.documents,[doc.id]:doc}).flatMap(room=>
    room.world2d.entities.flatMap((node,index)=>node[key]===name?[{
      kind:"actor", room:room.id, actor:node.name, index, label:room.name + " · " + (node.name ?? "Actor " + (index + 1)),
    }]:[]));
}

export function clipUses(project:Project, doc:Level, node:Node2D, clip:string, sharedRig?:string):AnimationUse[] {
  const targets = sharedRig ? animationAssetUses(project,doc,"rig",sharedRig) : [{
    kind:"actor" as const, room:doc.id, actor:node.name, index:doc.world2d.entities.indexOf(node), label:node.name ?? "Sprite",
  }];
  const rooms = {...project.documents,[doc.id]:doc};
  const uses:AnimationUse[] = [];
  const {combat} = project.story ?? {};
  for (const target of targets) {
    const room = rooms[target.room!];
    const actor = room.world2d.entities[target.index!];
    const name = actor.name, ref = room.id + "/" + name;
    if (actor.initial_clip===clip) uses.push({...target,label:room.name+" · Initial clip"+(name ? " for "+name : "")});
    if (project.definition?.player===name && project.definition?.clips.includes(clip))
      uses.push({kind:"starter",label:"Required "+project.definition.label+" player clip"});
    if (name && !actor.animation_controller && ["idle","walk"].includes(clip) && room.mechanics?.enemies?.some(enemy=>enemy.entity===name))
      uses.push({kind:"starter",label:"Enemy movement · "+clip+" (assign an animation controller to rename)"});
    const file = actor.animation_controller;
    if (file) for (const [state,value] of Object.entries(project.controllers?.[file]?.states??{})) {
      if (value===clip) uses.push({...target,kind:"controller",label:file+" · "+state});
    }
    if (combat) for (const [id, fighter] of Object.entries(combat.fighters)) {
      if ((fighter.entity??"player")!==name || !Object.values(combat.encounters)
          .some(encounter=>encounter.room===room.id&&(encounter.player===id||encounter.rival===id))) continue;
      if (["defeat","hit","evade","crouch-guard","guard","crouch","dash","jump","walk","idle"].includes(clip))
        uses.push({kind:"starter",label:"Built-in "+clip+" pose for "+fighter.name});
      for (const [moveId,move] of Object.entries(fighter.moves))
        if ((move.clip||(move.kind==="projectile"?"throw":"attack"))===clip) uses.push({kind:"combat",id,label:fighter.name+" · "+(move.name??moveId)});
    }
    const qualified = (value?:string) => !!value && (value===name || value===ref);
    for (const [id, cues] of Object.entries(project.story?.sequences??{})) {
      const linked = Object.keys(rooms).filter(key=>roomUsesSequence(project.story!,id,key,project.rules));
      if (linked.length && !linked.includes(room.id)) continue;
      if (cues.some(cue=>cue.kind==="animation"&&cue.clip===clip&&qualified(cue.target)))
        uses.push({kind:"sequence",id,label:"Sequence · "+id});
    }
    for (const rule of project.rules?.rules??[]) {
      if (rule.room && rule.room!==room.id) continue;
      const sources = [rule.when.source,...rule.when.sources??[]].filter(Boolean);
      if (rule.when.filters?.clip===clip && (!sources.length||sources.some(qualified)) ||
          [...rule.then,...rule.else??[]].some(action=>action.type==="clip.play"&&action.value===clip&&
            (qualified(action.target)||!action.target||action.target.startsWith("$"))))
        uses.push({kind:"rule",id:rule.id,label:"Rule · "+(rule.name||rule.id)});
    }
    for (const scenario of project.scenarios??[])
      if (scenario.when.some(step=>(step.room??scenario.room)===room.id&&step.data?.clip===clip&&(!step.source||qualified(step.source))))
        uses.push({kind:"scenario",id:scenario.id,label:"Scenario · "+scenario.name});
  }
  return [...new Map(uses.map(use=>[use.label,use])).values()];
}

export function AnimationDeleteControl({label,name,uses,remove,openUse,disabled=false}:{
  label:string; name:string; uses:AnimationUse[]; remove:()=>void;
  openUse?:(use:AnimationUse)=>void; disabled?:boolean;
}) {
  const [review,setReview] = useState("");
  return <>
    <button disabled={disabled} onClick={()=>setReview(name)}>{label}</button>
    {review===name && <div className="modal-back" data-studio-overlay="animation-deletion" onKeyDown={event=>{
      if(event.key==="Escape"){event.preventDefault();setReview("");}
    }}><section className="modal" role="dialog" aria-modal="true" aria-label={label}>
      <h2>Delete {name}?</h2>
      {uses.length ? <>
        <h3>Used by</h3>
        <ul>{uses.map((use,index)=><li key={index}>{openUse&&use.kind!=="starter"
          ? <button onClick={()=>{setReview("");openUse(use);}}>{use.label}</button> : use.label}</li>)}</ul>
      </> : <p>You can restore it with Undo.</p>}
      <footer><button autoFocus onClick={()=>setReview("")}>Cancel</button>
        <button className="primary" disabled={disabled||uses.length>0} onClick={()=>{remove();setReview("");}}>Delete</button></footer>
    </section></div>}
  </>;
}
