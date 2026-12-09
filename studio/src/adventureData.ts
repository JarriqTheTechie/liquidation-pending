export type Value = string | number | boolean | null | Value[] | RecordData;
export type RecordData = { [field:string]:Value };
export type AdventureSnapshot = {data:RecordData;revision:string};
export type AdventureTab = "World" | "Campaign" | "Screens" | "Animation" | "Art" | "Playtests";
export type CityMapView = {tool?:string;stamp?:string;offset?:{x:number;y:number;width:number;height:number}|null;
  guides?:boolean;routes?:boolean;art?:boolean};
export type Location = {tab:AdventureTab;section:string;id:string;fieldGroup?:string;filter?:string;
  panel?:"browse"|"inspect";asset?:string;map?:CityMapView;sample?:string;entries?:Record<string,number>};
export type Edit = (change:(document:RecordData)=>void)=>void;

export const object = (value:Value|undefined):value is RecordData =>
  value!==null && typeof value==="object" && !Array.isArray(value);
export function records(data:RecordData,key:string):RecordData[] {
  const list=data[key];
  return Array.isArray(list)?list.filter(object):[];
}
export const str=(value:Value|undefined,fallback="")=>typeof value==="string"?value:fallback;
export const num=(value:Value|undefined,fallback=0)=>typeof value==="number"&&Number.isFinite(value)?value:fallback;
export function titleOf(row:RecordData){return str(row.name,str(row.title,str(row.id,"Untitled")));}
export function label(key:string) {
  return key.replace(/[_-]/g," ").replace(/([a-z])([A-Z])/g,"$1 $2").replace(/^./,ch=>ch.toUpperCase());
}
export const eventTitle=(event:string)=>label(event.replace(/\./g," "));
export const worlds=["districts","instances","routes","prefabs"];
export const campaign=["settings","holdings","missions","contacts","items","vehicles","encounters","endings"];
export const tabs:AdventureTab[]=["World","Campaign","Screens","Animation","Art","Playtests"];
export const tabIcons:Record<AdventureTab,string>={World:"map",Campaign:"rules",Screens:"layers",Animation:"rig",Art:"art",Playtests:"play"};
export const sectionNames:Record<string,string>={settings:"Game settings",projectInputs:"Controls",holdings:"Portfolio",contacts:"Characters",
  items:"Items & services",instances:"Placements",prefabs:"Prefabs",districts:"Districts",routes:"Routes",
  screens:"Screen layouts",vehicles:"Vehicles",missions:"Missions",encounters:"Encounters",endings:"Endings"};
export const sectionTitle=(section:string)=>sectionNames[section]||label(section);
const recordNames:Record<string,string>={holdings:"holding",missions:"mission",contacts:"character",stages:"stage",
  endings:"ending",vehicles:"vehicle",items:"item",encounters:"encounter",rules:"rule",screens:"screen",
  districts:"district",routes:"route",instances:"placement",prefabs:"prefab"};
export const recordName=(section:string)=>recordNames[section]||"record";
export function nextId(data:RecordData,key:string,base:string) {
  const stem=base.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"")||"entry";
  const used=new Set(records(data,key).map(row=>row.id));
  if (!used.has(stem)) return stem;
  let n=2;while(used.has(stem+"-"+n))n++;
  return stem+"-"+n;
}
export const byId=(data:RecordData,section:string,id:string)=>records(data,section).find(row=>row.id===id);
export function findRecord(data:RecordData,section:string,id:string) {
  if (object(data[section])) return data[section] as RecordData;
  return byId(data,section,id);
}
export function composeInstance(data:RecordData,row:RecordData) {
  return {...byId(data,"prefabs",str(row.prefab)),...(object(row.overrides)?row.overrides:{})};
}
export function collections(data:RecordData,tab:AdventureTab) {
  if(tab==="World")return worlds;
  if(tab==="Screens")return ["screens"];
  if(tab==="Animation")return ["Poses & clips","Transitions","States & inputs","Preview"];
  const extra=Object.keys(data).filter(key=>!worlds.includes(key) && key!=="screens" && !campaign.includes(key) &&
    (object(data[key]) || (Array.isArray(data[key]) && (data[key] as Value[]).every(object))));
  return [...campaign.filter(k=>k in data),...extra];
}

export const fieldNames:Record<string,string>={id:"Stable ID",name:"Display name",art:"Artwork",seconds:"Release duration (seconds)",
  value:"Holding value",minRelationship:"Minimum relationship",source:"Mission giver",target:"Destination",requires:"Required missions",
  relationship:"Relationship contact",startCash:"Starting cash",daySeconds:"Day length (seconds)",interactionRadius:"Interaction radius",
  escapeFare:"Escape fare",comfortable:"Comfortable ending threshold",millionaire:"Millionaire threshold",points:"Route points",
  closeAtInvestigation:"Close when investigation reaches (%)",minSettled:"Holdings that must settle",sourceRegion:"Source image rectangle",
  waterOverpass:"Crosses over water"};
