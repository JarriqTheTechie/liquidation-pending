import type { Region } from "./data";

export const COMBAT_TICKS_PER_SECOND = 64;
export type MoveKind = "melee" | "projectile" | "throw";
export type ComboInput = "light" | "heavy";
export type MatchMode = "solo" | "local" | "training";
export type MoveTraining = { fighter: string; move: string; encounter: string };
export type CombatMoveOrigin = { label: string; training?: MoveTraining; match?: string };
export type TrainingDummy = "stand" | "guard" | "crouch-guard" | "jump";
export const phases = ["startup", "active", "recovery"] as const;
export type CombatPhase = (typeof phases)[number];
export type CombatEffect = "spark" | "dust" | "slash";

export interface CombatSegment {
  phase: CombatPhase;
  ticks: number;
  pose: number;
  hitboxes?: Region[];
  hurtboxes?: Region[];
  effect?: CombatEffect;
  sound?: string;
  hitstop?: number;
}

export interface CombatMove {
  name?: string;
  kind?: MoveKind;
  damage?: number;
  startup?: number;
  active?: number;
  recovery?: number;
  reach?: number;
  height?: number;
  offset?: number;
  offsetY?: number;
  knockback?: number;
  launchY?: number;
  stun?: number;
  energy?: number;
  speed?: number;
  lifetime?: number;
  clip?: string;
  links?: Partial<Record<ComboInput,string>>;
  timeline?: CombatSegment[];
  guardLevel?: "low" | "mid" | "high";
  blockStun?: number;
  meterCost?: number;
  meterGain?: number;
  cancels?: Partial<Record<ComboInput | "special",string>>;
  cancelStart?: number;
  cancelEnd?: number;
  carryMomentum?: boolean;
}

export interface CombatFighter {
  name: string;
  entity?: string;
  health?: number;
  energy?: number;
  energyRegen?: number;
  guardScale?: number;
  evadeTime?: number;
  evadeCooldown?: number;
  juggleLimit?: number;
  moves: Record<string, CombatMove>;
  combo: string[];
  heavy?: string;
  air?: string;
  airHeavy?: string;
  projectile?: string;
  special?: string;
  low?: string;
  throw?: string;
  meter?: number;
  startingMeter?: number;
}

export interface CombatMatch {
  name?: string;
  encounter: string;
  seconds?: number;
  mode?: MatchMode;
  dummy?: TrainingDummy;
  roundsToWin?: number;
}

export interface CombatEncounter {
  name?: string;
  room: string;
  player: string;
  rival: string;
  playerSpawn?: string;
  rivalSpawn: string;
  winFlag?: string;
  lossFlag?: string;
  style?: "platform" | "grounded";
}

export interface Combat {
  fighters: Record<string, CombatFighter>;
  encounters: Record<string, CombatEncounter>;
  matches?: Record<string, CombatMatch>;
}

export const emptyCombat = (): Combat => ({fighters:{}, encounters:{}});

export function phaseTicks(rows: CombatSegment[], phase: CombatPhase): number {
  return rows.reduce((ticks, row) => row.phase === phase ? ticks + row.ticks : ticks, 0);
}
