import { useEffect, useRef, useState } from "react";
import { invoke, type Clip, type Project, type Region } from "./data";
import "./shader-materials.css";
import type {CameraEffectsDocument} from "./rendering2d";
import {MaterialUniforms,UniformValues,type UniformField,type ControlField} from "./MaterialUniforms";
import {ShaderAIDraft} from "./ShaderAIDraft";
import {MaterialUsage} from "./MaterialUsage";
import {ShaderIncludes,type ShaderSource} from "./ShaderIncludes";
import {Icon} from "./Icon";

const slider = (name:string, min:number, max:number, step:number):ControlField => ({name,type:"float",min,max,step});
const rgb = (name:string):ControlField => ({name,type:"vec3",rgb:true});
const presets = {
  Identity: { fields:[slider("opacity",0,1,.01)], source: "return float4(color.rgb, color.a * saturate(params.x));", parameters: [1, 1, 1, 1] },
  Grayscale: { fields:[slider("gray_amount",0,1,.01)], source: "float gray = dot(color.rgb, float3(0.2126, 0.7152, 0.0722));\nreturn float4(lerp(color.rgb, gray.xxx, saturate(params.x)), color.a);", parameters: [1, 0, 0, 0] },
  Tint: { fields:[rgb("tint_color"), slider("tint_strength",0,1,.01)], source: "return float4(lerp(color.rgb, color.rgb * params.rgb, saturate(params.w)), color.a);", parameters: [0.55, 0.8, 1, 1] },
  Pulse: { fields:[rgb("glow_color"), slider("pulse_speed",0,25,.1)], source: "float glow = (0.5 + 0.5 * sin(time * params.w)) * 0.45;\nreturn float4(lerp(color.rgb, params.rgb, glow), color.a);", parameters: [1, 0.7, 0.25, 4] },
  "Scan lines": { fields:[slider("line_count",1,256,1), slider("line_strength",0,1,.01)], source: "float band = 0.5 + 0.5 * cos(uv.y * params.x * 6.28318);\nreturn float4(color.rgb * (1.0 - saturate(params.y) * band), color.a);", parameters: [12, 0.35, 0, 0] },
  Pixelate: { fields:[slider("columns",1,256,1), slider("rows",1,256,1)], source: "float2 cells = max(params.xy, 1);\nreturn sample_at((floor(uv * cells) + 0.5) / cells);", parameters: [40, 24, 0, 0] },
  "Color separation": { fields:[slider("channel_offset",-.1,.1,.001)], source:"float2 offset = float2(params.x, 0);\nreturn float4(sample_at(uv + offset).r, color.g, sample_at(uv - offset).b, color.a);", parameters:[0.005,0,0,0] },
  "Hit flash": { fields:[rgb("flash_color"), slider("flash_strength",0,1,.01)],source: "return float4(lerp(color.rgb, params.rgb, saturate(params.w)), color.a);", parameters:[1, .92, .8, .8]},
  Outline: { fields:[rgb("outline_color"), slider("thickness_px",1,16,1)],source: "float2 d = texel_size * max(1, params.w);\nfloat rim = max(max(sample_at(uv + float2(d.x,0)).a, sample_at(uv - float2(d.x,0)).a), max(sample_at(uv + float2(0,d.y)).a, sample_at(uv - float2(0,d.y)).a));\nreturn float4(lerp(params.rgb, color.rgb, color.a), max(color.a, rim));",parameters:[.15,.08,.25,1]},
  Dissolve: { fields:[slider("dissolve_amount",0,1,.01), slider("grain_density",1,256,1)],source: "float2 cell = floor(uv * max(params.y, 1));\nfloat noise = frac(sin(dot(cell, float2(12.9898, 78.233))) * 43758.5453);\nreturn float4(color.rgb, color.a * step(params.x, noise));",parameters:[.4,48,0,0]},
  Water: { fields:[slider("wave_width",0,.1,.001), slider("wave_frequency",1,100,1), slider("wave_speed",0,20,.1)],source: "float wave = sin(uv.y * params.y + time * params.z);\nreturn sample_at(uv + float2(wave * params.x, 0));",parameters:[.018,24,3,0]},
  "Palette bands": { fields:[slider("band_count",2,32,1)],source: "float steps = max(1, round(params.x) - 1);\nreturn float4(round(saturate(color.rgb) * steps) / steps, color.a);",parameters:[4,0,0,0]},
  Underwater: { fields:[slider("ripple_width",0,.1,.001), slider("ripple_speed",0,20,.1), slider("blue_tint",0,1,.01)],source: "float2 offset = params.x * float2(sin(uv.y * 32 + time * params.y), cos(uv.x * 20 + time * params.y));\nfloat4 water = sample_at(uv + offset);\nreturn float4(lerp(water.rgb, water.rgb * float3(.45,.82,1) + float3(0,.08,.12), saturate(params.z)), water.a);",parameters:[.008,2,.8,0]},
};
function presetFor(source:string) {
  return Object.values(presets).find(preset=>preset.source.trim()===source.trim());
}
function schema(fields:UniformField[]) {return fields.map(({name,type})=>({name,type}));}
function storedFields(doc:Pick<Material,"source"|"uniforms">|null) {
  return doc?.uniforms?.length ? doc.uniforms : schema(presetFor(doc?.source??"")?.fields??[]);
}
function channelNames(fields:UniformField[]) {
  return fields.flatMap(field=>{
    const components={float:"",int:"",bool:"",vec2:"XY",vec3:"XYZ",vec4:"XYZW",color:"RGBA"}[field.type];
    return components?[...components].map(c=>field.name+" "+c):[field.name];
  });
}
export function materialParameterNames(doc:Pick<Material,"source"|"uniforms">|null) {
  return channelNames(storedFields(doc));
}
type Material = {file:string; source:string; sourceFile?:string; sourceRevision?:string|null; changedSources?:string[]; usedBy?:string[]; readOnly?:boolean;
  parameters:number[]; textures:(string|null)[];uniforms:UniformField[];revision:string};
