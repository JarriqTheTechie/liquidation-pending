import { uid, type Level, type SceneName } from "./data";
import type { MechanicDraft, NativeMechanic, RoomEnemy, RoomMechanics } from "./mechanics";
import type { Binding, RuleTemplate } from "./ruleData";

type SetupNotes = NonNullable<RuleTemplate["setup"]>;

export function mechanicSetup(inPlay: string, included?: string, optional?: string): SetupNotes {
  const notes: SetupNotes = [{kind: "controls", text: included ? inPlay + " " + included : inPlay}];
  if (optional) notes.push({kind: "optional", text: optional});
  return notes;
}

export function requiresSetup(requirement: string, inPlay: string, included: string, optional?: string): SetupNotes {
  return [{kind:"setup", text:requirement}, ...mechanicSetup(inPlay, included, optional)];
}

export function characterSetup(inPlay: string, visual = "The engine supplies the enemy sprite."): SetupNotes {
  return mechanicSetup(inPlay, visual,
    "For custom art, add a named sprite or cutout rig to the room and select it under Artwork in the character inspector.");
}

export type RoomRectangle = SceneName & {id: string; x: number; y: number; width: number; height: number};
export type PhysicalObject = RoomRectangle & {
  carryable?: boolean; breakable?: boolean; stackable?: boolean; throwSpeed?: number; breakSpeed?: number;
};
export type ObjectSocket = RoomRectangle & {accepts?: string};
export type SurfaceKind = "conveyor" | "ice" | "mud" | "water" | "buoyancy" | "bounce" | "gravity";
export type RoomSurface = RoomRectangle & {kind: SurfaceKind; strength?: number; vx?: number; vy?: number};
export type FeatureKind = "hold" | "charge" | "timing" | "resource" | "craft" | "build" | "loot" | "race-start" |
  "race-split" | "spawn" | "variant";
export type RoomFeature = RoomRectangle & {kind: FeatureKind; label?: string; duration?: number; minimum?: number;
  period?: number; window?: number; amount?: number; item?: string; itemB?: string; cost?: number; costB?: number;
  costItem?: string; costItemB?: string; weight?: number; weightB?: number; seed?: number; alternateX?: number;
  laps?: number; order?: number};
export type PlayerEffect = {id: string; duration: number; trigger?: "hit" | "manual"; damagePerSecond?: number;
  healingPerSecond?: number; damageMultiplier?: number; damageResistance?: number};
export type PlayerPowerUp = PlayerEffect & SceneName & {x: number; y: number; radius?: number};
export type PlayerGear = {id: string; item: string; slot: string; durability?: number;
  damageMultiplier?: number; damageResistance?: number};
export type PlayerData = {
  stamina?: {capacity?: number; regeneration?: number; attackCost?: number; sprintDrain?: number};
  shield?: {capacity?: number; regeneration?: number; rechargeDelay?: number};
  healing?: {amount?: number; cooldown?: number};
  damageResistance?: number; effects?: PlayerEffect[]; powerUps?: PlayerPowerUp[]; equipment?: PlayerGear[];
};
export type Perception = {sightRange?: number; hearingRange?: number; noticeSeconds?: number;
  searchSeconds?: number; helpRange?: number; returnToPost?: boolean};
export type Difficulty = {enemyHealth?: number; enemySpeed?: number; enemyDamage?: number};

export type MechanicField = {id: string; label: string; initial: number | string; min?: number; max?: number;
  step?: number; whole?: boolean};
const n=(id:string,label:string,initial:number,min=0,step=1,max?:number):MechanicField=>({id,label,initial,min,step,max});
const integer=(id:string,label:string,initial:number,min=1):MechanicField=>({...n(id,label,initial,min),whole:true});
const t=(id:string,label:string,initial:string):MechanicField=>({id,label,initial});

