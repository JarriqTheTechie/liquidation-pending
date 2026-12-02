import type {Level} from "./data";
import type {MechanicSelection} from "./viewportItems";

export type GraphicChoices = Record<string,string>;
export type GraphicSlot = {
  id:string;
  label:string;
  subject:string;
  roomKey?:string;
  part?:string;
  size?:readonly [number,number];
  footprintNote?:string;
};

const graphic=(subject:string,label="Graphic"):GraphicSlot=>({id:"graphic",label,subject});
const part=(id:string,label:string,subject:string,size?:readonly [number,number]):GraphicSlot=>({id,label,subject,part:id,size});
const room=(id:string,label:string,subject:string,size?:readonly [number,number]):GraphicSlot=>({
  id,label,subject,roomKey:"@"+id,size,
});
const devices:Record<string,string>={
  "puzzle-hinge":"a pivoting arm","puzzle-rope":"a suspended platform","puzzle-spring":"a spring launcher",
  "puzzle-bridge":"a drawbridge deck","puzzle-swing":"a swing platform deck","puzzle-pulley":"a pulley platform",
  "puzzle-switch":"a circuit switch","puzzle-device":"a powered gate","puzzle-emitter":"a light emitter",
  "puzzle-mirror":"a rotatable mirror","puzzle-receiver":"a light receiver",
};
const routes:Record<string,string>={
  "waypoint-route":"a moving platform",elevator:"an elevator platform",vehicle:"a boardable vehicle",
  "camera-rail":"a camera rail marker",ladder:"a climbable ladder",ledge:"a ledge marker",
  "wall-traversal":"a climbable wall marker",zipline:"a zipline anchor",
};
const features:Record<string,string>={
  hold:"a hold-to-use station",charge:"a charging station",timing:"a timing challenge station",
  resource:"a gatherable resource",craft:"a crafting workbench",build:"a construction barrier",
  loot:"a loot container","race-start":"a start and finish gate","race-split":"a race checkpoint marker",
  variant:"a solid room obstacle",
};
const world:Record<string,string>={
  shop:"a shop counter",barter:"a trade station",storage:"a storage container",production:"a production machine",
};
const graphicSlotsByPreset:Record<string,GraphicSlot[]>={
  "push-pull":[graphic("a solid push-and-pull crate")],
  "carry-object":[graphic("a carryable object")],
  "throw-object":[graphic("a throwable object")],
  "stack-object":[graphic("a stackable box")],
  "break-object":[graphic("a breakable crate")],
  "slot-object":[graphic("a socket for a carried object")],
  "power-up":[graphic("a collectible power-up")],
  checkpoint:[graphic("a checkpoint flag or beacon")],
  melee:[room("melee","Melee graphic","a short directional melee swing effect",[52,20])],
  projectile:[room("projectile","Projectile graphic","a right-facing game projectile",[13,7])],
  "attack-telegraph":[room("warning","Warning graphic","an attack windup warning symbol",[12,10])],
  "local-coop":[room("player-two","Player two graphic","a full-body player two character sprite",[17,28])],
  "weather-cycle":[part("rain","Rain graphic","one narrow rain streak",[4,12])],
  "tactics-board":[graphic("a tactics board surface with clear space for a separate grid overlay")],
  "tactics-unit":[graphic("a readable tactics pawn or character piece")],
  grapple:[
    graphic("a grappling anchor","Anchor graphic"),
    {...part("rope","Rope graphic","a single straight horizontal grappling rope strip, tightly framed around its fibers and running from the left edge to the right edge",[96,2]),
      footprintNote:"Use a tightly cropped horizontal rope on a transparent background. Its length stretches from the anchor to the player while swinging."},
  ],
};

