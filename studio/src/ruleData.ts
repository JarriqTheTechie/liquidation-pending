import type { Level } from "./data";
import {colliderOwner} from "./roomPhysics";

export type Primitive = string | number | boolean;
export interface CatalogEvent {
  unavailableReason?: string;
  id: string;
  label: string;
  family: string;
  producer: string;
  available: boolean;
  core: boolean;
  aliases: string[];
  payload: Record<string, string>;
  phase: string;
  description: string;
  example: Record<string, unknown>;
  negative: string;
  required?: string[];
  participants?: Record<string, string>;
  capability?: string;
}
export interface Operand {
  kind: string;
  key?: string;
  value?: Primitive;
  sources?: string[];
}
export interface Condition {
  op: string;
  conditions?: Condition[];
  left?: Operand;
  right?: Operand;
}
export interface RuleAction {
  type: string;
  target?: string;
  value?: Primitive;
  data?: Record<string, unknown>;
  repeat?: boolean;
}
export interface RuleTrigger {
  event: string;
  source?: string;
  sources?: string[];
  tag?: string;
  ticks?: number;
  filters?: Record<string, Primitive>;
}
export interface RuleRow {
  id: string;
  name: string;
  group?: string;
  room?: string;
  comment?: string;
  enabled?: boolean;
  policy?: "every" | "visit" | "run";
  when: RuleTrigger;
  if?: Condition;
  then: RuleAction[];
  else?: RuleAction[];
}
export interface Variable {
  id: string;
  name?: string;
  type: "bool" | "int" | "number" | "string";
  default: Primitive;
  scope: "project" | "room";
}
export interface RuleGroup {
  id: string;
  name: string;
}
export interface RuleDocument {
  version: number;
  rules: RuleRow[];
  variables: Variable[];
  groups: RuleGroup[];
  initial: Record<string, Record<string, unknown>>;
  capabilities: string[];
  hooks: { id: string; name?: string; kind?: string; type?: string; [key: string]: unknown }[];
  persistence: "session" | "checkpoint";
}
export interface EventStep {
  event?: string;
  room?: string;
  source?: string;
  data?: Record<string, Primitive>;
  ticks?: number;
  enterRoom?: string;
}
export interface Scenario {
  id: string;
  name: string;
  room: string;
  given?: Record<string, unknown>;
  when: EventStep[];
  then: Condition[];
  [key: string]: unknown;
}
export interface RuleDraft {
  rules: RuleDocument;
  scenarios: Scenario[];
}
export interface MechanicSetup {
  kind: "setup" | "art" | "audio" | "controls" | "optional";
  text: string;
}
export interface RuleTemplate {
  id: string;
  name: string;
  description?: string;
  bindings: Binding[];
  rules?: RuleRow[];
  variables?: Variable[];
  groups?: RuleGroup[];
  initial?: RuleDocument["initial"];
  scenarios?: Scenario[];
  mechanicGroup?: string;
  nativePreset?: string;
  setup?: MechanicSetup[];
  graphics?: Record<string,string>;
}
export interface Binding {
  id: string;
  label: string;
  kind: string;
  objectKind?: string;
  defaultValue?: Primitive;
  min?: number;
  step?: number;
}
export interface Problem {
  scenarioId?: string;
  severity: string;
  path: string;
  ruleId?: string;
  message: string;
}
export interface Trace {
  tick?: number;
  event?: string;
  room?: string;
  source?: string;
  ruleId?: string;
  ruleName?: string;
  matched?: boolean;
  status?: string;
  conditions?: Record<string, unknown>[];
  actions?: Record<string, unknown>[];
  data?: Record<string, Primitive>;
  [key: string]: unknown;
}
export interface ScenarioResult {
  id: string;
  name?: string;
  passed: boolean;
  steps: Record<string, unknown>[];
  trace: Trace[];
  state: Record<string, unknown>;
  error?: string;
}
export interface ActionEntry {
  id: string;
  label: string;
  target: string;
  value: string;
  description: string;
}
export interface RulesWorkspaceData extends RuleDraft {
  catalog: CatalogEvent[];
  actions?: ActionEntry[];
  sounds?: string[];
  templates: RuleTemplate[];
  problems: Problem[];
  revision: string;
  compatibilityNotice?: string;
}
export type Rooms = Record<string, Level>;
export type Option = { value: string; label: string };
export const movementAbilities = [{value:"sprint",label:"Sprint"},{value:"dodge",label:"Dodge"}];
export const blankCondition = (): Condition => ({
  op: "eq",
  left: { kind: "literal", value: true },
  right: { kind: "literal", value: true },
});
export const textOf = (v: unknown): string => (typeof v === "string" ? v : (JSON.stringify(v) ?? ""));
export const displayId = (s: string) => s.replace(/[._-]/g, " ").replace(/^./, (c) => c.toUpperCase());
export function listObjects(docs: Rooms, kind?: string, actor?: string): Option[] {
  return Object.values(docs).flatMap((d) => {
    const labels=new Map<string,string>();
    function add(id: string | undefined, name?: string) {
      if (id && (!labels.has(id) || name)) labels.set(id, name && name!==id ? name+" ("+id+")" : id);
    }
    if (kind==="trigger")
      for (const shape of d.world2d.colliders??[]) {
        if (!shape.sensor) continue;
        const owner=d.world2d.entities[colliderOwner(d,shape)];
        if (owner) add(owner.name,owner.displayName);
      }
    for (const row of d.objects)
      if (!kind || (kind==="pickup" ? ["pickup","chime"].includes(row.kind) : row.kind===kind)) add(row.id,row.displayName);
    for (const row of d.world2d.entities) {
      if (kind==="sprite-only" ? row.kind==="sprite" : (!kind || kind==="sprite") && ["sprite","rig"].includes(row.kind))
        add(row.name,row.displayName);
    }
    if (!kind || kind==="enemy" || kind==="actor")
      for (const row of d.mechanics?.enemies??[]) add(row.id,row.displayName);
    const placed = [
      ["prop", d.mechanics?.props], ["room-object", d.mechanics?.objects], ["socket", d.mechanics?.sockets], ["surface", d.mechanics?.surfaces],
      ["feature", d.mechanics?.features], ["power-up", d.mechanics?.player?.powerUps], ["stage",d.mechanics?.stages],
    ] as const;
    for (const [type,rows] of placed)
      if (!kind || kind===type) for (const row of rows??[]) add(row.id,row.displayName);
    if (!kind || kind==="actor") {
      add(actor,d.world2d.entities.find(node=>node.name===actor)?.displayName);
      if (d.mechanics?.stages?.some(stage=>stage.kind==="local-coop")) add("player-two");
    }
    return Array.from(labels, ([id,label])=>({value:d.id+"/"+id, label:d.name+" / "+label}));
  });
}
export function expression(x?: Operand): string {
  if (!x) return "…";
  if (x.kind === "literal") return typeof x.value === "string" ? JSON.stringify(x.value) : String(x.value);
  if (x.kind === "collected")
    return (
      "Collected from " + ((Array.isArray(x.sources) ? x.sources.join(", ") : x.sources) || "all pickups")
    );
  return displayId(x.kind) + " " + (x.key || "…");
}
const symbols: Record<string, string> = { eq: "=", ne: "≠", gt: ">", gte: "≥", lt: "<", lte: "≤" };
export function hasConditionalBranch(c?: Condition) {
  return !!c && (c.op !== "all" || c.conditions?.length !== 0);
}
export function describeCondition(c?: Condition): string {
  if (!c) return "Always";
  if (c.conditions?.length === 0)
    return c.op === "all" ? "Always" : c.op === "any" ? "Never (no alternatives)" : "Missing condition";
  if (c.conditions) return displayId(c.op) + " (" + c.conditions.map(describeCondition).join(", ") + ")";
  return [expression(c.left), symbols[c.op] || c.op, expression(c.right)].join(" ");
}
export function newFadeAction(target?: string, opacity = 0.7, abovePlayer = false): RuleAction {
  return {type: "sprite.fade", target, value: opacity, data: {seconds: 0.2, ...(abovePlayer ? {abovePlayer: true} : {})}};
}
export function opacityPercent(value: RuleAction["value"]) {
  return typeof value === "number" ? Number((value * 100).toFixed(6)) : 70;
}
export function describeAction(a: RuleAction) {
  if (a.type === "sprite.fade")
    return "Fade " + (a.target || "sprite") + " to " + opacityPercent(a.value) + "% over " + (a.data?.seconds ?? 0.2) + " s";
  return [displayId(a.type), a.target, a.value === undefined ? "" : String(a.value)]
    .filter(Boolean)
    .join(" ");
}
export function ruleSummary(r: RuleRow, catalog: CatalogEvent[] = []) {
  const name =
    catalog.find((e) => e.id === r.when?.event)?.label || displayId(r.when?.event || "Choose event");
  return (
    "When " +
    name.toLowerCase() +
    (r.when?.source ? " from " + r.when.source : "") +
    (r.if && r.if.conditions?.length !== 0 ? ", if " + describeCondition(r.if) : "") +
    (r.then?.length ? ", " + r.then.map(describeAction).join(", ") : "")
  );
}
export function namesUsed(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (!value || typeof value !== "object") return [];
  return Object.entries(value).flatMap(([key, v]) => [key, ...namesUsed(v)]);
}
export function objectReferences(value: unknown, docs: Rooms): string[] {
  const all = new Set(listObjects(docs).map((o) => o.value));
  return [...new Set(namesUsed(value).filter((v) => all.has(v)))];
}
export const ruleSections = [
  "Event sheet",
  "Event catalog",
  "State",
  "Templates",
  "Mechanics",
  "Scenarios",
  "Debugger",
] as const;
export type RuleSection = (typeof ruleSections)[number];
export const newRule = (id: string, event: string): RuleRow => ({
  id,
  name: "New rule",
  enabled: true,
  policy: "every",
  when: { event },
  if: { op: "all", conditions: [] },
  then: [],
  else: [],
});
export const actionTypes = [
  "variable.set",
  "variable.add",
  "flag.set",
  "flag.clear",
  "inventory.add",
  "inventory.remove",
  "inventory.use",
  "door.lock",
  "door.unlock",
  "object.enable",
  "object.disable",
  "switch.on",
  "switch.off",
  "objective.start",
  "objective.advance",
  "objective.complete",
  "objective.fail",
  "objective.reset",
  "timer.start",
  "timer.cancel",
  "timer.pause",
  "timer.resume",
  "message.show",
  "message.dismiss",
  "clip.play",
  "sprite.fade",
  "sound.play",
  "custom.call",
  "event.emit",
];
