import {useState} from "react";
import type {Level, XY} from "./data";
import {Num} from "./Num";
import {TaskDisclosure} from "./TaskDisclosure";
import {RemoveStoryRecord, type StoryUse} from "./StoryRemoval";
import {playerLayer, type Placement} from "./scenePaths";
import type {AmmoPickup, Crossing, RoomPath, StoryRoom, Target} from "./storyData";

type ChangeRoom=(edit:(draft:StoryRoom)=>void)=>void;
type Parts="objects"|"tiles"|"interactions";
type Options={id:string;label?:string}[];

export function NamedSelect({label,value,options,change,empty}:{
  label:string;value:string;options:Options;change:(id:string)=>void;empty?:string;
}) {
  return <label className="field">{label}<select aria-label={label} value={value} onChange={e=>change(e.target.value)}>
    {empty&&<option value="">{empty}</option>}
    {options.map(row=><option key={row.id} value={row.id}>{row.label||row.id}</option>)}
  </select></label>;
}

function PathSelect({label,value,change}:{label:string;value?:RoomPath;change:(path?:RoomPath)=>void}) {
  return <NamedSelect label={label} value={value??"both"} options={[{id:"both",label:"Both paths"},{id:"near",label:"Near path"},{id:"far",label:"Far path"}]}
    change={path=>change(path==="both"?undefined:path as RoomPath)}/>;
}

function Position({label,at,doc,change}:{label:string;at:XY;doc:Level;change:(point:XY)=>void}) {
  return <div className="story-fields">
    <Num label={label+" X"} value={at.x} min={0} max={doc.width} change={x=>change({...at,x})}/>
    <Num label={label+" Y"} value={at.y} min={0} max={doc.height} change={y=>change({...at,y})}/>
  </div>;
}

function PathAssignments({doc,room,change}:{doc:Level;room:StoryRoom;change:ChangeRoom}) {
  const [part,setPart]=useState<Parts>("objects"),[selected,setSelected]=useState("");
  const choices:Options=part==="objects"?doc.objects.map(o=>({id:o.id,label:o.id+" ("+o.kind+")"})):
    part==="tiles"?doc.world2d.entities.flatMap(o=>o.name&&o.tileset?[{id:o.name}]:[]):
    (room.interactions??[]).map(o=>({id:o.id,label:o.label}));
  const item=choices.some(row=>row.id===selected)?selected:choices[0]?.id;
  return <TaskDisclosure scope="scene.paths" name="Path assignments">
    <p className="quiet">Choose which path can reach an object, tile layer or interaction. A spawn or arrival sets the path where the player enters.</p>
    <NamedSelect label="Assignment type" value={part} options={[{id:"objects",label:"Objects and arrivals"},{id:"tiles",label:"Tile layers"},{id:"interactions",label:"Interactions"}]} change={id=>{setPart(id as Parts);setSelected("");}}/>
    {item?<><NamedSelect label="Assign item" value={item} options={choices} change={setSelected}/>
      <PathSelect label="Assigned path" value={room.depth?.[part]?.[item]} change={path=>change(draft=>{
        if(path){const depth=draft.depth??={crossings:[]};(depth[part]??={})[item]=path;}
        else delete draft.depth?.[part]?.[item];
      })}/></>:<p className="quiet">Add {part==="tiles"?"a named tile layer":part==="objects"?"an object":"an interaction"} to this room to assign its path.</p>}
  </TaskDisclosure>;
}