export const playerFields = {
  stamina: [n("capacity","Stamina capacity",100,1), n("regeneration","Recovery per second",15),
    n("attackCost","Stamina per attack",8), n("sprintDrain","Stamina per second while sprinting",12)],
  shield: [n("capacity","Shield capacity",3,1), n("regeneration","Recharge per second",1,0,.1),
    n("rechargeDelay","Recharge delay (s)",2,0,.1)],
  healing: [n("amount","Health restored",2,.01,.1), n("cooldown","Heal cooldown (s)",4,0,.1)],
  resistance: [n("damageResistance","Damage resistance (0 to 1)",.25,0,.05,1)],
  effects: [n("duration","Duration (s)",5,.01,.1), n("damagePerSecond","Damage per second",.5,0,.1),
    n("healingPerSecond","Healing per second",0,0,.1), n("damageMultiplier","Attack damage multiplier",1,0,.1),
    n("damageResistance","Damage resistance (0 to 1)",0,0,.05,1)],
  powerUps: [n("duration","Duration (s)",6,.01,.1), n("radius","Pickup radius",20,1),
    n("damageMultiplier","Attack damage multiplier",1.5,0,.1), n("damageResistance","Damage resistance (0 to 1)",0,0,.05,1),
    n("healingPerSecond","Healing per second",0,0,.1)],
  equipment: [t("item","Inventory item ID","armor"), t("slot","Equipment slot","armor"),
    n("damageMultiplier","Attack damage multiplier",1,0,.1), n("damageResistance","Damage resistance (0 to 1)",.2,0,.05,1)],
};
export const perceptionFields = [n("sightRange","Sight range",140), n("hearingRange","Hearing range",72),
  n("noticeSeconds","Detection time (s)",.7,.01,.05), n("searchSeconds","Search time (s)",3,0,.1),
  n("helpRange","Call for help radius",0)];
export const difficultyFields = [n("enemyHealth","Enemy health multiplier",1.5,.01,.1),
  n("enemySpeed","Enemy speed multiplier",1.1,0,.1), n("enemyDamage","Enemy damage multiplier",1.25,0,.1)];
export const objectFields = [n("throwSpeed","Throw speed (px/s)",300,1), n("breakSpeed","Break impact speed",190,1)];

