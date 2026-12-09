import {useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type PointerEvent} from "react";
import {invoke, type Project, type XY} from "./data";
import {Icon} from "./Icon";
import type {HudGraphic, HudLabel, RenderEnvironment} from "./rendering2d";
import "./hud-editor.css";

type Variable = {id: string; name?: string; default?: unknown};
type Props = {
  project: Project;
  value?: RenderEnvironment;
  onChange: (value: RenderEnvironment) => void;
  roomName?: string;
  selectedAsset?: string;
  variables?: readonly Variable[];
  supportsHealth?: boolean;
  supportsVariables?: boolean;
  supportsLabels?: boolean;
  healthMaximum?: number;
  onEditScreens?: () => void;
  onEditVariables?: () => void;
  onCreateVariable?: (name: string) => Promise<Variable>;
  onImport?: () => void;
};
type ElementRef = {kind: "graphic" | "label"; index: number};
type ElementType = "graphic" | HudLabel["binding"];
type Item = HudGraphic | HudLabel;
type ElementPatch = Partial<HudGraphic & HudLabel>;

const anchors: Record<string, {title: string; x: number; y: number}> = {
  TOP_LEFT: {title: "Top left", x: 0, y: 0}, TOP_RIGHT: {title: "Top right", x: 1, y: 0},
  BOTTOM_LEFT: {title: "Bottom left", x: 0, y: 1}, BOTTOM_RIGHT: {title: "Bottom right", x: 1, y: 1},
  CENTER: {title: "Center", x: 0.5, y: 0.5},
};
const sizes = [{w:960,h:600}, {w:1024,h:576}, {w:1280,h:720}, {w:1920,h:1080}];
const kinds: Record<ElementType, string> = {graphic:"Graphic", health:"Health", variable:"Variable counter", text:"Text"};
const isImage = (path: string) => /\.(png|svg)$/i.test(path);
const fileName = (path: string) => path.split("/").pop() || path;
const NEW_VARIABLE = "@new-variable";
const same = (a: ElementRef | null, b: ElementRef) => a?.kind === b.kind && a.index === b.index;
const elementKind = (item: Item): ElementType => "texture" in item ? "graphic" : item.binding;
const titleOf = (item: Item) => item.name?.trim() || kinds[elementKind(item)];

function uniqueName(proposed: string, items: Item[]) {
  const names = new Set(items.map(item=>item.name));
  let name = proposed;
  for (let n=2; names.has(name); n++) name = proposed + " " + n;
  return name;
}

function NumberField({label, value, change, min, max}: {
  label: string; value: number; change: (next: number)=>void; min?: number; max?: number
}) {
  const [draft, setDraft] = useState(String(value));
  useEffect(()=>setDraft(String(value)), [value]);
  function commit() {
    const next = Number(draft);
    if (draft.trim() && Number.isFinite(next) && (min === undefined || next >= min) && (max === undefined || next <= max)) {
      if (next !== value) change(next);
      setDraft(String(next));
    } else setDraft(String(value));
  }
  return <label>{label}<input type="number" value={draft} step="any" min={min} max={max} data-commit-on-save
    onChange={e=>setDraft(e.target.value)} onBlur={commit}
    onKeyDown={e=>{if(e.key === "Enter") e.currentTarget.blur();}}/></label>;
}

function sampleText(label: HudLabel, vars: readonly Variable[], health: number) {
  if (label.binding === "text") return label.text;
  const initial = vars.find(v=>v.id===label.variable)?.default ?? 0;
  const initialText = typeof initial === "boolean" ? (initial ? "True" : "False") : String(initial);
  const value = label.binding === "health" ? health + "/" + health : initialText;
  return [label.text, value].filter(Boolean).join(" ");
}

