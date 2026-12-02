import type { ReactNode } from "react";
import type { Level } from "./data";
import { Icon } from "./Icon";
import type { RoomCombat, RoomEnemy, RoomMechanics, RoomPushProp } from "./mechanics";
import { TaskDisclosure } from "./TaskDisclosure";
import {stageDefinitions} from "./placedMechanics";
import {MechanicGraphic,type MechanicArtAccess} from "./MechanicGraphic";
import {graphicKey,graphicSlotsForSelection,mechanicKindForSelection,writeGraphic} from "./mechanicGraphics";
import { difficultyFields, features, objectFields, perceptionFields, playerFields, surfaces, validateFeature,
  type MechanicField } from "./advancedMechanics";
import { mechanicTarget, type MechanicSelection } from "./viewportItems";

type Options = {
  minimum?: number;
  maximum?: number;
  positive?: boolean;
  step?: number;
  integer?: boolean;
};
type Field<Key extends string> = Options & {key: Key; label: string; fallback: number};
type Props = {
  doc: Level;
  edit: (change: (draft: Level) => void) => void;
  selection?: MechanicSelection;
  art?:MechanicArtAccess;
  onRemove?: (item: MechanicSelection) => void;
};

const combatFields: Field<keyof RoomCombat>[] = [
  {key:"health", label:"Maximum health", fallback:5, positive:true},
  {key:"meleeDamage", label:"Melee damage", fallback:0, minimum:0},
  {key:"projectileDamage", label:"Projectile damage", fallback:0, minimum:0},
  {key:"cooldown", label:"Attack cooldown (s)", fallback:.32, positive:true, step:.01},
  {key:"knockback", label:"Knockback (px)", fallback:0, minimum:0},
  {key:"respawnDelay", label:"Respawn delay (s)", fallback:.65, minimum:0, step:.05},
];
const positionFields = [
  {key:"x", label:"Position X", fallback:0},
  {key:"y", label:"Position Y", fallback:0},
] as const;
const enemyFields: Field<"x" | "y" | "health" | "speed" | "range" | "damage">[] = [
  ...positionFields,
  {key:"health", label:"Health", fallback:3, positive:true},
  {key:"speed", label:"Speed (px/s)", fallback:40, minimum:0},
  {key:"range", label:"Range (px)", fallback:72, positive:true},
  {key:"damage", label:"Damage", fallback:1, minimum:0},
];
const propFields: Field<"x" | "y" | "width" | "height" | "speed">[] = [
  ...positionFields,
  {key:"width", label:"Width", fallback:24, positive:true},
  {key:"height", label:"Height", fallback:24, positive:true},
  {key:"speed", label:"Push speed (px/s)", fallback:70, positive:true},
];
const waveFields: Field<"count" | "delay">[] = [
  {key:"count", label:"Wave count", fallback:1, minimum:1, integer:true},
  {key:"delay", label:"Delay between waves (s)", fallback:1, minimum:0, step:.1},
];

function Row({label, children}: {label: string; children: ReactNode}) {
  return <div className="scene-property-row"><span>{label}</span><div className="scene-property-values">{children}</div></div>;
}

function NumericFields<Key extends string>({fields, values, change, reset}: {
  fields: Field<Key>[];
  values: Partial<Record<Key, number>>;
  change: (key: Key, value: number) => boolean | void;
  reset?: (key: Key) => void;
}) {
  return fields.map(({key,label,fallback,minimum,maximum,positive,step=1,integer})=>{
    const value=values[key]??fallback;
    return <Row key={key} label={label}>
      <span className="scene-property-cell">
        <input key={value} type="number" aria-label={label} title={label} defaultValue={value}
          min={minimum??(positive?0:undefined)} max={maximum} step={step} data-commit-on-save="true"
          onBlur={event=>{
            const input=event.currentTarget, next=input.valueAsNumber;
            if(!(Number.isFinite(next) && (!positive||next>0) && (minimum===undefined||next>=minimum) &&
                (maximum===undefined||next<=maximum) && (!integer||Number.isInteger(next)) &&
                next!==value && change(key,next)!==false)) input.value=String(value);
          }}
          onKeyDown={event=>{
            if(event.key==="Escape"){
              event.stopPropagation();
              event.preventDefault();
              event.currentTarget.value=String(value);
              event.currentTarget.blur();
            } else if(event.key==="Enter") event.currentTarget.blur();
          }}/>
      </span>
      {reset && values[key]!==undefined && <button type="button" className="scene-property-details"
        aria-label={"Reset "+label.toLowerCase()} title={"Reset "+label.toLowerCase()}
        onClick={()=>reset(key)}><Icon name="rotate" size={12}/></button>}
    </Row>;
  });
}

