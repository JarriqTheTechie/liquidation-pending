import {clone, createObject, uid, type Config, type Level, type XY} from "./data";
import {availableName, defaultMovement} from "./movement";
import type {Binding, RuleTemplate} from "./ruleData";
import type {Story} from "./storyData";
import {placedPresets, stageDefinitions, tacticsGrid, type PlacedStage} from "./placedMechanics";
import {stageTravel} from "./stageViewport";
import {mechanicRows, mechanicTarget, type MechanicSelection} from "./viewportItems";
import {advancedMechanics, characterSetup, mechanicSetup, requiresSetup, type Difficulty, type ObjectSocket, type Perception, type PhysicalObject,
  type PlayerData, type RoomFeature, type RoomSurface} from "./advancedMechanics";

export type EnemyBehavior = "patrol" | "chase" | "flee" | "guard" | "follow" | "escort";
export type RoomEnemy = {
  id: string;
  behavior: EnemyBehavior;
  x: number;
  y: number;
  health: number;
  speed: number;
  range: number;
  damage: number;
  entity?: string;
  path?: "near" | "far";
  perception?: Perception;
  followDistance?: number;
  destination?: {x: number; y: number};
  arrivalRadius?: number;
};
export type RoomCombat = {
  health?: number;
  meleeDamage?: number;
  projectileDamage?: number;
  cooldown?: number;
  knockback?: number;
  respawnDelay?: number;
};
export type RoomPushProp = {
  id: string;
  x: number;
  y: number;
  width: number;
  height: number;
  speed: number;
};
export type RoomMechanics = {
  combat?: RoomCombat;
  enemies?: RoomEnemy[];
  waves?: {count: number; delay: number};
  props?: RoomPushProp[];
  objects?: PhysicalObject[];
  sockets?: ObjectSocket[];
  surfaces?: RoomSurface[];
  features?: RoomFeature[];
  player?: PlayerData;
  difficulty?: Difficulty;
  stages?: PlacedStage[];
  graphics?: Record<string,string>;
};

export type MechanicDraft = {doc: Level; config: Config; story?: Story};
export type NativeMechanic = RuleTemplate & {
  apply: (draft: MechanicDraft, values: Record<string, unknown>) => void;
  capabilities?: string[];
};

export const mechanicGroups = [
  "Movement & camera", "Routes & vehicles", "Traversal", "Objects & surfaces", "Physics puzzles", "Interaction",
  "Health & combat", "Enemy behavior", "Items & economy", "Progression", "Game loops", "Tactics & board games",
  "Multiplayer", "My presets",
] as const;
type Group = typeof mechanicGroups[number];

function numeric(id: string, label: string, defaultValue: number, min = 0, step = 1): Binding {
  return {id, label, kind: "decimal", defaultValue, min, step};
}

function setting(config: Config, id: string, label: string, fallback: number, min = 0, step = 1): Binding {
  return numeric(id, label, config.settings[id] ?? fallback, min, step);
}

function number(values: Record<string, unknown>, field: Binding): number {
  const value = values[field.id] ?? field.defaultValue;
  if (typeof value !== "number" || !Number.isFinite(value) || value < (field.min ?? 0) ||
      (field.kind === "number" && !Number.isInteger(value))) {
    throw Error("Enter a valid value for " + field.label + ".");
  }
  return value;
}

function roomIds(doc: Level) {
  return [
    ...doc.objects.map(object=>object.id),
    ...doc.world2d.entities.map(entity=>entity.name??""),
    ...(doc.mechanics?.enemies??[]).map(enemy=>enemy.id),
    ...(doc.mechanics?.props??[]).map(prop=>prop.id),
    ...(doc.mechanics?.objects??[]).map(prop=>prop.id),
    ...(doc.mechanics?.sockets??[]).map(socket=>socket.id),
    ...(doc.mechanics?.surfaces??[]).map(surface=>surface.id),
    ...(doc.mechanics?.features??[]).map(feature=>feature.id),
    ...(doc.mechanics?.stages??[]).map(stage=>stage.id),
    ...(doc.mechanics?.player?.powerUps??[]).map(powerUp=>powerUp.id),
    ...(doc.mechanics?.player?.effects??[]).map(effect=>effect.id),
    ...(doc.mechanics?.player?.equipment??[]).map(gear=>gear.id),
  ];
}

