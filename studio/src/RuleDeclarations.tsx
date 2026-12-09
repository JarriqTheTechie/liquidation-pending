import { useState } from "react";
import { Icon } from "./Icon";
import { Choice, Field, type Context } from "./RuleFields";
import { displayId, type RuleDocument } from "./ruleData";

const STATE_CATEGORIES = [
  { value: "objective", label: "Objectives", hint: "Quest or stage milestones updated by rules." },
  { value: "timer", label: "Timers", hint: "Countdowns started and observed by rules." },
  { value: "inventory", label: "Inventory", hint: "Collectible item counts tracked across rooms." },
] as const;

export function RuleDeclarations({
  ctx,
  change,
  select,
}: {
  ctx: Context;
  change: (b: RuleDocument) => void;
  select: (id: string) => void;
}) {
  const book = ctx.book;
  const [hookId, setHookId] = useState(""),
    [name, setName] = useState(""),
    [kind, setKind] = useState("event");
  const [field, setField] = useState(""),
    [fieldType, setFieldType] = useState("string");
  const [signature, setSignature] = useState<Record<string, string>>({});
  const [stateKind, setStateKind] = useState("objective"),
    [key, setKey] = useState("");

  const actions = book.rules.flatMap((r) =>
    [...r.then, ...(r.else ?? [])].map((a) => ({ rule: r, action: a })),
  );
  const countFor = (cat: string) =>
    new Set(
      actions
        .filter(({ action }) => action.type.startsWith(cat + "."))
        .map(({ action }) => action.target)
        .filter((v): v is string => !!v),
    ).size;

  const stateKeys = [
    ...new Set(
      actions
        .filter(({ action }) => action.type.startsWith(stateKind + "."))
        .map(({ action }) => action.target)
        .filter((v): v is string => !!v),
    ),
  ];
  const actualKey = stateKeys.includes(key) ? key : (stateKeys[0] ?? "");
  const matchingRuleIds = actualKey
    ? [
        ...new Set(
          actions
            .filter(
              ({ action }) => action.type.startsWith(stateKind + ".") && action.target === actualKey,
            )
            .map(({ rule }) => rule.id),
        ),
      ]
    : [];

  const id = hookId.trim().startsWith("custom.") ? hookId.trim() : "custom." + hookId.trim();
  function addHook() {
    if (!hookId.trim() || book.hooks.some((h) => h.id === id)) return;
    change({ ...book, hooks: [...book.hooks, { id, name: name.trim() || id, kind, payload: signature }] });
    setHookId("");
    setName("");
    setField("");
    setSignature({});
  }

  return (
    <div className="rs-grid">
      <section className="rs-card">
        <div className="rs-card-head">
          <div>
            <span className="rs-eyebrow">Rule-driven keys</span>
            <h3>Objectives, timers and inventory</h3>
          </div>
          <span className="rs-badge">{stateKeys.length} {stateKeys.length === 1 ? "key" : "keys"}</span>
        </div>

        <div className="rs-filter-pills" role="group" aria-label="State category filters">
          {STATE_CATEGORIES.map((cat) => (
            <button
              key={cat.value}
              type="button"
              className={"rs-pill" + (stateKind === cat.value ? " on" : "")}
              aria-pressed={stateKind === cat.value}
              onClick={() => setStateKind(cat.value)}
            >
              {cat.label} <small>{countFor(cat.value)}</small>
            </button>
          ))}
        </div>

        <Choice
          name="State category"
          value={stateKind}
          options={STATE_CATEGORIES.map((k) => ({ value: k.value, label: displayId(k.value) }))}
          choose={setStateKind}
        />

        {stateKeys.length ? (
          <>
            <Choice name="State key" value={actualKey} choose={setKey} options={stateKeys} />
            <div className="rs-ref-list">
              <span className="rs-eyebrow">Rules touching {actualKey}</span>
              {matchingRuleIds.map((rid) => (
                <button type="button" className="rs-ref-item" key={rid} onClick={() => select(rid)}>
                  <span>{book.rules.find((r) => r.id === rid)?.name || rid}</span>
                  <Icon name="arrow" size={12} />
                </button>
              ))}
            </div>
          </>
        ) : (
          <div className="ec-callout">
            <strong>No {displayId(stateKind).toLowerCase()} keys yet</strong>
            {STATE_CATEGORIES.find((c) => c.value === stateKind)?.hint}{" "}
            {displayId(stateKind)} keys appear here automatically when used by rule actions.
          </div>
        )}
      </section>

      <section className="rs-card accent-top">
        <div className="rs-card-head">
          <div>
            <span className="rs-eyebrow">Python script bridge</span>
            <h3>Custom hooks</h3>
          </div>
          <span className="rs-badge accent">{book.hooks.length} declared</span>
        </div>

        {book.hooks.length > 0 ? (
          <div className="rs-ref-list">
            {book.hooks.map((h, i) => (
              <div key={h.id} className="rs-hook-item" data-kind={h.kind}>
                <div className="rs-card-head">
                  <div>
                    <strong style={{ fontSize: 13 }}>{h.name ?? h.id}</strong>
                    <div className="rs-code-pill" style={{ marginTop: 4 }}>{h.id}</div>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <span className={"rs-badge" + (h.kind === "event" ? " accent" : "")}>{h.kind}</span>
                    <button
                      type="button"
                      aria-label={"Remove hook " + h.id}
                      onClick={() => change({ ...book, hooks: book.hooks.filter((_, j) => j !== i) })}
                    >
                      Remove hook
                    </button>
                  </div>
                </div>
                {Object.keys(h.payload ?? {}).length > 0 && (
                  <div className="rs-payload-chips">
                    {Object.entries(h.payload ?? {}).map(([k, type]) => (
                      <span key={k} className="rs-payload-chip">
                        <code>{k}</code>
                        <small>{String(type)}</small>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : (
          <p className="quiet" style={{ margin: 0 }}>
            Declare custom events or actions emitted by your project&apos;s Python scripts so rules can trigger or call them.
          </p>
        )}

        <details className="rule-box" open={!book.hooks.length}>
          <summary style={{ cursor: "pointer", fontWeight: 600 }}>Declare a hook</summary>
          <div className="rule-pair" style={{ marginTop: 8 }}>
            <Field name="Hook ID">
              <input placeholder="custom.delivery" value={hookId} onChange={(e) => setHookId(e.target.value)} />
            </Field>
            <Choice name="Hook kind" value={kind} choose={setKind} options={["event", "action"]} />
          </div>
          <Field name="Hook name">
            <input placeholder="Delivery completed" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          {Object.keys(signature).length > 0 && (
            <div className="rs-payload-chips">
              {Object.entries(signature).map(([k, t]) => (
                <span className="rs-payload-chip" key={k}>
                  <code>{k}</code>
                  <small>{t}</small>
                  <button
                    type="button"
                    aria-label={"Remove field " + k}
                    style={{ padding: "1px 3px", minHeight: 0, border: 0, background: "transparent" }}
                    onClick={() => {
                      const next = { ...signature };
                      delete next[k];
                      setSignature(next);
                    }}
                  >
                    <Icon name="close" size={11} />
                  </button>
                </span>
              ))}
            </div>
          )}
          <div className="rule-pair">
            <Field name="Payload field">
              <input placeholder="amount" value={field} onChange={(e) => setField(e.target.value)} />
            </Field>
            <Choice
              name="Payload field type"
              value={fieldType}
              choose={setFieldType}
              options={["string", "object", "bool", "int", "number"]}
            />
          </div>
          <div className="rule-toolbar">
            <button
              type="button"
              disabled={!field.trim() || Object.hasOwn(signature, field.trim())}
              onClick={() => {
                setSignature({ ...signature, [field.trim()]: fieldType });
                setField("");
              }}
            >
              Add payload field
            </button>
            <button
              type="button"
              className="primary"
              disabled={!hookId.trim() || book.hooks.some((h) => h.id === id)}
              onClick={addHook}
            >
              Declare hook
            </button>
          </div>
        </details>
      </section>
    </div>
  );
}
