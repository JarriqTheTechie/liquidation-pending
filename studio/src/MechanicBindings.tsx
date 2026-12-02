import { useState } from "react";
import { Icon } from "./Icon";
import "./mechanic-bindings.css";

export type MechanicBindingOverride = {keys?:string[];gamepad?:string[]};
type Device = keyof MechanicBindingOverride;
type Choice = {id:string;label:string};
type Action = Choice & Record<Device,string[]>;

export type MechanicBindingCatalog = {
  actions:Action[];
  keys:Choice[];
  gamepad:Choice[];
  byMechanic?:Record<string,string[]>;
};

export type MechanicBindingsAccess = {
  catalog:MechanicBindingCatalog|undefined;
  current:Record<string,MechanicBindingOverride>;
  change:(id:string,value:MechanicBindingOverride|undefined)=>void;
};

const devices = [
  {id:"keys",label:"Keyboard"},
  {id:"gamepad",label:"Gamepad"},
] as const;

function effective(action:Action,device:Device,current:MechanicBindingsAccess["current"]) {
  return current[action.id]?.[device]??action[device];
}

function isCustom(value:MechanicBindingOverride|undefined) {
  return value?.keys!==undefined||value?.gamepad!==undefined;
}

export function hasCustomMechanicBindings(current:MechanicBindingsAccess["current"], ids:string[]) {
  return ids.some(id=>isCustom(current[id]));
}

export function MechanicBindings({bindings,actionIds}: {bindings:MechanicBindingsAccess;actionIds?:string[]}) {
  const {catalog,current,change}=bindings;
  const [query,setQuery]=useState("");
  if(!catalog) return null;
  const byId=new Map(catalog.actions.map(action=>[action.id,action]));
  const visible=actionIds? actionIds.flatMap(id=>byId.get(id)??[]):
    catalog.actions.filter(action=>action.label.toLowerCase().includes(query.trim().toLowerCase()));

  function update(action:Action,device:Device,assignments:string[]) {
    const overrides={...current[action.id]};
    if(assignments.length===action[device].length&&assignments.every((choice,index)=>choice===action[device][index]))
      delete overrides[device];
    else overrides[device]=assignments;
    change(action.id,isCustom(overrides)?overrides:undefined);
  }

  return <div className="mechanic-bindings" aria-label="Gameplay controls">
    {!actionIds&&<label className="mechanic-binding-search">
      <Icon name="search" size={14}/>
      <input type="search" aria-label="Find a control" placeholder="Find a control" value={query}
        onChange={event=>setQuery(event.currentTarget.value)}/>
    </label>}
    {!visible.length&&<p className="quiet">No matching controls.</p>}
    {visible.map(action=><section className="mechanic-binding-action" key={action.id} aria-label={action.label}>
      <div className="mechanic-binding-head">
        <b>{action.label}</b>
        {isCustom(current[action.id])&&<button type="button" className="mechanic-binding-reset"
          aria-label={"Reset "+action.label+" controls"} title="Restore default controls"
          onClick={()=>change(action.id,undefined)}><Icon name="rotate" size={13}/>Use defaults</button>}
      </div>
      {devices.map(({id:device,label})=>{
        const assigned=effective(action,device,current);
        const other=catalog.actions.filter(candidate=>candidate.id!==action.id&&
          (current[action.id]?.[device]!==undefined||current[candidate.id]?.[device]!==undefined)&&
          effective(candidate,device,current).some(input=>assigned.includes(input)));
        const placeholder=assigned.length===0?[""]:assigned;
        const options=catalog[device];
        const unused=options.filter(choice=>!assigned.includes(choice.id));
        return <div className="mechanic-binding-row" key={device}>
          <span>{label}</span>
          <div className="mechanic-binding-picks">
            {placeholder.map((picked,index)=><select key={index} aria-label={action.label+" "+label.toLowerCase()+" binding "+(index+1)}
              value={picked} onChange={event=>{
                const value=event.currentTarget.value;
                const next=[...assigned];
                if(value) next[index]=value;
                else next.splice(index,1);
                update(action,device,next);
              }}>
              <option value="">Unbound</option>
              {picked&&!options.some(option=>option.id===picked)&&<option value={picked}>{picked}</option>}
              {options.filter(choice=>choice.id===picked||!assigned.includes(choice.id)).map(choice=>
                <option key={choice.id} value={choice.id}>{choice.label}</option>)}
            </select>)}
            {!!assigned.length&&!!unused.length&&<select className="mechanic-binding-add"
              aria-label={"Add "+label.toLowerCase()+" binding for "+action.label} value=""
              onChange={event=>{if(event.currentTarget.value) update(action,device,[...assigned,event.currentTarget.value]);}}>
              <option value="">Add binding</option>
              {unused.map(choice=><option key={choice.id} value={choice.id}>{choice.label}</option>)}
            </select>}
            {!!other.length&&<small role="status" className="mechanic-binding-overlap">Also used by {other.map(other=>other.label).join(", ")}.</small>}
          </div>
        </div>;
      })}
    </section>)}
  </div>;
}