export function graphicSlots(mechanicId:string):GraphicSlot[] {
  const defined=graphicSlotsByPreset[mechanicId];
  if(defined) return defined;
  const subject=devices[mechanicId]??routes[mechanicId]??world[mechanicId]??features[mechanicId.replace(/^feature-/,"")];
  if(subject) return [graphic(subject)];
  if(mechanicId.startsWith("surface-")) return [graphic("a "+mechanicId.slice(8).replaceAll("-"," ")+" surface")];
  if(mechanicId==="escort-npc") return [graphic("a friendly escort character"),part("destination","Destination graphic","an escort destination marker")];
  if(mechanicId==="follow-npc") return [graphic("a companion character")];
  if(mechanicId.startsWith("enemy-")&&mechanicId!=="enemy-waves" ||
     ["sight","hearing","guard-search","call-help"].includes(mechanicId)) return [graphic("a humanoid enemy character")];
  return [];
}

export const isGraphicAsset=(file:string)=>/\.(png|svg)$/i.test(file);
export const graphicKey=(slot:GraphicSlot,identity?:string)=>slot.roomKey??
  (identity?(slot.part?identity+"/"+slot.part:identity):undefined);

function graphicSubjects(doc:Level) {
  const mechanics=doc.mechanics;
  return [...doc.objects,...mechanics?.props??[],...mechanics?.objects??[],...mechanics?.sockets??[],
    ...mechanics?.surfaces??[],...mechanics?.enemies??[],...mechanics?.features??[],...mechanics?.stages??[],
    ...mechanics?.player?.powerUps??[]];
}

export function writeGraphic(doc:Level,key:string,file:string) {
  if(file) ((doc.mechanics??={}).graphics??={})[key]=file;
  else if(doc.mechanics?.graphics) {
    delete doc.mechanics.graphics[key];
    if(!Object.keys(doc.mechanics.graphics).length) delete doc.mechanics.graphics;
  }
}

export function assignPresetGraphics(before:Level,after:Level,mechanicId:string,choices:GraphicChoices) {
  const existing=new Set(graphicSubjects(before).map(row=>row.id));
  const identity=graphicSubjects(after).find(row=>!existing.has(row.id))?.id ??
    after.mechanics?.stages?.find(row=>row.kind===mechanicId)?.id;
  for(const slot of graphicSlots(mechanicId)) {
    const key=graphicKey(slot,identity);
    if(key&&Object.hasOwn(choices,slot.id)) writeGraphic(after,key,choices[slot.id]);
  }
}

export function pruneRemovedGraphics(before:Level,after:Level) {
  if(before.id!==after.id||!after.mechanics?.graphics) return;
  const remaining=new Set(graphicSubjects(after).map(row=>row.id));
  const removed=new Set(graphicSubjects(before).filter(row=>!remaining.has(row.id)).map(row=>row.id));
  for(const key of Object.keys(after.mechanics.graphics)) {
    if(removed.has(key.split("/")[0])||
       (key==="@player-two"&&!after.mechanics.stages?.some(row=>row.kind==="local-coop"))||
       (key==="@warning"&&!after.mechanics.stages?.some(row=>row.kind==="attack-telegraph"))) writeGraphic(after,key,"");
  }
}

export function mechanicKindForSelection(doc:Level,item:MechanicSelection):string {
  const mechanics=doc.mechanics;
  switch(item.kind) {
    case "prop":return "push-pull";
    case "physical-object":return "physical-object";
    case "socket":return "slot-object";
    case "surface":return "surface-"+(mechanics?.surfaces?.find(row=>row.id===item.id)?.kind??"");
    case "feature":return "feature-"+(mechanics?.features?.find(row=>row.id===item.id)?.kind??"");
    case "power-up":return "power-up";
    case "stage":return mechanics?.stages?.find(row=>row.id===item.id)?.kind??"";
    case "enemy":{
      const behavior=mechanics?.enemies?.find(row=>row.id===item.id)?.behavior;
      return behavior==="escort"||behavior==="follow"?behavior+"-npc":"enemy-"+(behavior??"patrol");
    }
  }
}

export function graphicSlotsForSelection(doc:Level,item:MechanicSelection):GraphicSlot[] {
  const kind=mechanicKindForSelection(doc,item);
  if(kind==="physical-object") return [graphic("an interactive physical object")];
  if(item.kind==="enemy"&&kind.startsWith("enemy-"))
    return [graphic("a humanoid enemy character"),part("warning","Warning graphic","an attack windup warning symbol",[12,10])];
  return graphicSlots(kind);
}
