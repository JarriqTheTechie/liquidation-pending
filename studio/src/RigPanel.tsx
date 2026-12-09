import {ClipLibrary,ClipWorkbench,secondsLabel,type WorkbenchOptions} from "./ClipWorkbench";
import {Icon} from "./Icon";
import { PurposeTabs } from "./WorkflowShell";
import { TaskDisclosure } from "./TaskDisclosure";
import { RigPreview } from "./RigPreview";
import { invoke,smooth } from "./data";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { type Level, type Project, type Rig, type RigKey, type Pose, uid } from "./data";
import { poseAt } from "./rig";
import {PolygonEditor} from "./PolygonEditor";
import { Num } from "./Num";
import { SamplingField } from "./ArtProfile";
import {AnimationDeleteControl,animationAssetUses,clipUses,type AnimationUse} from "./AnimationDeletion";

type Change = (fn: (level: Level, rigs: Record<string, Rig>) => void) => void;
export type AnimationPreview = { index: number; clip: string; time: number; frame?: number };
type Props = {
  project: Project;
  doc: Level;
  index: number;
  select: (i: number) => void;
  change: Change;
  art: (path: string) => void;
  preview?: (p: AnimationPreview | null) => void;
  assetOnly?: boolean;
  previewHost?: HTMLElement|null;
  stagePreview?: boolean;
  workbench?: WorkbenchOptions;
  initialClip?: string;
  onClip?: (clip:string,index:number)=>void;
  openAnimationUse?:(use:AnimationUse)=>void;
};
export function RigPanel({ project, doc, index, select, change, art, preview, assetOnly=false,previewHost,stagePreview,workbench,initialClip,onClip,openAnimationUse }: Props) {
  const [purpose,setPurpose]=useState<"Parts"|"Skeleton"|"Motion">("Parts");
  const draggedKey=useRef<{bone:string; time:number} | null>(null);
  const [materials,setMaterials]=useState<string[]>([]);
  useEffect(()=>{let active=true;if(purpose==="Parts")invoke<{files:string[]}>("materialLibrary",{projectPath:project.path})
    .then(r=>{if(active)setMaterials(r.files);}).catch(()=>{});return()=>{active=false;};},[purpose,project.path]);
  const files = project.rigs ?? {},
    entities = doc.world2d.entities;
  const instances = entities.map((n, i) => ({ n, i })).filter(({ n }) => n.kind === "rig");
  const active = instances.find((r) => r.i === index) ?? (workbench && index===-1 ? undefined : instances[0]),
    node = active?.n,
    filename = node?.rig ?? "",
    rig = files[filename];
  const [source, setSource] = useState(""),
    [boneId, setBone] = useState(""),
    [partId, setPart] = useState(""),
    [clipId, setClipId] = useState(initialClip??""),
    [fileName, setFileName] = useState(""),
    [seconds, setSeconds] = useState(0),
    [playing, setPlaying] = useState(false),
    [mode, setMode] = useState<"rest" | "clip">("clip");
  const bone = rig?.bones.find((b) => b.id === boneId) ?? rig?.bones[0],
    part = rig?.parts.find((p) => p.id === partId) ?? rig?.parts[0];
  const clipName = rig?.clips[clipId]
    ? clipId
    : node?.initial_clip && rig?.clips[node.initial_clip]
      ? node.initial_clip
      : (Object.keys(rig?.clips ?? {})[0] ?? "");
  function setClip(value:string){setClipId(value);if(active)onClip?.(value,active.i);}
  const clip = rig?.clips[clipName],
    duration = clip?.duration ?? 1,
    time = Math.min(duration, seconds);
  const keys = (bone && clip?.tracks[bone.id]) || [],
    existing = keys.find((k) => Math.abs(k.time - time) < 0.00001);
  useEffect(()=>{if(initialClip)setClipId(initialClip);},[initialClip]);
  useEffect(() => {
    setPlaying(false);
    setSeconds(0);
  }, [filename, clipName, doc.id, active?.i]);
  useEffect(() => {
    if (!playing || !clip) return;
    const start = performance.now(),
      initial = time;
    let frame = 0;
    function tick(now: number) {
      const next = initial + (now - start) / 1000;
      if (!clip!.loop && next >= duration) {
        setSeconds(duration);
        setPlaying(false);
        return;
      }
      setSeconds(next % duration);
      frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, clip, duration]);
  useEffect(() => {
    if (active) preview?.({ index: active.i, clip: mode === "clip" ? clipName : "", time });
    return () => preview?.(null);
  }, [active?.i, clipName, time, mode, preview]);
  const edit = (fn: (r: Rig) => void) => change((_d, rigs) => fn(rigs[filename]));
  const changeNode = (fn: (n: typeof node & {}) => void) => change((d) => fn(d.world2d.entities[active!.i]));
  function place(file: string, newRig?: Rig) {
    const i = entities.length;
    change((d, rigs) => {
      if (newRig) rigs[file] = newRig;
      const at = d.objects.find((o) => o.kind === "spawn");
      const transform =
        d.world2d.transforms.push({ position: { x: (at?.x ?? 32) + 48, y: at?.y ?? 32 } }) - 1;
      d.world2d.entities.push({
        kind: "rig",
        rig: file,
        name: uid(
          file.split("/").pop()!.slice(0, -5),
          d.world2d.entities.map((e) => e.name ?? ""),
        ),
        transform,
        layer: 2,
        initial_clip: Object.keys(rigs[file].clips)[0],
      });
    });
    select(i);
    setSeconds(0);
  }
  function writeKey(r: Rig, delta: Pose = {}, target=bone) {
    if (!target) return;
    const track = (r.clips[clipName].tracks[target.id] ??= []),
      at = track.find(k=>Math.abs(k.time-time)<.00001)?.time ?? Math.min(r.clips[clipName].duration, Math.round(time * 10000) / 10000);
    const key: RigKey = { ...structuredClone(poseAt(target, track, at)), time: at, ...delta };
    r.clips[clipName].tracks[target.id] = [...track.filter((k) => Math.abs(k.time - at) > 0.00001), key].sort(
      (a, b) => a.time - b.time,
    );
  }
  const pose = bone && (mode === "rest" || !clip ? poseAt(bone, [], 0) : poseAt(bone, keys, time));
  const updatePose = (delta: Pose,target=bone) => {
    if(!target)return;
    setPlaying(false);
    edit((r) => {
      if (mode === "rest" || !clip)
        Object.assign(
          r.bones.find((b) => b.id === target.id)!,
          delta,
        );
      else writeKey(r, delta,target);
    });
  };
  const sourceFile = files[source] ? source : Object.keys(files)[0];
  const proposed = fileName.trim(),
    destination = "rigs/" + proposed + ".json";
  const texture = project.assets[0];
  const rigView = rig && node && <RigPreview key={JSON.stringify([doc.id, active?.i, filename])} rig={rig} urls={project.assetURLs}
    clip={mode==="clip"?clipName:""} time={time} smooth={smooth(project.config.artProfile,node.sampling)}
    stage={workbench?true:stagePreview??true}
    flipX={node.flip_x} flipY={node.flip_y} part={purpose==="Parts"?part?.id:undefined}
    setPivot={pivot=>{if(part)edit(r=>{r.parts.find(p=>p.id===part.id)!.pivot=pivot;});}}
    skeleton={purpose==="Parts"?undefined:{bone:bone?.id,select:id=>{setPlaying(false);setBone(id);},move:(id,delta)=>{
      const target=rig.bones.find(b=>b.id===id);
      if(!target)return;
      const {position}=poseAt(target,mode==="clip"?clip?.tracks[id]??[]:[],time);
      updatePose({position:{x:position.x+delta.x,y:position.y+delta.y}},target);
    }}}/>;
  const rigLibrary = <>
      {!assetOnly && workbench?.actorTools==null && <label className="field">
        Room rig
        <select aria-label="Room rig" value={active?.i ?? ""} onChange={(e) => select(+e.target.value)}>
          {!active && <option value="">No rig placed</option>}
          {instances.map(({ n, i }) => (
            <option key={i} value={i}>
              {n.name}
            </option>
          ))}
        </select>
      </label>}
      {!assetOnly && <details open={!rig}>
        <summary>Rig library</summary>
        <label className="field">
          Rig asset
          <select aria-label="Rig asset" value={sourceFile ?? ""} onChange={(e) => setSource(e.target.value)}>
            {Object.keys(files).map((f) => (
              <option key={f}>{f}</option>
            ))}
          </select>
        </label>
        <button disabled={!sourceFile} onClick={() => place(sourceFile)}>
          Place existing rig
        </button>
        {sourceFile && <AnimationDeleteControl label="Delete rig asset" name={sourceFile}
          uses={animationAssetUses(project,doc,"rig",sourceFile)} openUse={openAnimationUse}
          remove={()=>{change((_d,rigs)=>{delete rigs[sourceFile];});setSource("");}}/>}
        <label className="field">
          New rig name
          <input
            placeholder="Observatory-iris"
            value={fileName}
            onChange={(e) => setFileName(e.target.value)}
          />
        </label>
        <button
          disabled={!/^[\w-]+$/.test(proposed) || !!files[destination] || !texture}
          onClick={() => {
            place(destination, {
              version: 1,
              bones: [{ id: "root", position: { x: 0, y: 0 } }],
              parts: [
                {
                  id: "part-1",
                  bone: "root",
                  texture,
                  size: { x: 32, y: 32 },
                  pivot: { x: 0.5, y: 0.5 },
                  layer: 0,
                },
              ],
              clips: { idle: { duration: 1, loop: true, tracks: {} } },
            });
            setFileName("");
          }}
        >
          Create and place rig
        </button>
      </details>}
  </>;
  const uses=useMemo(()=>clip && node ? clipUses(project,doc,node,clipName,filename) : [],
    [project,doc,node,clipName,filename,clip]);
  if (!rig || !node || !active) return <ClipWorkbench options={workbench} library={rigLibrary}
    artwork={<p className="animation-stage-empty">Place a cutout rig to preview its poses.</p>}
    timeline={<h3>Pose timeline</h3>} inspectorTitle="Pose properties" inspector={null}/>;
  const selectTime=(value:number)=>{
    setPlaying(false);
    setMode("clip");
    setSeconds(value);
  };
  const poseKeys=Object.entries(clip?.tracks??{}).filter(([,track])=>track.length);
  function moveKey(boneName:string,from:number,to:number) {
    const track=clip.tracks[boneName];
    if(!Number.isFinite(to) || to<0 || to>duration || !track?.some(k=>k.time===from))return;
    if(track.some(k=>k.time!==from && Math.abs(k.time-to)<.00001))return;
    edit(r=>{
      const row=r.clips[clipName].tracks[boneName];
      row.find(k=>k.time===from)!.time=to;
      row.sort((a,b)=>a.time-b.time);
    });
    setBone(boneName);
    selectTime(to);
  }
  const transport = clip && <div className="clip-transport">
    <button className="iconbtn" aria-label={playing?"Stop rig":"Play rig"} title={playing?"Stop rig":"Play rig"}
      onClick={()=>{if(!playing && time>=duration)setSeconds(0);setMode("clip");setPlaying(!playing);}}>
      <Icon name={playing?"stop":"play"}/></button>
    <input type="range" aria-label="Scrub rig" min={0} max={duration} step={.001} value={time} onChange={e=>selectTime(+e.target.value)}/>
    <output>{time.toFixed(2)} / {secondsLabel(duration)}</output>
  </div>;
  return <ClipWorkbench options={workbench} artwork={previewHost?createPortal(rigView,previewHost):rigView} transport={transport}
    library={<>
      <ClipLibrary key={filename} rig items={Object.entries(rig.clips).map(([name,c])=>({name,detail:secondsLabel(c.duration)}))}
        selected={clipName} select={name=>{setClip(name);setMode("clip");}} initial={node.initial_clip} uses={uses} openUse={openAnimationUse}
        create={name=>{edit(r=>{r.clips[name]={duration:1,loop:false,tracks:{}};});setClip(name);setMode("clip");}}
        duplicate={()=>{const name=uid(clipName+"-copy",Object.keys(rig.clips));edit(r=>{r.clips[name]=structuredClone(clip);});setClip(name);}}
        renameUses={workbench?.renameClip?uses.filter(u=>u.kind==="starter"):uses}
        rename={name=>{
          if(workbench?.renameClip && active)return workbench.renameClip(active.i,clipName,name);
          edit(r=>{r.clips[name]=r.clips[clipName];delete r.clips[clipName];});setClip(name);
        }}
        remove={()=>{edit(r=>{delete r.clips[clipName];});setClip(Object.keys(rig.clips).find(key=>key!==clipName)??"");}}/>
      {rigLibrary}
    </>}
    timeline={<>
      <div className="clip-timeline-head"><div><h3>Pose timeline</h3>{clip && <small>{clipName} &middot; {secondsLabel(duration)}</small>}</div></div>
      {clip ? <>
        <div className="pose-tracks" role="group" aria-label="Bone keyframes">
          {poseKeys.map(([name,track])=><div className="pose-track" key={name}>
            <button className="bone-name" title={name} aria-pressed={bone?.id===name} onClick={()=>setBone(name)}>{name}</button>
            <div className="pose-track-keys" onDragOver={e=>{
              if(draggedKey.current?.bone===name)e.preventDefault();
            }} onDrop={e=>{
              const dragged=draggedKey.current;
              if(dragged?.bone!==name)return;
              e.preventDefault();
              const rect=e.currentTarget.getBoundingClientRect();
              const fraction=Math.max(0,Math.min(1,(e.clientX-rect.left)/rect.width));
              moveKey(name,dragged.time,Math.min(duration,Math.round(duration*fraction*1000)/1000));
            }}>
              {track.map(key=><button className="pose-key" key={key.time} aria-label={name+" at "+secondsLabel(key.time)}
                title={name+" at "+secondsLabel(key.time)} aria-pressed={bone?.id===name && existing===key}
                style={{left:(key.time/duration*100)+"%"}}
                draggable onDragStart={e=>{
                  draggedKey.current={bone:name,time:key.time};
                  e.dataTransfer.setData("application/x-studio-pose",String(key.time));
                  e.dataTransfer.effectAllowed="move";selectTime(key.time);setBone(name);
                }} onDragEnd={()=>{draggedKey.current=null;}}
                onClick={()=>{setBone(name);setPurpose("Motion");selectTime(key.time);}}/>)}
            </div>
          </div>)}
          {!poseKeys.length && <p className="empty">Choose a bone and add its first key at the playhead.</p>}
        </div>
        <div className="clip-key-actions">
          <button disabled={!bone || !!existing} onClick={()=>{selectTime(time);edit(r=>writeKey(r));}}>Add key</button>
          <button disabled={!existing} onClick={()=>edit(r=>{
            const track=r.clips[clipName].tracks[bone!.id].filter(k=>k.time!==existing!.time);
            if(track.length)r.clips[clipName].tracks[bone!.id]=track;
            else delete r.clips[clipName].tracks[bone!.id];
          })}>Remove key</button>
          <small>{bone?.id} &middot; {secondsLabel(time)}</small>
        </div>
      </> : <p className="empty">Create a clip to add pose keys.</p>}
    </>}
    inspectorTitle="Pose properties"
    inspector={<>
      <PurposeTabs label="Rig properties" items={["Parts","Skeleton","Motion"] as const} value={purpose} onChange={next=>{
        setPurpose(next);setPlaying(false);setMode(next==="Motion"?"clip":"rest");
      }}/>
      {existing && bone && purpose==="Motion" && <Num label="Key time (seconds)" value={existing.time} step={.001} min={0} max={duration}
        change={next=>moveKey(bone.id,existing.time,next)}/>}
          {(purpose==="Skeleton" || purpose==="Motion") && <>

          <label className="field">
            Bone
            <select aria-label="Bone" value={bone?.id ?? ""} onChange={(e) => setBone(e.target.value)}>
              {rig.bones.map((b) => (
                <option key={b.id}>{b.id}</option>
              ))}
            </select>
          </label>
          </>}
          {purpose==="Skeleton" && <><button
            onClick={() => {
              const id = uid(
                "bone",
                rig.bones.map((b) => b.id),
              );
              edit((r) => r.bones.push({ id, parent: bone?.id, position: { x: 0, y: -12 } }));
              setBone(id);
            }}
          >
            Add child bone
          </button>
          {bone && (
            <>
              <label className="field">
                Parent bone
                <select
                  aria-label="Parent bone"
                  value={bone.parent ?? ""}
                  onChange={(e) =>
                    edit((r) => {
                      const b = r.bones.find((x) => x.id === bone.id)!;
                      if (e.target.value) b.parent = e.target.value;
                      else delete b.parent;
                    })
                  }
                >
                  <option value="">Scene root</option>
                  {rig.bones
                    .filter((b) => {
                      let a: typeof b | undefined = b;
                      const visited = new Set<string>();
                      while (a && !visited.has(a.id)) {
                        if (a.id === bone.id) return false;
                        visited.add(a.id);
                        a = rig.bones.find((x) => x.id === a!.parent);
                      }
                      return true;
                    })
                    .map((b) => (
                      <option key={b.id}>{b.id}</option>
                    ))}
                </select>
              </label>
              <button
                disabled={
                  rig.bones.length <= 1 ||
                  rig.bones.some((b) => b.parent === bone.id) ||
                  rig.parts.some((p) => p.bone === bone.id || p.polygon?.vertices.some(v=>(v.weights?.[bone.id]??0)>0))
                }
                onClick={() =>
                  edit((r) => {
                    r.bones = r.bones.filter((b) => b.id !== bone.id);
                    for (const c of Object.values(r.clips)) delete c.tracks[bone.id];
                  })
                }
              >
                Remove bone
              </button>
            </>
          )}
          </>}
          {(purpose==="Skeleton" || purpose==="Motion") && bone && <TaskDisclosure scope="animation.rig" name="Pose transforms" defaultOpen>
              <label className="field">
                Edit pose
                <select
                  aria-label="Edit pose"
                  value={clip ? mode : "rest"}
                  onChange={(e) => {
                    setPlaying(false);
                    setMode(e.target.value as typeof mode);
                  }}
                >
                  <option value="rest">Rest pose</option>
                  <option value="clip" disabled={!clip}>Pose at playhead</option>
                </select>
              </label>
              {pose && (
                <>
                  <div className="two-col">
                    {(["position", "scale"] as const).flatMap((field) =>
                      (["x", "y"] as const).map((k) => (
                        <Num
                          key={field + k}
                          label={field + " " + k}
                          value={pose[field][k]}
                          step={field === "scale" ? 0.05 : 1}
                          change={(v) => {
                            if (
                              field === "scale" &&
                              (v === 0 ||
                                (mode === "clip" &&
                                  keys.some(
                                    (key) =>
                                      key !== existing && (key.scale?.[k] ?? bone.scale?.[k] ?? 1) * v < 0,
                                  )))
                            )
                              return;
                            updatePose({ [field]: { ...pose[field], [k]: v } });
                          }}
                        />
                      )),
                    )}
                  </div>
                  <Num
                    label="Rotation (degrees)"
                    value={pose.rotation_degrees}
                    change={(v) => updatePose({ rotation_degrees: v })}
                  />
                </>
              )}
          </TaskDisclosure>}
          {purpose==="Parts" && <>
            <label className="field">
              Part
              <select aria-label="Part" value={part?.id ?? ""} onChange={(e) => setPart(e.target.value)}>
                {rig.parts.map((p) => (
                  <option key={p.id}>{p.id}</option>
                ))}
              </select>
            </label>
            <button
              disabled={!texture || !bone}
              onClick={() => {
                const id = uid(
                  "part",
                  rig.parts.map((p) => p.id),
                );
                edit((r) =>
                  r.parts.push({
                    id,
                    bone: bone!.id,
                    texture,
                    size: { x: 32, y: 32 },
                    pivot: { x: 0.5, y: 0.5 },
                    layer: rig.parts.length,
                  }),
                );
                setPart(id);
              }}
            >
              {project.config.artProfile==="vector" ? "Add vector part" : "Add painted part"}
            </button>
            {part && (
              <>
                <label className="field">
                  Attached bone
                  <select
                    aria-label="Attached bone"
                    value={part.bone}
                    onChange={(e) =>
                      edit((r) => (r.parts.find((p) => p.id === part.id)!.bone = e.target.value))
                    }
                  >
                    {rig.bones.map((b) => (
                      <option key={b.id}>{b.id}</option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  Part image
                  <select
                    aria-label="Part image"
                    value={part.texture}
                    onChange={(e) =>
                      edit((r) => {
                        const p = r.parts.find((p) => p.id === part.id)!;
                        p.texture = e.target.value;
                        delete p.region;
                        if(!p.texture.toLowerCase().endsWith(".png"))delete p.polygon;
                      })
                    }
                  >
                    {project.assets.map((a) => (
                      <option key={a}>{a}</option>
                    ))}
                  </select>
                </label>
                {part.texture.toLowerCase().endsWith(".png")&&<PolygonEditor key={part.id+part.texture} url={project.assetURLs[part.texture]}
                  region={part.region} mesh={part.polygon} bones={rig.bones.map(b=>b.id)} attached={part.bone}
                  change={value=>edit(r=>{const p=r.parts.find(p=>p.id===part.id)!;if(value)p.polygon=value;else delete p.polygon;})}/>}
                <div className="two-col">
                  {(["pivot", "size"] as const).flatMap((field) =>
                    (["x", "y"] as const).map((k) => (
                      <Num
                        key={field + k}
                        label={field + " " + k}
                        min={field === "size" ? 0.001 : undefined}
                        step={field === "size" ? 1 : 0.05}
                        value={part[field][k]}
                        change={(v) => edit((r) => (r.parts.find((p) => p.id === part.id)![field][k] = v))}
                      />
                    )),
                  )}
                </div>
                <Num
                  label="Part draw order"
                  value={part.layer}
                  change={(v) => edit((r) => (r.parts.find((p) => p.id === part.id)!.layer = Math.round(v)))}
                />
                <button onClick={() => art(part.texture)}>Revise part artwork</button>
                <label>Part material<select value={part.material??""} onChange={e=>edit(r=>{const row=r.parts.find(p=>p.id===part.id)!;
                  if(e.target.value)row.material=e.target.value;else delete row.material;})}><option value="">Default shader</option>
                  {materials.map(file=><option key={file}>{file}</option>)}</select></label>
                <label>Part normal map<select value={part.normal_map??""} onChange={e=>edit(r=>{const row=r.parts.find(p=>p.id===part.id)!;
                  if(e.target.value)row.normal_map=e.target.value;else delete row.normal_map;})}><option value="">Flat surface</option>
                  {project.assets.filter(f=>/\.(png|svg)$/i.test(f)).map(file=><option key={file}>{file}</option>)}</select></label>
                <button
                  disabled={rig.parts.length <= 1}
                  onClick={() => edit((r) => (r.parts = r.parts.filter((p) => p.id !== part.id)))}
                >
                  Remove part
                </button>
              </>
            )}
          </>}

      {purpose==="Motion" && clip && <TaskDisclosure scope="animation.rig" name="Clip settings" defaultOpen>
              <Num
                label="Clip duration (seconds)"
                min={Math.max(
                  0.001,
                  ...Object.values(clip.tracks)
                    .flat()
                    .map((k) => k.time),
                )}
                step={0.05}
                value={duration}
                change={(v) => edit((r) => (r.clips[clipName].duration = v))}
              />
              <label className="check">
                <input
                  type="checkbox"
                  checked={clip.loop}
                  onChange={(e) => edit((r) => (r.clips[clipName].loop = e.target.checked))}
                />
                Loop
              </label>
              {!assetOnly&&<button
                disabled={node.initial_clip === clipName}
                onClick={() => changeNode((n) => (n.initial_clip = clipName))}
              >
                Use on start
              </button>}
              {!assetOnly && node.initial_clip===clipName &&
                <button onClick={()=>changeNode(n=>{delete n.initial_clip;})}>Clear start clip</button>}

      </TaskDisclosure>}
          {!assetOnly&&<details>
            <summary>Rig placement</summary>
            <div className="two-col">
              {(["x", "y"] as const).map((k) => (
                <Num
                  key={k}
                  label={"World " + k.toUpperCase()}
                  value={doc.world2d.transforms[node.transform].position?.[k] ?? 0}
                  change={(v) =>
                    change((d) => {
                      const t = d.world2d.transforms[node.transform];
                      (t.position ??= { x: 0, y: 0 })[k] = v;
                    })
                  }
                />
              ))}
            </div>
            <Num
              label="Draw order"
              value={node.layer ?? 0}
              change={(v) => changeNode((n) => (n.layer = Math.round(v)))}
            />
            <SamplingField value={node.sampling} change={(v) => changeNode((n) => (n.sampling = v))} />
          </details>}

    </>}/>;
}
