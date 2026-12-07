import {useEffect, useLayoutEffect, useRef, useState, type ComponentPropsWithRef, type PointerEvent, type RefObject} from "react";
import {createRoot} from "react-dom/client";
import {flushSync} from "react-dom";
import type {XY} from "./data";
import {Icon} from "./Icon";
import {VIEWPORT_ASSET_TYPE} from "./viewportItems";

export type CanvasView = XY & {z:number};
export type ViewportSize = {w:number;h:number};
type CanvasRef = RefObject<HTMLCanvasElement|null>;

// The editor can switch document adapters while keeping the canvas, its backing
// store and its React event root alive. The active dock provides its dimensions.
function createSurface(){
  const parking=document.createElement("div"), host=document.createElement("div");
  parking.hidden=true;
  host.style.display="contents";
  document.body.append(parking);
  parking.append(host);
  const root=createRoot(host);
  flushSync(()=>root.render(<canvas/>));
  return {parking,host,root,canvas:host.querySelector("canvas")!};
}
let shared:ReturnType<typeof createSurface>;
export function initializeViewport(){shared??=createSurface();}

export function useViewportSize(canvas:CanvasRef) {
  const [size,setSize]=useState<ViewportSize>({w:0,h:0});
  useLayoutEffect(()=>{
    const node=canvas.current;
    if (!node) return;
    const observer=new ResizeObserver(([entry])=>{
      const {width:w,height:h}=entry.contentRect;
      setSize(previous=>previous.w===w && previous.h===h ? previous : {w,h});
    });
    observer.observe(node);
    return ()=>observer.disconnect();
  },[canvas]);
  return size;
}

export function viewportPoint(canvas:HTMLCanvasElement,view:CanvasView,event:{clientX:number;clientY:number}):XY {
  const rect=canvas.getBoundingClientRect();
  return {x:(event.clientX-rect.left-view.x)/view.z,y:(event.clientY-rect.top-view.y)/view.z};
}

export function viewportZoom(view:CanvasView,z:number,anchor:XY):CanvasView {
  return {x:anchor.x-(anchor.x-view.x)*z/view.z,y:anchor.y-(anchor.y-view.y)*z/view.z,z};
}

export function beginViewportFrame(canvas:HTMLCanvasElement,size:ViewportSize,view:CanvasView) {
  const ctx=canvas.getContext("2d");
  if (!ctx||!size.w||!size.h) return null;
  const dpr=canvas.ownerDocument.defaultView?.devicePixelRatio||1;
  const w=Math.max(1,Math.round(size.w*dpr)),h=Math.max(1,Math.round(size.h*dpr));
  if(canvas.width!==w) canvas.width=w;
  if(canvas.height!==h) canvas.height=h;
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,size.w,size.h);
  ctx.translate(view.x,view.y);
  ctx.scale(view.z,view.z);
  return ctx;
}

type Props=Omit<ComponentPropsWithRef<"canvas">,"ref"> & {
  independent?:boolean; ref:CanvasRef; view:CanvasView; onView:(view:CanvasView)=>void;
  shouldPan:(event:PointerEvent<HTMLCanvasElement>)=>boolean;
  onAssetDrop?:(file:string,point:XY)=>void;
  zoomRange?:[number,number];
};

