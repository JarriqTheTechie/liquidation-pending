import {useEffect,useState} from "react";
import {errorText,invoke,type Project} from "./data";

type Portal={x:number;y:number;radius?:number;width?:number;height?:number;to:string;arrivalX:number;arrivalY:number;level?:string;arrivalLevel?:string};
type Scene={id:string;name:string;starter:string;portals:Portal[]};
type Snapshot={active:string;levels:Record<string,string[]>;catalog:{scenes:Scene[];start:string;shared?:{owner:string;file:string}[]}};
const types=[["depot","Top-down room"],["sideview","Side-view room"],["adventure","Continuous world"],
  ["platformfighter","Combat arena"],["bellhop","Platformer"],["sideview-action","Action adventure"]];
export function SceneCatalog({project,open}:{project:Project;open:(folder:string)=>Promise<void>}){
  const [state,setState]=useState<Snapshot>(),[name,setName]=useState(""),[starter,setStarter]=useState("sideview");
  const [error,setError]=useState(""),[selected,setSelected]=useState(""),[busy,setBusy]=useState(false);
  const [gate,setGate]=useState<Portal>({x:0,y:0,radius:24,to:"",arrivalX:64,arrivalY:64});
  const row=state?.catalog.scenes.find(scene=>scene.id===(selected||state.active));
  const projectPath=project.path;
  useEffect(()=>{setGate(g=>({...g,to:"",level:undefined,arrivalLevel:undefined}));},[projectPath,selected]);
  useEffect(()=>{let live=true;invoke<Snapshot>("sceneCatalog",{projectPath}).then(data=>{if(live){setState(data);setSelected(data.active);}})
    .catch(e=>{if(live)setError(errorText(e));});return()=>{live=false;};},[projectPath]);
  async function change(method:string,extra:Record<string,unknown>={}){
    setBusy(true);setError("");
    try{
      const payload={projectPath,method,id:row?.id,...extra};
      if(method==="open")await open(await invoke<string>("sceneCatalog",payload));
      else {const next=await invoke<Snapshot>("sceneCatalog",payload);setState(next);
        if(method==="add"){setName("");setSelected(next.catalog.scenes.at(-1)!.id);}}
    }catch(e){setError(errorText(e));}finally{setBusy(false);}
  }
  return <section className="scene-catalog" aria-label="Multi-Game Links">
    <label className="field">Game scene<select aria-label="Game scene" value={row?.id??""} onChange={e=>setSelected(e.target.value)}>
      {state?.catalog.scenes.map(s=><option key={s.id} value={s.id}>{s.name}{state.catalog.start===s.id?" (start)":""}</option>)}</select></label>
    <div className="inline"><button disabled={!row||row.id===state?.active||busy} onClick={()=>void change("open")}>Edit scene</button>
      <button disabled={!row||row.id===state?.catalog.start||busy} onClick={()=>void change("start")}>Start game here</button></div>
    <details><summary>Add scene</summary><label className="field">Scene name<input value={name} onChange={e=>setName(e.target.value)}/></label>
      <label className="field">Scene type<select aria-label="Scene type" value={starter} onChange={e=>setStarter(e.target.value)}>{types.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
      <button disabled={!name.trim()||busy} onClick={()=>void change("add",{name,starter,profile:project.config.artProfile})}>Create scene</button></details>
    {row&&state&&state.catalog.scenes.length>1&&<details><summary>Travel portals</summary>
      {row.portals.map((p,i)=><div key={i} className="inline"><span>{p.x}, {p.y} → {state.catalog.scenes.find(s=>s.id===p.to)?.name}</span>
        <button disabled={busy} onClick={()=>void change("portals",{portals:row.portals.filter((_,j)=>i!==j)})}>Remove portal</button></div>)}
      <label className="field">Destination<select aria-label="Destination" value={gate.to} onChange={e=>setGate({...gate,to:e.target.value,arrivalLevel:undefined})}><option value="">Choose a scene</option>
        {state.catalog.scenes.filter(s=>s.id!==row.id).map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
      {([["level","Source level",row.id],["arrivalLevel","Arrival level",gate.to]] as const).map(([key,label,id])=>state.levels[id]?.length>0&&
        <label key={key} className="field">{label}<select aria-label={label} value={gate[key]??""} onChange={e=>setGate({...gate,[key]:e.target.value||undefined})}>
          <option value="">{key==="level"?"Any level":"Current level"}</option>{state.levels[id].map(id=><option key={id}>{id}</option>)}</select></label>)}
      <label className="field">Portal shape<select aria-label="Portal shape" value={gate.width===undefined?"circle":"rectangle"} onChange={e=>{
        const {width,height,radius,...position}=gate;
        setGate(e.target.value==="circle"?{...position,radius:24}:{...position,width:48,height:48});
      }}><option value="circle">Circle</option><option value="rectangle">Rectangle</option></select></label>
      <div className="two-col">{([["x","Portal X"],["y","Portal Y"],["radius","Radius"],["width","Width"],["height","Height"],["arrivalX","Arrival X"],["arrivalY","Arrival Y"]] as const).map(([key,label])=>
        gate[key]!==undefined&&<label key={key} className="field">{label}<input type="number" value={gate[key]} onChange={e=>setGate({...gate,[key]:e.target.valueAsNumber||0})}/></label>)}</div>
      <button disabled={busy||!gate.to||gate.to===row.id||(gate.radius??gate.width??0)<=0||(gate.height??1)<=0} onClick={()=>void change("portals",{portals:[...row.portals,gate]})}>Add portal</button>
    </details>}
    {row?.id===state?.active&&Object.keys(project.sceneAssets??{}).some(file=>!file.includes("/catalog-shared/"))&&<details><summary>Shared scene sources</summary>
      {Object.keys(project.sceneAssets??{}).filter(file=>!file.includes("/catalog-shared/")).map(file=>{
        const shared=state?.catalog.shared?.some(ref=>ref.file===file&&ref.owner===row?.id);
        return <div className="inline" key={file}><span>{file}</span><button disabled={busy||shared}
          onClick={()=>void change("share",{file})}>{shared?"Shared":"Share across game"}</button></div>;
      })}</details>}
    {error&&<p role="alert">{error}</p>}
  </section>;
}
