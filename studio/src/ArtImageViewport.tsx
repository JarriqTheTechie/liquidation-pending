import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "./Icon";
import type { Region } from "./data";
import "./art-image-viewport.css";

type View = { scale: number | null; x: number; y: number };
const framed: View = { scale: null, x: 0, y: 0 };
const frameInset = 12;

// Keep enough of the image visible to pick it up again, even after a resize.
function visibleOffset(offset: number, pane: number, image: number) {
  const limit = (pane + image) / 2 - Math.min(24, pane / 2, image / 2);
  return Math.max(-limit, Math.min(limit, offset));
}

type CropTool = { rect: Region; change: (rect: Region) => void };
const clamp = (value:number, min:number, max:number) => Math.max(min,Math.min(max,value));

function CropOverlay({rect,change,width,height,style}:CropTool & {width:number;height:number;style:React.CSSProperties}) {
  const drag=useRef<{pointer:number;mode:string;x:number;y:number;rect:Region} | null>(null);
  const full=rect.width===width && rect.height===height;
  function point(e:React.PointerEvent<HTMLDivElement>) {
    const box=e.currentTarget.getBoundingClientRect();
    return {x:clamp(Math.round((e.clientX-box.left)*width/box.width),0,width),
      y:clamp(Math.round((e.clientY-box.top)*height/box.height),0,height)};
  }
  function update(e:React.PointerEvent<HTMLDivElement>) {
    const start=drag.current;
    if(!start || start.pointer!==e.pointerId)return;
    const p=point(e), r=start.rect, mode=start.mode;
    if(p.x===start.x && p.y===start.y){change(r);return;}
    if(mode==="move"){
      change({...r,x:clamp(r.x+p.x-start.x,0,width-r.width),y:clamp(r.y+p.y-start.y,0,height-r.height)});
      return;
    }
    const west=mode.endsWith("w"), north=mode.startsWith("n");
    const ax=mode==="draw"?start.x:west?r.x+r.width:r.x;
    const ay=mode==="draw"?start.y:north?r.y+r.height:r.y;
    if(mode!=="draw"){
      p.x=clamp((west?r.x:r.x+r.width)+p.x-start.x,0,width);
      p.y=clamp((north?r.y:r.y+r.height)+p.y-start.y,0,height);
    }
    change({x:Math.min(ax,p.x,width-1),y:Math.min(ay,p.y,height-1),
      width:Math.max(1,Math.abs(ax-p.x)),height:Math.max(1,Math.abs(ay-p.y))});
  }
  function cancel() {if(drag.current){change(drag.current.rect);drag.current=null;}}
  return <div className="art-crop-overlay" style={style} tabIndex={-1}
    onPointerDown={e=>{
      if(!e.isPrimary || e.button!==0 || e.shiftKey)return;
      e.stopPropagation();
      const mode=(e.target as HTMLElement).dataset.cropHandle ?? "draw";
      drag.current={pointer:e.pointerId,mode,...point(e),rect};
      e.currentTarget.focus({preventScroll:true});e.currentTarget.setPointerCapture(e.pointerId);
    }} onPointerMove={update} onPointerUp={e=>{update(e);if(drag.current?.pointer===e.pointerId)drag.current=null;}}
    onLostPointerCapture={cancel} onKeyDown={e=>{if(e.key==="Escape" && drag.current){
      e.stopPropagation();e.preventDefault();e.currentTarget.releasePointerCapture(drag.current.pointer);cancel();
    }}}>
    <div className="art-crop-rect" role="group" aria-label="Crop selection" data-crop-handle={full?"draw":"move"}
      style={{left:100*rect.x/width+"%",top:100*rect.y/height+"%",width:100*rect.width/width+"%",height:100*rect.height/height+"%"}}>
      {["nw","ne","sw","se"].map(corner=><i key={corner} data-crop-handle={corner}/>)}
    </div>
  </div>;
}