function RemoveButton({label, onClick, title}: {label:string; onClick:()=>void; title?:string}) {
  return <button type="button" className="scene-property-details" onClick={onClick} title={title}>
    <Icon name="trash" size={13}/>{label}
  </button>;
}

const behaviors: RoomEnemy["behavior"][] = ["patrol","chase","flee","guard","follow","escort"];
const friendly=(enemy:RoomEnemy)=>enemy.behavior==="follow"||enemy.behavior==="escort";
type Value = number | string | boolean;
type Update = (key:string,value:Value)=>void;

function AuthoredFields({fields,row,update,defaults={}}: {
  fields:MechanicField[]; row:object; update:(key:string,value:Value)=>boolean|void; defaults?:Record<string,Value>;
}) {
  const values=row as Record<string,unknown>;
  return fields.map(field=>{
    const value=values[field.id]??defaults[field.id]??field.initial;
    if(typeof value==="number") return <NumericFields key={field.id} values={{[field.id]:value}} fields={[{
      key:field.id,label:field.label,fallback:value,minimum:field.min,maximum:field.max,step:field.step,integer:field.whole,
    }]} change={update}/>;
    return <Row key={field.id} label={field.label}><span className="scene-property-cell">
      <input key={String(value)} aria-label={field.label} defaultValue={String(value)} data-commit-on-save="true"
        onBlur={event=>{
          const next=event.currentTarget.value.trim();
          if(!next || next===value || update(field.id,next)===false) event.currentTarget.value=String(value);
        }} onKeyDown={event=>{
          if(event.key==="Escape"){
            event.stopPropagation();
            event.currentTarget.value=String(value);
            event.currentTarget.blur();
          } else if(event.key==="Enter") event.currentTarget.blur();
        }}/>
    </span></Row>;
  });
}

function Toggle({id,label,checked,update}: {id:string;label:string;checked:boolean;update:Update}) {
  return <Row label={label}><input type="checkbox" aria-label={label} checked={checked}
    onChange={event=>update(id,event.currentTarget.checked)}/></Row>;
}

const markerGroups = [
  {kind:"physical-object",key:"objects",name:"Physical objects"},
  {kind:"socket",key:"sockets",name:"Object slots"},
  {kind:"surface",key:"surfaces",name:"Surfaces"},
  {kind:"feature",key:"features",name:"Room features"},
  {kind:"stage",key:"stages",name:"Advanced mechanics"},
] as const;

export function removePlacedMechanic(level: Level, item: MechanicSelection) {
  const mechanics = level.mechanics;
  const target = mechanics && mechanicTarget(level, item);
  if (!mechanics || !target) return;
  const keep = (row: {id: string}) => row.id !== item.id;
  const removeEmpty = (key: "enemies"|"props"|"objects"|"sockets"|"surfaces"|"features"|"stages") => {
    if (!mechanics[key]?.length) delete mechanics[key];
  };
  switch (item.kind) {
    case "enemy":
      mechanics.enemies = mechanics.enemies?.filter(keep);
      if (!mechanics.enemies?.some(enemy => !friendly(enemy))) delete mechanics.waves;
      removeEmpty("enemies");
      break;
    case "prop":
      mechanics.props = mechanics.props?.filter(keep);
      removeEmpty("props");
      break;
    case "power-up":
      if (mechanics.player) mechanics.player.powerUps = mechanics.player.powerUps?.filter(keep);
      break;
    case "physical-object":
      mechanics.objects = mechanics.objects?.filter(keep);
      for (const socket of mechanics.sockets ?? []) if (socket.accepts === item.id) delete socket.accepts;
      removeEmpty("objects");
      break;
    case "socket":
      mechanics.sockets = mechanics.sockets?.filter(keep);
      removeEmpty("sockets");
      break;
    case "surface":
      mechanics.surfaces = mechanics.surfaces?.filter(keep);
      removeEmpty("surfaces");
      break;
    case "feature": {
      const raceStart = mechanics.features?.some(row => row.id === item.id && row.kind === "race-start");
      mechanics.features = mechanics.features?.filter(row => keep(row) && !(raceStart && row.kind === "race-split"));
      removeEmpty("features");
      break;
    }
    case "stage": {
      const board = mechanics.stages?.some(row => row.id === item.id && row.kind === "tactics-board");
      mechanics.stages = mechanics.stages?.filter(row => keep(row) &&
        !(board && ["tactics-unit", "movement-cost"].includes(row.kind)));
      removeEmpty("stages");
      break;
    }
  }
  if (!Object.keys(mechanics).length) delete level.mechanics;
}

