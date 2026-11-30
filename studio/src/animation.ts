import type { CombatMoveOrigin } from "./combatData";

export type AnimationInput = "bool" | "number";
export type AnimationValue = boolean | number;
export type Comparison = "==" | "!=" | "<" | "<=" | ">" | ">=";
export type Condition = { input: string; op: Comparison; value: AnimationValue };
export type Transition = {
  id: string;
  from: string;
  to: string;
  event?: string;
  conditions?: Condition[];
  finished?: boolean;
  restart?: boolean;
};
export type Controller = {
  version: 1;
  initial: string;
  inputs: Record<string, AnimationInput>;
  events: string[];
  states: Record<string, string>;
  transitions: Transition[];
};
export type Controllers = Record<string, Controller>;
// These declarations are optional in the asset format. Normalize at the
// editing boundary so a read or a share can keep the original file intact.
export function editingController(raw:Controller):Controller {
  return raw.inputs && raw.events ? raw : {...raw,inputs:raw.inputs??{},events:raw.events??[]};
}
export const sections = ["Transitions", "States & inputs", "Preview", "Playtest trace", "AI draft"] as const;
export type AnimationSection = typeof sections[number];
export type AnimationLocation = {
  actor: string;
  section: AnimationSection;
  clip?: string;
  frame?: number;
  combat?: CombatMoveOrigin;
};
export const initialAnimationLocation: AnimationLocation = { actor: "", section: "Transitions" };
export function controllerChanges(before: Controllers = {}, after: Controllers = {}) {
  return [...new Set([...Object.keys(before), ...Object.keys(after)])]
    .filter(name => JSON.stringify(before[name]) !== JSON.stringify(after[name]))
    .map(name => ({ name, before: before[name] ?? null, after: after[name] ?? null }));
}
export function conditionText(test: Condition) {
  if (typeof test.value !== "boolean") return `${test.input} ${test.op} ${test.value}`;
  const positive = test.op === "==" ? test.value : !test.value;
  return positive ? test.input : `!${test.input}`;
}
export function transitionText(edge: Transition) {
  const requirements = [
    ...(edge.event ? [edge.event] : []),
    ...(edge.finished ? ["clip finished"] : []),
    ...(edge.conditions ?? []).map(conditionText),
  ];
  return requirements.join(" · ") || "Always";
}