type Definition = {name: string; group: string; help: string; fields?: MechanicField[]};
export const surfaces: Record<SurfaceKind, Definition> = {
  conveyor:{name:"Conveyor belt",group:"Objects & surfaces",help:"Carry actors along a floor area at a fixed speed.",
    fields:[n("strength","Flow multiplier",1,.01,.1),n("vx","Flow X (px/s)",70,-10000),n("vy","Flow Y (px/s)",0,-10000)]},
  ice:{name:"Slippery ice",group:"Objects & surfaces",help:"Reduce traction so characters slide after releasing movement.",
    fields:[n("strength","Traction multiplier",.22,.01,.01)]},
  mud:{name:"Mud and slow terrain",group:"Objects & surfaces",help:"Reduce movement speed inside this surface.",
    fields:[n("strength","Speed multiplier",.55,.01,.01)]},
  water:{name:"Water and current",group:"Objects & surfaces",help:"Slow movement and apply a current through the area.",
    fields:[n("strength","Speed multiplier",.62,.01,.01),n("vx","Current X (px/s)",35,-10000),n("vy","Current Y (px/s)",0,-10000)]},
  buoyancy:{name:"Buoyancy zone",group:"Objects & surfaces",help:"Make actors and loose objects float inside the selected area.",
    fields:[n("strength","Buoyancy",1.2,.01,.1)]},
  bounce:{name:"Bounce pad",group:"Objects & surfaces",help:"Launch characters upward when they step on the pad.",
    fields:[n("strength","Launch speed (px/s)",320,1)]},
  gravity:{name:"Gravity zone",group:"Objects & surfaces",help:"Scale gravity for characters and loose objects inside this area.",
    fields:[n("strength","Gravity multiplier",.5,0,.1)]},
};
export const features: Record<FeatureKind, Definition> = {
  hold:{name:"Hold to interact",group:"Interaction",help:"Hold E or the west button to finish the interaction.",
    fields:[n("duration","Hold duration (s)",1.2,.001,.1)]},
  charge:{name:"Charge and release",group:"Interaction",help:"Hold E or the west button to charge, then release after reaching the minimum.",
    fields:[n("duration","Full charge (s)",1.2,.001,.1),n("minimum","Minimum charge (s)",.35,0,.05)]},
  timing:{name:"Timed button challenge",group:"Interaction",help:"Press E or the west button within the active timing window.",
    fields:[n("period","Cycle duration (s)",1.4,.001,.1),n("window","Press window (s)",.3,.001,.05)]},
  resource:{name:"Gather resources",group:"Items & economy",help:"Place a station that grants an inventory item on interaction.",
    fields:[t("item","Resource item ID","scrap"),integer("amount","Amount",1)]},
  craft:{name:"Craft an item",group:"Items & economy",help:"Exchange inventory ingredients for the crafted item.",
    fields:[t("costItem","First ingredient","scrap"),integer("cost","First ingredient quantity",2),
      t("costItemB","Second ingredient","fiber"),integer("costB","Second ingredient quantity",1,0),
      t("item","Crafted item","tool"),integer("amount","Amount crafted",1)]},
  build:{name:"Build a barrier",group:"Items & economy",help:"Spend resources to build a solid barrier at this site.",
    fields:[t("costItem","Resource item ID","scrap"),integer("cost","Resource cost",2)]},
  loot:{name:"Weighted loot",group:"Items & economy",help:"Place a single-use loot station that rolls between two inventory items.",
    fields:[t("item","Common item","scrap"),t("itemB","Rare item","rare-part"),
      n("weight","Common weight",3,.001),n("weightB","Rare weight",1,.001),integer("amount","Item amount",1)]},
  "race-start":{name:"Lap race start and finish",group:"Game loops",help:"Place the start and finish, then add numbered split gates in the order racers should cross them.",
    fields:[integer("laps","Lap count",3)]},
  "race-split":{name:"Race split gate",group:"Game loops",help:"Add an ordered checkpoint and split time to the room's race.",
    fields:[integer("order","Gate order",1)]},
  spawn:{name:"Randomized spawn point",group:"Game loops",help:"Add an alternate spawn to the room's weighted selection.",
    fields:[n("weight","Spawn weight",1,.001)]},
  variant:{name:"Seeded room variant",group:"Game loops",help:"Place a solid object whose position follows the selected seed.",
    fields:[integer("seed","Seed",1,0),n("alternateX","Alternate position X",64)]},
};

const crateArt = "The engine supplies the crate artwork and collision box.";
const surfaceArt = "The engine draws a translucent zone over the affected area.";
const stationArt = "The engine supplies the station marker and interaction prompt.";
const interactionKey = "Press E or the west gamepad button";