export function mechanicClonePosition(doc: Level, item: MechanicSelection): XY | undefined {
  const row = mechanicTarget(doc,item);
  if (!row) return;
  const feature = item.kind==="feature" ? doc.mechanics?.features?.find(value=>value.id===item.id) : undefined;
  const stage = item.kind==="stage" ? doc.mechanics?.stages?.find(value=>value.id===item.id) : undefined;
  if (feature?.kind==="race-start" || stage && stageDefinitions(doc,stage.kind)?.singleton) return;
  const width = "width" in row ? Number(row.width??0) : 0;
  const height = "height" in row ? Number(row.height??0) : 0;
  if (stage && ["tactics-unit","movement-cost"].includes(stage.kind)) {
    const grid = tacticsGrid(doc.mechanics?.stages??[]);
    for (const cell of grid?.cells??[]) {
      const x = cell.x-width/2, y = cell.y-height/2;
      if (x<0 || y<0 || x+width>doc.width || y+height>doc.height) continue;
      if (stage.kind==="tactics-unit" && !cell.occupied && !cell.blocked) return {x,y};
      if (stage.kind==="movement-cost" && !cell.painted && (Number(stage.cost??2)!==0 ||
          !grid?.cells.some(other=>other.occupied && other.x>=x && other.x<x+width &&
            other.y>=y && other.y<y+height))) return {x,y};
    }
    return;
  }
  const travel = stage ? stageTravel(doc,stage.id) : {x:0,y:0};
  function offset(value: number, limit: number, size: number, movement: number) {
    const min = Math.max(0,-movement), max = limit-size-Math.max(0,movement);
    return Math.min(max,value+12)>value ? Math.min(max,value+12) : Math.max(min,value-12);
  }
  return {x:offset(row.x,doc.width,width,travel.x),y:offset(row.y,doc.height,height,travel.y)};
}

export function cloneMechanic(doc: Level, item: MechanicSelection, position: XY, reserved: string[]): MechanicSelection {
  const rows = mechanicRows(doc,item.kind);
  const original = rows?.find(row=>row.id===item.id);
  if (!rows || !original) return item;
  const ids = [...roomIds(doc),...reserved];
  const id = uid(item.id,ids);
  const copy = Object.assign(clone(original),position,{id});
  if (item.kind==="enemy" && "entity" in copy && typeof copy.entity==="string" && copy.entity) {
    const entityName = copy.entity;
    const entity = doc.world2d.entities.find(row=>row.name===entityName);
    const transform = entity && doc.world2d.transforms[entity.transform];
    if (entity && transform) {
      const node = clone(entity), placement = clone(transform);
      node.name = uid(entityName,[...ids,id]);
      delete node.scene_index;
      placement.position = {x:(transform.position?.x??0)+position.x-original.x,
        y:(transform.position?.y??0)+position.y-original.y};
      node.transform = doc.world2d.transforms.push(placement)-1;
      doc.world2d.entities.push(node);
      copy.entity = node.name;
    }
  }
  if (item.kind==="feature" && "kind" in copy && copy.kind==="race-split") {
    const gates = doc.mechanics?.features?.filter(row=>row.kind==="race-split")??[];
    Object.assign(copy,{order:Math.max(0,...gates.map(row=>row.order??1))+1});
  }
  const placements: (typeof copy)[] = rows;
  placements.push(copy);
  const graphics = doc.mechanics?.graphics;
  if (graphics) for (const [key,file] of Object.entries(graphics)) {
    if (key===item.id || key.startsWith(item.id+"/")) graphics[id+key.slice(item.id.length)] = file;
  }
  return {kind:item.kind,id};
}

