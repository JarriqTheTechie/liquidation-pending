import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import {AnimationDeleteControl,clipUses,type AnimationUse} from "./AnimationDeletion";
import { ProfileField, SamplingField } from "./ArtProfile";
import type { AnimationPreview } from "./RigPanel";
import { invoke, smooth } from "./data";
import { Icon } from "./Icon";
import {TaskDisclosure} from "./TaskDisclosure";
import { Num } from "./Num";
import { MovementPanel, RoomCameraSettings, supportsRoomMotion } from "./MovementPanel";
import { SpriteClipPreview } from "./SpriteClipPreview";
export { Num } from "./Num";
import {
  type Config,
  type Edit,
  type Level,
  type Project,
  type Region,
  type Node2D,
  type Tile,
  objectKinds,
  uid,
  loadImage,
  newLayer,
} from "./data";

export function Swatch({ src, r, px = 40 }: { src?: string; r?: Region; px?: number }) {
  if (!src) return <span className="swatch" style={{ width: px, height: px }} />;
  if (!r) return <img className="whole-image" src={src} style={{ width: px, height: px }} />;
  const scale = Math.min(px / r.width, px / r.height);
  return (
    <span className="swatch" style={{ width: px, height: px }}>
      <span style={{ width: r.width * scale, height: r.height * scale }}>
        <img
          src={src}
          draggable={false}
          style={{ left: -r.x * scale, top: -r.y * scale, transform: "scale(" + scale + ")" }}
        />
      </span>
    </span>
  );
}
export function TilePanel({
  doc,
  layer,
  tile,
  setTile,
  edit,
  project,
  addLayer,
  rename,
}: {
  doc: Level;
  layer: number;
  tile: number;
  setTile: (n: number) => void;
  edit: Edit;
  project: Project;
  addLayer: () => void;
  rename:(name:string)=>void;
}) {
  const n = doc.world2d.entities[layer],
    ts = n?.tileset,
    record = ts?.tiles[tile - 1];
  if (!ts) return <div className="empty"><p>Add a tile layer to paint this room.</p><button onClick={addLayer}>Add tile layer</button></div>;
  return (
    <>
      <div className="section-head">
        Tile palette <span>{ts.tiles.length}</span>
      </div>
      <div className="tile-grid">
        {ts.tiles.map((t, i) => (
          <button
            className={i + 1 === tile ? "selected" : ""}
            key={i}
            title={"Tile " + (i + 1) + " · " + t.collision}
            aria-label={"Tile " + (i + 1)}
            onClick={() => setTile(i + 1)}
          >
            <Swatch src={project.assetURLs[ts.texture]} r={t.region} px={32} />
          </button>
        ))}
      </div>
      {record && (
        <TaskDisclosure scope="classic.build.tiles" name="Tile collision" summary={record.collision==="empty"?"None":record.collision==="top"?"One-way top":"Solid"}>
          <div className="asset-line">
            <Swatch src={project.assetURLs[ts.texture]} r={record.region} px={40} />
            <div>
              <strong>Tile {tile}</strong>
              <small>
                {record.region.width} x {record.region.height} px / {ts.tile_width} x {ts.tile_height} world
                units
              </small>
            </div>
          </div>
          <label className="field">
            Collision
            <select
              value={record.collision}
              onChange={(e) =>
                edit((d) => {
                  d.world2d.entities[layer].tileset!.tiles[tile - 1].collision = e.target
                    .value as Tile["collision"];
                })
              }
            >
              <option value="empty">None</option>
              <option value="solid">Solid</option>
              <option value="top">One-way top</option>
            </select>
          </label>
        </TaskDisclosure>
      )}
      <TaskDisclosure scope="classic.build.tiles" name="Layer settings" summary={n.name}>
      <label className="field">
        Name
        <input
          key={layer+"/"+(n.name??"")}
          data-commit-on-save
          defaultValue={n.name ?? ""}
          onBlur={e=>{const name=e.currentTarget.value.trim();if(name!==(n.name??""))rename(name);e.currentTarget.value=n.name??"";}}
          onKeyDown={e=>{if(e.key==="Enter")e.currentTarget.blur();}}
        />
      </label>
      <Num
        label="Draw order"
        value={n.layer ?? 0}
        change={(v) =>
          edit((d) => {
            d.world2d.entities[layer].layer = Math.round(v);
          })
        }
      />
      <SamplingField
        value={n.sampling}
        change={(v) =>
          edit((d) => {
            d.world2d.entities[layer].sampling = v;
          })
        }
      />
      <p className="quiet file-label">{ts.texture}</p>
      </TaskDisclosure>
    </>
  );
}
export function DoorDestination({
  doc,
  project,
  id,
  edit,
}: {
  doc: Level;
  project: Project;
  id: string;
  edit: Edit;
}) {
  const o = doc.objects.find((item) => item.id === id)!;
  const docs = { ...project.documents, [doc.id]: doc };
  const arrivals = (level: string) => docs[level]?.objects.filter((item) => item.kind === "arrival") ?? [];
  function set(level: string, arrival: string) {
    edit((d) =>
      Object.assign(
        d.objects.find((item) => item.id === id)!,
        { targetLevel: level, targetArrival: arrival },
      ),
    );
  }
  return (
    <>
      <div className="section-head">Door destination</div>
      <label className="field">
        Destination room
        <select
          aria-label="Destination room"
          value={o.targetLevel ?? ""}
          onChange={(e) => set(e.target.value, arrivals(e.target.value)[0]?.id ?? "")}
        >
          <option value="">Choose a room…</option>
          {project.config.levels.map((l) => (
            <option key={l.id} value={l.id}>
              {docs[l.id]?.name ?? l.id}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        Destination arrival
        <select
          aria-label="Destination arrival"
          value={o.targetArrival ?? ""}
          onChange={(e) => set(o.targetLevel ?? "", e.target.value)}
        >
          <option value="">Choose an arrival…</option>
          {arrivals(o.targetLevel ?? "").map((a) => (
            <option key={a.id}>{a.id}</option>
          ))}
        </select>
      </label>
      {o.targetLevel && !arrivals(o.targetLevel).length && (
        <p className="warning">Place an arrival in the destination room to link this door.</p>
      )}
      <p className="quiet">Press Interact inside the door to travel to its destination.</p>
    </>
  );
}
export function ObjectPanel({
  doc,
  project,
  id,
  kind,
  setKind,
  select,
  edit,
  place,
  previewing,
  togglePreview,
  related,
  rename,
}: {
  doc: Level;
  project: Project;
  id: string;
  kind: string;
  setKind: (s: string) => void;
  select: (s: string) => void;
  edit: Edit;
  place: () => void;
  previewing: boolean;
  togglePreview: () => void;
  related: (id: string) => void;
  rename: (id: string, newId: string) => boolean;
}) {
  const o = doc.objects.find((o) => o.id === id);
  return (
    <>
      <div className="section-head">Add an object</div>
      <label className="field">
        Object type to place
        <select
          aria-label="Object type to place"
          value={kind}
          onChange={(e) => {
            setKind(e.target.value);
            place();
          }}
        >
          {(project.definition?.kinds ?? objectKinds(project.config)).map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
      </label>
      <button className="wide" onClick={place}>
        <Icon name="place" />
        Place on canvas
      </button>
      <div className="section-head">
        Edit a placed object <span>{doc.objects.length}</span>
      </div>
      <select
        className="wide"
        aria-label="Selected object"
        value={o?.id ?? ""}
        onChange={(e) => select(e.target.value)}
      >
        <option value="">Select an object…</option>
        {doc.objects.map((o) => (
          <option key={o.id}>{o.id}</option>
        ))}
      </select>
      {o && (
        <>
          {o.kind === "door" && <DoorDestination doc={doc} project={project} id={id} edit={edit} />}
          <TaskDisclosure scope="classic.build.objects" name="Object identity" summary={o.id}>
          <label className="field">
            ID
            <input
              key={o.id}
              defaultValue={o.id}
              onBlur={(e) => {
                const v = e.target.value.trim();
                if (v && v !== o.id && !doc.objects.some((a) => a.id === v)) {
                  if (rename(o.id, v)) {
                    e.target.value = o.id;
                    return;
                  }
                  edit((d) => {
                    d.objects.find((a) => a.id === o.id)!.id = v;
                  });
                  select(v);
                } else e.target.value = o.id;
              }}
            />
          </label>
          <button onClick={() => related(o.id)}>
            <Icon name="rules" size={14} />
            Rules using this object
          </button>
          </TaskDisclosure>
          <TaskDisclosure scope="classic.build.objects" name="Precise placement" summary={o.x+", "+o.y}>
          <div className="two-col">
            {(["x", "y", "width", "height"] as const).map((k) =>
              o[k] != null ? (
                <Num
                  key={k}
                  label={
                    o.kind === "lift"
                      ? {
                          x: "X (px)",
                          y: "Y (px)",
                          width: "Width (px)",
                          height: "Height (px)",
                        }[k]
                      : k
                  }
                  value={o[k]!}
                  positive={k === "width" || k === "height"}
                  change={(v) =>
                    edit((d) => {
                      d.objects.find((a) => a.id === o.id)![k] = v;
                    })
                  }
                />
              ) : null,
            )}
          </div>
          </TaskDisclosure>
          {(["range","speed","travelX","travelY"] as const).some(k=>o[k]!=null) && <div className="two-col">
            {(["range","speed","travelX","travelY"] as const).map(k=>o[k]!=null && <Num key={k}
              label={o.kind==="lift"?({range:"Range (px)",speed:"Speed (px/s)",travelX:"Travel X (px)",travelY:"Travel Y (px)"})[k]:k}
              value={o[k]!} positive={k==="speed"||k==="range"}
              change={value=>edit(d=>{d.objects.find(a=>a.id===id)![k]=value;})}/>)}
          </div>}
          {o.kind === "arrival" && (
            <p className="quiet">
              Doors use this ID to place the player at this point when entering the room.
            </p>
          )}
          {o.kind === "lift" && (
            <>
              <p className="quiet">
                Travel is relative to the starting position. Positive Y moves down. The one-way platform
                reverses at each end.
              </p>
              {o.travelX || o.travelY ? (
                <div className="lift-preview">
                  <small>
                    One way · {(Math.hypot(o.travelX ?? 0, o.travelY ?? 0) / (o.speed ?? 1)).toFixed(2)} s
                  </small>
                  <button onClick={togglePreview}>
                    <Icon name={previewing ? "stop" : "play"} size={12} />
                    {previewing ? "Stop preview" : "Preview lift"}
                  </button>
                </div>
              ) : (
                <p role="alert" className="warning">
                  Set a nonzero travel distance on at least one axis.
                </p>
              )}
            </>
          )}
          <button
            className="danger wide"
            disabled={o.kind === "spawn" || o.kind === "goal"}
            onClick={() => {
              edit((d) => {
                d.objects = d.objects.filter((a) => a.id !== id);
              });
              select("");
            }}
          >
            <Icon name="trash" />
            Delete object
          </button>
        </>
      )}
    </>
  );
}
export function AddLayer({
  doc,
  project,
  asset,
  submit,
  cancel,
  notify,
}: {
  doc: Level;
  project: Project;
  asset: string;
  submit: (layer: Node2D, doc: Level) => void;
  cancel: () => void;
  notify: (s: string) => void;
}) {
  const [texture, setTexture] = useState(asset || project.assets[0] || ""),
    [name, setName] = useState(
      uid(
        "layer",
        doc.world2d.entities.map((e) => e.name ?? ""),
      ),
    ),
    [w, setWidth] = useState(16),
    [h, setHeight] = useState(16),
    [sw, setSourceWidth] = useState(project.config.artProfile === "hand-painted" ? 64 : 16),
    [sh, setSourceHeight] = useState(project.config.artProfile === "hand-painted" ? 64 : 16);
  async function add() {
    try {
      if (!name.trim() || doc.world2d.entities.some((n) => n.name === name))
        throw Error("Choose a unique layer name.");
      const im = await loadImage(project.assetURLs[texture]),
        copy = structuredClone(doc);
      const layer = newLayer(copy, name, texture, w, h, im.width, im.height, sw, sh);
      copy.world2d.entities.push(layer);
      submit(layer, copy);
    } catch (e) {
      notify(String(e));
    }
  }
  return (
    <div className="modal-back">
      <section className="modal">
        <h2>Add tile layer</h2>
        <label className="field">
          Layer name
          <input autoFocus value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="field">
          Tileset image
          <select value={texture} onChange={(e) => setTexture(e.target.value)}>
            {project.assets.map((a) => (
              <option key={a}>{a}</option>
            ))}
          </select>
        </label>
        <TaskDisclosure scope="classic.build.new-layer" name="Tile dimensions"
          summary={sw + " × " + sh + " px · " + w + " × " + h + " in the room"}>
          <p className="quiet">Source dimensions divide the image into tiles. Room dimensions set their size on the grid.</p>
          <div className="two-col">
            <Num
              label="Source tile width (px)"
              value={sw}
              min={1}
              change={(v) => setSourceWidth(Math.round(v))}
            />
            <Num
              label="Source tile height (px)"
              value={sh}
              min={1}
              change={(v) => setSourceHeight(Math.round(v))}
            />
            <Num label="Tile width" value={w} min={1} change={(v) => setWidth(Math.round(v))} />
            <Num label="Tile height" value={h} min={1} change={(v) => setHeight(Math.round(v))} />
          </div>
        </TaskDisclosure>
        <footer>
          <button onClick={cancel}>Cancel</button>
          <button className="primary" onClick={add}>
            Add layer
          </button>
        </footer>
      </section>
    </div>
  );
}
export function ClipsPanel({
  doc,
  edit,
  project,
  srcIndex,
  snapshot,
  preview,
  previewHost,
  setSrcIndex,
  notify,
  initialClip,
  initialFrame,
  onClip,
  openAnimationUse,
  placementAspect,
}: {
  doc: Level;
  edit: Edit;
  project: Project;
  srcIndex: number;
  snapshot: (p: Project) => void;
  preview?: (v: AnimationPreview | null) => void;
  previewHost?: HTMLElement | null;
  setSrcIndex: (n: number) => void;
  notify: (s: string) => void;
  initialClip?:string;
  initialFrame?:number;
  onClip?:(clip:string,index:number)=>void;
  openAnimationUse?:(use:AnimationUse)=>void;
  placementAspect?: {locked: boolean; change: (locked: boolean) => void};
}) {
  const sprites = doc.world2d.entities.map((n, i) => ({ n, i })).filter((r) => r.n.kind === "sprite");
  const placementOnly = Boolean(placementAspect);
  const firstAnimated = sprites.find(({ n }) => Object.keys(n.clips ?? {}).length > 0);
  const index = sprites.some((s) => s.i === srcIndex) ? srcIndex : placementOnly ? -1 :
      (firstAnimated?.i ?? sprites[0]?.i ?? -1),
    node = doc.world2d.entities[index],
    clips = node?.clips ?? {};
  const [selected, setSelectedClip] = useState(initialClip??""),
    [frame, setFrame] = useState(initialFrame ?? 0),
    [playing, setPlaying] = useState(false),
    [name, setName] = useState(""),
    [w, setWidth] = useState(32),
    [h, setHeight] = useState(32),
    [sheet, setSheet] = useState<Region[]>([]),
    [onion, setOnion] = useState(false),
    [imageSize, setImageSize] = useState({ width: 1, height: 1 }),
    [animationAspect, setAnimationAspect] = useState(true);
  const lockAspect = placementAspect?.locked ?? animationAspect;
  const id = clips[selected] ? selected : (Object.keys(clips)[0] ?? ""),
    clip = clips[id],
    f = clip?.frames[Math.min(frame, clip.frames.length - 1)];
  const previewBounds = useMemo(() => previewHost && clip ? clip.frames.reduce((bounds, {region}) => ({
    width: Math.max(bounds.width,region.width), height: Math.max(bounds.height,region.height),
  }), {width: 0,height: 0}) : undefined, [clip,previewHost]);
  function setSelected(value:string){setSelectedClip(value);onClip?.(value,index);}
  useEffect(()=>{if(initialClip)setSelectedClip(initialClip);},[initialClip]);
  useEffect(() => {
    setFrame(id === initialClip ? Math.min(initialFrame ?? 0, Math.max(0, (clip?.frames.length ?? 1) - 1)) : 0);
    setPlaying(false);
    setSheet([]);
  }, [id, index, doc.id, initialClip, initialFrame]);
  useEffect(() => {
    if (!playing || !clip?.frames.length) return;
    const t = setTimeout(
      () => {
        if (frame + 1 >= clip.frames.length && !clip.loop) {
          setPlaying(false);
          return;
        }
        setFrame((frame + 1) % clip.frames.length);
      },
      (f?.seconds ?? 0.12) * 1000,
    );
    return () => clearTimeout(t);
  }, [playing, clip, frame, f]);
  useEffect(() => {
    let active = true;
    const url = project.assetURLs[node?.texture ?? ""];
    if (url)
      loadImage(url)
        .then((im) => {
          if (active) setImageSize({ width: im.width, height: im.height });
        })
        .catch(() => {});
    return () => {
      active = false;
    };
  }, [project.assetURLs, node?.texture]);
  useEffect(() => {
    if (placementOnly || !preview) return;
    if (clip) preview({ index, clip: id, frame, time: 0 });
    else preview(null);
    return () => preview(null);
  }, [id, index, frame, clip, preview, placementOnly]);
  const target = (d: Level) => d.world2d.entities[index];
  const wx = node?.size?.x ?? node?.region?.width ?? f?.region.width ?? imageSize.width,
    wy = node?.size?.y ?? node?.region?.height ?? f?.region.height ?? imageSize.height;
  async function importSequence() {
    try {
      const result = await invoke<{
        project: Project;
        target: string;
        regions: Region[];
        original: Region;
      } | null>("importFrameSequence", { base: node.texture, level: doc.id });
      if (!result) return;
      const bound=Object.values(project.story?.combat?.fighters??{}).some(fighter=>
        (fighter.entity??"player")===node.name&&Object.values(fighter.moves).some(move=>move.clip===id&&move.timeline));
      const matchesFrameCount=clip?.frames.length===result.regions.length;
      const key=bound&&!matchesFrameCount?uid(id+"-revision",Object.keys(clips)):id||"sequence";
      snapshot(result.project);
      edit((d) => {
        const n = target(d);
        if (n.texture !== node.texture) throw Error("The selected sprite changed during import.");
        n.texture = result.target;
        n.size ??= { x: wx, y: wy };
        n.region ??= result.original;
        n.clips ??= {};
        n.clips[key] = {
          loop: clip?.loop ?? true,
          frames: result.regions.map((region,position) => matchesFrameCount&&clip
            ? {...clip.frames[position],region}
            : {region,seconds:f?.seconds??.12}),
        };
        n.initial_clip ??= key;
      });
      setSelected(key);
      setFrame(0);
      setSheet([]);
    } catch (e) {
      notify(String(e));
    }
  }
  async function slice() {
    try {
      if (!node.texture) throw Error("Choose a sprite with an image.");
      const image = await loadImage(project.assetURLs[node.texture]),
        out: Region[] = [];
      for (let y = 0; y + h <= image.height; y += h)
        for (let x = 0; x + w <= image.width; x += w) out.push({ x, y, width: w, height: h });
      if (!out.length || out.length > 4096)
        throw Error("Choose dimensions that produce between 1 and 4096 frames.");
      setSheet(out);
    } catch (e) {
      notify(String(e));
    }
  }
  if (index < 0)
    return <p className="empty">{placementOnly && sprites.length ? "Select a sprite on the canvas or in Room artwork." :
      placementOnly ? "Place a sprite from Assets." : "Place an image as a sprite from the asset browser to animate it."}</p>;
  const artwork = project.assetURLs[node.texture ?? ""];
  const isSmooth = smooth(project.config.artProfile, node.sampling);
  const priorRegion = onion && clip && clip.frames.length > 1 && (frame > 0 || clip.loop)
    ? clip.frames[(frame + clip.frames.length - 1) % clip.frames.length].region : undefined;
  return (
    <>
      {previewHost && !placementOnly && createPortal(<SpriteClipPreview key={JSON.stringify([doc.id, index])} src={artwork} region={f?.region ?? node.region}
        previous={priorRegion} bounds={previewBounds} smooth={isSmooth} flipX={node.flip_x} flipY={node.flip_y}/>, previewHost)}
      <label className="field">
        Sprite
        <select aria-label="Sprite" value={index} onChange={(e) => setSrcIndex(+e.target.value)}>
          {sprites.map((s) => (
            <option value={s.i} key={s.i}>
              {s.n.name ?? "Sprite " + s.i}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        Image
        <select
          value={node.texture ?? ""}
          onChange={(e) =>
            edit((d) => {
              target(d).texture = e.target.value;
            })
          }
        >
          {project.assets.map((a) => (
            <option key={a}>{a}</option>
          ))}
        </select>
      </label>
      <details open={placementOnly || undefined}>
        <summary>Sprite placement</summary>
        <div className="two-col">
          {(["x", "y"] as const).map((k) => (
            <Num
              key={k}
              label={k}
              value={doc.world2d.transforms[node.transform]?.position?.[k] ?? 0}
              change={(v) =>
                edit((d) => {
                  const pose = d.world2d.transforms[target(d).transform];
                  pose.position ??= { x: 0, y: 0 };
                  pose.position[k] = v;
                })
              }
            />
          ))}
        </div>
        <div className="two-col">
          {(["x", "y"] as const).map((k) => (
            <Num
              key={k}
              label={k === "x" ? "World width" : "World height"}
              min={0.001}
              step={0.5}
              value={k === "x" ? wx : wy}
              change={(v) =>
                edit((d) => {
                  const size = { x: wx, y: wy };
                  if (lockAspect) {
                    size.x *= v / size[k];
                    size.y *= v / (k === "x" ? wx : wy);
                  }
                  size[k] = v;
                  target(d).size = size;
                })
              }
            />
          ))}
          {(["x", "y"] as const).map((k) => (
            <Num
              key={k}
              label={"Pivot " + k}
              step={0.05}
              value={node.pivot?.[k] ?? 0.5}
              change={(v) =>
                edit((d) => {
                  (target(d).pivot ??= { x: 0.5, y: 0.5 })[k] = v;
                })
              }
            />
          ))}
        </div>
        <label className="check">
          <input type="checkbox" checked={lockAspect} onChange={(e) =>
            (placementAspect?.change ?? setAnimationAspect)(e.target.checked)} />
          Lock aspect ratio
        </label>
        <SamplingField
          value={node.sampling}
          change={(v) =>
            edit((d) => {
              target(d).sampling = v;
            })
          }
        />
        <Num
          label="Draw order"
          value={node.layer ?? 0}
          change={(v) =>
            edit((d) => {
              target(d).layer = Math.round(v);
            })
          }
        />
        <div className="inline">
          {(["flip_x", "flip_y"] as const).map((k) => (
            <label className="check" key={k}>
              <input
                type="checkbox"
                checked={!!node[k]}
                onChange={(e) =>
                  edit((d) => {
                    target(d)[k] = e.target.checked;
                  })
                }
              />
              {k === "flip_x" ? "Flip X" : "Flip Y"}
            </label>
          ))}
        </div>
      </details>
      {!placementOnly && <>
      <div className="section-head">Animation clips</div>
      <div className="clip-list">
        {Object.keys(clips).map((k) => (
          <button className={k === id ? "on" : ""} onClick={() => setSelected(k)} key={k}>
            <Icon name="film" size={13} />
            {k}
          </button>
        ))}
      </div>
      <div className="inline">
        <input
          aria-label="New clip name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Clip name"
        />
        <button
          title="Create clip"
          onClick={() => {
            const k = name.trim();
            if (!k || clips[k]) return;
            edit((d) => {
              const n = target(d);
              n.clips ??= {};
              n.clips[k] = {
                loop: true,
                frames: [
                  { region: n.region ?? f?.region ?? { x: 0, y: 0, width: 1, height: 1 }, seconds: 0.12 },
                ],
              };
              n.initial_clip ??= k;
            });
            setSelected(k);
            setName("");
          }}
        >
          <Icon name="plus" />
        </button>
      </div>
      {clip && f && (
        <>
          {previewHost === undefined && <div
            className="clip-preview checker"
            style={
              {
                "--art-sampling": isSmooth ? "auto" : "pixelated",
              } as React.CSSProperties
            }
          >
            {priorRegion && (
              <span className="onion-pose">
                <Swatch
                  src={artwork}
                  r={priorRegion}
                  px={104}
                />
              </span>
            )}
            <Swatch src={artwork} r={f.region} px={104} />
          </div>}
          <div className="inline">
            <label className="check">
              <input type="checkbox" checked={onion} onChange={(e) => setOnion(e.target.checked)} />
              Onion skin
            </label>
            <button aria-label="Play clip" onClick={() => setPlaying(!playing)}>
              <Icon name={playing ? "stop" : "play"} />
            </button>
            <input
              type="range"
              min={0}
              max={clip.frames.length - 1}
              value={frame}
              aria-label="Scrub clip"
              onChange={(e) => {
                setPlaying(false);
                setFrame(+e.target.value);
              }}
            />
            <small>
              {frame + 1}/{clip.frames.length}
            </small>
          </div>
          <Num
            label="Frame duration (seconds)"
            min={0.001}
            step={0.01}
            value={f.seconds}
            change={(v) =>
              edit((d) => {
                target(d).clips![id].frames[frame].seconds = v;
              })
            }
          />
          <div className="inline">
            <label className="check">
              <input
                type="checkbox"
                checked={clip.loop}
                onChange={(e) =>
                  edit((d) => {
                    target(d).clips![id].loop = e.target.checked;
                  })
                }
              />
              Loop
            </label>
            <button
              disabled={node.initial_clip === id}
              onClick={() =>
                edit((d) => {
                  target(d).initial_clip = id;
                })
              }
            >
              {node.initial_clip === id ? "Initial clip" : "Use on start"}
            </button>
            {node.initial_clip === id && <button onClick={()=>edit(d=>{delete target(d).initial_clip;})}>Clear start clip</button>}
            <AnimationDeleteControl label="Delete clip" name={id} uses={clipUses(project,doc,node,id)}
              remove={()=>{edit(d=>{delete target(d).clips![id];});setSelected("");}} openUse={openAnimationUse}/>
          </div>
          <TaskDisclosure scope="animation.sprite" name="Frame order">
          <div className="inline">
            {[-1, 1].map((delta) => (
              <button
                key={delta}
                disabled={frame + delta < 0 || frame + delta >= clip.frames.length}
                onClick={() => {
                  edit((d) => {
                    const frames = target(d).clips![id].frames;
                    [frames[frame], frames[frame + delta]] = [frames[frame + delta], frames[frame]];
                  });
                  setPlaying(false);
                  setFrame(frame + delta);
                }}
              >
                {delta < 0 ? "Move earlier" : "Move later"}
              </button>
            ))}
          </div>
          <button
            className="wide"
            disabled={clip.frames.length === 1}
            onClick={() => {
              edit((d) => {
                target(d).clips![id].frames.splice(frame, 1);
              });
              setFrame(Math.max(0, frame - 1));
            }}
          >
            Remove frame
          </button>
          </TaskDisclosure>
        </>
      )}
      <TaskDisclosure scope="animation.sprite" name="Import drawn frames">
      <p className="quiet">
        Use matching canvas sizes and numbered filenames. A different frame count creates a new clip when the selected clip drives a combat timeline.
      </p>
      <button disabled={!node.texture || /\.svg$/i.test(node.texture)} onClick={importSequence}>
        Import PNG sequence
      </button>
      </TaskDisclosure><TaskDisclosure scope="animation.sprite" name="Slice sprite sheet">
      <div className="two-col">
        <Num label="Frame width" min={1} value={w} change={(v) => setWidth(Math.round(v))} />
        <Num label="Frame height" min={1} value={h} change={(v) => setHeight(Math.round(v))} />
      </div>
      <button className="wide" onClick={slice}>
        Slice grid
      </button>
      {sheet.length > 0 && (
        <>
          <p className="quiet">Choose cells to append to {id || "a clip"}.</p>
          <div className="tile-grid">
            {sheet.map((r, i) => (
              <button
                key={i}
                disabled={!clip}
                title={"Append frame " + (i + 1)}
                onClick={() =>
                  edit((d) => {
                    target(d).clips![id].frames.push({ region: r, seconds: f?.seconds ?? 0.12 });
                  })
                }
              >
                <Swatch src={project.assetURLs[node.texture!]} r={r} px={30} />
              </button>
            ))}
          </div>
          <button
            disabled={!clip}
            className="wide"
            onClick={() => {
              edit((d) => {
                target(d).clips![id].frames = sheet.map((region) => ({
                  region,
                  seconds: f?.seconds ?? 0.12,
                }));
              });
              setFrame(0);
            }}
          >
            Use full sequence
          </button>
        </>
      )}
      </TaskDisclosure>
      </>}
    </>
  );
}
export function Settings({
  config, purpose,
  change,
  project,
  notify,
}: {
  config: Config;
  purpose: import("./studioNavigation").StudioLocation["settingsPurpose"];
  change: (c: Config) => void;
  project: Project;
  notify: (message: string) => void;
}) {
  const set = (fn: (c: Config) => void) => {
    const copy = structuredClone(config);
    fn(copy);
    change(copy);
  };
  return (
    <>
      {purpose==="Project" && <><label className="field">
        Game title
        <input
          value={config.title}
          onChange={(e) =>
            set((c) => {
              c.title = e.target.value;
            })
          }
        />
      </label>
      <ProfileField
        value={config.artProfile}
        change={(v) =>
          set((c) => {
            c.artProfile = v;
          })
        }
      />
      </>}
      {purpose==="Movement" && <MovementPanel
        config={config}
        change={change}
        compatibilityNotice={project.compatibilityNotice}
        notify={notify}
      />
      }
      {purpose==="Camera" && (supportsRoomMotion(config) ? <RoomCameraSettings config={config} change={change}/> : <>
      {Object.entries(config.settings)
        .filter(([key, v]) => key.startsWith("camera") && typeof v === "number")
        .map(([k, v]) => (
          <Num
            key={k}
            label={k.replace(/([A-Z])/g, " $1")}
            min={0.001}
            value={v}
            change={(n) =>
              set((c) => {
                c.settings[k] = n;
              })
            }
          />
        ))}
      </>)}
      {purpose==="Campaign" && <>
      <label className="field">
        Starting room
        <select
          value={config.startLevel}
          onChange={(e) =>
            set((c) => {
              c.startLevel = e.target.value;
            })
          }
        >
          {config.levels.map((l) => (
            <option key={l.id}>{l.id}</option>
          ))}
        </select>
      </label>
      {config.levels.map((l, i) => (
        <div className="reorder" key={l.id}>
          <span>
            {i + 1}. {l.id}
          </span>
          {[-1, 1].map((delta) => (
            <button
              key={delta}
              title={delta < 0 ? "Move room up" : "Move room down"}
              disabled={i + delta < 0 || i + delta >= config.levels.length}
              onClick={() =>
                set((c) => {
                  [c.levels[i], c.levels[i + delta]] = [c.levels[i + delta], c.levels[i]];
                })
              }
            >
              <Icon name={delta < 0 ? "up" : "down"} size={13} />
            </button>
          ))}
        </div>
      ))}
      </>}
      {purpose==="Artwork" && <>
      {Object.entries(config.art ?? {}).map(([k, a]) => (
        <label key={k} className="field">
          {k}
          <select
            value={a}
            onChange={(e) =>
              set((c) => {
                c.art![k] = e.target.value;
              })
            }
          >
            {project.assets.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </label>
      ))}
      </>}
    </>
  );
}
