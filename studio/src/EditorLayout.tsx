import {createContext, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode} from "react";
import {Icon} from "./Icon";
import {VIEWPORT_ASSET_TYPE} from "./viewportItems";
import "./editor-layout.css";

type EditorLayoutProps = {
  tree: ReactNode; assets: ReactNode; viewport: ReactNode; inspector: ReactNode;
  task?: ReactNode; taskTitle?: string; shaderMaterials?: ReactNode; onCloseTask: () => void;
  rendering?:ReactNode; previewKey?:string; cameraPreview?:(seconds:number,split:boolean)=>Promise<{image:string;driver:string}>;
  catalog?:ReactNode; tutorial?:ReactNode;
  treeOpen?: boolean; inspectorOpen?: boolean; onToggleTree?: () => void; onToggleInspector?: () => void;
};

const panelSizeKey = "studio.layout.taskPercent";
const OpenShaderLibrary = createContext<(() => void) | undefined>(undefined);
const OpenRendering = createContext<(() => void) | undefined>(undefined);
const clampSize = (size: number) => Math.max(26, Math.min(68, size));

export function EditorLayout({tree, assets, viewport, inspector, task, taskTitle: workflowTitle, shaderMaterials, rendering, cameraPreview, previewKey, catalog, tutorial, onCloseTask,
  treeOpen = true, inspectorOpen = true, onToggleTree, onToggleInspector}: EditorLayoutProps) {
  const [panel,setPanel]=useState<"Shaders"|"Rendering"|"Game scenes"|null>(null);
  const [camera,setCamera]=useState<{image:string;driver:string}|null>(null), [previewTime,setPreviewTime]=useState(0);
  const [previewStatus,setPreviewStatus]=useState("");
  const [splitPreview,setSplitPreview]=useState(false);
  const [compare,setCompare]=useState(false),[divider,setDivider]=useState(50);
  const latest=useRef(0);
  useEffect(() => {setPanel(null);setCamera(null);setPreviewStatus("");latest.current++;}, [workflowTitle,previewKey]);
  const taskTitle = panel ?? workflowTitle;
  function closePanel(){setPanel(null);setCamera(null);setPreviewStatus("");latest.current++;}
  async function preview(){
    if(!cameraPreview)return;
    const id=++latest.current;
    setPreviewStatus("Rendering camera…");
    try {const result=await cameraPreview(previewTime,splitPreview); if(id===latest.current){setCamera(result);setPreviewStatus("");}}
    catch(error){if(id===latest.current)setPreviewStatus(error instanceof Error?error.message:String(error));}
  }
  const center = useRef<HTMLDivElement>(null);
  const view = useRef<HTMLDivElement>(null);
  const previousTask = useRef(taskTitle);
  const id = useId();
  const [size, setSize] = useState(() => {
    try {
      const saved = Number(localStorage.getItem(panelSizeKey));
      if (saved > 0 && Number.isFinite(saved)) return clampSize(saved);
    } catch { /* Use the default in a read-only profile. */ }
    return 44;
  });
  useEffect(() => {
    try { localStorage.setItem(panelSizeKey, String(size)); } catch { /* Optional preference. */ }
  }, [size]);
  useLayoutEffect(() => {
    if (previousTask.current && !taskTitle) view.current?.focus({preventScroll:true});
    previousTask.current = taskTitle;
  }, [taskTitle]);

  return <div className="editor-layout" data-tree={treeOpen} data-inspector={inspectorOpen}>
    <div className="editor-dock-controls" role="group" aria-label="Editor docks">
      <button type="button" onClick={onToggleTree} aria-controls={id+"-left"} aria-expanded={treeOpen}>
        <Icon name="layers" size={14}/> Tree &amp; Assets</button>
      <button type="button" onClick={onToggleInspector} aria-controls={id+"-right"} aria-expanded={inspectorOpen}>
        <Icon name="settings" size={14}/> Inspector</button>
    </div>
    <div className="editor-left" id={id+"-left"} hidden={!treeOpen}>
      <div className="editor-tree">{tutorial ?? tree}</div>
      {catalog && <button type="button" className="editor-catalog-button" onClick={()=>setPanel("Game scenes")}>Game scenes</button>}
      <OpenRendering.Provider value={rendering?()=>setPanel("Rendering"):undefined}>
        <OpenShaderLibrary.Provider value={shaderMaterials ? () => setPanel("Shaders") : undefined}>{assets}</OpenShaderLibrary.Provider>
      </OpenRendering.Provider>
    </div>
    <div className="editor-center" ref={center} style={{"--task-size":size+"%"} as CSSProperties}>
      <div className="editor-viewport" ref={view} tabIndex={-1}>{viewport}
        {camera&&<div className="native-camera-view" data-compare={compare} aria-label="Native camera preview"><header><span>Game camera · {camera.driver}</span>
          <label><input type="checkbox" checked={compare} onChange={e=>setCompare(e.target.checked)}/> Compare with editor</label>
          <button onClick={()=>{latest.current++;setCamera(null);setPreviewStatus("");}}>Return to editing</button></header>
          <div className="native-camera-frame" style={{"--camera-divider":divider+"%"} as CSSProperties}>
            <img src={camera.image} alt="Rendered game camera" />
            {compare&&<div className="native-camera-divider" aria-hidden="true"/>}
          </div>
          {compare&&<label className="native-camera-comparison">Editor<input type="range" min="0" max="100" value={divider}
            aria-label="Game camera comparison" onChange={e=>setDivider(e.target.valueAsNumber)}/>Game camera</label>}
        </div>}</div>
      <section className="editor-task" aria-label={taskTitle ? taskTitle+" task" : "Task panel"} hidden={!taskTitle}>
        <div className="editor-splitter" tabIndex={0} role="separator" aria-label="Resize task panel"
          aria-orientation="horizontal" aria-controls={id+"-task"} aria-valuemin={26} aria-valuemax={68}
          aria-valuenow={Math.round(size)} aria-valuetext={Math.round(size)+" percent"}
          onPointerDown={event => {
            if (event.button !== 0) return;
            event.currentTarget.setPointerCapture(event.pointerId);
            event.preventDefault();
          }}
          onPointerMove={event => {
            const bounds = center.current?.getBoundingClientRect();
            if (event.currentTarget.hasPointerCapture(event.pointerId) && bounds?.height)
              setSize(clampSize((bounds.bottom - event.clientY) / bounds.height * 100));
          }}
          onKeyDown={event => {
            if (!["ArrowUp","ArrowDown","Home","End"].includes(event.key)) return;
            event.preventDefault();
            setSize(current => clampSize(event.key === "Home" ? 26 : event.key === "End" ? 68 :
              current + (event.key === "ArrowUp" ? 4 : -4)));
          }}/>
        <header className="editor-task-heading"><strong>{taskTitle}</strong>
          <button type="button" title="Collapse task panel" aria-label="Collapse task panel" onClick={panel ? closePanel : onCloseTask}>
            <Icon name="down" size={14}/></button></header>
        <div className="editor-task-body" id={id+"-task"}>{panel==="Game scenes"?catalog:panel==="Shaders" ? shaderMaterials : panel==="Rendering"?rendering:task}
          {panel&&panel!=="Game scenes"&&cameraPreview&&<div className="render-preview-controls"><label>Preview time (s) <input type="number" min={0} max={120} step={.1}
            value={previewTime} onChange={e=>{if(Number.isFinite(e.currentTarget.valueAsNumber))setPreviewTime(e.currentTarget.valueAsNumber);}}/></label>
            <label><input type="checkbox" checked={splitPreview} onChange={e=>setSplitPreview(e.target.checked)}/>Split camera preview</label>
            <button disabled={previewStatus==="Rendering camera…"} onClick={()=>void preview()}>{camera?"Refresh camera preview":"Preview camera in viewport"}</button>
            {previewStatus&&<output>{previewStatus}</output>}</div>}</div>
      </section>
    </div>
    <div className="editor-right" id={id+"-right"} hidden={!inspectorOpen}>{inspector}</div>
  </div>;
}

