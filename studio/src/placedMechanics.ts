import type {Level} from "./data";
import type {MechanicField, RoomRectangle} from "./advancedMechanics";
import type {NativeMechanic} from "./mechanics";
import type {MechanicSetup} from "./ruleData";
import {puzzleMechanics} from "./puzzleMechanics";
import {routeMechanics} from "./routeMechanics";
import {tacticsMechanics} from "./tacticsMechanics";

export type PlacedDefinition = {
  kind:string; name:string; group:string; help:string; fields?:MechanicField[];
  setup:MechanicSetup[];
  width?:number; height?:number; singleton?:boolean;
};
export type PlacedStage = RoomRectangle & {kind:string; label?:string; [field:string]: string|number|undefined};

const n=(id:string,label:string,initial:number,min=0,step=1,max?:number):MechanicField=>({id,label,initial,min,step,max});
const whole=(id:string,label:string,initial:number,min=1,max?:number):MechanicField=>({...n(id,label,initial,min,1,max),whole:true});
const text=(id:string,label:string,initial:string):MechanicField=>({id,label,initial});
const loop="Game loops", economy="Items & economy";
const itemFields=(item:string,cost:string)=>[text("item","Output item ID",item),text("costItem","Required item ID",cost),
  whole("price","Required quantity",2),whole("quantity","Output quantity",1)];
const stationArt:MechanicSetup={kind:"optional",text:"A built-in station marker and interaction prompt appear in play."};
const interact:MechanicSetup={kind:"controls",text:"Stand inside the station area and press E or the gamepad West button."};
const worldDefinitions:PlacedDefinition[]=[
  {kind:"world-clock",name:"Game clock and day/night",group:loop,help:"Advance a shared game clock and light the room by time of day.",
    setup:[{kind:"optional",text:"Set a starting hour and day length to change the default schedule."},
      {kind:"optional",text:"Studio adds a clock HUD and adjusts the room’s existing ambient lighting."}],
    singleton:true,fields:[n("daySeconds","Real seconds per game day",180,1),n("startHour","Starting hour",8,0,.25,23.99)]},
  {kind:"weather-cycle",name:"Weather cycle",group:loop,help:"Cycle between clear skies, rain, and fog on the game clock.",
    setup:[{kind:"optional",text:"Weather starts a clock with default timing. Use Hours per Weather Change to adjust the cycle."},
      {kind:"optional",text:"Apply Game Clock and Day/Night to set the room’s time and day length."},
      {kind:"optional",text:"Rain particles and weather lighting use built-in visuals."}],
    singleton:true,fields:[n("cycleHours","Hours per weather change",4,.1,.25),whole("firstWeather","Weather offset (0–2)",0,0,2)]},
  {kind:"npc-schedule",name:"NPC schedule",group:"Enemy behavior",help:"Show and activate the selected NPC only during its scheduled hours.",
    setup:[{kind:"setup",text:"Place an NPC in this room and put its scene ID in NPC ID. Set its arrival and departure hours."},
      {kind:"optional",text:"Use Game Clock and Day/Night to tune the schedule’s time source. Equal arrival and departure hours keep the NPC present all day."},
      {kind:"optional",text:"The schedule uses the NPC’s existing appearance."}],
    fields:[text("target","NPC ID","guard"),n("opens","Arrival hour",8,0,.25,23.99),n("closes","Departure hour",18,0,.25,23.99)]},
  {kind:"restock",name:"Timed restock",group:economy,help:"Refresh a shop, loot station, or gathering station on a repeating game day.",
    setup:[{kind:"setup",text:"Place a Shop, Weighted Loot, or Gather Resources station in this room and set Station ID to that station’s scene ID."},
      {kind:"optional",text:"Apply Game Clock and Day/Night to control how quickly the restock days pass."}],
    fields:[text("target","Station ID","shop"),whole("everyDays","Days between restocks",1),n("atHour","Restock hour",8,0,.25,23.99)]},
  {kind:"shop",name:"Shop with stock and prices",group:economy,help:"Sell a configured item from limited stock. Use a gathering station for currency.",
    setup:[{kind:"setup",text:"Give the player currency through Gather Resources or an inventory rule. Use the same item ID in Required Item ID."},
      interact,stationArt,{kind:"optional",text:"Add Timed Restock pointing to the shop’s scene ID to renew supplies."}],
    fields:[...itemFields("tool","coins"),whole("stock","Sales before restock",5)]},
  {kind:"barter",name:"Barter station",group:economy,help:"Trade one inventory item for another at a fixed exchange rate.",
    setup:[{kind:"setup",text:"Provide the required trade item through Gather Resources or an inventory rule. Match its inventory ID."},
      interact,stationArt],
    fields:itemFields("tool","scrap")},
  {kind:"storage",name:"Storage container",group:economy,help:"E deposits an item. Shift+E withdraws it.",
    setup:[{kind:"setup",text:"Provide the item named in Stored Item ID through inventory. Stand inside the container’s bounds to use it."},
      {kind:"controls",text:"Deposit with E or West. Hold Shift or the gamepad left shoulder button while pressing Interact to withdraw."},stationArt],
    fields:[text("item","Stored item ID","scrap"),whole("quantity","Move per interaction",1),whole("capacity","Capacity",20)]},
  {kind:"production",name:"Timed production machine",group:economy,help:"Consume an ingredient, wait for the machine, then collect its output.",
    setup:[{kind:"setup",text:"Provide the ingredient named in Required Item ID. Interact once to start production and again after the timer to collect the output."},
      interact,stationArt],
    fields:[...itemFields("tool","scrap"),n("seconds","Processing time (s)",5,.05,.1)]},
  {kind:"local-coop",name:"Drop-in local co-op",group:"Multiplayer",help:"Player 2 joins with Num 0 or controller Start. Choose shared or split camera.",
    setup:[{kind:"controls",text:"Player 2 joins with Num 0 or controller Start and moves with the numpad or controller D-pad."},
      {kind:"optional",text:"Leave space next to Player 1 to keep the second player’s spawn clear."},
      {kind:"optional",text:"To test rescues, add a damaging opponent. Player 1 holds E and Player 2 holds Num Enter to revive nearby, or either uses their gamepad West button."},
      {kind:"optional",text:"Player 2 uses a tinted copy of the player sprite or a built-in character silhouette when the player uses a rig."}],
    singleton:true,fields:[text("camera","Camera (shared or split)","shared"),n("rescueTime","Time to rescue (s)",8,1),
      n("reviveHold","Hold to revive (s)",.6,.1,.1),n("reviveRange","Revive range (px)",46,8)]},
];

