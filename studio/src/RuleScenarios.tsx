import { useLayoutEffect, useRef, useState } from "react";
import { clone, errorText, invoke, uid } from "./data";
import { Icon } from "./Icon";
import {TaskDisclosure,revealControl} from "./TaskDisclosure";
import {
  Choice,
  ConditionEditor,
  Field,
  ItemTools,
  JsonObject,
  ObjectPicker,
  PayloadFields,
  moved,
  type Context,
} from "./RuleFields";
import {
  blankCondition,
  textOf,
  type EventStep,
  type RuleDraft,
  type Scenario,
  type ScenarioResult,
  type Trace,
} from "./ruleData";

export function TraceDetails({ record, open }: { record: Trace; open?: (r: Trace) => void }) {
  return (
    <div className="rule-trace-details">
      <div className="rule-chips">
        {record.room && <span>{record.room}</span>}
        {record.source &&
          (open ? (
            <button onClick={() => open({ ...record, ruleId: undefined })}>
              {record.source}
              <Icon name="map" size={12} />
            </button>
          ) : (
            <span>{record.source}</span>
          ))}
        {record.status && <span>{record.status}</span>}
        {record.ruleId && open && (
          <button onClick={() => open(record)}>
            {record.ruleName ?? record.ruleId}
            <Icon name="arrow" size={12} />
          </button>
        )}
      </div>
      {record.data && Object.keys(record.data).length > 0 && (
        <dl>
          {Object.entries(record.data).map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{textOf(v)}</dd>
            </div>
          ))}
        </dl>
      )}
      {!!record.conditions?.length && (
        <>
          <h4>Condition evaluations</h4>
          {record.conditions.map((c, i) => (
            <div key={i} className={c.passed ? "rule-pass" : "rule-fail"}>
              <b>
                {c.passed ? "Passed" : "Failed"} · {textOf(c.path)}
              </b>
              <p>
                Observed {textOf(c.actual)} · expected {textOf(c.expected)}
              </p>
            </div>
          ))}
        </>
      )}
      {!!record.actions?.length && (
        <>
          <h4>Actions</h4>
          {record.actions.map((a, i) => (
            <div key={i}>
              <b>
                {textOf(a.type)} {textOf(a.target)}
              </b>
              <p>
                {textOf(a.before)} → {textOf(a.after)}
              </p>
            </div>
          ))}
        </>
      )}
    </div>
  );
}
export function ScenarioResults({ results, open }: { results: ScenarioResult[]; open?: (t: Trace) => void }) {
  return (
    <div className="rule-results">
      {[...results].sort((a,b)=>Number(a.passed)-Number(b.passed)).map((r) => (
        <details key={r.id} open={!r.passed}>
          <summary className={r.passed ? "rule-pass" : "rule-fail"}>
            {r.passed ? "Passed" : "Failed"} · {r.name ?? r.id}
          </summary>
          {r.error && <p role="alert">{r.error}</p>}
          {r.steps?.map((s, i) => (
            <div className={s.passed === false ? "rule-fail" : "quiet"} key={i}>
              {i + 1}.{" "}
              {Object.entries(s)
                .map(([k, v]) => k + " " + textOf(v))
                .join(" · ")}
            </div>
          ))}
          {r.trace?.length > 0 && (
            <details>
              <summary>Evaluation trace ({r.trace.length})</summary>
              {r.trace.map((t, i) => (
                <details key={i}>
                  <summary>
                    Tick {t.tick} · {t.event} {t.ruleName ?? t.ruleId ?? ""}
                  </summary>
                  <TraceDetails record={t} open={open} />
                </details>
              ))}
            </details>
          )}
        </details>
      ))}
    </div>
  );
}
function Step({ s, ctx, change }: { s: EventStep; ctx: Context; change: (s: EventStep) => void }) {
  const e = ctx.catalog.find((e) => e.id === s.event);
  return (
    <>
      <Choice
        name="Step kind"
        value={s.enterRoom !== undefined ? "enterRoom" : s.ticks !== undefined ? "ticks" : "event"}
        options={[
          { value: "event", label: "Emit event" },
          { value: "ticks", label: "Advance ticks" },
          { value: "enterRoom", label: "Enter room" },
        ]}
        choose={(k) =>
          change(
            k === "ticks"
              ? { ticks: 1 }
              : k === "enterRoom"
                ? { enterRoom: Object.keys(ctx.docs)[0] }
                : { event: "pickup.collected" },
          )
        }
      />
      {s.enterRoom !== undefined ? (
        <Choice
          name="Room to enter"
          value={s.enterRoom}
          options={Object.values(ctx.docs).map((d) => ({ value: d.id, label: d.name }))}
          choose={(enterRoom) => change({ enterRoom })}
        />
      ) : s.ticks !== undefined ? (
        <Field name="Elapsed ticks">
          <input
            type="number"
            min={0}
            step={1}
            value={s.ticks}
            onChange={(e) => change({ ticks: e.target.valueAsNumber || 0 })}
          />
        </Field>
      ) : (
        <>
          <Choice
            name="Scenario event"
            value={s.event ?? ""}
            options={ctx.catalog.filter((e) => e.available).map((e) => ({ value: e.id, label: e.label }))}
            choose={(event) => change({ ...s, event, data: {} })}
          />
          <Choice
            name="Event room"
            value={s.room ?? ""}
            options={Object.values(ctx.docs).map((d) => ({ value: d.id, label: d.name }))}
            blank="Starting room"
            choose={(room) => change({ ...s, room: room || undefined })}
          />
          <ObjectPicker
            ctx={ctx}
            name="Scenario source"
            values={s.source ? [s.source] : []}
            change={(v) => change({ ...s, source: v[0] || undefined })}
          />
          <PayloadFields
            ctx={ctx}
            fields={e?.payload ?? {}}
            values={s.data ?? {}}
            name="Add event value"
            change={(data) => change({ ...s, data })}
          />
        </>
      )}
    </>
  );
}
export function Scenarios({
  draft,
  ctx,
  change,
  ai,
  open,
  selection,
  setSelection,
}: {
  draft: RuleDraft;
  ctx: Context;
  change: (s: Scenario[]) => void;
  ai: (sel: string) => void;
  open: (t: Trace) => void;
  selection: string;
  setSelection: (s: string) => void;
}) {
  const scenarios = draft.scenarios,
    selected = scenarios.find((s) => s.id === selection) ?? scenarios[0];
  const lastEvent=selected?.when.filter(step=>step.event).at(-1)?.event;
  const nameInput=useRef<HTMLInputElement>(null);
  const focusNewScenario=useRef("");
  useLayoutEffect(()=>{
    if(selected && focusNewScenario.current===selected.id){
      focusNewScenario.current="";
      revealControl(nameInput.current);
    }
  },[selected?.id]);
  const [results, setResults] = useState<ScenarioResult[]>([]),
    [busy, setBusy] = useState(false),
    [issue, setIssue] = useState("");
  function update(s: Scenario) {
    change(scenarios.map((x) => (x.id === s.id ? s : x)));
    setResults([]);
  }
  function add(copy = false) {
    const id = uid(
      "scenario",
      scenarios.map((s) => s.id),
    );
    const s: Scenario =
      copy && selected
        ? { ...clone(selected), id, name: selected.name + " copy" }
        : { id, name: "New scenario", room: Object.keys(ctx.docs)[0], given: {}, when: [], then: [] };
    focusNewScenario.current=s.id;
    change([...scenarios, s]);
    setSelection(s.id);
    setResults([]);
  }
  async function run(only: boolean) {
    setBusy(true);
    setIssue("");
    try {
      const r = await invoke<{ results: ScenarioResult[] }>("runRuleScenarios", {
        ...draft,documents:ctx.docs,rigs:ctx.rigs,
        ...(only ? { ids: [selected.id] } : {}),
      });
      setResults(r.results);
    } catch (e) {
      setIssue(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="rule-wide">
      <div className="rule-toolbar">
        <h2>Scenarios</h2>
        <button onClick={() => add()}>New scenario</button>
        <button onClick={() => ai("Generate test scenarios for " + (selected?.name ?? "the project"))}>
          <Icon name="sparks" size={14} />
          Generate scenarios
        </button>
        <span className="grow" />
        <button disabled={busy || !scenarios.length} onClick={() => run(false)}>
          Run all scenarios
        </button>
      </div>
      <div className="rule-split">
        <aside className="rule-list">
          {scenarios.map((s) => (
            <button
              className={selected?.id === s.id ? "on" : ""}
              key={s.id}
              onClick={() => setSelection(s.id)}
            >
              <Icon name="check" />
              <span>
                {s.name}
                <small>{ctx.docs[s.room]?.name ?? s.room}</small>
              </span>
            </button>
          ))}
        </aside>
        <div className="rule-detail">
          {selected ? (
            <>
              <div className="rule-toolbar">
                <h3>{selected.name}</h3>
                <span className="grow"/>
                <button className="primary" disabled={busy} onClick={() => run(true)}>
                  Run scenario
                </button>
              </div>
              <TaskDisclosure scope="classic.playtest.scenarios" name="Edit scenario">
              <div className="rule-toolbar">
                <Field name="Scenario name">
                  <input
                    aria-label="Scenario name" ref={nameInput}
                    value={selected.name}
                    onChange={(e) => update({ ...selected, name: e.target.value })}
                  />
                </Field>
                <button onClick={() => add(true)}>Duplicate</button>
                <button
                  title="Delete scenario"
                  aria-label="Delete scenario"
                  onClick={() => {
                    change(scenarios.filter((s) => s.id !== selected.id));
                    setResults([]);
                  }}
                >
                  <Icon name="trash" />
                </button>
              </div>
              <h3>Given</h3>
              <Choice
                name="Starting room"
                value={selected.room}
                options={Object.values(ctx.docs).map((d) => ({ value: d.id, label: d.name }))}
                choose={(room) => update({ ...selected, room })}
              />
              <JsonObject
                key={selected.id}
                name="Starting state (JSON)"
                value={selected.given ?? {}}
                change={(given) => update({ ...selected, given })}
              />
              <details>
                <summary>Custom action test doubles</summary>
                <JsonObject
                  name="Action test doubles (JSON)"
                  value={(selected.doubles ?? {}) as Record<string, unknown>}
                  change={(doubles) => update({ ...selected, doubles })}
                />
              </details>
              <h3>When</h3>
              {selected.when.map((s, i) => (
                <div className="rule-box" key={i}>
                  <ItemTools
                    label="scenario step"
                    index={i}
                    count={selected.when.length}
                    move={(j) => update({ ...selected, when: moved(selected.when, i, j) })}
                    remove={() => update({ ...selected, when: selected.when.filter((_, j) => i !== j) })}
                  />
                  <Step
                    ctx={ctx}
                    s={s}
                    change={(next) =>
                      update({ ...selected, when: selected.when.map((old, j) => (j === i ? next : old)) })
                    }
                  />
                </div>
              ))}
              <button
                onClick={() =>
                  update({ ...selected, when: [...selected.when, { event: "pickup.collected" }] })
                }
              >
                Add step
              </button>
              <h3>Then</h3>
              {selected.then.map((c, i) => (
                <div className="rule-box" key={i}>
                  <ItemTools
                    label="assertion"
                    index={i}
                    count={selected.then.length}
                    move={(j) => update({ ...selected, then: moved(selected.then, i, j) })}
                    remove={() => update({ ...selected, then: selected.then.filter((_, j) => i !== j) })}
                  />
                  <ConditionEditor
                    ctx={ctx}
                    event={lastEvent}
                    condition={c}
                    change={(v) =>
                      update({ ...selected, then: selected.then.map((old, j) => (i === j ? v : old)) })
                    }
                  />
                </div>
              ))}
              <button onClick={() => update({ ...selected, then: [...selected.then, blankCondition(ctx.book,lastEvent)] })}>
                Add assertion
              </button>
              </TaskDisclosure>
            </>
          ) : (
            <p className="empty">Add a scenario to test a rule against an event sequence.</p>
          )}
          {issue && (
            <p role="alert" className="warning">
              {issue}
            </p>
          )}
          {results.length > 0 && (
            <>
              <h3>Scenario results</h3>
              <ScenarioResults results={results} open={open} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
