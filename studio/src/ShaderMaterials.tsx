import { useEffect, useRef, useState } from "react";
import { invoke, type Clip, type Project, type Region } from "./data";
import "./shader-materials.css";
import type {CameraEffectsDocument} from "./rendering2d";
import {MaterialUniforms,type UniformField} from "./MaterialUniforms";
import {ShaderAIDraft} from "./ShaderAIDraft";
import {MaterialUsage} from "./MaterialUsage";
import {ShaderIncludes,type ShaderSource} from "./ShaderIncludes";

const presets = {
  Identity: { source: "return color;", parameters: [1, 1, 1, 1] },
  Grayscale: { source: "float gray = dot(color.rgb, float3(0.2126, 0.7152, 0.0722));\nreturn float4(lerp(color.rgb, gray.xxx, saturate(params.x)), color.a);", parameters: [1, 0, 0, 0] },
  Tint: { source: "return float4(lerp(color.rgb, color.rgb * params.rgb, saturate(params.w)), color.a);", parameters: [0.55, 0.8, 1, 1] },
  Pulse: { source: "float glow = (0.5 + 0.5 * sin(time * params.w)) * 0.45;\nreturn float4(lerp(color.rgb, params.rgb, glow), color.a);", parameters: [1, 0.7, 0.25, 4] },
  "Scan lines": { source: "float band = 0.5 + 0.5 * cos(uv.y * params.x * 6.28318);\nreturn float4(color.rgb * (1.0 - saturate(params.y) * band), color.a);", parameters: [12, 0.35, 0, 0] },
  Pixelate: { source: "float2 cells = max(params.xy, 1);\nreturn sample_at((floor(uv * cells) + 0.5) / cells);", parameters: [40, 24, 0, 0] },
  "Color separation": { source:"float2 offset = float2(params.x, 0);\nreturn float4(sample_at(uv + offset).r, color.g, sample_at(uv - offset).b, color.a);", parameters:[0.005,0,0,0] },
  "Hit flash": {source: "return float4(lerp(color.rgb, params.rgb, saturate(params.w)), color.a);", parameters:[1, .92, .8, .8]},
  Outline: {source: "float2 d = texel_size * max(1, params.w);\nfloat rim = max(max(sample_at(uv + float2(d.x,0)).a, sample_at(uv - float2(d.x,0)).a), max(sample_at(uv + float2(0,d.y)).a, sample_at(uv - float2(0,d.y)).a));\nreturn float4(lerp(params.rgb, color.rgb, color.a), max(color.a, rim));",parameters:[.15,.08,.25,1]},
  Dissolve: {source: "float2 cell = floor(uv * max(params.y, 1));\nfloat noise = frac(sin(dot(cell, float2(12.9898, 78.233))) * 43758.5453);\nreturn float4(color.rgb, color.a * step(params.x, noise));",parameters:[.4,48,0,0]},
  Water: {source: "float wave = sin(uv.y * params.y + time * params.z);\nreturn sample_at(uv + float2(wave * params.x, 0));",parameters:[.018,24,3,0]},
  "Palette bands": {source: "float steps = max(1, round(params.x) - 1);\nreturn float4(round(saturate(color.rgb) * steps) / steps, color.a);",parameters:[4,0,0,0]},
  Underwater: {source: "float2 offset = params.x * float2(sin(uv.y * 32 + time * params.y), cos(uv.x * 20 + time * params.y));\nfloat4 water = sample_at(uv + offset);\nreturn float4(lerp(water.rgb, water.rgb * float3(.45,.82,1) + float3(0,.08,.12), saturate(params.z)), water.a);",parameters:[.008,2,.8,0]},
};
type Material = {file:string; source:string; sourceFile?:string; sourceRevision?:string|null; changedSources?:string[]; usedBy?:string[]; readOnly?:boolean;
  parameters:number[]; textures:(string|null)[];uniforms:UniformField[];revision:string};
type Library = {files:string[]; sources:string[]; document:Material | null; undoId?:string};
type Props = {project:Project; material?:string; onAssign?:(file:string)=>void; texture?:string;region?:Region;clip?:Clip;targetLabel?:string;
  cameraSettings?:CameraEffectsDocument; onCameraSettingsChange?:(value:CameraEffectsDocument)=>void};
