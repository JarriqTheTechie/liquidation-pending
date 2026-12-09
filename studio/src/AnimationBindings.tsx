import { useState } from "react";
import { Choice, type EditController } from "./AnimationTransitions";
import type { AnimationInput, Controller } from "./animation";
import { Icon } from "./Icon";

function AddName({kind,used,add}:{kind:string;used:string[];add:(name:string)=>void}) {
  const [name,setName]=useState("");
  const trimmed=name.trim();
  return <form className="animation-add" onSubmit={e=>{e.preventDefault();if(trimmed && !used.includes(trimmed) && trimmed!=="*"){add(trimmed);setName("");}}}>
    <label className="field">New {kind} name<input value={name} aria-label={"New "+kind+" name"} onChange={e=>setName(e.target.value)}/></label>
    <button type="submit" disabled={!trimmed || used.includes(trimmed) || trimmed==="*"}><Icon name="plus"/>Add {kind}</button>
  </form>;
}
export function AnimationBindings({graph,clips,edit,adventure=false}:{graph:Controller;clips:string[];edit:EditController;adventure?:boolean}) {
  const states=Object.keys(graph.states), inputs=Object.keys(graph.inputs);
  function switchType(name:string,type:AnimationInput) {
    edit(g=>{
      g.inputs[name]=type;
      for(const edge of g.transitions) for(const cond of edge.conditions??[]) {
        if(cond.input===name){cond.op="==";cond.value=type==="bool"?true:0;}
      }
    });
  }
  return <div className="animation-columns bindings">
    <section><h3>Clip states</h3>
      <Choice label="Initial state" value={graph.initial} options={states} change={v=>edit(g=>{g.initial=v;})}/>
      {states.map(name=>{
        const used=name===graph.initial || graph.transitions.some(t=>t.from===name || t.to===name);
        return <div className="animation-binding" key={name}><code>{name}</code>
          <select aria-label={"Clip for "+name} value={graph.states[name]} onChange={e=>edit(g=>{g.states[name]=e.target.value;})}>
            {clips.map(clip=><option key={clip}>{clip}</option>)}
          </select><button disabled={used} aria-label={"Remove state "+name}
            title={used?"Used by the initial state or a transition":"Remove state"} onClick={()=>edit(g=>{delete g.states[name];})}><Icon name="trash"/></button></div>;
      })}
      <AddName kind="state" used={states} add={name=>edit(g=>{g.states[name]=clips.includes(name)?name:clips[0];})}/>
    </section>
    <section><h3>Gameplay inputs</h3><p className="quiet">The player supplies <code>speed</code> (number){!adventure &&
      <>, <code>verticalSpeed</code> (number) and <code>grounded</code> (boolean)</>} each tick.</p>
      {inputs.map(name=>{
        const used=graph.transitions.some(t=>t.conditions?.some(c=>c.input===name));
        return <div className="animation-binding" key={name}><code>{name}</code>
          <select aria-label={"Type for "+name} value={graph.inputs[name]} onChange={e=>switchType(name,e.target.value as AnimationInput)}>
            <option value="bool">Boolean</option><option value="number">Number</option>
          </select><button aria-label={"Remove input "+name} title={used?"Used by a transition condition":"Remove input"}
            disabled={used} onClick={()=>edit(g=>{delete g.inputs[name];})}><Icon name="trash"/></button></div>;
      })}
      <AddName kind="input" used={inputs} add={name=>edit(g=>{g.inputs[name]="bool";})}/>
      <h3>Gameplay events</h3><p className="quiet">Player events last one tick. Use {adventure ?
        <><code>interact</code>, <code>dodge</code> or <code>strike</code></> :
        <><code>landed</code>, <code>jumped</code>, <code>airBloom</code> or <code>respawned</code></>}.</p>
      {graph.events.map(name=><div className="animation-binding event" key={name}><code>{name}</code>
        <button aria-label={"Remove event "+name} disabled={graph.transitions.some(t=>t.event===name)}
          title={graph.transitions.some(t=>t.event===name)?"Used by a transition":"Remove event"}
          onClick={()=>edit(g=>{g.events=g.events.filter(e=>e!==name);})}><Icon name="trash"/></button></div>)}
      <AddName kind="event" used={graph.events} add={name=>edit(g=>{g.events.push(name);})}/>
    </section>
  </div>;
}
