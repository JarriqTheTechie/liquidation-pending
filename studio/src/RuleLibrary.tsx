import { PurposeTabs } from "./WorkflowShell";
import {TaskDisclosure} from "./TaskDisclosure";
import { RuleDeclarations } from "./RuleDeclarations";
import { RemoveStoryRecord, type StoryUse } from "./StoryRemoval";
import { useState } from "react";
import { clone, errorText, invoke, uid } from "./data";
import { Icon } from "./Icon";
import { Num } from "./Num";
import { mechanicGroups, type NativeMechanic } from "./mechanics";
import {MechanicGraphic,type MechanicArtAccess} from "./MechanicGraphic";
import {MechanicBindings,hasCustomMechanicBindings,type MechanicBindingsAccess} from "./MechanicBindings";
import {graphicKey,graphicSlots,type GraphicChoices} from "./mechanicGraphics";
import { Choice, Field, JsonObject, ObjectPicker, Typed, type Context } from "./RuleFields";
import {
  displayId,
  movementAbilities,
  namesUsed,
  objectReferences,
  ruleSummary,
  textOf,
  type CatalogEvent,
  type Binding,
  type MechanicSetup,
  type RuleDocument,
  type RuleDraft,
  type RuleRow,
  type RuleTemplate,
  type Variable,
} from "./ruleData";

