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
export function blankCondition(book:RuleDocument,event?:string):Condition {
  const flag=book.variables.find(v=>v.type==="bool");
  if(flag && event!=="pickup.collected")return {op:"eq",left:{kind:"variable",key:flag.id},right:{kind:"literal",value:true}};
  return {op:"gte",left:{kind:"collected"},right:{kind:"literal",value:1}};
}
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
export const conditionSubjects:Record<string,string>={
  collected:"Pickups collected", inventory:"Inventory item count", variable:"Game variable", door:"Door is unlocked",
  switch:"Switch is on", enabled:"Object is enabled", objective:"Objective status", timer:"Time left (ticks)",
  tag:"Source has a tag", field:"Event detail", literal:"Fixed value",
};
export const comparisons:Record<string,string>={eq:"is",ne:"is not",gt:"is more than",gte:"is at least",lt:"is less than",lte:"is at most"};
export function expression(x?: Operand): string {
  if (!x) return "…";
  if (x.kind === "literal") return typeof x.value === "boolean" ? (x.value?"Yes":"No") : textOf(x.value);
  if (x.kind === "collected")return x.sources ? "Pickups collected from "+(Array.isArray(x.sources)?x.sources.join(", ")||"no pickups":x.sources) : "Pickups collected";
  return (conditionSubjects[x.kind]??displayId(x.kind))+" · "+(x.key?displayId(x.key):"…");
}
export function hasConditionalBranch(c?: Condition) {
  return !!c && (c.op !== "all" || c.conditions?.length !== 0);
}
export function describeCondition(c?: Condition): string {
  if (!c) return "Always";
  if (c.conditions?.length === 0)
    return c.op === "all" ? "Always" : c.op === "any" ? "Never (no alternatives)" : "Missing condition";
  if (c.conditions) return displayId(c.op) + " (" + c.conditions.map(describeCondition).join(", ") + ")";
  if(c.left?.kind==="literal"&&c.right?.kind==="literal"&&(c.op==="eq"||c.op==="ne"))
    return (c.left.value===c.right.value)===(c.op==="eq")?"Always":"Never";
  const left=c.left, value=c.right?.value;
  if(left && c.right?.kind==="literal") {
    const key=left.key||"…";
    if(left.kind==="inventory"&&typeof value==="number"){
      const count={eq:"exactly",ne:"a quantity other than",gt:"more than",gte:"at least",lt:"fewer than",lte:"at most"}[c.op];
      if(count)return `Player has ${count} ${value} × ${key}`;
    }
    if(typeof value==="boolean"&&["eq","ne"].includes(c.op)){
      const positive=value===(c.op==="eq");
      if(left.kind==="tag")return `Event source ${positive?"has":"does not have"} the tag ${key}`;
      const states:Record<string,[string,string]>={door:["unlocked","locked"],switch:["on","off"],enabled:["enabled","disabled"],variable:["Yes","No"]};
      if(states[left.kind])return `${key} is ${states[left.kind][positive?0:1]}`;
    }
  }
  return [expression(c.left), comparisons[c.op] || c.op, expression(c.right)].join(" ");
}
export const actionLabels:Record<string,string>={
  "variable.set":"Set a variable","variable.add":"Add to a variable","flag.set":"Set a story flag","flag.clear":"Clear a story flag",
  "inventory.add":"Give an item","inventory.remove":"Remove an item","inventory.use":"Use an item",
  "door.lock":"Lock a door","door.unlock":"Unlock a door","object.enable":"Enable an object","object.disable":"Disable an object",
  "object.show":"Show an object","object.hide":"Hide an object","switch.on":"Turn on a switch","switch.off":"Turn off a switch",
  "objective.start":"Start an objective","objective.complete":"Complete an objective","objective.fail":"Fail an objective",
  "objective.reset":"Reset an objective","objective.advance":"Advance an objective",
  "timer.start":"Start a timer","timer.cancel":"Cancel a timer","timer.pause":"Pause a timer","timer.resume":"Resume a timer",
  "message.show":"Show a message","message.dismiss":"Dismiss the message","clip.play":"Play an animation","sprite.fade":"Fade to opacity",
  "sequence.play":"Play a cutscene","sound.play":"Play a sound","sound.stop":"Stop a sound","custom.call":"Run a code hook",
  "event.emit":"Send a custom event","hud.variable":"Show a variable on the HUD","hud.timer":"Show a timer on the HUD",
  "run.win":"Win the game","run.lose":"Lose the game","run.restart":"Restart the game",
  "ability.enable":"Enable a player ability","ability.disable":"Disable a player ability","player.heal":"Heal the player",
  "player.restore_stamina":"Restore stamina","player.restore_shield":"Restore the shield","player.effect":"Apply a player effect",
  "light.set":"Set light intensity","weather.rain":"Set rainfall","wind.gust":"Create a gust of wind","prop.shake":"Shake a sprite",
};
export function newFadeAction(target?: string, opacity = 0.7, abovePlayer = false): RuleAction {
  return {type: "sprite.fade", target, value: opacity, data: {seconds: 0.2, ...(abovePlayer ? {abovePlayer: true} : {})}};
}
export function opacityPercent(value: RuleAction["value"]) {
  return typeof value === "number" ? Number((value * 100).toFixed(6)) : 70;
}
export function describeAction(a: RuleAction) {
  if (a.type === "message.show") return `Show “${a.value??""}”`;
  if (a.type === "variable.set") return `Set ${a.target||"variable"} to ${expression({kind:"literal",value:a.value})}`;
  if (a.type === "variable.add") return `Add ${a.value??"…"} to ${a.target||"variable"}`;
  if (a.type.startsWith("inventory.")) return `${{add:"Give",remove:"Remove",use:"Use"}[a.type.split(".")[1]]??"Change"} ${a.value??"…"} × ${a.target||"item"}`;
  if (a.type === "sequence.play") return "Play cutscene " + displayId(a.target || "");
  if (a.type === "sprite.fade")
    return "Fade " + (a.target || "sprite") + " to " + opacityPercent(a.value) + "% over " + (a.data?.seconds ?? 0.2) + " s";
  return [actionLabels[a.type]??displayId(a.type), a.target, a.value === undefined ? "" : String(a.value)]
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
