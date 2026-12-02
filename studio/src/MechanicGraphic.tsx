import {useEffect,useLayoutEffect,useRef,useState} from "react";
import {createPortal} from "react-dom";
import {ArtImageViewport} from "./ArtImageViewport";
import {AssetGenerationProgress,AssetReferences,mergeReferences} from "./ArtGeneration";
import {errorText,invoke,uid,type ArtReference,type ArtState,type Project,type Version} from "./data";
import {Icon} from "./Icon";
import {TaskDisclosure} from "./TaskDisclosure";
import {isGraphicAsset,type GraphicSlot} from "./mechanicGraphics";
import "./mechanic-graphic.css";

export type MechanicArtAccess = {
  project:Project;
  room:string;
  refresh:(project:Project)=>void;
  busy?:boolean;
  activity?:(running:boolean)=>void;
};

type MechanicGraphicProps = {
  access:MechanicArtAccess;
  slot:GraphicSlot;
  name:string;
  value:string;
  choose:(asset:string)=>void;
  footprint?:{width?:unknown;height?:unknown};
  builtIn?:{kind:string;values?:Record<string,unknown>};
};

type BuiltinImage = {url:string;width:number;height:number};
const previewFields=["width","height","breakable","entity","behavior","side","columns","rows","moveCost"];

function useBuiltinImage(request:string) {
  const [result,setResult]=useState<{request:string;image:BuiltinImage|null;error?:string}>();
  useEffect(()=>{
    if(!request) return;
    let current=true;
    const timer=window.setTimeout(()=>{
      void invoke<BuiltinImage|null>("mechanicPreview",JSON.parse(request)).then(image=>{
        if(current) setResult({request,image});
      }).catch(error=>{
        if(current) setResult({request,image:null,error:errorText(error)});
      });
    },100);
    return ()=>{current=false;window.clearTimeout(timer);};
  },[request]);
  return result?.request===request?result:undefined;
}

export function MechanicGraphic({access,slot,name,value,choose,footprint,builtIn}:MechanicGraphicProps) {
  const {project,refresh}=access;
  const [generating,setGenerating]=useState(false);
  const [importing,setImporting]=useState(false);
  const [issue,setIssue]=useState("");
  const files=project.assets.filter(isGraphicAsset).sort((a,b)=>a.localeCompare(b));
  const request=!value&&builtIn?.kind?JSON.stringify({
    projectPath:project.path,level:access.room,kind:builtIn.kind,slot:slot.id,profile:project.config.artProfile??"pixel-art",
    values:Object.fromEntries(previewFields.map(key=>[key,builtIn.values?.[key]])),
  }):"";
  const preview=useBuiltinImage(request);
  async function importGraphic() {
    setImporting(true);
    setIssue("");
    try {
      const result=await invoke<(Project&{imported:string[]})|null>("importAsset",{level:access.room});
      if(result?.path===project.path) {
        refresh(result);
        const first=result.imported.find(isGraphicAsset);
        if(first) choose(first);
      }
    } catch(error) {setIssue(errorText(error));}
    finally {setImporting(false);}
  }
  return <div className="mechanic-graphic" role="group" aria-label={slot.label+" options"}>
    <label>
      {slot.label}
      <select aria-label={slot.label} value={value} onChange={event=>choose(event.currentTarget.value)}>
        <option value="">Built-in graphic</option>
        {value&&!files.includes(value)&&<option value={value}>{value}</option>}
        {files.map(file=><option key={file} value={file}>{file}</option>)}
      </select>
    </label>
    <div className="mechanic-graphic-actions">
      <button type="button" disabled={importing||access.busy} onClick={()=>void importGraphic()}><Icon name="upload" size={13}/>Import graphic</button>
      <button type="button" disabled={importing||access.busy} onClick={()=>setGenerating(true)}><Icon name="sparks" size={13}/>Generate graphic</button>
    </div>
    {slot.footprintNote&&<small className="quiet mechanic-graphic-status">{slot.footprintNote}</small>}
    {project.assetURLs[value]&&<GraphicPreview key={value} src={project.assetURLs[value]} alt={slot.label+" preview"}
      title={value} footprint={gameFootprint(slot,footprint)} footprintNote={slot.footprintNote} pixelArt={project.config.artProfile!=="hand-painted"
        &&project.config.artProfile!=="vector"&&/\.png$/i.test(value)}/>}
    {request&&preview?.image&&<GraphicPreview key={request} src={preview.image.url} alt="Built-in graphic preview"
      title={name+" · Built-in "+slot.label.toLowerCase()} footprint={[preview.image.width,preview.image.height]}
      footprintNote={slot.footprintNote}
      pixelArt={(project.config.artProfile??"pixel-art")==="pixel-art"}/>}
    {request&&!preview&&<small className="quiet mechanic-graphic-status" role="status">Loading built-in graphic…</small>}
    {request&&preview&&!preview.image&&<small className="quiet mechanic-graphic-status" role={preview.error?"alert":undefined}>
      {preview.error??"Choose a graphic to give this mechanic visible artwork."}
    </small>}
    {issue&&<small role="alert">{issue}</small>}
    {generating&&<GraphicGenerator access={access} slot={slot} name={name} footprint={footprint}
      choose={file=>{choose(file);setGenerating(false);}} close={()=>setGenerating(false)}/>}
  </div>;
}