const label = (file:string) => file.replace(/^materials\//, "").replace(/\.material\.json$/, "");

export function ShaderMaterials({project, material, onAssign, texture, region,clip,targetLabel="sprite",cameraSettings={}, onCameraSettingsChange}:Props) {
  const [intent,setIntent]=useState<"object"|"screen">("object");
  const [cameraView,setCameraView]=useState<"all"|"left"|"right">("all");
  const [cameraStage,setCameraStage]=useState<"effects"|"after_hud_effects">("effects");
  const [time,setTime]=useState(0);
  const cameraEffects=(cameraView==="all"?cameraSettings:cameraSettings.view_effects?.[cameraView])?.[cameraStage]??[];
  function onCameraEffectsChange(files:string[]){
    const next=structuredClone(cameraSettings);
    const stack=cameraView==="all"?next:((next.view_effects??={})[cameraView]??={});
    if(files.length)stack[cameraStage]=files;else delete stack[cameraStage];
    onCameraSettingsChange?.(next);
  }
  const [files,setFiles] = useState<string[]>([]);
  const [opened,setOpened] = useState<Material | null>(null);
  const [name,setName] = useState("my-material");
  const [source,setSource] = useState(presets.Identity.source);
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
    setSource(doc?.source ?? presets.Identity.source);
    setSourceFile(doc?.sourceFile??"");setSourceRevision(doc?.sourceRevision??null);
    setParameters((doc?.parameters ?? presets.Identity.parameters).map(String));
    setTextures(doc?.textures??[null,null]);setUniforms(doc?.uniforms??[]);
    setPreview("");
  };
  function open(file="") {
    const request = ++revision.current;
    setBusy(true); setStatus("");
    invoke<Library>("materialLibrary",{projectPath,file}).then(result => {
      if (request !== revision.current) return;
      setFiles(result.files); setSources(result.sources);setDocument(result.document);
    }).catch(error=>{if (request === revision.current) setStatus(String(error.message));})
      .finally(()=>{if (request === revision.current) setBusy(false);});
  }
  useEffect(()=>{
    open(material);
    return ()=>{revision.current++;};
  },[projectPath,material]);
  useEffect(()=>{setUndo([]);setRedo([]);},[projectPath]);
  const dirty = !!opened?.changedSources?.length || source !== (opened?.source ?? presets.Identity.source) || sourceFile!==(opened?.sourceFile??"") ||
    parameters.some((value,index)=>Number(value) !== (opened?.parameters ?? presets.Identity.parameters)[index]) ||
    JSON.stringify(textures)!==JSON.stringify(opened?.textures??[null,null]) || JSON.stringify(uniforms)!==JSON.stringify(opened?.uniforms??[]);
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
        const effect=kind==="original"?{source:presets.Identity.source}:opened?.readOnly?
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
        setFiles(result.files);setSources(result.sources);setDocument(result.document);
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
  return <section className="shader-materials" aria-label="Shader materials">
    <label>Material <select value={opened?.file ?? ""} onChange={e=>open(e.target.value)} disabled={busy}>
      <option value="">New material</option>{files.map(file=><option key={file} value={file}>{label(file)}</option>)}
    </select></label>
    <MaterialUsage files={opened?.usedBy}/>
    {opened?.readOnly&&<small>Shared from another catalog scene. Edit its source there or make a unique copy here.</small>}
    {!opened?.readOnly&&!!opened?.changedSources?.length&&<small>Compile to update changes from {opened.changedSources.join(", ")}.</small>}
    <div style={{display:"contents"}} inert={opened?.readOnly}>
    {!opened && <label>File name <input value={name} onChange={e=>setName(e.target.value)} placeholder="my-material" pattern="[a-z0-9][a-z0-9_-]{0,59}" /></label>}
    <label>Shader source<select value={sourceFile} disabled={busy} onChange={e=>void chooseSource(e.target.value)}>
      <option value="">New source · shaders/{name.trim()}.hlsl</option>{sources.filter(f=>/\.hlsl$/i.test(f) && (f===sourceFile||!f.includes("/catalog-shared/"))).map(f=><option key={f}>{f}</option>)}
    </select></label>
    {!opened&&<label>Shader type<select aria-label="Shader type" value={intent} onChange={e=>setIntent(e.target.value as typeof intent)}>
      <option value="object">Object</option><option value="screen">Screen effect</option></select></label>}
    <label>Start from <select defaultValue="" onChange={event=>{
      const preset = presets[event.target.value as keyof typeof presets];
      if (preset) {setSource(preset.source); setParameters(preset.parameters.map(String)); setPreview("");}
      event.target.value="";
    }}><option value="">Choose a preset</option>{Object.keys(presets).filter(key=>opened||
      (intent==="object"?!["Underwater","Scan lines"].includes(key):!["Hit flash","Dissolve","Outline"].includes(key)))
      .map(key=><option key={key}>{key}</option>)}</select></label>
    <label>Fragment body · HLSL <textarea spellCheck={false} value={source} rows={7}
      onChange={e=>{setSource(e.target.value);setPreview("");}} /></label>
    <ShaderAIDraft projectPath={projectPath} sourceFile={entryFile} source={source} uniforms={uniforms} onReview={code=>{setSource(code);setPreview("");}}/>
    <ShaderIncludes key={projectPath+helperVersion} files={sources.filter(f=>!f.includes("/catalog-shared/"))} projectPath={projectPath} disabled={busy} onSave={saveHelper}/>
    <small>Return RGBA using <code>color</code>, local <code>uv</code>, simulation <code>time</code> in seconds and <code>params</code>.
      Use <code>sample_at(uv)</code> for the source, <code>texel_size</code> for local pixel size and <code>source_bounds</code> for atlas UV bounds.</small>
    <fieldset><legend>Parameters</legend>{["X","Y","Z","W"].map((axis,i)=><label key={axis}>{axis}<input type="number" step="any"
      value={parameters[i]} onChange={e=>{setParameters(parameters.map((v,j)=>i===j?e.target.value:v));setPreview("");}} /></label>)}</fieldset>
    <MaterialUniforms fields={uniforms} change={setUniforms} values={parameters} changeValues={setParameters}/>
    <details><summary>Texture inputs</summary>{["A","B"].map((name,i)=><label key={name}>Texture {name} · sample_{name.toLowerCase()}(uv)
      <select value={textures[i]??""} onChange={e=>setTextures(textures.map((t,j)=>i===j?e.target.value||null:t))}>
        <option value="">White</option>{project.assets.filter(f=>/\.(png|svg)$/i.test(f)).map(f=><option key={f}>{f}</option>)}</select></label>)}</details>
    </div>
    <label>Shader preview time (s)<input type="number" min={0} max={120} step={.1} value={time}
      onChange={e=>{if(Number.isFinite(e.currentTarget.valueAsNumber))setTime(e.currentTarget.valueAsNumber);}}/></label>
    <div className="shader-actions"><button disabled={busy} onClick={()=>void action("preview")}>Preview shader</button>
      <button disabled={busy} onClick={()=>void action("original")}>Preview original</button>
      {!opened?.readOnly&&<button disabled={busy || (!opened && !/^[a-z0-9][a-z0-9_-]{0,59}$/.test(name.trim()))} onClick={()=>void action("save")}>Compile &amp; save</button>}
      {opened&&<button disabled={busy||dirty} onClick={()=>void action("unique")}>Make unique</button>}
      {!!undo.length&&<button disabled={busy} onClick={()=>void action("undo")}>Undo material edit</button>}
      {!!redo.length&&<button disabled={busy} onClick={()=>void action("redo")}>Redo material edit</button>}
    </div>
    {preview && <img src={preview} alt="Native shader preview" width={160} height={128} />}
    {onAssign && <div className="shader-actions"><button disabled={!opened || busy || dirty || material===opened.file}
      onClick={()=>opened&&onAssign(opened.file)}>Assign to {targetLabel}</button>
      {material && <button disabled={busy} onClick={()=>onAssign("")}>Clear assignment</button>}</div>}
    {onCameraSettingsChange && <div className="shader-camera"><strong>Camera effects</strong>
      <label>Camera target<select value={cameraView} onChange={e=>setCameraView(e.target.value as typeof cameraView)}>
        <option value="all">All game cameras</option><option value="left">Left split camera</option><option value="right">Right split camera</option></select></label>
      <label>Apply effect<select value={cameraStage} onChange={e=>setCameraStage(e.target.value as typeof cameraStage)}>
        <option value="effects">Before HUD</option><option value="after_hud_effects">After HUD</option></select></label>
      {cameraEffects.map((file,i)=><div key={i} className="shader-actions"><span>{i+1}. {label(file)}</span>
        <button aria-label={"Move "+label(file)+" earlier"} disabled={!i} onClick={()=>{
          const next=cameraEffects.slice(); [next[i-1],next[i]]=[next[i],next[i-1]]; onCameraEffectsChange(next);
        }}>↑</button>
        <button aria-label={"Move "+label(file)+" later"} disabled={i===cameraEffects.length-1} onClick={()=>{
          const next=cameraEffects.slice(); [next[i],next[i+1]]=[next[i+1],next[i]]; onCameraEffectsChange(next);
        }}>↓</button>
        <button aria-label={"Remove "+label(file)+" camera effect"} onClick={()=>onCameraEffectsChange(cameraEffects.filter((_,j)=>i!==j))}>Remove</button>
      </div>)}
      <button disabled={!opened || busy || dirty} onClick={()=>opened&&onCameraEffectsChange([...cameraEffects,opened.file])}>Add to camera</button>
    </div>}
    {status && <output aria-live="polite">{status}</output>}
  </section>;
}
