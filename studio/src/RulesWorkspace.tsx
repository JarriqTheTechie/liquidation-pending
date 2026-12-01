import {
  type Dispatch,
  type SetStateAction,
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import { clone, errorText, invoke, uid, type Project } from "./data";
import { PurposeTabs } from "./WorkflowShell";
import {TaskDisclosure, revealControl} from "./TaskDisclosure";
import { Icon } from "./Icon";
import { MiniMap } from "./StudioMap";
import {
  ActionEditor,
  Choice,
  ConditionEditor,
  Field,
  ItemTools,
  TriggerEditor,
  moved,
  type Context,
} from "./RuleFields";
import { EventCatalog, RuleState, RuleTemplates } from "./RuleLibrary";
import { Scenarios } from "./RuleScenarios";
import { RuleDebugger } from "./RuleDebugger";
import type {StoryUse} from "./StoryRemoval";
import {
  describeAction,
  describeCondition,
  displayId,
  listObjects,
  namesUsed,
  newRule,
  objectReferences,

  ruleSummary,
  type Problem,
  type Condition,
  type RuleDocument,
  type RuleDraft,
  type RuleRow,
  type RuleSection,
  type RulesWorkspaceData,
  type Trace,
} from "./ruleData";
import "./rules.css";
import type { RuleLocation } from "./studioNavigation";

export interface RulesHandle {
  save: () => Promise<void>;
  step: (back: boolean) => Promise<void>;
  currentDraft: () => RuleDraft | null;
}
interface Props {
  project: Project;
  problemRequest?: {problem:Problem;nonce:number};
  location: RuleLocation;
  openSection: (section:RuleSection) => void;
  openIssues: () => void;
  setPlaying: (value:boolean)=>void;
  setLocation: Dispatch<SetStateAction<RuleLocation>>;
  levelDraft?: { document: Project["document"]; config: Project["config"];rigChanges:ReturnType<typeof import("./data").rigChanges>;
    controllerChanges:ReturnType<typeof import("./animation").controllerChanges> };
  room: string;
  visible: boolean;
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
function Sheet({
  ctx,
  draft,
  selected,
  choose,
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
    const actionField=target.match(/^(then|else)\.\d+\.(type|target|value)$/);
    const name=names[target]??(actionField?"Action "+actionField[2]:target.split(/\.filters\.|\.data\./)[1]);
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
  function editRow(section:"Trigger"|"Conditions"|"Actions",label:string,summary:string) {
    return <button type="button" className="rule-edit-row" aria-label={"Edit "+section.toLowerCase()}
      aria-expanded={clause===section} onClick={()=>setClause(clause===section?"Rule inspector":section)}>
      <b>{label}</b><span>{summary}</span><Icon name="chev" size={13}/>
    </button>;
  }
  function actionList(branch:"then"|"else") {
    const actions=r[branch]??[];
    return <div className="rule-actions-list" data-clause={branch}>
      {actions.map((action,i)=><div className="rule-box" key={i} data-clause={branch+"."+i}>
        <ItemTools label={branch+" action"} index={i} count={actions.length}
          move={j=>edit({...r,[branch]:moved(actions,i,j)})}
          remove={()=>edit({...r,[branch]:actions.filter((_,j)=>j!==i)})}/>
        <ActionEditor ctx={ctx} a={action} change={next=>edit({...r,[branch]:actions.map((old,j)=>j===i?next:old)})}/>
      </div>)}
      <button onClick={()=>edit({...r,[branch]:[...actions,{type:"message.show",value:"Message"}]})}>
        <Icon name="plus" size={12}/>Add {branch} action
      </button>
    </div>;
  }
  return (
    <div className="rule-sheet">
      <aside className="rule-sheet-list">
        <div className="rule-toolbar">
          <h2>Event sheet</h2>
          <button className="primary" onClick={()=>startRule(room,group)}>
            <Icon name="plus" size={13} />
            New rule
          </button>
        </div>
        <Field name="Find rules">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Name, event or action"
          />
        </Field>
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
          {matching.map((rule) => (
            <button
              className={(r?.id === rule.id ? "on " : "") + (rule.enabled === false ? "off" : "")}
              key={rule.id}
              aria-pressed={r?.id === rule.id}
              onClick={() => choose(rule.id)}
            >
              <span className="rule-icon">
                <Icon name="rules" size={17} />
              </span>
              <span>
                <b>{rule.name || rule.id}</b>
                <small>{ruleSummary(rule, ctx.catalog)}</small>
                {rule.group && <em>{book.groups.find((g) => g.id === rule.group)?.name ?? rule.group}</em>}
                {rule.enabled === false && <em>Disabled</em>}
              </span>
            </button>
          ))}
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
          <div className="rule-detail">
            <div className="rule-toolbar">
              <Field name="Rule name"><input aria-label="Rule name" value={r.name} onChange={e=>edit({...r,name:e.target.value})}/></Field>
              <span className="grow"/>
              <label className="check"><input type="checkbox" checked={r.enabled!==false}
                onChange={e=>edit({...r,enabled:e.target.checked})}/>Enabled</label>
              <button onClick={()=>ai("Revise rule "+r.id)}><Icon name="sparks" size={13}/>Revise rule</button>
            </div>
            {editRow("Trigger","When",eventSummary)}
            {clause==="Trigger"&&<div className="rule-box" data-clause="when">
              <TriggerEditor ctx={ctx} trigger={r.when} change={when=>edit({...r,when})}/>
            </div>}
            {editRow("Conditions","If",r.if&&r.if.conditions?.length!==0?describeCondition(r.if):"Always")}
            {clause==="Conditions"&&<div className="rule-box" data-clause="if">
              {r.if?<><ConditionEditor ctx={ctx} event={r.when.event} condition={r.if} change={c=>edit({...r,if:c})}/>
                <button className="rule-link" onClick={()=>edit({...r,if:undefined})}>Clear conditions</button></>:
                <button onClick={()=>edit({...r,if:{op:"all",conditions:[]}})}>Add condition group</button>}
            </div>}
            {editRow("Actions","Then",r.then.length?r.then.map(describeAction).join(", "):"Choose an action")}
            {clause==="Actions"&&actionList("then")}
            <TaskDisclosure scope="classic.gameplay.rules" name="Alternate actions" summary={r.else?.length?String(r.else.length):undefined}>
              {actionList("else")}
            </TaskDisclosure>
            <TaskDisclosure scope="classic.gameplay.rules" name="Firing policy and scope">
              <Choice name="Firing policy" value={r.policy??"every"} options={[
                {value:"every",label:"Every match"}, {value:"visit",label:"Once per room visit"}, {value:"run",label:"Once per game run"},
              ]} choose={policy=>edit({...r,policy:policy as RuleRow["policy"]})}/>
              <Choice name="Rule scope" value={r.room??""} options={rooms} blank="Any room" choose={room=>edit({...r,room:room||undefined})}/>
              <Choice name="Rule group" value={r.group??""} options={book.groups.map(g=>({value:g.id,label:g.name}))}
                blank="Ungrouped" choose={group=>edit({...r,group:group||undefined})}/>
            </TaskDisclosure>
            <button className="rule-link" onClick={()=>setDependency(true)}>Map and references</button>
            <TaskDisclosure scope="classic.gameplay.rules" name="Rule options">
              <Field name="Rule comment"><textarea value={r.comment??""} onChange={e=>edit({...r,comment:e.target.value})}/></Field>
              <div className="rule-toolbar"><button onClick={duplicate}>Duplicate</button>
                <ItemTools label="rule" index={rows.indexOf(r)} count={rows.length}
                  move={i=>editBook({...book,rules:moved(rows,rows.indexOf(r),i)})}
                  remove={()=>{editBook({...book,rules:rows.filter(x=>x.id!==r.id)});choose(rows.find(x=>x.id!==r.id)?.id??"");}}/>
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
  const [workspace, setWorkspace] = useState<RulesWorkspaceData | null>(null),
    [draft, setDraft] = useState<RuleDraft | null>(null),
    [revision, setRevision] = useState(""),
    [recovery, setRecovery] = useState<RuleDraft | null>(null),
    [problems, setProblems] = useState<Problem[]>([]),
    [issue, setIssue] = useState(""),
    [focusPath, setFocusPath] = useState(""),
    [inspecting, setInspecting] = useState(false);
  const { section, issuesOpen, selected, scenario, refObject, dependency } = p.location;
  const newRuleScope=useRef<Pick<RuleRow,"room"|"group">>({});
  useEffect(()=>{
    if(section!=="Event catalog")newRuleScope.current={};
  },[section]);
  function navigate<K extends keyof RuleLocation>(key: K, value: RuleLocation[K]) {
    p.setLocation((old) => (old[key] === value ? old : { ...old, [key]: value }));
  }
  const setSection = p.openSection,
    setIssuesOpen = (v: boolean) => navigate("issuesOpen", v),
    choose = (v: string) => navigate("selected", v),
    selectScenario = (v: string) => navigate("scenario", v),
    setRefObject = (v: string) => navigate("refObject", v),
    setDependency = (v: boolean) => navigate("dependency", v);
  const history = useRef<{ past: RuleDraft[]; future: RuleDraft[] }>({ past: [], future: [] }),
    live = useRef<RuleDraft | null>(null),
    base = useRef(""),
    request = useRef(0),
    loadNumber = useRef(0),
    saving = useRef<Promise<void> | null>(null);
  const dirty = !!draft && JSON.stringify(draft) !== base.current;
  function adopt(v: RuleDraft) {
    live.current = v;
    setDraft(v);
  }
  function reset(w: RulesWorkspaceData, restore: boolean) {
    const d = initialDraft(w);
    setWorkspace(w);
    setProblems(w.problems ?? []);
    setRevision(w.revision);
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
            setRecovery(r.draft);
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
    if (!p.visible) return;
    const n = ++loadNumber.current;
    let active = true;
    invoke<RulesWorkspaceData>("rulesWorkspace")
      .then((w) => {
        if (!active || n !== loadNumber.current) return;
        if (live.current && JSON.stringify(live.current) !== base.current) {
          if (w.revision !== revision)
            setIssue("Project rules changed on disk. Save a copy of your draft or reload the saved rules.");
          return;
        }
        reset(w, true);
      })
      .catch((e) => active && setIssue(errorText(e)));
    return () => {
      active = false;
    };
  }, [p.project.path, p.project.ruleRevision, p.visible]);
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
      else localStorage.setItem(key(p.project.path), JSON.stringify({ revision, draft: d }));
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
        ...live.current,rigs:p.project.rigs,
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
    if (!p.visible || (!dirty && !issuesOpen)) return;
    const t = setTimeout(() => void inspect(), 550);
    return () => clearTimeout(t);
  }, [draft, p.visible, dirty, issuesOpen]);
  async function save() {
    if (saving.current) return saving.current;
    const d = live.current;
    if (!d || JSON.stringify(d) === base.current) return;
    if (recovery) throw Error("Restore or discard the recovered Rules draft before saving.");
    const task = (async () => {
      const r = await invoke<{ project: Project; undoId: string; revision: string; problems: Problem[] }>(
        "saveRules",
        {
          ...d,
          revision,
          level: p.room,
          ...(p.levelDraft
            ? { documents: { [p.room]: p.levelDraft.document }, config: p.levelDraft.config,rigChanges:p.levelDraft.rigChanges,rigs:p.project.rigs,
                controllerChanges:p.levelDraft.controllerChanges,controllers:p.project.controllers }
            : {}),
        },
      );
      base.current = JSON.stringify(d);
      setRevision(r.revision);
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
  useImperativeHandle(ref, () => ({ save, step: undo, currentDraft:()=>live.current }));
  const docs = {
      ...p.project.documents,
      [p.project.document.id]: p.project.document,
      ...(p.levelDraft ? { [p.room]: p.levelDraft.document } : {}),
    },
    ctx: Context = {
      docs,rigs:p.project.rigs,profile:p.project.config.artProfile,
      actor: p.project.config.starter === "depot" ? "player" : "courier",
      assets: [...p.project.assets, ...(workspace?.sounds ?? [])],
      urls: p.project.assetURLs,
      catalog: workspace?.catalog ?? [],
      book: draft?.rules as RuleDocument,
      actions: workspace?.actions,
    };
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
    if(!p.visible||!draft||!p.problemRequest||p.problemRequest.nonce===lastProblemRequest.current)return;
    lastProblemRequest.current=p.problemRequest.nonce;
    problemLink(p.problemRequest.problem);
  },[p.visible,draft,p.problemRequest]);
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
    navigate("clause",path.startsWith("when")?"Trigger":path.startsWith("if")?"Conditions":/^(then|else)/.test(path)?"Actions":"Rule inspector");
    setFocusPath(v.path);
    setDependency(false);
    setIssuesOpen(false);
  }
  return (
    <section
      className="rules-workspace"
      style={{ display: p.visible ? "flex" : "none" }}
      aria-label="Rules workspace"
    >
      <div className="document-bar">
        <Icon name="rules" />
        <b>Gameplay rules</b>
        <span className="path-tag">rules.json</span>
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
      {!issuesOpen && section!=="Scenarios" && section!=="Debugger" && <PurposeTabs label="Rules purposes"
        items={["Event sheet","State","Event catalog","Templates"] as const} value={section} onChange={setSection}/>}
      {issue && (
        <div className="rule-alert" role="alert">
          {issue}
          <button
            onClick={() => {
              if (live.current) {
                setRecovery(clone(live.current));
                localStorage.setItem(key(p.project.path), JSON.stringify({ draft: live.current, revision }));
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
              setRecovery(null);
            }}
          >
            Restore rule draft
          </button>
          <button
            onClick={() => {
              localStorage.removeItem(key(p.project.path));
              setRecovery(null);
            }}
          >
            Discard rule draft
          </button>
        </div>
      )}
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
          ) : section === "Templates" ? (
            <RuleTemplates
              ctx={ctx}
              draft={draft}
              templates={workspace.templates ?? []}
              notify={p.notice}
              insert={(part) => {
                const next = clone(draft);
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
                p.notice("Template inserted into the rule sheet.");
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
          <div style={{ display: section === "Debugger" && !issuesOpen ? "contents" : "none" }}>
            <RuleDebugger setPlaying={p.setPlaying}
              ctx={ctx}
              draft={draft}
              room={p.room}
              visible={p.visible && section === "Debugger" && !issuesOpen}
              notify={p.notice}
              save={save}
              open={jump}
              capture={(s) => {
                edit({ ...draft, scenarios: [...draft.scenarios, s] });
                selectScenario(s.id);
                setSection("Scenarios");
              }}
            />
          </div>
        </>
      ) : (
        !issue && <p className="rule-detail">Loading rule definitions…</p>
      )}
    </section>
  );
});
