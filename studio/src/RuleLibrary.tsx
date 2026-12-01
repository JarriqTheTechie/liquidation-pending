import { PurposeTabs } from "./WorkflowShell";
import {TaskDisclosure} from "./TaskDisclosure";
import { RuleDeclarations } from "./RuleDeclarations";
import { RemoveStoryRecord, type StoryUse } from "./StoryRemoval";
import { useState } from "react";
import { clone, errorText, invoke, uid } from "./data";
import { Icon } from "./Icon";
import { Choice, Field, JsonObject, ObjectPicker, Typed, type Context } from "./RuleFields";
import {
  displayId,
  namesUsed,
  objectReferences,
  ruleSummary,
  textOf,
  type CatalogEvent,
  type RuleDocument,
  type RuleDraft,
  type RuleTemplate,
  type Variable,
} from "./ruleData";

export function EventCatalog({ catalog, add, templates }: { catalog: CatalogEvent[]; add: (e: string) => void; templates:()=>void }) {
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
export function RuleTemplates({
  ctx,
  draft,
  templates,
  insert,
  notify,
}: {
  ctx: Context;
  draft: RuleDraft;
  templates: RuleTemplate[];
  insert: (v: Insert) => void;
  notify: (v: string) => void;
}) {
  const [imported, setImported] = useState<RuleTemplate[]>([]),
    all = [...templates.filter((t) => !imported.some((i) => i.id === t.id)), ...imported],
    [id, setId] = useState(all[0]?.id ?? ""),
    template = all.find((t) => t.id === id) ?? all[0];
  const [bindings, setBindings] = useState<Record<string, unknown>>({}),
    [prefix, setPrefix] = useState(""),
    [issue, setIssue] = useState(""),
    [exporting, setExporting] = useState(false),
    [chosen, setChosen] = useState<string[]>([]),
    [name, setName] = useState(""),
    [busy, setBusy] = useState(false);
  function select(t: RuleTemplate) {
    setId(t.id);
    setBindings({});
    setPrefix("");
    setIssue("");
  }
  function bind(k: string, v: unknown) {
    setBindings({ ...bindings, [k]: v });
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
        <h2>Rule templates</h2>
        <button
          disabled={busy}
          onClick={() =>
            task(async () => {
              const data = await invoke<RuleTemplate | null>("importRuleTemplate");
              if (data) {
                setImported((old) => [...old.filter((t) => t.id !== data.id), data]);
                select(data);
              }
            })
          }
        >
          Import template
        </button>
        <button disabled={!draft.rules.rules.length} onClick={() => setExporting(!exporting)}>
          Export rules as template
        </button>
      </div>
      {issue && (
        <p role="alert" className="warning">
          {issue}
        </p>
      )}
      {exporting ? (
        <div className="rule-detail">
          <h3>Export template</h3>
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
              Choose template file
            </button>
          </div>
        </div>
      ) : (
        <div className="rule-split">
          <aside className="rule-list">
            {all.map((t, i) => (
              <button key={t.id + i} className={template?.id === t.id ? "on" : ""} onClick={() => select(t)}>
                <Icon name="layers" />
                <span>
                  {t.name}
                  <small>{t.bindings?.length ?? 0} inputs</small>
                </span>
              </button>
            ))}
          </aside>
          <section className="rule-detail">
            {template ? (
              <>
                <h2>{template.name}</h2>
                <p className="quiet">{template.description}</p>
                <Field name="Instance prefix">
                  <input
                    placeholder={template.id}
                    value={prefix}
                    onChange={(e) => setPrefix(e.target.value)}
                  />
                </Field>
                {(template.bindings ?? []).map((b) => (
                  <div key={b.id}>
                    {b.kind === "room" ? (
                      <Choice
                        name={b.label}
                        value={String(bindings[b.id] ?? "")}
                        choose={(v) => bind(b.id, v)}
                        options={Object.values(ctx.docs).map((d) => ({ value: d.id, label: d.name }))}
                        blank="Choose room…"
                      />
                    ) : b.kind === "number" || b.kind === "text" ? (
                      <Typed
                        name={b.label}
                        type={b.kind}
                        value={(bindings[b.id] as string | number) ?? ""}
                        change={(v) => bind(b.id, v)}
                      />
                    ) : (
                      <ObjectPicker
                        ctx={ctx}
                        name={b.label}
                        multiple={b.kind === "objects"}
                        kind={["object", "objects"].includes(b.kind) ? undefined : b.kind}
                        values={
                          Array.isArray(bindings[b.id])
                            ? (bindings[b.id] as string[])
                            : bindings[b.id]
                              ? [String(bindings[b.id])]
                              : []
                        }
                        change={(v) => bind(b.id, b.kind === "objects" ? v : (v[0] ?? ""))}
                      />
                    )}
                  </div>
                ))}
                <h3>Included rules</h3>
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
                        bindings[b.id] === undefined ||
                        bindings[b.id] === "" ||
                        (Array.isArray(bindings[b.id]) && !(bindings[b.id] as unknown[]).length),
                    )
                  }
                  onClick={() =>
                    task(async () => {
                      const part = await invoke<Insert>("instantiateRuleTemplate", {
                        template,
                        bindings,
                        prefix: prefix.trim() || template.id,
                      });
                      insert(part);
                    })
                  }
                >
                  Insert template
                </button>
              </>
            ) : (
              <p className="empty">Import a rule template to bind it to this project.</p>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
