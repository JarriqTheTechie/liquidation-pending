import {useImperativeHandle, useRef, useState, type PointerEvent, type RefObject} from "react";
import type {XY} from "./data";
import type {Frame} from "./storyData";
import type {ViewportTransform} from "./viewportItems";
import {Icon} from "./Icon";
import "./viewport-selection.css";

export type SelectionEntry<T> = {item:T; label:string; bounds:Frame; movable:boolean};
export type GroupTransform = {mode:ViewportTransform; center:XY; delta:XY; degrees:number; scale:number};

export function transformSelectionPoint(point:XY, change:GroupTransform):XY {
  if (change.mode==="move") return {x:point.x+change.delta.x,y:point.y+change.delta.y};
  const radians=change.degrees*Math.PI/180, x=(point.x-change.center.x)*change.scale, y=(point.y-change.center.y)*change.scale;
  return {x:change.center.x+x*Math.cos(radians)-y*Math.sin(radians),y:change.center.y+x*Math.sin(radians)+y*Math.cos(radians)};
}

type Snap = {enabled:boolean; distance:number; angle:number};
const defaults:Snap={enabled:false,distance:8,angle:15};
function readSnap():Snap {
  try {
    const value=JSON.parse(localStorage.getItem("studio.viewport.snap")??"null");
    if (typeof value?.enabled==="boolean" && value.distance>=0.125 && value.distance<=4096 && value.angle>=0.1 && value.angle<=180) return value;
  } catch { /* A profile can have storage disabled. */ }
  return defaults;
}
function rect(a:XY,b:XY):Frame {
  return {x:Math.min(a.x,b.x),y:Math.min(a.y,b.y),width:Math.abs(a.x-b.x),height:Math.abs(a.y-b.y)};
}
function union(frames:Frame[]):Frame {
  const x=Math.min(...frames.map(f=>f.x)), y=Math.min(...frames.map(f=>f.y));
  return {x,y,width:Math.max(...frames.map(f=>f.x+f.width))-x,height:Math.max(...frames.map(f=>f.y+f.height))-y};
}
export type ViewportSelectionAccess<T> = {read:()=>T[]; select:(items:T[])=>void};

type Options<T> = {
  selectionRef?:RefObject<ViewportSelectionAccess<T> | null>;
  enabled:boolean; primary:T|null; keyOf:(item:T)=>string; select:(item:T|null)=>void;
  entries:()=>SelectionEntry<T>[]; hits:(at:XY)=>T[]; toWorld:(event:{clientX:number;clientY:number})=>XY;
  view:XY&{z:number}; transform:ViewportTransform; commit:(items:T[],change:GroupTransform)=>void;
  snapshot:unknown; canCapture?:(at:XY,event:PointerEvent<HTMLCanvasElement>)=>boolean;
};
type Gesture<T> = {pointer:number; start:XY; at:XY; mode:"marquee"|ViewportTransform; frames:SelectionEntry<T>[];
  append:boolean; snapshot:unknown; moved:boolean; change?:GroupTransform};