const baseSetup = {
  "top-down-movement": mechanicSetup("Set the speed and acceleration on the player movement profile. Move with WASD, arrow keys or the left stick.",
    "Uses the starter’s existing player artwork and controller."),
  "platformer-movement": mechanicSetup("Set run speed and jump speed. Use A/D or Left/Right to move and Space to jump in rooms that allow jumping.",
    "Uses the starter’s existing player artwork and controller.", "Add walk and jump clips to the player’s animation controller for a custom look."),
  sprint: mechanicSetup("Set a multiplier above 1. While moving, hold Shift or press and hold the left stick.",
    "Uses the player already in the room.", "Add Stamina to charge a cost per second of sprinting."),
  dodge: mechanicSetup("Set the burst speed, duration and cooldown. Move in the desired direction and tap Ctrl or the gamepad Back button.",
    "Uses the player already in the room."),
  "camera-follow": mechanicSetup("Choose how quickly the camera catches up. Move the player through a room larger than the viewport to see the follow response.",
    "Uses the room camera and the existing player as its target."),
  "camera-bounds": mechanicSetup("Set the room’s width and height in Scene. Move toward a room edge with a following camera to test the limit.",
    "The camera uses the room dimensions as its boundary."),
  health: mechanicSetup("Set maximum HP. Combat damage reduces the current value.",
    "The engine displays the player’s health in the HUD.", "Add a room enemy with contact damage above zero to test damage by touching it."),
  melee: mechanicSetup("Set melee damage above zero. Press J or the left shoulder button to strike. To hit a hostile room enemy, face it within striking distance.",
    "The engine supplies a slash sprite."),
  projectile: mechanicSetup("Set projectile damage above zero. Face the firing direction and press K or click the right stick. A hostile room enemy in the shot’s path takes damage.",
    "The engine supplies the projectile sprite."),
  cooldown: requiresSetup("Enable Melee hit or Projectile in this room.", "Hold J or K to test the interval between attacks.",
    "Uses the visual effect of the enabled attack."),
  knockback: requiresSetup("Place a hostile room enemy and set a knockback distance above zero.",
    "Let a damaging enemy touch the player, or hit the enemy with an enabled melee or projectile attack. Leave room for the target to move.",
    "Uses the affected actor’s existing artwork and collision body."),
  respawn: mechanicSetup("Place the room spawn on reachable ground. Let a room enemy deplete the player’s HP to test the respawn delay.",
    "The player’s existing artwork returns when the respawn completes.", "Add a checkpoint to choose a later return position."),
  "push-pull": mechanicSetup("Place the crate where the player can reach its side. Hold G or the right shoulder button and move toward or away from the crate.",
    "The engine creates a wooden crate sprite and a solid collision box."),
  "enemy-patrol": characterSetup("Place its starting point on a clear stretch of ground. Set its speed, horizontal patrol range and contact damage."),
  "enemy-chase": characterSetup("Place the enemy within reach of the player’s route. Approach within its range with a clear line of sight to start pursuit."),
  "enemy-flee": characterSetup("Give the enemy open space behind it. Approach within its range and line of sight to make it retreat."),
  "enemy-guard": characterSetup("Place the enemy at its post and set its range. Enter the guarded area, then leave it to test the return to the post."),
  "enemy-waves": requiresSetup("Place at least one hostile room enemy and give the player a way to defeat it, such as Melee hit or Projectile.",
    "Defeat all hostile enemies to start the next wave after the configured delay.",
    "Each wave reuses the placed enemies and their artwork."),
  conversation: mechanicSetup("Choose a reachable position, speaker and opening line. Press E near the speaker to talk. Press Enter, E or Space to advance.",
    "The engine supplies the dialogue panel and text.", "Place a character sprite at the interaction point to show who is speaking."),
  "branching-conversation": mechanicSetup("Choose a speaker, opening line and two choices. Press E at the interaction point, select a choice with Up/Down, then confirm with Enter.",
    "The dialogue panel displays the choices.", "Edit each choice’s response and destination in Gameplay → Conversations."),
} as const;

