import {useCallback, useEffect, useRef, useState, type PointerEvent, type RefObject} from "react";
import type {XY} from "./data";
import {Icon} from "./Icon";

const minimum = .25;
const maximum = 8;
const step = 1.25;
const fitted = {factor: 1, x: 0, y: 0};

export function usePreviewZoom(canvas: RefObject<HTMLCanvasElement | null>, enabled: boolean, allowPrimaryPan = true) {
  const [camera, setCamera] = useState(fitted);
  const [dragging, setDragging] = useState(false);
  const pointer = useRef<(XY & {id: number}) | null>(null);
  const zoomBy = useCallback((multiplier: number, anchor: XY = fitted) => {
    setCamera(old => {
      const factor = Math.max(minimum, Math.min(maximum, old.factor * multiplier));
      if (factor === old.factor) return old;
      if (factor <= 1) return {factor, x: 0, y: 0};
      const ratio = factor / old.factor;
      return {factor, x: anchor.x + (old.x - anchor.x) * ratio, y: anchor.y + (old.y - anchor.y) * ratio};
    });
  }, []);
  useEffect(() => {
    const element = canvas.current;
    if (!enabled || !element) return;
    const wheel = (event: WheelEvent) => {
      if (!event.ctrlKey && !event.metaKey) return;
      event.preventDefault();
      const rect = element.getBoundingClientRect();
      const scale = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? rect.height : 1;
      zoomBy(Math.exp(-event.deltaY * scale * .006), {
        x: event.clientX - rect.left - rect.width / 2,
        y: event.clientY - rect.top - rect.height / 2,
      });
    };
    element.addEventListener("wheel", wheel, {passive: false});
    return () => element.removeEventListener("wheel", wheel);
  }, [canvas, enabled, zoomBy]);

  function onPointerDown(event: PointerEvent<HTMLCanvasElement>) {
    if (!enabled || camera.factor <= 1 || pointer.current ||
        (event.button !== 1 && !(event.button === 0 && allowPrimaryPan))) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    pointer.current = {id: event.pointerId, x: event.clientX, y: event.clientY};
    setDragging(true);
  }
  function onPointerMove(event: PointerEvent<HTMLCanvasElement>) {
    const start = pointer.current;
    if (!start || start.id !== event.pointerId) return;
    const x = event.clientX, y = event.clientY;
    pointer.current = {id: start.id, x, y};
    setCamera(old => ({...old, x: old.x + x - start.x, y: old.y + y - start.y}));
  }
  function endDrag(event: PointerEvent<HTMLCanvasElement>) {
    if (pointer.current?.id !== event.pointerId) return;
    pointer.current = null;
    setDragging(false);
  }
  return {
    camera, dragging, zoomBy,
    fit: () => setCamera(fitted),
    bind: {onPointerDown, onPointerMove, onPointerUp: endDrag, onPointerCancel: endDrag, onLostPointerCapture: endDrag},
  };
}

export function PreviewZoomControls({zoom}: {zoom: ReturnType<typeof usePreviewZoom>}) {
  return <div className="animation-preview-zoom" role="group" aria-label="Preview zoom">
    <button type="button" className="iconbtn" aria-label="Zoom out" title="Zoom out"
      disabled={zoom.camera.factor <= minimum} onClick={() => zoom.zoomBy(1 / step)}>
      <Icon name="minus" size={14}/>
    </button>
    <output aria-label="Preview zoom level" aria-live="off" title="Zoom relative to fitted size">
      {Math.round(100 * zoom.camera.factor)}%
    </output>
    <button type="button" className="iconbtn" aria-label="Zoom in" title="Zoom in"
      disabled={zoom.camera.factor >= maximum} onClick={() => zoom.zoomBy(step)}>
      <Icon name="plus" size={14}/>
    </button>
    <button type="button" className="iconbtn" aria-label="Fit preview" title="Fit and center artwork" onClick={zoom.fit}>
      <Icon name="fit" size={14}/>
    </button>
  </div>;
}
