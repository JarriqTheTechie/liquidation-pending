import { useState } from "react";
import { uid, type Level } from "./data";
import { Num } from "./Num";
import { CheckField } from "./StoryRoom";
import { ChoiceField, FlagField, flagName, type FlagChoices } from "./StoryChoices";
import type { StoryPreset } from "./storyData";

function Entries<T extends boolean|number>({title,values,initial,format,edit,flags}:{
  title:string; values:Record<string,T>; initial:T; format:(key:string,value:T)=>React.ReactNode;
  edit:(action:(draft:Record<string,T>)=>void)=>void; flags?:FlagChoices;
}) {
  const [name,setName] = useState("");
  const key = name.trim();
  function add(id:string) {
    if(!id || Object.hasOwn(values,id)) return;
    edit(draft=>{Object.defineProperty(draft,id,{value:initial,writable:true,enumerable:true,configurable:true});});
    setName("");
  }
  return <div className="story-stack">
    {Object.entries(values).map(([id,value])=><div className="story-action-row" key={id}>
      <span>{format(id,value)}</span><button aria-label={`Remove ${id}`} onClick={()=>edit(draft=>{delete draft[id];})}>Remove</button>
    </div>)}
    <div className="story-action-row">
      {flags?<FlagField label="Add story flag" value="" flags={flags} exclude={Object.keys(values)} empty="Choose a flag"
        change={add}/>:
        <label className="field">New {title} ID<input value={name} onChange={event=>setName(event.target.value)}/></label>}
      {!flags&&<button disabled={!/^[a-zA-Z0-9][\w.-]*$/.test(key)||Object.hasOwn(values,key)} onClick={()=>add(key)}>Add {title}</button>}
    </div>
  </div>;
}

export function StoryPresets({presets,documents,flags,current,selected,select,edit,disabled,play}:{
  presets:StoryPreset[]; documents:Record<string,Level>; current:string; selected:string; select:(id:string)=>void;
  flags:FlagChoices; edit:(action:(draft:StoryPreset[])=>void)=>void; disabled:boolean; play:(id:string)=>void;
}) {
  const index=presets.findIndex(preset=>preset.id===selected);
  const preset=presets[index];
  const arrivals=documents[preset?.room]?.objects.filter(item=>item.kind==="arrival").map(item=>item.id)??[];
  function patch(action:(draft:StoryPreset)=>void) {edit(draft=>action(draft[index]));}
  return <section className="story-card story-preset-editor">
    <h3>Story playtest presets</h3>
    <p className="quiet">Set starting conditions for a local playtest.</p>
    <fieldset disabled={disabled}>
      <div className="story-action-row">
        <label className="field">Preset<select value={selected} onChange={event=>select(event.target.value)}>
          <option value="">Choose a preset</option>{presets.map(item=><option key={item.id} value={item.id}>{item.name||item.id}</option>)}
        </select></label>
        <button onClick={()=>{
          const id=uid("preset",presets.map(item=>item.id));
          edit(draft=>{draft.push({id,name:`Playtest ${presets.length+1}`,room:current,flags:{},inventory:{}});});select(id);
        }}>Add preset</button>
      </div>
      {preset&&<>
        <div className="story-fields">
          <label className="field">Preset name<input value={preset.name} onChange={event=>patch(draft=>{draft.name=event.target.value;})}/></label>
          <ChoiceField label="Start room" value={preset.room} options={Object.keys(documents)} nameOf={id=>documents[id].name} change={room=>patch(draft=>{draft.room=room;delete draft.arrival;})}/>
          <ChoiceField label="Arrival" value={preset.arrival??""} options={arrivals} nameOf={id=>documents[preset.room]?.objects.find(o=>o.id===id)?.displayName} empty="Default spawn" change={arrival=>patch(draft=>{draft.arrival=arrival||undefined;})}/>
        </div>
        <div className="story-columns">
          <div><h4>Story flags</h4><Entries key={preset.id} title="flag" values={preset.flags} initial={true} flags={flags}
            edit={update=>patch(draft=>update(draft.flags))}
            format={(key,value)=><CheckField label={flagName(flags,key)} value={value} change={next=>patch(draft=>{draft.flags[key]=next;})}/>}/></div>
          <div><h4>Inventory</h4><Entries title="item" values={preset.inventory} initial={1}
            edit={update=>patch(draft=>update(draft.inventory))}
            format={(key,value)=><Num label={key} value={value} min={0} change={next=>{if(Number.isSafeInteger(next))patch(draft=>{draft.inventory[key]=next;});}}/>}/></div>
        </div>
        <div className="story-action-row">
          <button className="primary" disabled={!preset.name.trim()||!documents[preset.room]||!!preset.arrival&&!arrivals.includes(preset.arrival)||
            Object.keys(preset.flags).some(flag=>!flags.variables.some(v=>v.id===flag))}
            onClick={()=>play(preset.id)}>Play preset “{preset.name.trim()||preset.id}”</button>
          <button onClick={()=>{edit(draft=>{draft.splice(index,1);});select("");}}>Remove preset</button>
        </div>
      </>}
    </fieldset>
  </section>;
}
