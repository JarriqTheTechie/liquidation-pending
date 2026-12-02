import { useLayoutEffect, useRef, useState } from "react";
import { Icon } from "./Icon";

export type SceneAction = { label: string; group: string; icon: string; run: () => void };

export function SceneActionDialog({actions, dismiss}: {actions:SceneAction[]; dismiss:()=>void}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const input=useRef<HTMLInputElement>(null);
  const [query, setQuery]=useState("");
  const [index, setIndex]=useState(0);
  const terms=query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const entries=actions.filter(action=>terms.every(term=>(action.label+" "+action.group).toLowerCase().includes(term)));
  const active=Math.min(index,entries.length-1);

  useLayoutEffect(()=>{
    const node=dialog.current!;
    node.showModal();
    input.current?.focus();
    return ()=>node.close();
  },[]);

  function choose(action:SceneAction) {
    dialog.current?.close();
    dismiss();
    action.run();
  }

  return <dialog ref={dialog} className="scene-action-dialog" aria-label="Add to scene" data-studio-overlay="scene-add"
    onCancel={event=>{event.preventDefault();dismiss();}}
    onClick={event=>{
      if(event.target!==dialog.current) return;
      const {left,right,top,bottom}=event.currentTarget.getBoundingClientRect();
      if(event.clientX<left||event.clientX>right||event.clientY<top||event.clientY>bottom) dismiss();
    }}>
    <div className="scene-action-search">
      <Icon name="search" size={16}/>
      <input ref={input} type="search" aria-label="Find something to add" placeholder="Find something to add" value={query}
        onChange={event=>{setQuery(event.target.value);setIndex(0);}}
        onKeyDown={event=>{
          if(!entries.length) return;
          if(event.key==="ArrowDown"||event.key==="ArrowUp") {
            event.preventDefault();
            const next=(active+(event.key==="ArrowDown"?1:-1)+entries.length)%entries.length;
            setIndex(next);
            dialog.current?.querySelectorAll("[data-scene-action]")[next]?.scrollIntoView({block:"nearest"});
          } else if(event.key==="Enter"&&!event.nativeEvent.isComposing) {
            event.preventDefault();choose(entries[active]);
          }
        }}/>
      <button type="button" className="iconbtn" aria-label="Close Add" title="Close" onClick={dismiss}><Icon name="close" size={15}/></button>
    </div>
    <div className="scene-action-results">
      {entries.map((action,i)=><div key={action.label}>
        {entries[i-1]?.group!==action.group&&<div className="scene-action-group">{action.group}</div>}
        <button type="button" className={active===i?"active":""} data-scene-action onMouseEnter={()=>setIndex(i)} onClick={()=>choose(action)}>
          <Icon name={action.icon} size={15}/><span>{action.label}</span>
        </button>
      </div>)}
      {!entries.length&&<p className="quiet">No matching scene actions.</p>}
    </div>
  </dialog>;
}
