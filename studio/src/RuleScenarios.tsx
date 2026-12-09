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
    <div className="rule-trace-details ta-trace-details">
      <div className="rule-chips ta-trace-chips">
        {record.room && <span className="ta-pill">{record.room}</span>}
        {record.source &&
          (open ? (
            <button onClick={() => open({ ...record, ruleId: undefined })}>
              {record.source}
              <Icon name="map" size={12} />
            </button>
          ) : (
            <span className="ta-pill">{record.source}</span>
          ))}
        {record.status && <span className="ta-pill is-accent">{record.status}</span>}
        {record.ruleId && open && (
          <button onClick={() => open(record)}>
            {record.ruleName ?? record.ruleId}
            <Icon name="arrow" size={12} />
          </button>
        )}
      </div>
      {record.data && Object.keys(record.data).length > 0 && (
        <dl className="ta-trace-kv">
          {Object.entries(record.data).map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{textOf(v)}</dd>
            </div>
          ))}
        </dl>
      )}
      {!!record.conditions?.length && (
        <div className="ta-trace-section">
          <h4>Condition evaluations</h4>
          {record.conditions.map((c, i) => (
            <div key={i} className={`ta-cond-row ${c.passed ? "rule-pass is-pass" : "rule-fail is-fail"}`}>
              <div className="ta-cond-head">
                <span className={`ta-status-pill ${c.passed ? "is-pass" : "is-fail"}`}>
                  {c.passed ? "Passed" : "Failed"}
                </span>
                <b>{textOf(c.path)}</b>
              </div>
              <p>
                Observed <code>{textOf(c.actual)}</code> · expected <code>{textOf(c.expected)}</code>
              </p>
            </div>
          ))}
        </div>
      )}
      {!!record.actions?.length && (
        <div className="ta-trace-section">
          <h4>Actions</h4>
          {record.actions.map((a, i) => (
            <div key={i} className="ta-action-row">
              <b>
                {textOf(a.type)} {textOf(a.target)}
              </b>
              <p>
                <code>{textOf(a.before)}</code> → <code>{textOf(a.after)}</code>
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
export function ScenarioResults({ results, open }: { results: ScenarioResult[]; open?: (t: Trace) => void }) {
  const passedCount = results.filter((r) => r.passed).length;
  const failedCount = results.length - passedCount;
  return (
    <div className="rule-results ta-results">
      <div className="ta-results-summary">
        <span className="ta-status-pill is-pass">{passedCount} passed</span>
        {failedCount > 0 && <span className="ta-status-pill is-fail">{failedCount} failed</span>}
      </div>
      {[...results].sort((a,b)=>Number(a.passed)-Number(b.passed)).map((r) => (
        <details key={r.id} open={!r.passed} className={`ta-result-card ${r.passed ? "is-pass" : "is-fail"}`}>
          <summary className={r.passed ? "rule-pass" : "rule-fail"}>
            <span className={`ta-status-pill ${r.passed ? "is-pass" : "is-fail"}`}>
              {r.passed ? "Passed" : "Failed"}
            </span>
            <span className="ta-result-name">{r.name ?? r.id}</span>
          </summary>
          <div className="ta-result-body">
            {r.error && <p role="alert" className="ta-result-alert">{r.error}</p>}
            {r.steps?.map((s, i) => (
              <div className={`ta-result-step ${s.passed === false ? "rule-fail is-fail" : "quiet"}`} key={i}>
                {i + 1}.{" "}
                {Object.entries(s)
                  .map(([k, v]) => k + " " + textOf(v))
                  .join(" · ")}
              </div>
            ))}
            {r.trace?.length > 0 && (
              <details className="ta-result-trace">
                <summary>Evaluation trace ({r.trace.length})</summary>
                {r.trace.map((t, i) => (
                  <details key={i} className="ta-trace-item">
                    <summary>
                      Tick {t.tick} · {t.event} {t.ruleName ?? t.ruleId ?? ""}
                    </summary>
                    <TraceDetails record={t} open={open} />
                  </details>
                ))}
              </details>
            )}
          </div>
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
    <div className="rule-wide ta-scenarios-workspace">
      <div className="rule-toolbar ta-scenarios-bar">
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
      <div className="rule-split ta-scenarios-split">
        <aside className="rule-list ta-scenario-deck">
          {scenarios.map((s) => (
            <button
              className={selected?.id === s.id ? "on" : ""}
              key={s.id}
              onClick={() => setSelection(s.id)}
            >
              <Icon name="check" size={14} />
              <span className="ta-scenario-card-body">
                <strong className="ta-scenario-card-title">{s.name}</strong>
                <small>{ctx.docs[s.room]?.name ?? s.room}</small>
                <span className="ta-scenario-card-meta">
                  <span className="ta-pill">
                    {s.when.length} {s.when.length === 1 ? "step" : "steps"}
                  </span>
                  <span className="ta-pill">
                    {s.then.length} {s.then.length === 1 ? "check" : "checks"}
                  </span>
                </span>
              </span>
            </button>
          ))}
        </aside>
        <div className="rule-detail ta-drafting-surface">
          <div className="ta-detail-stack">
            {selected ? (
              <>
                <section className="ta-card ta-accent-top">
                  <div className="rule-toolbar ta-scenario-head">
                    <div className="ta-scenario-heading">
                      <span className="ta-eyebrow">Scenario</span>
                      <h3>{selected.name}</h3>
                      <div className="ta-scenario-card-meta">
                        <span className="ta-pill">{ctx.docs[selected.room]?.name ?? selected.room}</span>
                        <span className="ta-pill">
                          {selected.when.length} {selected.when.length === 1 ? "step" : "steps"}
                        </span>
                        <span className="ta-pill">
                          {selected.then.length} {selected.then.length === 1 ? "assertion" : "assertions"}
                        </span>
                      </div>
                    </div>
                    <button className="primary" disabled={busy} onClick={() => run(true)}>
                      <Icon name="play" size={13} />
                      Run scenario
                    </button>
                  </div>
                </section>
                <TaskDisclosure scope="classic.playtest.scenarios" name="Edit scenario">
                  <div className="ta-disclosure-stack">
                    <section className="ta-card">
                      <div className="rule-toolbar ta-identity-row">
                        <Field name="Scenario name">
                          <input
                            aria-label="Scenario name"
                            ref={nameInput}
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
                    </section>

                    <section className="ta-card">
                      <div className="ta-card-head">
                        <div>
                          <span className="ta-eyebrow">01 · Setup</span>
                          <h3>Given</h3>
                        </div>
                      </div>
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
                      <details className="ta-sub-disclosure">
                        <summary>Custom action test doubles</summary>
                        <JsonObject
                          name="Action test doubles (JSON)"
                          value={(selected.doubles ?? {}) as Record<string, unknown>}
                          change={(doubles) => update({ ...selected, doubles })}
                        />
                      </details>
                    </section>

                    <section className="ta-card">
                      <div className="ta-card-head">
                        <div>
                          <span className="ta-eyebrow">02 · Sequence</span>
                          <h3>When</h3>
                        </div>
                        <span className="ta-pill">
                          {selected.when.length} {selected.when.length === 1 ? "step" : "steps"}
                        </span>
                      </div>
                      {selected.when.map((s, i) => (
                        <div className="rule-box ta-step-card" key={i}>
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
                      <div className="ta-card-footer">
                        <button
                          onClick={() =>
                            update({ ...selected, when: [...selected.when, { event: "pickup.collected" }] })
                          }
                        >
                          Add step
                        </button>
                      </div>
                    </section>

                    <section className="ta-card">
                      <div className="ta-card-head">
                        <div>
                          <span className="ta-eyebrow">03 · Expectations</span>
                          <h3>Then</h3>
                        </div>
                        <span className="ta-pill">
                          {selected.then.length} {selected.then.length === 1 ? "assertion" : "assertions"}
                        </span>
                      </div>
                      {selected.then.map((c, i) => (
                        <div className="rule-box ta-step-card" key={i}>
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
                      <div className="ta-card-footer">
                        <button
                          onClick={() =>
                            update({ ...selected, then: [...selected.then, blankCondition(ctx.book, lastEvent)] })
                          }
                        >
                          Add assertion
                        </button>
                      </div>
                    </section>
                  </div>
                </TaskDisclosure>
              </>
            ) : (
              <section className="ta-card">
                <p className="empty">Add a scenario to test a rule against an event sequence.</p>
              </section>
            )}
            {issue && (
              <p role="alert" className="warning">
                {issue}
              </p>
            )}
            {results.length > 0 && (
              <section className="ta-card">
                <div className="ta-card-head">
                  <div>
                    <span className="ta-eyebrow">Verification</span>
                    <h3>Scenario results</h3>
                  </div>
                </div>
                <ScenarioResults results={results} open={open} />
              </section>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
