import {createContext,useContext,useLayoutEffect,useRef,useState,type PointerEvent,type ReactNode} from "react";
import type {XY} from "./data";
import type {CanvasView} from "./StudioViewport";
import {meshFromOutline} from "./polygonArt";

type Rect=XY&{width:number;height:number};
type Request=
  | {kind:"region";points:XY[];apply:(points:XY[])=>void}
  | {kind:"stamp";grid:DOMMatrix;columns:number;rows:number;apply:(cells:Rect)=>void};
type Session=Request&{owner:symbol};
const Drawing=createContext<{session:Session|null;set:React.Dispatch<React.SetStateAction<Session|null>>}>({session:null,set:()=>{}});

export function MapDrawingProvider({location,children}:{location:string;children:ReactNode}){
  const [session,set]=useState<Session|null>(null);
  useLayoutEffect(()=>set(null),[location]);
  return <Drawing.Provider value={{session,set}}>{children}</Drawing.Provider>;
}

export function useMapDrawing(source:unknown){
  const {set}=useContext(Drawing),owner=useRef(Symbol()).current;
  useLayoutEffect(()=>()=>set(current=>current?.owner===owner?null:current),[source,owner,set]);
  return (request:Request)=>set({...request,owner});
}

export function MapDrawingSurface({view}:{view:CanvasView}){
  const {session,set}=useContext(Drawing);
  return session && <DrawingSurface session={session} view={view} close={()=>set(null)}/>;
}

function DrawingSurface({session,view,close}:{session:Session;view:CanvasView;close:()=>void}){
  const [points,setPoints]=useState<XY[]>([]),[cells,setCells]=useState<Rect|null>(null),[issue,setIssue]=useState("");
  const svg=useRef<SVGSVGElement>(null),drag=useRef<{id:number;start:XY;index:number;before:XY[]}|null>(null);
  useLayoutEffect(()=>{
    setPoints(session.kind==="region"?session.points:[]);setCells(null);setIssue("");drag.current=null;
    svg.current?.focus({preventScroll:true});
  },[session]);
  useLayoutEffect(()=>{
    window.addEventListener("studio-dismiss-overlay",close);
    return ()=>window.removeEventListener("studio-dismiss-overlay",close);
  },[close]);
  function position(e:PointerEvent<SVGSVGElement>){
    const b=e.currentTarget.getBoundingClientRect();
    return {x:(e.clientX-b.left-view.x)/view.z,y:(e.clientY-b.top-view.y)/view.z};
  }
  function cellRect(start:XY,end:XY):Rect{
    return {x:Math.min(start.x,end.x),y:Math.min(start.y,end.y),width:Math.abs(start.x-end.x)+1,height:Math.abs(start.y-end.y)+1};
  }
  function cell(point:XY,clamp:boolean){
    if(session.kind!=="stamp")return;
    const p=session.grid.inverse().transformPoint(point);
    const x=Math.floor(p.x),y=Math.floor(p.y);
    if(!Number.isFinite(x+y)||!clamp&&(x<0||y<0||x>=session.columns||y>=session.rows))return;
    return {x:Math.max(0,Math.min(x,session.columns-1)),y:Math.max(0,Math.min(y,session.rows-1))};
  }
  function down(e:PointerEvent<SVGSVGElement>){
    if(e.button!==0||drag.current)return;
    const at=position(e);
    let index=-1,start=at;
    if(session.kind==="region"){
      index=points.findIndex(p=>Math.hypot(p.x-at.x,p.y-at.y)*view.z<=7);
      if(index<0){index=points.length;setPoints([...points,{x:Math.round(at.x),y:Math.round(at.y)}]);}
      setIssue("");
    }else{
      const hit=cell(at,false);if(!hit)return;
      start=hit;setCells(cellRect(hit,hit));
    }
    drag.current={id:e.pointerId,start,index,before:points};e.currentTarget.setPointerCapture(e.pointerId);
  }
  function track(e:PointerEvent<SVGSVGElement>,finish=false){
    const d=drag.current;if(!d||d.id!==e.pointerId)return;
    const at=position(e);
    if(session.kind==="stamp"){
      const end=cell(at,true);if(!end)return;
      const rect=cellRect(d.start,end);setCells(rect);
      if(finish){session.apply(rect);close();}
    }else{
      const origin=d.before[d.index];
      const next=origin && at.x===d.start.x && at.y===d.start.y ? origin :
        {x:Math.round((origin?.x??d.start.x)+at.x-d.start.x),y:Math.round((origin?.y??d.start.y)+at.y-d.start.y)};
      setPoints(current=>current.map((p,i)=>i===d.index?next:p));
    }
    if(finish)drag.current=null;
  }
  function cancelDrag(){const d=drag.current;if(d){setPoints(d.before);setCells(null);drag.current=null;}}
  function finishRegion(){
    if(session.kind!=="region"||points.length<3)return;
    try{meshFromOutline(points);}catch(error){setIssue((error as Error).message);return;}
    session.apply(points);close();
  }
  return <>
    <svg ref={svg} className="map-drawing-surface" data-studio-overlay="map-drawing" role="application" aria-label={session.kind==="stamp"?"Stamp selection":"Walkable region drawing"}
      tabIndex={0} onPointerDown={down} onPointerMove={e=>track(e)} onPointerUp={e=>track(e,true)}
      onPointerCancel={cancelDrag} onLostPointerCapture={cancelDrag} onKeyDown={e=>{
        if(e.key==="Escape"||e.key==="Enter"){e.preventDefault();e.stopPropagation();if(e.key==="Escape")close();else finishRegion();}
      }}>
      <g transform={`translate(${view.x} ${view.y}) scale(${view.z})`} fill="rgba(50,200,154,.28)" stroke="#92ffe5">
        {session.kind==="stamp" && cells && <rect {...cells} transform={session.grid.toString()} vectorEffect="non-scaling-stroke" strokeWidth={2}/>}
        {session.kind==="region" && <><polygon points={points.map(p=>p.x+","+p.y).join(" ")} strokeWidth={2/view.z}/>
          {points.map((p,i)=><circle key={i} cx={p.x} cy={p.y} r={4/view.z} fill="#173c39" strokeWidth={2/view.z}/>)}</>}
      </g>
    </svg>
    <div className="map-drawing-actions"><span role="status">{issue || (session.kind==="stamp"?"Drag across the tiles to capture.":"Click corners in order. Drag a corner to adjust.")}</span>
      {session.kind==="region" && <button disabled={points.length<3} onClick={finishRegion}>Finish region</button>}
      <button onClick={close}>Cancel</button></div>
  </>;
}