export function useViewportSelection<T>(options:Options<T>) {
  const {primary,keyOf,view}=options;
  const [extra,setExtra]=useState<string[]>([]), [primaryKey,setPrimaryKey]=useState("");
  const [mode,setMode]=useState<"normal"|"marquee"|"pick">("normal"), [snap,setSnap]=useState(readSnap);
  const [choices,setChoices]=useState<SelectionEntry<T>[]>([]), [chooserAt,setChooserAt]=useState<XY>({x:0,y:0});
  const [,render]=useState(0);
  const gesture=useRef<Gesture<T>|null>(null), snapMenu=useRef<HTMLDivElement>(null);
  const currentKey=primary===null?"":keyOf(primary);
  const keys=primaryKey===currentKey && currentKey ? [...extra,currentKey] : currentKey?[currentKey]:[];
  function selectItems(items:T[]) {
    const last=items.at(-1)??null;
    setExtra(items.slice(0,-1).map(keyOf)); setPrimaryKey(last===null?"":keyOf(last));
    options.select(last);
  }
  useImperativeHandle(options.selectionRef,()=>({
    read:()=>primary===null ? [] : !options.enabled || keys.length===1 ? [primary] :
      [...options.entries().filter(entry=>extra.includes(keyOf(entry.item))).map(entry=>entry.item),primary],
    select:selectItems,
  }));
  function updateSnap(value:Snap) {
    setSnap(value);
    try {localStorage.setItem("studio.viewport.snap",JSON.stringify(value));} catch { /* Storage is optional. */ }
  }
  const step=(value:number,unit:number)=>Math.round(value/unit)*unit;
  const snapAngle=(value:number,force=false)=>snap.enabled||force?step(value,snap.angle):value;
  const snapPoint=(point:XY):XY=>snap.enabled?{x:step(point.x,snap.distance),y:step(point.y,snap.distance)}:point;
  function down(e:PointerEvent<HTMLCanvasElement>) {
    if (!options.enabled || e.button!==0 || e.altKey || gesture.current) return;
    const at=options.toWorld(e);
    if (mode==="normal" && options.canCapture && !options.canCapture(at,e)) return;
    const entries=options.entries(), hits=options.hits(at), target=hits[0];
    const chosen=entries.filter(entry=>keys.includes(keyOf(entry.item)));
    const selected=target!==undefined && keys.includes(keyOf(target));
    if (mode==="pick") {
      e.stopPropagation(); setMode("normal");
      const under=hits.map(hit=>entries.find(ent=>keyOf(ent.item)===keyOf(hit))).filter((ent):ent is SelectionEntry<T>=>ent!==undefined);
      if(under.length===1) selectItems([under[0].item]);
      else {setChoices(under);setChooserAt(at);}
      return;
    }
    if(mode==="normal" && e.shiftKey && target!==undefined) {
      e.stopPropagation(); const rest=chosen.filter(entry=>keyOf(entry.item)!==keyOf(target)).map(entry=>entry.item);
      selectItems(selected?rest:[...rest,target]);return;
    }
    const marquee=mode==="marquee" || target===undefined;
    if (!marquee && (!selected || chosen.length<2 || chosen.some(entry=>!entry.movable))) {
      setExtra([]); return;
    }
    e.stopPropagation();e.currentTarget.focus();e.currentTarget.setPointerCapture(e.pointerId);
    gesture.current={pointer:e.pointerId,start:at,at,mode:marquee?"marquee":options.transform,frames:chosen,append:e.shiftKey,snapshot:options.snapshot,moved:false};
    setChoices([]);render(n=>n+1);
  }
  function move(e:PointerEvent<HTMLCanvasElement>) {
    const drag=gesture.current;
    if(!drag || drag.pointer!==e.pointerId) return;
    e.stopPropagation(); drag.at=options.toWorld(e);
    const dx=drag.at.x-drag.start.x,dy=drag.at.y-drag.start.y;
    drag.moved ||= Math.hypot(dx,dy)*view.z>=3;
    if(drag.moved && drag.mode!=="marquee") {
      const box=union(drag.frames.map(row=>row.bounds)), center={x:box.x+box.width/2,y:box.y+box.height/2};
      const origin={x:drag.start.x-center.x,y:drag.start.y-center.y},end={x:drag.at.x-center.x,y:drag.at.y-center.y};
      const angle=(Math.atan2(end.y,end.x)-Math.atan2(origin.y,origin.x))*180/Math.PI;
      const anchor=snapPoint({x:box.x+dx,y:box.y+dy});
      drag.change={mode:drag.mode,center,delta:{x:anchor.x-box.x,y:anchor.y-box.y},degrees:drag.mode==="rotate"?snapAngle(angle,e.shiftKey):0,
        scale:drag.mode==="scale"?Math.max(.01,Math.hypot(end.x,end.y)/Math.max(.001,Math.hypot(origin.x,origin.y))):1};
    }
    render(n=>n+1);
  }
  function finish(e:PointerEvent<HTMLCanvasElement>,cancel:boolean) {
    const drag=gesture.current;
    if(!drag || e.pointerId!==drag.pointer) return;
    e.stopPropagation(); gesture.current=null;
    if(!cancel && options.snapshot===drag.snapshot) {
      if(drag.mode==="marquee") {
        const area=rect(drag.start,drag.at);
        const found=drag.moved?options.entries().filter(({bounds:b})=>b.x>=area.x && b.y>=area.y &&
          b.x+b.width<=area.x+area.width && b.y+b.height<=area.y+area.height).map(row=>row.item):[];
        const included=new Map((drag.append?drag.frames:[]).map(row=>[keyOf(row.item),row.item]));
        found.forEach(item=>included.set(keyOf(item),item));selectItems([...included.values()]);
      } else if(drag.change) options.commit(drag.frames.map(row=>row.item),drag.change);
    }
    render(n=>n+1);
  }
  function cancel() {
    gesture.current=null;setChoices([]);setMode("normal");render(n=>n+1);
  }
  const drag=gesture.current;
  const style=(b:Frame)=>({left:view.x+b.x*view.z,top:view.y+b.y*view.z,width:b.width*view.z,height:b.height*view.z});
  const selected=options.enabled && keys.length>1?options.entries().filter(row=>keys.includes(keyOf(row.item))):[];
  const toolbar=<span className="viewport-select-tools">
    <button type="button" aria-label="Marquee select" title="Marquee select · Shift adds to selection" aria-pressed={mode==="marquee"}
      onClick={()=>{setChoices([]);setMode(mode==="marquee"?"normal":"marquee");}}><Icon name="rectangle" size={14}/></button>
    <button type="button" aria-label="Choose under cursor" title="Choose an overlapping item" aria-pressed={mode==="pick"}
      onClick={()=>{setChoices([]);setMode(mode==="pick"?"normal":"pick");}}><Icon name="layers" size={14}/></button>
    <button type="button" className="scene-text-button" aria-label="Snapping settings" title="Snapping settings" aria-haspopup="dialog" onClick={e=>{
      const menu=snapMenu.current;if(!menu)return;
      if(menu.matches(":popover-open")){menu.hidePopover();return;}
      const b=e.currentTarget.getBoundingClientRect();menu.style.left=Math.max(2,Math.min(b.left,innerWidth-168))+"px";
      menu.style.top=Math.min(b.bottom+2,innerHeight-150)+"px";menu.showPopover();
    }}>Snap{snap.enabled?" ✓":""}</button>
      <div popover="auto" role="dialog" aria-label="Snapping settings" ref={snapMenu} className="viewport-snap-settings"><label><input type="checkbox" checked={snap.enabled} onChange={e=>updateSnap({...snap,enabled:e.target.checked})}/>Enable snapping</label>
        <label>Move (px)<input type="number" aria-label="Movement snap in pixels" min={.125} max={4096} step="any" defaultValue={snap.distance}
          onBlur={e=>{const v=e.currentTarget.valueAsNumber;if(v>=.125 && v<=4096)updateSnap({...snap,distance:v});else e.currentTarget.value=String(snap.distance);}}/></label>
        <label>Rotate (°)<input type="number" aria-label="Rotation snap in degrees" min={.1} max={180} step="any" defaultValue={snap.angle}
          onBlur={e=>{const v=e.currentTarget.valueAsNumber;if(v>=.1 && v<=180)updateSnap({...snap,angle:v});else e.currentTarget.value=String(snap.angle);}}/></label>
        <button type="button" className="scene-text-button" onClick={()=>snapMenu.current?.hidePopover()}>Done</button></div></span>;
  const overlay=options.enabled?<div className="viewport-selection-overlay">
    {selected.map(row=>{
      const b=row.bounds, change=drag?.change;
      const center={x:b.x+b.width/2,y:b.y+b.height/2},c=change?transformSelectionPoint(center,change):center;
      const w=b.width*(change?.scale??1),h=b.height*(change?.scale??1);
      return <span key={keyOf(row.item)} className="viewport-selection-box" style={{...style({x:c.x-w/2,y:c.y-h/2,width:w,height:h}),transform:change?.degrees?`rotate(${change.degrees}deg)`:undefined}}/>;
    })}
    {drag?.mode==="marquee"&&drag.moved&&<span className="viewport-marquee" style={style(rect(drag.start,drag.at))}/>}
    {selected.length>1&&<span className="viewport-count" role="status">{selected.length} selected</span>}
    {choices.length>0&&<div className="viewport-pick-list" role="group" aria-label="Items under cursor" style={{left:`clamp(0px,${view.x+chooserAt.x*view.z}px, calc(100% - 165px))`,top:`clamp(0px,${view.y+chooserAt.y*view.z}px, calc(100% - 100px))`}}>
      {choices.map(row=><button key={keyOf(row.item)} onClick={()=>{selectItems([row.item]);setChoices([]);}}>{row.label}</button>)}
      <button onClick={()=>setChoices([])}>Cancel</button></div>}
  </div>:null;
  return {snapAngle,snapPoint,toolbar,overlay,cancel,canvasProps:{onPointerDownCapture:down,onPointerMoveCapture:move,
    onPointerUpCapture:(e:PointerEvent<HTMLCanvasElement>)=>finish(e,false),onPointerCancelCapture:(e:PointerEvent<HTMLCanvasElement>)=>finish(e,true),
    onLostPointerCaptureCapture:(e:PointerEvent<HTMLCanvasElement>)=>finish(e,true),
    onKeyDownCapture:(e:React.KeyboardEvent<HTMLCanvasElement>)=>{if(e.key==="Escape"&&(drag||choices.length||mode!=="normal")){e.stopPropagation();e.preventDefault();cancel();}}}};
}