type SceneProps={doc:Level;room:StoryRoom;change:ChangeRoom;placement:Placement|null;onPlace:(p:Placement|null)=>void};
export function RoomPaths({doc,room,change,placement,onPlace,player,preview,onPreview,selected,onSelect}:SceneProps&{
  player?:string;preview:string;onPreview:(id:string)=>void;selected:string;onSelect:(id:string)=>void;
}) {
  const rows=room.depth?.crossings??[];
  const crossing=rows.find(row=>row.id===selected)??rows[0];
  const nearLayer=room.depth?.nearLayer??playerLayer(doc,player),farLayer=room.depth?.farLayer??nearLayer-2;
  function patch(values:Partial<Crossing>) {
    change(draft=>Object.assign(draft.depth!.crossings.find(row=>row.id===crossing.id)!,values));
  }
  function begin(p:Placement){onPreview("");onPlace(p);}
  return <TaskDisclosure scope="sideview.scene" name="Path crossings" summary={rows.length} id="room-crossings">
    <p className="quiet">Connect two places in this room. Players press Interact at either end to cross.</p>
    <button disabled={!!placement} onClick={()=>begin({kind:"crossing"})}>Place crossing</button>
    {crossing&&<>
      <NamedSelect label="Crossing" value={crossing.id} options={rows} change={id=>{onPreview("");onSelect(id);}}/>
      <label className="field">Crossing label<input maxLength={100} value={crossing.label??""} placeholder={crossing.id}
        onChange={e=>patch({label:e.target.value.trim()?e.target.value:undefined})}/></label>
      <button aria-pressed={preview===crossing.id} disabled={!!placement} onClick={()=>onPreview(preview===crossing.id?"":crossing.id)}>
        {preview===crossing.id?"Stop preview":"Preview crossing"}</button>
      <TaskDisclosure scope="scene.paths" name="Crossing details">
        {(["near","far"] as const).map(end=><div key={end}>
          <Position label={end==="near"?"Near":"Far"} at={crossing[end]} doc={doc} change={point=>{
            const opposite=crossing[end==="near"?"far":"near"];
            if(point.x!==opposite.x||point.y!==opposite.y)patch({[end]:point});
          }}/>
          <button disabled={!!placement} onClick={()=>begin({kind:"move-endpoint",id:crossing.id,endpoint:end})}>Move {end} endpoint</button>
        </div>)}
        <div className="story-fields">
          <Num label="Activation radius (px)" min={1} max={512} value={crossing.radius??40} change={radius=>patch({radius})}/>
          <Num label="Crossing time (s)" min={0.05} max={10} step={0.05} value={crossing.seconds??0.35} change={seconds=>patch({seconds})}/>
        </div>
        <button onClick={()=>{onPlace(null);onPreview("");change(draft=>{draft.depth!.crossings=draft.depth!.crossings.filter(row=>row.id!==crossing.id);});}}>Remove crossing</button>
      </TaskDisclosure>
    </>}
    <PathAssignments doc={doc} room={room} change={change}/>
    <TaskDisclosure scope="scene.paths" name="Player draw layers">
      <p className="quiet">Higher layers draw the player in front of more scenery.</p>
      <div className="story-fields">
        <Num label="Near draw layer" min={room.depth?.farLayer===undefined?-1000000:farLayer+1} max={1000000} value={nearLayer} change={layer=>change(draft=>{(draft.depth??={crossings:[]}).nearLayer=Math.round(layer);})}/>
        <Num label="Far draw layer" min={-1000000} max={nearLayer-1} value={farLayer} change={layer=>change(draft=>{(draft.depth??={crossings:[]}).farLayer=Math.round(layer);})}/>
      </div>
      <button disabled={room.depth?.nearLayer===undefined&&room.depth?.farLayer===undefined} onClick={()=>change(draft=>{
        if(draft.depth){delete draft.depth.nearLayer;delete draft.depth.farLayer;}
      })}>Use player’s default layers</button>
    </TaskDisclosure>
  </TaskDisclosure>;
}

