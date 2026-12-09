import {useEffect,useState} from "react";
import {Icon} from "./Icon";
import {byId,eventTitle,fieldLabel,initialField,label,nextId,object,optional,options,records,references,str,titleOf,
  type Edit,type Location,type RecordData,type Value} from "./adventureData";
import type {Project} from "./data";
import {propertyGroups} from "./adventureWorkflows";
import {PurposeTabs} from "./WorkflowShell";
import {AdventureSpatial} from "./AdventureSpatial";
import {TaskDisclosure,revealAfterNavigation} from "./TaskDisclosure";

export function findInspectorControl(label:string) {
  const root=document.querySelector(".adv-detail-body");
  const controls=root?.querySelectorAll<HTMLElement>("input,select,textarea,button,summary,[tabindex]");
  return Array.from(controls??[]).find(el=>el.getAttribute("aria-label")===label)
    ?? Array.from(root?.querySelectorAll<HTMLElement>("summary,.adv-list-label")??[]).find(el=>el.firstChild?.textContent?.trim()===label);
}

function Input({name,value,change,long=false}:{name:string;value:string|number;change:(v:Value)=>void;long?:boolean}) {
  const [text,setText]=useState(String(value));
  useEffect(()=>setText(String(value)),[value]);
  function apply() {
    if(typeof value==="number"){
      const n=Number(text);
      if(text.trim()&&Number.isFinite(n)){if(n!==value)change(n);}
      else setText(String(value));
    }else if(text!==value)change(text);
  }
  const props={"aria-label":name,value:text,onChange:(e:React.ChangeEvent<HTMLInputElement|HTMLTextAreaElement>)=>setText(e.target.value),onBlur:apply};
  return <label className="adv-field"><span>{name}</span>{long?<textarea {...props} rows={3}/>:
    <input {...props} type={typeof value==="number"?"number":"text"} step="any"
      onKeyDown={e=>{if(e.key==="Enter")e.currentTarget.blur();}}/>}</label>;
}
const valueTypes:RecordData={Text:"",Number:0,"Yes or no":false,Group:{},List:[]};
const nestedFields:Record<string,RecordData>={
  choices:{id:"",label:"",text:"",relationship:0,flag:"",price:0},schedule:{from:8,to:18,instance:""},
  variations:{flag:"",text:""},fields:{label:"District",binding:"district"},
  interiorActor:{x:0,y:0,scale:1,flip:false},hudPosition:{x:0,y:0},
};
function AddProperty({record,choices={},custom=false,done}:{record:RecordData;choices?:RecordData;custom?:boolean;done:(key:string,value:Value)=>void}) {
  const [selected,select]=useState(""),[name,setName]=useState(""),[type,setType]=useState("Text");
  const keys=Object.keys(choices).filter(k=>!Object.hasOwn(record,k));
  function add(k:string,value:Value) {done(k,structuredClone(value));select("");setName("");}
  return <>{keys.length>0&&<div className="adv-addprop">
    <select aria-label="Field to add" value={keys.includes(selected)?selected:""} onChange={e=>select(e.target.value)}>
      <option value="">Choose property…</option>{keys.map(k=><option key={k} value={k}>{label(k)}</option>)}</select>
    <button aria-label="Add property" disabled={!keys.includes(selected)} onClick={()=>add(selected,choices[selected])}><Icon name="plus"/></button>
  </div>}{custom&&<details className="adv-nested"><summary>Custom property</summary><div className="adv-addprop">
    <input aria-label="New property name" placeholder="Property name" value={name} onChange={e=>setName(e.target.value)}/>
    <select aria-label="Property type" value={type} onChange={e=>setType(e.target.value)}>
      {Object.keys(valueTypes).map(t=><option key={t}>{t}</option>)}</select>
    <button aria-label="Add custom property" disabled={!name.trim()||name.trim() in record}
      onClick={()=>add(name.trim(),valueTypes[type])}><Icon name="plus"/></button>
  </div></details>}</>;
}
type EntrySelection={entries?:Record<string,number>;selectEntry:(path:string,index:number)=>void;path?:string};
type FieldProps=EntrySelection & {data:RecordData;section:string;project:Project;field:string;value:Value;change:(v:Value)=>void;name?:string};
function Field(p:FieldProps) {
  const {field:key,value,change,data,section,project}=p;
  const [entryType,setEntryType]=useState("Text");
  const path=p.path||key,choice=p.entries?.[path]||0;
  const setChoice=(index:number)=>p.selectEntry(path,index);
  const name=p.name||fieldLabel(section,key),ref=references[key];
  const list=ref&&typeof value!=="number"&&!(section==="rules"&&key==="source")?records(data,ref):[];
  if(typeof value==="boolean")return <label className="adv-check"><span>{name}</span><input aria-label={name}
    type="checkbox" checked={value} onChange={e=>change(e.target.checked)}/></label>;
  if(Array.isArray(value)){
    const items=value;
    if(key==="sourceRegion" && items.length===4 && items.every(n=>typeof n==="number"))return <fieldset><legend>Source image rectangle (px)</legend>
      {["Left","Top","Width","Height"].map((axis,i)=><Input key={axis} name={"Source "+axis.toLowerCase()} value={Number(items[i])}
        change={n=>change(items.map((v,j)=>i===j?n:v))}/>)}</fieldset>;
    if((key==="requires"||key==="items")&&list.length&&value.every(v=>typeof v==="string"))return <details className="adv-nested">
      <summary>{name} <small>{value.length}</small></summary>
      <div className="adv-refchecks">{list.map(row=><label key={str(row.id)}><input type="checkbox" checked={value.includes(str(row.id))}
        onChange={e=>change(e.target.checked?[...value,row.id]:value.filter(v=>v!==row.id))}/>{titleOf(row)}</label>)}</div></details>;
    function emptyItem():Value {
      if(key==="points")return [0,0];
      if(key==="streets")return [0,0,32,32];
      if(key==="fields")return {...nestedFields.fields};
      if(key==="choices")return {id:"choice-"+(items.length+1),label:"Speak",text:"",relationship:0,flag:"",price:0};
      if(key==="schedule")return {from:8,to:18,instance:str(records(data,"instances")[0]?.id)};
      if(key==="variations")return {flag:"",text:""};
      if(items.length)return structuredClone(items[items.length-1]);
      return structuredClone(valueTypes[entryType]);
    }
    const i=Math.max(0,Math.min(choice,items.length-1)),v=items[i];
    const updateEntry=(replacement:Value)=>change(items.map((old,index)=>index===i?replacement:old));
    return <div className="adv-entry-editor"><span className="adv-list-label" tabIndex={-1}>{name} <small>{items.length}</small></span>
      {items.length>0&&<>
        <label className="adv-field"><span>Selected entry</span><select aria-label={"Selected "+name+" entry"} value={i}
          onChange={e=>setChoice(Number(e.target.value))}>
          {items.map((entry,index)=><option key={index} value={index}>{index+1}. {object(entry)?
            str(entry.label,str(entry.name,str(entry.id,"Entry"))):Array.isArray(entry)?entry.join(", "):String(entry)}</option>)}
        </select></label>
        {Array.isArray(v)&&v.length===2&&v.every(n=>typeof n==="number")?
          <div className="adv-point">{v.map((n,j)=><Input key={j} name={"Point "+(i+1)+" "+(j===0?"X":"Y")} value={Number(n)}
            change={z=>updateEntry(v.map((old,index)=>index===j?z:old))}/>)}</div>:
          object(v)?<>{Object.entries(v).map(([nested,entry])=><Field {...p} key={nested} path={path+"/"+i+"/"+nested} field={nested} name={undefined} value={entry}
            change={z=>updateEntry({...v,[nested]:z})}/>)}<AddProperty record={v} choices={nestedFields[key]} custom done={(k,z)=>updateEntry({...v,[k]:z})}/></>:<Field {...p} path={path+"/"+i} field="value" name={name+" "+(i+1)} value={v} change={updateEntry}/>}
        <button className="adv-minor" aria-label={"Remove "+name+" "+(i+1)} onClick={()=>change(items.filter((_,index)=>index!==i))}>Remove entry</button>
      </>}
      {!items.length&&!nestedFields[key]&&!["points","requires","items","streets"].includes(key)&&<label className="adv-field">Entry type
        <select value={entryType} onChange={e=>setEntryType(e.target.value)}>{Object.keys(valueTypes).map(t=><option key={t}>{t}</option>)}</select></label>}
      <button className="adv-minor" onClick={()=>{setChoice(items.length);change([...items,emptyItem()]);}}>
        <Icon name="plus" size={13}/>{key==="points"?"Append point":key==="fields"?"Add binding":"Add entry"}</button>
    </div>;
  }
  if(object(value))return <details className="adv-nested" open={key==="overrides"||Object.hasOwn(value,"binding")}>
    <summary>{name}</summary>{Object.entries(value).map(([k,v])=><Field key={k} {...p} path={path+"/"+k} name={undefined}
      field={k} value={v} change={z=>change({...value,[k]:z})}/>)}
    <AddProperty record={value} choices={nestedFields[key]} custom done={(k,z)=>change({...value,[k]:z})}/>
  </details>;
  let values=options[section+"."+key]||[];
  if(section==="rules" && key==="source" && object(data.projectInputs)) values=Object.keys(data.projectInputs);
  if(section==="screens"&&key==="binding")values=project.definition?.screenBindings??[];
  if(section==="screens"&&key==="kind")values=["hud","menu"];
  if(["art","interiorArt","pursuer","texture","icon"].includes(key))values=project.assets.filter(f=>/\.(png|svg)$/i.test(f));
  if(key==="rig")values=Object.keys(project.rigs||{});
  if(key==="controller")values=Object.keys(project.controllers||{});
  if(list.length || values.length){
    const choices=new Map<string,string>(list.map(r=>[str(r.id),titleOf(r)]));
    const seen=new Set<string>(),duplicates=new Set<string>();
    for(const title of choices.values()){if(seen.has(title))duplicates.add(title);seen.add(title);}
    for(const [id,title] of choices)if(duplicates.has(title))choices.set(id,title+" · "+id);
    for(const v of values)choices.set(v,key==="binding"?label(v):section==="rules"&&key==="event"?eventTitle(v):v);
    if(value&&!choices.has(String(value)))choices.set(String(value),String(value));
    return <label className="adv-field"><span>{name}</span><select value={String(value??"")} aria-label={name}
      onChange={e=>change(e.target.value)}><option value="">Choose…</option>{[...choices].map(([v,t])=><option key={v} value={v} title={v}>{t}</option>)}</select></label>;
  }
  return <Input name={name} value={value??""} long={["description","text","dialogue","summary","epilogue"].includes(key)||typeof value==="string"&&value.length>110} change={change}/>;
}

