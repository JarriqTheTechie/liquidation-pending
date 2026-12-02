import type { RuleDocument, Scenario, ScenarioResult } from "./ruleData";
import type { RoomMechanics } from "./mechanics";
export type XY = { x: number; y: number };
export type Region = XY & { width: number; height: number };
export type ArtProfile = "pixel-art" | "hand-painted" | "vector";
export type Sampling = "inherit" | "nearest" | "linear";
export type StudioAppearance = { mode: "system" | "light" | "dark"; resolved: "light" | "dark" };
export function smooth(profile?: ArtProfile, sampling?: Sampling) {
  return sampling === "linear" || ((!sampling || sampling === "inherit") && (profile === "hand-painted" || profile === "vector"));
}
export interface Pose {
  position?: XY;
  rotation_degrees?: number;
  scale?: XY;
}
export interface RigBone extends Pose {
  id: string;
  parent?: string;
}
export interface RigPart {
  id: string;
  bone: string;
  texture: string;
  size: XY;
  pivot: XY;
  layer: number;
  region?: Region;
}
export interface RigKey extends Pose {
  time: number;
}
export interface RigClip {
  duration: number;
  loop: boolean;
  tracks: Record<string, RigKey[]>;
}
export interface Rig {
  version: 1;
  bones: RigBone[];
  parts: RigPart[];
  clips: Record<string, RigClip>;
}
export function rigChanges(before: Record<string, Rig> = {}, after: Record<string, Rig> = {}) {
  return [...new Set([...Object.keys(before), ...Object.keys(after)])]
    .filter((name) => JSON.stringify(before[name]) !== JSON.stringify(after[name]))
    .map((name) => ({ name, before: before[name] ?? null, after: after[name] ?? null }));
}
export type Tile = { region: Region; collision: "empty" | "solid" | "top" };
export type Clip = { loop: boolean; frames: { region: Region; seconds: number; marker?: string }[] };
export interface Node2D {
  animation_controller?: string;
  sampling?: Sampling;
  rig?: string;
  kind: string;
  name?: string;
  transform: number;
  scene_index?: number;
  layer?: number;
  visible?: boolean;
  texture?: string;
  region?: Region;
  size?: XY;
  pivot?: XY;
  opacity?: number;
  flip_x?: boolean;
  flip_y?: boolean;
  tileset?: { texture: string; tile_width: number; tile_height: number; tiles: Tile[] };
  rows?: number[][];
  collision_layer?: number;
  collision_mask?: number;
  clips?: Record<string, Clip>;
  initial_clip?: string;
}
export type Obj = XY & {
  id: string;
  kind: string;
  width?: number;
  height?: number;
  range?: number;
  speed?: number;
  travelX?: number;
  travelY?: number;
  targetLevel?: string;
  targetArrival?: string;
};
export type MovementField =
  | "speed"
  | "jump"
  | "gravity"
  | "acceleration"
  | "airAcceleration"
  | "braking"
  | "releaseSpeed"
  | "maxFallSpeed"
  | "jumpBuffer"
  | "coyoteTime";