function definitions(doc:Level,topDown:boolean):PlacedDefinition[] {
  return [...worldDefinitions,...routeMechanics(doc,topDown),...puzzleMechanics(doc,topDown),...tacticsMechanics(doc,topDown)];
}

export function stageDefinitions(doc:Level,kind:string) {
  return definitions(doc,false).find(definition=>definition.kind===kind)
    ?? definitions(doc,true).find(definition=>definition.kind===kind);
}

const stations = new Set(["shop","barter","storage","production"]);

export function tacticsGrid(stages: PlacedStage[]) {
  const board = stages.find(stage => stage.kind === "tactics-board");
  if (!board) return;
  const columns = Number(board.columns ?? 6), rows = Number(board.rows ?? 4);
  if (![columns, rows].every(n => Number.isInteger(n) && n >= 2 && n <= 16)) return;
  const width = board.width / columns, height = board.height / rows;
  const units = stages.filter(stage => stage.kind === "tactics-unit");
  const terrain = stages.filter(stage => stage.kind === "movement-cost");
  const cells = Array.from({length: columns * rows}, (_, i) => {
    const left = board.x + i % columns * width, top = board.y + Math.floor(i / columns) * height;
    const x = left + width / 2, y = top + height / 2;
    const zone = terrain.filter(zone => x >= zone.x && x < zone.x + zone.width && y >= zone.y && y < zone.y + zone.height).at(-1);
    const occupied = units.some(unit => {
      const ux = unit.x + unit.width / 2, uy = unit.y + unit.height / 2;
      return ux >= left && ux < left + width && uy >= top && uy < top + height;
    });
    return {x, y, left, top, occupied, painted: !!zone, blocked: !!zone && Number(zone.cost ?? 2) === 0};
  });
  return {width, height, cells};
}

