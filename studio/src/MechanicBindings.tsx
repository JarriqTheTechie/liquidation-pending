import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from "react";
import { invoke } from "./data";
import { Icon } from "./Icon";
import "./mechanic-bindings.css";

type AxisBinding={source:"leftX"|"leftY"|"rightX"|"rightY";direction:1|-1;deadzone:number};
export type MechanicBindingOverride = {keys?:string[];gamepad?:string[];mouse?:string[];axis?:AxisBinding};
type Device = "keys"|"gamepad"|"mouse";
type Choice = {id:string;label:string};
type Action = Choice & Record<Device,string[]>;

export type MechanicBindingCatalog = {
  actions:Action[];
  keys:Choice[];
  gamepad:Choice[];
  mouse:Choice[];
  byMechanic?:Record<string,string[]>;
};

export type MechanicBindingsAccess = {
  catalog:MechanicBindingCatalog|undefined;
  current:Record<string,MechanicBindingOverride>;
  change:(id:string,value:MechanicBindingOverride|undefined)=>void;
};

const devices = [
  {id:"keys",label:"Keyboard"},
  {id:"mouse",label:"Mouse"},
  {id:"gamepad",label:"Gamepad"},
] as const;

function keyId(code:string) {
  const aliases:Record<string,string>={Equal:"EQUALS",BracketLeft:"LEFT_BRACKET",BracketRight:"RIGHT_BRACKET",
    Quote:"APOSTROPHE",Backquote:"GRAVE",NumpadAdd:"KP_PLUS",NumpadSubtract:"KP_MINUS",NumpadDecimal:"KP_PERIOD"};
  return aliases[code]??code.replace(/^(Key|Arrow)/,"").replace(/^Digit/,"DIGIT_").replace(/^Numpad/,"KP_")
    .replace(/^Page/,"PAGE_").replace(/^(Control|Shift|Alt)(Left|Right)$/,"$2_$1").replace("Control","Ctrl").toUpperCase();
}

function CaptureInput({action,catalog,pick,close}:{action:string;catalog:MechanicBindingCatalog;
  pick:(device:"keys"|"gamepad",id:string)=>void;close:()=>void}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const [message,setMessage]=useState("");
  const [gamepad,setGamepad]=useState("");
  const pickButton=useEffectEvent((id:string)=>pick("gamepad",id));
  const dismiss=useEffectEvent(close);
  useLayoutEffect(()=>{
    const node=dialog.current!;
    node.showModal();
    return ()=>node.close();
  },[]);
  useEffect(()=>{
    let active=true,timer:number|undefined;
    let previous=new Map<number,string[]>();
    async function poll() {
      const result=await invoke<{devices:{instanceId:number;buttonIds:string[]}[];error?:string}>("controllerStatus")
        .catch(()=>({devices:[],error:"Gamepad monitor unavailable."}));
      if(!active)return;
      setGamepad(result.error?"Gamepad unavailable.":result.devices.length?"Gamepad ready.":"Waiting for a gamepad.");
      for(const device of result.devices) {
        const held=previous.get(device.instanceId);
        const pressed=held && device.buttonIds?.find(id=>!held.includes(id)&&catalog.gamepad.some(b=>b.id===id));
        if(pressed){pickButton(pressed);return;}
      }
      previous=new Map(result.devices.map(d=>[d.instanceId,d.buttonIds??[]]));
      timer=window.setTimeout(poll,100);
    }
    void poll();
    window.addEventListener("studio-dismiss-overlay",dismiss);
    return ()=>{active=false;window.clearTimeout(timer);window.removeEventListener("studio-dismiss-overlay",dismiss);};
  },[catalog.gamepad]);
  return <dialog ref={dialog} className="appearance-dialog binding-capture" aria-label={"Set primary input for "+action}
    data-studio-overlay="binding" onCancel={e=>{e.preventDefault();close();}} onKeyDown={e=>{
      e.preventDefault();e.stopPropagation();
      if(e.repeat)return;
      if(e.key==="Escape"){close();return;}
      const id=keyId(e.code);
      if(catalog.keys.some(k=>k.id===id))pick("keys",id);
      else setMessage("This key is unavailable in game. Try another.");
    }}>
    <b>Set primary input for {action}</b>
    <p>Press a key or gamepad button. This sets the first binding for that device.</p>
    <p role="status">{message||gamepad}</p>
    <button type="button" onClick={close}>Cancel</button>
  </dialog>;
}

function effective(action:Action,device:Device,current:MechanicBindingsAccess["current"]) {
  return current[action.id]?.[device]??action[device];
}

function isCustom(value:MechanicBindingOverride|undefined) {
  return value?.keys!==undefined||value?.gamepad!==undefined||value?.mouse!==undefined||value?.axis!==undefined;
}

export function hasCustomMechanicBindings(current:MechanicBindingsAccess["current"], ids:string[]) {
  return ids.some(id=>isCustom(current[id]));
}

