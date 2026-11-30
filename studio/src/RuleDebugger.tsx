import { useEffect, useRef, useState } from "react";
import { errorText, invoke, uid } from "./data";
import { Icon } from "./Icon";
import { Choice, Field, type Context } from "./RuleFields";
import { TraceDetails } from "./RuleScenarios";
import { textOf, type RuleDraft, type Scenario, type Trace } from "./ruleData";
import { capturedScenario, type DebugEntry as Entry } from "./ruleCapture";
interface DebugState {
  session: string | null;
  live: boolean;
  paused: boolean;
  entries: Entry[];
  serial: number;
  state: Record<string, unknown>;
}
export function RuleDebugger({
  ctx,
  draft,
  room,
  save,
  open,
  capture,
  visible,
  notify, setPlaying,
}: {
  ctx: Context;
  draft: RuleDraft;
  room: string;
  save: () => Promise<void>;
  open: (t: Trace) => void;
  capture: (s: Scenario) => void;
  visible: boolean;
  setPlaying:(value:boolean)=>void;
  notify: (s: string) => void;
}) {
  const [entries, setEntries] = useState<Entry[]>([]),
    [status, setStatus] = useState({ live: false, paused: false }),
    [selected, select] = useState<number>(-1);
  const [breaks, setBreaks] = useState<string[]>([]),
    [search, setSearch] = useState(""),
    [issue, setIssue] = useState(""),
    [waiting, setWaiting] = useState(false),
    [expl, setExpl] = useState(""),
    [watches, setWatches] = useState<string[]>([]);
  const [watchState, setWatchState] = useState<Record<string, unknown>>({});
  const position = useRef({ session: null as string | null, serial: 0 });
  useEffect(() => {
    if (!visible) return;
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    async function fetchState() {
      try {
        const r = await invoke<DebugState>("ruleDebugState", {
          after: position.current.serial,
          session: position.current.session,
        });
        if (disposed) return;
        if (r.session !== position.current.session) {
          if (position.current.session !== null) {
            setEntries([]);
            select(-1);
            setWatchState({});
          }
          position.current = { session: r.session, serial: 0 };
        }
        const batch = (r.entries ?? []).filter((e) => e.serial > position.current.serial);
        if (batch.length) {
          setEntries((prior) => [...prior, ...batch].slice(-1500));
          const last = [...batch].reverse().find((e) => e.state);
          if (last?.state) setWatchState(last.state);
        }
        if (r.state) setWatchState(r.state);
        position.current = {
          session: r.session,
          serial: r.serial ?? batch.at(-1)?.serial ?? position.current.serial,
        };
        setStatus({ live: r.live, paused: r.paused });
      } catch (e) {
        if (!disposed) setIssue(errorText(e));
      }
      if (!disposed) timer = setTimeout(fetchState, 400);
    }
    void fetchState();
    return () => {
      disposed = true;
      clearTimeout(timer);
    };
  }, [visible]);
  const traced = entries.filter((e) => e.record),
    shown = traced.filter((e) =>
      Object.values(e.record!)
        .filter((v) => typeof v === "string")
        .join(" ")
        .toLowerCase()
        .includes(search.toLowerCase()),
    );
  const row = traced.find((e) => e.serial === selected) ?? shown.at(-1);
  const t = row?.record;
  async function guard(fn: () => Promise<void>) {
    setWaiting(true);
    setIssue("");
    try {
      await fn();
    } catch (e) {
      setIssue(errorText(e));
    } finally {
      setWaiting(false);
    }
  }
  const command = (s: string, ids?: string[]) =>
    guard(async () => {
      await invoke("ruleDebugCommand", { command: s, ids, session: position.current.session });
    });
  function breakpoint(ids: string[]) {
    setBreaks(ids);
    if (status.live) void command("breakpoints", ids);
  }
  function captureTrace() {
    if (!t?.event || !row) return;
    try {
      const id = uid(
        "trace-scenario",
        draft.scenarios.map((s) => s.id),
      );
      capture(capturedScenario(entries, row, id, room));
    } catch (e) {
      setIssue(errorText(e));
    }
  }
  const watchPaths = [
    ...new Set([
      ...Object.entries(watchState).flatMap(([k, v]) =>
        v && typeof v === "object" && !Array.isArray(v) ? Object.keys(v).map((key) => k + "." + key) : [k],
      ),
      ...draft.rules.variables.map((v) => "variables." + v.id),
    ]),
  ];
  return (
    <div className="rule-wide">
      <div className="rule-toolbar">
        <h2>Playtest debugger</h2>
        <span className={"rule-status " + (status.live ? "on" : "")}>
          {status.live ? (status.paused ? "Paused" : "Running") : "Stopped"}
        </span>
        <span className="grow" />
        {status.live ? (
          <>
            <button disabled={waiting} onClick={() => command(status.paused ? "resume" : "pause")}>
              {status.paused ? "Resume" : "Pause"}
            </button>
            <button disabled={waiting || !status.paused} onClick={() => command("stepRule")}>
              Step rule
            </button>
            <button disabled={waiting || !status.paused} onClick={() => command("stepTick")}>
              Step tick
            </button>
            <button
              disabled={waiting}
              onClick={() =>
                guard(async () => {
                  await invoke("stopPlay");
                  setPlaying(false);
                })
              }
            >
              Stop debug playtest
            </button>
          </>
        ) : (
          <button
            className="primary"
            disabled={waiting}
            onClick={() =>
              guard(async () => {
                await save();
                await invoke("play", { level: room, debug: true, breakpoints: breaks });
                setPlaying(true);
                notify("Debug playtest started.");
              })
            }
          >
            <Icon name="play" />
            Debug playtest
          </button>
        )}
      </div>
      {issue && (
        <p role="alert" className="warning">
          {issue}
        </p>
      )}
      <div className="rule-debug-grid">
        <section className="rule-scroll">
          <h3>Timeline</h3>
          <Field name="Filter trace">
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Event, room, source or rule"
            />
          </Field>
          <div className="trace-list">
            {[...shown]
              .reverse()
              .slice(0, 250)
              .map((e) => (
                <button
                  className={e.serial === row?.serial ? "on" : ""}
                  key={e.serial}
                  onClick={() => {
                    select(e.serial);
                    setExpl("");
                  }}
                >
                  <span>{e.record?.tick ?? "–"}</span>
                  <b>{e.record?.event}</b>
                  <small>{e.record?.ruleName ?? e.record?.ruleId ?? e.record?.status}</small>
                </button>
              ))}
          </div>
          {!shown.length && (
            <p className="empty">Start a debug playtest to record native events and rule evaluations.</p>
          )}
        </section>
        <section className="rule-scroll">
          <h3>Trace inspector</h3>
          {t ? (
            <>
              <h4>{t.event}</h4>
              <TraceDetails record={t} open={open} />
              <div className="rule-toolbar">
                <button onClick={captureTrace}>Create scenario from event</button>
                <button
                  disabled={waiting}
                  onClick={() =>
                    guard(async () => {
                      const r = await invoke<{ text: string }>("explainRuleTrace", {
                        ruleId: t.ruleId,
                        trace: t,
                      });
                      setExpl(r.text);
                    })
                  }
                >
                  <Icon name="sparks" size={13} />
                  Explain trace
                </button>
              </div>
              {expl && <p className="rule-explanation">{expl}</p>}
            </>
          ) : (
            <p className="empty">Select an event in the timeline.</p>
          )}
          <details className="classic-debug-tools"><summary>Breakpoints ({breaks.length})</summary>
          <Choice
            name="Add breakpoint"
            value=""
            blank="Choose a rule…"
            options={draft.rules.rules
              .filter((r) => !breaks.includes(r.id))
              .map((r) => ({ value: r.id, label: r.name }))}
            choose={(id) => id && breakpoint([...breaks, id])}
          />
          <div className="rule-chips">
            {breaks.map((id) => (
              <button key={id} onClick={() => breakpoint(breaks.filter((v) => v !== id))}>
                {draft.rules.rules.find((r) => r.id === id)?.name ?? id}
                <Icon name="close" size={11} />
              </button>
            ))}
          </div>
          </details><details className="classic-debug-tools"><summary>Watches ({watches.length})</summary>
          <Choice
            name="Add watch"
            value=""
            blank="Choose a value…"
            options={watchPaths.filter((p) => !watches.includes(p))}
            choose={(p) => p && setWatches([...watches, p])}
          />
          {watches.map((w) => {
            const [type, ...key] = w.split(".");
            const source = watchState[type];
            const val =
              key.length && source && typeof source === "object"
                ? (source as Record<string, unknown>)[key.join(".")]
                : source;
            return (
              <div className="rule-toolbar" key={w}>
                <b>{w}</b>
                <code>{val === undefined ? "Waiting for state" : textOf(val)}</code>
                <button
                  aria-label={"Remove watch " + w}
                  onClick={() => setWatches(watches.filter((v) => v !== w))}
                >
                  <Icon name="close" size={11} />
                </button>
              </div>
            );
          })}
          </details>
        </section>
      </div>
    </div>
  );
}
