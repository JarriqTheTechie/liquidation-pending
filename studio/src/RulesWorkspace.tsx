import {
  type Dispatch,
  type SetStateAction,
  forwardRef,
  useCallback,
  useEffect,
  useId,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import {createPortal} from "react-dom";
import { clone, errorText, invoke, uid, type Project } from "./data";
import { PurposeTabs } from "./WorkflowShell";
import {TaskDisclosure, revealControl} from "./TaskDisclosure";
import { Icon } from "./Icon";
import { MiniMap } from "./StudioMap";
import {
  ActionEditor,
  actionFieldLabel,
  Choice,
  ConditionEditor,
  Field,
  ItemTools,
  TriggerEditor,
  moved,
  type Context,
} from "./RuleFields";
import { EventCatalog, RuleState, RuleTemplates } from "./RuleLibrary";
import type { MechanicBindingsAccess } from "./MechanicBindings";
import type {MechanicArtAccess} from "./MechanicGraphic";
import type {GraphicChoices} from "./mechanicGraphics";
import { Scenarios } from "./RuleScenarios";
import { RuleDebugger } from "./RuleDebugger";
import {isPlayerAreaEvent, SceneEvents, type SceneEventView} from "./SceneEvents";
import type {NativeMechanic} from "./mechanics";
import type {StoryUse} from "./StoryRemoval";
import {
  blankCondition,
  describeAction,
  describeCondition,
  displayId,
  hasConditionalBranch,
  listObjects,
  namesUsed,
  newRule,
  objectReferences,

  ruleSummary,
  type Problem,
  type Condition,
  type RuleAction,
  type RuleDocument,
  type RuleDraft,
  type RuleRow,
  type RuleSection,
  type RulesWorkspaceData,
  type Trace,
  type Variable,
} from "./ruleData";
import "./rules.css";
import type { RuleLocation } from "./studioNavigation";

export interface RulesHandle {
  save: () => Promise<void>;
  step: (back: boolean) => Promise<void>;
  currentDraft: () => RuleDraft | null;
  createProjectVariable: (name: string, type: "int" | "bool") => Promise<Variable>;
  hasDraftHistory: (back: boolean) => boolean;
  roomSaved: (previous: string, next: string) => void;
}
interface Props {
  project: Project;
  problemRequest?: {problem:Problem;nonce:number};
  location: RuleLocation;
  openSection: (section:RuleSection) => void;
  openIssues: () => void;
  createSequence:()=>string;
  openSequence:(id:string)=>void;
  setPlaying: (value:boolean)=>void;
  setLocation: Dispatch<SetStateAction<RuleLocation>>;
  levelDraft?: { document: Project["document"]; config: Project["config"];tileSetChanges?:ReturnType<typeof import("./data").resourceChanges<import("./data").TileSet>>;rigChanges:ReturnType<typeof import("./data").rigChanges>;
    controllerChanges:ReturnType<typeof import("./animation").controllerChanges>; storyChanges?:import("./storyData").StoryChanges };
  room: string;
  gameplayHost: HTMLElement | null;
  playtestHost: HTMLElement | null;
  gameplayVisible: boolean;
  playtestVisible: boolean;
  playtestSection: "Issues" | "Scenarios" | "Debugger" | null;
  sceneEvents?: SceneEventView;
  mechanics?: NativeMechanic[];
  applyMechanic?: (preset: NativeMechanic, values: Record<string, unknown>,graphics:GraphicChoices) => void;
  mechanicArt?:MechanicArtAccess;
  mechanicInputs?:MechanicBindingsAccess;
  selection?: { object: string; nonce: number };
  updated: (project: Project, undoId: string) => void;
  ask: (s: string) => void;
  dirty: (v: boolean) => void;
  notice: (s: string) => void;
  history: (back: boolean) => Promise<void>;
  canUndo: boolean;
  canRedo: boolean;
  showObject: (room: string, id: string) => Promise<void>;
  retarget: (room: string, id: string) => void;
}
function initialDraft(w: RulesWorkspaceData): RuleDraft {
  return {
    rules: {
      ...w.rules,
      rules: w.rules.rules ?? [],
      groups: w.rules.groups ?? [],
      variables: w.rules.variables ?? [],
      hooks: w.rules.hooks ?? [],
      initial: w.rules.initial ?? {},
      capabilities: w.rules.capabilities ?? [],
      persistence: w.rules.persistence ?? "session",
    },
    scenarios: w.scenarios ?? [],
  };
}
function key(path: string) {
  return "studio:rules:recovery:" + path;
}
function effectRead(rule: RuleRow) {
  return namesUsed(rule.if ?? {});
}
function effectWrite(rule: RuleRow) {
  return [...rule.then, ...(rule.else ?? [])].map((a) => a.target).filter((s): s is string => !!s);
}
function locateRulePath(path: string) {
  return path.replace(/\[(\d+)\]/g, ".$1").replace(/^.*?rules\.\d+\.?/, "");
}

const conditionGroupLabels: Record<string, string> = {
  all: "All of these match",
  any: "Any of these match",
  not: "Does not match",
};

function ConditionOutline({conditions}: {conditions: Condition[]}) {
  return <ul className="rule-flow-items">
    {conditions.map((condition, index) => <li key={index}>
      <span>{(condition.conditions?.length ? conditionGroupLabels[condition.op] : undefined) ?? describeCondition(condition)}</span>
      {!!condition.conditions?.length && <ConditionOutline conditions={condition.conditions}/>}
    </li>)}
  </ul>;
}

type FlowClause = Exclude<RuleLocation["clause"], "Rule inspector">;

function Sheet({
  ctx,
  draft,
  selected,
  choose,
  deleteEvent,
  update,
  selectRoom,
  openObject,
  retarget,
  ai,
  referenced,
  selectRef,
  dependency,
  setDependency,
  startRule,
  templates,
  focusPath, clause, setClause,
}: {
  ctx: Context;
  draft: RuleDraft;
  selected: string;
  choose: (id: string) => void;
  deleteEvent: (id: string) => void;
  update: (d: RuleDraft) => void;
  selectRoom: string;
  openObject: (room: string, id: string) => Promise<void>;
  retarget: (room: string, id: string) => void;
  ai: (s: string) => void;
  referenced: string;
  selectRef: (s: string) => void;
  dependency: boolean;
  setDependency: (b: boolean) => void;
  startRule: (room:string,group:string) => void;
  templates: () => void;
  focusPath: string;
  clause: RuleLocation["clause"];
  setClause: (value:RuleLocation["clause"])=>void;
}) {
  const book = draft.rules,
    rows = book.rules,
    r = rows.find((r) => r.id === selected) ?? rows[0];
  const [search, setSearch] = useState(""),
    [room, setRoom] = useState(""),
    [group, setGroup] = useState(""),
    [groupName, setGroupName] = useState(""),
    [manager, setManager] = useState(false);
  const flowId = useId();
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!focusPath || dependency) return;
    const target = locateRulePath(focusPath);
    const nodes = Array.from(scroller.current?.querySelectorAll<HTMLElement>("[data-clause]") ?? []).sort(
      (a, b) => (b.dataset.clause?.length ?? 0) - (a.dataset.clause?.length ?? 0),
    );
    const node = nodes.find((n) => target === n.dataset.clause || target.startsWith(n.dataset.clause + "."));
    const names:Record<string,string>={name:"Rule name",room:"Rule scope",group:"Rule group",policy:"Firing policy",
      "when.event":"Trigger event","when.ticks":"Interval in ticks","when.source":"Event sources","when.sources":"Event sources",
      "when.tag":"Source tag","when.filters":"Add event filter"};
    const actionField=target.match(/^(then|else)\.(\d+)\.(type|target|value)$/);
    const action=actionField&&r?.[actionField[1] as "then"|"else"]?.[Number(actionField[2])];
    const name=names[target]??(action&&actionField?actionFieldLabel(action.type,actionField[3],ctx):target.split(/\.filters\.|\.data\./)[1]);
    const scope=node??scroller.current;
    const field=name&&Array.from(scope?.querySelectorAll<HTMLElement>("[aria-label]")??[]).find(el=>el.getAttribute("aria-label")===name);
    revealControl(field||node?.querySelector<HTMLElement>("select,input,textarea,button:not(:disabled)"));
  }, [focusPath, dependency, selected,clause]);
  function editBook(b: RuleDocument) {
    update({ ...draft, rules: b });
  }
  function edit(v: RuleRow) {
    editBook({ ...book, rules: rows.map((old) => (old.id === r.id ? v : old)) });
  }
  function duplicate() {
    if(!r)return;
    const id=uid("rule",rows.map(x=>x.id));
    const rule={...clone(r),id,name:r.name+" copy"};
    editBook({ ...book, rules: [...rows, rule] });
    choose(id);
    setDependency(false);
    setSearch("");
    setClause("Rule inspector");
  }
  const matching = rows.filter(
    (r) =>
      (!group || r.group === group) &&
      (!room || r.room === room) &&
      [r.name, r.comment ?? "", ruleSummary(r, ctx.catalog), r.id]
        .join(" ")
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  const rooms = Object.values(ctx.docs).map((d) => ({ value: d.id, label: d.name }));
  const [mapRoom, setMapRoom] = useState(selectRoom);
  const refs = r ? objectReferences(r, ctx.docs) : [];
  const eventLabel=r && (ctx.catalog.find(e=>e.id===r.when.event)?.label??displayId(r.when.event));
  const sources=r?.when.sources??(r?.when.source?[r.when.source]:[]);
  const eventSummary=[eventLabel,sources.length===1?sources[0]:sources.length>1?sources.length+" sources":"",r?.when.tag].filter(Boolean).join(" · ");
  const mapId = ctx.docs[mapRoom] ? mapRoom : selectRoom;
  useEffect(() => {
    if (referenced?.includes("/")) setMapRoom(referenced.split("/")[0]);
  }, [referenced]);
  function jump(id: string) {
    choose(id);
    setDependency(false);
  }
  function flowRow(section:FlowClause, branch:"when"|"if"|"then"|"else", label:string, summary:string) {
    const expanded = clause === section;
    return <button type="button" className="rule-flow-line" data-event-row={branch} aria-label={"Edit "+section.toLowerCase()}
      aria-description={summary || undefined} aria-expanded={expanded} aria-controls={flowId + "-" + branch}
      onClick={()=>setClause(expanded?"Rule inspector":section)}>
      <b>{label}</b><span>{summary}</span><Icon name="chev" size={12}/>
    </button>;
  }
  function actionList(branch:"then"|"else") {
    const actions=r[branch]??[];
    return <div className="rule-actions-list" data-clause={branch}>
      {actions.map((action,i)=><div className="rule-flow-action" key={i} data-clause={branch+"."+i}>
        <ActionEditor ctx={ctx} a={action} change={next=>edit({...r,[branch]:actions.map((old,j)=>j===i?next:old)})}/>
        <ItemTools label={branch+" action"} index={i} count={actions.length}
          move={j=>edit({...r,[branch]:moved(actions,i,j)})}
          remove={()=>edit({...r,[branch]:actions.filter((_,j)=>j!==i)})}/>
      </div>)}
      <button className="rule-flow-add" aria-label={"Add "+branch+" action"}
        onClick={()=>edit({...r,[branch]:[...actions,{type:"message.show",value:"Message"}]})}>
        <Icon name="plus" size={12}/>Add action
      </button>
    </div>;
  }
  function actionBranch(branch:"then"|"else", section:"Actions"|"Alternate actions", label:string) {
    const actions = r[branch] ?? [];
    return <div className="rule-flow-stage">
      {flowRow(section,branch,label,actions.length ? "" : branch==="then" ? "No actions" : "No fallback")}
      <div className="rule-flow-content" id={flowId + "-" + branch}>
        {clause === section ? actionList(branch) : actions.length > 0 && <ol className="rule-flow-items">
          {actions.map((action,index)=><li key={index}><span>{describeAction(action)}</span></li>)}
        </ol>}
      </div>
    </div>;
  }
  const condition = r?.if;
  const conditions = condition?.conditions ?? (condition ? [condition] : []);
  const conditional = hasConditionalBranch(condition);
  const conditionSummary = !condition || !conditions.length ? describeCondition(condition) : conditionGroupLabels[condition.op] ?? "Compare values";
  return (
    <div className="rule-sheet">
      <aside className="rule-sheet-list">
        <div className="rule-toolbar">
          <h2>Rules</h2>
          <button className="primary" onClick={()=>startRule(room,group)}>
            <Icon name="plus" size={13} />
            New rule
          </button>
        </div>
        <div className="rule-sheet-search">
          <Icon name="search" size={14}/>
          <input
            type="search"
            aria-label="Find rules"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Find rules"
          />
        </div>
        <TaskDisclosure scope="classic.gameplay.rules" name="Filters and groups" summary={[room,group].filter(Boolean).join(" · ")}>
        <div className="rule-pair">
          <Choice name="Room filter" value={room} options={rooms} blank="All rooms" choose={setRoom} />
          <Choice
            name="Group filter"
            value={group}
            options={book.groups.map((g) => ({ value: g.id, label: g.name }))}
            blank="All groups"
            choose={setGroup}
          />
        </div>
        <button className="rule-link" onClick={() => setManager(!manager)}>
          {manager ? "Close groups" : "Manage groups"}
        </button>
        {manager && (
          <div className="rule-box">
            {book.groups.map((g) => (
              <div className="rule-picker" key={g.id}>
                <Field name="Group name">
                  <input
                    value={g.name}
                    onChange={(e) =>
                      editBook({
                        ...book,
                        groups: book.groups.map((x) => (x.id === g.id ? { ...x, name: e.target.value } : x)),
                      })
                    }
                  />
                </Field>
                <button
                  aria-label={"Remove group " + g.name}
                  onClick={() => {
                    editBook({
                      ...book,
                      groups: book.groups.filter((x) => x.id !== g.id),
                      rules: rows.map((r) => (r.group === g.id ? { ...r, group: undefined } : r)),
                    });
                    if (group === g.id) setGroup("");
                  }}
                >
                  <Icon name="trash" size={12} />
                </button>
              </div>
            ))}
            <Field name="New group name">
              <input value={groupName} onChange={(e) => setGroupName(e.target.value)} />
            </Field>
            <button
              disabled={!groupName.trim()}
              onClick={() => {
                const id = uid(
                  "group",
                  book.groups.map((g) => g.id),
                );
                editBook({ ...book, groups: [...book.groups, { id, name: groupName.trim() }] });
                setGroupName("");
              }}
            >
              Add group
            </button>
          </div>
        )}
        </TaskDisclosure>
        <div className="rule-row-list">
          {matching.map((rule) => {
            const event = ctx.catalog.find(entry=>entry.id===rule.when.event)?.label ?? displayId(rule.when.event);
            const groupName = rule.group && (book.groups.find(g=>g.id===rule.group)?.name ?? rule.group);
            return <button
              className={(r?.id === rule.id ? "on " : "") + (rule.enabled === false ? "off" : "")}
              key={rule.id}
              aria-pressed={r?.id === rule.id}
              onClick={() => choose(rule.id)}
            >
              <span>
                <b>{rule.name || rule.id}</b>
                <small>{[event,groupName,rule.enabled===false?"Disabled":""].filter(Boolean).join(" · ")}</small>
              </span>
            </button>
          })}
        </div>
        {!matching.length && (
          <p className="empty">
            {rows.length
              ? "No rules match these filters."
              : "Add a rule or bind a reusable template to this project."}
          </p>
        )}
        {!rows.length&&<button className="rule-link" onClick={templates}>Start from a template</button>}
      </aside>
      <section className="rule-sheet-body" ref={scroller}>
        {dependency ? (
          <div className="rule-detail">
            <h2>Map and references</h2>
            <button onClick={()=>setDependency(false)}>Return to rule</button>
            <Choice name="Reference map room" value={mapId} options={rooms} choose={setMapRoom} />
            <div className="rule-mini">
              <MiniMap
                profile={ctx.profile} rigs={ctx.rigs} doc={ctx.docs[mapId]}
                urls={ctx.urls}
                highlights={[...refs, referenced]
                  .filter((s) => s.startsWith(mapId + "/"))
                  .map((s) => s.slice(mapId.length + 1))}
                pick={(id) => selectRef(mapId + "/" + id)}
              />
            </div>
            <Choice
              name="Referenced object"
              value={referenced}
              options={listObjects(ctx.docs, undefined, ctx.actor)}
              blank="Select an object…"
              choose={selectRef}
            />
            {referenced && (
              <>
                <div className="rule-toolbar">
                  <button
                    onClick={() => {
                      const [room, id] = referenced.split("/");
                      void openObject(room, id);
                    }}
                  >
                    Open in level
                  </button>
                  <button
                    onClick={() => {
                      const [room, id] = referenced.split("/");
                      retarget(room, id);
                    }}
                  >
                    Manage reference
                  </button>
                </div>
                <h3>Rules using {referenced}</h3>
                {rows.filter((v) => objectReferences(v, ctx.docs).includes(referenced)).length ? (
                  rows
                    .filter((v) => objectReferences(v, ctx.docs).includes(referenced))
                    .map((v) => (
                      <button key={v.id} onClick={() => jump(v.id)}>
                        {v.name}
                        <Icon name="arrow" size={12} />
                      </button>
                    ))
                ) : (
                  <p className="quiet">No rules reference this object.</p>
                )}
              </>
            )}
            {r && (
              <>
                <h3>{r.name}</h3>
                {refs.map((k) => (
                  <button key={k} onClick={() => selectRef(k)}>
                    {k}
                  </button>
                ))}
                <h4>Shared state dependencies</h4>
                {rows
                  .filter((x) => x.id !== r.id)
                  .flatMap((other) => {
                    const related = effectWrite(r)
                      .filter((k) => effectRead(other).includes(k))
                      .map((k) => r.name + " → " + k + " → " + other.name)
                      .concat(
                        effectWrite(other)
                          .filter((k) => effectRead(r).includes(k))
                          .map((k) => other.name + " → " + k + " → " + r.name),
                      );
                    return related.map((text, i) => (
                      <button key={other.id + i} onClick={() => jump(other.id)}>
                        {text}
                      </button>
                    ));
                  })}
              </>
            )}
          </div>
        ) : r ? (
          <div className="rule-detail rule-sheet-inspector">
            <div className="rule-sheet-heading">
              <Field name="Rule name"><input aria-label="Rule name" value={r.name} onChange={e=>edit({...r,name:e.target.value})}/></Field>
              <label className="check"><input type="checkbox" checked={r.enabled!==false}
                onChange={e=>edit({...r,enabled:e.target.checked})}/>Enabled</label>
              <button type="button" onClick={() => deleteEvent(r.id)}><Icon name="trash" size={13}/>Delete rule</button>
            </div>
            <div className="gp-graph-wrap" role="region" aria-label="Rule logic flow">
              <div className="gp-graph-bar">
                <div className="gp-graph-title">
                  <strong>Logic flow</strong>
                  <span>Click any stage to edit below</span>
                </div>
              </div>
              <div className="gp-rule-flow-canvas">
                <button
                  type="button"
                  className={"gp-rule-node" + (clause === "Trigger" ? " active" : "")}
                  data-stage="when"
                  aria-pressed={clause === "Trigger"}
                  onClick={() => setClause("Trigger")}
                >
                  <span className="gp-rule-node-tag">When</span>
                  <span className="gp-rule-node-main">{eventSummary || "Choose trigger"}</span>
                  <span className="gp-rule-node-sub">{r.room ? rooms.find(rm => rm.value === r.room)?.label ?? r.room : "Any room"}</span>
                </button>
                <div className="gp-rule-arrow" aria-hidden="true">→</div>
                <button
                  type="button"
                  className={"gp-rule-node" + (clause === "Conditions" ? " active" : "")}
                  data-stage="if"
                  aria-pressed={clause === "Conditions"}
                  onClick={() => setClause("Conditions")}
                >
                  <span className="gp-rule-node-tag">If</span>
                  <span className="gp-rule-node-main">{r.if ? conditionSummary : "Always run"}</span>
                  <span className="gp-rule-node-sub">
                    {conditions.length ? `${conditions.length} ${conditions.length === 1 ? "check" : "checks"}` : "No gate"}
                  </span>
                </button>
                <div className="gp-rule-arrow" aria-hidden="true">
                  <span>→</span>
                  {conditional && <small>True</small>}
                </div>
                <button
                  type="button"
                  className={"gp-rule-node" + (clause === "Actions" ? " active" : "")}
                  data-stage="then"
                  aria-pressed={clause === "Actions"}
                  onClick={() => setClause("Actions")}
                >
                  <span className="gp-rule-node-tag">Then</span>
                  <span className="gp-rule-node-main">
                    {r.then.length ? describeAction(r.then[0]) : "Add action"}
                  </span>
                  <span className="gp-rule-node-sub">
                    {r.then.length} {r.then.length === 1 ? "action" : "actions"}
                  </span>
                </button>
                {(conditional || (r.else?.length ?? 0) > 0) && (
                  <>
                    <div className="gp-rule-arrow" aria-hidden="true">
                      <span>→</span>
                      <small>Else</small>
                    </div>
                    <button
                      type="button"
                      className={"gp-rule-node" + (clause === "Alternate actions" ? " active" : "")}
                      data-stage="else"
                      aria-pressed={clause === "Alternate actions"}
                      onClick={() => setClause("Alternate actions")}
                    >
                      <span className="gp-rule-node-tag">Else</span>
                      <span className="gp-rule-node-main">
                        {r.else?.length ? describeAction(r.else[0]) : "No fallback"}
                      </span>
                      <span className="gp-rule-node-sub">
                        {r.else?.length ?? 0} {(r.else?.length ?? 0) === 1 ? "action" : "actions"}
                      </span>
                    </button>
                  </>
                )}
              </div>
            </div>
            <section className="rule-flow" aria-label="Rule flow">
              {flowRow("Trigger","when","When",eventSummary)}
              <div className="rule-flow-branch">
                <div className="rule-flow-content" id={flowId + "-when"}>
                  {clause==="Trigger"&&<div className="rule-flow-fields" data-clause="when">
                    <TriggerEditor ctx={ctx} trigger={r.when} change={when=>edit({...r,when})}/>
                  </div>}
                </div>
                <div className="rule-flow-stage">
                  {flowRow("Conditions","if","If",conditionSummary)}
                  <div className="rule-flow-content" id={flowId + "-if"}>
                    {clause==="Conditions" ? <div className="rule-flow-fields" data-clause="if">
                      {r.if ? <><ConditionEditor compact ctx={ctx} event={r.when.event} condition={r.if} change={c=>edit({...r,if:c})}/>
                        <button className="rule-flow-add" onClick={()=>edit({...r,if:undefined})}>Clear conditions</button></> :
                        <button className="rule-flow-add" onClick={()=>edit({...r,if:blankCondition(ctx.book,r.when.event)})}>Add condition</button>}
                    </div> : conditions.length > 0 && <ConditionOutline conditions={conditions}/>}
                  </div>
                  {conditional && <div className="rule-flow-branch">{actionBranch("then","Actions","Then")}</div>}
                </div>
                {!conditional && actionBranch("then","Actions","Then")}
                {actionBranch("else","Alternate actions","Else")}
              </div>
            </section>
            <TaskDisclosure scope="classic.gameplay.rules" name="Rule settings">
              <Choice name="Firing policy" value={r.policy??"every"} options={[
                {value:"every",label:"Every match"}, {value:"visit",label:"Once per room visit"}, {value:"run",label:"Once per game run"},
              ]} choose={policy=>edit({...r,policy:policy as RuleRow["policy"]})}/>
              <Choice name="Rule scope" value={r.room??""} options={rooms} blank="Any room" choose={room=>edit({...r,room:room||undefined})}/>
              <Choice name="Rule group" value={r.group??""} options={book.groups.map(g=>({value:g.id,label:g.name}))}
                blank="Ungrouped" choose={group=>edit({...r,group:group||undefined})}/>
              <Field name="Rule comment"><textarea value={r.comment??""} onChange={e=>edit({...r,comment:e.target.value})}/></Field>
              <div className="rule-toolbar">
                <button onClick={()=>setDependency(true)}>Map and references</button>
                <button onClick={()=>ai("Revise rule "+r.id)}><Icon name="sparks" size={13}/>Revise rule</button>
                <button onClick={duplicate}>Duplicate</button>
                <ItemTools label="rule" index={rows.indexOf(r)} count={rows.length}
                  move={i=>editBook({...book,rules:moved(rows,rows.indexOf(r),i)})}/>
                <code>{r.id}</code>
              </div>
            </TaskDisclosure>
          </div>
        ) : (
          <div className="rule-detail">
            <h2>Rule inspector</h2>
            <p className="empty">Select or create a rule to edit its trigger, conditions and actions.</p>
          </div>
        )}
      </section>
    </div>
  );
}

