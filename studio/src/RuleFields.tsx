import { useId, useState } from "react";
import type { ReactNode } from "react";
import type {Rig,ArtProfile} from "./data";
import { Icon } from "./Icon";
import { Num } from "./Num";
import {TaskDisclosure} from "./TaskDisclosure";
import { MiniMap } from "./StudioMap";
import "./rule-condition-tree.css";
import {
  actionTypes,
  actionLabels,
  comparisons,
  conditionSubjects,
  blankCondition,
  displayId,
  movementAbilities,
  newFadeAction,
  opacityPercent,
  listObjects,
  type CatalogEvent,
  type Condition,
  type Operand,
  type Primitive,
  type Rooms,
  type Option,
  type RuleAction,
  type RuleDocument,
  type RuleTrigger,
  type ActionEntry,
} from "./ruleData";

export interface Context {
  docs: Rooms;
  actor?: string;
  inputActions?:string[];
  sequences?:string[];
  createSequence?:()=>string;
  openSequence?:(id:string)=>void;
  rigs?:Record<string,Rig>;profile?:ArtProfile;
  urls: Record<string, string>;
  assets: string[];
  catalog: CatalogEvent[];
  book: RuleDocument;
  actions?: ActionEntry[];
}
export function Field({ name, children }: { name: string; children: ReactNode }) {
  return (
    <label className="field">
      {name}
      {children}
    </label>
  );
}
export function Choice({
  name,
  value,
  choose,
  options,
  blank,
}: {
  name: string;
  value: string;
  choose: (s: string) => void;
  options: (string | Option)[];
  blank?: string;
}) {
  const rows = options.map((o) => (typeof o === "string" ? { value: o, label: o } : o));
  return (
    <Field name={name}>
      <select aria-label={name} value={value} onChange={(e) => choose(e.target.value)}>
        {blank !== undefined && <option value="">{blank}</option>}
        {value && !rows.some((o) => o.value === value) && (
          <option value={value}>{value} · unavailable</option>
        )}
        {rows.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </Field>
  );
}
export function Typed({
  name,
  type,
  value,
  change,
  options,
}: {
  name: string;
  type: string;
  value: Primitive | undefined;
  change: (v: Primitive) => void;
  options?: string[];
}) {
  const id = useId();
  if (type === "bool" || type === "boolean")
    return (
      <Choice
        name={name}
        value={String(value ?? false)}
        options={[{value:"false",label:"No"},{value:"true",label:"Yes"}]}
        choose={(v) => change(v === "true")}
      />
    );
  const number = ["number", "int", "integer", "ticks", "float"].includes(type);
  return (
    <Field name={name}>
      <input
        aria-label={name}
        type={number ? "number" : "text"}
        step={type === "int" || type === "ticks" ? 1 : "any"}
        list={options?.length ? id : undefined}
        value={String(value ?? "")}
        onChange={(e) => change(number ? Number(e.target.value) : e.target.value)}
      />
      {options?.length ? (
        <datalist id={id}>
          {options.map((o) => (
            <option key={o} value={o} />
          ))}
        </datalist>
      ) : null}
    </Field>
  );
}
export function JsonObject({
  name,
  value,
  change,
}: {
  name: string;
  value: Record<string, unknown>;
  change: (v: Record<string, unknown>) => void;
}) {
  const content = JSON.stringify(value, null, 2),
    [input, setInput] = useState<string | null>(null),
    [issue, setIssue] = useState("");
  const parse = () => {
    if (input === null) return;
    try {
      const obj = JSON.parse(input || "{}");
      if (!obj || Array.isArray(obj) || typeof obj !== "object") throw Error("Enter a JSON object.");
      change(obj);
      setInput(null);
      setIssue("");
    } catch (e) {
      setIssue(String(e));
    }
  };
  return (
    <Field name={name}>
      <textarea
        aria-label={name}
        spellCheck={false}
        rows={Math.min(7, Math.max(2, (input ?? content).split("\n").length))}
        value={input ?? content}
        onChange={(e) => setInput(e.target.value)}
        onBlur={parse}
      />
      {issue && <small role="alert">{issue}</small>}
    </Field>
  );
}
export function ObjectPicker({
  name,
  values,
  change,
  ctx,
  multiple = false,
  kind,
  blank,
}: {
  name: string;
  values: string[];
  change: (v: string[]) => void;
  ctx: Context;
  multiple?: boolean;
  kind?: string;
  blank?: string;
}) {
  const [map, setMap] = useState(false),
    [room, setRoom] = useState(values[0]?.split("/")[0] ?? Object.keys(ctx.docs)[0]),
    options = listObjects(ctx.docs, kind, ctx.actor);
  function pick(v: string) {
    if (!v) return change([]);
    if (!options.some((o) => o.value === v)) return;
    change(multiple ? [...new Set([...values, v])] : [v]);
    if (!multiple) setMap(false);
  }
  return (
    <div className="rule-reference">
      <div className="rule-picker">
        <Choice
          name={name}
          value={multiple ? "" : (values[0] ?? "")}
          choose={pick}
          options={options}
          blank={blank ?? (multiple ? "Add object…" : kind === "sprite-only" ? "Choose a sprite…" : "Any object")}
        />
        <button
          type="button"
          className="iconbtn"
          title={"Pick " + name.toLowerCase() + " on map"}
          aria-label={"Pick " + name.toLowerCase() + " on map"}
          onClick={() => setMap(!map)}
        >
          <Icon name="map" />
        </button>
      </div>
      {multiple && (
        <div className="rule-chips">
          {values.map((v) => (
            <button
              key={v}
              type="button"
              onClick={() => change(values.filter((i) => i !== v))}
              title={"Remove " + v}
            >
              {options.find(option=>option.value===v)?.label??v}
              <Icon name="close" size={11} />
            </button>
          ))}
        </div>
      )}
      {map && (
        <div className="rule-mini">
          <Choice
            name="Picker room"
            value={room}
            options={Object.values(ctx.docs).map((d) => ({ value: d.id, label: d.name }))}
            choose={setRoom}
          />
          <MiniMap profile={ctx.profile} rigs={ctx.rigs}
            doc={ctx.docs[room]}
            urls={ctx.urls}
            allowed={options
              .filter((o) => o.value.startsWith(room + "/"))
              .map((o) => o.value.slice(room.length + 1))}
            highlights={values.filter((v) => v.startsWith(room + "/")).map((v) => v.slice(room.length + 1))}
            pick={(id) => pick(room + "/" + id)}
          />
        </div>
      )}
    </div>
  );
}
export function PayloadFields({
  ctx,
  fields,
  values,
  change,
  name,
}: {
  ctx: Context;
  fields: Record<string, string>;
  values: Record<string, Primitive>;
  change: (x: Record<string, Primitive>) => void;
  name: string;
}) {
  const names = Object.keys(fields),
    left = names.filter((k) => !(k in values));
  return (
    <div className="rule-filters">
      {Object.entries(values).map(([k, v]) => (
        <div className="rule-picker" key={k}>
          {fields[k] === "object" ? (
            <ObjectPicker
              ctx={ctx}
              name={k}
              values={v ? [String(v)] : []}
              change={(v) => change({ ...values, [k]: v[0] ?? "" })}
            />
          ) : (
            <Typed
              name={k}
              type={fields[k] ?? typeof v}
              options={k==="action"?ctx.inputActions:undefined}
              value={v}
              change={(value) => change({ ...values, [k]: value })}
            />
          )}
          <button
            className="iconbtn"
            aria-label={"Remove " + k}
            onClick={() => {
              const next = { ...values };
              delete next[k];
              change(next);
            }}
          >
            <Icon name="close" size={14} />
          </button>
        </div>
      ))}
      {left.length > 0 && (
        <Choice
          name={name}
          blank="Choose a field…"
          value=""
          options={left}
          choose={(k) => {
            if (k)
              change({
                ...values,
                [k]: ["int", "number", "float", "ticks"].includes(fields[k])
                  ? 0
                  : fields[k] === "bool"
                    ? false
                    : "",
              });
          }}
        />
      )}
    </div>
  );
}
export function TriggerEditor({
  trigger,
  change,
  ctx,
}: {
  trigger: RuleTrigger;
  change: (v: RuleTrigger) => void;
  ctx: Context;
}) {
  const entry = ctx.catalog.find((e) => e.id === trigger.event);
  return (
    <>
      <Choice
        name="Trigger event"
        value={trigger.event}
        options={ctx.catalog.filter((e) => e.available).map((e) => ({ value: e.id, label: e.label }))}
        choose={(event) => change({ event })}
      />
      {trigger.event === "interval.elapsed" && (
        <Typed
          name="Interval in ticks"
          type="int"
          value={trigger.ticks ?? 1}
          change={(ticks) => change({ ...trigger, ticks: Number(ticks) })}
        />
      )}
      <ObjectPicker
        ctx={ctx}
        multiple
        name="Event sources"
        kind={trigger.event==="trigger.entered" || trigger.event==="trigger.exited" ? "trigger" : undefined}
        values={trigger.sources ?? (trigger.source ? [trigger.source] : [])}
        change={(sources) => {
          const { source: _, sources: __, ...rest } = trigger;
          change(sources.length ? { ...rest, sources } : rest);
        }}
      />
      <TaskDisclosure scope="classic.gameplay.rules.trigger" name="Event filters"
        summary={trigger.tag||Object.keys(trigger.filters??{}).length||undefined}>
      <Field name="Source tag">
        <input
          aria-label="Source tag"
          value={trigger.tag ?? ""}
          placeholder="Any tag"
          onChange={(e) => change({ ...trigger, tag: e.target.value || undefined })}
        />
      </Field>
      <PayloadFields
        ctx={ctx}
        fields={entry?.payload ?? {}}
        values={trigger.filters ?? {}}
        change={(filters) => change({ ...trigger, filters })}
        name="Add event filter"
      />
      </TaskDisclosure>
    </>
  );
}
const groups:Record<string,string>={all:"All of these conditions",any:"Any of these conditions",not:"The opposite of this condition"};
const optionsOf=(labels:Record<string,string>)=>Object.entries(labels).map(([value,label])=>({value,label}));
const fixedTypes=[{value:"boolean",label:"Yes / No"},{value:"number",label:"Number"},{value:"string",label:"Text"}];
const fieldTypes=(ctx:Context,event?:string):Record<string,string>=>({
  room:"string",source:"object",event:"string",tick:"int",...ctx.catalog.find(e=>e.id===event)?.payload,
});
function fixedValue(left:Operand,ctx:Context,event?:string):Primitive {
  const key=left.key??"";
  switch(left.kind) {
    case "literal": return left.value??true;
    case "variable": return ctx.book.variables.find(v=>v.id===key)?.default??true;
    case "field": {
      if(key==="room")return Object.keys(ctx.docs)[0]??"";
      if(key==="event")return event??"";
      const type=fieldTypes(ctx,event)[key];
      return type==="bool"?true:["int","number"].includes(type)?1:"";
    }
    case "objective": return "active";
    case "collected": case "inventory": case "timer": return 1;
    default: return true;
  }
}
function newOperand(kind:string,ctx:Context,defaultValue:Primitive=true):Operand {
  if(kind==="literal")return {kind,value:defaultValue};
  if(kind==="collected")return {kind};
  const key=kind==="field"?"room":kind==="variable"?ctx.book.variables[0]?.id:
    ["enabled","door","switch"].includes(kind)?listObjects(ctx.docs,kind==="enabled"?undefined:kind,ctx.actor)[0]?.value:
    Object.keys(ctx.book.initial[{objective:"objectives",timer:"timers"}[kind]??kind]??{})[0];
  return {kind,key:key??""};
}
function OperandFields({operand,change,ctx,event}:{operand:Operand;change:(o:Operand)=>void;ctx:Context;event?:string}) {
  const {kind,key=""}=operand, setKey=(key:string)=>change({...operand,key});
  if(kind==="literal")return <Typed name="Fixed value" type={typeof operand.value} value={operand.value}
    change={value=>change({...operand,value})}/>;
  if(kind==="collected")return <>
    <label className="check"><input type="checkbox" checked={operand.sources!==undefined}
      onChange={e=>change(e.target.checked?{kind,sources:[]}:{kind})}/>Count only selected pickups</label>
    {operand.sources&&<ObjectPicker ctx={ctx} multiple kind="pickup" name="Pickups to count" values={operand.sources}
      change={sources=>change({...operand,sources})}/>}
  </>;
  if(["door","enabled","switch"].includes(kind))return <ObjectPicker ctx={ctx} name={kind==="enabled"?"Object":displayId(kind)}
    kind={kind==="enabled"?undefined:kind} values={key?[key]:[]} change={v=>setKey(v[0]??"")}/>;
  if(kind==="variable" || kind==="field")return <Choice name={conditionSubjects[kind]} value={key}
    options={kind==="variable"?ctx.book.variables.map(v=>({value:v.id,label:v.name||displayId(v.id)})):
      Object.keys(fieldTypes(ctx,event)).map(k=>({value:k,label:displayId(k)}))}
    blank="Choose…" choose={setKey}/>;
  const group={objective:"objectives",timer:"timers"}[kind]??kind;
  return <Typed name={{inventory:"Inventory item",tag:"Tag",objective:"Objective",timer:"Timer"}[kind]??displayId(kind)}
    type="string" value={key} options={Object.keys(ctx.book.initial[group]??{})} change={v=>setKey(String(v))}/>;
}
export function ConditionEditor({condition:c,change,ctx,event,path="if",compact=false,controls}:{
  condition:Condition;change:(v:Condition)=>void;ctx:Context;event?:string;path?:string;compact?:boolean;controls?:ReactNode;
}) {
  const group=Object.hasOwn(groups,c.op),children=c.conditions??[];
  const left=c.left??{kind:"collected"}, right=c.right??{kind:"literal",value:fixedValue(left,ctx,event)};
  const numeric=typeof fixedValue(left,ctx,event)==="number";
  function setLeft(next:Operand) {
    const value=fixedValue(next,ctx,event);
    const op=!group && (typeof value==="number" || ["eq","ne"].includes(c.op))?c.op:"eq";
    change({op,left:next,right:right.kind!=="literal"||typeof value===typeof right.value?right:{kind:"literal",value}});
  }
  const leftField=<Choice name="Check" value={group?c.op:left.kind} options={optionsOf({...conditionSubjects,...groups})}
    choose={kind=>{
      if(!Object.hasOwn(groups,kind)){setLeft(newOperand(kind,ctx));return;}
      const rows=group?children:[c];
      change({op:kind,conditions:kind==="not"&&rows.length!==1?[rows.length?c:blankCondition(ctx.book,event)]:rows});
    }}/>;
  const rightLabel={inventory:"Quantity",collected:"Number of pickups",timer:"Ticks remaining",door:"Unlocked",switch:"On",enabled:"Enabled",tag:"Present"}[left.kind]??"Value";
  return <div className={"rule-condition"+(compact?" rule-condition--compact":"")} data-clause={path}>
    <div className="rule-condition-head">{leftField}{controls}</div>
    {group ? <>
      <div className="rule-conditions">{children.map((child,i)=><div key={i} className={compact?"rule-condition-branch":undefined}>
        <ConditionEditor ctx={ctx} event={event} condition={child} path={path+".conditions."+i} compact={compact}
          controls={<ItemTools index={i} count={children.length} label={"condition "+(i+1)}
            move={to=>change({...c,conditions:moved(children,i,to)})}
            remove={()=>change({...c,conditions:children.filter((_,j)=>j!==i)})}/>}
          change={v=>change({...c,conditions:children.map((old,j)=>i===j?v:old)})}/>
      </div>)}</div>
      {(c.op!=="not"||!children.length)&&<button type="button" className="rule-condition-add"
        onClick={()=>change({...c,conditions:[...children,blankCondition(ctx.book,event)]})}><Icon name="plus" size={12}/>Add condition</button>}
    </> : <>
      <OperandFields ctx={ctx} event={event} operand={left} change={setLeft}/>
      <Choice name="Comparison" value={c.op} options={optionsOf(comparisons).filter(o=>numeric||["eq","ne"].includes(o.value))}
        choose={op=>change({...c,op})}/>
      {right.kind==="literal" ? <Typed name={rightLabel} type={typeof right.value} value={right.value}
        options={left.kind==="objective"?["active","complete","failed","inactive"]:undefined}
        change={value=>change({...c,right:{...right,value}})}/> :
        <OperandFields ctx={ctx} event={event} operand={right} change={v=>change({...c,right:v})}/>}
      <details><summary>Advanced comparison</summary>
        <Choice name="Compare with" value={right.kind} options={optionsOf(conditionSubjects)}
          choose={kind=>change({...c,right:newOperand(kind,ctx,fixedValue(left,ctx,event))})}/>
        {([[left,"left"],[right,"right"]] as const).map(([operand,key])=>operand.kind==="literal" &&
          <Choice key={key} name={key==="left"?"Fixed value type":"Comparison value type"} value={typeof operand.value}
            options={fixedTypes} choose={t=>{const value=t==="boolean"?true:t==="number"?0:"";
              if(key==="left")setLeft({...operand,value});else change({...c,right:{...operand,value}});}}/>)}
      </details>
    </>}
  </div>;
}
export function FadeFields({action, change, ctx, targetLabel = "Sprite"}: {
  action: RuleAction;
  change: (value: RuleAction) => void;
  ctx: Context;
  targetLabel?: string;
}) {
  return <>
    <ObjectPicker ctx={ctx} name={targetLabel} kind="sprite-only" values={action.target ? [action.target] : []}
      change={values => change({...action, target: values[0]})}/>
    <div className="rule-pair rule-fade-values">
      <Num label="Opacity (%)" value={opacityPercent(action.value)} min={0} max={100} step={1}
        change={percent => change({...action, value: percent / 100})}/>
      <Num label="Duration (seconds)" value={Number(action.data?.seconds ?? 0.2)} min={0} step={0.05}
        change={seconds => change({...action, data: {...action.data, seconds}})}/>
    </div>
    <label className="check"><input type="checkbox" checked={action.data?.abovePlayer === true}
      onChange={e => change({...action, data: {...action.data, abovePlayer: e.target.checked}})}/>
      Draw above player while faded
    </label>
  </>;
}
export function SequenceField({ctx, value, choose, edit=true}:{ctx:Context; value:string; choose:(id:string)=>void; edit?:boolean}) {
  return <div className="story-action-row"><Choice name="Sequence" value={value} blank="Choose a sequence"
    options={(ctx.sequences??[]).map(id=>({value:id,label:displayId(id)}))} choose={choose}/>
    {ctx.createSequence && <button type="button" onClick={()=>choose(ctx.createSequence!())}>New sequence</button>}
    {edit && ctx.openSequence && value && <button type="button" onClick={()=>ctx.openSequence!(value)}>Edit sequence</button>}
  </div>;
}

const targetNames:Record<string,string>={variable:"Variable",item:"Inventory item",door:"Door",object:"Object",switch:"Switch",
  objective:"Objective",timer:"Timer",ability:"Player ability",effect:"Player effect",sprite:"Sprite",room:"Room",
  sound:"Sound file",light:"Light (room/light)",event:"Custom event",hook:"Code hook",sequence:"Sequence"};
const valueNames:Record<string,string>={"variable.set":"New value","variable.add":"Amount to add","objective.advance":"Progress to add",
  "timer.start":"Duration (ticks)","clip.play":"Animation clip","light.set":"Intensity (0–1)","weather.rain":"Rain density (0–1)",
  "wind.gust":"Strength (−4 to 4)","prop.shake":"Angle (degrees)","player.heal":"Health to restore",
  "player.restore_stamina":"Stamina to restore","player.restore_shield":"Shield to restore"};
function actionSpec(type:string,ctx:Context) {
  const native=ctx.actions?.find(e=>e.id===type);
  const prefix=type.split(".")[0];
  const kind=native?.target??({inventory:"item",flag:"variable",clip:"sprite",custom:"hook",message:""}[prefix]??prefix);
  const valueType=native?.value??({"variable.set":"scalar","variable.add":"number","timer.start":"int","objective.advance":"int",
    "message.show":"string","clip.play":"string"}[type]??(prefix==="inventory"?"int":""));
  const variables=ctx.book.variables.filter(v=>(prefix!=="flag"||v.type==="bool")&&(type!=="variable.add"||["int","number"].includes(v.type)));
  let choices:Option[]=[];
  if(kind==="variable")choices=variables.map(v=>({value:v.id,label:v.name||displayId(v.id)}));
  else if(kind==="room")choices=Object.values(ctx.docs).map(d=>({value:d.id,label:d.name}));
  else if(kind==="ability")choices=movementAbilities;
  else if(kind==="effect")choices=[...new Set(Object.values(ctx.docs).flatMap(d=>[
    ...(d.mechanics?.player?.effects??[]),...(d.mechanics?.player?.powerUps??[])].map(e=>e.id)))].map(value=>({value,label:displayId(value)}));
  else if(kind==="event"||kind==="hook")choices=ctx.book.hooks.filter(h=>h.kind===(kind==="event"?"event":"action"))
    .map(h=>({value:h.id,label:h.name||displayId(h.id)}));
  return {prefix,kind,valueType,variables,choices};
}
function clipsFor(ctx:Context,target="") {
  const [room,id]=target.split("/");
  const node=ctx.docs[room]?.world2d.entities.find(n=>n.name===id);
  return Object.keys(node?.clips??ctx.rigs?.[node?.rig??""]?.clips??{});
}
function newAction(type:string,ctx:Context):RuleAction {
  if(type==="sprite.fade")return newFadeAction();
  if(type==="sequence.play")return {type,target:ctx.sequences?.[0]};
  const {kind,valueType,variables,choices}=actionSpec(type,ctx);
  const objectKind=["object","door","switch","sprite"].includes(kind);
  const options=objectKind?listObjects(ctx.docs,kind==="object"?undefined:kind,ctx.actor):choices;
  const target=options.length===1?options[0].value:undefined;
  const defaults:Record<string,Primitive>={"message.show":"Message","timer.start":64,"run.win":"You win!","run.lose":"Game over",
    "weather.rain":0.5,"prop.shake":5,"variable.set":variables.find(v=>v.id===target)?.default??"",
    "clip.play":clipsFor(ctx,target)[0]??""};
  return {type,...(target&&{target}),...(valueType&&{value:defaults[type]??(["number","int"].includes(valueType)?1:"")})};
}
export function actionFieldLabel(type:string,key:string,ctx:Context,kind=actionSpec(type,ctx).kind) {
  if(key==="type")return "Do";
  const prefix=type.split(".")[0];
  if(key==="target")return prefix==="flag"?"Story flag":targetNames[kind]??displayId(kind);
  if(type==="sprite.fade")return "Opacity (%)";
  return valueNames[type]??({inventory:"Quantity",run:"Result message",hud:"Label",message:"Message"}[prefix]??"Value");
}
export function ActionEditor({a,change,ctx}:{a:RuleAction;change:(a:RuleAction)=>void;ctx:Context}) {
  const {type,target=""}=a;
  const {prefix,kind,valueType,variables,choices}=actionSpec(type,ctx);
  const options=(ctx.actions?.length?ctx.actions.map(e=>e.id):actionTypes)
    .map(id=>({value:id,label:actionLabels[id]??ctx.actions?.find(e=>e.id===id)?.label??displayId(id)}));
  const actionType=<Choice name="Do" value={type} options={options} choose={id=>change(newAction(id,ctx))}/>;
  if(type==="sequence.play")return <>{actionType}<SequenceField ctx={ctx} value={target} choose={target=>change({...a,target})}/></>;
  if(type==="sprite.fade")return <>{actionType}<FadeFields action={a} change={change} ctx={ctx}/></>;
  const targetName=actionFieldLabel(type,"target",ctx,kind),valueName=actionFieldLabel(type,"value",ctx,kind);
  const clips=type==="clip.play"?clipsFor(ctx,target):undefined;
  function setTarget(target:string) {
    const next={...a,target};
    if(type==="variable.set"){
      const v=variables.find(v=>v.id===target);
      if(v&&(typeof v.default!==typeof a.value||v.type==="int"&&!Number.isInteger(a.value)))next.value=v.default;
    }
    if(type==="clip.play"){
      const names=clipsFor(ctx,target);
      if(!names.includes(String(a.value)))next.value=names[0]??"";
    }
    if((kind==="event"||kind==="hook")&&target!==a.target)delete next.data;
    change(next);
  }
  const freeKeys=kind==="sound"?ctx.assets.filter(p=>p.toLowerCase().endsWith(".wav")):[
    ...new Set([...Object.keys(ctx.book.initial[{item:"inventory",timer:"timers",objective:"objectives"}[kind]??kind]??{}),
      ...ctx.book.rules.flatMap(r=>[...r.then,...(r.else??[])].filter(action=>action.type.startsWith(prefix+"."))
        .flatMap(action=>action.target?[action.target]:[]))])];
  return <>{actionType}
    {["door","object","switch","sprite"].includes(kind)?
      <ObjectPicker ctx={ctx} kind={kind==="object"?undefined:kind} name={targetName} blank="Choose an object…"
        values={target?[target]:[]} change={v=>setTarget(v[0]??"")}/>:
      ["variable","event","room","ability","effect","hook"].includes(kind)?
        <Choice name={targetName} value={target} blank="Choose…" options={choices} choose={setTarget}/>:
      kind?<Typed name={targetName} type="string" value={target} options={freeKeys} change={v=>setTarget(String(v))}/>:null}
    {valueType&&<Typed name={valueName} type={type==="variable.set"||type==="variable.add"?
      variables.find(v=>v.id===target)?.type??valueType:valueType} value={a.value} options={clips} change={value=>change({...a,value})}/>}
    {type==="timer.start"&&<label className="check"><input type="checkbox" checked={!!a.repeat}
      onChange={e=>change({...a,repeat:e.target.checked})}/>Repeat timer</label>}
    {(kind==="event"||kind==="hook")&&<PayloadFields ctx={ctx}
      fields={(ctx.book.hooks.find(h=>h.id===target)?.payload??{}) as Record<string,string>}
      values={(a.data??{}) as Record<string,Primitive>} name="Add action payload field" change={data=>change({...a,data})}/>}
  </>;
}
export function ItemTools({
  index,
  count,
  move,
  remove,
  label,
}: {
  index: number;
  count: number;
  move: (i: number) => void;
  remove?: () => void;
  label: string;
}) {
  return (
    <div className="rule-item-tools">
      <button
        title={"Move " + label + " up"}
        aria-label={"Move " + label + " up"}
        disabled={index === 0}
        onClick={() => move(index - 1)}
      >
        <Icon name="up" size={12} />
      </button>
      <button
        title={"Move " + label + " down"}
        aria-label={"Move " + label + " down"}
        disabled={index === count - 1}
        onClick={() => move(index + 1)}
      >
        <Icon name="down" size={12} />
      </button>
      {remove && <button title={"Delete " + label} aria-label={"Delete " + label} onClick={remove}>
        <Icon name="trash" size={12} />
      </button>}
    </div>
  );
}
export function moved<T>(rows: T[], from: number, to: number) {
  const out = [...rows];
  out.splice(to, 0, out.splice(from, 1)[0]);
  return out;
}
