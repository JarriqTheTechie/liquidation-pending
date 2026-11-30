import { useState } from "react";
import { Icon } from "./Icon";
import { Choice, Field, type Context } from "./RuleFields";
import { displayId, type RuleDocument } from "./ruleData";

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
  const stateKeys = [
    ...new Set(
      actions
        .filter(({ action }) => action.type.startsWith(stateKind + "."))
        .map(({ action }) => action.target)
        .filter((v): v is string => !!v),
    ),
  ];
  const actualKey = stateKeys.includes(key) ? key : (stateKeys[0] ?? "");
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
    <>
      <h3>Objectives, timers and inventory</h3>
      <Choice
        name="State category"
        value={stateKind}
        options={["objective", "timer", "inventory"].map((k) => ({ value: k, label: displayId(k) }))}
        choose={setStateKind}
      />
      {stateKeys.length ? (
        <>
          <Choice name="State key" value={actualKey} choose={setKey} options={stateKeys} />
          {[
            ...new Set(
              actions
                .filter(
                  ({ action }) => action.type.startsWith(stateKind + ".") && action.target === actualKey,
                )
                .map(({ rule }) => rule.id),
            ),
          ].map((id) => (
            <button className="rule-link" key={id} onClick={() => select(id)}>
              {book.rules.find((r) => r.id === id)?.name}
              <Icon name="arrow" size={12} />
            </button>
          ))}
        </>
      ) : (
        <p className="quiet">{displayId(stateKind)} keys appear here when used by rule actions.</p>
      )}
      <h3>Custom hooks</h3>
      {book.hooks.map((h, i) => (
        <details key={h.id} className="rule-box">
          <summary>
            {h.name ?? h.id} · {h.kind}
          </summary>
          <code>{h.id}</code>
          {Object.entries(h.payload ?? {}).map(([k, type]) => (
            <p key={k}>
              {k} · {String(type)}
            </p>
          ))}
          <button
            aria-label={"Remove hook " + h.id}
            onClick={() => change({ ...book, hooks: book.hooks.filter((_, j) => j !== i) })}
          >
            Remove hook
          </button>
        </details>
      ))}
      <details className="rule-box">
        <summary>Declare a hook</summary>
        <div className="rule-pair">
          <Field name="Hook ID">
            <input placeholder="custom.delivery" value={hookId} onChange={(e) => setHookId(e.target.value)} />
          </Field>
          <Choice name="Hook kind" value={kind} choose={setKind} options={["event", "action"]} />
        </div>
        <Field name="Hook name">
          <input value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        {Object.entries(signature).map(([k, t]) => (
          <div className="rule-toolbar" key={k}>
            <b>{k}</b>
            <small>{t}</small>
            <button
              aria-label={"Remove field " + k}
              onClick={() => {
                const next = { ...signature };
                delete next[k];
                setSignature(next);
              }}
            >
              <Icon name="close" size={12} />
            </button>
          </div>
        ))}
        <div className="rule-pair">
          <Field name="Payload field">
            <input value={field} onChange={(e) => setField(e.target.value)} />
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
            disabled={!field.trim() || Object.hasOwn(signature, field.trim())}
            onClick={() => {
              setSignature({ ...signature, [field.trim()]: fieldType });
              setField("");
            }}
          >
            Add payload field
          </button>
          <button
            className="primary"
            disabled={!hookId.trim() || book.hooks.some((h) => h.id === id)}
            onClick={addHook}
          >
            Declare hook
          </button>
        </div>
      </details>
    </>
  );
}
