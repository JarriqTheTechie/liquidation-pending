import { useEffect, useRef, useState } from "react";
import { drawRegion } from "./atlas";
import { COMBAT_TICKS_PER_SECOND, phaseTicks, phases, type CombatMove, type CombatSegment } from "./combatData";
import { loadImage, smooth, type ArtProfile, type Level, type Node2D, type Region, type XY } from "./data";
import {useHandleDrag} from "./useHandleDrag";
import { Num } from "./Num";
import { ChoiceField } from "./StoryChoices";
import { TaskDisclosure } from "./TaskDisclosure";
import "./combat-timeline.css";

const labels = { startup: "Wind-up", active: "Active", recovery: "Recovery" };
const standardBody = { x: -9, y: -24, width: 18, height: 48 };
export function combatTime(frames:number,seconds=frames/COMBAT_TICKS_PER_SECOND) {
  return `${Number(seconds.toFixed(3))} s · ${frames} ${frames===1?"frame":"frames"}`;
}
export function CombatBox({box,label,change,start,disabled,handle=2}:{
  box:Region;label:string;change:(box:Region)=>void;start?:()=>void;disabled?:boolean;handle?:number;
}) {
  function shifted(resize:boolean,delta:XY){
    const value=(n:number,minimum:number)=>Math.max(minimum,Math.min(8192,Math.round(n*10)/10));
    return resize?{...box,width:value(box.width+delta.x,.1),height:value(box.height+delta.y,.1)}:
      {...box,x:value(box.x+delta.x,-8192),y:value(box.y+delta.y,-8192)};
  }
  const {drag,bind}=useHandleDrag<boolean>((resize,delta)=>{if(!disabled)change(shifted(resize,delta));});
  const b=drag?shifted(drag.item,drag.delta):box;
  return <g className="combat-box-handle" data-kind={label.startsWith("Hurtbox")?"hurt":"hit"}>
    <rect {...b} aria-label={"Move "+label} {...(!disabled&&bind(false,start))}><title>Move {label}</title></rect>
    {!disabled&&<circle cx={b.x+b.width} cy={b.y+b.height} r={handle} aria-label={"Resize "+label}
      {...bind(true,start)}><title>Resize {label}</title></circle>}
  </g>;
}

function initialTimeline(move: CombatMove, frameCount: number): CombatSegment[] {
  const ticks = [(move.startup ?? .11), (move.active ?? .09), (move.recovery ?? .23)]
    .map((time, i) => Math.max(i === 1 ? 1 : 0, Math.min(512, Math.round(time * COMBAT_TICKS_PER_SECOND))));
  return phases.flatMap((phase, i) => {
    if (!ticks[i]) return [];
    const hitboxes = phase === "active" && move.kind !== "projectile"
      ? [{ x: move.offset ?? 7, y: (move.offsetY ?? 0) - (move.height ?? 32) / 2,
        width: move.reach ?? 48, height: move.height ?? 32 }] : undefined;
    return [{phase, ticks: ticks[i], pose: Math.round(i * (frameCount - 1) / 2), hitboxes}];
  });
}