export function ProjectAssetsDock({files, urls, selected, onSelect, onImport, onPlace, onEdit, disabled}: {
  files: string[]; urls: Record<string,string>; selected: string; onSelect: (file:string) => void;
  onImport: () => void; onPlace: (file:string) => void; onEdit: (file:string) => void; disabled?: boolean;
}) {
  const [filter, setFilter] = useState("");
  const openShaders = useContext(OpenShaderLibrary);
  const openRendering = useContext(OpenRendering);
  const visible = files.filter(file => file.toLowerCase().includes(filter.trim().toLowerCase()));
  const canAct = !disabled && visible.includes(selected);
  return <section className="editor-assets" aria-label="Project assets">
    <header><h2>Project Assets</h2><button type="button" disabled={disabled} onClick={onImport}>
      <Icon name="upload" size={13}/> Import</button></header>
    <label className="editor-assets-search"><Icon name="search" size={13}/><input aria-label="Filter project assets"
      type="search" placeholder="Filter assets" value={filter} onChange={event=>setFilter(event.target.value)}/></label>
    <div className="editor-asset-files">
      {visible.map(file=><button type="button" key={file} title={file} aria-label={file} aria-pressed={selected===file}
        disabled={disabled} draggable={!disabled} onClick={()=>onSelect(file)} onDoubleClick={()=>onEdit(file)}
        onDragStart={event=>{
          onSelect(file);
          event.dataTransfer.setData(VIEWPORT_ASSET_TYPE,file);
          event.dataTransfer.effectAllowed="copy";
        }}>
          {urls[file] ? <img src={urls[file]} loading="lazy" alt="" draggable={false}/> : <Icon name={file.endsWith(".scene.json")?"map":file.startsWith("tilesets/")?"layers":"rig"} size={16}/>}
        <span>{file.split("/").pop()}</span>
      </button>)}
      {!visible.length && <p className="quiet">{filter ? "No matching assets." : "Import artwork to add a project asset."}</p>}
    </div>
    {(openShaders||openRendering)&&<div className="editor-asset-actions">
      {openShaders&&<button disabled={disabled} onClick={openShaders}>Shaders</button>}
      {openRendering&&<button disabled={disabled} onClick={openRendering}>Rendering</button>}</div>}
    <div className="editor-asset-actions"><button type="button" disabled={!canAct} onClick={()=>onPlace(selected)}>
      <Icon name="place" size={13}/> Place</button><button type="button" disabled={!canAct} onClick={()=>onEdit(selected)}>Edit source</button></div>
  </section>;
}
