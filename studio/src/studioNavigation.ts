import { useWorkflowHistory } from "./workflowHistory";
import type { ArtPurpose } from "./Art";
import type { Tool } from "./data";
import type { RuleSection } from "./ruleData";
import type { AnimationLocation } from "./animation";

export interface RuleLocation {
  section: RuleSection;
  clause: "Rule inspector" | "Trigger" | "Conditions" | "Actions" | "Alternate actions";
  statePurpose: "Variables" | "Starting state" | "Hooks";
  issuesOpen: boolean;
  selected: string;
  scenario: string;
  refObject: string;
  dependency: boolean;
}
export const initialRuleLocation: RuleLocation = {
  section: "Event sheet",
  clause:"Rule inspector",
  statePurpose:"Variables",
  issuesOpen: false,
  selected: "",
  scenario: "",
  refObject: "",
  dependency: false,
};
export interface StudioLocation {
  workspace: "home" | "level" | "rules" | "art" | "animation" | "settings" | "playtest" | "conversations" | "sequences" | "combat" | "interface" | "audio" | "worldmap";
  project?: string;
  room?: string;
  label: string;
  tab: "Rooms" | "Assets" | "Tiles" | "Objects" | "Clips" | "Rigs";
  tool: Tool;
  layer: number;
  tile: number;
  sprite: number;
  selected: string;
  asset: string;
  artTab: ArtPurpose;
  drawer: "Browser" | "Inspector";
  homePurpose: "Open" | "New";
  buildPurpose: "Rooms" | "Tiles" | "Objects" | "Assets" | "Scene" | "Scene settings" | "Scenery";
  animationPurpose: "Clips & Poses" | "Controller" | "Preview";
  settingsPurpose: "Project" | "Movement" | "Controls" | "Camera" | "Campaign" | "Artwork";
  playPurpose: "Run" | "Scenarios" | "Live Trace" | "Issues";
  tracePurpose: "Rules" | "Animation";
  resumeAuthor: boolean;
  rules: RuleLocation;
  animation: AnimationLocation;
}
function locationKey(r: StudioLocation) {
  if (r.workspace === "home") return "home/"+r.homePurpose;
  if (r.workspace === "level") return JSON.stringify([r.workspace, r.room, r.buildPurpose, r.tab, r.tab==="Rooms"||r.tab==="Assets"?"":r.drawer, r.tab==="Objects"?r.selected:r.tab==="Tiles"?r.layer:r.buildPurpose==="Scenery"?r.sprite:undefined]);
  if (r.workspace === "art") return JSON.stringify([r.workspace, r.asset, r.artTab]);
  if (r.workspace === "settings") return JSON.stringify([r.workspace,r.settingsPurpose]);
  if (r.workspace === "conversations" || r.workspace === "sequences" || r.workspace === "combat" || r.workspace === "interface" || r.workspace === "audio" || r.workspace === "worldmap") return r.workspace;
  if (r.workspace === "playtest") return JSON.stringify([r.workspace,r.playPurpose,r.playPurpose==="Live Trace"?r.tracePurpose:r.playPurpose==="Scenarios"?r.rules.scenario:""]);
  if (r.workspace === "animation") return JSON.stringify([r.workspace,r.room,r.animationPurpose,
    r.animationPurpose==="Clips & Poses"?[r.tab,r.sprite,r.drawer]:[r.animation.actor,r.animation.section]]);
  const { section, issuesOpen, dependency, selected, scenario, refObject } = r.rules;
  return JSON.stringify([
    "rules",
    section,
    issuesOpen,
    section === "Event sheet"
      ? [dependency, dependency ? refObject : [selected,r.rules.clause]]
      : section==="State" ? r.rules.statePurpose : section === "Scenarios"
        ? scenario
        : "",
  ]);
}
/** Keep view navigation independent of project undo/redo and unsaved documents. */
export function useStudioBack(
  route: StudioLocation,
  restore: (route: StudioLocation) => Promise<void>,
  overlay: { label: string; dismiss: () => void } | null,
  notify: (message: string) => void,
  blocked: boolean,
) {
  return useWorkflowHistory(route, locationKey, route.project ?? "", restore, overlay, notify, blocked,
    route.workspace === "home" ? undefined : { label: "Projects", run: () => restore({...route, workspace:"home", homePurpose:"Open", label:"Projects"}) });
}