function PosePreview({node, arena, url, profile, move, segment, facing, change, disabled, pause}: {
  node: Node2D; arena: Level; url?: string; profile?: ArtProfile; move: CombatMove;
  segment: CombatSegment; facing: 1 | -1;
  change:(field:"hitboxes"|"hurtboxes",boxes:Region[])=>void;disabled:boolean;pause:()=>void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [image, setImage] = useState<HTMLImageElement | null>(null);
  useEffect(() => {
    let alive = true;
    setImage(null);
    if (url) loadImage(url).then(result => { if (alive) setImage(result); }).catch(() => {});
    return () => { alive = false; };
  }, [url]);
  const width=680,height=320;
  const frames = node.clips?.[move.clip ?? ""]?.frames ?? [];
  const region = frames[segment.pose]?.region;
  const scale = arena.world2d.transforms[node.transform]?.scale ?? {x: 1, y: 1};
  const pivot = node.pivot ?? {x: .5, y: .5};
  const w = (node.size?.x ?? region?.width ?? 0) * Math.abs(scale.x);
  const h = (node.size?.y ?? region?.height ?? 0) * Math.abs(scale.y);
  const spriteW = (node.size?.x ?? Math.max(60, ...frames.map(f=>f.region.width))) * Math.abs(scale.x);
  const spriteH = (node.size?.y ?? Math.max(64, ...frames.map(f=>f.region.height))) * Math.abs(scale.y);
  const boxes = (move.timeline ?? []).flatMap(row=>[...(row.hitboxes??[]),...(row.hurtboxes??[])]);
  const xLimit = Math.max(90, spriteW * Math.max(pivot.x, 1-pivot.x) + 10,
    ...boxes.map(box=>Math.max(Math.abs(box.x), Math.abs(box.x+box.width))+8));
  const top = Math.max(56, spriteH * pivot.y + 8, ...boxes.map(box=>8-box.y));
  const bottom = Math.max(46, spriteH * (1-pivot.y) + 8, ...boxes.map(box=>box.y+box.height+8));
  const zoom = Math.min(width/(2*xLimit),height/(top+bottom));
  const originY=height/2+(top-bottom)*zoom/2, floor=24*Math.abs(scale.y);
  const hurtboxes=segment.hurtboxes??[{x:-9*Math.abs(scale.x),y:-floor,width:18*Math.abs(scale.x),height:2*floor}];
  const hitboxes=segment.phase==="active"&&move.kind!=="projectile"?segment.hitboxes??[]:[];
  useEffect(() => {
    const ctx=canvas.current?.getContext("2d");
    if(!ctx)return;
    ctx.clearRect(0,0,width,height);
    ctx.save();
    ctx.translate(width/2, originY);
    ctx.scale(zoom, zoom);
    ctx.lineWidth = 1/zoom;
    ctx.strokeStyle = "#708297";
    ctx.setLineDash([3,3]);
    ctx.beginPath();
    ctx.moveTo(0,-top);ctx.lineTo(0,bottom);
    ctx.moveTo(-xLimit,floor);ctx.lineTo(xLimit,floor);
    ctx.stroke();
    ctx.setLineDash([]);
    if (image && region) {
      ctx.save();
      ctx.scale(facing, node.flip_y ? -1 : 1);
      ctx.imageSmoothingEnabled = smooth(profile,node.sampling);
      ctx.globalAlpha = node.opacity ?? 1;
      drawRegion(ctx, image, region, -w*pivot.x, -h*(node.flip_y?1-pivot.y:pivot.y), w, h);
      ctx.restore();
    }
    ctx.restore();
  }, [node, arena, url, image, profile, move, segment, facing]);
  return <div className="combat-pose">
    <div className="combat-pose-stage"><canvas ref={canvas} width={width} height={height} role="img"
      aria-label={`${arena.name} pose ${segment.pose+1} facing ${facing===1?"right":"left"} with combat boxes`}/>
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-label="Edit combat boxes">
        <g transform={`translate(${width/2} ${originY}) scale(${facing*zoom} ${zoom})`}>
          {(["hurtboxes","hitboxes"] as const).map(field=>{
            const boxes=field==="hurtboxes"?hurtboxes:hitboxes;
            return boxes.map((box,i)=><CombatBox key={field+i} box={box} handle={5/zoom} start={pause} disabled={disabled}
              label={(field==="hurtboxes"?"Hurtbox ":"Hitbox ")+(i+1)} change={next=>change(field,boxes.map((b,j)=>i===j?next:b))}/>);
          })}
        </g>
      </svg>
    </div>
    <div className="combat-pose-key"><span data-box="hurt">Hurtbox</span><span data-box="hit">Hitbox</span><span>Drag a box to move it or its corner to resize.</span></div>
  </div>;
}

function FrameBoxes({label, boxes, update, fallback}: {
  label: "Hitbox" | "Hurtbox"; boxes: Region[] | undefined; fallback: Region; update: (boxes: Region[] | undefined)=>void;
}) {
  const existing = boxes ?? [];
  const body = label === "Hurtbox";
  return <TaskDisclosure scope="combat.timeline" name={`${label}es`} summary={body && boxes===undefined?"Use fighter bounds":String(existing.length)}>
    {existing.map((box,i)=><div className="combat-timeline-box" key={i}>
      <div className="story-fields">
        {(["x","y","width","height"] as const).map(key=><Num key={key} label={`${label} ${i+1} ${key}`} value={box[key]}
          min={key==="width"||key==="height"?.1:-8192} max={8192} step={.5}
          change={value=>update(existing.map((item,index)=>index===i?{...item,[key]:value}:item))}/>)}
      </div>
      <button onClick={()=>update(existing.filter((_item,index)=>index!==i))}>Remove {label.toLowerCase()} {i+1}</button>
    </div>)}
    <div className="story-action-row">
      <button disabled={existing.length>=12} onClick={()=>update([...existing,{...fallback}])}>Add {label.toLowerCase()}</button>
      {body && <button disabled={boxes===undefined} onClick={()=>update(undefined)}>Use fighter bounds</button>}
      {body && <button disabled={!!boxes&&!boxes.length} onClick={()=>update([])}>No hurtboxes</button>}
    </div>
  </TaskDisclosure>;
}

export function CombatTimeline({move, arena, node, assetURLs, profile, sounds, change, disabled, editArt, importSound}: {
  move: CombatMove; arena?: Level; node?: Node2D; assetURLs:Record<string,string>; profile?: ArtProfile; sounds: string[];
  change: (apply:(draft: CombatMove)=>void)=>void; disabled:boolean; editArt?:(pose?:number)=>void;
  importSound?:()=>Promise<string | undefined>;
}) {
  const [tick,setTick]=useState(0), [playing,setPlaying]=useState(false), [facing,setFacing]=useState<1|-1>(1);
  const frames=node?.kind==="sprite" && move.clip ? node.clips?.[move.clip]?.frames : undefined;
  const rows=move.timeline;
  let duration=0;
  const entries = rows?.map((row,index)=>{
    const start=duration;
    duration+=row.ticks;
    return {row,index,start};
  }) ?? [];
  const displayedTick=Math.min(tick,Math.max(0,duration-1));
  const current=entries.find(entry=>displayedTick<entry.start+entry.row.ticks);
  useEffect(()=>{
    if(!playing||!duration)return;
    let request=0;
    const start=performance.now()-displayedTick*1000/COMBAT_TICKS_PER_SECOND;
    function update(now:number) {
      const next=Math.floor((now-start)*COMBAT_TICKS_PER_SECOND/1000);
      setTick(Math.min(duration-1,next));
      if(next<duration-1)request=requestAnimationFrame(update);
      else setPlaying(false);
    }
    request=requestAnimationFrame(update);
    return()=>cancelAnimationFrame(request);
  },[playing,duration]);
  function scrub(next:number) {setPlaying(false);setTick(next);}
  if (!rows) return <TaskDisclosure scope="combat.timeline" name="Drawn move timeline">
    <button disabled={disabled||!frames?.length} onClick={()=>{
      if(!frames?.length)return;
      scrub(0);
      change(draft=>{draft.timeline=initialTimeline(move,frames.length);});
    }}>Create drawn timeline</button>
    {!frames?.length&&<p className="quiet">Choose a sprite animation clip to use its drawn poses.</p>}
  </TaskDisclosure>;
  function update(apply:(row:CombatSegment)=>void) {
    if(current)change(draft=>{const row=draft.timeline?.[current.index];if(row)apply(row);});
  }
  const canRemove=current&&(current.row.phase!=="active" || rows.filter(row=>row.phase==="active").length>1);
  return <TaskDisclosure scope="combat.timeline" name="Drawn move timeline" defaultOpen>
    <fieldset className="combat-timeline-fields" disabled={disabled}>
      {arena&&node&&current&&<PosePreview key={current.index} arena={arena} node={node} url={assetURLs[frames?.[current.row.pose]?.texture??node.texture??""]} profile={profile}
        move={move} segment={current.row} facing={facing} disabled={disabled} pause={()=>setPlaying(false)}
        change={(field,boxes)=>update(row=>{row[field]=boxes;})}/>}
      <div className="story-action-row">
        <button disabled={!current} onClick={()=>{if(displayedTick>=duration-1)setTick(0);setPlaying(!playing);}}>{playing?"Pause timeline":"Play timeline"}</button>
        <button disabled={!current} onClick={()=>setFacing(old=>old===1?-1:1)}>Face {facing===1?"left":"right"}</button>
        {editArt&&<button onClick={()=>{setPlaying(false);editArt(current?.row.pose);}}>Open animation clip</button>}
      </div>
      {current&&<>
        <label className="field">Playhead · {combatTime(displayedTick)}
          <input type="range" aria-label="Combat playhead" min={0} max={duration-1} value={displayedTick}
            onChange={event=>scrub(Number(event.target.value))}/>
        </label>
        <div className="combat-timing" aria-label="Timeline phase lengths">
          {phases.map((phase,index)=><div key={phase} data-phase={index} style={{flexGrow:Math.max(1,phaseTicks(rows,phase))}}>
            <span>{labels[phase]}</span><strong>{combatTime(phaseTicks(rows,phase))}</strong></div>)}
        </div>
        <div className="story-fields">
          <label className="field">Timeline segment<select aria-label="Timeline segment" value={current.index}
            onChange={event=>scrub(entries[Number(event.target.value)].start)}>
            {entries.map(({row,start,index})=><option key={index} value={index}>{labels[row.phase]} · {combatTime(start)} · Pose {row.pose+1}</option>)}
          </select></label>
          <label className="field">Segment phase<select aria-label="Segment phase" value={current.row.phase}
            onChange={event=>{const phase=event.target.value as CombatSegment["phase"];update(row=>{row.phase=phase;});}}>
            {phases.map(phase=>{
              const before=rows[current.index-1];const after=rows[current.index+1];
              const order=phases.indexOf(phase);
              const invalid=(before&&order<phases.indexOf(before.phase))||(after&&order>phases.indexOf(after.phase));
              return <option key={phase} value={phase} disabled={invalid||(!canRemove&&phase!=="active")}>{labels[phase]}</option>;
            })}
          </select></label>
          <Num label="Hold frames" help={combatTime(current.row.ticks)} value={current.row.ticks} min={1} max={Math.min(512,4096-duration+current.row.ticks)}
            change={ticks=>{if(Number.isInteger(ticks))update(row=>{row.ticks=ticks;});}}/>
          <label className="field">Drawn pose<select aria-label="Drawn pose" value={current.row.pose}
            onChange={event=>{const pose=Number(event.target.value);update(row=>{row.pose=pose;});}}>
            {(!frames||current.row.pose>=frames.length)&&<option value={current.row.pose}>Missing pose {current.row.pose+1}</option>}
            {frames?.map((_frame,index)=><option key={index} value={index}>Frame {index+1}</option>)}
          </select></label>
          <Num label="Hitstop frames" help={combatTime(current.row.hitstop??0)} value={current.row.hitstop??0} min={0} max={60}
            change={hitstop=>{if(Number.isInteger(hitstop))update(row=>{row.hitstop=hitstop;});}}/>
          <ChoiceField label="Visual effect" value={current.row.effect??""} empty="None" options={["spark","dust","slash"]}
            change={effect=>update(row=>{row.effect=effect as CombatSegment["effect"]||undefined;})}/>
          <ChoiceField label="Sound cue" value={current.row.sound??""} empty="None" options={sounds} nameOf={file=>file}
            change={sound=>update(row=>{row.sound=sound||undefined;})}/>
        </div>
        <div className="story-action-row">
          {importSound&&<button onClick={()=>void importSound().then(sound=>{
            if(sound)update(row=>{row.sound=sound;});
          })}>Import cue sound</button>}
          <button disabled={rows.length>=256||duration>=4096} onClick={()=>{
            const {row,index,start}=current;
            change(draft=>draft.timeline?.splice(index+1,0,{phase:row.phase,ticks:1,pose:row.pose}));
            scrub(start+row.ticks);
          }}>Add segment</button>
          <button disabled={!canRemove} onClick={()=>{
            change(draft=>draft.timeline?.splice(current.index,1));scrub(current.start);
          }}>Remove segment</button>
        </div>
        {move.kind!=="projectile"&&current.row.phase==="active"&&<FrameBoxes label="Hitbox" boxes={current.row.hitboxes}
          fallback={{x:7,y:-16,width:48,height:32}} update={hitboxes=>update(row=>{row.hitboxes=hitboxes;})}/>}
        <FrameBoxes label="Hurtbox" boxes={current.row.hurtboxes} fallback={standardBody}
          update={hurtboxes=>update(row=>{row.hurtboxes=hurtboxes;})}/>
      </>}
      <button onClick={()=>{scrub(0);change(draft=>{delete draft.timeline;});}}>Use move timing</button>
    </fieldset>
  </TaskDisclosure>;
}