export function StudioViewport({independent,ref,view,onView,shouldPan,onAssetDrop,zoomRange=[.08,20],
  onPointerDown,onPointerMove,onPointerUp,onPointerCancel,onLostPointerCapture,...props}:Props) {
  const slot=useRef<HTMLDivElement>(null);
  const pan=useRef<{id:number;dx:number;dy:number}|null>(null);
  useLayoutEffect(()=>{
    if(independent)return;
    const active=slot.current!;
    active.append(shared.host);
    ref.current=shared.canvas;
    return ()=>{
      ref.current=null;
      if(shared.host.parentElement===active)shared.parking.append(shared.host);
    };
  },[ref,independent]);
  useEffect(()=>{
    const node=ref.current;
    if(!node)return;
    function wheel(event:WheelEvent) {
      event.preventDefault();
      if(event.ctrlKey||event.metaKey){
        const rect=node!.getBoundingClientRect();
        const z=Math.max(zoomRange[0],Math.min(zoomRange[1],view.z*Math.exp(-event.deltaY*.009)));
        onView(viewportZoom(view,z,{x:event.clientX-rect.left,y:event.clientY-rect.top}));
      } else {
        onView({...view,x:view.x-(event.shiftKey?event.deltaY:event.deltaX),y:view.y-(event.shiftKey?0:event.deltaY)});
      }
    }
    node.addEventListener("wheel",wheel,{passive:false});
    return ()=>node.removeEventListener("wheel",wheel);
  },[ref,view,onView,zoomRange]);
  function finish(event:PointerEvent<HTMLCanvasElement>,fallback?:Props["onPointerUp"]) {
    if(pan.current?.id===event.pointerId){pan.current=null;return;}
    fallback?.(event);
  }
  const surface=<canvas ref={independent?ref:undefined} {...props} data-studio-viewport="2d" data-view-x={view.x} data-view-y={view.y} data-view-zoom={view.z} tabIndex={0}
    onPointerDown={event=>{
      if(event.button!==0&&event.button!==1)return;
      event.currentTarget.focus({preventScroll:true});
      if(event.button===1||event.altKey||shouldPan(event)){
        event.preventDefault();
        pan.current={id:event.pointerId,dx:event.clientX-view.x,dy:event.clientY-view.y};
        event.currentTarget.setPointerCapture(event.pointerId);
      }else onPointerDown?.(event);
    }}
    onPointerMove={event=>{
      const p=pan.current;
      if(p?.id===event.pointerId)onView({...view,x:event.clientX-p.dx,y:event.clientY-p.dy});
      else onPointerMove?.(event);
    }}
    onPointerUp={event=>finish(event,onPointerUp)} onPointerCancel={event=>finish(event,onPointerCancel)}
    onLostPointerCapture={event=>finish(event,onLostPointerCapture)}
    onDragOver={event=>{if(onAssetDrop&&event.dataTransfer.types.includes(VIEWPORT_ASSET_TYPE)){event.preventDefault();event.dataTransfer.dropEffect="copy";}}}
    onDrop={event=>{const file=event.dataTransfer.getData(VIEWPORT_ASSET_TYPE);if(file&&onAssetDrop){event.preventDefault();onAssetDrop(file,viewportPoint(event.currentTarget,view,event));}}}/>;
  useLayoutEffect(()=>{if(!independent)shared.root.render(surface);});
  if(independent)return surface;
  return <div ref={slot} style={{display:"contents"}}/>;
}

export function ViewportTools({select,pan,add,selected,panning,adding,disableAdd=false,className=""}:{
  select:()=>void;pan:()=>void;add:()=>void;selected:boolean;panning:boolean;adding?:boolean;disableAdd?:boolean;className?:string;
}) {
  return <div className={"scene-tool-group "+className} role="group" aria-label="Scene tools">
    <button type="button" className="scene-text-button" title="Select and move (V)" aria-pressed={selected} onClick={select}><Icon name="select"/>Select</button>
    <button type="button" className="scene-text-button" title="Pan (H)" aria-pressed={panning} onClick={pan}><Icon name="pan"/>Pan</button>
    <button type="button" className="scene-text-button" title="Add to scene" aria-haspopup={adding===undefined?"dialog":undefined}
      aria-pressed={adding} disabled={disableAdd} onClick={add}><Icon name="plus"/>Add</button>
  </div>;
}

export function ViewportNavigation({zoom,changeZoom,frame,frameName="Frame scene",selection,frameSelection,cursor}:{
  zoom:number;changeZoom:(factor:number)=>void;frame:()=>void;frameName?:string;
  selection?:boolean;frameSelection?:()=>void;cursor?:XY;
}) {
  return <div className="canvas-status" role="group" aria-label="Viewport navigation">
    {cursor&&<span className="mono">{Math.floor(cursor.x)}, {Math.floor(cursor.y)} px</span>}
    <span className="grow"/>
    <button title="Zoom out" aria-label="Zoom out" onClick={()=>changeZoom(1/1.25)}><Icon name="minus" size={13}/></button>
    <span className="mono">{Math.round(zoom*100)}%</span>
    <button title="Zoom in" aria-label="Zoom in" onClick={()=>changeZoom(1.25)}><Icon name="plus" size={13}/></button>
    <button title={frameName} aria-label={frameName} onClick={frame}><Icon name="fit" size={13}/></button>
    {frameSelection&&<button title="Frame selection" aria-label="Frame selection" disabled={!selection} onClick={frameSelection}><Icon name="select" size={13}/></button>}
  </div>;
}
