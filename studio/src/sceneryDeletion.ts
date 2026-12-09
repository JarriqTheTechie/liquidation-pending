import type { Level, Node2D } from "./data";
import type { Story } from "./storyData";
import {sceneSlot} from "./roomPhysics";
import {playsSequence, roomUsesSequence} from "./StoryRemoval";
import type {RuleDocument} from "./ruleData";

export type SceneryUse = {
  label: string;
  editor: "Scene" | "Combat" | "Sequences";
  section?: string;
  record?: string;
};

export function sceneryUses(room: Level, node: Node2D, story?: Story, player?: string, rules?:RuleDocument): SceneryUse[] {
  const name = node.name;
  if (!name) return [];
  const uses: SceneryUse[] = [];
  const scene = story?.rooms[room.id];
  if (name === player) uses.push({label: "Player artwork", editor: "Scene"});
  if (scene?.depth?.tiles?.[name] && node.kind === "tile_layer")
    uses.push({label: "Room path assignment", editor: "Scene", section: "Path assignments"});
  if (scene?.scenery?.some(item => item.entity === name))
    uses.push({label: "Scenery motion for " + name, editor: "Scene", section: name});
  for (const item of scene?.interactions ?? []) {
    if (item.target === name)
      uses.push({label: "Interaction " + (item.label || item.id), editor: "Scene", section: item.id});
  }
  for (const item of [...(scene?.shooting?.targets ?? []), ...(scene?.shooting?.pickups ?? [])]) {
    if (item.entity === name)
      uses.push({label: "Shooting marker " + item.id, editor: "Scene", section: "Targets and pickups"});
  }
  for (const [id, cues] of Object.entries(story?.sequences ?? {})) {
    const linked = Object.values(story!.rooms).some(entry=>entry.interactions?.some(item=>item.sequence===id)) ||
      rules?.rules.some(rule=>playsSequence(rule,id));
    if (linked && !roomUsesSequence(story!,id,room.id,rules)) continue;
    if (cues.some(cue => ["move", "animation", "shake"].includes(cue.kind) && cue.target === name))
      uses.push({label: "Sequence " + id, editor: "Sequences", record: id});
  }
  for (const [id, fighter] of Object.entries(story?.combat?.fighters ?? {})) {
    if (fighter.entity === name && Object.values(story?.combat?.encounters ?? {}).some(
      encounter => encounter.room === room.id && (encounter.player === id || encounter.rival === id),
    )) uses.push({label: "Fighter " + (fighter.name || id), editor: "Combat", record: id});
  }
  return uses;
}

export function removeSceneArtwork(room: Level, index: number) {
  const entities = room.world2d.entities;
  const slot = sceneSlot(room,index);
  if (room.world2d.colliders) {
    room.world2d.colliders=room.world2d.colliders.filter(collider=>collider.entity!==slot);
    for(const collider of room.world2d.colliders) if(collider.entity>slot) collider.entity--;
  }
  entities.splice(index, 1);
  for (const node of entities) {
    if (node.scene_index !== undefined && node.scene_index > slot) node.scene_index--;
  }
}