export function EventCatalog({ catalog, rules, rooms, editRule, deleteEvent, add, templates }: {
  catalog: CatalogEvent[];
  rules: RuleRow[];
  rooms: Context["docs"];
  editRule: (id: string) => void;
  deleteEvent: (id: string) => void;
  add: (e: string) => void;
  templates: () => void;
}) {
  const [query, setQuery] = useState(""),
    [family, setFamily] = useState(""),
    [all, setAll] = useState(false),
    [selected, setSelected] = useState("");
  const rows = catalog.filter(
    (e) =>
      (all || e.available) &&
      (!family || e.family === family) &&
      [e.label, e.id, e.description, e.producer, ...(e.aliases ?? [])]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const event = rows.find((e) => e.id === selected) ?? rows[0];
  const existing = event ? rules.filter(rule => rule.when.event === event.id) : [];
  return (
    <div className="rule-wide">
      <div className="rule-toolbar">
        <h2>Event catalog</h2>
        <span className="grow" />
        <small>{rows.length} events</small>
        <button onClick={templates}>Start from a template</button>
      </div>
      <div className="rule-facet">
        <Field name="Find events">
          <input
            type="search"
            aria-label="Find events"
            placeholder="Search events and aliases"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </Field>
        <Choice
          name="Event family"
          value={family}
          choose={setFamily}
          options={[...new Set(catalog.map((e) => e.family))].sort()}
          blank="All families"
        />
        <label className="check">
          <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} />
          Include unavailable events
        </label>
      </div>
      <div className="rule-split">
        <div className="rule-list">
          {rows.map((e) => (
            <button
              key={e.id}
              aria-pressed={e.id === event?.id}
              className={e.id === event?.id ? "on" : ""}
              onClick={() => setSelected(e.id)}
            >
              <span>
                {e.label}
                <small>
                  {e.family} · {e.available ? e.producer : e.unavailableReason || "Requires " + e.producer}
                </small>
              </span>
            </button>
          ))}
        </div>
        <section className="rule-detail">
          {event ? (
            <>
              <div className="rule-toolbar">
                <h2>{event.label}</h2>
                <span className="grow" />
                <button className="primary" disabled={!event.available} onClick={() => add(event.id)}>
                  Create rule from event
                </button>
              </div>
              <p>{event.description}</p>
              {existing.length > 0 && <section className="rule-catalog-existing" aria-label="Existing rules">
                <h3>Existing rules</h3>
                {existing.map(rule => {
                  const name = rule.name || rule.id;
                  const scope = rule.room ? rooms[rule.room]?.name ?? rule.room : "Any room";
                  const detail = rule.enabled === false ? scope + " · Disabled" : scope;
                  return <div className="rule-catalog-entry" key={rule.id} role="group" aria-label={name}>
                    <button type="button" aria-label={"Edit " + name} aria-description={detail}
                      onClick={() => editRule(rule.id)}>
                      <span>{name}<small>{detail}</small></span><Icon name="arrow" size={14}/>
                    </button>
                    <button type="button" aria-description={name} onClick={() => deleteEvent(rule.id)}>
                      <Icon name="trash" size={13}/>Delete event
                    </button>
                  </div>;
                })}
              </section>}
              <TaskDisclosure scope="classic.gameplay.catalog" name="Event details">
              <h3>Does not fire when</h3>
              <p>{event.negative}</p>
              <code>{event.id}</code>
              <dl className="rule-meta">
                {Object.entries({
                  Producer: event.producer,
                  Timing: event.phase,
                  Capability: event.capability,
                  Participants: Object.entries(event.participants ?? {})
                    .map(([k, v]) => k + " ? " + v)
                    .join(", "),
                  Availability: event.available
                    ? "Available in this project"
                    : event.unavailableReason || "Requires " + event.producer,
                  Aliases: (event.aliases ?? []).join(", "),
                })
                  .filter(([, v]) => v)
                  .map(([k, v]) => (
                    <div key={k}>
                      <dt>{k}</dt>
                      <dd>{v}</dd>
                    </div>
                  ))}
              </dl>
              <h3>Event payload</h3>
              {Object.keys(event.payload ?? {}).length ? (
                <table>
                  <thead>
                    <tr>
                      <th>Field</th>
                      <th>Type</th>
                      <th>Required</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(event.payload).map(([k, v]) => (
                      <tr key={k}>
                        <td>
                          <code>{k}</code>
                        </td>
                        <td>{v}</td>
                        <td>{event.required?.includes(k) ? "Yes" : "Optional"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="quiet">This event supplies its room and source context.</p>
              )}
              <h3>Example event</h3>
              <pre className="rule-example">{JSON.stringify(event.example, null, 2)}</pre>
              </TaskDisclosure>
            </>
          ) : (
            <p className="empty">No events match this search.</p>
          )}
        </section>
      </div>
    </div>
  );
}
export function RuleState({
  ctx,
  change,
  select, purpose, setPurpose, variableUses,
}: {
  ctx: Context;
  purpose:"Variables"|"Starting state"|"Hooks";
  setPurpose:(v:"Variables"|"Starting state"|"Hooks")=>void;
  change: (book: RuleDocument) => void;
  select: (id: string) => void;
  variableUses: (id: string) => StoryUse[];
}) {
  const b = ctx.book,
    [id, setId] = useState(b.variables[0]?.id ?? ""),
    v = b.variables.find((v) => v.id === id) ?? b.variables[0];
  const [flag, setFlag] = useState(""),
    [flagOn, setFlagOn] = useState(false),
    [hooks, setHooks] = useState(false);
  function upd(next: Variable) {
    change({ ...b, variables: b.variables.map((x) => (x.id === v?.id ? next : x)) });
  }
  return (
    <div className="rule-wide">
      <div className="rule-toolbar">
        <PurposeTabs label="State properties" items={["Variables","Starting state","Hooks"] as const} value={purpose} onChange={setPurpose}/>
        {purpose==="Variables" && <button
          onClick={() => {
            const id = uid(
              "variable",
              b.variables.map((x) => x.id),
            );
            change({
              ...b,
              variables: [...b.variables, { id, name: id, type: "int", scope: "project", default: 0 }],
            });
            setId(id);
          }}
        >
          New variable
        </button>}
      </div>
      <div className="classic-state-body">
        {purpose==="Variables" && <section className="rule-scroll">
          {b.variables.length > 0 ? (
            <>
              <Choice
                name="Variable"
                options={b.variables.map((x) => ({ value: x.id, label: x.name ?? x.id }))}
                value={v.id}
                choose={setId}
              />
              <code>{v.id}</code>
              <Field name="Variable name">
                <input value={v.name ?? v.id} onChange={(e) => upd({ ...v, name: e.target.value })} />
              </Field>
              <div className="rule-pair">
                <Choice
                  name="Value type"
                  value={v.type}
                  options={["bool", "int", "number", "string"]}
                  choose={(type) =>
                    upd({
                      ...v,
                      type: type as Variable["type"],
                      default: type === "bool" ? false : type === "string" ? "" : 0,
                    })
                  }
                />
                <Choice
                  name="Variable scope"
                  value={v.scope}
                  options={["project", "room"]}
                  choose={(scope) => upd({ ...v, scope: scope as Variable["scope"] })}
                />
              </div>
              <Typed
                name="Default value"
                type={v.type}
                value={v.default}
                change={(value) => upd({ ...v, default: value })}
              />
              <RemoveStoryRecord label="Delete variable"
                uses={[...b.rules.filter(rule=>namesUsed(rule).includes(v.id))
                  .map(rule=>({label:"Rule "+(rule.name||rule.id),open:()=>select(rule.id)})),...variableUses(v.id)]}
                remove={() => change({ ...b, variables: b.variables.filter((x) => x.id !== v.id) })}/>
            </>
          ) : (
            <p className="quiet">Create a variable for a project or a single room.</p>
          )}
        </section>}
        {purpose==="Starting state" && <section className="rule-scroll">
          <h3>Saved progress</h3>
          <Choice
            name="Persistence"
            value={b.persistence}
            choose={(persistence) =>
              change({ ...b, persistence: persistence as RuleDocument["persistence"] })
            }
            options={[
              { value: "session", label: "Session only" },
              { value: "checkpoint", label: "Checkpoint saves" },
            ]}
          />
          <h3>Starting door states</h3>
          {Object.entries(b.initial?.doors ?? {}).map(([k, val]) => (
            <div className="rule-toolbar" key={k}>
              <b>{k}</b>
              <small>{val ? "Unlocked" : "Locked"}</small>
              <button
                title={"Remove starting state " + k}
                onClick={() => {
                  const doors = { ...b.initial.doors };
                  delete doors[k];
                  change({ ...b, initial: { ...b.initial, doors } });
                }}
              >
                <Icon name="close" size={12} />
              </button>
            </div>
          ))}
          <ObjectPicker
            name="Starting door"
            ctx={ctx}
            kind="door"
            values={flag ? [flag] : []}
            change={(ids) => setFlag(ids[0] ?? "")}
          />
          <label className="check">
            <input type="checkbox" checked={flagOn} onChange={(e) => setFlagOn(e.target.checked)} />
            Starts unlocked
          </label>
          <button
            disabled={!flag}
            onClick={() =>
              change({ ...b, initial: { ...b.initial, doors: { ...b.initial?.doors, [flag]: flagOn } } })
            }
          >
            Set starting state
          </button>
          {ctx.actions?.some(action=>action.id==="ability.enable")&&<TaskDisclosure scope="classic.gameplay.state" name="Starting abilities">
            {movementAbilities.map(ability=>{
              const value=b.initial.abilities?.[ability.value];
              return <Choice key={ability.value} name={"Starting "+ability.label.toLowerCase()}
                value={typeof value==="boolean"?String(value):""}
                blank="Use movement settings" options={[{value:"false",label:"Locked"},{value:"true",label:"Unlocked"}]}
                choose={next=>{
                  const abilities={...b.initial.abilities};
                  if(next) abilities[ability.value]=next==="true";
                  else delete abilities[ability.value];
                  change({...b,initial:{...b.initial,abilities}});
                }}/>;
            })}
          </TaskDisclosure>}
          <details><summary>Advanced initial state</summary>
          <JsonObject
            name="Starting doors, object enablement and switches (JSON)"
            value={b.initial ?? {}}
            change={(initial) => change({ ...b, initial: initial as RuleDocument["initial"] })}
          />
          </details></section>}
        {purpose==="Hooks" && <section className="rule-scroll"><RuleDeclarations ctx={ctx} change={change} select={select} />
          <button onClick={() => setHooks(!hooks)}>
            {hooks ? "Close hook declarations" : "Edit hook declarations"}
          </button>
          {hooks && (
            <>
              <p className="quiet">
                Declare the events and actions your project’s Python code provides. Each hook has an ID, kind,
                name and typed payload.
              </p>
              <JsonObject
                name="Hook declarations"
                value={{ hooks: b.hooks, capabilities: b.capabilities }}
                change={(v) => {
                  if (
                    !Array.isArray(v.hooks) ||
                    !Array.isArray(v.capabilities) ||
                    !v.hooks.every((h) => h && typeof h.id === "string") ||
                    !v.capabilities.every((c) => typeof c === "string")
                  )
                    throw Error("Provide hooks and capabilities arrays.");
                  change({
                    ...b,
                    hooks: v.hooks as RuleDocument["hooks"],
                    capabilities: v.capabilities as string[],
                  });
                }}
              />
            </>
          )}
        </section>}
      </div>
    </div>
  );
}
type Insert = {
  rules: RuleDocument["rules"];
  variables?: RuleDocument["variables"];
  groups?: RuleDocument["groups"];
  initial?: RuleDocument["initial"];
  scenarios?: RuleDraft["scenarios"];
};
const mechanicLibraryKey = "studio.mechanics.presets.v1";
const setupLabels: Record<MechanicSetup["kind"], string> = {
  setup: "Scene or rules",
  art: "Art required",
  audio: "Audio required",
  controls: "In play",
  optional: "Optional",
};

function setupFor(template: RuleTemplate, native?: NativeMechanic | ""): MechanicSetup[] {
  const declared = (native || undefined)?.setup ?? template.setup;
  if (Array.isArray(declared)) {
    return declared.filter(row => row && Object.hasOwn(setupLabels, row.kind) &&
      typeof row.text === "string" && row.text.trim());
  }
  // Older rule presets can still identify dependencies from their actual events and actions.
  const rows: MechanicSetup[] = [];
  const rules=template.rules ?? [];
  const events=rules.map(rule=>rule.when.event);
  const actions=rules.flatMap(rule=>[...rule.then,...(rule.else??[])]);
  if (template.bindings.some(binding=>!["number","decimal","text","sound"].includes(binding.kind))) {
    rows.push({kind:"setup",text:"Choose the project rooms and objects called for in the fields below. Place any missing objects in Scene first."});
  } else if (rules.some(rule=>rule.when.source || rule.when.sources?.length ||
    [...rule.then,...(rule.else??[])].some(action=>/^(door|object|switch)\./.test(action.type)))) {
    rows.push({kind:"setup",text:"Check that the rooms and object IDs used in Included rules exist in this project."});
  }
  if (actions.some(action=>action.type==="custom.call") ||
      events.some(event=>event.startsWith("custom."))) {
    rows.push({kind:"setup",text:"Register the game hooks used by these rules in this project."});
  }
  if (actions.some(action=>action.type==="clip.play") ||
      events.some(event=>/^(clip\.|frame\.reached$|marker\.reached$)/.test(event))) {
    rows.push({kind:"art",text:"Assign a sprite or rig with the animation clips used by these rules. Add any animation markers named in the rules."});
  }
  if (template.bindings.some(binding=>binding.kind==="sound") ||
      actions.some(action=>action.type.startsWith("sound.")) ||
      events.some(event=>event.startsWith("sound."))) {
    rows.push({kind:"audio",text:"Import the WAV files used by these rules and set the cue paths to those project files."});
  }
  return rows;
}

function SetupChecklist({rows,customControls=false}: {rows: MechanicSetup[];customControls?:boolean}) {
  const required=rows.some(row=>row.kind==="setup" || row.kind==="art" || row.kind==="audio");
  const groups=(Object.keys(setupLabels) as MechanicSetup["kind"][]).map(kind=>({
    kind, entries:rows.filter(row=>row.kind===kind),
  })).filter(group=>group.entries.length);
  return <section className="mechanic-setup" aria-label="Mechanic setup">
    <h3 className={required?"requires-setup":undefined}>{required?"Required setup":"Ready to apply"}</h3>
    {!groups.length&&<p className="quiet">Uses the current project setup.</p>}
    {groups.length>0&&<dl>
      {groups.map(({kind,entries})=><div key={kind} data-kind={kind}>
        <dt>{kind==="controls"&&customControls?"Default controls":setupLabels[kind]}</dt>
        <dd>{entries.length===1?entries[0].text:<ul>{entries.map((row,i)=><li key={i}>{row.text}</li>)}</ul>}</dd>
      </div>)}
    </dl>}
  </section>;
}

function savedMechanics(): RuleTemplate[] {
  try {
    const entries: unknown = JSON.parse(localStorage.getItem(mechanicLibraryKey) ?? "[]");
    return Array.isArray(entries) ? entries.filter(entry=>entry && typeof entry.id === "string" &&
      typeof entry.name === "string" && Array.isArray(entry.bindings)) : [];
  } catch { return []; }
}

export function RuleTemplates({
  ctx,
  draft,
  templates,
  insert,
  notify,
  mechanics,
  catalog,
  applyNative,
  art,
  bindings: controls,
  runApply,
}: {
  ctx: Context;
  draft: RuleDraft;
  templates: RuleTemplate[];
  insert: (v: Insert) => void;
  notify: (v: string) => void;
  mechanics?: NativeMechanic[];
  catalog?: CatalogEvent[];
  applyNative?: (preset: NativeMechanic, values: Record<string, unknown>, graphics:GraphicChoices) => void;
  art?:MechanicArtAccess;
  bindings?:MechanicBindingsAccess;
  runApply: (apply: () => Promise<void>) => Promise<void>;
}) {
  const picker = mechanics !== undefined;
  const [imported, setImported] = useState<RuleTemplate[]>([]);
  const [presets, setPresets] = useState(savedMechanics);
  const [search, setSearch] = useState("");
  const [group, setGroup] = useState("");
  const [id, setId] = useState("");
  const [presetName, setPresetName] = useState("");
  const sources = picker ? [...mechanics,...templates.filter(template=>template.mechanicGroup),...presets] : templates;
  const availableEvents = new Set(catalog?.filter(event=>event.available).map(event=>event.id));
  const availableActions = ctx.actions && new Set(ctx.actions.map(action=>action.id));
  const all = [...sources.filter(template=>!imported.some(other=>other.id===template.id)), ...imported]
    .filter(template=>{
      if (!picker) return true;
      if (template.nativePreset && !mechanics.some(native=>native.id===template.nativePreset)) return false;
      const rules = template.rules ?? [];
      return (!catalog || rules.every(rule=>rule.when.event.startsWith("$") || availableEvents.has(rule.when.event))) &&
        (!availableActions || rules.every(rule=>[...rule.then,...(rule.else??[])].every(action=>availableActions.has(action.type))));
    });
  const visible = all.filter(template=>(!group || (template.mechanicGroup??"My presets")===group) &&
    [template.name, template.description, template.mechanicGroup].join(" ").toLowerCase().includes(search.trim().toLowerCase()));
  const template = visible.find(item=>item.id===id) ?? visible[0];
  const native = template?.nativePreset && mechanics?.find(item=>item.id===template.nativePreset);
  const controlIds=picker&&template?(controls?.catalog?.byMechanic?.[native?native.id:template.id]??[]):[];
  const customControls=!!controls&&hasCustomMechanicBindings(controls.current,controlIds);
  const [bindings, setBindings] = useState<Record<string, unknown>>({}),
    [graphics,setGraphics]=useState<GraphicChoices>({}),
    [prefix, setPrefix] = useState(""),
    [issue, setIssue] = useState(""),
    [exporting, setExporting] = useState(false),
    [chosen, setChosen] = useState<string[]>([]),
    [name, setName] = useState(""),
    [busy, setBusy] = useState(false);
  const choices = Object.fromEntries((template?.bindings??[]).map(field=>[field.id,
    (template?.id === id ? bindings[field.id] : undefined) ?? field.defaultValue]));
  const slots=native?graphicSlots(native.id):[];
  const roomDoc=art?ctx.docs[art.room]??art.project.document:undefined;
  const stage=native&&roomDoc?.mechanics?.stages?.find(row=>row.kind===native.id);
  const artwork=Object.fromEntries(slots.map(slot=>{
    const key=graphicKey(slot,stage?stage.id:undefined);
    const existing=key?roomDoc?.mechanics?.graphics?.[key]:"";
    const saved=template?.graphics?.[slot.id];
    const fallback=saved&&art?.project.assets.includes(saved)?saved:existing??"";
    return [slot.id,(template?.id===id?graphics[slot.id]:undefined)??fallback];
  }));
  function storePreset(template: RuleTemplate) {
    const next = [...presets.filter(item=>item.id!==template.id),{...template,mechanicGroup:"My presets"}];
    localStorage.setItem(mechanicLibraryKey,JSON.stringify(next));
    setPresets(next);
    setGroup("");
    setSearch("");
    select(template);
    notify("Mechanic preset saved.");
  }
  function select(t: RuleTemplate) {
    setId(t.id);
    setBindings({});
    setGraphics({});
    setPrefix("");
    setIssue("");
    setPresetName("");
  }
  function bind(k: string, v: unknown) {
    if (template?.id !== id && template) {setId(template.id);setGraphics({});}
    setBindings({ ...(template?.id===id?bindings:{}), [k]: v });
  }
  function chooseGraphic(key:string,file:string) {
    if(template?.id!==id&&template){setId(template.id);setBindings({});}
    setGraphics({...((template?.id===id)?graphics:{}),[key]:file});
  }
  async function task(f: () => Promise<void>) {
    setIssue("");
    setBusy(true);
    try {
      await f();
    } catch (e) {
      setIssue(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  function download() {
    return task(async () => {
      const rows = draft.rules.rules.filter((r) => chosen.includes(r.id)),
        scope = namesUsed(rows),
        vars = draft.rules.variables.filter((v) => scope.includes(v.id)),
        groups = draft.rules.groups.filter((g) => rows.some((r) => r.group === g.id));
      const refs = objectReferences(rows, ctx.docs),
        inputs = refs.map((ref, i) => {
          const [room, id] = ref.split("/");
          const kind = ctx.docs[room]?.objects.find((o) => o.id === id)?.kind;
          return {
            id: "object" + (i + 1),
            label: ref,
            kind: kind === "door" || kind === "switch" || kind === "hazard" ? kind : "object",
          };
        }),
        initial = Object.fromEntries(
          Object.entries(draft.rules.initial).map(([k, m]) => [
            k,
            Object.fromEntries(Object.entries(m).filter(([id]) => refs.includes(id) || scope.includes(id))),
          ]),
        );
      const tests = draft.scenarios.filter((s) =>
        namesUsed(s).some((n) => refs.includes(n) || vars.some((v) => v.id === n)),
      );
      const roomIds = [
        ...new Set(
          [
            ...rows.map((r) => r.room),
            ...tests.map((s) => s.room),
            ...tests.flatMap((s) => s.when.map((step) => step.room)),
          ].filter((v): v is string => !!v),
        ),
      ];
      const roomBindings = roomIds.map((r, i) => ({
        id: "room" + (i + 1),
        label: ctx.docs[r]?.name ?? r,
        kind: "room",
      }));
      const table = new Map([
        ...refs.map((r, i) => [r, "$" + inputs[i].id] as const),
        ...roomIds.map((r, i) => [r, "$" + roomBindings[i].id] as const),
      ]);
      function replace(x: unknown): unknown {
        if (typeof x === "string") return table.get(x) ?? x;
        if (Array.isArray(x)) return x.map(replace);
        if (x && typeof x === "object")
          return Object.fromEntries(Object.entries(x).map(([k, v]) => [table.get(k) ?? k, replace(v)]));
        return x;
      }
      const data = {
        id: uid(
          "template",
          all.map((t) => t.id),
        ),
        name,
        description: "",
        bindings: [...inputs, ...roomBindings],
        ...(replace({ rules: rows, variables: vars, groups, initial, scenarios: tests }) as object),
      };
      if (picker) {
        storePreset(data as RuleTemplate);
        setExporting(false);
        return;
      }
      const saved = await invoke("exportRuleTemplate", { template: data });
      if (saved) {
        setExporting(false);
        notify("Rule template exported.");
      }
    });
  }
  return (
    <div className="rule-wide">
      <div className="rule-toolbar">
        <h2>{picker?"Mechanics":"Rule templates"}</h2>
        <button
          disabled={busy}
          onClick={() =>
            task(async () => {
              const data = await invoke<RuleTemplate | null>("importRuleTemplate");
              if (data) {
                if (picker) { storePreset({...data,id:uid(data.id,all.map(item=>item.id))}); return; }
                setImported((old) => [...old.filter((t) => t.id !== data.id), data]);
                select(data);
              }
            })
          }
        >
          {picker?"Import preset":"Import template"}
        </button>
        <button disabled={!draft.rules.rules.length} onClick={() => setExporting(!exporting)}>
          {picker?"Save rules as preset":"Export rules as template"}
        </button>
      </div>
      {issue && (
        <p role="alert" className="warning">
          {issue}
        </p>
      )}
      {picker&&!exporting&&<div className="rule-facet mechanics-search">
        <Field name="Find mechanics"><input type="search" aria-label="Find mechanics" placeholder="Find a mechanic"
          value={search} onChange={event=>{setSearch(event.target.value);setPresetName("");}}/></Field>
        <Choice name="Mechanic group" value={group} choose={value=>{setGroup(value);setPresetName("");}}
          options={[...mechanicGroups]} blank="All mechanics"/>
      </div>}
      {exporting ? (
        <div className="rule-detail">
          <h3>{picker?"Save rules as preset":"Export template"}</h3>
          <Field name="Template name">
            <input value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          {draft.rules.rules.map((r) => (
            <label className="check" key={r.id}>
              <input
                type="checkbox"
                checked={chosen.includes(r.id)}
                onChange={(e) =>
                  setChosen(e.target.checked ? [...chosen, r.id] : chosen.filter((id) => id !== r.id))
                }
              />
              {r.name}
            </label>
          ))}
          <p className="quiet">
            Object references become bindings. Related variables and scenarios travel with the template.
          </p>
          <div className="rule-toolbar">
            <button onClick={() => setExporting(false)}>Cancel</button>
            <button className="primary" disabled={!name.trim() || !chosen.length || busy} onClick={download}>
              {picker?"Save preset":"Choose template file"}
            </button>
          </div>
        </div>
      ) : (
        <div className="rule-split">
          <aside className="rule-list">
            {visible.map((t, i) => (
              <button key={t.id + i} className={template?.id === t.id ? "on" : ""} onClick={() => select(t)}>
                <Icon name="layers" />
                <span>
                  {t.name}
                  <small>{picker?t.mechanicGroup??"My presets":(t.bindings?.length??0)+" inputs"}</small>
                </span>
              </button>
            ))}
          </aside>
          <section className="rule-detail">
            {template ? (
              <>
                <h2>{template.name}</h2>
              {template.description&&<p className="quiet">{template.description}</p>}
                {(picker||template.mechanicGroup)&&<SetupChecklist rows={setupFor(template,native)} customControls={customControls}/>}
                {controls&&!!controlIds.length&&<TaskDisclosure scope="mechanics" name="Controls"
                  summary={customControls?"Custom":undefined}>
                  <p className="quiet">Bindings apply across this project.</p>
                  <MechanicBindings bindings={controls} actionIds={controlIds}/>
                </TaskDisclosure>}
                {!native&&<Field name="Instance prefix">
                  <input
                    placeholder={template.id}
                    value={template.id===id?prefix:""}
                    onChange={(e) => setPrefix(e.target.value)}
                  />
                </Field>}
                {(template.bindings ?? []).map((b) => (
                  <div key={b.id}>
                    {b.kind === "room" ? (
                      <Choice
                        name={b.label}
                        value={String(choices[b.id] ?? "")}
                        choose={(v) => bind(b.id, v)}
                        options={Object.values(ctx.docs).map((d) => ({ value: d.id, label: d.name }))}
                        blank="Choose room…"
                      />
                    ) : b.kind === "decimal" ? (
                      <Num label={b.label} value={Number(choices[b.id] ?? 0)} min={b.min} step={b.step}
                        change={value=>bind(b.id,value)}/>
                    ) : b.kind === "number" || b.kind === "text" ? (
                      <Typed
                        name={b.label}
                        type={b.kind}
                        value={(choices[b.id] as string | number) ?? ""}
                        change={(v) => bind(b.id, v)}
                      />
                    ) : (
                      <ObjectPicker
                        ctx={ctx}
                        name={b.label}
                        multiple={b.kind === "objects"}
                        kind={b.objectKind??(["object", "objects"].includes(b.kind) ? undefined : b.kind)}
                        values={
                          Array.isArray(choices[b.id])
                            ? (choices[b.id] as string[])
                            : choices[b.id]
                              ? [String(choices[b.id])]
                              : []
                        }
                        change={(v) => bind(b.id, b.kind === "objects" ? v : (v[0] ?? ""))}
                      />
                    )}
                  </div>
                ))}
                {art&&slots.map(slot=><MechanicGraphic key={template.id+"/"+slot.id} access={art} slot={slot}
                  name={template.name} value={artwork[slot.id]} footprint={choices}
                  builtIn={native?{kind:native.id,values:choices}:undefined}
                  choose={file=>chooseGraphic(slot.id,file)}/>)}
                {!!template.rules?.length&&<h3>Included rules</h3>}
                {template.rules?.map((r) => (
                  <p key={r.id}>
                    {r.name} · {ruleSummary(r)}
                  </p>
                ))}
                <button
                  className="primary"
                  disabled={
                    busy ||
                    template.bindings?.some(
                      (b) =>
                        choices[b.id] === undefined ||
                        choices[b.id] === "" ||
                        (Array.isArray(choices[b.id]) && !(choices[b.id] as unknown[]).length),
                    )
                  }
                  onClick={() =>
                    task(() => runApply(async () => {
                      if (native) {
                        applyNative?.(native,choices,artwork);
                        return;
                      }
                      const used = draft.rules.groups.map(group=>group.id);
                      const instance = (template.id===id?prefix.trim():"") ||
                        (picker && used.includes(template.id) ? uid(template.id,used) : template.id);
                      const part = await invoke<Insert>("instantiateRuleTemplate", {
                        template,
                        bindings:choices,
                        prefix: instance,
                      });
                      insert(part);
                    }))
                  }
                >
                  {picker?"Apply mechanic":"Insert template"}
                </button>
                {picker&&native&&<TaskDisclosure scope="mechanics" name="Save settings as preset">
                  <Field name="Preset name"><input value={presetName} onChange={event=>setPresetName(event.target.value)}/></Field>
                  <button type="button" disabled={!presetName.trim()||busy} onClick={()=>void task(async()=>{
                    storePreset({id:uid(native.id+"-preset",all.map(item=>item.id)),name:presetName.trim(),
                      nativePreset:native.id,description:native.description,setup:native.setup,graphics:artwork,bindings:native.bindings.map(field=>({
                        ...field,defaultValue:choices[field.id] as Binding["defaultValue"],
                      }))});
                  })}>Save preset</button>
                </TaskDisclosure>}
              </>
            ) : (
              <p className="empty">{picker?"No compatible mechanics match this search.":"Import a rule template to bind it to this project."}</p>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