export function MechanicBindings({bindings,actionIds}: {bindings:MechanicBindingsAccess;actionIds?:string[]}) {
  const {catalog,current,change}=bindings;
  const [query,setQuery]=useState("");
  const [name,setName]=useState("");
  const [listening,setListening]=useState("");
  if(!catalog) return null;
  const custom=Object.keys(current).filter(id=>/^project\.[a-z][a-z0-9-]{0,63}$/.test(id))
    .map(id=>({id,label:id,keys:[],gamepad:[],mouse:[]}));
  const actions=[...custom,...catalog.actions];
  const byId=new Map(actions.map(action=>[action.id,action]));
  const visible=actionIds? actionIds.flatMap(id=>byId.get(id)??[]):
    actions.filter(action=>action.label.toLowerCase().includes(query.trim().toLowerCase()));
  const customId="project."+name.trim();
  const valid=/^project\.[a-z][a-z0-9-]{0,63}$/.test(customId) && !byId.has(customId);

  function update(action:Action,device:Device,assignments:string[]) {
    const overrides={...current[action.id]};
    if(assignments.length===action[device].length&&assignments.every((choice,index)=>choice===action[device][index]))
      delete overrides[device];
    else overrides[device]=assignments;
    change(action.id,action.id.startsWith("project.")||isCustom(overrides)?overrides:undefined);
  }

  return <div className="mechanic-bindings" aria-label="Gameplay controls">
    {!actionIds && <form onSubmit={event=>{event.preventDefault();if(valid){change(customId,{});setQuery(customId);setName("");}}}>
      <label>Project action name<input aria-label="Project action name" placeholder="parry" value={name}
        onChange={event=>setName(event.target.value)} maxLength={64}/></label>
      {name&&!valid&&<span>{byId.has(customId)?"This action already exists.":"Start with a lowercase letter. Use letters, digits, or hyphens."}</span>}
      <button type="submit" disabled={!valid}>Add action</button>
    </form>}
    {!actionIds&&<label className="mechanic-binding-search">
      <Icon name="search" size={14}/>
      <input type="search" aria-label="Find a control" placeholder="Find a control" value={query}
        onChange={event=>setQuery(event.currentTarget.value)}/>
    </label>}
    {!visible.length&&<p className="quiet">No matching controls.</p>}
    {visible.map(action=><section className="mechanic-binding-action" key={action.id} aria-label={action.label}>
      <div className="mechanic-binding-head">
        <b>{action.label}</b>
        <button type="button" onClick={()=>setListening(action.id)}>Press a key or button</button>
        {action.id.startsWith("project.")?<button type="button" className="mechanic-binding-reset"
          onClick={()=>change(action.id,undefined)}>Remove action</button>:isCustom(current[action.id])&&<button type="button" className="mechanic-binding-reset"
          aria-label={"Reset "+action.label+" controls"} title="Restore default controls"
          onClick={()=>change(action.id,undefined)}><Icon name="rotate" size={13}/>Use defaults</button>}
      </div>
      {listening===action.id&&<CaptureInput action={action.label} catalog={catalog} close={()=>setListening("")}
        pick={(device,id)=>{
          const others=effective(action,device,current).slice(1).filter(key=>key!==id);
          update(action,device,[id,...others]);
          setListening("");
        }}/>}
      {action.id.startsWith("project.") && <div className="mechanic-binding-row"><span>Stick axis</span><div className="mechanic-binding-picks">
        <select aria-label={action.label+" stick axis"} value={current[action.id]?.axis?.source??""} onChange={event=>{
          const source=event.target.value as AxisBinding["source"]|"",overrides={...current[action.id]};
          if(source)overrides.axis={direction:1,deadzone:.2,...overrides.axis,source};else delete overrides.axis;
          change(action.id,overrides);
        }}><option value="">Unbound</option>{[["leftX","Left stick X"],["leftY","Left stick Y"],["rightX","Right stick X"],["rightY","Right stick Y"]].map(([v,n])=><option key={v} value={v}>{n}</option>)}</select>
        {current[action.id]?.axis&&<>
          <select aria-label={action.label+" axis direction"} value={current[action.id].axis!.direction}
            onChange={e=>change(action.id,{...current[action.id],axis:{...current[action.id].axis!,direction:Number(e.target.value) as 1|-1}})}>
            <option value={1}>Positive</option><option value={-1}>Negative</option></select>
          <label>Deadzone <input type="number" min={0} max={.99} step={.01} aria-label={action.label+" deadzone"}
            value={current[action.id].axis!.deadzone} onChange={e=>{const v=e.currentTarget.valueAsNumber;
              if(v>=0&&v<1)change(action.id,{...current[action.id],axis:{...current[action.id].axis!,deadzone:v}});
            }}/></label></>}
      </div></div>}
      {devices.map(({id:device,label})=>{
        const assigned=effective(action,device,current);
        const other=actions.filter(candidate=>candidate.id!==action.id&&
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