export function placedPresets(doc:Level,anchor:{x:number;y:number},topDown:boolean,
    takeId:(doc:Level,kind:string)=>string):NativeMechanic[] {
  return definitions(doc,topDown).map(definition=>{
    const {kind,name,group,help,singleton,setup}=definition;
    const current=singleton?doc.mechanics?.stages?.find(stage=>stage.kind===kind):undefined;
    const boardChild = kind === "tactics-unit" || kind === "movement-cost";
    const grid = boardChild ? tacticsGrid(doc.mechanics?.stages ?? []) : undefined;
    const width = Math.min(doc.width, grid && kind === "movement-cost" ? grid.width : Math.min(definition.width ?? 32, grid?.width ?? Infinity));
    const height = Math.min(doc.height, grid && kind === "movement-cost" ? grid.height : Math.min(definition.height ?? 24, grid?.height ?? Infinity));
    const point = grid?.cells.find(cell => !cell.occupied && (kind === "movement-cost" ? !cell.painted : !cell.blocked)) ?? anchor;
    const y=Math.max(0,Math.min(doc.height-height,point.y-height/2));
    const x0=Math.max(0,Math.min(doc.width-width,point.x-width/2));
    const occupied=[...doc.mechanics?.features??[],...doc.mechanics?.stages??[]].filter(row=>row.y<y+height&&row.y+row.height>y);
    const offsets=[0,1,2,3,4,5,6].flatMap(i=>i?[i,-i]:[0]);
    const x=stations.has(kind)||kind.startsWith("puzzle-")?offsets.map(offset=>x0+offset*(width+8)).find(value=>
      value>=0&&value<=doc.width-width&&occupied.every(row=>row.x>=value+width||row.x+row.width<=value))??x0:x0;
    const fields=[n("x","Position X",x),n("y","Position Y",y),n("width","Width",width,1),
      n("height","Height",height,1),...(definition.fields??[]).map(field=>({...field}))];
    if(kind==="npc-schedule") fields[4].initial=doc.mechanics?.enemies?.[0]?.id??"guard";
    if(kind==="restock") fields[4].initial=doc.mechanics?.stages?.find(row=>row.kind==="shop")?.id
      ?? doc.mechanics?.features?.find(row=>["resource","loot"].includes(row.kind))?.id??"shop";
    return {id:kind,nativePreset:kind,name,mechanicGroup:group,description:help,setup,
      bindings:fields.map(field=>({id:field.id,label:field.label,kind:typeof field.initial==="number"?"decimal":"text",
        defaultValue:current?.[field.id]??field.initial,min:field.min,step:field.step})),
      capabilities:["guard","timed-parry","guard-break","attack-telegraph"].includes(kind)?["combat"]:undefined,
      apply:({doc:draft},input)=>{
        const rows=((draft.mechanics??={}).stages??=[]);
        const existing=singleton?rows.find(row=>row.kind===kind):undefined;
        const values=Object.fromEntries(fields.map(field=>{
          const value=input[field.id]??existing?.[field.id]??field.initial;
          const valid=typeof field.initial==="number" ? typeof value==="number" && Number.isFinite(value)
            && value>=(field.min??0) && value<=(field.max??100000) && (!field.whole||Number.isInteger(value))
            : typeof value==="string" && !!value.trim();
          if(!valid) throw Error("Enter a valid value for "+field.label+".");
          return [field.id,typeof value==="string"?value.trim():value];
        }));
        const row:PlacedStage={...values,id:existing?.id??takeId(draft,kind),kind,label:name,
          x:Number(values.x),y:Number(values.y),width:Number(values.width),height:Number(values.height)};
        if(row.x+row.width>draft.width||row.y+row.height>draft.height) throw Error("Fit the whole mechanic inside the room.");
        if (boardChild) {
          const board = tacticsGrid(rows);
          if (!board) throw Error("Place a tactics board first.");
          if (kind === "tactics-unit") {
            const ux = row.x + row.width / 2, uy = row.y + row.height / 2;
            const target = board.cells.find(cell => ux >= cell.left && ux < cell.left + board.width &&
              uy >= cell.top && uy < cell.top + board.height);
            if (!target || target.occupied || target.blocked) throw Error("Center the unit on a free, walkable board cell.");
          } else {
            const affected = board.cells.filter(cell => cell.x >= row.x && cell.x < row.x + row.width &&
              cell.y >= row.y && cell.y < row.y + row.height);
            if (!affected.length) throw Error("Cover at least one board cell center.");
            if (Number(row.cost) === 0 && affected.some(cell => cell.occupied)) throw Error("Move the unit before blocking its cell.");
          }
        }
        if(kind==="local-coop"&&!["shared","split"].includes(String(row.camera))) throw Error("Choose shared or split camera.");
        if(existing) Object.assign(existing,row);else rows.push(row);
      }};
  });
}