export function HudEditor({project, value={}, onChange, roomName, selectedAsset, variables=[], supportsHealth=true,
  supportsVariables=true, supportsLabels=true, healthMaximum, onEditScreens, onEditVariables, onCreateVariable, onImport}: Props) {
  const graphics = value.hud ?? [], labels = value.hud_labels ?? [];
  const elements = [
    ...graphics.map((item,index)=>({item, ref:{kind:"graphic" as const,index}})),
    ...labels.map((item,index)=>({item, ref:{kind:"label" as const,index}})),
  ];
  const [selected, setSelected] = useState<ElementRef | null>(null);
  const current = elements.find(row=>same(selected,row.ref)) ?? elements[0];
  const item = current?.item;
  const graphic = item && "texture" in item ? item : undefined;
  const label = item && "binding" in item ? item : undefined;
  const assets = project.assets.filter(isImage);
  const [materials, setMaterials] = useState<string[]>([]);
  useEffect(()=>{
    let active = true;
    invoke<{files:string[]}>("materialLibrary",{projectPath:project.path}).then(data=>{
      if (active) setMaterials(data.files);
    }).catch(()=>{if(active) setMaterials([]);});
    return ()=>{active=false;};
  }, [project.path]);

  const [adding, setAdding] = useState(false);
  const [kind, setKind] = useState<ElementType>("graphic");
  const [assetChoice, setAssetChoice] = useState("");
  const [variableChoice, setVariableChoice] = useState("");
  const [newName, setNewName] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState("");
  const request = useRef<symbol | null>(null);
  useLayoutEffect(()=>()=>{request.current=null;}, []);
  const asset = assets.includes(assetChoice) ? assetChoice : assets.find(f=>f===selectedAsset) ?? assets[0] ?? "";
  const variable = variables.find(v=>v.id===variableChoice) ?? variables[0];
  const wantsNew = kind==="variable" && !!onCreateVariable && (variableChoice===NEW_VARIABLE || !variable);
  const [sizeIndex, setSizeIndex] = useState(project.config.starter==="depot" ? 0 : 1);
  const size = sizes[sizeIndex];
  const frame = useRef<HTMLDivElement>(null);
  const [dragPosition, setDragPosition] = useState<XY | null>(null);
  const drag = useRef<{id:number; ref:ElementRef; original:Item; point:XY; scale:XY} | null>(null);
  const health = healthMaximum ?? project.documents?.[project.activeLevel]?.mechanics?.combat?.health ?? project.document?.mechanics?.combat?.health ?? 5;
  const builtInHealth = supportsLabels && supportsHealth && healthMaximum !== undefined && !labels.some(row=>row.binding==="health");
  const healthLayout = {anchor:"TOP_RIGHT",position:{x:Math.round(12*size.h/360),y:Math.round(46*size.h/360)},
    height:Math.round(10*size.h/360),color:"#ffedc7"};
  function customizeHealth() {
    addItem({...healthLayout,name:uniqueName("Health",elements.map(row=>row.item)),binding:"health",text:"HP"});
  }

  function patch(ref: ElementRef, updates: ElementPatch) {
    if (ref.kind === "graphic") onChange({...value,hud:graphics.map((row,i)=>i===ref.index ? {...row,...updates} : row)});
    else onChange({...value,hud_labels:labels.map((row,i)=>i===ref.index ? {...row,...updates} : row)});
  }
  function change(updates: ElementPatch) {
    if (current) patch(current.ref,updates);
  }
  function addItem(next: Item) {
    if ("texture" in next) {
      setSelected({kind:"graphic",index:graphics.length});
      onChange({...value,hud:[...graphics,next]});
    } else {
      setSelected({kind:"label",index:labels.length});
      onChange({...value,hud_labels:[...labels,next]});
    }
    setAdding(false);
  }
  function add(boundVariable = variable) {
    const taken = elements.map(row=>row.item);
    const height = kind==="graphic" ? 64 : 16;
    let y = 12;
    const occupied = taken.filter(row=>(row.anchor??"TOP_LEFT")==="TOP_LEFT").sort((a,b)=>(a.position?.y??0)-(b.position?.y??0));
    for (const row of occupied) {
      const top = row.position?.y ?? 0, bottom = top + (row.height ?? 64);
      if (top >= y+height+6) break;
      if (bottom >= y) y = bottom+6;
    }
    const origin = {anchor:"TOP_LEFT",position:{x:12,y:Math.min(y,size.h-height-12)}};
    if (kind === "graphic" && asset) {
      const name = uniqueName(fileName(asset).replace(/\.[^.]+$/, ""), taken);
      addItem({...origin,name,texture:asset,width:64,height:64});
    } else if (kind !== "graphic" && (kind !== "variable" || boundVariable)) {
      if (kind==="health" && builtInHealth) {customizeHealth(); return;}
      const caption = kind==="health" ? "HP" : kind==="variable" ? boundVariable?.name || boundVariable?.id || "" : "Text";
      const name = uniqueName(kind==="health" ? "Health" : caption, taken);
      addItem({...origin,name,binding:kind,text:caption,height:16,color:"#ffffff",...(kind==="variable"?{variable:boundVariable?.id}:{})});
    }
  }
  const latestAdd = useRef(add);
  latestAdd.current = add;
  async function submitElement() {
    if (!wantsNew || !onCreateVariable) {add(); return;}
    if (request.current || !newName.trim()) return;
    const token = Symbol();
    request.current = token;
    setCreating(true);
    setCreateError("");
    try {
      const created = await onCreateVariable(newName.trim());
      if (request.current!==token) return;
      setVariableChoice(created.id);
      setNewName("");
      latestAdd.current(created);
    } catch (err) {
      if (request.current===token) setCreateError(err instanceof Error ? err.message : String(err));
    } finally {
      if (request.current===token) {request.current=null;setCreating(false);}
    }
  }
  function showForm(open: boolean) {
    if (creating) return;
    setCreateError("");
    setNewName("");
    setAdding(open);
  }
  function duplicate() {
    if (item) addItem({...structuredClone(item),position:{x:(item.position?.x??0)+12,y:(item.position?.y??0)+12},
      name:uniqueName(titleOf(item)+" copy",elements.map(row=>row.item))});
  }
  function remove() {
    if (!current) return;
    const {kind,index} = current.ref;
    setSelected({kind,index:Math.min(index, (kind==="graphic"?graphics:labels).length-2)});
    if (kind==="graphic") onChange({...value,hud:graphics.filter((_,i)=>i!==index)});
    else onChange({...value,hud_labels:labels.filter((_,i)=>i!==index)});
  }
  function begin(e: PointerEvent<HTMLButtonElement>, ref: ElementRef, row: Item) {
    if (e.button!==0 || !frame.current) return;
    const rect = frame.current.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    setSelected(ref);
    setDragPosition(null);
    drag.current = {id:e.pointerId,ref,original:row,point:{x:e.clientX,y:e.clientY},scale:{x:size.w/rect.width,y:size.h/rect.height}};
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function positionAt(e: PointerEvent<HTMLButtonElement>) {
    const d = drag.current;
    if (!d || d.id!==e.pointerId) return null;
    const anchor = anchors[d.original.anchor] ?? anchors.TOP_LEFT;
    const start = d.original.position ?? {x:0,y:0};
    return {x:start.x+Math.round((e.clientX-d.point.x)*d.scale.x)*(anchor.x===1?-1:1),
      y:start.y+Math.round((e.clientY-d.point.y)*d.scale.y)*(anchor.y===1?-1:1)};
  }
  function end(e: PointerEvent<HTMLButtonElement>) {
    const d = drag.current, next = positionAt(e);
    if (d && next && (d.ref.kind==="graphic"?graphics:labels)[d.ref.index]===d.original) {
      const start = d.original.position ?? {x:0,y:0};
      if (next.x!==start.x || next.y!==start.y) patch(d.ref,{position:next});
    }
    drag.current = null;
    setDragPosition(null);
  }
  const blocked = (kind==="graphic" ? !asset || graphics.length>=128 : labels.length>=128) ||
    (kind==="variable" && (!supportsVariables || (wantsNew ? !newName.trim() : !variable))) || (kind==="health" && !supportsHealth);

  return <section className="hud-editor" aria-label="HUD editor"><div className="hud-editor-layout">
    <div className="hud-overview">
      <section className="hud-preview">
        <div className="hud-heading"><h3>Layout preview</h3>
          <select aria-label="Preview resolution" value={sizeIndex} onChange={e=>setSizeIndex(Number(e.target.value))}>
            {sizes.map((preset,i)=><option key={i} value={i}>{preset.w} × {preset.h}</option>)}
          </select>
        </div>
        <div ref={frame} role="group" className="hud-frame" aria-label="HUD layout preview"
          style={{aspectRatio:size.w+"/"+size.h,"--hud-aspect":size.w/size.h} as CSSProperties}>
          {builtInHealth && <button type="button" className="hud-built-in" title="Customize player health"
            aria-label="Customize player health in preview" disabled={labels.length>=128} onClick={customizeHealth}
            style={{right:healthLayout.position.x/size.w*100+"%",top:healthLayout.position.y/size.h*100+"%",
              width:(("HP "+health+"/"+health).length*healthLayout.height)/size.w*100+"%",height:healthLayout.height/size.h*100+"%"}}>
            <svg viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true"><text x="0" y="9" fontFamily="monospace"
              fontSize="10" textLength="100" lengthAdjust="spacingAndGlyphs" fill={healthLayout.color}>HP {health}/{health}</text></svg>
          </button>}
          {elements.map(({item:row,ref})=>{
            const p = dragPosition && same(drag.current?.ref??null,ref) ? dragPosition : row.position ?? {x:0,y:0};
            const a = anchors[row.anchor] ?? anchors.TOP_LEFT;
            const image = "texture" in row;
            const text = image ? "" : Array.from(sampleText(row,variables,health),ch=>/^[ -~\n]$/.test(ch)?ch:"?").join("");
            const lines = text.split("\n"), h = row.height ?? (image ? 64 : 16), lineHeight = h/lines.length;
            const w = image ? row.width ?? 64 : Math.max(1,...lines.map(line=>line.length))*lineHeight;
            const x = (size.w-w)*a.x + (a.x===1?-1:1)*p.x, y = (size.h-h)*a.y + (a.y===1?-1:1)*p.y;
            const style: CSSProperties = {left:x/size.w*100+"%",top:y/size.h*100+"%",width:w/size.w*100+"%",height:h/size.h*100+"%",
              transform:image && row.rotation ? "rotate("+(-row.rotation)+"deg)" : undefined};
            const key = ref.kind+"-"+ref.index, selectedRow = same(current?.ref??null,ref);
            return <button key={key} type="button" className="hud-handle" aria-label={"Move "+titleOf(row)} aria-pressed={selectedRow} style={style}
              onPointerDown={e=>begin(e,ref,row)} onPointerMove={e=>{if(drag.current?.id===e.pointerId) setDragPosition(positionAt(e));}}
              onPointerUp={end} onLostPointerCapture={()=>{drag.current=null;setDragPosition(null);}} onClick={()=>setSelected(ref)}
              onKeyDown={e=>{
                const dx = Number(e.key==="ArrowRight") - Number(e.key==="ArrowLeft");
                const dy = Number(e.key==="ArrowDown") - Number(e.key==="ArrowUp");
                if (!dx && !dy) return;
                e.preventDefault(); e.stopPropagation(); setSelected(ref);
                const increment = e.shiftKey ? 10 : 1;
                patch(ref,{position:{x:p.x+dx*increment*(a.x===1?-1:1),y:p.y+dy*increment*(a.y===1?-1:1)}});
              }}>
              {image ? (project.assetURLs[row.texture] ? <img draggable={false} src={project.assetURLs[row.texture]} alt="" style={{opacity:row.opacity??1}}/> :
                <span className="hud-missing" title={"Missing artwork · "+row.texture}><Icon name="asset" size={14}/></span>) :
                <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-hidden="true" style={{opacity:row.opacity??1}}>
                  {lines.map((line,i)=>line&&<text key={i} x="0" y={(i+.85)*lineHeight} fontFamily="monospace" fontSize={lineHeight} xmlSpace="preserve"
                    fill={row.color??"#ffffff"} textLength={line.length*lineHeight} lengthAdjust="spacingAndGlyphs">{line}</text>)}
                </svg>}
            </button>;
          })}
        </div>
        {elements.length>0 && <p className="hud-note">Drag to position. Use the arrow keys for 1 px adjustments.</p>}
      </section>
      <section className="hud-elements">
        <div className="hud-heading"><div><h3>HUD elements</h3>{roomName&&<small>{roomName}</small>}</div>
          <button type="button" disabled={creating} aria-expanded={adding} onClick={()=>showForm(!adding)}><Icon name="plus" size={14}/>Add element</button>
        </div>
        {adding && <div className="hud-create">
          <label>Element type<select value={kind} disabled={creating} onChange={e=>{setKind(e.target.value as ElementType);setCreateError("");}}>
            {Object.entries(kinds).filter(([k])=>(k==="graphic"||supportsLabels)&&(k!=="health"||supportsHealth)&&(k!=="variable"||supportsVariables)).map(([k,title])=><option key={k} value={k}>{title}</option>)}
          </select></label>
          {kind==="graphic" && (assets.length ? <label>New artwork<select value={asset} onChange={e=>setAssetChoice(e.target.value)}>
            {assets.map(f=><option key={f}>{f}</option>)}</select></label> :
            <div className="hud-note">Import a PNG or SVG in Files &amp; Sprites.{onImport&&<button type="button" onClick={onImport}>Import artwork</button>}</div>)}
          {kind==="variable" && variables.length>0 && <label>New variable<select disabled={creating} value={wantsNew?NEW_VARIABLE:variable?.id}
            onChange={e=>{setVariableChoice(e.target.value);setCreateError("");}}>
            {variables.map(v=><option key={v.id} value={v.id}>{v.name||v.id}</option>)}
            {onCreateVariable&&<option value={NEW_VARIABLE}>Create new variable…</option>}</select></label>}
          {wantsNew && <label>Variable name<input disabled={creating} value={newName} placeholder="Wood"
            onChange={e=>{setNewName(e.target.value);setCreateError("");}}/></label>}
          {kind==="variable" && !variables.length && !onCreateVariable && <p className="hud-note">Create a variable in Rules to display its value.</p>}
          {createError && <p className="hud-create-error" role="alert">{createError}</p>}
          {kind==="health"&&<p className="hud-note">Uses the room’s player health mechanic.</p>}
          <div className="hud-actions"><button type="button" disabled={blocked||creating} onClick={()=>void submitElement()}>
            {creating ? "Creating counter…" : wantsNew ? "Create and add counter" : "Add to HUD"}</button>
            <button type="button" disabled={creating} onClick={()=>showForm(false)}>Cancel</button></div>
        </div>}
        {elements.length ? <ul className="hud-list">{elements.map(({item:row,ref})=><li key={ref.kind+"-"+ref.index}>
          <button type="button" aria-label={"Select "+titleOf(row)} aria-pressed={same(current?.ref??null,ref)} onClick={()=>setSelected(ref)}>
            <span className="hud-thumbnail">{("texture" in row && project.assetURLs[row.texture]) ? <img src={project.assetURLs[row.texture]} alt=""/> :
              <Icon name={"texture" in row ? "asset" : row.binding==="variable" ? "rules" : "rectangle"} size={16}/>}</span>
            <span className="hud-identity"><strong>{titleOf(row)}</strong><small>{kinds[elementKind(row)]}</small></span>
          </button></li>)}</ul> : !builtInHealth && <p className="hud-empty">No HUD elements in this layout.</p>}
        {builtInHealth && <div className="hud-default"><div><strong>Player health</strong><small>Built-in readout</small></div>
          <button type="button" disabled={labels.length>=128} onClick={customizeHealth}>Customize player health</button></div>}
        {supportsLabels && supportsVariables && onEditVariables && <button type="button" className="hud-link" onClick={onEditVariables}>Manage variables</button>}
        {onEditScreens && <button type="button" className="hud-link" onClick={onEditScreens}>Edit campaign screens</button>}
      </section>
    </div>
    {item && current && <section className="hud-properties" key={current.ref.kind+current.ref.index}>
      <div className="hud-heading"><h3>{titleOf(item)}</h3><div className="hud-actions">
        <button type="button" aria-label="Duplicate element" disabled={(graphic?graphics:labels).length>=128} onClick={duplicate}><Icon name="copy" size={14}/>Duplicate</button>
        <button type="button" aria-label="Delete element" onClick={remove}><Icon name="trash" size={14}/>Delete</button>
      </div></div>
      <div className="hud-property-groups"><div className="hud-fields">
        <label>Name<input value={item.name??""} onChange={e=>change({name:e.target.value})}/></label>
        {graphic && <><label>HUD artwork<select value={graphic.texture} onChange={e=>change({texture:e.target.value})}>
          {!assets.includes(graphic.texture)&&<option value={graphic.texture}>Missing · {graphic.texture}</option>}
          {assets.map(f=><option key={f}>{f}</option>)}</select></label>
          <label>HUD material<select value={graphic.material??""} onChange={e=>change({material:e.target.value||undefined})}>
            <option value="">Default shader</option>
            {graphic.material && !materials.includes(graphic.material) && <option>{graphic.material}</option>}
            {materials.map(f=><option key={f}>{f}</option>)}</select></label></>}
        {label && <><label>{label.binding==="text"?"Text":"Label"}{label.binding==="text"
          ? <textarea rows={2} value={label.text} onChange={e=>change({text:e.target.value})}/>
          : <input value={label.text} onChange={e=>change({text:e.target.value})}/>}</label>
          {label.binding==="variable" && <label>Variable<select value={label.variable??""} onChange={e=>change({variable:e.target.value})}>
            {!variables.some(v=>v.id===label.variable)&&<option value={label.variable??""}>Missing · {label.variable}</option>}
            {variables.map(v=><option key={v.id} value={v.id}>{v.name||v.id}</option>)}</select></label>}
          <label>Text color<input type="color" value={label.color??"#ffffff"} onChange={e=>change({color:e.target.value})}/></label></>}
      </div><div className="hud-fields">
        <label>Anchor<select value={item.anchor??"TOP_LEFT"} onChange={e=>change({anchor:e.target.value})}>
          {Object.entries(anchors).map(([id,a])=><option key={id} value={id}>{a.title}</option>)}</select></label>
        <div className="hud-numbers">{(["x","y"] as const).map(axis=><NumberField key={axis} label={"Inset "+axis.toUpperCase()} value={item.position?.[axis]??0}
          change={n=>change({position:{x:item.position?.x??0,y:item.position?.y??0,[axis]:n}})}/>)}
          {graphic && <NumberField label="Width" min={.1} value={graphic.width??64} change={width=>change({width})}/>}
          <NumberField label="Height" min={0.1} value={item.height??(graphic?64:16)} change={height=>change({height})}/>
          {graphic && <NumberField label="Rotation" value={graphic.rotation??0} change={rotation=>change({rotation})}/>}
          <NumberField label="Opacity" min={0} max={1} value={item.opacity??1} change={opacity=>change({opacity})}/>
        </div></div></div>
    </section>}
  </div></section>;
}
