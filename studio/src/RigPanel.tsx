import { PurposeTabs } from "./WorkflowShell";
import { TaskDisclosure } from "./TaskDisclosure";
import { RigPreview } from "./RigPreview";
import { invoke,smooth } from "./data";
import { useEffect, useState } from "react";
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
  initialClip?: string;
  onClip?: (clip:string,index:number)=>void;
  openAnimationUse?:(use:AnimationUse)=>void;
};
export function RigPanel({ project, doc, index, select, change, art, preview, assetOnly=false,previewHost,stagePreview,initialClip,onClip,openAnimationUse }: Props) {
  const [purpose,setPurpose]=useState<"Skeleton"|"Parts"|"Motion">("Motion");
  const [materials,setMaterials]=useState<string[]>([]);
  useEffect(()=>{let active=true;if(purpose==="Parts")invoke<{files:string[]}>("materialLibrary",{projectPath:project.path})
    .then(r=>{if(active)setMaterials(r.files);}).catch(()=>{});return()=>{active=false;};},[purpose,project.path]);
  const files = project.rigs ?? {},
    entities = doc.world2d.entities;
  const instances = entities.map((n, i) => ({ n, i })).filter(({ n }) => n.kind === "rig");
  const active = instances.find((r) => r.i === index) ?? instances[0],
    node = active?.n,
    filename = node?.rig ?? "",
    rig = files[filename];
  const [source, setSource] = useState(""),
    [boneId, setBone] = useState(""),
    [partId, setPart] = useState(""),
    [clipId, setClipId] = useState(initialClip??""),
    [newName, setNewName] = useState(""),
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
  useEffect(() => {
    setPlaying(false);
    setSeconds(0);
  }, [filename, clipName, doc.id]);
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
  function writeKey(r: Rig, delta: Pose = {}) {
    if (!bone) return;
    const track = (r.clips[clipName].tracks[bone.id] ??= []),
      at = Math.round(time * 10000) / 10000;
    const key: RigKey = { ...structuredClone(poseAt(bone, track, at)), time: at, ...delta };
    r.clips[clipName].tracks[bone.id] = [...track.filter((k) => Math.abs(k.time - at) > 0.00001), key].sort(
      (a, b) => a.time - b.time,
    );
  }
  const pose = bone && (mode === "rest" ? poseAt(bone, [], 0) : poseAt(bone, keys, time));
  const updatePose = (delta: Pose) => {
    setPlaying(false);
    edit((r) => {
      if (mode === "rest")
        Object.assign(
          r.bones.find((b) => b.id === bone!.id)!,
          delta,
        );
      else writeKey(r, delta);
    });
  };
  const sourceFile = files[source] ? source : Object.keys(files)[0];
  const proposed = fileName.trim(),
    destination = "rigs/" + proposed + ".json";
  const texture = project.assets[0];
  const rigView = rig && node && <RigPreview key={JSON.stringify([doc.id, active?.i, filename])} rig={rig} urls={project.assetURLs}
    clip={mode==="clip"?clipName:""} time={time} smooth={smooth(project.config.artProfile,node.sampling)}
    stage={stagePreview}
    flipX={node.flip_x} flipY={node.flip_y} part={purpose==="Parts"?part?.id:undefined}
    setPivot={pivot=>{if(part)edit(r=>{r.parts.find(p=>p.id===part.id)!.pivot=pivot;});}}/>;
  return (
    <>
      {!assetOnly&&<><label className="field">
        Room rig
        <select aria-label="Room rig" value={active?.i ?? ""} onChange={(e) => select(+e.target.value)}>
          {!active && <option value="">No rig placed</option>}
          {instances.map(({ n, i }) => (
            <option key={i} value={i}>
              {n.name}
            </option>
          ))}
        </select>
      </label>
      <details open={!rig}>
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
      </details></>}
      {rig && node && active && (
        <>
          {!assetOnly&&<p className="quiet file-label">{filename}</p>}
          {previewHost?createPortal(rigView,previewHost):!assetOnly&&!stagePreview&&rigView}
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
          <PurposeTabs label="Rig properties" items={["Motion","Skeleton","Parts"] as const} value={purpose} onChange={setPurpose}/>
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
              edit((r) => r.bones.push({ id, parent: bone?.id, position: { x: 0, y: 0 } }));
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
          {(purpose==="Skeleton" || purpose==="Motion") && bone && <TaskDisclosure scope="animation.rig" name="Pose transforms">
              <label className="field">
                Edit pose
                <select
                  aria-label="Edit pose"
                  value={mode}
                  onChange={(e) => {
                    setPlaying(false);
                    setMode(e.target.value as typeof mode);
                  }}
                >
                  <option value="rest">Rest pose</option>
                  <option value="clip">Pose at playhead</option>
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
          {purpose==="Motion" && <>
          <div className="section-head">Rig timeline</div>
          <label className="field">
            Rig clip
            <select aria-label="Rig clip" value={clipName} onChange={(e) => setClip(e.target.value)}>
              {Object.keys(rig.clips).map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
          <div className="inline">
            <input
              aria-label="New rig clip name"
              placeholder="Clip name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
            />
            <button
              disabled={!newName.trim() || !!rig.clips[newName.trim()]}
              onClick={() => {
                const id = newName.trim();
                edit((r) => (r.clips[id] = { duration: 1, loop: false, tracks: {} }));
                setClip(id);
                setMode("clip");
                setNewName("");
              }}
            >
              Add clip
            </button>
          </div>
          {clip && (
            <>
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
              <AnimationDeleteControl label="Delete rig clip" name={clipName}
                uses={clipUses(project,doc,node,clipName,filename)} openUse={openAnimationUse}
                remove={()=>{edit(r=>{delete r.clips[clipName];});setClip("");}}/>
              <label className="field">
                Playhead · {time.toFixed(2)} s
                <input
                  type="range"
                  aria-label="Scrub rig"
                  min={0}
                  max={duration}
                  step={0.001}
                  value={time}
                  onChange={(e) => {
                    setPlaying(false);
                    setMode("clip");
                    setSeconds(+e.target.value);
                  }}
                />
              </label>
              <button
                onClick={() => {
                  if (!playing && time >= duration) setSeconds(0);
                  setMode("clip");
                  setPlaying(!playing);
                }}
              >
                {playing ? "Stop rig" : "Play rig"}
              </button>
              <div className="clip-list">
                {keys.map((k) => (
                  <button
                    key={k.time}
                    className={existing === k ? "on" : ""}
                    onClick={() => {
                      setPlaying(false);
                      setMode("clip");
                      setSeconds(k.time);
                    }}
                  >
                    {k.time.toFixed(2)} s
                  </button>
                ))}
              </div>
              <div className="inline">
                <button
                  disabled={!bone || !!existing}
                  onClick={() => {
                    setMode("clip");
                    edit((r) => writeKey(r));
                  }}
                >
                  Add key
                </button>
                <button
                  disabled={!existing}
                  onClick={() =>
                    edit((r) => {
                      const remaining = keys.filter((k) => k.time !== existing!.time);
                      if (remaining.length) r.clips[clipName].tracks[bone!.id] = remaining;
                      else delete r.clips[clipName].tracks[bone!.id];
                    })
                  }
                >
                  Remove key
                </button>
              </div>
            </>
          )}
          </>}
        </>
      )}
    </>
  );
}