export type MovementPreset = Record<MovementField, number>;
export interface Level {
  version: number;
  id: string;
  name: string;
  width: number;
  height: number;
  asset_root?: string;
  world2d: {
    camera?: { position?: XY; zoom?: number };
    transforms: { position?: XY; rotation_degrees?: number; scale?: XY; parent?: number }[];
    entities: Node2D[];
  };
  objects: Obj[];
  mechanics?: RoomMechanics;
}
export interface Config {
  mechanicBindings?: Record<string, import("./MechanicBindings").MechanicBindingOverride>;
  assetGeneration?: { model:string;effort:string;quality?:string };
  artProfile?: ArtProfile;
  rules?: string;
  starter?: Starter["id"];
  fighterRules?: FighterRules;
  title: string;
  startLevel: string;
  levels: { id: string; path: string }[];
  settings: Record<string, number>;
  movementPreset: string;
  movementPresets: Record<string, MovementPreset>;
  art?: Record<string, string>;
}
export interface Project {
  story?: import("./storyData").Story;
  storyPresets?: import("./storyData").StoryPreset[];
  storySounds?: string[];
  adventure?: import("./adventureData").AdventureSnapshot;
  controllers?: import("./animation").Controllers;
  rigs?: Record<string, Rig>;
  rules?: RuleDocument;
  scenarios?: Scenario[];
  ruleRevision?: string;
  definition?: Starter;
  path: string;
  name: string;
  levels: string[];
  activeLevel: string;
  document: Level;
  config: Config;
  assets: string[];
  assetURLs: Record<string, string>;
  compatibilityNotice?: string;
  documents?: Record<string, Level>;
  artRequests?: ArtRequest[];
}
export type FighterRules = "platform" | "grounded";
export interface Starter {
  id: "bellhop" | "depot" | "sideview" | "platformfighter" | "sideview-action" | "adventure";
  label: string;
  category: string;
  description: string;
  createLabel: string;
  exampleName: string;
  defaultName: string;
  defaultProfile: ArtProfile;
  coverKey?: string;
  format: "rooms" | "continuous";
  modes: ("blank" | "example")[];
  idea: boolean;
  story: boolean;
  matches: boolean;
  fighterRules?: {id: FighterRules; label: string; defaultName: string; defaultProfile: ArtProfile;
    description: string; exampleName: string}[];
  player: string;
  clips: string[];
  kinds: string[];
  artRoles: string[];
  movementFamily: "platformer" | "topdown";
}
export type ProposalKind = "idea" | "room" | "tiles" | "objects" | "doors" | "movement" | "clips" | "rules";
export interface ArtRequest {
  grid?: string;
  target: string;
  prompt: string;
  kind: string;
  width: number;
  height: number;
  transparent: boolean;
}
export interface Proposal {
  conflicts?: string[];
  assetURLs?: Record<string, string>;
  base?: { documents: Record<string, Level>; config: Config; rules?: RuleDocument; scenarios?: Scenario[] };
  rules?: RuleDocument;
  scenarios?: Scenario[];
  ruleResults?: ScenarioResult[];
  expectationChanges?: string[];
  id: string;
  kind: ProposalKind;
  summary: string;
  changes: string[];
  baseHash: string;
  config: Config;
  documents: Record<string, Level>;
  artRequests: ArtRequest[];
  model: string;
  effort: string;
}
export interface Style {
  id: string;
  name: string;
  direction: string;
  palette: string;
  scale: string;
  outline: string;
  shading: string;
  references: string[];
}
export type ArtPlacement =
  | { kind: "sprite" | "background"; room: string }
  | { kind: "replace-sprite"; room: string; entity: string; source: string };