export function fieldLabel(section:string,key:string) {
  if(section==="rules"&&key==="source")return "Event source ID";
  if(section==="contacts"&&key==="relationship")return "Relationship change";
  if(section==="routes"&&key==="speed")return "Route speed";
  if(section==="items" && key==="power")return "Item effect strength";
  return fieldNames[key]||label(key);
}
export const references:Record<string,string>={prefab:"prefabs",vehicle:"vehicles",contact:"contacts",instance:"instances",
  source:"instances",target:"instances",relationship:"contacts",requires:"missions",item:"items",route:"routes",
  district:"districts",mission:"missions",escapeMission:"missions",requiresHolding:"holdings",items:"items",encounter:"encounters",ending:"endings",screen:"screens"};
export const optional:Record<string,string[]>={presentation:["rig","controller"],screens:["layout","visible"],prefabs:["art","interiorArt","interiorActor","sourceRegion","width","height","layer","solid","angle","items","vehicle","contact","openHour","closeHour","closeAtInvestigation","price","owned","interior"],
  instances:["overrides"],routes:["speed","vehicle","art","count"],missions:["requires","relationship","minRelationship","description","objective","requiresHolding","acceptText","completeText","advanceStage","requiresChoice","boss"],
  vehicles:["water","art"],contacts:["instance","dialogue","role","choices","schedule"],
  endings:["trigger","minWealth","maxWealth","minStage","minSettled","requiresChoice","priority","variations"],rules:["source","once","enabled"]};
export const options:Record<string,string[]>={"routes.kind":["road","water","walk"],"missions.kind":["story","side"],
  "missions.objective":["visit","drive","fight","boat"],"encounters.kind":["pursuit","combat","boss"],
  "endings.trigger":["escape","surrender","eliminated","apprehended"],
  "screens.layout":["card","ledger","bars","line","pressures","map"],
  "rules.event":["campaign.started","clock.period_changed","district.entered","holding.started","holding.settled","cash.spent","cash.earned","fund.deposited",
    "mission.started","mission.completed","relationship.changed","threat.changed","encounter.started","encounter.completed","vehicle.entered","vehicle.exited",
    "vehicle.purchased","vehicle.repaired","item.purchased","item.used","property.acquired","property.upgraded","npc.spoken","ending.reached","safehouse.saved",
    "safehouse.rested","player.dodged","player.struck","player.damaged","safehouse.loaded","input.pressed","input.released"]};
export function initialField(key:string):Value {
  if(["width","height","price","value","seconds","durability","speed","stage","power","minRelationship","angle","layer","x","y"].includes(key))return 0;
  if(["water","solid","loop","once","owned","boss"].includes(key))return false;
  if(key==="enabled")return true;
  if(key==="count")return 1;
  if(["requires","points","fields","choices","schedule","items","variations"].includes(key))return [];
  if(key==="openHour")return 8;
  if(key==="closeHour")return 20;
  if(key==="closeAtInvestigation")return 65;
  if(key==="advanceStage")return true;
  if(["priority","minSettled","minWealth","maxWealth"].includes(key))return 0;
  if(key==="minStage")return 1;
  if(key==="trigger")return "escape";
  if(key==="layout")return "card";
  if(key==="visible")return true;
  if(key==="sourceRegion")return [0,0,32,32];
  if(key==="interiorActor")return {x:365,y:365,scale:1.8,flip:false};
  if(key==="flip"||key==="interior")return false;
  if(key==="overrides")return {};
  return "";
}
export function newRecord(data:RecordData,key:string,template?:RecordData):RecordData {
  const id=nextId(data,key,key==="instances"?"placement":key==="prefabs"?"prefab":key.replace(/s$/,""));
  if(template) return {...structuredClone(template),id,name:titleOf(template)+" copy"};
  const defaults:Record<string,RecordData>={
    districts:{x:0,y:0,width:400,height:320},prefabs:{kind:"decoration",art:"",width:32,height:32},
    instances:{prefab:str(records(data,"prefabs")[0]?.id),x:0,y:0,overrides:{}},
    routes:{kind:"road",points:[[0,0],[120,0]],speed:32},
    holdings:{value:15000,seconds:180,stage:1},items:{price:25,power:5,kind:"food"},
    missions:{stage:1,kind:"side",source:str(records(data,"instances")[0]?.id),target:str(records(data,"instances")[1]?.id),reward:300,description:"",objective:"visit"},
    vehicles:{speed:150,acceleration:180,handling:165,durability:100,capacity:8,price:8000,art:""},
    contacts:{dialogue:""},encounters:{kind:"pursuit",duration:30,damage:5},endings:{trigger:"escape",minWealth:2000000,priority:1,text:""},
    rules:{event:"holding.settled",message:"A holding has settled.",enabled:true,once:false},
    screens:{kind:"hud",x:20,y:20,width:250,height:90,accent:"#F4CA79",background:"#112F35",fields:[{label:"District",binding:"district"}]}
  };
  return {id,name:label(id),...(defaults[key]||{})};
}
