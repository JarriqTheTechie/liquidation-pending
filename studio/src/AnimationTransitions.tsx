import { useState } from "react";
import { Num } from "./Num";
import { Icon } from "./Icon";
import { TaskDisclosure } from "./TaskDisclosure";
import { uid } from "./data";
import { ControllerGraph } from "./ControllerGraph";
import "./controller-editor.css";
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

export function AnimationTransitions({graph,edit,clips,layoutKey="controller"}:{
  graph:Controller;edit:EditController;clips?:string[];layoutKey?:string;
}) {
  const [selected,select]=useState<{kind:"state"|"transition";name:string}>({kind:"state",name:graph.initial});
  const [source,setSource]=useState<string|null>(null),[adding,setAdding]=useState(false),[newName,setNewName]=useState("");
  const edges=graph.transitions, states=Object.keys(graph.states), inputs=Object.keys(graph.inputs);
  const index=selected.kind==="transition"?edges.findIndex(e=>e.id===selected.name):-1, edge=edges[index];
  const state=edge?undefined:selected.kind==="state"&&(states.includes(selected.name)||selected.name==="*")?selected.name:graph.initial;
  const options=clips??[...new Set(Object.values(graph.states))];
  const validName=(name:string)=>!!name&&name!=="*"&&!states.includes(name);
  const removeState=state && state!=="*" && state!==graph.initial && !edges.some(t=>t.from===state||t.to===state);
  const selectEdge=(id:string)=>{select({kind:"transition",name:id});setSource(null);};
  const selectState=(name:string)=>select({kind:"state",name});
  const change=(fn:(t:Transition)=>void)=>edit(g=>fn(g.transitions[index]));
  function move(offset:number) {
    selectEdge(edge.id);
    edit(g=>{const [moved]=g.transitions.splice(index,1);g.transitions.splice(index+offset,0,moved);});
  }
  function add(from:string,to:string) {
    const id=uid("transition",edges.map(e=>e.id));
    edit(g=>{g.transitions.push({id,from,to});});
    selectEdge(id);
  }
  return <div className="controller-editor">
    <section className="controller-diagram">
      <div className="controller-toolbar"><h3>State graph</h3>
        <button onClick={()=>{setAdding(v=>!v);setSource(null);}} aria-expanded={adding}><Icon name="plus"/>New state</button>
        <button aria-pressed={source!==null} onClick={()=>{setSource(source===null?"":null);setAdding(false);}}><Icon name="arrow"/>Connect states</button>
      </div>
      {adding && <form className="controller-new-state" onSubmit={e=>{
        e.preventDefault();const name=newName.trim();
        if(!validName(name)||!options.length)return;
        edit(g=>{g.states={...g.states,[name]:options.includes(name)?name:options[0]};});
        selectState(name);setAdding(false);setNewName("");
      }}><label className="field">New state name<input autoFocus value={newName} onChange={e=>setNewName(e.target.value)}/></label>
        <button disabled={!validName(newName.trim())||!options.length}>Add state</button></form>}
      {source!==null && <div className="controller-connect" role="status">
        {source?"Choose the target state for "+(source==="*"?"Any state":source)+".":"Choose a source state or Any state."}
        <button onClick={()=>setSource(null)}>Cancel</button></div>}
      <ControllerGraph key={layoutKey} graph={graph} layoutKey={layoutKey} state={state} edge={edge?.id} source={source}
        selectEdge={selectEdge} selectState={name=>{
          if(source===null)selectState(name);
          else if(source==="")setSource(name);
          else if(name!=="*")add(source,name);
        }}/>
    </section>
    <section className="controller-priority">
      <div className="animation-title"><h3>Transition priority</h3><button onClick={()=>add("*",graph.initial)}><Icon name="plus"/>Add transition</button></div>
      <p className="quiet">The first matching transition runs.</p>
      <div className="animation-edges" aria-label="Transitions in priority order">
        {edges.map((t,i)=><button key={t.id} className={edge?.id===t.id?"selected":""}
          aria-pressed={edge?.id===t.id} onClick={()=>selectEdge(t.id)}>
          <span className="edge-order">{i+1}</span><div><strong>{t.id}</strong><span>{t.from==="*"?"Any state":t.from} → {t.to}</span>
            <small>{transitionText(t)}</small></div></button>)}
      </div>
    </section>
    <section className="controller-properties" aria-label="Controller inspector">
      {edge ? <>
        <div className="animation-title"><h3>{edge.id}</h3><div className="inline">
          <button aria-label="Raise transition priority" title="Raise priority" disabled={!index} onClick={()=>move(-1)}><Icon name="up"/></button>
          <button aria-label="Lower transition priority" title="Lower priority" disabled={index===edges.length-1} onClick={()=>move(1)}><Icon name="down"/></button>
          <button aria-label="Remove transition" title="Remove transition" onClick={()=>edit(g=>{g.transitions.splice(index,1);})}><Icon name="trash"/></button>
        </div></div>
        <label className="field">Transition name<input data-commit-on-save aria-label="Transition name" key={edge.id} defaultValue={edge.id}
          onKeyDown={e=>{if(e.key==="Enter")e.currentTarget.blur();}} onBlur={e=>{
            const name=e.target.value.trim();
            if(name && !edges.some(t=>t.id===name)){change(t=>{t.id=name;});selectEdge(name);}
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
      </> : state==="*" ? <><h3>Any state</h3><p className="quiet">Transitions from here can run while any state is active.</p>
        <button onClick={()=>setSource("*")}>Connect from Any state</button></> :
      state && <><div className="animation-title"><h3>State properties</h3>
        <button aria-label={"Remove state "+state} title={removeState?"Remove state":"Used by the initial state or a transition"}
          disabled={!removeState} onClick={()=>{edit(g=>{delete g.states[state];});selectState(graph.initial);}}><Icon name="trash"/></button></div>
        <label className="field">State name<input key={state} data-commit-on-save defaultValue={state}
          onKeyDown={e=>{if(e.key==="Enter")e.currentTarget.blur();}} onBlur={e=>{
            const name=e.target.value.trim();if(!validName(name)){e.target.value=state;return;}
            edit(g=>{
              g.states=Object.fromEntries(Object.entries(g.states).map(([s,c])=>[s===state?name:s,c]));
              if(g.initial===state)g.initial=name;
              for(const t of g.transitions){if(t.from===state)t.from=name;if(t.to===state)t.to=name;}
            });selectState(name);
          }}/></label>
        <Choice label="Bound clip" value={graph.states[state]} options={options} change={v=>edit(g=>{g.states[state]=v;})}/>
        <button disabled={graph.initial===state} onClick={()=>edit(g=>{g.initial=state;})}>{graph.initial===state?"Initial state":"Set as initial state"}</button>
      </>}
    </section>
  </div>;
}