export const RulesWorkspace = forwardRef<RulesHandle, Props>(function RulesWorkspace(p, ref) {
  const visible = p.gameplayVisible || p.playtestVisible;
  const needsRules = visible || !!p.sceneEvents;
  const [workspace, setWorkspace] = useState<RulesWorkspaceData | null>(null),
    [draft, setDraft] = useState<RuleDraft | null>(null),
    [recovery, setRecovery] = useState<RuleDraft | null>(null),
    [problems, setProblems] = useState<Problem[]>([]),
    [issue, setIssue] = useState(""),
    [focusPath, setFocusPath] = useState(""),
    [inspecting, setInspecting] = useState(false);
  const { section, selected, scenario, refObject, dependency } = p.location;
  const issuesOpen=p.playtestVisible && p.playtestSection==="Issues";
  const newRuleScope=useRef<Pick<RuleRow,"room"|"group">>({});
  useEffect(()=>{
    if(section!=="Event catalog")newRuleScope.current={};
  },[section]);
  function navigate<K extends keyof RuleLocation>(key: K, value: RuleLocation[K]) {
    p.setLocation((old) => (old[key] === value ? old : { ...old, [key]: value }));
  }
  const setSection = p.openSection,
    choose = (v: string) => navigate("selected", v),
    selectScenario = (v: string) => navigate("scenario", v),
    setRefObject = (v: string) => navigate("refObject", v),
    setDependency = (v: boolean) => navigate("dependency", v);
  const history = useRef<{ past: RuleDraft[]; future: RuleDraft[] }>({ past: [], future: [] }),
    live = useRef<RuleDraft | null>(null),
    revision = useRef(""),
    base = useRef(""),
    request = useRef(0),
    loadNumber = useRef(0),
    saving = useRef<Promise<void> | null>(null);
  const applying = useRef<Promise<void> | null>(null);
  const mountedProject = useRef<string | null>(p.project.path);
  const currentRevision = useRef(p.project.ruleRevision);
  const pendingRecovery = useRef<RuleDraft | null>(null);
  useLayoutEffect(() => {
    mountedProject.current = p.project.path;
    currentRevision.current = p.project.ruleRevision;
    return () => { mountedProject.current = null; };
  }, [p.project.path, p.project.ruleRevision]);
  function markRecovery(value: RuleDraft | null) {
    pendingRecovery.current = value;
    setRecovery(value);
  }
  const dirty = !!draft && JSON.stringify(draft) !== base.current;
  function adopt(v: RuleDraft) {
    live.current = v;
    setDraft(v);
  }
  function reset(w: RulesWorkspaceData, restore: boolean) {
    const d = initialDraft(w);
    setWorkspace(w);
    setProblems(w.problems ?? []);
    revision.current = w.revision;
    history.current = { past: [], future: [] };
    base.current = JSON.stringify(d);
    adopt(d);
    setIssue("");
    if (restore)
      try {
        const raw = localStorage.getItem(key(p.project.path));
        if (raw) {
          const r = JSON.parse(raw);
          if (r.draft?.rules && JSON.stringify(r.draft) !== base.current) {
            markRecovery(r.draft);
            if (r.revision !== w.revision)
              setIssue(
                "The saved project changed after this recovery draft was created. Review it before saving.",
              );
          }
        }
      } catch {
        /* Corrupt recovery leaves the saved project available. */
      }
  }
  useEffect(() => {
    if (!needsRules) return;
    const n = ++loadNumber.current;
    let active = true;
    invoke<RulesWorkspaceData>("rulesWorkspace")
      .then((w) => {
        if (!active || n !== loadNumber.current) return;
        if (live.current && JSON.stringify(live.current) !== base.current) {
          if (w.revision !== revision.current)
            setIssue("Project rules changed on disk. Save a copy of your draft or reload the saved rules.");
          return;
        }
        reset(w, true);
      })
      .catch((e) => active && setIssue(errorText(e)));
    return () => {
      active = false;
    };
  }, [p.project.path, p.project.ruleRevision, needsRules]);
  useEffect(() => {
    p.dirty(dirty);
    return () => p.dirty(false);
  }, [dirty]);
  useEffect(() => {
    if (!p.selection?.object) return;
    setRefObject(p.selection.object);
    setSection("Event sheet");
    setDependency(true);
  }, [p.selection?.nonce]);
  function persistLocal(d: RuleDraft) {
    try {
      if (JSON.stringify(d) === base.current) localStorage.removeItem(key(p.project.path));
      else localStorage.setItem(key(p.project.path), JSON.stringify({ revision:revision.current, draft: d }));
    } catch {
      setIssue("Draft recovery storage is full. Save your changes to disk.");
    }
  }
  function edit(d: RuleDraft) {
    const before = live.current;
    if (!before || JSON.stringify(d) === JSON.stringify(before)) return;
    history.current.past.push(before);
    if (history.current.past.length > 100) history.current.past.shift();
    history.current.future = [];
    adopt(d);
    persistLocal(d);
    request.current++;
  }
  async function inspect(explicit = false) {
    if (!live.current) return;
    const n = ++request.current;
    setInspecting(true);
    try {
      const r = await invoke<RulesWorkspaceData>("inspectRules", {
        ...live.current,rigs:p.project.rigs,story:p.project.story,
        ...(p.levelDraft ? { documents: { ...p.project.documents, [p.room]: p.levelDraft.document } } : {}),
      });
      if (n !== request.current) return;
      setProblems(r.problems ?? []);
      setWorkspace((w) =>
        w ? { ...w, catalog: r.catalog ?? w.catalog, actions: r.actions ?? w.actions } : w,
      );
      if (explicit) p.openIssues();
    } catch (e) {
      if (n === request.current) setIssue(errorText(e));
    } finally {
      if (n === request.current) setInspecting(false);
    }
  }
  useEffect(() => {
    if (!needsRules || (!dirty && !issuesOpen)) return;
    const t = setTimeout(() => void inspect(), 550);
    return () => clearTimeout(t);
  }, [draft, needsRules, dirty, issuesOpen]);
  async function save() {
    if (applying.current) await applying.current;
    if (saving.current) return saving.current;
    const d = live.current;
    if (!d || JSON.stringify(d) === base.current) return;
    if (recovery) throw Error("Restore or discard the recovered Rules draft before saving.");
    const task = (async () => {
      const r = await invoke<{ project: Project; undoId: string; revision: string; problems: Problem[] }>(
        "saveRules",
        {
          ...d,
          revision:revision.current,
          level: p.room,
          ...(p.levelDraft
            ? { documents: { [p.room]: p.levelDraft.document }, config: p.levelDraft.config,rigChanges:p.levelDraft.rigChanges,rigs:p.project.rigs,
                controllerChanges:p.levelDraft.controllerChanges,controllers:p.project.controllers,
                storyChanges:p.levelDraft.storyChanges,tileSetChanges:p.levelDraft.tileSetChanges }
            : {}),
        },
      );
      base.current = JSON.stringify(d);
      revision.current = r.revision;
      const current = live.current;
      if (current === d) {
        localStorage.removeItem(key(p.project.path));
        history.current = { past: [], future: [] };
        p.dirty(false);
      }
      setProblems(r.problems ?? []);
      p.updated(r.project, r.undoId);
      setIssue("");
    })().finally(() => {
      saving.current = null;
    });
    saving.current = task;
    return task;
  }
  async function undo(back: boolean) {
    const from = back ? history.current.past : history.current.future,
      to = back ? history.current.future : history.current.past,
      v = from.pop();
    if (v && live.current) {
      to.push(live.current);
      adopt(v);
      persistLocal(v);
    } else await p.history(back);
  }
  async function createProjectVariable(name: string, type: "int" | "bool"): Promise<Variable> {
    const label = name.trim();
    if (!label) throw Error("Enter a name for the variable.");
    if (applying.current) await applying.current;
    if (saving.current) await saving.current;
    const checkProject = () => {
      if (mountedProject.current !== p.project.path)
        throw Error("The project changed while the variable was being created.");
    };
    checkProject();
    const outOfDate = () => !!currentRevision.current && revision.current !== currentRevision.current;
    if (!live.current || outOfDate()) {
      const workspace = await invoke<RulesWorkspaceData>("rulesWorkspace", {projectPath: p.project.path});
      checkProject();
      if (currentRevision.current && workspace.revision !== currentRevision.current)
        throw Error("Project rules changed while loading the variable. Open Rules to refresh the project.");
      // An event edit or another variable may have initialized the draft during the request.
      if (!live.current || outOfDate()) {
        if (live.current && JSON.stringify(live.current) !== base.current)
          throw Error("The project rules changed on disk. Review your unsaved Rules draft before adding a variable.");
        reset(workspace, true);
      }
    }
    if (pendingRecovery.current)
      throw Error("Open Gameplay → Rules to restore or discard the recovered Rules draft before adding a variable.");
    const draft = live.current;
    if (!draft) throw Error("Could not load the project rules.");
    const folded = label.toLowerCase();
    const matches = draft.rules.variables.filter(v =>
      v.id.toLowerCase() === folded || (v.name ?? "").trim().toLowerCase() === folded);
    if (matches.length === 1 && matches[0].type === type && matches[0].scope === "project") return matches[0];
    if (matches.length) throw Error("A variable already uses that name. Choose it from the variable list or enter another name.");
    const variable: Variable = {
      id: uid("variable", draft.rules.variables.map(v => v.id)), name: label, type, default: type === "bool" ? false : 0, scope: "project",
    };
    edit({...draft, rules: {...draft.rules, variables: [...draft.rules.variables, variable]}});
    return variable;
  }
  useImperativeHandle(ref, () => ({
    save, step: undo, currentDraft: () => live.current, createProjectVariable,
    hasDraftHistory: back => !!history.current[back ? "past" : "future"].length,
    roomSaved(previous,next) {
      if (revision.current !== previous) return;
      revision.current = next;
      loadNumber.current++;
      if (live.current) persistLocal(live.current);
    },
  }));
  const docs = {
      ...p.project.documents,
      [p.project.document.id]: p.project.document,
      ...(p.levelDraft ? { [p.room]: p.levelDraft.document } : {}),
    },
    ctx: Context = {
      docs,rigs:p.project.rigs,profile:p.project.config.artProfile,
      sequences: ["sideview","sideview-action"].includes(p.project.config.starter??"") ? Object.keys(p.project.story?.sequences ?? {}) : undefined,
      createSequence:p.createSequence,openSequence:p.openSequence,
      inputActions:Object.keys(p.levelDraft?.config?.mechanicBindings??p.project.config.mechanicBindings??{}).filter(id=>id.startsWith("project.")),
      actor: p.project.definition?.player ?? (p.project.config.starter === "bellhop" ? "courier" : "player"),
      assets: [...p.project.assets, ...(workspace?.sounds ?? [])],
      urls: p.project.assetURLs,
      catalog: workspace?.catalog ?? [],
      book: draft?.rules as RuleDocument,
      actions: workspace?.actions,
    };
  function createSceneEvent(event: string, name: string, action: RuleAction) {
    const current = live.current;
    if (!current) return "";
    const rows = current.rules.rules;
    const id = uid("rule", rows.map(row => row.id));
    const rule = newRule(id, event);
    const object = p.sceneEvents?.object;
    const when = {
      ...rule.when,
      ...(object ? {source: `${p.room}/${object.id}`} : {}),
      ...(isPlayerAreaEvent(object?.kind, event) && ctx.actor ? {filters: {actor: `${p.room}/${ctx.actor}`}} : {}),
    };
    edit({...current, rules: {...current.rules, rules: [...rows, {...rule, name, room: p.room, when, then: [action]}]}});
    return id;
  }
  function changeSceneEvent(rule: RuleRow) {
    const current = live.current;
    if (!current) return;
    edit({...current, rules: {...current.rules, rules: current.rules.rules.map(row => row.id === rule.id ? rule : row)}});
  }
  function deleteEvent(id: string) {
    const current = live.current;
    if (!current) return;
    const rows = current.rules.rules;
    const index = rows.findIndex(row => row.id === id);
    if (index < 0) return;
    edit({...current, rules: {...current.rules, rules: rows.filter(row => row.id !== id)}});
    if (selected === id || !rows.some(row => row.id === selected))
      choose((rows[index + 1] ?? rows[index - 1])?.id ?? "");
  }
  function jump(t: Trace) {
    if (t.ruleId) choose(t.ruleId);
    setRefObject(t.source ?? "");
    setDependency(!t.ruleId && !!t.source);
    setSection("Event sheet");
  }
  function variableUses(id:string):StoryUse[] {
    const uses:StoryUse[]=[];
    function reads(condition:Condition):boolean {
      return [condition.left,condition.right].some(value=>value?.kind==="variable"&&value.key===id)||
        condition.conditions?.some(reads)===true;
    }
    for(const row of draft?.scenarios??[]) {
      const variables=row.given?.variables;
      if ((variables!=null&&typeof variables==="object"&&Object.hasOwn(variables,id))||row.then?.some(reads))
        uses.push({label:"Scenario "+(row.name||row.id),open:()=>{selectScenario(row.id);setSection("Scenarios");}});
    }
    for (const room of Object.values(docs)) {
      for (const counter of room.world2d.rendering?.hud_labels ?? []) {
        if (counter.binding === "variable" && counter.variable === id)
          uses.push({label: "HUD counter " + counter.name + " in " + (room.name || room.id)});
      }
    }
    const story=p.project.story;
    for(const [roomId, room] of Object.entries(story?.rooms??{}))
      for(const interaction of room.interactions??[])
        if(interaction.flag===id) uses.push({label:"Interaction "+(interaction.label||interaction.id)+" in "+roomId});
    for(const [name, conversation] of Object.entries(story?.conversations??{}))
      for(const node of Object.values(conversation.nodes))
        for(const choice of node.choices??[])
          if(choice.flag===id) uses.push({label:"Conversation "+name+" · "+choice.text});
    for(const [name, encounter] of Object.entries(story?.combat?.encounters??{}))
      if(encounter.winFlag===id||encounter.lossFlag===id) uses.push({label:"Encounter "+(encounter.name||name)});
    for(const preset of p.project.storyPresets??[])
      if(Object.hasOwn(preset.flags,id)) uses.push({label:"Playtest preset "+preset.name});
    return uses;
  }
  const lastProblemRequest=useRef(0);
  useEffect(()=>{
    if(!visible||!draft||!p.problemRequest||p.problemRequest.nonce===lastProblemRequest.current)return;
    lastProblemRequest.current=p.problemRequest.nonce;
    problemLink(p.problemRequest.problem);
  },[visible,draft,p.problemRequest]);
  function problemLink(v: Problem) {
    if (v.scenarioId) selectScenario(v.scenarioId);
    if (v.ruleId) choose(v.ruleId);
    const scenario = v.path?.match(/scenarios?\[(\d+)\]/);
    if (scenario && draft?.scenarios[Number(scenario[1])])
      selectScenario(draft.scenarios[Number(scenario[1])].id);
    const m = v.path?.match(/rules(?:\.|\[)(\d+)/);
    if (m && draft?.rules.rules[Number(m[1])]) choose(draft.rules.rules[Number(m[1])].id);
    setSection(
      v.scenarioId || v.path?.includes("scenario")
        ? "Scenarios"
        : /variables|^initial|^hooks|^capabilities/.test(v.path)
          ? "State"
          : "Event sheet",
    );
    const path=locateRulePath(v.path);
    if(v.path.includes("initial")) navigate("statePurpose","Starting state");
    if(/hooks|capabilities/.test(v.path)) navigate("statePurpose","Hooks");
    if(v.path.includes("variables")) navigate("statePurpose","Variables");
    navigate("clause",path.startsWith("when")?"Trigger":path.startsWith("if")?"Conditions":
      path.startsWith("then")?"Actions":path.startsWith("else")?"Alternate actions":"Rule inspector");
    setFocusPath(v.path);
    setDependency(false);
  }
  const notices = <>
      {issue && (
        <div className="rule-alert" role="alert">
          {issue}
          <button
            onClick={() => {
              if (live.current) {
                markRecovery(clone(live.current));
                localStorage.setItem(key(p.project.path), JSON.stringify({ draft: live.current, revision:revision.current }));
              }
              invoke<RulesWorkspaceData>("rulesWorkspace")
                .then((w) => reset(w, true))
                .catch((e) => setIssue(errorText(e)));
            }}
          >
            Reload saved rules
          </button>
        </div>
      )}
      {workspace?.compatibilityNotice && <p className="rule-alert">{workspace.compatibilityNotice}</p>}
      {recovery && (
        <div className="rule-alert">
          <b>Recover unsaved rule edits?</b>
          <button
            onClick={() => {
              edit(recovery);
              markRecovery(null);
            }}
          >
            Restore rule draft
          </button>
          <button
            onClick={() => {
              localStorage.removeItem(key(p.project.path));
              markRecovery(null);
            }}
          >
            Discard rule draft
          </button>
        </div>
      )}
  </>;
  function renderView(section:RuleSection|"Issues", playtest:boolean) {
    const issuesOpen=section==="Issues";
    return <section
      className="rules-workspace"
      aria-label="Rules workspace"
    >
      <div className="document-bar" data-compact={issuesOpen || section==="Scenarios" || section==="Debugger" || section==="Mechanics" || undefined}>
        {!issuesOpen && section!=="Scenarios" && section!=="Debugger" && section!=="Mechanics" ? <PurposeTabs label="Rules purposes"
          items={["Event sheet","State","Event catalog","Templates"] as const} value={section} onChange={setSection}/>
          : null}
        <span className="grow" />
        <span className={"save-state " + (dirty ? "dirty" : "")}>{dirty ? "Unsaved changes" : "Saved"}</span>
        <button
          className="iconbtn"
          title="Undo rule edit"
          aria-label="Undo rule edit"
          disabled={!history.current.past.length && !p.canUndo}
          onClick={() => void undo(true).catch((e) => setIssue(errorText(e)))}
        >
          <Icon name="undo" />
        </button>
        <button
          className="iconbtn"
          title="Redo rule edit"
          aria-label="Redo rule edit"
          disabled={!history.current.future.length && !p.canRedo}
          onClick={() => void undo(false).catch((e) => setIssue(errorText(e)))}
        >
          <Icon name="redo" />
        </button>
      </div>
      {notices}
      {workspace && draft ? (
        <>
          {issuesOpen ? (
            <div className="rule-detail">
              <div className="rule-toolbar">
                <h2>Problems</h2>
                <button disabled={inspecting} onClick={() => inspect(true)}>
                  Validate draft
                </button>
              </div>
              {problems.length ? (
                problems.map((v, i) => (
                  <div className="rule-problem" key={i}>
                    <button onClick={() => problemLink(v)}>
                      <b>{v.severity}</b> {v.message}
                      <small>{v.path}</small>
                    </button>
                    <button onClick={() => p.ask("Suggest a fix for " + v.path + ": " + v.message)}>
                      Suggest fix
                    </button>
                  </div>
                ))
              ) : (
                <p className="empty">No problems in the current rule definitions.</p>
              )}
            </div>
          ) : section === "Event sheet" ? (
            <Sheet
              ctx={ctx}
              draft={draft}
              selected={selected}
              choose={choose}
              deleteEvent={deleteEvent}
              update={edit}
              selectRoom={p.room}
              openObject={p.showObject}
              ai={p.ask}
              referenced={refObject}
              selectRef={setRefObject}
              dependency={dependency}
              setDependency={setDependency}
              focusPath={focusPath} clause={p.location.clause} setClause={v=>navigate("clause",v)}
              startRule={(room,group)=>{
                newRuleScope.current={...(room?{room}:{}),...(group?{group}:{})};
                setSection("Event catalog");
              }} templates={()=>setSection("Templates")}
              retarget={p.retarget}
            />
          ) : section === "Event catalog" ? (
            <EventCatalog
              catalog={ctx.catalog}
              rules={draft.rules.rules}
              rooms={ctx.docs}
              deleteEvent={deleteEvent}
              editRule={id=>{
                choose(id);
                setDependency(false);
                setFocusPath("");
                navigate("clause","Rule inspector");
                setSection("Event sheet");
              }}
              templates={()=>setSection("Templates")}
              add={(event) => {
                const id = uid(
                  "rule",
                  draft.rules.rules.map((r) => r.id),
                );
                edit({
                  ...draft,
                  rules: {
                    ...draft.rules,
                    rules: [
                      ...draft.rules.rules,
                      {
                        ...newRule(id, event),
                        ...newRuleScope.current,
                        name: ctx.catalog.find((e) => e.id === event)?.label ?? event,
                      },
                    ],
                  },
                });
                choose(id);
                setDependency(false);
                navigate("clause","Rule inspector");
                setSection("Event sheet");
              }}
            />
          ) : section === "State" ? (
            <RuleState purpose={p.location.statePurpose} setPurpose={v=>navigate("statePurpose",v)}
              ctx={ctx}
              select={(id) => {jump({ ruleId: id });setSection("Event sheet");}}
              variableUses={variableUses}
              change={(rules) => edit({ ...draft, rules })}
            />
          ) : section === "Templates" || section === "Mechanics" ? (
            <RuleTemplates
              key={section}
              ctx={ctx}
              draft={draft}
              templates={workspace.templates ?? []}
              notify={p.notice}
              mechanics={section==="Mechanics"?p.mechanics??[]:undefined}
              catalog={ctx.catalog}
              runApply={async apply=>{
                const task = apply();
                applying.current = task;
                try { await task; }
                finally { if (applying.current===task) applying.current = null; }
              }}
              art={p.mechanicArt}
              bindings={p.mechanicInputs}
              applyNative={(preset, values,graphics)=>{
                p.applyMechanic?.(preset,values,graphics);
                const current = live.current;
                if (current && preset.capabilities?.some(capability=>!current.rules.capabilities.includes(capability))) {
                  edit({...current,rules:{...current.rules,
                    capabilities:[...new Set([...current.rules.capabilities,...preset.capabilities])]}});
                }
              }}
              insert={(part) => {
                if (!live.current) throw Error("The Rules workspace is no longer open.");
                const next = clone(live.current);
                for (const key of ["rules", "groups", "variables"] as const) {
                  const before = next.rules[key],
                    values = part[key] ?? [];
                  if (values.some((v) => before.some((x) => x.id === v.id)))
                    throw Error("An ID is already in use. Choose another instance prefix.");
                }
                if ((part.scenarios ?? []).some((s) => next.scenarios.some((old) => old.id === s.id)))
                  throw Error("A scenario already uses this prefix.");
                next.rules.rules.push(...part.rules);
                next.rules.variables.push(...(part.variables ?? []));
                next.rules.groups.push(...(part.groups ?? []));
                next.scenarios.push(...(part.scenarios ?? []));
                for (const [kind, values] of Object.entries(part.initial ?? {}))
                  next.rules.initial[kind] = { ...next.rules.initial[kind], ...values };
                edit(next);
                choose(part.rules[0]?.id ?? "");
                setDependency(false);
                navigate("clause","Rule inspector");
                setSection("Event sheet");
                p.notice(section==="Mechanics"?"Mechanic added to the Event Sheet.":"Template inserted into the rule sheet.");
              }}
            />
          ) : section === "Scenarios" ? (
            <Scenarios
              draft={draft}
              ctx={ctx}
              ai={p.ask}
              open={jump}
              selection={scenario}
              setSelection={selectScenario}
              change={(scenarios) => edit({ ...draft, scenarios })}
            />
          ) : null}
          {playtest && <div style={{ display: section === "Debugger" ? "contents" : "none" }}>
            <RuleDebugger setPlaying={p.setPlaying}
              ctx={ctx}
              draft={draft}
              room={p.room}
              visible={p.playtestVisible && section === "Debugger"}
              notify={p.notice}
              save={save}
              open={jump}
              capture={(s) => {
                edit({ ...draft, scenarios: [...draft.scenarios, s] });
                selectScenario(s.id);
                setSection("Scenarios");
              }}
            />
          </div>}
        </>
      ) : (
        !issue && <p className="rule-detail">Loading rule definitions…</p>
      )}
    </section>;
  }
  return <>
    {p.sceneEvents && createPortal(<>
      {notices}
      {workspace && draft ? <SceneEvents
        key={`${p.room}/${p.sceneEvents.object?.kind ?? "room"}/${p.sceneEvents.object?.id ?? ""}/${!!p.sceneEvents.object?.triggerShape}`}
        ctx={ctx} room={p.room} view={{...p.sceneEvents, showTarget: p.sceneEvents.showTarget ?? p.showObject}}
        locked={!!recovery} create={createSceneEvent} change={changeSceneEvent} remove={deleteEvent}
      /> : !issue && <p role="status">Loading events…</p>}
    </>, p.sceneEvents.target)}
    {p.gameplayHost && createPortal(renderView(section,false),p.gameplayHost)}
    {p.playtestHost && createPortal(renderView(p.playtestSection??"Debugger",true),p.playtestHost)}
  </>;
});
