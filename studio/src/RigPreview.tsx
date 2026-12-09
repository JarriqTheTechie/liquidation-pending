import { useEffect, useLayoutEffect, useRef, useState, useMemo } from "react";
import { loadImage, type Rig, type XY } from "./data";
import { PreviewZoomControls, usePreviewZoom } from "./PreviewZoom";
import { boneTransforms, drawRig, posedParts } from "./rig";
import {useHandleDrag} from "./useHandleDrag";

type Props = {
  rig: Rig;
  urls: Record<string, string>;
  clip: string;
  time: number;
  smooth: boolean;
  flipX?: boolean;
  flipY?: boolean;
  part?: string;
  setPivot?: (pivot: XY) => void;
  skeleton?: {bone?:string;select:(id:string)=>void;move:(id:string,delta:XY)=>void};
  stage?: boolean;
};
const compactSize = { width: 480, height: 290, density: 1 };

export function RigPreview({ rig, urls, clip, time, smooth, flipX, flipY, part, setPivot, skeleton, stage }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null),
    region = useRef<HTMLDivElement>(null),
    images = useRef(new Map<string, HTMLImageElement>()),
    [rev, refresh] = useState(0),
    [stageSize, setStageSize] = useState(compactSize),
    [placing, setPlacing] = useState(false);
  const { width, height, density } = stage ? stageSize : compactSize;
  const zoom = usePreviewZoom(canvas, Boolean(stage), !placing);
  const {factor, x, y} = zoom.camera;
  const handles=useHandleDrag<string>((id,delta)=>skeleton?.move(id,delta));
  const showBones=!!skeleton;
  useEffect(()=>setPlacing(false),[part]);
  useLayoutEffect(() => {
    const el = region.current;
    if (!stage || !el) return;
    function resize({ width, height }: Pick<DOMRectReadOnly, "width" | "height">) {
      if (width <= 0 || height <= 0) return;
      const density = el!.ownerDocument.defaultView?.devicePixelRatio ?? 1;
      const pixelWidth = Math.max(1, Math.round(width * density));
      const pixelHeight = Math.max(1, Math.round(height * density));
      setStageSize((size) => size.width === pixelWidth && size.height === pixelHeight && size.density === density
        ? size
        : { width: pixelWidth, height: pixelHeight, density });
    }
    resize(el.getBoundingClientRect());
    const observer = new ResizeObserver(([entry]) => resize(entry.contentRect));
    // The device-pixel box also changes when the window moves to a screen with different scaling.
    observer.observe(el, { box: "device-pixel-content-box" });
    return () => observer.disconnect();
  }, [stage]);
  const names = JSON.stringify([...new Set(rig.parts.map((p) => p.texture))]);
  useEffect(() => {
    let active = true;
    const loaded = new Map<string, HTMLImageElement>();
    Promise.allSettled(
      (JSON.parse(names) as string[]).map(async (name) => {
        if (urls[name]) loaded.set(name, await loadImage(urls[name]));
      }),
    ).then(() => {
      if (active) {
        images.current = loaded;
        refresh((n) => n + 1);
      }
    });
    return () => {
      active = false;
    };
  }, [names, urls]);
  const bounds = useMemo(() => {
    // Fit once to the range of authored keys, keeping the camera stationary during playback.
    const times = new Set([
      0,
      ...Object.values(rig.clips[clip]?.tracks ?? {})
        .flat()
        .map((k) => k.time),
    ]);
    let left = Infinity,
      right = -Infinity,
      top = Infinity,
      bottom = -Infinity;
    function include(x:number,y:number){
      left=Math.min(left,x);right=Math.max(right,x);top=Math.min(top,y);bottom=Math.max(bottom,y);
    }
    for (const at of times) {
      if(showBones){
        const matrix=boneTransforms(rig,clip,at);
        for(const bone of rig.bones){const point=matrix(bone.id);include(point.e,point.f);}
      }
      for (const { part: p, m,positions } of posedParts(rig, clip, at)) {
        for(const v of positions??[{x:0,y:0},{x:0,y:1},{x:1,y:0},{x:1,y:1}]) {
            const q = m.transformPoint({ x: (v.x - p.pivot.x) * p.size.x, y: (v.y - p.pivot.y) * p.size.y });
            include(q.x,q.y);
          }
      }
    }
    return { left, right, top, bottom };
  }, [rig, clip,showBones]);
  const view=useMemo(()=>{
    const {left,right,top,bottom}=bounds;
    if(!Number.isFinite(left))return new DOMMatrix();
    const scale=Math.min(Math.max(1,width-28*density)/Math.max(1,right-left),
      Math.max(1,height-28*density)/Math.max(1,bottom-top))*(stage?factor:1);
    return new DOMMatrix().translate(width/2+(stage?x*density:0),height/2+(stage?y*density:0))
      .scale(flipX?-scale:scale,flipY?-scale:scale).translate(-(left+right)/2,-(top+bottom)/2);
  },[bounds,width,height,density,stage,factor,x,y,flipX,flipY]);
  useEffect(() => {
    const el = canvas.current,
      ctx = el?.getContext("2d");
    if (!el || !ctx) return;
    ctx.resetTransform();
    ctx.clearRect(0, 0, el.width, el.height);
    ctx.setTransform(view);
    ctx.imageSmoothingEnabled = smooth;
    drawRig(ctx, rig, clip, time, images.current,handles.drag);
    if (placing) {
      const selected = posedParts(rig, clip, time).find((v) => v.part.id === part);
      if (selected) {
        const center = view.transformPoint(selected.m.transformPoint({ x: 0, y: 0 }));
        ctx.resetTransform();
        ctx.beginPath();
        ctx.arc(center.x, center.y, 4 * density, 0, 2 * Math.PI);
        ctx.strokeStyle = "white";
        ctx.lineWidth = 2 * density;
        ctx.stroke();
      }
    }
  }, [rig, clip, time, smooth, rev, placing, part, view, density, handles.drag]);
  const bones=boneTransforms(rig,clip,time,handles.drag);
  const joints=skeleton&&<svg className="rig-joints" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-label="Rig skeleton">
    {rig.bones.map(b=>{const m=view.multiply(bones(b.id)),p=b.parent&&view.multiply(bones(b.parent));
      return p&&<line key={b.id} x1={p.e} y1={p.f} x2={m.e} y2={m.f}/>;})}
    {rig.bones.map(b=>{const m=view.multiply(bones(b.id)),parent=b.parent?view.multiply(bones(b.parent)):view;
      return <circle key={b.id} aria-label={"Joint "+b.id} cx={m.e} cy={m.f} r={6*density} data-selected={b.id===skeleton.bone}
        {...handles.bind(b.id,()=>skeleton.select(b.id),parent)}><title>{b.id}</title></circle>;})}
  </svg>;
  const previewCanvas = (
    <canvas
      ref={canvas}
      className="checker"
      width={width}
      height={height}
      aria-label="Cutout rig preview"
      {...(stage ? zoom.bind : {})}
      style={{
        cursor: placing ? "crosshair" : stage && zoom.dragging ? "grabbing" : stage && factor > 1 ? "grab" : "default",
        height: stage ? "100%" : undefined,
      }}
      onClick={(e) => {
        if (!placing || !setPivot || !canvas.current) return;
        const item = posedParts(rig, clip, time).find((v) => v.part.id === part);
        if (!item) return;
        const rect = e.currentTarget.getBoundingClientRect(),
          local = view
            .multiply(item.m)
            .inverse()
            .transformPoint({
              x: ((e.clientX - rect.left) * e.currentTarget.width) / rect.width,
              y: ((e.clientY - rect.top) * e.currentTarget.height) / rect.height,
            });
        const p = {
          x: local.x / item.part.size.x + item.part.pivot.x,
          y: local.y / item.part.size.y + item.part.pivot.y,
        };
        if (Number.isFinite(p.x) && Number.isFinite(p.y)) {
          setPivot(p);
          setPlacing(false);
        }
      }}
    />
  );
  return (
    <div className={stage ? "rig-preview rig-preview-stage" : "rig-preview"}>
      {stage ? <div className="rig-preview-region" ref={region}>
        {previewCanvas}{joints}
        {skeleton&&<span className="rig-edit-mode">Drag joints · {clip?`${clip} at ${time.toFixed(2)} s`:"Rest pose"}</span>}
        <PreviewZoomControls zoom={zoom}/>
      </div> : <div style={{position:"relative"}}>{previewCanvas}{joints}</div>}
      {part && (
        <button onClick={() => setPlacing(!placing)}>
          {placing ? "Cancel pivot placement" : "Place part pivot"}
        </button>
      )}
    </div>
  );
}
