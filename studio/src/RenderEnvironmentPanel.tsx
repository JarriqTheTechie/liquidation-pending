import {useEffect,useState} from "react";
import {invoke,type Project} from "./data";
import {Rendering2DPanel} from "./Rendering2DPanel";
import type {RenderEnvironment} from "./rendering2d";

export function RenderEnvironmentPanel({project,value,change,canvas,assign,normalMap,setNormalMap,openHud}:{project:Project;openHud:()=>void;value?:RenderEnvironment;
  change:(doc:RenderEnvironment)=>void;canvas?:string;assign?:(name:string)=>void;normalMap?:string;setNormalMap?:(file:string)=>void}) {
  const [materials,setMaterials]=useState<string[]>([]);
  useEffect(()=>{let active=true;invoke<{files:string[]}>("materialLibrary",{projectPath:project.path})
    .then(r=>{if(active)setMaterials(r.files);}).catch(()=>{});return()=>{active=false;};},[project.path]);
  return <>{setNormalMap&&<label className="render-normal">Selected sprite normal map<select value={normalMap??""} onChange={e=>setNormalMap(e.target.value)}>
    <option value="">Flat surface</option>{project.assets.filter(f=>/\.(png|svg)$/i.test(f)).map(f=><option key={f}>{f}</option>)}</select></label>}
    <Rendering2DPanel projectPath={project.path} value={value} onChange={change} assets={project.assets} materials={materials} canvas={canvas} assign={assign} openHud={openHud}/></>;
}
