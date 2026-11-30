import { useEffect, useRef, useState } from "react";
import {
  clone, smooth, uid,
  createObject,
  loadImage,
  transform,
  type Level,
  type Obj,
  type Project,
  type Tool,
  type XY,
} from "./data";
import type {AnimationPreview} from "./RigPanel";
import {drawRegion} from "./atlas";
import {drawRig} from "./rig";
import { Icon } from "./Icon";
import type { Frame, StoryRoom } from "./storyData";
import {playerLayer, type Placement} from "./scenePaths";

const colors: Record<string, string> = {
  spawn: "#94e5ba",
  solid: "#dbc49e",
  oneway: "#d2bdff",
  goal: "#ffd978",
  chime: "#ffd978",
  hazard: "#ff9b87",
  zone: "#83c6ae",
  switch: "#a9a4d1",
  plate: "#98b2d9",
  beetle: "#f9b185",
  checkpoint: "#77cbe5",
  lift: "#8cf5d3",
  door: "#98dbfc",
  arrival: "#f6d480",
  pickup: "#f8cc92",
};
const starterSheets: Record<string, { width: number; height: number; frameWidth: number }> = {
  chime: { width: 64, height: 24, frameWidth: 16 },
  beetle: { width: 48, height: 16, frameWidth: 24 },
  hazard: { width: 64, height: 32, frameWidth: 32 },
};
function bounds(o: Obj) {
  const w =
      o.width ?? (o.kind === "goal" ? 64 : o.kind === "checkpoint" ? 16 : o.kind === "beetle" ? 24 : 20),
    h = o.height ?? (o.kind === "goal" ? 96 : o.kind === "checkpoint" ? 50 : o.kind === "spawn" ? 32 : 24);
  if (["solid", "oneway", "hazard", "lift", "door"].includes(o.kind)) return [o.x, o.y, w, h];
  return [o.x - w / 2, o.y - (["goal", "checkpoint"].includes(o.kind) ? h : h / 2), w, h];
}
type Props = {
  doc: Level;
  project: Project;
  layer: number;
  hidden: Set<number>;
  tool: Tool;
  tools?: Tool[];
  build?: boolean;
  tile: number;
  kind: string;
  selected: string;
  previewLift: string;
  animationPreview?:AnimationPreview|null;
  onSelect: (id: string) => void;
  onCommit: (level: Level) => void;
  onTool: (t: Tool) => void;
  message: (s: string) => void;
  storyRoom?: StoryRoom;
  sceneIds?:string[];
  storyPlacement?:Placement|null;
  crossingPreview?:string;
  onStoryPlace?: (pos:XY)=>void;
};
type Drag = {
  base: Level;
  draft: Level;
  start: XY;
  last: XY;
  type: Tool;
  changed: boolean;
  id?: string;
  view?: XY;
};
export function MapCanvas(p: Props) {
  const wrapper = useRef<HTMLDivElement>(null),
    canvas = useRef<HTMLCanvasElement>(null),
    images = useRef(new Map<string, HTMLImageElement>()),
    drag = useRef<Drag | null>(null);
  const [previewSeconds, setPreviewSeconds] = useState(0);
  useEffect(() => {
    setPreviewSeconds(0);
    if (!p.previewLift&&!p.crossingPreview) return;
    let request = 0,
      last = 0;
    const start = performance.now();
    const animate = (now: number) => {
      if (now - last >= 1000 / 30) {
        setPreviewSeconds((now - start) / 1000);
        last = now;
      }
      request = requestAnimationFrame(animate);
    };
    request = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(request);
  }, [p.previewLift,p.crossingPreview]);
  const [imageTick, tick] = useState(0),
    [rev, refresh] = useState(0),
    [dim, setDim] = useState({ w: 640, h: 390 });
  const [view, setView] = useState({ x: 12, y: 12, z: 1 }),
    [grid, setGrid] = useState(true),
    [guides, setGuides] = useState(true),
    [cursor, setCursor] = useState<XY>({ x: 0, y: 0 });
  const candidate=p.storyPlacement?.kind==="crossing"&&p.storyPlacement.near?cursor:null;
  const frameView = (full = false) => {
    const z = Math.max(
      0.08,
      Math.min(
        (dim.w - 38) / (full ? p.doc.width : Math.min(p.doc.width, 512)),
        (dim.h - 48) / (full ? p.doc.height : Math.min(p.doc.height, 320)),
        3,
      ),
    );
    setView({
      x: full ? (dim.w - p.doc.width * z) / 2 : 20,
      y: full ? (dim.h - p.doc.height * z) / 2 : 18,
      z,
    });
  };
  useEffect(() => {
    if (!wrapper.current) return;
    const obs = new ResizeObserver(([entry]) =>
      setDim({ w: entry.contentRect.width, h: entry.contentRect.height }),
    );
    obs.observe(wrapper.current);
    return () => obs.disconnect();
  }, []);
  useEffect(() => {
    drag.current = null;
    frameView();
  }, [p.doc.id, dim.w, dim.h]);
  useEffect(() => {
    let active = true;
    const cache = new Map<string, HTMLImageElement>();
    images.current = cache;
    Promise.allSettled(
      Object.entries(p.project.assetURLs).map(async ([path, url]) => {
        cache.set(path, await loadImage(url));
      }),
    ).then(() => {
      if (active) tick((x) => x + 1);
    });
    return () => {
      active = false;
    };
  }, [p.project.assetURLs]);
  function point(e: React.PointerEvent | React.WheelEvent) {
    const r = canvas.current!.getBoundingClientRect();
    return { x: (e.clientX - r.left - view.x) / view.z, y: (e.clientY - r.top - view.y) / view.z };
  }
  function zoom(z: number, cx = dim.w / 2, cy = dim.h / 2) {
    setView((v) => {
      z = Math.max(0.08, Math.min(20, z));
      return { x: cx - ((cx - v.x) * z) / v.z, y: cy - ((cy - v.y) * z) / v.z, z };
    });
  }
  useEffect(() => {
    const node = canvas.current;
    if (!node) return;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = node.getBoundingClientRect();
      if (e.ctrlKey || e.metaKey)
        zoom(view.z * Math.exp(-e.deltaY * 0.009), e.clientX - r.left, e.clientY - r.top);
      else
        setView((v) => ({
          ...v,
          x: v.x - (e.shiftKey ? e.deltaY : e.deltaX),
          y: v.y - (e.shiftKey ? 0 : e.deltaY),
        }));
    };
    node.addEventListener("wheel", wheel, { passive: false });
    return () => node.removeEventListener("wheel", wheel);
  }, [view, dim]);
  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const context = el.getContext("2d");
    if (!context) return;
    const ctx = context;
    const dpr = window.devicePixelRatio || 1;
    const width=Math.max(1,Math.round(dim.w*dpr)), height=Math.max(1,Math.round(dim.h*dpr));
    if(el.width!==width)el.width=width;
    if(el.height!==height)el.height=height;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = smooth(p.project.config.artProfile);
    ctx.clearRect(0, 0, dim.w, dim.h);
    ctx.translate(view.x, view.y);
    ctx.scale(view.z, view.z);
    const level = drag.current?.draft ?? p.doc,
      texture = (path?: string) => (path ? images.current.get(path) : undefined);
    ctx.fillStyle = p.project.config.starter === "depot" ? "#30363d" : "#9dcfd8";
    ctx.fillRect(0, 0, level.width, level.height);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, level.width, level.height);
    ctx.clip();
    const art = p.project.config.art ?? {},
      sky = texture(art.sky),
      skyline = texture(art.skyline);
    if (sky) for (let x = 0; x < level.width; x += 512) ctx.drawImage(sky, x, 0, 512, level.height);
    if (skyline)
      for (let x = 0; x < level.width; x += 512)
        ctx.drawImage(skyline, x, Math.max(0, level.height - 208), 512, 208);
    const depth=p.storyRoom?.depth;
    const crossing=depth?.crossings?.find(row=>row.id===p.crossingPreview);
    const nearLayer=depth?.nearLayer??playerLayer(level,p.project.definition?.player),farLayer=depth?.farLayer??nearLayer-2;
    const duration=crossing?.seconds??0.35,hold=0.65,phase=previewSeconds%(2*(duration+hold));
    const progress=Math.max(0,Math.min(1,phase<duration+hold?phase/duration:1-(phase-duration-hold)/duration));
    const feet=crossing&&{x:crossing.near.x+(crossing.far.x-crossing.near.x)*progress,y:crossing.near.y+(crossing.far.y-crossing.near.y)*progress};
    const previewLayer=progress<0.5?nearLayer:farLayer;
    const sorted = level.world2d.entities.map((node,index)=>{
      const previewPlayer=!!feet&&node.name===(p.project.definition?.player??"player");
      return {node,index,previewPlayer,layer:previewPlayer?previewLayer:node.layer??0};
    }).sort((a,b)=>a.layer-b.layer);
    for (const { node: n, index, previewPlayer } of sorted) {
      if (p.hidden.has(index) || n.visible === false) continue;
      const mat = transform(level, n.transform);
      ctx.save();
      if(feet&&previewPlayer){
        const height=n.size?.y??n.region?.height??n.clips?.[n.initial_clip??""]?.frames[0]?.region.height??texture(n.texture)?.height??0;
        ctx.translate(feet.x,feet.y-(n.kind==="sprite"?height*(1-(n.pivot?.y??0.5))*mat.d:0));
        ctx.transform(mat.a,mat.b,mat.c,mat.d,0,0);
      }else ctx.transform(mat.a, mat.b, mat.c, mat.d, mat.e, mat.f);
      ctx.globalAlpha = n.opacity ?? 1;
      ctx.imageSmoothingEnabled=smooth(p.project.config.artProfile,n.sampling);
      const preview=p.animationPreview?.index===index ? p.animationPreview : null;
      if (n.kind === "tile_layer" && n.tileset && n.rows) {
        const ts = n.tileset,
          img = texture(ts.texture);
        if (img)
          for (let y = 0; y < n.rows.length; y++)
            for (let x = 0; x < n.rows[y].length; x++) {
              const r = ts.tiles[n.rows[y][x] - 1]?.region;
              if (r)
                drawRegion(
                  ctx,img,r,
                  x * ts.tile_width,
                  y * ts.tile_height,
                  ts.tile_width,
                  ts.tile_height,
                );
            }
      } else if (n.kind === "rig" && n.rig && p.project.rigs?.[n.rig]) {
        ctx.scale(n.flip_x ? -1 : 1,n.flip_y ? -1 : 1);
        drawRig(ctx,p.project.rigs[n.rig],preview?.clip??n.initial_clip??"",preview?.time??0,images.current);
      } else if (n.kind === "sprite") {
        const img = texture(n.texture),
          r = n.clips?.[preview?.clip??n.initial_clip??""]?.frames[preview?.frame??0]?.region ?? n.region;
        if (img) {
          const w = n.size?.x ?? r?.width ?? img.width,
            h = n.size?.y ?? r?.height ?? img.height;
          ctx.translate(-w * (n.pivot?.x ?? 0.5), -h * (n.pivot?.y ?? 0.5));
          if (n.flip_x || n.flip_y) {
            ctx.translate(n.flip_x ? w : 0, n.flip_y ? h : 0);
            ctx.scale(n.flip_x ? -1 : 1, n.flip_y ? -1 : 1);
          }
          drawRegion(
            ctx,img,r,
            0,
            0,
            w,
            h,
          );
        }
      }
      ctx.restore();
    }
    const active = level.world2d.entities[p.layer]?.tileset;
    if (grid && active && view.z * active.tile_width >= 6) {
      ctx.strokeStyle = "rgba(38,57,70,.18)";
      ctx.lineWidth = 1 / view.z;
      ctx.beginPath();
      for (let x = 0; x < level.width; x += active.tile_width) {
        ctx.moveTo(x, 0);
        ctx.lineTo(x, level.height);
      }
      for (let y = 0; y < level.height; y += active.tile_height) {
        ctx.moveTo(0, y);
        ctx.lineTo(level.width, y);
      }
      ctx.stroke();
    }
    for (const o of level.objects) {
      const [x, y, w, h] = bounds(o),
        sel = o.id === p.selected;
      const src = (
          {
            chime: art.chime,
            goal: art.bell_tower,
            beetle: art.beetle,
            hazard: art.vent,
            solid: art.platform,
            oneway: art.platform,
            lift: art.platform,
            door: art.door,
            pickup: art.pickup,
          } as Record<string, string>
        )[o.kind],
        im = texture(src);
      let displayX = x,
        displayY = y;
      if (o.kind === "lift" && (guides || sel)) {
        const dx = o.travelX ?? 0,
          dy = o.travelY ?? 0,
          dist = Math.hypot(dx, dy);
        const cx = x + w / 2,
          cy = y + h / 2;
        ctx.save();
        ctx.strokeStyle = colors.lift;
        ctx.lineWidth = (sel ? 2 : 1) / view.z;
        ctx.setLineDash([5 / view.z, 4 / view.z]);
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + dx, cy + dy);
        ctx.stroke();
        ctx.strokeRect(x + dx, y + dy, w, h);
        ctx.setLineDash([]);
        ctx.fillStyle = colors.lift;
        ctx.beginPath();
        ctx.arc(cx + dx, cy + dy, 3 / view.z, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
        if (o.id === p.previewLift && dist > 0) {
          const phase = ((previewSeconds * (o.speed ?? 0)) / dist) % 2;
          const fraction = phase <= 1 ? phase : 2 - phase;
          displayX += dx * fraction;
          displayY += dy * fraction;
        }
      }
      if (im && !level.world2d.entities.some(n=>n.name===o.id && (n.kind==="sprite" || n.kind==="rig"))) {
        const authored=level.world2d.entities.find(n=>n.kind==="sprite" && n.texture===src);
        const region=authored?.clips?.[authored.initial_clip??""]?.frames[0]?.region??authored?.region;
        const sheet = starterSheets[o.kind];
        const fw =
          sheet && im.width === sheet.width && im.height === sheet.height ? sheet.frameWidth : im.width;
        drawRegion(ctx,im,region??{x:0,y:0,width:fw,height:im.height},displayX,displayY,w,h);
      }
      if (o.kind === "arrival" && (guides || sel)) {
        ctx.strokeStyle = colors.arrival;
        ctx.lineWidth = 2 / view.z;
        ctx.beginPath();
        ctx.arc(o.x, o.y, 5, 0, Math.PI * 2);
        ctx.moveTo(o.x - 9, o.y);
        ctx.lineTo(o.x + 9, o.y);
        ctx.moveTo(o.x, o.y - 9);
        ctx.lineTo(o.x, o.y + 9);
        ctx.stroke();
      }
      if (o.kind === "checkpoint") {
        ctx.fillStyle = "#344452";
        ctx.fillRect(o.x - 1, o.y - 45, 2, 45);
        ctx.fillStyle = "#f2b85f";
        ctx.beginPath();
        ctx.moveTo(o.x + 1, o.y - 46);
        ctx.lineTo(o.x + 14, o.y - 42);
        ctx.lineTo(o.x + 1, o.y - 36);
        ctx.fill();
      }
      if (guides || sel) {
        ctx.strokeStyle = sel ? "#fff4b6" : (colors[o.kind] ?? "white");
        ctx.lineWidth = (sel ? 2 : 1) / view.z;
        ctx.setLineDash(sel ? [] : [3 / view.z, 3 / view.z]);
        ctx.strokeRect(x, y, w, h);
        ctx.setLineDash([]);
        if (sel) {
          ctx.font = 11 / view.z + "px sans-serif";
          ctx.fillStyle = "#252b31";
          ctx.fillRect(x, y - 15 / view.z, ctx.measureText(o.id).width + 8 / view.z, 15 / view.z);
          ctx.fillStyle = "#fff4b6";
          ctx.fillText(o.id, x + 4 / view.z, y - 4 / view.z);
        }
      }
    }
    const story=p.storyRoom;
    if(story||p.storyPlacement) {
      ctx.lineWidth=1.5/view.z;
      ctx.font=`${12/view.z}px sans-serif`;
      function label(id:string,x:number,y:number) {
        ctx.fillStyle="#202833";
        ctx.fillRect(x,y-14/view.z,ctx.measureText(id).width+8/view.z,16/view.z);
        ctx.fillStyle="#f5f7f8";
        ctx.fillText(id,x+4/view.z,y-2/view.z);
      }
      function outline(frame:Frame,id:string,color:string) {
        ctx.strokeStyle=color;
        ctx.strokeRect(frame.x,frame.y,frame.width,frame.height);
        label(id,frame.x,frame.y);
      }
      function marker(at:XY,radius:number,id:string,color:string) {
        ctx.strokeStyle=color;
        ctx.beginPath();ctx.arc(at.x,at.y,radius,0,Math.PI*2);ctx.stroke();
        ctx.beginPath();ctx.arc(at.x,at.y,3/view.z,0,Math.PI*2);ctx.stroke();
        label(id,at.x+4/view.z,at.y);
      }
      const camera=story?.camera;
      if(camera) outline({x:camera.x??0,y:camera.y??0,width:camera.width??p.doc.width,height:camera.height??p.doc.height},"Camera","#92c3ff");
      for(const shot of camera?.shots??[]) outline(shot,shot.id,"#93e0e2");
      for(const light of story?.lighting?.lights??[]) marker(light,light.radius,light.id,"#f7cd73");
      for(const item of story?.interactions??[]) {
        const path=depth?.interactions?.[item.id];
        marker(item,item.radius??40,(item.label??item.id)+(path?" · "+path:""),"#e2a3ff");
      }
      function connection(a:XY,b:XY) {
        ctx.save();ctx.strokeStyle="#224153";ctx.lineWidth=3/view.z;
        ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();
        ctx.setLineDash([6/view.z,5/view.z]);ctx.lineWidth=1.5/view.z;ctx.strokeStyle="#c9f9eb";ctx.stroke();ctx.restore();
      }
      for(const row of depth?.crossings??[]) {
        connection(row.near,row.far);
        marker(row.near,row.radius??40,"Near · "+(row.label||row.id),"#ffe386");
        marker(row.far,row.radius??40,"Far · "+(row.label||row.id),"#84e9ed");
      }
      for(const target of story?.shooting?.targets??[]) {
        outline({...target,x:target.x-target.width/2,y:target.y-target.height/2},target.id+" · "+(target.path??"both"),"#ffb19c");
      }
      for(const pickup of story?.shooting?.pickups??[]) marker(pickup,pickup.radius??32,pickup.id+" · "+(pickup.path??"both"),"#b2fa83");
      if(p.storyPlacement?.kind==="crossing"&&p.storyPlacement.near&&candidate){
        connection(p.storyPlacement.near,candidate);marker(p.storyPlacement.near,8/view.z,"Near","#ffe386");marker(candidate,8/view.z,"Place far end","#84e9ed");
      }
      if(feet){
        ctx.fillStyle=progress<0.5?"#ffe386":"#84e9ed";
        ctx.beginPath();ctx.arc(feet.x,feet.y,3/view.z,0,2*Math.PI);ctx.fill();
        label((progress<0.5?"Near":"Far")+" · layer "+previewLayer,feet.x+5/view.z,feet.y+18/view.z);
      }
    }
    ctx.restore();
  }, [
    p.doc,
    p.project.config,
    p.project.rigs, p.animationPreview,
    p.hidden,
    p.selected,
    p.previewLift,
    p.storyRoom,
    p.project.definition?.player,p.storyPlacement,p.crossingPreview,candidate,
    p.layer,
    dim,
    view,
    rev,
    imageTick,
    grid,
    guides,
    previewSeconds,
  ]);
  function cell(doc: Level, pos: XY) {
    const layer = doc.world2d.entities[p.layer],
      ts = layer?.tileset;
    if (!ts || !layer.rows) return null;
    const q = transform(doc, layer.transform).inverse().transformPoint(pos);
    return { x: Math.floor(q.x / ts.tile_width), y: Math.floor(q.y / ts.tile_height), rows: layer.rows };
  }
  function stroke(d: Drag, pos: XY) {
    const hit = cell(d.draft, pos);
    if (!hit) return;
    const { x, y, rows } = hit,
      from = cell(d.draft, d.type === "rectangle" ? d.start : d.last)!;
    const tile = d.type === "erase" ? 0 : p.tile;
    const inside = (cx: number, cy: number) => cy >= 0 && cy < rows.length && cx >= 0 && cx < rows[cy].length;
    const put = (cx: number, cy: number) => {
      if (inside(cx, cy) && rows[cy][cx] !== tile) {
        rows[cy][cx] = tile;
        d.changed = true;
      }
    };
    if (d.type === "fill") {
      if (!inside(x, y)) return;
      const old = rows[y][x];
      if (old === tile) return;
      const q = [[x, y]];
      put(x, y);
      for (let i = 0; i < q.length; i++) {
        const [a, b] = q[i];
        for (const [nx, ny] of [
          [a - 1, b],
          [a + 1, b],
          [a, b - 1],
          [a, b + 1],
        ])
          if (inside(nx, ny) && rows[ny][nx] === old) {
            put(nx, ny);
            q.push([nx, ny]);
          }
      }
    } else if (d.type === "rectangle") {
      for (
        let yy = Math.max(0, Math.min(y, from.y));
        yy <= Math.min(rows.length - 1, Math.max(y, from.y));
        yy++
      )
        for (
          let xx = Math.max(0, Math.min(x, from.x));
          xx <= Math.min(rows[yy].length - 1, Math.max(x, from.x));
          xx++
        )
          put(xx, yy);
    } else {
      const steps = Math.max(1, Math.abs(x - from.x), Math.abs(y - from.y));
      for (let i = 0; i <= steps; i++)
        put(Math.round(from.x + ((x - from.x) * i) / steps), Math.round(from.y + ((y - from.y) * i) / steps));
    }
  }
  function start(e: React.PointerEvent<HTMLCanvasElement>) {
    if (e.button === 2) return;
    e.currentTarget.focus();
    const at = point(e),
      tool = e.button === 1 || e.altKey ? "pan" : p.tool;
    if (p.onStoryPlace && e.button === 0 && !e.altKey) {
      if(at.x>=0 && at.y>=0 && at.x<p.doc.width && at.y<p.doc.height) p.onStoryPlace({x:Math.round(at.x),y:Math.round(at.y)});
      return;
    }
    if (tool !== "pan" && (at.x < 0 || at.y < 0 || at.x >= p.doc.width || at.y >= p.doc.height)) return;
    const d: Drag = { base: p.doc, draft: clone(p.doc), start: at, last: at, type: tool, changed: false };
    drag.current = d;
    e.currentTarget.setPointerCapture(e.pointerId);
    if (tool === "pan") d.view = { x: e.clientX - view.x, y: e.clientY - view.y };
    else if (tool === "place") {
      const singleton = ["spawn", "goal"].includes(p.kind)
        ? d.draft.objects.find((o) => o.kind === p.kind)
        : undefined;
      const o = singleton ?? createObject(p.kind, Math.round(at.x), Math.round(at.y), d.draft.objects);
      if(!singleton&&p.sceneIds?.includes(o.id))o.id=uid(p.kind,p.sceneIds);
      if (o.kind === "door") {
        const docs = { ...p.project.documents, [d.draft.id]: d.draft };
        const target = [...Object.values(docs).filter((level) => level.id !== d.draft.id), d.draft].find(
          (level) => level.objects.some((item) => item.kind === "arrival"),
        );
        if (target) {
          o.targetLevel = target.id;
          o.targetArrival = target.objects.find((item) => item.kind === "arrival")!.id;
        }
      }
      o.x = Math.round(at.x);
      o.y = Math.round(at.y);
      if (!singleton) d.draft.objects.push(o);
      d.changed = true;
      p.onSelect(o.id);
    } else if (tool === "select") {
      const o = [...p.doc.objects].reverse().find((o) => {
        const [x, y, w, h] = bounds(o);
        return at.x >= x && at.x <= x + w && at.y >= y && at.y <= y + h;
      });
      p.onSelect(o?.id ?? "");
      d.id = o?.id;
    } else if (!cell(d.draft, at)) {
      p.message("Choose a tile layer to paint.");
      drag.current = null;
    } else stroke(d, at);
    refresh((r) => r + 1);
  }
  function move(e: React.PointerEvent<HTMLCanvasElement>) {
    const at = point(e);
    setCursor(at);
    const d = drag.current;
    if (!d) return;
    if (d.type === "pan" && d.view) {
      const { x, y } = d.view;
      setView((v) => ({ ...v, x: e.clientX - x, y: e.clientY - y }));
      return;
    }
    if (d.type === "select" && d.id) {
      const o = d.draft.objects.find((o) => o.id === d.id)!,
        b = d.base.objects.find((o) => o.id === d.id)!;
      o.x = Math.round(b.x + at.x - d.start.x);
      o.y = Math.round(b.y + at.y - d.start.y);
      d.changed = o.x !== b.x || o.y !== b.y;
    } else if (["paint", "erase", "rectangle"].includes(d.type)) {
      if (d.type === "rectangle") d.draft = clone(d.base);
      stroke(d, at);
    }
    d.last = at;
    refresh((r) => r + 1);
  }
  function finish(cancel = false) {
    const d = drag.current;
    drag.current = null;
    if (d?.changed && !cancel) p.onCommit(d.draft);
    refresh((r) => r + 1);
  }
  return (
    <section className="map-pane">
      <div className="workspace-bar">
        <div className="tool-strip">
          {p.build && <>{(["paint","place"] as const).map(t=><button key={t}
            className={"build-task-tool "+(p.tool===t?"on":"")} aria-pressed={p.tool===t}
            onClick={()=>p.onTool(t)}><Icon name={t}/>{t==="paint"?"Paint tiles":"Place object"}</button>)}</>}
          {(p.tools ?? ["select", "paint", "erase", "fill", "rectangle", "place", "pan"] as Tool[]).filter(t=>!p.build||t!=="place"&&t!=="paint").map((t) => (
            <button
              key={t}
              className={"iconbtn " + (p.tool === t ? "on" : "")}
              title={t === "place" ? "Place gameplay object" : t[0].toUpperCase() + t.slice(1)}
              aria-label={t}
              onClick={() => p.onTool(t)}
            >
              <Icon name={t} />
            </button>
          ))}
        </div>
        <span className="grow" />
        <button
          className={"iconbtn " + (grid ? "on" : "")}
          title="Toggle tile grid"
          onClick={() => setGrid(!grid)}
        >
          <Icon name="grid" />
        </button>
        <button
          className={"iconbtn " + (guides ? "on" : "")}
          title="Toggle object bounds"
          onClick={() => setGuides(!guides)}
        >
          <Icon name="visible" />
        </button>
      </div>
      {p.build && !["pan","select"].includes(p.tool) && <div className="canvas-instruction">
        <span>{p.tool==="place"?"Click the room to place a "+p.kind+".":p.tool==="erase"?"Drag to erase tiles.":p.tool==="fill"?"Click a tile to fill its connected area.":p.tool==="rectangle"?"Drag to paint a rectangle.":"Choose a tile, then drag to paint."}</span>
        <button onClick={()=>{finish(true);p.onTool("pan");}}>Cancel</button>
      </div>}
      <div className="canvas-holder" ref={wrapper}>
        <canvas
          ref={canvas}
          aria-label="Room canvas"
          tabIndex={0}
          className={"tool-" + (p.onStoryPlace?"place":p.tool)}
          onPointerDown={start}
          onPointerMove={move}
          onPointerUp={() => finish()}
          onPointerCancel={() => finish(true)}
          onContextMenu={(e) => e.preventDefault()}
        />
      </div>
      <div className="canvas-status">
        <span className="mono">
          {Math.floor(cursor.x)}, {Math.floor(cursor.y)} px
        </span>
        <span className="grow" />
        <button title="Zoom out" onClick={() => zoom(view.z / 1.25)}>
          <Icon name="minus" size={13} />
        </button>
        <span className="mono">{Math.round(view.z * 100)}%</span>
        <button title="Zoom in" onClick={() => zoom(view.z * 1.25)}>
          <Icon name="plus" size={13} />
        </button>
        <button title="Fit room" onClick={() => frameView(true)}>
          <Icon name="fit" size={13} />
        </button>
      </div>
    </section>
  );
}
