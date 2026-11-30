import { useState } from "react";
import { Num } from "./Num";
import { Icon } from "./Icon";
import { TaskDisclosure } from "./TaskDisclosure";
import { uid } from "./data";
import { transitionText, type AnimationInput, type Comparison, type Controller, type Condition, type Transition } from "./animation";

export type EditController = (change: (draft:Controller)=>void)=>void;
export function Choice({label,value,options,change}:{label:string;value:string;options:readonly string[];change:(v:string)=>void}) {
  return <label className="field">{label}<select aria-label={label} value={value} onChange={e=>change(e.target.value)}>
    {options.map(v=><option key={v} value={v}>{v==="*"?"Any state":v||"None"}</option>)}
  </select></label>;
}
function Toggle({label,value,change}:{label:string;value:boolean;change:(value:boolean)=>void}) {
  return <label className="check"><input type="checkbox" checked={value} onChange={e=>change(e.target.checked)}/>{label}</label>;
}
const ops:Comparison[]=["==","!=","<","<=",">",">="];
function firstCondition(input:string,type:AnimationInput):Condition {
  return {input,op:"==",value:type==="number"?0:true};
}

export function AnimationTransitions({graph,edit}:{graph:Controller;edit:EditController}) {
  const [selected,select]=useState("");
  const edges=graph.transitions, states=Object.keys(graph.states), inputs=Object.keys(graph.inputs);
  const index=Math.max(0,edges.findIndex(e=>e.id===selected)), edge=edges[index];
  const change=(fn:(t:Transition)=>void)=>edit(g=>fn(g.transitions[index]));
  function move(offset:number) {
    select(edge.id);
    edit(g=>{const [moved]=g.transitions.splice(index,1);g.transitions.splice(index+offset,0,moved);});
  }
  function add() {
    const id=uid("transition",edges.map(e=>e.id));
    edit(g=>{g.transitions.push({id,from:"*",to:g.initial});});
    select(id);
  }
  return <div className="animation-columns">
    <section className="animation-list">
      <div className="animation-title"><h3>Transition priority</h3><button onClick={add}><Icon name="plus"/>Add transition</button></div>
      <p className="quiet">The actor switches clips when a transition matches. The list is checked from top to bottom.</p>
      <div className="animation-edges" aria-label="Transitions in priority order">
        {edges.map((t,i)=><button key={t.id} className={edge?.id===t.id?"selected":""}
          aria-pressed={edge?.id===t.id} onClick={()=>select(t.id)}>
          <span className="edge-order">{i+1}</span><div><strong>{t.id}</strong><span>{t.from==="*"?"Any state":t.from} → {t.to}</span>
            <small>{transitionText(t)}</small></div></button>)}
      </div>
    </section>
    <section className="animation-detail">
      {edge ? <>
        <div className="animation-title"><h3>{edge.id}</h3><div className="inline">
          <button aria-label="Raise transition priority" title="Raise priority" disabled={!index} onClick={()=>move(-1)}><Icon name="up"/></button>
          <button aria-label="Lower transition priority" title="Lower priority" disabled={index===edges.length-1} onClick={()=>move(1)}><Icon name="down"/></button>
          <button aria-label="Remove transition" title="Remove transition" onClick={()=>edit(g=>{g.transitions.splice(index,1);})}><Icon name="trash"/></button>
        </div></div>
        <label className="field">Transition name<input aria-label="Transition name" key={edge.id} defaultValue={edge.id}
          onKeyDown={e=>{if(e.key==="Enter")e.currentTarget.blur();}} onBlur={e=>{
            const name=e.target.value.trim();
            if(name && !edges.some(t=>t.id===name)){change(t=>{t.id=name;});select(name);}
            else e.target.value=edge.id;
          }}/></label>
        <div className="two-col"><Choice label="From state" options={["*",...states]} value={edge.from} change={v=>change(t=>{t.from=v;})}/>
          <Choice label="To state" options={states} value={edge.to} change={v=>change(t=>{t.to=v;})}/></div>
        <Choice label="Required event" options={["",...graph.events]} value={edge.event??""} change={v=>change(t=>{if(v)t.event=v;else delete t.event;})}/>
        <div className="animation-title"><h3>Input conditions</h3>
          <button disabled={!inputs.length} onClick={()=>change(t=>{(t.conditions??=[]).push(firstCondition(inputs[0],graph.inputs[inputs[0]]));})}>
            <Icon name="plus"/>Add condition</button></div>
        {!edge.conditions?.length && <p className="quiet">No input conditions.</p>}
        {edge.conditions?.map((c,i)=><div key={i} className="animation-condition">
          <Choice label={"Input "+(i+1)} options={inputs} value={c.input} change={v=>change(t=>{t.conditions![i]=firstCondition(v,graph.inputs[v]);})}/>
          <Choice label={"Operator "+(i+1)} options={graph.inputs[c.input]==="number"?ops:ops.slice(0,2)} value={c.op} change={v=>change(t=>{t.conditions![i].op=v as Comparison;})}/>
          {graph.inputs[c.input]==="number"?<Num label={"Value "+(i+1)} value={Number(c.value)} step={0.1} change={v=>change(t=>{t.conditions![i].value=v;})}/>:
            <Choice label={"Value "+(i+1)} options={["true","false"]} value={String(c.value)} change={v=>change(t=>{t.conditions![i].value=v==="true";})}/>}
          <button title="Remove condition" aria-label={"Remove condition "+(i+1)} onClick={()=>change(t=>{t.conditions!.splice(i,1);})}><Icon name="trash"/></button>
        </div>)}
        <TaskDisclosure scope="animation.transitions" name="Playback timing"
          summary={[edge.finished && "After clip ends",edge.restart && "Restarts on re-entry"].filter(Boolean).join(" · ")||undefined}>
          <Toggle label="Wait for clip to finish" value={!!edge.finished} change={v=>change(t=>{t.finished=v;})}/>
          <Toggle label="Restart on re-entry to the same state" value={!!edge.restart} change={v=>change(t=>{t.restart=v;})}/>
        </TaskDisclosure>
      </> : <p className="empty">Add a transition to choose when this actor changes clips.</p>}
    </section>
  </div>;
}