const advancedSetup = {
  "carry-object": mechanicSetup("Place the object within reach. Tap C alongside it to pick it up, then face an open spot and tap C to drop it.", crateArt),
  "throw-object": mechanicSetup("Tap C to pick up the object. Face the throw direction and press V. Tap C within reach of a moving object to catch it.", crateArt),
  "stack-object": requiresSetup("Place two stackable objects in a platformer room.",
    "Carry one with C, get above the other and tap C to drop it on top.", crateArt),
  "break-object": mechanicSetup("Place a solid surface for the object to strike. Pick it up with C and throw it with V. Set throw speed high enough to reach the break impact speed.",
    "The engine supplies breakable crate artwork.", "A second thrown object can also break the crate on impact."),
  "slot-object": requiresSetup("Add a carryable object and make the slot large enough to fit it.", "Pick the object up with C and press C again to drop it into the slot.",
    "The engine draws the slot and changes its color when filled.", "Set the accepted object ID in the slot inspector to make it a matching puzzle."),
  "surface-conveyor": mechanicSetup("Cover a traversable stretch of floor with the zone. Give Flow X or Flow Y a nonzero speed and enter the zone to ride the belt.", surfaceArt),
  "surface-ice": mechanicSetup("Cover part of a walkable route. Set traction below 1, move across the zone, then release movement to test the slide.", surfaceArt),
  "surface-mud": mechanicSetup("Cover a walkable section with the zone. Set the speed multiplier below 1 and move through it to feel the slowdown.", surfaceArt),
  "surface-water": mechanicSetup("Place a water area on the player’s route. Choose its speed multiplier and a current direction using the X/Y flow values.", surfaceArt),
  "surface-buoyancy": mechanicSetup("Place the zone where a platformer character or loose object can fall into it. A buoyancy value above 1 makes it rise.", surfaceArt),
  "surface-bounce": mechanicSetup("Place the pad where the player can touch it. Enter it on foot or land on it to launch, then leave and re-enter to trigger it again.", surfaceArt),
  "surface-gravity": mechanicSetup("Cover part of a platformer jump or drop. Set a multiplier below 1 for a slower fall, or above 1 for a faster fall.", surfaceArt),
  "feature-hold": mechanicSetup("Place a reachable station. Stand in its area and hold E or the west gamepad button for the full duration.",
    stationArt, "Use the mechanic.completed event in Rules to make the completed hold operate another object."),
  "feature-charge": mechanicSetup("Set the minimum and full charge times. Stand in the area, hold E or the west gamepad button, then release after the minimum.",
    stationArt, "Use the charge value on mechanic.charged to scale a rule’s response."),
  "feature-timing": mechanicSetup("Set a cycle duration and a shorter press window. Stand on the station and press E or the west gamepad button when the prompt invites you to press.",
    stationArt),
  "feature-resource": mechanicSetup(`Choose an inventory item ID and quantity. ${interactionKey} inside the station to collect its supply.`,
    stationArt, "Use the same item ID in a crafting recipe, at a building site or in an equipment slot."),
  "feature-craft": requiresSetup("Supply each ingredient through gathering stations, loot or Rules. The default recipe uses 2 scrap and 1 fiber to make 1 tool.",
    `${interactionKey} at the station to craft once the ingredients are in inventory.`,
    stationArt, "Set the second ingredient quantity to 0 for a single-ingredient recipe."),
  "feature-build": requiresSetup("Supply the matching inventory item, such as 2 scrap from gathering stations.",
    `${interactionKey} inside the site, then step clear so the solid barrier can form.`,
    "The engine supplies the construction site marker, finished barrier and collider."),
  "feature-loot": mechanicSetup(`Choose two inventory item IDs, their relative weights and the award quantity. ${interactionKey} inside the station to roll one reward.`,
    stationArt),
  "feature-race-start": mechanicSetup("Place one start/finish gate across a route. Cross it to start, pass any numbered gates in order, then cross the start again to count a lap.",
    "The engine draws the gate and a lap timer."),
  "feature-race-split": requiresSetup("Place a lap race start in this room first. Give each split a different order.",
    "Cross the splits in order before returning to the start.",
    "The engine supplies the gate marker and records the split time."),
  "feature-spawn": mechanicSetup("Place the zone center where the player can stand. Add more spawn zones to choose among them by weight on a fresh room start.",
    "The Scene editor shows the spawn zone. The player appears there in play."),
  "feature-variant": mechanicSetup("Choose two clear X positions at the same height. The seed selects one of them when the room opens.",
    "The engine creates the block and its collider."),
  stamina: requiresSetup("Enable Sprint, Melee hit or Projectile so the player has an action that spends stamina.",
    "Hold Shift while moving, or use an enabled attack with J or K. Stamina recovers at the configured rate.",
    "The HUD displays current and maximum stamina."),
  shield: mechanicSetup("Take damage to use shield charge. After the recharge delay, the shield recovers at its configured rate.",
    "The HUD displays shield strength."),
  healing: mechanicSetup("Take damage from a room enemy, then press H to recover the configured amount. The cooldown controls when H can heal again.",
    "The HUD displays the heal control and cooldown."),
  "damage-resistance": mechanicSetup("Set a resistance fraction from 0 to 1. A value of 0.25 absorbs one quarter of incoming damage.",
    "Uses the player’s existing health display."),
  "status-effect": requiresSetup("Place a hostile room enemy with damage above zero and choose a status modifier, such as damage per second.",
    "An enemy hit applies the effect to the player for the configured duration.",
    "The HUD shows the active effect ID and remaining time."),
  "manual-effect": requiresSetup("In Rules, choose the event that should apply the effect and add the player.effect action with this effect’s ID.",
    "Trigger the chosen event to start the effect for its configured duration.",
    "The HUD shows the effect while it is active."),
  "power-up": mechanicSetup("Place the pickup within reach and walk into its pickup radius. Set a duration and a bonus. An attack multiplier applies to enabled room attacks.",
    "The engine supplies the pickup sprite and an active-effect timer."),
  equipment: requiresSetup("Choose an inventory item ID and slot. Grant that same item through gathering, loot or Rules.",
    "Press U to equip or cycle through owned gear.",
    "The HUD shows the equipped gear.", "An attack multiplier affects an enabled room attack. Damage resistance applies when the player takes damage."),
  "equipment-durability": requiresSetup("Grant the matching inventory item through gathering, loot or Rules.",
    "Equip the item with U. An attack that uses its damage bonus or a hit that uses its resistance wears it down.",
    "The HUD shows remaining durability beside the equipped gear."),
  "room-difficulty": requiresSetup("Place a hostile room enemy for the difficulty settings to affect.",
    "The room scales enemy health, movement speed and damage. A multiplier of 1 keeps the authored value.",
    "Uses the enemies already placed in this room."),
  sight: characterSetup("Place the guard within sight of the player’s route. Enter its sight range to build detection. Solid cover breaks sight, and holding B reduces visibility.",
    "The engine supplies the guard sprite and a detection percentage in the HUD."),
  hearing: characterSetup("Place the guard within hearing range of the player’s route. Move quickly or use an enabled room attack to make noise. Hold B to quiet movement.",
    "The engine supplies the guard sprite and a detection percentage in the HUD."),
  "guard-search": characterSetup("Place the guard on a walkable route with room to return to its post. Let it detect the player, then move out of sight and hearing to start the search."),
  "call-help": [{kind:"setup", text:"Place another sensing guard within the caller’s help radius on the same path."},
    ...characterSetup("Let the caller detect the player to send its ally to the last known position.")] satisfies SetupNotes,
  "follow-npc": characterSetup("Place the companion near a walkable route and approach it to start following. Set the gap it should keep behind the player.",
    "The engine supplies a friendly character sprite."),
  "escort-npc": characterSetup("Place the companion and its destination on a connected walking route. Approach to recruit it, then accompany it into the destination radius.",
    "The engine supplies a friendly character sprite and a destination marker."),
} as const;

