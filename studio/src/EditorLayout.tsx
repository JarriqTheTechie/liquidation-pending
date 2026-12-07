import {createContext, useContext, useEffect, useEffectEvent, useId, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode} from "react";
import {Icon} from "./Icon";
import {folderRows, type AssetRow} from "./projectAssetRows";
import {VIEWPORT_ASSET_TYPE} from "./viewportItems";
import type {CameraEffectsDocument, RenderEnvironment} from "./rendering2d";
import "./editor-layout.css";

type EditorLayoutProps = {
  tree: ReactNode; assets: ReactNode; viewport: ReactNode; inspector: ReactNode;
  task?: ReactNode; taskTitle?: string; shaderMaterials?: ReactNode; onCloseTask: () => void;
  hudEditor?: (close: () => void) => ReactNode;
  onHudOpen?: () => void;
  rendering?: (openHud: () => void) => ReactNode; previewKey?:string; cameraPreview?:(seconds:number,split:boolean)=>Promise<{image:string;driver:string}>;
  cameraSettings?:CameraEffectsDocument;
  hudSettings?:RenderEnvironment;
  catalog?:ReactNode; tutorial?:ReactNode;
  treeOpen?: boolean; inspectorOpen?: boolean; onToggleTree?: () => void; onToggleInspector?: () => void;
};

const panelSizeKey = "studio.layout.taskPercent";
type AssetPanel = "Shaders" | "HUD" | "Rendering";
const AssetPanels = createContext<Partial<Record<AssetPanel, () => void>>>({});
const clampSize = (size: number) => Math.max(26, Math.min(68, size));