type Library = {files:string[]; sources:string[]; document:Material | null; undoId?:string};
type Props = {project:Project; material?:string; onAssign?:(file:string)=>void; texture?:string;region?:Region;clip?:Clip;targetLabel?:string;scopeName?:string;
  cameraSettings?:CameraEffectsDocument; onCameraSettingsChange?:(value:CameraEffectsDocument)=>void};
const label = (file:string) => file.replace(/^materials\//, "").replace(/\.material\.json$/, "");

const cameras = {all: "All game cameras", left: "Left split camera", right: "Right split camera"} as const;
const stages = {effects: "Before HUD", after_hud_effects: "After HUD"} as const;
type View = keyof typeof cameras;
type Stage = keyof typeof stages;
const views: View[] = ["all", "left", "right"];
const stageKeys: Stage[] = ["effects", "after_hud_effects"];

export function ShaderMaterials({project, material, onAssign, texture, region,clip,targetLabel="sprite",scopeName,cameraSettings={}, onCameraSettingsChange}:Props) {
  const [intent,setIntent]=useState<"object"|"screen">("object");
  const [cameraView,setCameraView]=useState<View>("all");
  const [cameraStage,setCameraStage]=useState<Stage>("effects");
  const [adding,setAdding]=useState(false);
  const [toAdd,setToAdd]=useState("");
  const [editing,setEditing]=useState(false);
  const [time,setTime]=useState(0);
  function effects(view:View, stage:Stage) {
    return (view==="all"?cameraSettings:cameraSettings.view_effects?.[view])?.[stage]??[];
  }
  function changeEffects(view:View, stage:Stage, files:string[]){
    const next=structuredClone(cameraSettings);
    const stack=view==="all"?next:((next.view_effects??={})[view]??={});
    if(files.length)stack[stage]=files;else delete stack[stage];
    if(view!=="all" && next.view_effects && !Object.keys(stack).length){
      delete next.view_effects[view];
      if(!Object.keys(next.view_effects).length) delete next.view_effects;
    }
    onCameraSettingsChange?.(next);
  }
  function moveEffect(view:View, stage:Stage, from:number, to:number) {
    const files=effects(view, stage).slice();
    [files[from], files[to]]=[files[to], files[from]];
    changeEffects(view, stage, files);
  }
  const [files,setFiles] = useState<string[]>([]);
  const [opened,setOpened] = useState<Material | null>(null);
  const [name,setName] = useState("my-material");
  const [source,setSource] = useState("return color;");
  const [sources,setSources]=useState<string[]>([]);
  const [sourceFile,setSourceFile]=useState("");
  const [sourceRevision,setSourceRevision]=useState<string|null>(null);
  const [helperVersion,setHelperVersion]=useState(0);
  const [parameters,setParameters] = useState(presets.Identity.parameters.map(String));
  const [textures,setTextures]=useState<(string|null)[]>([null,null]);
  const [uniforms,setUniforms]=useState<UniformField[]>([]);
  const [preview,setPreview] = useState("");
  const [status,setStatus] = useState("");
  const [busy,setBusy] = useState(false);
  const [undo,setUndo] = useState<string[]>([]), [redo,setRedo] = useState<string[]>([]);
  const revision = useRef(0);
  const projectPath = project.path;
  const setDocument = (doc:Material | null) => {
    setOpened(doc); setName(doc ? label(doc.file) : "my-material");
    setSource(doc?.source ?? "return color;");
    setSourceFile(doc?.sourceFile??"");setSourceRevision(doc?.sourceRevision??null);
    setParameters((doc?.parameters ?? presets.Identity.parameters).map(String));
    setTextures(doc?.textures??[null,null]);setUniforms(storedFields(doc));
    setPreview("");
  };
  function open(file="", edit=false) {
    const request = ++revision.current;
    setBusy(true); setStatus("");
    invoke<Library>("materialLibrary",{projectPath,file}).then(result => {
      if (request !== revision.current) return;
      setFiles(result.files); setSources(result.sources);setDocument(result.document);
      setEditing(edit && (!file || !!result.document));
      if (file && !result.document) setStatus("This material is no longer in the library.");
    }).catch(error=>{if (request === revision.current) setStatus(String(error.message));})
      .finally(()=>{if (request === revision.current) setBusy(false);});
  }
  useEffect(()=>{
    setEditing(false);setAdding(false);setToAdd("");
    setCameraView("all");setCameraStage("effects");
    open();
    return ()=>{revision.current++;};
  },[projectPath]);
  useEffect(()=>{setUndo([]);setRedo([]);},[projectPath]);
  const draftChanged = (!opened && name!=="my-material") || source !== (opened?.source ?? "return color;") || sourceFile!==(opened?.sourceFile??"") ||
    parameters.some((value,index)=>value.trim()==="" || Number(value) !== (opened?.parameters ?? presets.Identity.parameters)[index]) ||
    JSON.stringify(textures)!==JSON.stringify(opened?.textures??[null,null]) || JSON.stringify(uniforms)!==JSON.stringify(storedFields(opened));
  const dirty = draftChanged || !!opened?.changedSources?.length;
  const lockSelection = busy || (editing && draftChanged);
  const params = parameters.map(value=>value.trim() === "" ? NaN : Number(value));
  const entryFile=sourceFile||"shaders/"+name.trim()+".hlsl";
  async function chooseSource(file:string) {
    if (!file) {setSourceFile("");setSourceRevision(null);setPreview("");return;}
    const request=++revision.current;
    setBusy(true);setStatus("");
    try{
      const value=await invoke<ShaderSource>("materialSourceRead",{projectPath,file});
      if(request===revision.current){setSourceFile(value.file);setSource(value.text??"");setSourceRevision(value.revision);setPreview("");}
    }catch(e){if(request===revision.current)setStatus(e instanceof Error?e.message:String(e));}
    finally{if(request===revision.current)setBusy(false);}
  }
  async function saveHelper(file:string,text:string,expected:string|null) {
    const request=++revision.current;
    setBusy(true);setStatus("");
    try{
      const result=await invoke<Library>("materialIncludeSave",{projectPath,file,text,revision:expected,material:opened?.file});
      if(request!==revision.current)return false;
      setFiles(result.files);setSources(result.sources);setOpened(result.document);setPreview("");
      if(result.undoId){setUndo([...undo,result.undoId]);setRedo([]);}
      setStatus("Shader helper saved.");return true;
    }catch(e){if(request===revision.current)setStatus(e instanceof Error?e.message:String(e));return false;}
    finally{if(request===revision.current)setBusy(false);}
  }
  async function action(kind:"save" | "preview" | "original" | "undo" | "redo" | "unique") {
    const request = ++revision.current;
    setBusy(true); setStatus("");
    try {
      if ((kind === "save" || kind === "preview") && params.some(v=>!Number.isFinite(v))) throw Error("Enter a number for each parameter.");
      if (kind === "preview" || kind==="original") {
        const frames=clip?.frames??[],duration=frames.reduce((total,f)=>total+f.seconds,0);
        let seconds=duration&&clip?.loop ? time%duration : time;
        const frame=frames.find(f=>{if(seconds<f.seconds)return true;seconds-=f.seconds;return false;})??frames.at(-1);
        const effect=kind==="original"?{source:"return color;"}:opened?.readOnly?
          {compiledMaterial:opened.file}:{source,sourceFile:entryFile,parameters:params,textures,uniforms};
        const result = await invoke<{image:string;driver:string}>("materialPreview",{...effect,projectPath,
          texture:frame?.texture??texture,region:frame?.region??region,seconds:time});
        if (request === revision.current) { setPreview(result.image); setStatus((kind==="original"?"Original artwork rendered on ":"Preview rendered on ") + result.driver + "."); }
      } else {
        const result = kind === "unique"?await invoke<Library>("materialUnique",{projectPath,file:opened?.file,revision:opened?.revision}):
          kind !== "save" ? await invoke<Library>("materialUndo",{projectPath,id:(kind === "undo" ? undo : redo).at(-1)}) :
          await invoke<Library>("materialSave",{projectPath, file:opened?.file ?? "materials/"+name.trim()+".material.json",
            revision:opened?.revision,source,sourceFile:entryFile,sourceRevision,parameters:params,textures,uniforms});
        if (request !== revision.current) return;
        setFiles(result.files);setSources(result.sources);setDocument(result.document);setEditing(Boolean(result.document));
        if(kind==="undo"||kind==="redo")setHelperVersion(v=>v+1);
        if (result.undoId) {
          if(kind==="undo"){setUndo(undo.slice(0,-1));setRedo([...redo,result.undoId]);}
          else {setUndo([...undo,result.undoId]);setRedo(kind==="redo"?redo.slice(0,-1):[]);}
        }
        if(kind==="unique"&&result.document&&onAssign)onAssign(result.document.file);
        setStatus(kind==="unique"?"Independent material copy created.":kind === "save" ? "Material compiled and saved." : "Material edit " + (kind==="redo" ? "restored." : "undone."));
      }
    } catch (error) {if (request === revision.current) setStatus(error instanceof Error ? error.message : String(error));}
    finally {if (request === revision.current) setBusy(false);}
  }
  const rows = views.flatMap(view => stageKeys.flatMap(stage => {
    const stack = effects(view, stage);
    return stack.map((file, index) => ({view, stage, stack, file, index}));
  }));
  const parameterNames = channelNames(uniforms);
  const editorElement = useRef<HTMLElement>(null);
  const editorOpener = useRef<HTMLElement | null>(null);
  function showEditor(file = "") {
    editorOpener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (editing && file && file === opened?.file) {
      editorElement.current?.focus();
      return;
    }
    if (!file) setIntent(onCameraSettingsChange && !onAssign ? "screen" : "object");
    open(file, true);
  }
  useEffect(() => {
    if (editing) {
      editorElement.current?.focus({preventScroll:true});
      editorElement.current?.scrollIntoView({block:"nearest"});
    }
  }, [editing, opened?.file]);
  function closeEditor() {
    setEditing(false);
    setDocument(null);
    setStatus("");
    requestAnimationFrame(() => editorOpener.current?.focus());
  }
  return <section className="shader-materials" aria-label="Shader materials">
    <div className="shader-overview">
      {onCameraSettingsChange && <section className="shader-section shader-room-effects" aria-label="Camera effects">
        <div className="shader-section-heading">
          <div><h3>{project.adventure ? "Campaign effects" : "Room effects"}</h3>{scopeName && <small>{scopeName}</small>}</div>
          <button type="button" aria-expanded={adding} disabled={busy || !files.length} onClick={() => {
            setToAdd(opened?.file ?? files[0] ?? ""); setAdding(!adding);
          }}><Icon name={adding ? "close" : "plus"} size={14}/>{adding ? "Cancel" : "Add effect"}</button>
        </div>
        {rows.length ? <div className="shader-effect-list">{rows.map(({view, stage, file, stack, index}) => {
          const effectName = label(file);
          const where = cameras[view] + " · " + stages[stage];
          return <div className="shader-effect-row" key={view + ":" + stage + ":" + index}
            role="group" aria-label={effectName + " · " + where}>
            <div className="shader-effect-identity">
              <button type="button" title={file} aria-label={"Edit " + effectName + " material"} disabled={lockSelection || !files.includes(file)}
                onClick={() => showEditor(file)}><strong>{effectName}</strong></button>
              <small>{where}</small>
            </div>
            <div className="shader-row-actions">
              {stack.length > 1 && <>
                <button type="button" title="Move earlier" aria-label={"Move " + effectName + " earlier"} disabled={index === 0}
                  onClick={() => moveEffect(view, stage, index, index - 1)}><Icon name="up" size={14}/></button>
                <button type="button" title="Move later" aria-label={"Move " + effectName + " later"} disabled={index === stack.length - 1}
                  onClick={() => moveEffect(view, stage, index, index + 1)}><Icon name="down" size={14}/></button>
              </>}
              <button type="button" aria-label={"Remove " + effectName + " camera effect"}
                onClick={() => changeEffects(view, stage, stack.filter((_, i) => i !== index))}><Icon name="trash" size={14}/>Remove</button>
            </div>
          </div>;
        })}</div> : <p className="shader-empty">No camera effects applied.</p>}
        {adding && <div className="shader-add-form">
          <label>Material to add<select value={toAdd} onChange={e => setToAdd(e.target.value)}>
            {files.map(file => <option key={file} value={file}>{label(file)}</option>)}</select></label>
          <label>Camera target<select value={cameraView} onChange={e => setCameraView(e.target.value as View)}>
            {views.map(view => <option key={view} value={view}>{cameras[view]}</option>)}</select></label>
          <label>Apply effect<select value={cameraStage} onChange={e => setCameraStage(e.target.value as Stage)}>
            {stageKeys.map(stage => <option key={stage} value={stage}>{stages[stage]}</option>)}</select></label>
          <button type="button" disabled={!files.includes(toAdd) || busy || (dirty && opened?.file === toAdd)} onClick={() => {
            changeEffects(cameraView, cameraStage, [...effects(cameraView, cameraStage), toAdd]); setAdding(false);
          }}>Add to camera</button>
        </div>}
      </section>}
      <section className="shader-section shader-library" aria-label="Material library">
        <div className="shader-section-heading"><h3>Material library</h3>
          <button type="button" disabled={lockSelection} onClick={() => showEditor()}><Icon name="plus" size={14}/>New material</button></div>
        {files.length ? <div className="shader-library-list">{files.map(file =>
          <button type="button" className="shader-library-item" key={file} aria-label={"Open " + label(file) + " material"}
            aria-pressed={editing && opened?.file === file} disabled={lockSelection} title={file} onClick={() => showEditor(file)}>
            <Icon name="layers" size={15}/><span>{label(file)}</span><Icon name="art" size={13}/>
          </button>)}</div> : <p className="shader-empty">{busy ? "Loading materials…" : "No materials in this project."}</p>}
        {onAssign && material && <div className="shader-object-assignment">
          <span>On {targetLabel} <strong>{label(material)}</strong></span>
          <button type="button" disabled={busy} onClick={() => onAssign("")}>Clear assignment</button>
        </div>}
      </section>
    </div>
    {editing && <section className="shader-editor" aria-label="Material editor" ref={editorElement} tabIndex={-1}>
      <div className="shader-editor-heading">
        <h3>{opened ? label(opened.file) : "New material"}</h3>
        <button type="button" disabled={busy} onClick={closeEditor}>{draftChanged ? "Discard changes" : "Close editor"}</button>
      </div>
      {opened?.readOnly && <small>Shared catalog material. Make a unique copy to edit it here.</small>}
      {!opened?.readOnly && !!opened?.changedSources?.length && <small>Compile to update changes from {opened.changedSources.join(", ")}.</small>}
      <div className="shader-editor-fields" inert={busy || opened?.readOnly}>
        {!opened && <>
          <label>File name<input value={name} onChange={e => setName(e.target.value)} placeholder="my-material" pattern="[a-z0-9][a-z0-9_-]{0,59}"/></label>
          <label>Shader type<select aria-label="Shader type" value={intent} onChange={e => setIntent(e.target.value as typeof intent)}>
            <option value="object">Object</option><option value="screen">Screen effect</option></select></label>
        </>}
        <label>Start from<select defaultValue="" onChange={e => {
          const preset = presets[e.target.value as keyof typeof presets];
          if (preset) {setSource(preset.source); setParameters(preset.parameters.map(String)); setUniforms(schema(preset.fields)); setPreview("");}
          e.target.value="";
        }}><option value="">Choose a preset</option>
          {Object.keys(presets).filter(key => opened || (intent === "object"
            ? !["Underwater", "Scan lines"].includes(key) : !["Hit flash", "Dissolve", "Outline"].includes(key)))
            .map(key => <option key={key}>{key}</option>)}</select></label>
      </div>
      {uniforms.length>0 && <fieldset disabled={busy || opened?.readOnly} className="shader-parameter-grid">
        <legend>Effect settings</legend>
        <UniformValues fields={uniforms} hints={presetFor(source)?.fields} values={parameters}
          change={next=>{setParameters(next);setPreview("");}}/>
      </fieldset>}
      {!opened?.readOnly && <div inert={busy}><ShaderAIDraft projectPath={projectPath} sourceFile={entryFile} source={source}
        uniforms={uniforms} onReview={code => {setSource(code);setPreview("");}}/></div>}
      <details className="shader-source">
        <summary>Shader source</summary>
        <div inert={busy || opened?.readOnly}>
          <label>Shader source<select value={sourceFile} disabled={busy} onChange={e => void chooseSource(e.target.value)}>
            <option value="">New source · shaders/{name.trim()}.hlsl</option>
            {sources.filter(f => /\.hlsl$/i.test(f) && (f === sourceFile || !f.includes("/catalog-shared/")))
              .map(f => <option key={f}>{f}</option>)}</select></label>
          <label>Fragment body · HLSL<textarea spellCheck={false} value={source} rows={7} onChange={e => {
            setSource(e.target.value); setPreview("");
          }}/></label>
          <small>Return RGBA using <code>color</code>, local <code>uv</code>, simulation <code>time</code> and <code>params</code>.
            Use <code>sample_at(uv)</code> for the source, <code>texel_size</code> for local pixel size and <code>source_bounds</code> for atlas UV bounds.</small>
          <ShaderIncludes key={projectPath + helperVersion} files={sources.filter(f => !f.includes("/catalog-shared/"))}
            projectPath={projectPath} disabled={busy} onSave={saveHelper}/>
          <MaterialUniforms fields={uniforms} change={next=>{setUniforms(next);setPreview("");}}/>
          <fieldset className="shader-parameter-grid" disabled={busy || opened?.readOnly}>
            <legend>Raw parameter channels</legend>{["X","Y","Z","W"].map((axis,i) => <label key={axis}>{parameterNames[i] ?? axis}
              <input type="number" step="any" value={parameters[i]} onChange={e => {
                setParameters(parameters.map((v,j) => i === j ? e.target.value : v)); setPreview("");
              }}/></label>)}
          </fieldset>
          <details><summary>Texture inputs</summary>{["A","B"].map((slot,i) => <label key={slot}>Texture {slot} · sample_{slot.toLowerCase()}(uv)
            <select value={textures[i]??""} onChange={e => setTextures(textures.map((t,j) => i === j ? e.target.value || null : t))}>
              <option value="">White</option>{project.assets.filter(f => /\.(png|svg)$/i.test(f)).map(f => <option key={f}>{f}</option>)}
            </select></label>)}</details>
        </div>
      </details>
      <MaterialUsage files={opened?.usedBy}/>
      <div className="shader-editor-footer">
        <label>Shader preview time (s)<input type="number" min={0} max={120} step={.1} value={time}
          onChange={e => {if(Number.isFinite(e.currentTarget.valueAsNumber)) setTime(e.currentTarget.valueAsNumber);}}/></label>
        <div className="shader-actions">
          <button type="button" disabled={busy} onClick={() => void action("preview")}>Preview shader</button>
          <button type="button" disabled={busy} onClick={() => void action("original")}>Preview original</button>
          {!opened?.readOnly && <button type="button" disabled={busy || (!opened && !/^[a-z0-9][a-z0-9_-]{0,59}$/.test(name.trim()))}
            onClick={() => void action("save")}>Compile &amp; save</button>}
          {opened && <button type="button" disabled={busy||dirty} onClick={() => void action("unique")}>Make unique</button>}
          {onAssign && <button type="button" disabled={!opened || busy || dirty || material === opened.file}
            onClick={() => opened && onAssign(opened.file)}>Assign to {targetLabel}</button>}
        </div>
      </div>
      {preview && <img src={preview} alt="Native shader preview" width={160} height={128}/>}
    </section>}
    {(undo.length > 0 || redo.length > 0) && <div className="shader-actions">
      {!!undo.length && <button type="button" disabled={busy || (editing && draftChanged)} onClick={() => void action("undo")}>Undo material edit</button>}
      {!!redo.length && <button type="button" disabled={busy || (editing && draftChanged)} onClick={() => void action("redo")}>Redo material edit</button>}
    </div>}
    {status && <output aria-live="polite">{status}</output>}
  </section>;
}