function rectFields(doc: Level, point: {x:number;y:number}, width: number, height: number) {
  const w=Math.min(width,doc.width), h=Math.min(height,doc.height);
  const y=Math.max(0,Math.min(doc.height-h,point.y-h/2));
  const occupied=[...doc.mechanics?.features??[],...doc.mechanics?.objects??[],...doc.mechanics?.sockets??[],...doc.mechanics?.props??[]];
  const candidates=[0,1,-1,2,-2,3,-3].map(offset=>Math.max(0,Math.min(doc.width-w,point.x-w/2+offset*(w+18))));
  const x=candidates.find(x=>!occupied.some(item=>x<item.x+item.width&&x+w>item.x&&
    y<item.y+item.height&&y+h>item.y))??candidates[0];
  return [n("x","Position X",x),n("y","Position Y",y),n("width","Width",w,1),n("height","Height",h,1)];
}

export function validateFeature(row: RoomFeature, doc: Level) {
  if (row.kind==="variant" && (row.alternateX??64)+row.width>doc.width) throw Error("Fit the alternate position inside the room.");
  if (row.kind==="charge" && (row.minimum??.35)>(row.duration??1.2)) throw Error("Minimum charge must fit within full charge.");
  if (row.kind==="timing" && (row.window??.3)>=(row.period??1.4)) throw Error("Press window must be shorter than the cycle.");
  const other=(doc.mechanics?.features??[]).filter(feature=>feature.id!==row.id);
  if (row.kind==="race-start" && other.some(feature=>feature.kind==="race-start")) throw Error("This room already has a race start.");
  if (row.kind==="race-split" && !other.some(feature=>feature.kind==="race-start")) throw Error("Place a lap race start first.");
  if (row.kind==="race-split" && other.some(feature=>feature.kind==="race-split" && (feature.order??1)===(row.order??1)))
    throw Error("Choose a unique order for the race gate.");
}