export function RoomMechanicsInspector({doc, edit, selection, art, onRemove}: Props) {
  const mechanics=doc.mechanics;
  if(!mechanics) return null;
  const enemies=mechanics.enemies??[], props=mechanics.props??[];

  function change(apply:(draft:RoomMechanics)=>void) {
    edit(draft=>{
      if(!draft.mechanics) return;
      apply(draft.mechanics);
      if(!Object.keys(draft.mechanics).length) delete draft.mechanics;
    });
  }
  function removePlacement(item: MechanicSelection) {
    if (onRemove) onRemove(item);
    else edit(draft => removePlacedMechanic(draft, item));
  }

  function enemyFieldsFor(enemy: RoomEnemy) {
    const update=(apply:(draft:RoomEnemy)=>void)=>change(draft=>{
      const row=draft.enemies?.find(item=>item.id===enemy.id);
      if(row) apply(row);
    });
    return <>
      <Row label="ID"><code>{enemy.id}</code></Row>
      <Row label="Behavior">
        <select aria-label="Behavior" value={enemy.behavior??"patrol"} onChange={event=>{
          const behavior=event.currentTarget.value as RoomEnemy["behavior"];
          change(draft=>{
            const row=draft.enemies?.find(item=>item.id===enemy.id);
            if(!row) return;
            row.behavior=behavior;
            if(friendly(row)) delete row.perception;
            if(behavior==="escort") row.destination??={x:row.x+48<=doc.width?row.x+48:Math.max(0,row.x-48),y:row.y};
            if(!draft.enemies?.some(item=>!friendly(item))) delete draft.waves;
          });
        }}>
          {behaviors.map(behavior=><option key={behavior} value={behavior}>
            {behavior[0].toUpperCase()+behavior.slice(1)}
          </option>)}
        </select>
      </Row>
      <NumericFields fields={friendly(enemy)?enemyFields.filter(field=>field.key!=="damage"&&field.key!=="range"):enemyFields}
        values={enemy} change={(key,value)=>update(row=>{row[key]=value;})}/>
      {friendly(enemy)&&<NumericFields fields={[{key:"followDistance",label:"Follow distance",fallback:32,minimum:0}]}
        values={enemy} change={(key,value)=>update(row=>{row[key]=value;})}/>}
      {enemy.behavior==="escort"&&<>
        <NumericFields fields={[
          {key:"x",label:"Destination X",fallback:enemy.x,minimum:0,maximum:doc.width},
          {key:"y",label:"Destination Y",fallback:enemy.y,minimum:0,maximum:doc.height},
        ]} values={enemy.destination??{}} change={(key,value)=>update(row=>{
          row.destination={x:row.x,y:row.y,...row.destination,[key]:value};
        })}/>
        <NumericFields fields={[{key:"arrivalRadius",label:"Arrival radius",fallback:20,positive:true}]}
          values={enemy} change={(key,value)=>update(row=>{row[key]=value;})}/>
      </>}
      {!friendly(enemy)&&<TaskDisclosure scope="scene.room-mechanics.enemy" name="Perception" defaultOpen={!!enemy.perception}>
        <Toggle id="perception" label="Enable perception" checked={!!enemy.perception} update={(_,enabled)=>update(row=>{
          if(enabled) row.perception={};
          else delete row.perception;
        })}/>
        {enemy.perception&&<>
          <AuthoredFields fields={perceptionFields} row={enemy.perception}
            update={(key,value)=>update(row=>{if(row.perception) Object.assign(row.perception,{[key]:value});})}/>
          <Toggle id="returnToPost" label="Return to post" checked={enemy.perception.returnToPost??true}
            update={(_,value)=>update(row=>{if(row.perception) row.perception.returnToPost=!!value;})}/>
        </>}
      </TaskDisclosure>}
      <Row label="Artwork"><select aria-label="Character artwork" value={enemy.entity??""} onChange={event=>{
        const item=event.currentTarget.value;
        update(row=>{if(item) row.entity=item;else delete row.entity;});
      }}>
        <option value="">Built-in marker</option>
        {doc.world2d.entities.filter(node=>node.name && (node.kind==="sprite"||node.kind==="rig")&&
          !["player","courier"].includes(node.name)&&!enemies.some(row=>row.id!==enemy.id&&row.entity===node.name))
          .map(node=><option key={node.name}>{node.name}</option>)}
      </select></Row>
      <RemoveButton label={friendly(enemy)?"Remove companion":"Remove enemy"} title={
        enemies.filter(item=>!friendly(item)).length===1&&!friendly(enemy)&&mechanics?.waves?"Remove last enemy and its waves":undefined}
        onClick={()=>removePlacement({kind:"enemy",id:enemy.id})}/>
    </>;
  }

  function propFieldsFor(prop: RoomPushProp) {
    const width=prop.width??24, height=prop.height??24;
    const limits={x:doc.width-width, y:doc.height-height, width:doc.width-prop.x, height:doc.height-prop.y};
    const fields=propFields.map(field=>field.key==="speed"?field:{
      ...field, maximum:Math.max(0,limits[field.key]),
      minimum:field.key==="x"||field.key==="y"?0:undefined,
    });
    return <>
      <Row label="ID"><code>{prop.id}</code></Row>
      <NumericFields fields={fields} values={prop} change={(key,value)=>change(draft=>{
        const row=draft.props?.find(item=>item.id===prop.id);
        if(row) row[key]=value;
      })}/>
      <RemoveButton label="Remove prop" onClick={()=>removePlacement({kind:"prop",id:prop.id})}/>
    </>;
  }

  function markerFieldsFor(item: MechanicSelection): ReactNode {
    const row=mechanicTarget(doc,item);
    if(!row) return null;
    const enemy=item.kind==="enemy"?mechanics?.enemies?.find(value=>value.id===item.id):undefined;
    const prop=item.kind==="prop"?mechanics?.props?.find(value=>value.id===item.id):undefined;
    if(enemy) return enemyFieldsFor(enemy);
    if(prop) return propFieldsFor(prop);
    const feature=item.kind==="feature"?mechanics?.features?.find(value=>value.id===item.id):undefined;
    const surface=item.kind==="surface"?mechanics?.surfaces?.find(value=>value.id===item.id):undefined;
    const physical=item.kind==="physical-object"?mechanics?.objects?.find(value=>value.id===item.id):undefined;
    const socket=item.kind==="socket"?mechanics?.sockets?.find(value=>value.id===item.id):undefined;
    const stage=item.kind==="stage"?mechanics?.stages?.find(value=>value.id===item.id):undefined;
    const width="width" in row?Number(row.width??0):0,height="height" in row?Number(row.height??0):0;
    const maxWidth=feature?.kind==="variant"?Math.min(doc.width-row.x,doc.width-(feature.alternateX??64)):doc.width-row.x;
    const geometry:MechanicField[]=[
      {id:"x",label:"Position X",initial:0,min:0,max:doc.width-width},
      {id:"y",label:"Position Y",initial:0,min:0,max:doc.height-height},
      ...(width?[{id:"width",label:"Width",initial:width,min:1,max:maxWidth},
        {id:"height",label:"Height",initial:height,min:1,max:doc.height-row.y}]:[]),
    ];
    function update(key:string,value:Value) {
      if(feature){
        try {validateFeature({...feature,[key]:value},doc);}
        catch {return false;}
      }
      if(stage?.kind==="local-coop"&&key==="camera"&&value!=="shared"&&value!=="split") return false;
      edit(draft=>{
        const target=mechanicTarget(draft,item);
        if(target) Object.assign(target,{[key]:value});
      });
    }
    const fields=feature?[{id:"label",label:"Label",initial:feature.id},...features[feature.kind].fields??[]]:
      surface?surfaces[surface.kind].fields??[]:physical?objectFields:item.kind==="power-up"?playerFields.powerUps:
      stage?stageDefinitions(doc,stage.kind)?.fields??[]:[];
    return <>
      <Row label="ID"><code>{item.id}</code></Row>
      <AuthoredFields fields={[...geometry,...fields]} row={row} update={update}
        defaults={item.kind==="power-up"?{duration:5,damageMultiplier:1}:undefined}/>
      {physical&&<>
        <Toggle id="carryable" label="Carryable" checked={physical.carryable??true} update={update}/>
        <Toggle id="breakable" label="Breakable" checked={physical.breakable??false} update={update}/>
        <Toggle id="stackable" label="Stackable" checked={physical.stackable??true} update={update}/>
      </>}
      {socket&&<Row label="Accepts object"><select aria-label="Accepts object" value={socket.accepts??""}
        onChange={event=>update("accepts",event.currentTarget.value)}>
        <option value="">Any object</option>
        {mechanics?.objects?.map(object=><option key={object.id}>{object.id}</option>)}
      </select></Row>}
      <RemoveButton label={item.kind==="power-up"?"Remove power-up":
        item.kind==="physical-object"?"Remove object":item.kind==="stage"?"Remove mechanic":"Remove "+item.kind} onClick={()=>removePlacement(item)}
        title={feature?.kind==="race-start"?"Remove race start and its split gates":undefined}/>
    </>;
  }

  const scope="scene.room-mechanics";
  if(selection) return <div className="scene-properties">
    {markerFieldsFor(selection)}
    {art&&graphicSlotsForSelection(doc,selection).map(slot=>{
      const key=graphicKey(slot,selection.id)!;
      const target=mechanicTarget(doc,selection);
      return <MechanicGraphic key={key} access={art} slot={slot} name={selection.id}
        value={mechanics.graphics?.[key]??""} footprint={target&&"width" in target?target:undefined}
        builtIn={{kind:mechanicKindForSelection(doc,selection),values:{...target}}}
        choose={file=>edit(draft=>writeGraphic(draft,key,file))}/>;
    })}
  </div>;
  const {combat,waves,player,difficulty}=mechanics;
  return <div className="scene-properties">
    {combat&&<TaskDisclosure scope={scope} name="Combat" defaultOpen>
      <NumericFields fields={combatFields} values={combat} change={(key,value)=>change(draft=>{
        if(draft.combat) draft.combat[key]=value;
      })} reset={key=>change(draft=>{
        const active=draft.combat;
        if(active) delete active[key];
      })}/>
      <RemoveButton label="Remove combat settings" onClick={()=>change(draft=>{delete draft.combat;})}/>
    </TaskDisclosure>}
    {!!enemies.length && <TaskDisclosure scope={scope} name="Enemies and companions" summary={enemies.length} defaultOpen>
      {enemies.map(enemy=><TaskDisclosure key={enemy.id} scope={scope+".enemies"} name={enemy.id}>
        {enemyFieldsFor(enemy)}
      </TaskDisclosure>)}
    </TaskDisclosure>}
    {waves&&<TaskDisclosure scope={scope} name="Waves" defaultOpen>
      <NumericFields fields={waveFields} values={waves} change={(key,value)=>change(draft=>{
        if(draft.waves) draft.waves[key]=value;
      })}/>
      <RemoveButton label="Remove waves" onClick={()=>change(draft=>{delete draft.waves;})}/>
    </TaskDisclosure>}
    {!!props.length && <TaskDisclosure scope={scope} name="Push/pull props" summary={props.length} defaultOpen>
      {props.map(prop=><TaskDisclosure key={prop.id} scope={scope+".props"} name={prop.id}>
        {propFieldsFor(prop)}
      </TaskDisclosure>)}
    </TaskDisclosure>}
    {markerGroups.map(group=>!!mechanics[group.key]?.length&&<TaskDisclosure key={group.key} scope={scope}
      name={group.name} summary={mechanics[group.key]?.length}>
      {mechanics[group.key]?.map(item=><TaskDisclosure key={item.id} scope={scope+"."+group.key} name={item.id}>
        {markerFieldsFor({kind:group.kind,id:item.id})}
      </TaskDisclosure>)}
    </TaskDisclosure>)}
    {difficulty&&<TaskDisclosure scope={scope} name="Difficulty">
      <AuthoredFields fields={difficultyFields} row={difficulty} defaults={{enemyHealth:1,enemySpeed:1,enemyDamage:1}}
        update={(key,value)=>change(draft=>{if(draft.difficulty) Object.assign(draft.difficulty,{[key]:value});})}/>
      <RemoveButton label="Restore room difficulty" onClick={()=>change(draft=>{delete draft.difficulty;})}/>
    </TaskDisclosure>}
    {player&&<TaskDisclosure scope={scope} name="Player systems">
      {(["stamina","shield","healing"] as const).map(key=>player[key]&&<TaskDisclosure key={key} scope={scope+".player"} name={key[0].toUpperCase()+key.slice(1)}>
        <AuthoredFields fields={playerFields[key]} row={player[key]!} defaults={{sprintDrain:0}}
          update={(id,value)=>change(draft=>{if(draft.player?.[key]) Object.assign(draft.player[key],{[id]:value});})}/>
        <RemoveButton label={"Remove "+key} onClick={()=>change(draft=>{if(draft.player) delete draft.player[key];})}/>
      </TaskDisclosure>)}
      {player.damageResistance!==undefined&&<AuthoredFields fields={playerFields.resistance} row={player}
        update={(_,value)=>change(draft=>{if(draft.player) draft.player.damageResistance=Number(value);})}/>}
      {player.effects?.map(effect=><TaskDisclosure key={effect.id} scope={scope+".effects"} name={effect.id}>
        <AuthoredFields fields={playerFields.effects} row={effect} defaults={{damagePerSecond:0}}
          update={(key,value)=>change(draft=>{
            const next=draft.player?.effects?.find(item=>item.id===effect.id);
            if(next) Object.assign(next,{[key]:value});
          })}/>
        <Toggle id="trigger" label="Apply on hit" checked={effect.trigger==="hit"} update={(_,value)=>change(draft=>{
          const next=draft.player?.effects?.find(item=>item.id===effect.id);
          if(next) next.trigger=value?"hit":"manual";
        })}/>
        <RemoveButton label="Remove status effect" onClick={()=>change(draft=>{
          if(draft.player) draft.player.effects=draft.player.effects?.filter(item=>item.id!==effect.id);
        })}/>
      </TaskDisclosure>)}
      {player.powerUps?.map(effect=><TaskDisclosure key={effect.id} scope={scope+".power-ups"} name={effect.id}>
        {markerFieldsFor({kind:"power-up",id:effect.id})}
      </TaskDisclosure>)}
      {player.equipment?.map(gear=><TaskDisclosure key={gear.id} scope={scope+".equipment"} name={gear.id}>
        <AuthoredFields fields={[...playerFields.equipment,{id:"durability",label:"Uses before breaking",initial:0,min:0}]}
          row={gear} defaults={{damageResistance:0}} update={(key,value)=>{
            if(typeof value==="string" && value.includes("/")) return false;
            change(draft=>{
              const item=draft.player?.equipment?.find(candidate=>candidate.id===gear.id);
              if(item && key==="durability"&&value===0) delete item.durability;
              else if(item) Object.assign(item,{[key]:value});
            });
          }}/>
        <RemoveButton label="Remove equipment" onClick={()=>change(draft=>{
          if(draft.player) draft.player.equipment=draft.player.equipment?.filter(item=>item.id!==gear.id);
        })}/>
      </TaskDisclosure>)}
    </TaskDisclosure>}
  </div>;
}
