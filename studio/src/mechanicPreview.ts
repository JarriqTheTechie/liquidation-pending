import type {Config, Level, XY} from "./data";
import type {PlacedStage} from "./placedMechanics";
import type {ViewportSelection} from "./viewportItems";

type PreviewFootprint = {
  center: XY;
  width: number;
  height: number;
  angle: number;
};

export type MechanicPreview = PreviewFootprint & {
  item: ViewportSelection;
} & ({kind:"image"; asset:string} | {kind:"ladder"});

type Area = {id:string; x:number; y:number; width?:number; height?:number};
const value = (input:unknown, fallback:number) => typeof input==="number" && Number.isFinite(input) ? input : fallback;
const clamp = (input:number, low:number, high:number) => Math.min(high,Math.max(low,input));
const radians = (degrees:number) => degrees * Math.PI / 180;
const footprint = (row:Area, size:number) => {
  const width=value(row.width,size), height=value(row.height,size);
  return {center:{x:row.x+width/2,y:row.y+height/2},width,height,angle:0};
};

function stageFootprint(doc:Level,row:PlacedStage,board:PlacedStage|undefined) {
  const rect=footprint(row,24);
  switch(row.kind){
    case "waypoint-route":
    case "vehicle":
    case "elevator": {
      const path=typeof row.waypoints==="string"?row.waypoints:"0,0";
      const first=path.split(";").find(segment=>segment.trim());
      const [x,y]=(first??"0,0").split(",").map(Number);
      rect.center={
        x:clamp(rect.center.x+value(x,0),rect.width/2,doc.width-rect.width/2),
        y:clamp(rect.center.y+value(y,0),rect.height/2,doc.height-rect.height/2),
      };
      break;
    }
    case "puzzle-hinge":
    case "puzzle-bridge":
      rect.angle=radians(value(row.restAngle,row.kind==="puzzle-bridge"?-65:0));
      rect.center={x:row.x+Math.cos(rect.angle)*rect.width/2,
        y:row.y+rect.height/2+Math.sin(rect.angle)*rect.width/2};
      break;
    case "puzzle-mirror":
      rect.angle=radians(value(row.angle,45));
      break;
    case "tactics-unit": {
      if(!board) break;
      const columns=value(board.columns,6),rows=value(board.rows,4);
      if(columns<2||rows<2) break;
      const width=board.width/columns,height=board.height/rows;
      const col=Math.floor((rect.center.x-board.x)/width);
      const rowIndex=Math.floor((rect.center.y-board.y)/height);
      if(col>=0&&rowIndex>=0&&col<columns&&rowIndex<rows){
        rect.center={x:board.x+(col+.5)*width,y:board.y+(rowIndex+.5)*height};
        rect.width=width*.65;
        rect.height=height*.65;
      }
      break;
    }
  }
  return rect;
}

export function mechanicPreviews(doc:Level,starter:Config["starter"]):MechanicPreview[] {
  const data=doc.mechanics, graphics=data?.graphics;
  if(!graphics&&!data?.stages?.some(row=>row.kind==="ladder")) return [];
  const previews:MechanicPreview[]=[];
  function add(item:ViewportSelection,rect:PreviewFootprint,key:string,fallback?:"ladder"){
    if(rect.width<=0||rect.height<=0) return;
    const asset=graphics?.[key];
    if(asset) previews.push({item,kind:"image",asset,...rect});
    else if(fallback) previews.push({item,kind:fallback,...rect});
  }
  function addArea(kind:"prop"|"physical-object"|"socket"|"surface"|"feature",rows:Area[]|undefined,size:number){
    for(const row of rows??[]) add({kind,id:row.id},footprint(row,size),row.id);
  }
  function addCentered(kind:"enemy"|"power-up",row:{id:string;x:number;y:number},size:number,key=row.id){
    add({kind,id:row.id},{center:{x:row.x,y:row.y},width:size,height:size,angle:0},key);
  }
  addArea("surface",data?.surfaces,48);
  addArea("socket",data?.sockets,28);
  addArea("feature",data?.features?.filter(row=>row.kind!=="spawn"),24);
  addArea("prop",data?.props,24);
  addArea("physical-object",data?.objects,20);
  for(const object of doc.objects){
    if(object.kind!=="checkpoint") continue;
    const depot=starter==="depot";
    add({kind:"object",id:object.id},{
      center:{x:object.x,y:object.y-(depot?0:19)},width:depot?20:22,height:depot?20:38,angle:0,
    },object.id);
  }
  for(const enemy of data?.enemies??[]){
    if(!enemy.entity) addCentered("enemy",enemy,20);
    if(enemy.destination) addCentered("enemy",{id:enemy.id,...enemy.destination},16,enemy.id+"/destination");
  }
  for(const powerUp of data?.player?.powerUps??[]) addCentered("power-up",powerUp,20);
  const stages=data?.stages??[], board=stages.find(row=>row.kind==="tactics-board");
  for(const row of stages) if(row.kind!=="tactics-unit")
    add({kind:"stage",id:row.id},stageFootprint(doc,row,board),row.id,row.kind==="ladder"?"ladder":undefined);
  for(const row of stages) if(row.kind==="tactics-unit")
    add({kind:"stage",id:row.id},stageFootprint(doc,row,board),row.id);
  return previews;
}

export function drawLadderPreview(ctx:CanvasRenderingContext2D,width:number,height:number) {
  const rail=Math.min(3,width*.17,height*.25);
  const outer=rail+Math.min(2,width*.13,height*.15);
  const left=(outer-width)/2, right=-left;
  const top=(outer-height)/2, bottom=-top;
  const rungs=Math.max(1,Math.round(height/12));
  ctx.lineCap="round";
  ctx.beginPath();
  ctx.moveTo(left,top);
  ctx.lineTo(left,bottom);
  ctx.moveTo(right,top);
  ctx.lineTo(right,bottom);
  for(let index=0;index<rungs;index++){
    const y=-height/2+(index+.5)*height/rungs;
    ctx.moveTo(left,y);
    ctx.lineTo(right,y);
  }
  ctx.strokeStyle="#35251d";
  ctx.lineWidth=outer;
  ctx.stroke();
  ctx.strokeStyle="#d7a05b";
  ctx.lineWidth=rail;
  ctx.stroke();
}

export function mechanicPreviewHit(art:MechanicPreview,point:XY) {
  const dx=point.x-art.center.x,dy=point.y-art.center.y;
  const cos=Math.cos(art.angle),sin=Math.sin(art.angle);
  return Math.abs(dx*cos+dy*sin)<=art.width/2&&Math.abs(-dx*sin+dy*cos)<=art.height/2;
}

export function mechanicPreviewCorners(art:MechanicPreview):XY[] {
  const cos=Math.cos(art.angle),sin=Math.sin(art.angle);
  return [-.5,.5].flatMap(x=>[-.5,.5].map(y=>({
    x:art.center.x+x*art.width*cos-y*art.height*sin,
    y:art.center.y+x*art.width*sin+y*art.height*cos,
  })));
}