export function advancedMechanics(doc: Level, point: {x:number; y:number}, takeId:(doc:Level,id:string)=>string,
    topDown: boolean): NativeMechanic[] {
  const presets: NativeMechanic[]=[];
  type Values = Record<string, number|string>;
  function add(id:keyof typeof advancedSetup, name:string, group:string, description:string, fields:MechanicField[],
      apply:(data:RoomMechanics, values:Values, draft:MechanicDraft)=>void, capabilities?:string[]) {
    const bindings: Binding[]=fields.map(field=>({id:field.id,label:field.label,
      kind:typeof field.initial==="number"?"decimal":"text",defaultValue:field.initial,min:field.min,step:field.step}));
    presets.push({id,nativePreset:id,name,mechanicGroup:group,description,setup:advancedSetup[id],bindings,capabilities,apply:(draft,input)=>{
      const values=Object.fromEntries(fields.map(field=>{
        const value=input[field.id]??field.initial;
        const valid=typeof field.initial==="number"
          ? typeof value==="number" && Number.isFinite(value) && value>=(field.min??0) &&
            value<=(field.max??100000) && (!field.whole || Number.isInteger(value))
          : typeof value==="string" && !!value.trim();
        if(!valid) throw Error("Enter a valid value for "+field.label+".");
        return [field.id,typeof value==="string"?value.trim():value as number];
      }));
      apply(draft.doc.mechanics??={},values,draft);
    }});
  }
  const dimensions=(values:Values,draft:Level,id:string):RoomRectangle=>{
    const shape={id,x:Number(values.x),y:Number(values.y),width:Number(values.width),height:Number(values.height)};
    if(shape.x+shape.width>draft.width || shape.y+shape.height>draft.height) throw Error("Fit the whole object inside the room.");
    return shape;
  };
  for(const [id,name,help,flags] of [
    ["carry-object","Carry and drop objects","Tap C near an object to pick it up or put it down.",{carryable:true,stackable:false}],
    ["throw-object","Throw and catch objects","Use V to throw a carried object. Tap C to catch it within reach.",{carryable:true,stackable:false}],
    ["stack-object","Stackable object","Place two stackable objects. Carry one with C and drop it onto the other.",{carryable:true,stackable:true}],
    ["break-object","Destructible object","Throw this object or strike it with sufficient impact to break it.",{carryable:true,breakable:true,stackable:false}],
  ] as const) {
    if(topDown&&id==="stack-object") continue;
    const extras=id==="break-object"?objectFields:id==="throw-object"?objectFields.slice(0,1):[];
    add(id,name,"Objects & surfaces",help,[...rectFields(doc,point,20,20),...extras],(room,values,{doc:draft})=>{
      (room.objects??=[]).push({...dimensions(values,draft,takeId(draft,id)),...flags,
        ...Object.fromEntries(extras.map(field=>[field.id,Number(values[field.id])]))});
    });
  }
  add("slot-object","Object slot","Objects & surfaces","Place a carryable object nearby, then drop it on the slot. Choose a specific object in the inspector if needed.",
    rectFields(doc,point,28,28),(room,values,{doc:draft})=>{
      (room.sockets??=[]).push(dimensions(values,draft,takeId(draft,"object-slot")));
    });
  for(const kind of Object.keys(surfaces) as SurfaceKind[]) {
    if(topDown&&(kind==="gravity"||kind==="buoyancy")) continue;
    const {name,group,help,fields=[]}=surfaces[kind];
    const description=topDown&&kind==="bounce"?"Launch the player in the direction they are facing.":help;
    add(`surface-${kind}`,name,group,description,[...rectFields(doc,point,72,32),...fields],(room,values,{doc:draft})=>{
      (room.surfaces??=[]).push({...dimensions(values,draft,takeId(draft,kind)),kind,
        ...Object.fromEntries(fields.map(field=>[field.id,Number(values[field.id])]))});
    });
  }
  for(const kind of Object.keys(features) as FeatureKind[]) {
    const {name,group,help,fields=[]}=features[kind];
    if(kind==="race-split"&&!doc.mechanics?.features?.some(feature=>feature.kind==="race-start")) continue;
    const defaults=fields.map(field=>field.id==="order"?{...field,initial:Math.max(0,
      ...(doc.mechanics?.features??[]).filter(feature=>feature.kind==="race-split").map(feature=>feature.order??1))+1}
      :field.id==="alternateX"?{...field,initial:Math.max(0,Math.min(doc.width-24,point.x+50))}:field);
    add(`feature-${kind}`,name,group,help,[...rectFields(doc,point,24,24),...defaults],(room,values,{doc:draft})=>{
      const row:RoomFeature={...dimensions(values,draft,takeId(draft,kind)),kind,label:name,
        ...Object.fromEntries(fields.map(field=>[field.id,values[field.id]]))};
      validateFeature(row,draft);
      (room.features??=[]).push(row);
    });
  }

  const player=doc.mechanics?.player;
  for(const [key,name,help] of [
    ["stamina","Stamina","Spend stamina on attacks and sprinting. It recovers over time."],
    ["shield","Rechargeable shield","Absorb incoming damage and recharge after a delay."],
    ["healing","Healing","Press H to restore health and start the healing cooldown."],
  ] as const) add(key,name,"Health & combat",help,playerFields[key].map(field=>({...field,
    initial:player?.[key]?.[field.id as keyof NonNullable<PlayerData[typeof key]>]??field.initial})),(room,values)=>{
      (room.player??={})[key]={...values};
    },["combat"]);
  add("damage-resistance","Damage resistance","Health & combat","Reduce incoming damage before the shield absorbs it.",
    playerFields.resistance.map(field=>({...field,initial:player?.damageResistance??field.initial})),(room,values)=>{
      (room.player??={}).damageResistance=Number(values.damageResistance);
    },["combat"]);
  for(const [id,name,trigger] of [["status-effect","On-hit status effect","hit"],
    ["manual-effect","Rule-triggered status effect","manual"]] as const)
    add(id,name,"Health & combat",trigger==="hit"?"Apply a timed status when an enemy hits the player.":
      "Define a timed effect for a Player Effect rule action.",[t("effectId","Effect ID",id),...playerFields.effects],(room,values)=>{
      const effects=((room.player??={}).effects??=[]);
      const {effectId,...settings}=values;
      const used=[...effects,...room.player!.powerUps??[]].map(effect=>effect.id);
      effects.push({id:uid(String(effectId).replaceAll("/","-"),used),trigger,...settings,duration:Number(settings.duration)});
    },["combat"]);
  add("power-up","Temporary power-up","Items & economy","Place a collectible that grants timed damage, resistance, or healing bonuses.",
    [n("x","Position X",point.x),n("y","Position Y",point.y),...playerFields.powerUps],(room,values,{doc:draft})=>{
      if(Number(values.x)>draft.width||Number(values.y)>draft.height) throw Error("Place the power-up inside the room.");
      const data=room.player??={};
      (data.powerUps??=[]).push({...values,id:takeId(draft,"power-up"),x:Number(values.x),y:Number(values.y),
        duration:Number(values.duration)});
    },["combat"]);
  for(const durable of [false,true]) add(durable?"equipment-durability":"equipment",
    durable?"Equipment durability":"Equip inventory items","Items & economy",
    "Use Gather resources with the same item ID. Press U to equip the item after collecting it.",
    [...playerFields.equipment,...(durable?[n("durability","Uses before breaking",8,1)]:[])],(room,values)=>{
      const equipment=((room.player??={}).equipment??=[]);
      const item=String(values.item),slot=String(values.slot);
      if(item.includes("/")||slot.includes("/")) throw Error("Use local inventory item and slot IDs.");
      const previous=equipment.find(row=>row.item===item&&row.slot===slot), settings={...values,item,slot};
      if(previous) Object.assign(previous,settings);
      else equipment.push({...settings,id:uid(item,equipment.map(row=>row.id))});
    },["combat"]);
  add("room-difficulty","Room difficulty","Game loops","Scale enemy health, movement speed, and contact damage in this room.",
    difficultyFields.map(field=>({...field,initial:doc.mechanics?.difficulty?.[field.id as keyof Difficulty]??field.initial})),
    (room,values)=>{room.difficulty={...values};});

  for(const [id,name,help,mode] of [
    ["sight","Sight and detection","A guard notices visible movement. Hold B to move quietly.","sight"],
    ["hearing","Hearing and noise detection","A guard investigates nearby noise, including attacks and fast movement.","hearing"],
    ["guard-search","Alert, search, and return","A guard pursues a detected player, searches the last location, then returns to its post.","search"],
    ["call-help","Call for help","A guard alerts allies when it detects the player. Place another sensing guard inside the help radius.","help"],
    ["follow-npc","Companion follow","A friendly companion follows the player at the chosen distance.","follow"],
    ["escort-npc","Escort to destination","Lead a friendly NPC to its destination. Place the destination along a walkable route.","escort"],
  ] as const) {
    const npcFields=[n("x","Position X",point.x),n("y","Position Y",point.y),n("speed","NPC speed (px/s)",40)];
    const friendly=mode==="follow"||mode==="escort";
    const senses=perceptionFields.map(field=>{
      if(field.id==="sightRange"&&mode==="hearing") return {...field,initial:0};
      if(field.id==="hearingRange"&&mode==="sight") return {...field,initial:0};
      if(field.id==="helpRange"&&mode==="help") return {...field,initial:120};
      return field;
    });
    add(id,name,"Enemy behavior",help,[...npcFields,...(friendly?[n("followDistance","Follow distance",32)]:senses),
      ...(mode==="escort"?[n("destinationX","Destination X",point.x+48<=doc.width?point.x+48:Math.max(0,point.x-48)),
        n("destinationY","Destination Y",point.y),
        n("arrivalRadius","Arrival radius",20,1)]:[])],(room,values,{doc:draft})=>{
      const x=Number(values.x),y=Number(values.y);
      const npc:RoomEnemy={id:takeId(draft,id),behavior:friendly?mode:"guard",x,y,speed:Number(values.speed),health:3,range:72,damage:friendly?0:1};
      if(x>draft.width||y>draft.height) throw Error("Place the character inside the room.");
      if(friendly) npc.followDistance=Number(values.followDistance);
      else npc.perception=Object.fromEntries(senses.map(field=>[field.id,Number(values[field.id])]));
      if(mode==="escort"){
        const destination={x:Number(values.destinationX),y:Number(values.destinationY)};
        if(destination.x>draft.width||destination.y>draft.height) throw Error("Place the destination inside the room.");
        npc.destination=destination;
        npc.arrivalRadius=Number(values.arrivalRadius);
      }
      (room.enemies??=[]).push(npc);
    },["combat"]);
  }
  return presets;
}