type GraphicPreviewProps = {
  src:string;
  alt:string;
  title:string;
  footprint?:readonly [number,number];
  footprintNote?:string;
  pixelArt:boolean;
};

function GraphicPreview({src,alt,title,footprint,footprintNote,pixelArt}:GraphicPreviewProps) {
  const [expanded,setExpanded]=useState(false);
  const viewer=useRef<HTMLDialogElement>(null);
  useLayoutEffect(()=>{
    if(!expanded||!viewer.current) return;
    const node=viewer.current;
    node.showModal();
    return ()=>{if(node.open) node.close();};
  },[expanded]);

  function close() {
    viewer.current?.close();
    setExpanded(false);
  }

  return <figure className="mechanic-graphic-preview" data-pixel-art={pixelArt||undefined}>
    <button type="button" className="mechanic-preview-expand" aria-label="Open graphic preview" onClick={()=>setExpanded(true)}>
      <img src={src} alt={alt} draggable={false}/>
      <span><Icon name="fit" size={14}/>Preview</span>
    </button>
    {expanded&&<dialog ref={viewer} className="modal mechanic-preview-dialog" aria-label="Mechanic graphic preview"
      data-studio-overlay="mechanic-graphic-preview"
      onCancel={event=>{event.preventDefault();event.stopPropagation();close();}}
      onKeyDown={event=>{if(event.key==="Escape") event.stopPropagation();}}>
      <header className="mechanic-preview-heading">
        <div>
          <h2>Mechanic graphic preview</h2>
          <p className="quiet">{title}</p>
        </div>
        <button type="button" className="iconbtn" aria-label="Close graphic preview" title="Close graphic preview"
          onClick={close}><Icon name="close" size={16}/></button>
      </header>
      <ArtImageViewport src={src} alt="Full-size graphic" fitLabel="Fit" showDimensions/>
      {footprintNote?<p className="quiet mechanic-preview-size">{footprintNote}</p>:
        footprint&&<p className="quiet mechanic-preview-size">In game {footprint.map(value=>
          value.toLocaleString(undefined,{maximumFractionDigits:1})).join(" × ")} px</p>}
    </dialog>}
  </figure>;
}

function gameFootprint(slot:GraphicSlot,footprint:MechanicGraphicProps["footprint"]):readonly [number,number]|undefined {
  const width=footprint?.width, height=footprint?.height;
  return slot.size??(typeof width==="number"&&Number.isFinite(width)&&width>0&&
    typeof height==="number"&&Number.isFinite(height)&&height>0?[width,height]:undefined);
}

function outputSize(slot:GraphicSlot,profile:string,footprint:MechanicGraphicProps["footprint"]) {
  const dimension=(value:unknown)=>typeof value==="number"&&Number.isFinite(value)&&value>0?value:32;
  const [width,height]=slot.size??[dimension(footprint?.width),dimension(footprint?.height)];
  const scale=(profile==="pixel-art"?Math.min(1,512/Math.max(width,height)):512/Math.max(width,height));
  return {width:Math.max(1,Math.round(width*scale)),height:Math.max(1,Math.round(height*scale))};
}

