import { useId, useState } from "react";
import type { ReactNode } from "react";
import type {Rig,ArtProfile} from "./data";
import { Icon } from "./Icon";
import { Num } from "./Num";
import {TaskDisclosure} from "./TaskDisclosure";
import { MiniMap } from "./StudioMap";
import "./rule-condition-tree.css";
import {
  actionTypes,
  blankCondition,
  displayId,
  movementAbilities,
  newFadeAction,
  opacityPercent,
  listObjects,
  type CatalogEvent,
  type Condition,
  type Operand,
  type Primitive,
  type Rooms,
  type Option,
  type RuleAction,
  type RuleDocument,
  type RuleTrigger,
  type ActionEntry,
} from "./ruleData";

export interface Context {
  docs: Rooms;
  actor?: string;
  inputActions?:string[];
  rigs?:Record<string,Rig>;profile?:ArtProfile;
  urls: Record<string, string>;
  assets: string[];
  catalog: CatalogEvent[];
  book: RuleDocument;
  actions?: ActionEntry[];
}
export function Field({ name, children }: { name: string; children: ReactNode }) {
  return (
    <label className="field">
      {name}
      {children}
    </label>
  );
}
export function Choice({
  name,
  value,
  choose,
  options,
  blank,
}: {
  name: string;
  value: string;
  choose: (s: string) => void;
  options: (string | Option)[];
  blank?: string;
}) {
  const rows = options.map((o) => (typeof o === "string" ? { value: o, label: o } : o));
  return (
    <Field name={name}>
      <select aria-label={name} value={value} onChange={(e) => choose(e.target.value)}>
        {blank !== undefined && <option value="">{blank}</option>}
        {value && !rows.some((o) => o.value === value) && (
          <option value={value}>{value} · unavailable</option>
        )}
        {rows.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </Field>
  );
}
export function Typed({
  name,
  type,
  value,
  change,
  options,
}: {
  name: string;
  type: string;
  value: Primitive | undefined;
  change: (v: Primitive) => void;
  options?: string[];
}) {
  const id = useId();
  if (type === "bool" || type === "boolean")
    return (
      <Choice
        name={name}
        value={String(value ?? false)}
        options={["false", "true"]}
        choose={(v) => change(v === "true")}
      />
    );
  const number = ["number", "int", "integer", "ticks", "float"].includes(type);
  return (
    <Field name={name}>
      <input
        aria-label={name}
        type={number ? "number" : "text"}
        step={type === "int" || type === "ticks" ? 1 : "any"}
        list={options?.length ? id : undefined}
        value={String(value ?? "")}
        onChange={(e) => change(number ? Number(e.target.value) : e.target.value)}
      />
      {options?.length ? (
        <datalist id={id}>
          {options.map((o) => (
            <option key={o} value={o} />
          ))}
        </datalist>
      ) : null}
    </Field>
  );
}
export function JsonObject({
  name,
  value,
  change,
}: {
  name: string;
  value: Record<string, unknown>;
  change: (v: Record<string, unknown>) => void;
}) {
  const content = JSON.stringify(value, null, 2),
    [input, setInput] = useState<string | null>(null),
    [issue, setIssue] = useState("");
  const parse = () => {
    if (input === null) return;
    try {
      const obj = JSON.parse(input || "{}");
      if (!obj || Array.isArray(obj) || typeof obj !== "object") throw Error("Enter a JSON object.");
      change(obj);
      setInput(null);
      setIssue("");
    } catch (e) {
      setIssue(String(e));
    }
  };
  return (
    <Field name={name}>
      <textarea
        aria-label={name}
        spellCheck={false}
        rows={Math.min(7, Math.max(2, (input ?? content).split("\n").length))}
        value={input ?? content}
        onChange={(e) => setInput(e.target.value)}
        onBlur={parse}
      />
      {issue && <small role="alert">{issue}</small>}
    </Field>
  );
}
export function ObjectPicker({
  name,
  values,
  change,
  ctx,
  multiple = false,
  kind,
}: {
  name: string;
  values: string[];
  change: (v: string[]) => void;
  ctx: Context;
  multiple?: boolean;
  kind?: string;
}) {
  const [map, setMap] = useState(false),
    [room, setRoom] = useState(values[0]?.split("/")[0] ?? Object.keys(ctx.docs)[0]),
    options = listObjects(ctx.docs, kind, ctx.actor);
  function pick(v: string) {
    if (!v) return change([]);
    if (!options.some((o) => o.value === v)) return;
    change(multiple ? [...new Set([...values, v])] : [v]);
    if (!multiple) setMap(false);
  }
  return (
    <div className="rule-reference">
      <div className="rule-picker">
        <Choice
          name={name}
          value={multiple ? "" : (values[0] ?? "")}
          choose={pick}
          options={options}
          blank={multiple ? "Add object…" : kind === "sprite-only" ? "Choose a sprite…" : "Any object"}
        />
        <button
          type="button"
          className="iconbtn"
          title={"Pick " + name.toLowerCase() + " on map"}
          aria-label={"Pick " + name.toLowerCase() + " on map"}
          onClick={() => setMap(!map)}
        >
          <Icon name="map" />
        </button>
      </div>
      {multiple && (
        <div className="rule-chips">
          {values.map((v) => (
            <button
              key={v}
              type="button"
              onClick={() => change(values.filter((i) => i !== v))}
              title={"Remove " + v}
            >
              {options.find(option=>option.value===v)?.label??v}
              <Icon name="close" size={11} />
            </button>
          ))}
        </div>
      )}
      {map && (
        <div className="rule-mini">
          <Choice
            name="Picker room"
            value={room}
            options={Object.values(ctx.docs).map((d) => ({ value: d.id, label: d.name }))}
            choose={setRoom}
          />
          <MiniMap profile={ctx.profile} rigs={ctx.rigs}
            doc={ctx.docs[room]}
            urls={ctx.urls}
            allowed={options
              .filter((o) => o.value.startsWith(room + "/"))
              .map((o) => o.value.slice(room.length + 1))}
            highlights={values.filter((v) => v.startsWith(room + "/")).map((v) => v.slice(room.length + 1))}
            pick={(id) => pick(room + "/" + id)}
          />
        </div>
      )}
    </div>
  );
}
export function PayloadFields({
  ctx,
  fields,
  values,
  change,
  name,
}: {
  ctx: Context;
  fields: Record<string, string>;
  values: Record<string, Primitive>;
  change: (x: Record<string, Primitive>) => void;
  name: string;
}) {
  const names = Object.keys(fields),
    left = names.filter((k) => !(k in values));
  return (
    <div className="rule-filters">
      {Object.entries(values).map(([k, v]) => (
        <div className="rule-picker" key={k}>
          {fields[k] === "object" ? (
            <ObjectPicker
              ctx={ctx}
              name={k}
              values={v ? [String(v)] : []}
              change={(v) => change({ ...values, [k]: v[0] ?? "" })}
            />
          ) : (
            <Typed
              name={k}
              type={fields[k] ?? typeof v}
              options={k==="action"?ctx.inputActions:undefined}
              value={v}
              change={(value) => change({ ...values, [k]: value })}
            />
          )}
          <button
            className="iconbtn"
            aria-label={"Remove " + k}
            onClick={() => {
              const next = { ...values };
              delete next[k];
              change(next);
            }}
          >
            <Icon name="close" size={14} />
          </button>
        </div>
      ))}
      {left.length > 0 && (
        <Choice
          name={name}
          blank="Choose a field…"
          value=""
          options={left}
          choose={(k) => {
            if (k)
              change({
                ...values,
                [k]: ["int", "number", "float", "ticks"].includes(fields[k])
                  ? 0
                  : fields[k] === "bool"
                    ? false
                    : "",
              });
          }}
        />
      )}
    </div>
  );
}
export function TriggerEditor({
  trigger,
  change,
  ctx,
}: {
  trigger: RuleTrigger;
  change: (v: RuleTrigger) => void;
  ctx: Context;
}) {
  const entry = ctx.catalog.find((e) => e.id === trigger.event);
  return (
    <>
      <Choice
        name="Trigger event"
        value={trigger.event}
        options={ctx.catalog.filter((e) => e.available).map((e) => ({ value: e.id, label: e.label }))}
        choose={(event) => change({ event })}
      />
      {trigger.event === "interval.elapsed" && (
        <Typed
          name="Interval in ticks"
          type="int"
          value={trigger.ticks ?? 1}
          change={(ticks) => change({ ...trigger, ticks: Number(ticks) })}
        />
      )}
      <ObjectPicker
        ctx={ctx}
        multiple
        name="Event sources"
        kind={trigger.event==="trigger.entered" || trigger.event==="trigger.exited" ? "trigger" : undefined}
        values={trigger.sources ?? (trigger.source ? [trigger.source] : [])}
        change={(sources) => {
          const { source: _, sources: __, ...rest } = trigger;
          change(sources.length ? { ...rest, sources } : rest);
        }}
      />
      <TaskDisclosure scope="classic.gameplay.rules.trigger" name="Event filters"
        summary={trigger.tag||Object.keys(trigger.filters??{}).length||undefined}>
      <Field name="Source tag">
        <input
          aria-label="Source tag"
          value={trigger.tag ?? ""}
          placeholder="Any tag"
          onChange={(e) => change({ ...trigger, tag: e.target.value || undefined })}
        />
      </Field>
      <PayloadFields
        ctx={ctx}
        fields={entry?.payload ?? {}}
        values={trigger.filters ?? {}}
        change={(filters) => change({ ...trigger, filters })}
        name="Add event filter"
      />
      </TaskDisclosure>
    </>
  );
}
export const operandKinds = [
  "literal",
  "variable",
  "inventory",
  "objective",
  "timer",
  "door",
  "enabled",
  "switch",
  "tag",
  "field",
  "collected",
];
export function OperandEditor({
  title,
  operand,
  change,
  ctx,
  event,
}: {
  title: string;
  operand: Operand;
  change: (o: Operand) => void;
  ctx: Context;
  event?: string;
}) {
  const k = operand.kind,
    keys =
      k === "variable"
        ? ctx.book.variables.map((v) => v.id)
        : k === "field"
          ? [
              ...new Set([
                "source",
                "room",
                "event",
                "tick",
                ...Object.keys(ctx.catalog.find((e) => e.id === event)?.payload ?? {}),
              ]),
            ]
          : Object.keys(
              ctx.book.initial[
                { inventory: "inventory", objective: "objectives", timer: "timers" }[k] ?? k
              ] ?? {},
            );
  return (
    <div className="rule-operand">
      <Choice
        name={title + " source"}
        value={k}
        options={operandKinds.map((v) => ({ value: v, label: displayId(v) }))}
        choose={(kind) =>
          change(
            kind === "literal"
              ? { kind, value: true }
              : kind === "collected"
                ? { kind, sources: [] }
                : { kind, key: "" },
          )
        }
      />
      {k === "literal" ? (
        <>
          <Choice
            name={title + " type"}
            value={
              typeof operand.value === "number"
                ? "number"
                : typeof operand.value === "boolean"
                  ? "bool"
                  : "string"
            }
            options={["bool", "number", "string"]}
            choose={(t) => change({ kind: k, value: t === "bool" ? true : t === "number" ? 0 : "" })}
          />
          <Typed
            name={title + " value"}
            value={operand.value}
            type={typeof operand.value}
            change={(value) => change({ ...operand, value })}
          />
        </>
      ) : ["door", "enabled", "switch"].includes(k) ? (
        <ObjectPicker
          ctx={ctx}
          kind={k === "enabled" ? undefined : k}
          name={title + " object"}
          values={operand.key ? [operand.key] : []}
          change={(v) => change({ ...operand, key: v[0] ?? "" })}
        />
      ) : k === "collected" ? (
        <ObjectPicker
          ctx={ctx}
          multiple
          kind="pickup"
          name={title + " pickups"}
          values={operand.sources ?? []}
          change={(sources) => change({ ...operand, sources })}
        />
      ) : k === "variable" || k === "field" ? (
        <Choice
          name={title + " key"}
          value={operand.key ?? ""}
          options={keys}
          blank="Choose…"
          choose={(key) => change({ ...operand, key })}
        />
      ) : (
        <Typed
          name={title + " key"}
          type="string"
          value={operand.key ?? ""}
          options={keys}
          change={(key) => change({ ...operand, key: String(key) })}
        />
      )}
    </div>
  );
}
export const groups = ["all", "any", "not"];
export function ConditionEditor({
  condition,
  change,
  ctx,
  event,
  path = "if",
  compact = false,
  controls,
}: {
  condition: Condition;
  change: (v: Condition) => void;
  ctx: Context;
  event?: string;
  path?: string;
  compact?: boolean;
  controls?: ReactNode;
}) {
  const c = condition;
  const group = groups.includes(c.op);
  const children = c.conditions ?? [];
  const operator = (
    <Choice
      name="Condition operator"
      value={c.op}
      options={[
        { value: "all", label: "All conditions" },
        { value: "any", label: "Any condition" },
        { value: "not", label: "Not" },
        ...Object.entries({
          eq: "Equals",
          ne: "Does not equal",
          gt: "Greater than",
          gte: "At least",
          lt: "Less than",
          lte: "At most",
        }).map(([value, label]) => ({ value, label })),
      ]}
      choose={(op) =>
        change(
          groups.includes(op)
            ? { op, conditions: op === "not" ? [children[0] ?? blankCondition()] : children }
            : {
                op,
                left: c.left ?? { kind: "literal", value: true },
                right: c.right ?? { kind: "literal", value: true },
              },
        )
      }
    />
  );
  return (
    <div className={"rule-condition" + (compact ? " rule-condition--compact" : "")} data-clause={path}>
      {compact ? <div className="rule-condition-head">{operator}{controls}</div> : operator}
      {group ? (
        <>
          <div className="rule-conditions">
            {children.map((child, i) => (
              <div key={i} className={compact ? "rule-condition-branch" : undefined}>
                <ConditionEditor
                  ctx={ctx}
                  event={event}
                  condition={child}
                  path={path + ".conditions." + i}
                  compact={compact}
                  controls={compact && <ItemTools index={i} count={children.length} label={"condition " + (i + 1)}
                    move={to => change({ ...c, conditions: moved(children, i, to) })}
                    remove={() => change({ ...c, conditions: children.filter((_, j) => j !== i) })}/>}
                  change={(v) => change({ ...c, conditions: children.map((old, j) => (i === j ? v : old)) })}
                />
                {!compact && <button onClick={() => change({ ...c, conditions: children.filter((_, j) => j !== i) })}>
                  Remove condition
                </button>}
              </div>
            ))}
          </div>
          {(c.op !== "not" || !children.length) && (
            <button type="button" className={compact ? "rule-condition-add" : undefined}
              onClick={() => change({ ...c, conditions: [...children, blankCondition()] })}>
              <Icon name="plus" size={12} />
              Add condition
            </button>
          )}
        </>
      ) : (
        <div className="rule-pair">
          <OperandEditor
            title="Left"
            ctx={ctx}
            event={event}
            operand={c.left ?? { kind: "literal", value: true }}
            change={(left) => change({ ...c, left })}
          />
          <OperandEditor
            title="Right"
            ctx={ctx}
            event={event}
            operand={c.right ?? { kind: "literal", value: true }}
            change={(right) => change({ ...c, right })}
          />
        </div>
      )}
    </div>
  );
}
export function FadeFields({action, change, ctx, targetLabel = "Action target"}: {
  action: RuleAction;
  change: (value: RuleAction) => void;
  ctx: Context;
  targetLabel?: string;
}) {
  return <>
    <ObjectPicker ctx={ctx} name={targetLabel} kind="sprite-only" values={action.target ? [action.target] : []}
      change={values => change({...action, target: values[0]})}/>
    <div className="rule-pair rule-fade-values">
      <Num label="Opacity (%)" value={opacityPercent(action.value)} min={0} max={100} step={1}
        change={percent => change({...action, value: percent / 100})}/>
      <Num label="Duration (seconds)" value={Number(action.data?.seconds ?? 0.2)} min={0} step={0.05}
        change={seconds => change({...action, data: {...action.data, seconds}})}/>
    </div>
    <label className="check"><input type="checkbox" checked={action.data?.abovePlayer === true}
      onChange={e => change({...action, data: {...action.data, abovePlayer: e.target.checked}})}/>
      Draw above player while faded
    </label>
  </>;
}
export function ActionEditor({
  a,
  change,
  ctx,
}: {
  a: RuleAction;
  change: (a: RuleAction) => void;
  ctx: Context;
}) {
  const type = a.type,
    prefix = type.split(".")[0],
    native = ctx.actions?.find((e) => e.id === type);
  const opts = ctx.actions?.length
    ? ctx.actions.map((e) => ({ value: e.id, label: e.label }))
    : actionTypes.map((id) => ({ value: id, label: id === "sprite.fade" ? "Fade to opacity" : displayId(id) }));
  const actionType = <Choice name="Action type" value={type} options={opts}
    choose={t => change(t === "sprite.fade" ? newFadeAction() : {type: t})}/>;
  if (type === "sprite.fade") return <>{actionType}<FadeFields action={a} change={change} ctx={ctx}/></>;
  const kind = ["door", "object", "switch"].includes(prefix)
    ? prefix === "object"
      ? undefined
      : prefix
    : null;
  const vars = ctx.book.variables.filter((v) => prefix !== "flag" || v.type === "bool");
  const variable = vars.find((v) => v.id === a.target);
  const suggestedKeys = [
    ...new Set(
      ctx.book.rules
        .flatMap((r) => [...r.then, ...(r.else ?? [])])
        .filter((a) => a.type.startsWith(prefix + "."))
        .map((a) => a.target)
        .filter((v): v is string => !!v),
    ),
  ];
  const [targetRoom, entity] = a.target?.split("/") ?? [];
  const target=ctx.docs[targetRoom]?.world2d.entities.find(n=>n.name===entity);
  const clipNames=Object.keys(target?.clips ?? ctx.rigs?.[target?.rig??""]?.clips ?? {});
  return (
    <>
      {actionType}
      {kind !== null ? (
        <ObjectPicker
          ctx={ctx}
          kind={kind}
          name="Action target"
          values={a.target ? [a.target] : []}
          change={(v) => change({ ...a, target: v[0] ?? "" })}
        />
      ) : ["variable", "flag"].includes(prefix) || native?.target === "variable" ? (
        <Choice
          name="Action target"
          value={a.target ?? ""}
          blank="Choose a variable…"
          options={vars.map((v) => ({ value: v.id, label: v.name || v.id }))}
          choose={(target) => change({ ...a, target })}
        />
      ) : prefix === "event" ? (
        <Choice
          name="Action target"
          value={a.target ?? ""}
          blank="Choose event…"
          options={ctx.catalog.filter((e) => e.available).map((e) => ({ value: e.id, label: e.label }))}
          choose={(target) => change({ ...a, target })}
        />
      ) : prefix === "ability" ? (
        <Choice name="Action target" value={a.target ?? ""} blank="Choose an ability"
          options={movementAbilities} choose={target=>change({...a,target})}/>
      ) : native?.target === "effect" ? (
        <Choice name="Action target" value={a.target ?? ""} blank="Choose an effect"
          options={[...new Set(Object.values(ctx.docs).flatMap(room => [
            ...(room.mechanics?.player?.effects ?? []), ...(room.mechanics?.player?.powerUps ?? []),
          ].map(effect => effect.id)))]}
          choose={target => change({...a, target})} />
      ) : prefix === "custom" ? (
        <Choice
          name="Action target"
          value={a.target ?? ""}
          blank="Choose hook…"
          options={ctx.book.hooks.filter((h) => h.kind === "action").map((h) => h.id)}
          choose={(target) => change({ ...a, target })}
        />
      ) : prefix === "clip" ? (
        <ObjectPicker
          ctx={ctx}
          kind="sprite"
          name="Action target"
          values={a.target ? [a.target] : []}
          change={(v) => change({ ...a, target: v[0] ?? "" })}
        />
      ) : (native ? !!native.target : !["message", "sound"].includes(prefix)) ? (
        <Typed
          name="Action target"
          type="string"
          value={a.target ?? ""}
          options={prefix === "sound" ? ctx.assets.filter((p) => p.endsWith(".wav")) : suggestedKeys}
          change={(v) => change({ ...a, target: String(v) })}
        />
      ) : null}
      {(native
        ? !!native.value
        : [
            "variable.set",
            "variable.add",
            "inventory.add",
            "inventory.remove",
            "inventory.use",
            "timer.start",
            "message.show",
            "clip.play",
            "objective.advance",
          ].includes(type)) && (
        <Typed
          name="Action value"
          value={a.value}
          options={prefix === "clip" ? clipNames : undefined}
          type={type === "variable.set" ? (variable?.type ?? "string") : (native?.value ?? "string")}
          change={(value) => change({ ...a, value })}
        />
      )}
      {type === "timer.start" && (
        <label className="check">
          <input
            type="checkbox"
            checked={!!a.repeat}
            onChange={(e) => change({ ...a, repeat: e.target.checked })}
          />
          Repeat timer
        </label>
      )}
      {["custom", "event"].includes(prefix) && (
        <PayloadFields
          ctx={ctx}
          fields={
            prefix === "event"
              ? (ctx.catalog.find((e) => e.id === a.target)?.payload ?? {})
              : ((ctx.book.hooks.find((h) => h.id === a.target)?.payload ?? {}) as Record<string, string>)
          }
          values={(a.data ?? {}) as Record<string, Primitive>}
          name="Add action payload field"
          change={(data) => change({ ...a, data })}
        />
      )}
    </>
  );
}
export function ItemTools({
  index,
  count,
  move,
  remove,
  label,
}: {
  index: number;
  count: number;
  move: (i: number) => void;
  remove?: () => void;
  label: string;
}) {
  return (
    <div className="rule-item-tools">
      <button
        title={"Move " + label + " up"}
        aria-label={"Move " + label + " up"}
        disabled={index === 0}
        onClick={() => move(index - 1)}
      >
        <Icon name="up" size={12} />
      </button>
      <button
        title={"Move " + label + " down"}
        aria-label={"Move " + label + " down"}
        disabled={index === count - 1}
        onClick={() => move(index + 1)}
      >
        <Icon name="down" size={12} />
      </button>
      {remove && <button title={"Delete " + label} aria-label={"Delete " + label} onClick={remove}>
        <Icon name="trash" size={12} />
      </button>}
    </div>
  );
}
export function moved<T>(rows: T[], from: number, to: number) {
  const out = [...rows];
  out.splice(to, 0, out.splice(from, 1)[0]);
  return out;
}