export interface Version {
  placement?: ArtPlacement;
  directionReferences?: {id:string;name:string;file:string}[];
  quality?: string;
  requestReferences?: { id: string; name: string; file: string; width: number; height: number }[];
  id: string;
  target: string;
  url: string;
  prompt: string;
  created: string;
  model: string;
  effort: string;
  styleId: string;
  parentId?: string;
  styleSnapshot?: Style;
  generationMethod?: "image" | "svg";
  sourceURL?: string;
  sourceWidth?: number;
  sourceHeight?: number;
  width: number;
  height: number;
  alpha: boolean;
  transparent?: boolean;
}
export interface ArtState {
  styleReferenceURLs?: Record<string,string>;
  directionReferences?: ArtReference[];
  requestReferences?: ArtReference[];
  styles: Style[];
  library?: Style[];
  versions: Version[];
  models: { id: string; name: string; efforts: string[]; defaultEffort: string }[];
  issue?: string | null;
  defaults: { model: string; effort: string; styleId: string };
  active: Record<string, string>;
}
export interface ArtReference {
  id: string;
  name: string;
  file: string;
  url: string;
  width: number;
  height: number;
}
export interface ArtProgress {
  serial: number;
  projectPath: string;
  target: string;
  startedAt: number;
  elapsedMs: number;
  status: "running" | "ready" | "cancelled" | "failed";
  stage: string;
  label: string;
  percent?: number;
}
declare global {
  interface Window {
    studio: {
      onAppearance?: (cb: (state: StudioAppearance) => void) => () => void;
      onWindowState?: (cb: (state: { canResize: boolean }) => void) => () => void;
      invoke: (command: string, payload?: unknown) => Promise<unknown>;
      onStatus?: (cb: (message: string) => void) => () => void;
      onArtProgress?: (cb: (progress: ArtProgress) => void) => () => void;
    };
  }
}
export async function invoke<T>(command: string, payload?: unknown): Promise<T> {
  if (!window.studio) throw Error("Open Liquidation Studio in its desktop window to access your projects.");
  return (await window.studio.invoke(command, payload)) as T;
}
export function importProjectArtwork(level?: string) {
  return invoke<(Project & { imported: string[] }) | null>("importAsset", { level });
}
export function importedArtworkMessage(files: string[]) {
  return files.length === 1 ? "Imported " + files[0] + "." : "Imported " + files.length + " artwork files.";
}
export const clone = <T>(value: T): T => structuredClone(value);
export type Edit = (action: (level: Level) => void) => void;
export type Tool = "select" | "paint" | "erase" | "fill" | "rectangle" | "place" | "pan";
export function objectKinds(config: Config) {
  return config.starter === "depot"
    ? [
        "spawn",
        "pickup",
        "solid",
        "door",
        "arrival",
        "zone",
        "switch",
        "plate",
        "hazard",
        "checkpoint",
        "goal",
      ]
    : [
        "spawn",
        "chime",
        "checkpoint",
        "goal",
        "beetle",
        "solid",
        "oneway",
        "lift",
        "hazard",
        "door",
        "arrival",
        "zone",
        "switch",
        "plate",
      ];
}
export function uid(label: string, existing: string[]) {
  let k = 1;
  while (existing.includes(label + "-" + k)) k++;
  return label + "-" + k;
}
export function createObject(kind: string, x: number, y: number, existing: Obj[]): Obj {
  const base = {
    id: uid(
      kind,
      existing.map((o) => o.id),
    ),
    kind,
    x,
    y,
  };
  if (["solid", "oneway", "hazard", "zone", "switch", "plate"].includes(kind))
    return { ...base, width: 32, height: ["solid", "zone", "switch"].includes(kind) ? 32 : 12 };
  if (kind === "lift") return { ...base, width: 64, height: 12, travelX: 0, travelY: -64, speed: 40 };
  if (kind === "door") return { ...base, width: 24, height: 32, targetLevel: "", targetArrival: "" };
  return kind === "beetle" ? { ...base, range: 72, speed: 34 } : base;
}
export function transform(level: Level, index: number): DOMMatrix {
  const chain: number[] = [],
    seen = new Set<number>();
  while (Number.isInteger(index) && level.world2d.transforms[index] && !seen.has(index)) {
    seen.add(index);
    chain.unshift(index);
    index = level.world2d.transforms[index].parent as number;
  }
  const matrix = new DOMMatrix();
  for (const i of chain) {
    const t = level.world2d.transforms[i];
    matrix.translateSelf(t.position?.x ?? 0, t.position?.y ?? 0);
    matrix.rotateSelf(t.rotation_degrees ?? 0);
    matrix.scaleSelf(t.scale?.x ?? 1, t.scale?.y ?? 1);
  }
  return matrix;
}
export function recoveryKey(path: string, id: string) {
  return "liquidation-studio:recovery:" + path + ":" + id;
}
export function newLayer(
  level: Level,
  name: string,
  texture: string,
  w: number,
  h: number,
  atlasWidth: number,
  atlasHeight: number,
  sourceWidth = w,
  sourceHeight = h,
): Node2D {
  const tiles: Tile[] = [];
  if (![w, h, sourceWidth, sourceHeight].every((n) => Number.isInteger(n) && n >= 1))
    throw Error("Tile dimensions must be positive whole numbers.");
  for (let y = 0; y + sourceHeight <= atlasHeight; y += sourceHeight)
    for (let x = 0; x + sourceWidth <= atlasWidth; x += sourceWidth)
      tiles.push({ region: { x, y, width: sourceWidth, height: sourceHeight }, collision: "empty" });
  if (!tiles.length) throw Error("The tile dimensions exceed the image size.");
  const transform = level.world2d.transforms.push({}) - 1;
  return {
    kind: "tile_layer",
    name,
    transform,
    layer: 0,
    tileset: { texture, tile_width: w, tile_height: h, tiles },
    collision_layer: 2,
    collision_mask: 1,
    rows: Array.from({ length: Math.ceil(level.height / h) }, () =>
      Array<number>(Math.ceil(level.width / w)).fill(0),
    ),
  };
}
export async function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => resolve(img);
    img.onerror = () => reject(Error("Could not load image."));
    img.src = url;
  });
}
export function errorText(err: unknown) {
  return err instanceof Error ? err.message : String(err);
}