function GraphicGenerator({access,slot,name,footprint,choose,close}: Omit<MechanicGraphicProps,"value">&{close:()=>void}) {
  const {project,room,refresh,activity}=access;
  const [store,setStore]=useState<ArtState>();
  const [references,setReferences]=useState<ArtReference[]>([]);
  const [referenceIds,setReferenceIds]=useState<string[]>([]);
  const [projectFiles,setProjectFiles]=useState<string[]>([]);
  const [prompt,setPrompt]=useState(()=>"Create "+slot.subject+" as an isolated 2D game asset. Use the project art direction, a clear silhouette, clean edges, and high fidelity at gameplay scale. Fill the frame without cropping. Transparent background.");
  const [issue,setIssue]=useState("");
  const [result,setResult]=useState<Version>();
  const [working,setWorking]=useState<"generate"|"use"|null>(null);
  const profile=project.config.artProfile??"pixel-art";
  useEffect(()=>{
    let active=true;
    void invoke<ArtState>("artState").then(next=>{
      if(active){setStore(next);setReferences(next.requestReferences??[]);}
    }).catch(error=>{if(active)setIssue(errorText(error));});
    return ()=>{active=false;};
  },[]);
  async function generate() {
    if(working||!store||!prompt.trim()) return;
    setWorking("generate");
    setIssue("");
    activity?.(true);
    try {
      const basename=("mechanic-"+name+"-"+slot.id).toLowerCase().replace(/[^a-z0-9]+/g,"-").slice(0,64);
      const existing=[...project.assets,...store.versions.map(row=>row.target),...(result?[result.target]:[])];
      const target=uid("art/"+basename,existing.map(file=>file.replace(/\.(png|svg)$/i,"").toLowerCase()))+
        (profile==="vector"?".svg":".png");
      const draft=await invoke<Version>("generateArt",{target,artProfile:profile,prompt:prompt.trim(),projectPath:project.path,
        kind:"sprite",transparent:true,...outputSize(slot,profile,footprint),references:projectFiles,
        requestReferenceIds:referenceIds});
      setResult(draft);
    } catch(error) {setIssue(errorText(error));}
    finally {setWorking(null);activity?.(false);}
  }
  async function useGraphic() {
    if(!result||working) return;
    setWorking("use");
    setIssue("");
    try {
      const next=await invoke<Project>("adoptArt",{versionId:result.id,target:result.target,level:room,
        projectPath:project.path,newAsset:true});
      if(next.path!==project.path) throw Error("The project changed. Open the graphic again in the current project.");
      refresh(next);
      choose(result.target);
    } catch(error) {setIssue(errorText(error));}
    finally {setWorking(null);}
  }
  return createPortal(<div className="modal-back mechanic-graphic-back">
    <section className="modal mechanic-graphic-dialog" role="dialog" aria-modal="true" aria-label="Generate mechanic graphic"
      onKeyDown={event=>{if(event.key==="Escape"&&!working){event.stopPropagation();close();}}}>
      <h2>Generate mechanic graphic</h2>
      <p className="quiet">{name} · {slot.label}</p>
      <label className="field">Artwork prompt<textarea autoFocus aria-label="Artwork prompt" rows={4}
        disabled={!!working} value={prompt} onChange={event=>setPrompt(event.currentTarget.value)}/></label>
      <TaskDisclosure scope="mechanics.graphics" name="Reference images">
        <AssetReferences project={project} imported={references} chosen={referenceIds} choose={setReferenceIds}
          projectFiles={projectFiles} chooseFiles={setProjectFiles} disabled={!!working}
          onImport={next=>setReferences(previous=>mergeReferences(previous,next))}/>
      </TaskDisclosure>
      {working==="generate"&&<AssetGenerationProgress projectPath={project.path}/>}
      {result&&<GraphicPreview key={result.id} src={result.url} alt="Generated graphic preview"
        title={result.target} footprint={gameFootprint(slot,footprint)}
        pixelArt={profile==="pixel-art"&&/\.png$/i.test(result.target)}/>}
      {issue&&<p role="alert" className="warning">{issue}</p>}
      <div className="modal-actions">
        {working==="generate"
          ? <button type="button" onClick={()=>void invoke("cancelArt")}>Cancel generation</button>
          : <button type="button" disabled={!!working} onClick={close}>Close</button>}
        <button type="button" className={result?"":"primary"} disabled={!store||!!working||!prompt.trim()} onClick={()=>void generate()}>
          {result?"Generate another":"Generate draft"}
        </button>
        {result&&<button type="button" className="primary" disabled={!!working} onClick={()=>void useGraphic()}>Use generated graphic</button>}
      </div>
    </section>
  </div>,document.body);
}