export function ArtImageViewport({ src, alt, children, fitLabel = "Frame", showDimensions = false, crop }: {
  src?: string; alt: string; children?: ReactNode; fitLabel?: string; showDimensions?: boolean;
  crop?: CropTool;
}) {
  const surface = useRef<HTMLDivElement>(null);
  const drag = useRef<{ pointer: number; startX: number; startY: number; x: number; y: number } | null>(null);
  const [pane, setPane] = useState({ width: 0, height: 0 });
  const [image, setImage] = useState<{ src: string; width: number; height: number; ratio: number }>();
  const [view, setView] = useState(framed);

  useLayoutEffect(() => {
    const node = surface.current!;
    function measure() {
      const width = node.clientWidth, height = node.clientHeight;
      setPane(previous => previous.width === width && previous.height === height ? previous : { width, height });
    }
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const loaded = image?.src === src ? image : undefined;
  const usable = !!loaded?.ratio && pane.width > 0 && pane.height > 0;
  const ratio = loaded?.ratio || 1;
  const fittedWidth = Math.min(Math.max(1, pane.width - 2 * frameInset), Math.max(1, pane.height - 2 * frameInset) * ratio);
  const originalWidth = loaded?.width || 1;
  const fittedScale = fittedWidth / originalWidth;
  const scale = view.scale ?? fittedScale;
  const width = originalWidth * scale, height = width / ratio;
  const x = visibleOffset(view.x, pane.width, width), y = visibleOffset(view.y, pane.height, height);
  const minScale = Math.min(1, fittedScale) / 8, maxScale = Math.max(1, fittedScale) * 16;
  const percent = (scale * 100).toLocaleString(undefined, { maximumFractionDigits: scale < 0.01 ? 2 : 0 });
  const imageStyle = {width,height,transform:`translate(-50%, -50%) translate(${x}px, ${y}px)`};

  function zoomTo(requested: number) {
    const next = Math.max(minScale, Math.min(maxScale, requested));
    const change = next / scale;
    setView({ scale: next, x: visibleOffset(x * change, pane.width, width * change), y: visibleOffset(y * change, pane.height, height * change) });
  }
  function pan(nextX: number, nextY: number) {
    setView({ ...view, x: visibleOffset(nextX, pane.width, width), y: visibleOffset(nextY, pane.height, height) });
  }

  return (
    <div className="art-image-viewport">
      <div className="art-image-surface checker" ref={surface}
        tabIndex={usable ? 0 : undefined} role={usable ? "group" : undefined}
        aria-label={usable ? alt + " preview" : undefined}
        aria-description={usable ? "Use the arrow keys to pan." : undefined}
        title={usable ? crop ? "Drag to crop. Shift-drag to pan." : "Drag or use the arrow keys to pan" : undefined}
        data-pannable={usable || undefined}
        onPointerDown={event => {
          if (!usable || !event.isPrimary || event.button !== 0) return;
          event.currentTarget.setPointerCapture(event.pointerId);
          drag.current = { pointer: event.pointerId, startX: event.clientX, startY: event.clientY, x, y };
        }}
        onPointerMove={event => {
          const start = drag.current;
          if (start?.pointer === event.pointerId) pan(start.x + event.clientX - start.startX, start.y + event.clientY - start.startY);
        }}
        onLostPointerCapture={() => { drag.current = null; }}
        onKeyDown={event => {
          if (!usable || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
          switch (event.key) {
            case "ArrowLeft": pan(x - 24, y); break;
            case "ArrowRight": pan(x + 24, y); break;
            case "ArrowUp": pan(x, y - 24); break;
            case "ArrowDown": pan(x, y + 24); break;
            default: return;
          }
          event.preventDefault();
          event.stopPropagation();
        }}
      >
        {src && <img key={src} src={src} alt={alt} draggable={false}
          style={usable ? imageStyle
            : { visibility: "hidden", width: 1024, height: "auto" }}
          onLoad={event => {
            const node = event.currentTarget;
            // SVGs with only a viewBox can have rounded natural dimensions. The browser
            // lays out height:auto at the exact intrinsic aspect ratio.
            const box = node.getBoundingClientRect();
            const ratio = box.height && box.width ? box.width / box.height : node.naturalWidth / node.naturalHeight;
            setImage({ src, width: node.naturalWidth, height: node.naturalHeight, ratio });
          }}
          onError={() => setImage({ src, width: 0, height: 0, ratio: 0 })}
        />}
        {usable && crop && <CropOverlay {...crop} width={loaded.width} height={loaded.height} style={imageStyle}/>}
        {!src ? children : loaded?.ratio === 0 && <span className="art-empty">Couldn’t display this image.</span>}
      </div>
      {src && <div className="art-view-controls" role="group" aria-label={alt + " view controls"}>
        <div className="art-view-actions">
          <button type="button" disabled={!usable} onClick={() => setView(framed)} title="Fit the whole image in this pane">
            <Icon name="fit" size={14} />{fitLabel}
          </button>
          <button type="button" disabled={!usable} onClick={() => setView({ ...view, x: 0, y: 0 })} title="Center at the current zoom">Center</button>
        </div>
        {showDimensions && usable && <span className="quiet" aria-label="Image dimensions">{loaded.width} × {loaded.height} px</span>}
        <div className="art-view-actions">
          <button type="button" aria-label="Zoom out" title="Zoom out" disabled={!usable || scale <= minScale} onClick={() => zoomTo(scale / 1.25)}><Icon name="minus" size={14} /></button>
          <button type="button" className="art-view-scale" aria-label="Actual size" aria-description={usable ? "Current zoom " + percent + "%" : undefined}
            title="View at actual size (100%)" disabled={!usable} onClick={() => zoomTo(1)}>
            {usable ? percent + "%" : "—"}
          </button>
          <button type="button" aria-label="Zoom in" title="Zoom in" disabled={!usable || scale >= maxScale} onClick={() => zoomTo(scale * 1.25)}><Icon name="plus" size={14} /></button>
        </div>
      </div>}
    </div>
  );
}
