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
  const families = [...new Set(catalog.filter((e) => all || e.available).map((e) => e.family))].sort();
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
        <span className="rs-badge">{rows.length} {rows.length === 1 ? "event" : "events"}</span>
        <span className="grow" />
        <button onClick={templates}>Start from a template</button>
      </div>
      <div className="rule-facet">
        <Field name="Find events">
          <input
            type="search"
            aria-label="Find events"
            placeholder="Search events, IDs, and aliases"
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
      {families.length > 1 && (
        <div className="ec-pills-bar" role="group" aria-label="Event family filters">
          <button
            type="button"
            className={"rs-pill" + (!family ? " on" : "")}
            aria-pressed={!family}
            onClick={() => setFamily("")}
          >
            All <small>{catalog.filter((e) => all || e.available).length}</small>
          </button>
          {families.map((fam) => {
            const count = catalog.filter((e) => (all || e.available) && e.family === fam).length;
            return (
              <button
                key={fam}
                type="button"
                className={"rs-pill" + (family === fam ? " on" : "")}
                aria-pressed={family === fam}
                onClick={() => setFamily(fam)}
              >
                {fam} <small>{count}</small>
              </button>
            );
          })}
        </div>
      )}
      <div className="rule-split ec-split">
        <div className="rule-list ec-deck">
          {rows.map((e) => {
            const ruleCount = rules.filter((r) => r.when.event === e.id).length;
            return (
              <button
                key={e.id}
                aria-pressed={e.id === event?.id}
                className={(e.id === event?.id ? "on " : "") + (!e.available ? "ec-unavailable" : "")}
                onClick={() => setSelected(e.id)}
              >
                <span className="ec-card-head">
                  <strong>{e.label}</strong>
                  {ruleCount > 0 ? (
                    <span className="rs-badge accent">
                      <span className="rs-dot" />
                      {ruleCount} {ruleCount === 1 ? "rule" : "rules"}
                    </span>
                  ) : !e.available ? (
                    <span className="rs-badge muted">Unavailable</span>
                  ) : null}
                </span>
                <span className="ec-card-meta">
                  <span className="rs-badge">{e.family}</span>
                  <small>{e.id}</small>
                </span>
              </button>
            );
          })}
        </div>
        <section className="rule-detail ec-inspector">
          {event ? (
            <div className="ec-inspector-inner">
              <div className="rs-card accent-top">
                <div className="rs-inspector-header">
                  <div className="rs-inspector-title">
                    <span className="rs-eyebrow">{event.family} · {event.producer}</span>
                    <h2>{event.label}</h2>
                    <code className="rs-code-pill">{event.id}</code>
                  </div>
                  <button className="primary" disabled={!event.available} onClick={() => add(event.id)}>
                    Create rule from event
                  </button>
                </div>
                <p style={{ margin: 0, lineHeight: 1.5 }}>{event.description}</p>
                {!event.available && (
                  <div className="ec-callout">
                    <strong>Requires setup</strong>
                    {event.unavailableReason || "Requires " + event.producer}
                  </div>
                )}
              </div>

              {existing.length > 0 && (
                <section className="rs-card ec-existing-card rule-catalog-existing" aria-label="Existing rules">
                  <div className="rs-card-head">
                    <h3>Existing rules</h3>
                    <span className="rs-badge accent">{existing.length} active</span>
                  </div>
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
                        <Icon name="trash" size={13}/>Delete rule
                      </button>
                    </div>;
                  })}
                </section>
              )}

              <div className="rs-card">
                <TaskDisclosure scope="classic.gameplay.catalog" name="Event details" defaultOpen>
                  <div className="ec-callout" style={{ marginTop: 8 }}>
                    <strong>Does not fire when</strong>
                    {event.negative}
                  </div>
                  <dl className="rule-meta" style={{ marginTop: 10 }}>
                    {Object.entries({
                      Producer: event.producer,
                      Timing: event.phase,
                      Capability: event.capability,
                      Participants: Object.entries(event.participants ?? {})
                        .map(([k, v]) => k + " → " + v)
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
              </div>
            </div>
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
    v = b.variables.find((item) => item.id === id) ?? b.variables[0];
  const [varQuery, setVarQuery] = useState(""),
    [varTypeFilter, setVarTypeFilter] = useState<"all" | "bool" | "num" | "string">("all");
  const [flag, setFlag] = useState(""),
    [flagOn, setFlagOn] = useState(false),
    [hooks, setHooks] = useState(false);

  function upd(next: Variable) {
    change({ ...b, variables: b.variables.map((x) => (x.id === v?.id ? next : x)) });
  }
  function addVar(type: Variable["type"] = "int", prefix = "variable") {
    const nextId = uid(prefix, b.variables.map((x) => x.id));
    const defaultVal = type === "bool" ? false : type === "string" ? "" : 0;
    change({
      ...b,
      variables: [...b.variables, { id: nextId, name: nextId, type, scope: "project", default: defaultVal }],
    });
    setId(nextId);
  }
  function usesOf(varId: string): StoryUse[] {
    return [
      ...b.rules
        .filter((rule) => namesUsed(rule).includes(varId))
        .map((rule) => ({ label: "Rule · " + (rule.name || rule.id), open: () => select(rule.id) })),
      ...variableUses(varId),
    ];
  }
  const filteredVars = b.variables.filter((item) => {
    const matchesType =
      varTypeFilter === "all" ||
      (varTypeFilter === "bool" && item.type === "bool") ||
      (varTypeFilter === "num" && (item.type === "int" || item.type === "number")) ||
      (varTypeFilter === "string" && item.type === "string");
    const q = varQuery.trim().toLowerCase();
    const matchesQuery = !q || [item.name ?? "", item.id, item.type, item.scope].join(" ").toLowerCase().includes(q);
    return matchesType && matchesQuery;
  });
  const formatDefault = (item: Variable) => {
    if (item.type === "bool") return item.default ? "Yes" : "No";
    if (item.type === "string") return item.default ? `"${String(item.default)}"` : '""';
    return String(item.default ?? 0);
  };
  const activeUses = v ? usesOf(v.id) : [];

  return (
    <div className="rule-wide">
      <div className="rs-state-bar">
        <PurposeTabs label="State properties" items={["Variables","Starting state","Hooks"] as const} value={purpose} onChange={setPurpose}/>
        {purpose==="Variables" && (
          <div className="rs-state-bar-actions">
            <button type="button" onClick={() => addVar("bool", "flag")}>+ Flag</button>
            <button type="button" onClick={() => addVar("int", "counter")}>+ Counter</button>
            <button type="button" className="primary" onClick={() => addVar("int", "variable")}>
              New variable
            </button>
          </div>
        )}
      </div>
      <div className="classic-state-body" style={{ display: "flex", flex: 1, minHeight: 0, overflow: "hidden" }}>
        {purpose==="Variables" && (
          <div className="rs-split">
            <aside className="rs-list-pane" aria-label="Project variables">
              <div className="rs-list-controls">
                <div className="rule-sheet-search">
                  <Icon name="search" size={14} />
                  <input
                    type="search"
                    aria-label="Filter variables"
                    placeholder="Filter variables"
                    value={varQuery}
                    onChange={(e) => setVarQuery(e.target.value)}
                  />
                </div>
                <div className="rs-filter-pills" role="group" aria-label="Variable type filters">
                  {([
                    ["all", "All", b.variables.length],
                    ["bool", "Flags", b.variables.filter((x) => x.type === "bool").length],
                    ["num", "Numbers", b.variables.filter((x) => x.type === "int" || x.type === "number").length],
                    ["string", "Text", b.variables.filter((x) => x.type === "string").length],
                  ] as const).map(([key, label, count]) => (
                    <button
                      key={key}
                      type="button"
                      className={"rs-pill" + (varTypeFilter === key ? " on" : "")}
                      aria-pressed={varTypeFilter === key}
                      onClick={() => setVarTypeFilter(key)}
                    >
                      {label} <small>{count}</small>
                    </button>
                  ))}
                </div>
              </div>
              <div className="rs-var-list">
                {filteredVars.map((item) => {
                  const refCount = usesOf(item.id).length;
                  const active = v?.id === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={"rs-var-card" + (active ? " on" : "")}
                      aria-pressed={active}
                      onClick={() => setId(item.id)}
                    >
                      <span className="rs-var-card-top">
                        <strong>{item.name || item.id}</strong>
                        <span className="rs-badge">{item.type}</span>
                      </span>
                      <span className="rs-var-card-meta">
                        <span className="rs-badge muted">{item.scope || "project"}</span>
                        <span className="rs-badge muted">Default: {formatDefault(item)}</span>
                        {refCount > 0 && (
                          <span className="rs-badge accent">
                            <span className="rs-dot" />
                            {refCount} {refCount === 1 ? "ref" : "refs"}
                          </span>
                        )}
                      </span>
                    </button>
                  );
                })}
                {!filteredVars.length && (
                  <p className="empty">
                    {b.variables.length ? "No variables match this filter." : "No variables yet. Create a Flag or Counter above."}
                  </p>
                )}
              </div>
            </aside>
            <section className="rs-detail-pane">
              {v ? (
                <div className="rs-detail-stack">
                  <div className="rs-card accent-top">
                    <div className="rs-inspector-header">
                      <div className="rs-inspector-title">
                        <span className="rs-eyebrow">{v.scope || "project"} · {v.type}</span>
                        <h3>{v.name || v.id}</h3>
                        <code className="rs-code-pill">{v.id}</code>
                      </div>
                      <div style={{ minWidth: 180 }}>
                        <Choice
                          name="Variable"
                          options={b.variables.map((x) => ({ value: x.id, label: x.name ?? x.id }))}
                          value={v.id}
                          choose={setId}
                        />
                      </div>
                    </div>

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

                    <div className="rs-delete-row">
                      <RemoveStoryRecord
                        label="Delete variable"
                        uses={activeUses}
                        remove={() => change({ ...b, variables: b.variables.filter((x) => x.id !== v.id) })}
                      />
                    </div>
                  </div>

                  <div className="rs-card">
                    <div className="rs-card-head">
                      <div>
                        <span className="rs-eyebrow">Connections</span>
                        <h3>Where this variable is used</h3>
                      </div>
                      <span className={"rs-badge" + (activeUses.length ? " accent" : " muted")}>
                        {activeUses.length} {activeUses.length === 1 ? "reference" : "references"}
                      </span>
                    </div>
                    {activeUses.length > 0 ? (
                      <div className="rs-ref-list">
                        {activeUses.map((use, idx) =>
                          use.open ? (
                            <button key={idx} type="button" className="rs-ref-item" onClick={use.open}>
                              <span>{use.label}</span>
                              <Icon name="arrow" size={12} />
                            </button>
                          ) : (
                            <div key={idx} className="rs-door-row">
                              <span>{use.label}</span>
                            </div>
                          ),
                        )}
                      </div>
                    ) : (
                      <p className="quiet" style={{ margin: 0 }}>
                        Not referenced yet. Use this variable in Rules, Conversation choices, Combat outcomes, or HUD counters.
                      </p>
                    )}
                  </div>
                </div>
              ) : (
                <div className="rs-card" style={{ maxWidth: 460 }}>
                  <h3>No variables yet</h3>
                  <p className="quiet" style={{ margin: 0 }}>
                    Variables store story flags, counters, scores, and room states across your game.
                  </p>
                  <div className="rs-state-bar-actions">
                    <button type="button" className="primary" onClick={() => addVar("bool", "flag")}>+ Create first flag</button>
                    <button type="button" onClick={() => addVar("int", "counter")}>+ Create counter</button>
                  </div>
                </div>
              )}
            </section>
          </div>
        )}

        {purpose==="Starting state" && (
          <section className="rs-surface">
            <div className="rs-grid">
              <div className="rs-card accent-top">
                <div className="rs-card-head">
                  <div>
                    <span className="rs-eyebrow">Save model</span>
                    <h3>Saved progress</h3>
                  </div>
                  <span className="rs-badge accent">{b.persistence === "checkpoint" ? "Checkpoint saves" : "Session only"}</span>
                </div>
                <div className="rs-mode-cards" role="group" aria-label="Persistence presets">
                  <button
                    type="button"
                    className={"rs-mode-card" + (b.persistence === "session" ? " on" : "")}
                    aria-pressed={b.persistence === "session"}
                    onClick={() => change({ ...b, persistence: "session" })}
                  >
                    <strong>Session only</strong>
                    <small>Resets flags and doors every time the game starts. Ideal for arcade runs and prototypes.</small>
                  </button>
                  <button
                    type="button"
                    className={"rs-mode-card" + (b.persistence === "checkpoint" ? " on" : "")}
                    aria-pressed={b.persistence === "checkpoint"}
                    onClick={() => change({ ...b, persistence: "checkpoint" })}
                  >
                    <strong>Checkpoint saves</strong>
                    <small>Persists flags, doors, and progress across sessions. Ideal for metroidvanias and adventures.</small>
                  </button>
                </div>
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
              </div>

              <div className="rs-card">
                <div className="rs-card-head">
                  <div>
                    <span className="rs-eyebrow">Room gates</span>
                    <h3>Starting door states</h3>
                  </div>
                  <span className="rs-badge">{Object.keys(b.initial?.doors ?? {}).length} overrides</span>
                </div>
                {Object.keys(b.initial?.doors ?? {}).length > 0 ? (
                  <div className="rs-ref-list">
                    {Object.entries(b.initial?.doors ?? {}).map(([k, val]) => (
                      <div className="rs-door-row" key={k}>
                        <div className="rs-door-row-info">
                          <b>{k}</b>
                          <span className={"rs-badge" + (val ? " accent" : " muted")}>
                            {val ? "Unlocked" : "Locked"}
                          </span>
                        </div>
                        <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
                          <button
                            type="button"
                            onClick={() =>
                              change({ ...b, initial: { ...b.initial, doors: { ...b.initial?.doors, [k]: !val } } })
                            }
                          >
                            {val ? "Lock" : "Unlock"}
                          </button>
                          <button
                            type="button"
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
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="quiet" style={{ margin: 0 }}>
                    All doors use their default room placement state. Add an override below to start specific gates locked or unlocked.
                  </p>
                )}

                <div className="rs-door-add">
                  <ObjectPicker
                    name="Starting door"
                    ctx={ctx}
                    kind="door"
                    values={flag ? [flag] : []}
                    change={(ids) => setFlag(ids[0] ?? "")}
                  />
                  <div className="rs-door-add-footer">
                    <label className="check">
                      <input type="checkbox" checked={flagOn} onChange={(e) => setFlagOn(e.target.checked)} />
                      Starts unlocked
                    </label>
                    <button
                      type="button"
                      className="primary"
                      disabled={!flag}
                      onClick={() =>
                        change({ ...b, initial: { ...b.initial, doors: { ...b.initial?.doors, [flag]: flagOn } } })
                      }
                    >
                      Set starting state
                    </button>
                  </div>
                </div>
              </div>

              {ctx.actions?.some(action=>action.id==="ability.enable") && (
                <div className="rs-card">
                  <TaskDisclosure scope="classic.gameplay.state" name="Starting abilities" defaultOpen>
                    <div className="rule-pair" style={{ marginTop: 8 }}>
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
                    </div>
                  </TaskDisclosure>
                </div>
              )}

              <div className="rs-card">
                <details>
                  <summary style={{ cursor: "pointer", fontWeight: 600 }}>Advanced initial state</summary>
                  <div style={{ marginTop: 10 }}>
                    <JsonObject
                      name="Starting doors, object enablement and switches (JSON)"
                      value={b.initial ?? {}}
                      change={(initial) => change({ ...b, initial: initial as RuleDocument["initial"] })}
                    />
                  </div>
                </details>
              </div>
            </div>
          </section>
        )}

        {purpose==="Hooks" && (
          <section className="rs-surface">
            <div style={{ display: "flex", flexDirection: "column", gap: 14, maxWidth: 1080 }}>
              <RuleDeclarations ctx={ctx} change={change} select={select} />
              <div className="rs-card">
                <div className="rs-card-head">
                  <div>
                    <span className="rs-eyebrow">Advanced JSON</span>
                    <h3>Raw hook &amp; capability manifest</h3>
                  </div>
                  <button type="button" onClick={() => setHooks(!hooks)}>
                    {hooks ? "Close hook declarations" : "Edit hook declarations"}
                  </button>
                </div>
                {hooks && (
                  <>
                    <p className="quiet" style={{ margin: 0 }}>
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
              </div>
            </div>
          </section>
        )}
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
  const projectConfig=art?.project.config;
  function isMechanicActive(item: RuleTemplate): boolean {
    if (!picker) return false;
    if (draft.rules.groups.some(g => g.id === item.id || g.id.startsWith(item.id + "-"))) return true;
    const key = item.nativePreset;
    if (!key) return false;
    const mech = roomDoc?.mechanics;
    if (mech?.stages?.some(row => row.kind === key)) return true;
    if (mech?.enemies?.some(e => key === "enemy-" + e.behavior)) return true;
    if (key === "push-pull" && (mech?.props?.length ?? 0) > 0) return true;
    if (key === "health-and-damage" && mech?.combat?.health !== undefined) return true;
    if (key === "melee-hit" && mech?.combat?.meleeDamage !== undefined) return true;
    if (key === "projectile" && mech?.combat?.projectileDamage !== undefined) return true;
    if (key === "attack-cooldown" && mech?.combat?.cooldown !== undefined) return true;
    if (key === "knockback" && mech?.combat?.knockback !== undefined) return true;
    if (key === "respawn" && mech?.combat?.respawnDelay !== undefined) return true;
    const settings = projectConfig?.settings;
    const profile = projectConfig?.movementPreset ? projectConfig.movementPresets?.[projectConfig.movementPreset] : undefined;
    if (key === "platformer-movement" && ((profile?.jump ?? 0) > 0 || (settings?.jump ?? 0) > 0)) return true;
    if (key === "top-down-movement" && (profile?.speed ?? 0) > 0 && !(profile?.jump ?? 0)) return true;
    if (key === "sprint" && (settings?.sprintMultiplier ?? 1) > 1) return true;
    if (key === "dodge" && (settings?.dodgeSpeed ?? 0) > 0) return true;
    if (key === "camera-follow" && (settings?.cameraFollow ?? 0) > 0) return true;
    if (key === "camera-bounds" && (settings?.cameraBounds ?? 0) > 0) return true;
    return false;
  }
  const availableGroups = picker
    ? mechanicGroups.filter(g => all.some(item => (item.mechanicGroup ?? "My presets") === g))
    : [];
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
      {picker&&!exporting&&<>
        <div className="rule-facet mechanics-search">
          <Field name="Find mechanics"><input type="search" aria-label="Find mechanics" placeholder="Find a mechanic"
            value={search} onChange={event=>{setSearch(event.target.value);setPresetName("");}}/></Field>
          <Choice name="Mechanic group" value={group} choose={value=>{setGroup(value);setPresetName("");}}
            options={[...mechanicGroups]} blank="All mechanics"/>
        </div>
        {availableGroups.length > 1 && <div className="mechanics-pills" role="group" aria-label="Mechanic categories">
          <button type="button" className={"mechanics-pill" + (!group ? " on" : "")}
            aria-pressed={!group} onClick={()=>{setGroup("");setPresetName("");}}>
            All <small>{all.length}</small>
          </button>
          {availableGroups.map(g => {
            const count = all.filter(item => (item.mechanicGroup ?? "My presets") === g).length;
            return <button key={g} type="button" className={"mechanics-pill" + (group === g ? " on" : "")}
              aria-pressed={group === g} onClick={()=>{setGroup(g);setPresetName("");}}>
              {g} <small>{count}</small>
            </button>;
          })}
        </div>}
      </>}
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
        <div className="rule-split mechanics-split">
          <aside className={picker ? "rule-list mechanics-deck" : "rule-list tpl-deck"}>
            {visible.map((t, i) => {
              const active = isMechanicActive(t);
              return (
                <button key={t.id + i} className={template?.id === t.id ? "on" : ""} onClick={() => select(t)}>
                  {picker ? (
                    <>
                      <span>
                        <strong>{t.name}</strong>
                        <span className="mechanics-card-top">
                          <small>{t.mechanicGroup ?? "My presets"}</small>
                          {active && <span className="mechanics-led">Active</span>}
                        </span>
                      </span>
                      {t.description && <small className="mechanics-card-desc">{t.description}</small>}
                    </>
                  ) : (
                    <>
                      <span className="tpl-card-head">
                        <strong>{t.name}</strong>
                        <Icon name="layers" size={13} />
                      </span>
                      <span className="tpl-card-badges">
                        <span className="rs-badge muted">{(t.bindings?.length ?? 0)} inputs</span>
                        {!!t.rules?.length && <span className="rs-badge">{t.rules.length} {t.rules.length === 1 ? "rule" : "rules"}</span>}
                      </span>
                      {t.description && <small className="mechanics-card-desc">{t.description}</small>}
                    </>
                  )}
                </button>
              );
            })}
          </aside>
          <section className="rule-detail mechanics-inspector">
            {template ? (
              <div className="mechanics-inspector-inner">
                <div className="mechanics-inspector-head">
                  <h2>{template.name}</h2>
                  {picker && isMechanicActive(template) && <span className="mechanics-led">Active</span>}
                  {!picker && <span className="rs-badge">{(template.rules?.length ?? 0)} rules</span>}
                </div>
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
                {!!(template.bindings?.length) && (
                  <div className="mechanics-bindings-grid">
                    {(template.bindings ?? []).map((b) => {
                      const wide = !["room", "decimal", "number", "text"].includes(b.kind);
                      return (
                        <div key={b.id} className={wide ? "mechanics-binding-wide" : undefined}>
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
                      );
                    })}
                  </div>
                )}
                {art&&slots.map(slot=><MechanicGraphic key={template.id+"/"+slot.id} access={art} slot={slot}
                  name={template.name} value={artwork[slot.id]} footprint={choices}
                  builtIn={native?{kind:native.id,values:choices}:undefined}
                  choose={file=>chooseGraphic(slot.id,file)}/>)}
                {!!template.rules?.length && (
                  <div className="tpl-rule-list">
                    <span className="rs-eyebrow">Included rules ({template.rules.length})</span>
                    {template.rules.map((r) => (
                      <div key={r.id} className="tpl-rule-card">
                        <strong>{r.name}</strong>
                        <small>{ruleSummary(r)}</small>
                      </div>
                    ))}
                  </div>
                )}
                <div className="mechanics-apply-row">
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
                </div>
                {picker&&native&&<TaskDisclosure scope="mechanics" name="Save settings as preset">
                  <Field name="Preset name"><input value={presetName} onChange={event=>setPresetName(event.target.value)}/></Field>
                  <button type="button" disabled={!presetName.trim()||busy} onClick={()=>void task(async()=>{
                    storePreset({id:uid(native.id+"-preset",all.map(item=>item.id)),name:presetName.trim(),
                      nativePreset:native.id,description:native.description,setup:native.setup,graphics:artwork,bindings:native.bindings.map(field=>({
                        ...field,defaultValue:choices[field.id] as Binding["defaultValue"],
                      }))});
                  })}>Save preset</button>
                </TaskDisclosure>}
              </div>
            ) : (
              <p className="empty">{picker?"No compatible mechanics match this search.":"Import a rule template to bind it to this project."}</p>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