export function EditorLayout({tree, assets, viewport, inspector, task, taskTitle: workflowTitle, shaderMaterials, hudEditor, onHudOpen, rendering, cameraPreview, previewKey, cameraSettings, hudSettings, catalog, tutorial, onCloseTask,
  treeOpen = true, inspectorOpen = true, onToggleTree, onToggleInspector}: EditorLayoutProps) {
  const [panel,setPanel]=useState<AssetPanel|"Game scenes"|null>(null);
  const visualTask = panel === "Shaders" || panel === "HUD";
  const [camera,setCamera]=useState<{image:string;driver:string}|null>(null), [previewTime,setPreviewTime]=useState(0);
  const [previewStatus,setPreviewStatus]=useState("");
  const [splitPreview,setSplitPreview]=useState(false);
  const [previewOptions,setPreviewOptions]=useState(false);
  const [compare,setCompare]=useState(false),[divider,setDivider]=useState(50);
  const latest=useRef(0);
  const previewRequested=useRef(false);
  useLayoutEffect(() => {
    setPanel(null);setCamera(null);setPreviewStatus("");
    return () => {previewRequested.current=false;latest.current++;};
  }, [workflowTitle,previewKey]);
  const taskTitle = panel ?? workflowTitle;
  function openHud(){onHudOpen?.();setPanel("HUD");}
  function closeCamera(){previewRequested.current=false;latest.current++;setCamera(null);setPreviewStatus("");}
  function closePanel(){setPanel(null);closeCamera();}
  async function preview(){
    if(!cameraPreview)return;
    previewRequested.current=true;
    const id=++latest.current;
    setPreviewStatus("Rendering camera…");
    try {const result=await cameraPreview(previewTime,splitPreview); if(id===latest.current){setCamera(result);setPreviewStatus("");}}
    catch(error){if(id===latest.current){
      previewRequested.current=Boolean(camera);
      setPreviewStatus(error instanceof Error?error.message:String(error));
    }}
  }
  const effectStack = JSON.stringify([cameraSettings, cameraSettings?.view_effects?.left, cameraSettings?.view_effects?.right]
    .map(stack => [stack?.effects ?? [], stack?.after_hud_effects ?? []]));
  const refreshOpenCamera = useEffectEvent(() => {if(previewRequested.current) void preview();});
  useLayoutEffect(() => {refreshOpenCamera();}, [effectStack]);
  const hudLayout = JSON.stringify([hudSettings?.hud, hudSettings?.hud_labels]);
  useEffect(() => {
    if(panel!=="HUD" || !previewRequested.current)return;
    const timer=window.setTimeout(()=>refreshOpenCamera(),300);
    return ()=>window.clearTimeout(timer);
  }, [hudLayout,panel]);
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
  const previewFields = <>
    <label>Preview time (s) <input type="number" min={0} max={120} step={.1} value={previewTime}
      onChange={e=>{if(Number.isFinite(e.currentTarget.valueAsNumber))setPreviewTime(e.currentTarget.valueAsNumber);}}/></label>
    <label><input type="checkbox" checked={splitPreview} onChange={e=>setSplitPreview(e.target.checked)}/>Split camera preview</label>
  </>;
  const previewButton = <button type="button" className="camera-preview-button" disabled={previewStatus==="Rendering camera…"} onClick={()=>void preview()}>
    <Icon name="visible" size={14}/>{camera?"Refresh camera preview":"Preview camera in viewport"}</button>;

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
      <AssetPanels.Provider value={{
        Shaders: shaderMaterials ? () => setPanel("Shaders") : undefined,
        HUD: hudEditor ? openHud : undefined,
        Rendering: rendering ? () => setPanel("Rendering") : undefined,
      }}>{assets}</AssetPanels.Provider>
    </div>
    <div className="editor-center" ref={center} style={{"--task-size":size+"%"} as CSSProperties}>
      <div className="editor-viewport" ref={view} tabIndex={-1}>{viewport}
        {camera&&<div className="native-camera-view" data-compare={compare} aria-label="Native camera preview"><header><span>Game camera · {camera.driver}</span>
          <label><input type="checkbox" checked={compare} onChange={e=>setCompare(e.target.checked)}/> Compare with editor</label>
          <button onClick={closeCamera}>Return to editing</button></header>
          <div className="native-camera-frame" style={{"--camera-divider":divider+"%"} as CSSProperties}>
            <img src={camera.image} alt="Rendered game camera" />
            {compare&&<div className="native-camera-divider" aria-hidden="true"/>}
          </div>
          {compare&&<label className="native-camera-comparison">Editor<input type="range" min="0" max="100" value={divider}
            aria-label="Game camera comparison" onChange={e=>setDivider(e.target.valueAsNumber)}/>Game camera</label>}
        </div>}</div>
      <section className="editor-task" data-visual-task={visualTask||undefined} data-hud-task={panel==="HUD"||undefined} aria-label={taskTitle ? taskTitle+" task" : "Task panel"} hidden={!taskTitle}>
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
          {visualTask&&cameraPreview&&<div className="shader-preview-tools">
            {previewButton}
            <button type="button" aria-label="Camera preview options" title="Camera preview options" aria-expanded={previewOptions}
              aria-controls={id+"-camera-options"} onClick={()=>setPreviewOptions(!previewOptions)}><Icon name="settings" size={15}/></button>
          </div>}
          <button type="button" title="Collapse task panel" aria-label="Collapse task panel" onClick={panel ? closePanel : onCloseTask}>
            <Icon name="down" size={14}/></button></header>
        <div className="editor-task-body" id={id+"-task"}>
          {visualTask&&cameraPreview&&<>
            <div className="shader-camera-options" id={id+"-camera-options"} hidden={!previewOptions}>{previewFields}</div>
            {previewStatus&&<output className="shader-camera-status" aria-live="polite">{previewStatus}</output>}
          </>}
          <div className="editor-workflow-content" hidden={panel!==null}>{task}</div>
          {panel==="Game scenes"?catalog:panel==="Shaders" ? shaderMaterials : panel==="HUD"?hudEditor?.(closePanel):panel==="Rendering"?rendering?.(openHud):null}
          {panel==="Rendering"&&cameraPreview&&<div className="render-preview-controls">{previewFields}{previewButton}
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
  const [byFolder, setByFolder] = useState(() => {
    try { return localStorage.getItem("studio.assets.view") === "folders"; }
    catch { return false; }
  });
  const [openFolders, setOpenFolders] = useState(new Set<string>());
  const [closedMatches, setClosedMatches] = useState(new Set<string>());
  const panels = useContext(AssetPanels);
  const query = filter.trim().toLowerCase();
  const visible = files.filter(file => file.toLowerCase().includes(query));
  const isExpanded = (path: string) => query ? !closedMatches.has(path) : openFolders.has(path);
  const rows: AssetRow[] = byFolder ? folderRows(visible, isExpanded) :
    visible.map(path => ({kind: "file", path, depth: 0}));
  const canAct = !disabled && rows.some(row => row.kind === "file" && row.path === selected);
  function toggleFolder(path: string) {
    const updateFolders = query ? setClosedMatches : setOpenFolders;
    updateFolders(previous => {
      const next = new Set(previous);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  }
  function toggleView() {
    setByFolder(!byFolder);
    try { localStorage.setItem("studio.assets.view", byFolder ? "list" : "folders"); }
    catch { /* The view is still available in a read-only profile. */ }
  }
  return <section className="editor-assets" aria-label="Project assets">
    <header><h2>Project Assets</h2><button type="button" disabled={disabled} onClick={onImport}>
      <Icon name="upload" size={13}/> Import</button></header>
    <div className="editor-asset-toolbar">
      <label className="editor-assets-search"><Icon name="search" size={13}/><input aria-label="Filter project assets"
        type="search" placeholder="Filter assets" value={filter} onChange={event=>{
          setFilter(event.target.value);
          setClosedMatches(new Set());
        }}/></label>
      <button type="button" className="editor-folder-view" aria-pressed={byFolder} onClick={toggleView}
        title="Group assets by folder"><Icon name="folder" size={13}/>Folders</button>
    </div>
    <div className="editor-asset-files">
      {rows.map(({kind, path: file, depth}) => {
        const name = file.split("/").pop();
        const style = {"--folder-depth": depth} as CSSProperties;
        if (kind === "folder") return <button type="button" key={file} className="editor-folder-row" style={style}
          title={file} aria-label={file} aria-expanded={isExpanded(file)} onClick={()=>toggleFolder(file)}>
          <Icon name="chev" size={11}/><Icon name="folder" size={15}/><span>{name}</span>
        </button>;
        return <button type="button" key={file} style={style} title={file} aria-label={file} aria-pressed={selected===file}
        disabled={disabled} draggable={!disabled} onClick={()=>onSelect(file)} onDoubleClick={()=>onEdit(file)}
        onDragStart={event=>{
          onSelect(file);
          event.dataTransfer.setData(VIEWPORT_ASSET_TYPE,file);
          event.dataTransfer.effectAllowed="copy";
        }}>
          {urls[file] ? <img src={urls[file]} loading="lazy" alt="" draggable={false}/> : <Icon name={file.endsWith(".scene.json")?"map":file.startsWith("tilesets/")?"layers":"rig"} size={16}/>}
        <span>{name}</span>
      </button>;
      })}
      {!visible.length && <p className="quiet">{filter ? "No matching assets." : "Add PNG or SVG files to your project’s art folder."}</p>}
    </div>
    {Object.values(panels).some(Boolean)&&<div className="editor-asset-actions">
      {(["Shaders", "HUD", "Rendering"] as const).map(name=>panels[name]&&
        <button type="button" key={name} disabled={disabled} onClick={panels[name]}>{name}</button>)}</div>}
    <div className="editor-asset-actions"><button type="button" disabled={!canAct} onClick={()=>onPlace(selected)}>
      <Icon name="place" size={13}/> Place</button><button type="button" disabled={!canAct} onClick={()=>onEdit(selected)}>Edit source</button></div>
  </section>;
}