export function nativeMechanics(config: Config, doc: Level, story?: Story): NativeMechanic[] {
  const presets: NativeMechanic[] = [];
  const setup = {...baseSetup, checkpoint: mechanicSetup(
    "Place the checkpoint on the player’s route. Enter it during play, then test the return position after defeat.",
    config.starter === "bellhop" ? "Bellhop supplies a checkpoint flag." : undefined,
    config.starter === "depot" ? "Place a scene sprite at the checkpoint to give it a visible landmark." : undefined)};
  type PresetId = keyof typeof setup;
  function add(id: PresetId, name: string, mechanicGroup: Group, description: string, bindings: Binding[],
      change: (draft: MechanicDraft, values: Record<string, number>) => void, capabilities?: string[]) {
    presets.push({
      id, nativePreset: id, name, mechanicGroup, description, setup: setup[id], bindings, capabilities,
      apply: (draft, values) => change(draft, Object.fromEntries(bindings.map(field => [field.id, number(values, field)]))),
    });
  }
  const topDown = config.starter === "depot";
  const basic = topDown ? {speed: 140, acceleration: 850, braking: 1050} : {...defaultMovement};
  const fields = topDown
    ? [numeric("speed", "Walk speed (px/s)", basic.speed, 1), numeric("acceleration", "Acceleration (px/s²)", basic.acceleration, 1)]
    : [numeric("speed", "Run speed (px/s)", basic.speed, 1), numeric("jump", "Jump speed (px/s)", defaultMovement.jump, 1)];
  const heading = topDown ? "Top-down movement" : "Platformer movement";
  add(topDown ? "top-down-movement" : "platformer-movement", heading, "Movement & camera",
    "Apply a player movement profile. Fine-tune it in Gameplay settings.", fields, ({config: draft}, values) => {
      const name = availableName(heading, draft.movementPresets);
      const profile = {...basic, ...values};
      // The imported game format distinguishes the families by the jump field.
      draft.movementPresets[name] = profile as Config["movementPresets"][string];
      draft.movementPreset = name;
    });

  if (!["depot", "bellhop", "sideview", "sideview-action"].includes(config.starter ?? "")) return presets;
  function settings(id: PresetId, name: string, description: string, bindings: Binding[], enable = "") {
    add(id, name, "Movement & camera", description, bindings, ({config: draft}, values) => {
      Object.assign(draft.settings, values);
      if (enable) draft.settings[enable] = 1;
    });
  }
  settings("sprint", "Sprint", "Hold Sprint while moving for a speed boost.",
    [numeric("sprintMultiplier", "Speed multiplier", config.settings.sprintMultiplier > 1 ? config.settings.sprintMultiplier : 1.55, 1, .05)]);
  settings("dodge", "Dodge", "Use Dodge for a burst in your movement direction.",
    [numeric("dodgeSpeed", "Dodge speed (px/s)", config.settings.dodgeSpeed > 0 ? config.settings.dodgeSpeed : 380, 1),
     setting(config, "dodgeDuration", "Duration (s)", .16, .01, .01),
     setting(config, "dodgeCooldown", "Recovery (s)", .55, 0, .05)]);
  settings("camera-follow", "Camera follow", "Follow the player with a configurable response.",
    [setting(config, "cameraFollow", "Follow response", 10, .01, .25)], "cameraFollowEnabled");
  settings("camera-bounds", "Camera bounds", "Keep the game camera inside the authored room dimensions.",
    [], "cameraBoundsEnabled");

  const combat = doc.mechanics?.combat ?? {};
  function combatSettings(id: PresetId, name: string, description: string, fields: Binding[]) {
    add(id, name, "Health & combat", description, fields, ({doc: draft}, values) => {
      const mechanics = (draft.mechanics ??= {});
      mechanics.combat = {...mechanics.combat, ...values};
    }, id==="projectile"?["combat","weapons"]:["combat"]);
  }
  combatSettings("health", "Health and damage", "Give the player health and make contact with enemies deal damage.",
    [numeric("health", "Maximum health", combat.health ?? 5, 1)]);
  combatSettings("melee", "Melee hit", "Add a close-range attack.",
    [numeric("meleeDamage", "Melee damage", combat.meleeDamage ?? 1, 0)]);
  combatSettings("projectile", "Projectile", "Add a ranged attack.",
    [numeric("projectileDamage", "Projectile damage", combat.projectileDamage ?? 1, 0)]);
  combatSettings("cooldown", "Attack cooldown", "Set the time before the player can attack again.",
    [numeric("cooldown", "Attack cooldown (s)", combat.cooldown ?? .32, .01, .01)]);
  combatSettings("knockback", "Knockback", "Displace actors when an attack lands.",
    [numeric("knockback", "Knockback distance (px)", combat.knockback ?? 20)]);
  combatSettings("respawn", "Respawn", "Restore the player at the active checkpoint or the room spawn after defeat.",
    [numeric("respawnDelay", "Respawn delay (s)", combat.respawnDelay ?? .65, 0, .05)]);

  const spawn = doc.objects.find(object => object.kind === "spawn");
  const point = {x: Math.max(0, Math.min(doc.width, (spawn?.x ?? doc.width / 2) + 64)),
    y: Math.max(0, Math.min(doc.height, spawn?.y ?? doc.height / 2))};
  if (config.starter === "depot" || config.starter === "bellhop") {
    add("checkpoint", "Checkpoint", "Progression", "Place a checkpoint that restores progress and sets the respawn point.",
      [numeric("x", "Position X", point.x), numeric("y", "Position Y", point.y)],
      ({doc: draft}, {x,y})=>{
        if (x > draft.width || y > draft.height) throw Error("Place the checkpoint inside the room.");
        draft.objects.push(createObject("checkpoint",x,y,draft.objects));
      });
  }
  if (story) for (const branching of [false,true]) {
    const id = branching ? "branching-conversation" : "conversation";
    const talkFields: Binding[] = [
      {id:"speaker",label:"Speaker",kind:"text",defaultValue:"Guide"},
      {id:"line",label:"Opening line",kind:"text",defaultValue:branching?"Which way are you headed?":"Good to see you."},
      numeric("x","Position X",point.x),numeric("y","Position Y",point.y),
    ];
    if (branching) talkFields.push(
      {id:"first",label:"First choice",kind:"text",defaultValue:"Tell me about this place"},
      {id:"second",label:"Second choice",kind:"text",defaultValue:"See you later"},
    );
    presets.push({id,nativePreset:id,setup:setup[id],name:branching?"Dialogue choices":"Talk to a character",
      mechanicGroup:branching?"Progression":"Interaction",
      bindings:talkFields, description:"Place a conversation in the room and edit its full dialogue in Gameplay → Conversations.",
      apply:({doc:draft,story:current},values)=>{
        if (!current) throw Error("Open a story project to add a conversation.");
        const label = String(values.speaker ?? "").trim(), line = String(values.line ?? "").trim();
        const x=Number(values.x), y=Number(values.y);
        if (!label || !line || !Number.isFinite(x) || !Number.isFinite(y) || x<0 || y<0 || x>draft.width || y>draft.height)
          throw Error("Choose a speaker, opening line, and position inside the room.");
        const conversation = uid(id,Object.keys(current.conversations));
        const nodes: Story["conversations"][string]["nodes"] = {start:{speaker:label,text:line}};
        if (branching) {
          const first = String(values.first ?? "").trim(), second = String(values.second ?? "").trim();
          if (!first || !second) throw Error("Give both choices a label.");
          nodes.start.choices = [{id:"ask",text:first,next:"answer"},{id:"leave",text:second,next:null}];
          nodes.answer = {speaker:label,text:"Take a look around. There is plenty to discover."};
        }
        current.conversations[conversation] = {start:"start",nodes};
        const room = (current.rooms[draft.id] ??= {});
        const interactions = (room.interactions ??= []);
        const existing = [...draft.objects.map(object=>object.id), ...draft.world2d.entities.map(entity=>entity.name??""),
          ...interactions.map(interaction=>interaction.id)];
        interactions.push({id:uid("talk",existing),label:"Talk to "+label,x,y,radius:32,conversation});
      },
    });
  }
  add("push-pull", "Push or pull an object", "Interaction", "Hold Grip crate beside the crate and move to push or pull it.",
    [numeric("x", "Position X", Math.max(0,Math.min(doc.width-24,point.x-12))),
     numeric("y", "Position Y", Math.max(0,Math.min(doc.height-24,point.y-12))),
     numeric("width", "Crate width", 24, 1), numeric("height", "Crate height", 24, 1),
     numeric("speed", "Push speed (px/s)", 70, 1)],
    ({doc: draft}, {x,y,width,height,speed}) => {
      if (x + width > draft.width || y + height > draft.height) throw Error("Place the entire crate inside the room.");
      const mechanics = (draft.mechanics ??= {});
      const props = (mechanics.props ??= []);
      const id = uid("crate", roomIds(draft));
      props.push({id,x,y,width,height,speed});
    });
  for (const [behavior, name, description] of [
    ["patrol", "Patrol enemy", "Pace around a position and hurt the player on contact."],
    ["chase", "Chase enemy", "Pursue the player within detection range."],
    ["flee", "Fleeing enemy", "Retreat when the player approaches."],
    ["guard", "Guard enemy", "Hold a position and damage players who approach."],
  ] as const) {
    add(`enemy-${behavior}`, name, "Enemy behavior", description, [
      numeric("x", "Position X", point.x), numeric("y", "Position Y", point.y),
      numeric("health", "Enemy health", 3, 1), numeric("speed", "Speed (px/s)", 40),
      numeric("range", "Range (px)", 72, 1), numeric("damage", "Contact damage", 1),
    ], ({doc: draft}, values) => {
      const mechanics = (draft.mechanics ??= {});
      const enemies = (mechanics.enemies ??= []);
      if (values.x > draft.width || values.y > draft.height) throw Error("Place the enemy inside the room.");
      const id = uid(behavior + "-enemy", roomIds(draft));
      enemies.push({id, behavior, x: values.x, y: values.y, health: values.health,
        speed: values.speed, range: values.range, damage: values.damage});
    }, ["combat"]);
  }
  add("enemy-waves", "Enemy waves", "Enemy behavior", "Repeat the enemies in this room after each wave is defeated.",
    [numeric("count", "Number of waves", doc.mechanics?.waves?.count ?? 3, 1),
     numeric("delay", "Time between waves (s)", doc.mechanics?.waves?.delay ?? 1, 0, .1)],
    ({doc: draft}, {count, delay}) => {
      if (!Number.isInteger(count)) throw Error("Choose a whole number of waves.");
      if (!draft.mechanics?.enemies?.some(enemy=>enemy.behavior!=="follow"&&enemy.behavior!=="escort"))
        throw Error("Place at least one hostile enemy in this room first.");
      draft.mechanics.waves = {count, delay};
    }, ["combat","encounters"]);
  presets.push(...advancedMechanics(doc,point,(draft,id)=>uid(id,roomIds(draft)),topDown));
  presets.push(...placedPresets(doc,point,topDown,(draft,id)=>uid(id,roomIds(draft))));
  return presets;
}