export function AdventureFields({data,project,location,row,edit,navigate,remove,duplicate,selectGroup,selectEntry,openSource}:{data:RecordData;project:Project;openSource:(file:string)=>void;
  location:Location;row:RecordData;edit:Edit;navigate:(section:string,id:string)=>void;remove:()=>void;duplicate:()=>void;selectGroup:(group:string)=>void;selectEntry:EntrySelection["selectEntry"]}) {
  const {section,id}=location;
  function update(fn:(r:RecordData)=>void){edit(doc=>{if(section==="presentation")doc.presentation??={};const r=object(doc[section])?doc[section] as RecordData:byId(doc,section,id);if(r)fn(r);});}
  const inherited=section==="instances"?byId(data,"prefabs",str(row.prefab)):undefined;
  const overrides=object(row.overrides)?row.overrides:{};
  const groups=propertyGroups(section,row);
  const purposes=Object.keys(groups);
  const selected=location.fieldGroup&&groups[location.fieldGroup]?location.fieldGroup:purposes[0];
  const fields=groups[selected]||[];
  const extras=fields.filter(k=>(optional[section]||[]).includes(k)&&!(k in row)&&k!=="overrides");
  const spatialFields=["motion","physics","scene_asset","scene_size","branch_overrides","hudScene"];
  const sorted=fields.filter(k=>k in row&&!spatialFields.includes(k)&&(!inherited||k!=="overrides"));
  const spatial=["districts","instances","prefabs","screens"].includes(section);
  const precision=spatial?sorted.filter(k=>["x","y","width","height","angle"].includes(k)):[];
  const renderField=(k:string)=><Field key={k} entries={location.entries} selectEntry={selectEntry} data={data}
    section={section} project={project} field={k} value={row[k]} change={v=>update(r=>{r[k]=v;})}/>;
  const overrideKeys=[...new Set([...Object.keys(inherited||{}),...optional.prefabs])].filter(k=>!["id","name","kind","prefab","x","y"].includes(k)&&!(k in overrides));
  function extract() {
    if(!inherited)return;
    const name=nextId(data,"prefabs",id+"-prefab");
    edit(doc=>{const r=byId(doc,section,id);if(!r)return;
      (doc.prefabs as RecordData[]).push({...structuredClone(inherited),...structuredClone(overrides),id:name,name:titleOf(row)});
      r.prefab=name;r.overrides={};
    });
    navigate("prefabs",name);
  }
  return <div className="adv-detail-body">
    {purposes.length>1&&<PurposeTabs label="Inspector purpose" items={purposes} value={selected} onChange={selectGroup} panelId="adventure-field-panel"
      getLabel={purpose=>{
        if(section!=="missions"||!["Requirements","Outcomes"].includes(purpose))return purpose;
        const count=groups[purpose].filter(key=>{
          const value=row[key];
          return value!=null&&value!==""&&(!Array.isArray(value)||value.length>0);
        }).length;
        return purpose+" ("+count+")";
      }}/>}
    <div role={purposes.length>1?"tabpanel":undefined} aria-label={selected} id="adventure-field-panel">
    {["instances","prefabs","presentation"].includes(section)&&<AdventureSpatial data={data} row={{...inherited,...row,...overrides}} project={project} player={section==="presentation"} openSource={openSource}
      update={(key,value)=>update(r=>{
        if(inherited){r.overrides={...(object(r.overrides)?r.overrides:{}),[key]:value};}
        else if(value===null)delete r[key];else r[key]=value;
      })}/>}
    {sorted.filter(k=>!precision.includes(k)&&!(section==="prefabs"&&k==="layer")).map(renderField)}
    {precision.length>0&&<TaskDisclosure scope={"adventure.build."+section} name="Precise placement">
      {precision.map(renderField)}</TaskDisclosure>}
    {section==="prefabs"&&sorted.includes("layer")&&<TaskDisclosure scope="adventure.build.prefabs" name="Layer settings">
      {renderField("layer")}</TaskDisclosure>}
    {!!extras.length&&<TaskDisclosure scope={"adventure."+section+"."+selected} name="Optional fields">
      <div className="adv-optional-fields">{extras.map(key=>{
        const name=fieldLabel(section,key);
        const files=key==="rig"?project.rigs:key==="controller"?project.controllers:undefined;
        const first=files&&Object.keys(files)[0];
        return <button key={key} aria-label={"Add "+name} disabled={!!files&&!first} onClick={()=>{
          update(r=>{r[key]=first??initialField(key);});
          revealAfterNavigation(()=>findInspectorControl(name));
        }}>
          <Icon name="plus" size={12}/>{name}
        </button>;
      })}</div>
    </TaskDisclosure>}
    {inherited&&selected==="Overrides"&&<div className="adv-overrides"><h4 tabIndex={-1} aria-label="Overrides">Instance overrides</h4>
      {Object.entries(overrides).map(([k,v])=><div key={k}>{!spatialFields.includes(k)&&<Field path={"overrides/"+k} entries={location.entries} selectEntry={selectEntry} data={data} section={section} project={project} field={k} value={v} name={"Override "+label(k)}
        change={z=>update(r=>{r.overrides={...(object(r.overrides)?r.overrides:{}),[k]:z};})}/>}
        <button className="adv-minor" onClick={()=>update(r=>{if(object(r.overrides))delete r.overrides[k];})}>Revert {label(k)}</button></div>)}
      {overrideKeys.length>0&&<AddProperty record={overrides} choices={Object.fromEntries(overrideKeys.map(k=>[k,inherited[k]??initialField(k)]))}
        done={(k,z)=>update(r=>{r.overrides={...(object(r.overrides)?r.overrides:{}),[k]:z};})}/>}
      <button className="adv-minor" onClick={()=>navigate("prefabs",str(row.prefab))}>Open source prefab</button>
      <button className="adv-minor" onClick={extract}>Create prefab from placement</button>
    </div>}
    {Array.isArray(data[section])&&<details className="adv-record-menu"><summary>Record options</summary><div className="adv-record-actions"><button onClick={duplicate}><Icon name="layers" size={14}/>Duplicate</button>
      <button onClick={remove}><Icon name="trash" size={14}/>Remove</button></div><code>{str(row.id)}</code></details>}
    </div>
  </div>;
}
