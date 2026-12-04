import {Num} from "./Num";
import {TaskDisclosure} from "./TaskDisclosure";
import {InstanceOverrides,PolygonVertices} from "./SceneProperties";
import {branchLevel} from "./adventureBranches";
import type {Project} from "./data";
import {num,object,records,str,type RecordData,type Value} from "./adventureData";

export function AdventureSpatial({data,row,project,player,update,openSource}:{data:RecordData;row:RecordData;project:Project;player:boolean;update:(key:string,value:Value)=>void;openSource:(file:string)=>void}){
  const motion=object(row.motion)?row.motion:undefined,physics=object(row.physics)?row.physics:undefined;
  const shape=physics&&object(physics.shape)?physics.shape:{},branches=Object.keys(project.sceneAssets??{});
  function changePhysics(key:string,value:Value){update("physics",{...physics,[key]:value});}
  function shapeOf(kind:string):RecordData{
    if(kind==="polygon"||kind==="convex")return {kind,points:[{x:-8,y:-8},{x:8,y:-8},{x:8,y:8},{x:-8,y:8}]};
    return kind==="circle"?{kind,radius:8}:kind==="capsule"?{kind,radius:8,height:24}:{kind,width:16,height:16};
  }
  const branch=branchLevel(row),targets=[...(player?[]:["player"]),...records(data,"instances").map(r=>str(r.id)).filter(id=>id!==row.id)];
  return <>
    <TaskDisclosure scope="campaign.actor" name="Movement controller" summary={str(motion?.mode)}>
      <label className="field">Movement<select aria-label="Movement" value={str(motion?.mode)} onChange={e=>{
        const mode=e.target.value;update("motion",mode?{input:player?"player":"idle",target:"",speed:140,cell:32,...motion,mode}:null);}}>
        <option value="">Use campaign default</option><option value="top-down">Top-down</option><option value="platformer">Platformer</option></select></label>
      {motion&&<><label className="field">Driven by<select aria-label="Driven by" value={str(motion.input,"player")} onChange={e=>update("motion",
        {...motion,input:e.target.value,target:e.target.value==="follow"?str(motion.target)||targets[0]:""})}>
        <option value="player">Player input</option><option value="idle">No input</option><option value="follow" disabled={!targets.length}>Follow actor</option></select></label>
        <Num label="Speed (px/s)" min={.01} value={num(motion.speed,140)} change={speed=>update("motion",{...motion,speed})}/>
        {motion.input==="follow"&&<label className="field">Follow target<select aria-label="Follow target" value={str(motion.target)} onChange={e=>update("motion",{...motion,target:e.target.value})}>
          {targets.map(id=><option key={id}>{id}</option>)}</select></label>}</>}
    </TaskDisclosure>
    <TaskDisclosure scope="campaign.actor" name="Physics shape" summary={str(shape.kind)}>
      <label className="field">Shape<select aria-label="Shape" value={str(shape.kind)} onChange={e=>update("physics",e.target.value?
        {layer:motion?1:2,mask:motion?2:1,...physics,shape:shapeOf(e.target.value)}:null)}>
        <option value="">Use default</option><option value="box">Box</option><option value="circle">Circle</option><option value="capsule">Capsule</option>
        <option value="convex">Convex polygon</option><option value="polygon">Polygon</option></select></label>
      {physics&&<>{(["width","height","radius"] as const).filter(k=>k in shape).map(k=><Num key={k} label={"Shape "+k} value={num(shape[k])} min={.01}
        change={n=>changePhysics("shape",{...shape,[k]:n})}/>)}
        {Array.isArray(shape.points)&&<PolygonVertices points={shape.points.filter(object).map(p=>({x:num(p.x),y:num(p.y)}))} convex={shape.kind==="convex"}
          change={points=>changePhysics("shape",{...shape,points:points.map(p=>({...p}))})}/>}
        <Num label="Collision layer" min={0} value={num(physics.layer)} change={n=>changePhysics("layer",Math.round(n))}/>
        <Num label="Collision mask" min={-1} value={num(physics.mask)} change={n=>changePhysics("mask",Math.round(n))}/>
        {!motion&&<label className="field">Body type<select value={physics.body?"dynamic":physics.sensor?"sensor":physics.one_way?"platform":"static"}
          onChange={e=>{const next={...physics};delete next.body;delete next.sensor;delete next.one_way;
            if(e.target.value==="dynamic")next.body={mass:1,gravity:{x:0,y:980},restitution:0,friction:.4};
            if(e.target.value==="sensor")next.sensor=true;if(e.target.value==="platform")next.one_way=true;update("physics",next);}}>
          <option value="static">Static</option><option value="dynamic">Dynamic</option><option value="sensor">Trigger</option>
          {shape.kind==="box"&&<option value="platform">One-way platform</option>}</select></label>}
        {object(physics.body)&&<Num label="Body mass" min={.01} value={num(physics.body.mass,1)}
          change={mass=>changePhysics("body",{...(object(physics.body)?physics.body:{}),mass})}/>}</>}
    </TaskDisclosure>
    {!!branches.length&&<TaskDisclosure scope="campaign.actor" name="Reusable scene" summary={str(row.scene_asset)}>
      <label className="field">Scene asset<select value={str(row.scene_asset)} onChange={e=>update("scene_asset",e.target.value||null)}>
        <option value="">Use current artwork</option>{branches.map(file=><option key={file}>{file}</option>)}</select></label>
      {!!row.scene_asset&&<InstanceOverrides key={str(row.scene_asset)} project={project} doc={branch} index={0}
        edit={fn=>{const copy=structuredClone(branch);fn(copy);update("branch_overrides",copy.world2d.entities[0].overrides as RecordData??{});}}/>}
      {project.sceneAssets?.[str(row.scene_asset)]?.catalogSource&&<button onClick={()=>openSource(str(row.scene_asset))}>Edit source</button>}
      {player&&<label className="field">HUD scene<select value={str(row.hudScene)} onChange={e=>update("hudScene",e.target.value||null)}>
        <option value="">No HUD scene</option>{branches.map(file=><option key={file}>{file}</option>)}</select></label>}
    </TaskDisclosure>}
  </>;
}
