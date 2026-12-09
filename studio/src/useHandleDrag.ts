import {useRef, useState, type PointerEvent, type KeyboardEvent} from "react";
import type {XY} from "./data";

// Measure displacement in the shape's local axes, even when the preview is zoomed or mirrored.
export function useHandleDrag<T>(commit:(item:T,delta:XY)=>void) {
  const start=useRef<{item:T; pointer:number; x:number; y:number; inverse:DOMMatrix}|null>(null);
  const [drag,setDrag]=useState<{item:T;delta:XY}|null>(null);
  function cancel(){start.current=null;setDrag(null);}
  function displacement(event:PointerEvent<SVGGraphicsElement>) {
    const origin=start.current;
    if (!origin || origin.pointer!==event.pointerId) return;
    const dx=event.clientX-origin.x,dy=event.clientY-origin.y,m=origin.inverse;
    return {x:m.a*dx+m.c*dy,y:m.b*dx+m.d*dy};
  }
  function bind(item:T,select?:()=>void,axes?:DOMMatrix) {
    return {
      tabIndex:-1,
      onPointerDown(event:PointerEvent<SVGGraphicsElement>){
        if(event.button!==0 || start.current)return;
        const screen=event.currentTarget.getScreenCTM();
        if(!screen)return;
        const inverse=(axes?DOMMatrix.fromMatrix(screen).multiply(axes):screen).inverse();
        if(!Number.isFinite(inverse.a))return;
        select?.();
        event.preventDefault();event.currentTarget.focus({preventScroll:true});
        event.currentTarget.setPointerCapture(event.pointerId);
        start.current={item,pointer:event.pointerId,x:event.clientX,y:event.clientY,inverse};
      },
      onPointerMove(event:PointerEvent<SVGGraphicsElement>){
        const delta=displacement(event);
        if(delta && start.current)setDrag({item:start.current.item,delta});
      },
      onPointerUp(event:PointerEvent<SVGGraphicsElement>){
        const delta=displacement(event);
        if(!delta || !start.current)return;
        const item=start.current.item;
        cancel();
        if(delta.x||delta.y)commit(item,delta);
      },
      onKeyDown(event:KeyboardEvent<SVGGraphicsElement>){if(start.current && event.key==="Escape"){event.stopPropagation();cancel();}},
      onPointerCancel:cancel,onLostPointerCapture:cancel,
    };
  }
  return {drag,bind};
}