export function ShootingMarkers({doc,room,change,placement,onPlace,entities,selected,onSelect,usesFor}:SceneProps&{
  entities:string[];selected:{target:string;pickup:string};onSelect:(kind:"target"|"pickup",id:string)=>void;
  usesFor:(id:string)=>StoryUse[];
}) {
  const targets=room.shooting?.targets??[],pickups=room.shooting?.pickups??[];
  const target=targets.find(row=>row.id===selected.target)??targets[0];
  const pickup=pickups.find(row=>row.id===selected.pickup)??pickups[0];
  const bindings=[...targets,...pickups];
  const visuals=(owner:string)=>entities.filter(name=>!bindings.some(row=>row.entity===name&&row.id!==owner)).map(id=>({id}));
  function patchTarget(values:Partial<Target>){change(draft=>Object.assign(draft.shooting!.targets!.find(row=>row.id===target.id)!,values));}
  function patchPickup(values:Partial<AmmoPickup>){change(draft=>Object.assign(draft.shooting!.pickups!.find(row=>row.id===pickup.id)!,values));}
  return <TaskDisclosure scope="sideview.scene" name="Targets and pickups" summary={targets.length+pickups.length} id="room-shooting">
    <div className="story-action-row">
      <button disabled={!!placement} onClick={()=>onPlace({kind:"target"})}>Place target</button>
      <button disabled={!!placement} onClick={()=>onPlace({kind:"pickup"})}>Place ammo pickup</button>
    </div>
    {target&&<>
      <NamedSelect label="Target" value={target.id} options={targets} change={id=>onSelect("target",id)}/>
      <Num label="Target health" min={0.01} max={100000} value={target.health} change={health=>patchTarget({health})}/>
      <PathSelect label="Target path" value={target.path} change={path=>patchTarget({path})}/>
      <TaskDisclosure scope="scene.shooting" name="Target details">
        <Position label="Target" at={target} doc={doc} change={patchTarget}/>
        <div className="story-fields">
          <Num label="Target width" min={1} max={doc.width} value={target.width} change={width=>patchTarget({width})}/>
          <Num label="Target height" min={1} max={doc.height} value={target.height} change={height=>patchTarget({height})}/>
        </div>
        <NamedSelect label="Target artwork" value={target.entity??""} options={visuals(target.id)} empty="Built-in marker" change={entity=>patchTarget({entity:entity||undefined})}/>
        <div className="story-action-row"><button disabled={!!placement} onClick={()=>onPlace({kind:"move-target",id:target.id})}>Move target</button>
          <RemoveStoryRecord label="Remove target" uses={usesFor(target.id)}
            remove={()=>{onPlace(null);change(draft=>{draft.shooting!.targets=draft.shooting!.targets!.filter(row=>row.id!==target.id);});}}/></div>
      </TaskDisclosure>
    </>}
    {pickup&&<>
      <NamedSelect label="Ammo pickup" value={pickup.id} options={pickups} change={id=>onSelect("pickup",id)}/>
      <Num label="Ammo amount" min={1} max={100000} value={pickup.amount} change={amount=>patchPickup({amount:Math.round(amount)})}/>
      <PathSelect label="Pickup path" value={pickup.path} change={path=>patchPickup({path})}/>
      <TaskDisclosure scope="scene.shooting" name="Pickup details">
        <Position label="Pickup" at={pickup} doc={doc} change={patchPickup}/>
        <Num label="Pickup radius (px)" min={1} max={512} value={pickup.radius??32} change={radius=>patchPickup({radius})}/>
        <NamedSelect label="Pickup artwork" value={pickup.entity??""} options={visuals(pickup.id)} empty="Built-in marker" change={entity=>patchPickup({entity:entity||undefined})}/>
        <div className="story-action-row"><button disabled={!!placement} onClick={()=>onPlace({kind:"move-pickup",id:pickup.id})}>Move ammo pickup</button>
          <RemoveStoryRecord label="Remove ammo pickup" uses={usesFor(pickup.id)}
            remove={()=>{onPlace(null);change(draft=>{draft.shooting!.pickups=draft.shooting!.pickups!.filter(row=>row.id!==pickup.id);});}}/></div>
      </TaskDisclosure>
    </>}
  </TaskDisclosure>;
}
