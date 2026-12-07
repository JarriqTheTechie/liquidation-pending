import { useId, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { type Controller } from "./animation";

type Point={x:number;y:number};
type Positions=Record<string,Point>;
const width=140, height=52;

function loadPositions(key:string):Positions {
  try {
    const entries=Object.entries(JSON.parse(localStorage.getItem(key)??"{}") as Positions);
    return Object.fromEntries(entries.filter(([,p])=>p && Number.isFinite(p.x) && Number.isFinite(p.y) && p.x>=0 && p.y>=0));
  } catch { return {}; }
}

// End each curve at the target card's boundary. Parallel edges need separate
// lanes, including return transitions connecting the same two cards.
function curve(a:Point,b:Point,offset:number) {
  const ax=a.x+width/2, ay=a.y+height/2, bx=b.x+width/2, by=b.y+height/2;
  if(a.x===b.x && a.y===b.y){
    const lift=Math.min(ay-2,44+Math.abs(offset));
    return `M ${ax-18} ${a.y} C ${ax-60} ${ay-lift-14}, ${ax+60} ${ay-lift-14}, ${ax+18} ${a.y}`;
  }
  const dx=bx-ax,dy=by-ay,len=Math.hypot(dx,dy);
  const cx=(ax+bx)/2-dy/len*offset, cy=(ay+by)/2+dx/len*offset;
  function port(x:number,y:number) {
    const tx=cx-x,ty=cy-y,scale=1/Math.max(Math.abs(tx)/(width/2+3),Math.abs(ty)/(height/2+3));
    return [x+tx*scale,y+ty*scale].join(" ");
  }
  return `M ${port(ax,ay)} Q ${cx} ${cy}, ${port(bx,by)}`;
}

export function ControllerGraph({graph,layoutKey,state,edge,source,selectState,selectEdge}:{
  graph:Controller;layoutKey:string;state?:string;edge?:string;source:string|null;
  selectState:(name:string)=>void;selectEdge:(id:string)=>void;
}) {
  const key="studio:controller-layout:"+layoutKey, arrow=useId().replace(/[^a-z0-9_-]/gi,"");
  const [saved,setSaved]=useState(()=>loadPositions(key));
  const drag=useRef<{name:string;start:Point;origin:Point;position:Point;moved:boolean}|null>(null);
  const skipClick=useRef(false);
  const nodes=["*",...Object.keys(graph.states)];
  const columns=Math.max(2,Math.ceil(Math.sqrt(nodes.length)));
  const positions:Positions=Object.fromEntries(nodes.map((node,i)=>[node,Object.hasOwn(saved,node)?saved[node]:
    {x:24+(i%columns)*196,y:42+Math.floor(i/columns)*106}]));
  const paths=graph.transitions.map((t,i)=>{
    const siblings=graph.transitions.slice(0,i).filter(s=>s.from===t.from&&s.to===t.to).length;
    const a=positions[t.from],b=positions[t.to];
    return {id:t.id,d:a&&b?curve(a,b,28+siblings*32):"",related:t.from===state||t.to===state};
  });
  function store(next:Positions) {
    setSaved(next);
    try { localStorage.setItem(key,JSON.stringify(next)); } catch { /* The current session still retains its layout. */ }
  }
  function move(e:PointerEvent<HTMLButtonElement>) {
    const d=drag.current;
    if(!d || !e.currentTarget.hasPointerCapture(e.pointerId))return;
    const dx=e.clientX-d.start.x,dy=e.clientY-d.start.y;
    if(!d.moved && Math.hypot(dx,dy)<4)return;
    d.moved=true;
    d.position={x:Math.max(4,d.origin.x+dx),y:Math.max(24,d.origin.y+dy)};
    setSaved(old=>({...old,[d.name]:d.position}));
  }
  function drop() {
    const d=drag.current;
    if(d?.moved){store({...saved,[d.name]:d.position});skipClick.current=true;}
    drag.current=null;
  }
  return <div className="controller-map" role="region" aria-label="State graph">
    <div className="controller-plane" style={{width:Math.max(...nodes.map(n=>positions[n].x))+width+30,
      height:Math.max(...nodes.map(n=>positions[n].y))+height+32}}>
      <svg className="controller-wires" width="100%" height="100%" aria-hidden="true">
        <defs>{["normal","active"].map(v=><marker id={arrow+v} key={v} markerWidth="7" markerHeight="7" refX="6.5" refY="3.5" orient="auto">
          <path d="M0 0 L7 3.5 L0 7 Z" fill={v==="active"?"var(--teal)":"var(--muted)"}/></marker>)}</defs>
        {paths.sort((a,b)=>Number(a.id===edge)-Number(b.id===edge)).map(p=><g key={p.id} className={p.id===edge?"active":p.related?"related":""}>
          <title>{p.id}</title><path className="wire" d={p.d} markerEnd={`url(#${arrow}${p.id===edge?"active":"normal"})`}/>
          <path className="wire-target" d={p.d} onClick={()=>selectEdge(p.id)}/></g>)}
      </svg>
      {nodes.map(name=><button key={name} type="button" aria-label={name==="*"?"Any state":"State "+name}
        aria-pressed={state===name||source===name} title={name==="*"?"Source for transitions from any state":name+" → "+graph.states[name]}
        className={"controller-node"+(name==="*"?" wildcard":"")+(state===name||source===name?" selected":"")}
        style={{left:positions[name].x,top:positions[name].y,width,height}}
        onPointerDown={e=>{
          skipClick.current=false;
          if(source!==null || e.button!==0)return;
          const origin=positions[name];
          drag.current={name,start:{x:e.clientX,y:e.clientY},origin,position:origin,moved:false};
          e.currentTarget.setPointerCapture(e.pointerId);
        }} onPointerMove={move} onPointerUp={drop} onPointerCancel={drop}
        onClick={()=>{if(!skipClick.current)selectState(name);skipClick.current=false;}}
        onKeyDown={e=>{
          if(!e.altKey||!["ArrowUp","ArrowDown","ArrowLeft","ArrowRight"].includes(e.key))return;
          e.preventDefault();e.stopPropagation();
          const p=positions[name];
          store({...saved,[name]:{x:Math.max(4,p.x+(e.key==="ArrowLeft"?-12:e.key==="ArrowRight"?12:0)),
            y:Math.max(24,p.y+(e.key==="ArrowUp"?-12:e.key==="ArrowDown"?12:0))}});
        }}>
        <strong>{name==="*"?"Any state":name}</strong>
        <small>{name==="*"?"Wildcard":(name===graph.initial?"Initial · ":"")+graph.states[name]}</small>
      </button>)}
    </div>
  </div>;
}
