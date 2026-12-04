import {byId,composeInstance,num,object,records,str,titleOf,type RecordData} from "./adventureData";
import {transformSelectionPoint,type GroupTransform} from "./ViewportSelectionTools";
import type {XY} from "./data";
import {drawRegion} from "./atlas";
import {drawCampaignBranch} from "./adventureBranches";
import {drawRig} from "./rig";
import type {Project} from "./data";

export type WorldItem = {section:string;id:string;point?:number};
export type Bounds = XY & {width:number;height:number};
export type WorldShape={
  item:WorldItem; bounds:Bounds; label:string; x:number;y:number;width:number;height:number;
  angle:number; color:string; art:string; crop?:Bounds; points:XY[];branch?:RecordData;rig?:string;
};
type Layers={guides:boolean;art:boolean;routes:boolean};
const districts=["#305653","#366173","#49586a","#675551","#486657","#615d49","#555369"];
const routes:Record<string,string>={road:"#e8b376",walk:"#a5d4bd",water:"#75ccf1"};
const waterPatterns=new WeakMap<CanvasRenderingContext2D,CanvasPattern>();
function drawWater(ctx:CanvasRenderingContext2D) {
  let pattern=waterPatterns.get(ctx);
  if(!pattern){
    const tile=document.createElement("canvas");
    tile.width=tile.height=32;
    const brush=tile.getContext("2d");
    if(!brush)return;
    brush.strokeStyle="#39606b";brush.lineWidth=.8;brush.beginPath();brush.moveTo(0,14);
    brush.quadraticCurveTo(4,12,8,14);brush.quadraticCurveTo(12,16,16,14);brush.stroke();
    pattern=ctx.createPattern(tile,"repeat")??undefined;
    if(!pattern)return;
    waterPatterns.set(ctx,pattern);
  }
  ctx.save();
  const world=ctx.getTransform(),dpr=window.devicePixelRatio||1;
  ctx.setTransform(dpr,0,0,dpr,(world.e/dpr%32)*dpr,(world.f/dpr%32)*dpr);
  ctx.fillStyle=pattern;
  ctx.fillRect(-32,-32,ctx.canvas.width/dpr+64,ctx.canvas.height/dpr+64);
  ctx.restore();
}
export function routePoints(row:RecordData):XY[]{
  return Array.isArray(row.points)?row.points.filter(Array.isArray).map(p=>({x:num(p[0]),y:num(p[1])})):[];
}
function extents(points:XY[]):Bounds{
  const xs=points.map(p=>p.x),ys=points.map(p=>p.y),x=Math.min(...xs),y=Math.min(...ys);
  return {x,y,width:Math.max(...xs)-x,height:Math.max(...ys)-y};
}
export function adventureScene(data:RecordData,layers:Layers):WorldShape[]{
  function shape(section:string,row:RecordData,display=row):WorldShape {
    const x=num(row.x),y=num(row.y),width=Math.max(1,num(display.width,20)),height=Math.max(1,num(display.height,20));
    const angle=num(display.angle)*Math.PI/180, c=Math.cos(angle),s=Math.sin(angle);
    const w=Math.abs(c)*width+Math.abs(s)*height,h=Math.abs(s)*width+Math.abs(c)*height;
    const points=section==="routes"?routePoints(row):[];
    const region=display.sourceRegion;
    const crop=Array.isArray(region)&&region.length===4?{x:num(region[0]),y:num(region[1]),width:num(region[2]),height:num(region[3])}:undefined;
    const bounds=points.length?extents(points):["instances","presentation"].includes(section)?{x:x-w/2,y:y-h/2,width:w,height:h}:{x,y,width,height};
    return {item:{section,id:str(row.id)},label:titleOf(row),bounds,x,y,width,height,angle,art:str(display.art),crop,points,
      branch:display.scene_asset?display:undefined,rig:section==="presentation"?str(display.rig):undefined,
      color:section==="routes"?routes[str(row.kind)]||routes.road:str(display.color)};
  }
  const areas=layers.guides?records(data,"districts").map((r,i)=>{const area=shape("districts",r);area.color||=districts[i%districts.length];return area;}):[];
  const art=layers.art?records(data,"instances").map(row=>({row,display:composeInstance(data,row)}))
    .sort((a,b)=>num(a.display.layer)-num(b.display.layer)||num(a.row.y)-num(b.row.y)).map(({row,display})=>shape("instances",row,display)):[];
  const s=object(data.settings)?data.settings:undefined,d=records(data,"districts")[0],p=object(data.presentation)?data.presentation:{};
  const player=s&&layers.art?[shape("presentation",{...p,id:"",name:"Player",width:22,height:22,
    x:num(s.startX,num(d?.x)+num(d?.width)/2),y:num(s.startY,num(d?.y)+num(d?.height)/2)})]:[];
  return [...areas,...art,...(layers.routes?records(data,"routes").map(row=>shape("routes",row)):[]),...player];
}
export function transformAdventureItems(data:RecordData,items:WorldItem[],change:GroupTransform) {
  for(const item of items){
    if(item.section==="presentation"&&object(data.settings)){
      const s=data.settings,first=records(data,"districts")[0];
      const pos=transformSelectionPoint({x:num(s.startX,num(first?.x)+num(first?.width)/2),y:num(s.startY,num(first?.y)+num(first?.height)/2)},change);
      s.startX=pos.x;s.startY=pos.y;continue;
    }
    const row=byId(data,item.section,item.id);
    if(!row)continue;
    if(item.section==="routes"){
      row.points=routePoints(row).map(point=>{const {x,y}=transformSelectionPoint(point,change);return [x,y];});
    }else if(item.section==="instances"){
      const value=composeInstance(data,row),at=transformSelectionPoint({x:num(row.x),y:num(row.y)},change);
      row.x=at.x;row.y=at.y;
      if(change.mode!=="move"){
        const overrides=object(row.overrides)?row.overrides:{};
        if(change.mode==="rotate")overrides.angle=num(value.angle)+change.degrees;
        else {overrides.width=Math.max(1,num(value.width,20)*change.scale);overrides.height=Math.max(1,num(value.height,20)*change.scale);}
        row.overrides=overrides;
      }
    }else if(item.section==="districts"){
      const w=num(row.width),h=num(row.height);
      const at=transformSelectionPoint({x:num(row.x)+w/2,y:num(row.y)+h/2},change);
      const width=Math.max(1,w*change.scale),height=Math.max(1,h*change.scale);
      row.x=at.x-width/2;row.y=at.y-height/2;
      if(change.mode==="scale"){row.width=width;row.height=height;}
    }
  }
}
function segmentDistance(p:XY,a:XY,b:XY) {
  const dx=b.x-a.x,dy=b.y-a.y,length=dx*dx+dy*dy;
  const t=length?Math.min(1,Math.max(0,((p.x-a.x)*dx+(p.y-a.y)*dy)/length)):0;
  return Math.hypot(p.x-a.x-t*dx,p.y-a.y-t*dy);
}
export function adventureHits(scene:WorldShape[],p:XY,z:number,selection:WorldItem):WorldItem[] {
  const hits:WorldItem[]=[];
  for(let i=scene.length-1;i>=0;i--){
    const {item,x,y,width,height,angle,points,bounds}=scene[i];
    if(item.section==="routes"){
      const handle=item.id===selection.id && item.section===selection.section
        ? points.findIndex(point=>Math.hypot(p.x-point.x,p.y-point.y)*z<8):-1;
      if(handle>=0)hits.push({...item,point:handle});
      else if(points.some((b,n)=>n>0 && segmentDistance(p,points[n-1],b)*z<6))hits.push(item);
    }else if(item.section==="instances"||item.section==="presentation"){
      const dx=p.x-x,dy=p.y-y,c=Math.cos(angle),s=Math.sin(angle);
      if(Math.abs(c*dx+s*dy)<=width/2 && Math.abs(-s*dx+c*dy)<=height/2)hits.push(item);
    }else if(p.x>=bounds.x&&p.x<=bounds.x+bounds.width&&p.y>=bounds.y&&p.y<=bounds.y+bounds.height)hits.push(item);
  }
  return hits;
}

export function drawAdventure(ctx:CanvasRenderingContext2D,scene:WorldShape[],images:Map<string,HTMLImageElement>,
  selection:WorldItem,z:number,drag?:{item:WorldItem;origin:XY;latest:XY},project?:Pick<Project,"sceneAssets"|"rigs">) {
  drawWater(ctx);
  const selected=(item:WorldItem)=>item.section===selection.section&&item.id===selection.id;
  function location(item:WorldItem):XY {
    return drag && drag.item.section===item.section && drag.item.id===item.id
      ?{x:drag.latest.x-drag.origin.x,y:drag.latest.y-drag.origin.y}:{x:0,y:0};
  }
  for(const row of scene){
    const {item,width,height,points}=row, delta=location(item),x=row.x+delta.x,y=row.y+delta.y;
    if(item.section==="districts"){
      ctx.fillStyle=row.color;ctx.fillRect(x,y,width,height);
    }else if(item.section==="instances"||item.section==="presentation"){
      ctx.save();ctx.translate(x,y);ctx.rotate(row.angle);
      const img=images.get(row.art);
      let drawn=false;
      if(row.branch&&project){
        const base=row.branch.scene_size;ctx.save();if(Array.isArray(base))ctx.scale(width/num(base[0],width),height/num(base[1],height));
        drawn=drawCampaignBranch(ctx,row.branch,project,images);ctx.restore();
      }
      if(!drawn&&row.rig&&project?.rigs?.[row.rig]){drawRig(ctx,project.rigs[row.rig],"",0,images);drawn=true;}
      if(!drawn&&img)drawRegion(ctx,img,row.crop,-width/2,-height/2,width,height);
      else if(!drawn){ctx.fillStyle="#e1bc83";ctx.beginPath();ctx.arc(0,0,3.2/z,0,Math.PI*2);ctx.fill();}
      if(selected(item)){ctx.strokeStyle="#ffdd8f";ctx.lineWidth=2/z;ctx.strokeRect(-width/2,-height/2,width,height);}
      ctx.restore();
    }else if(points.length){
      const active=selected(item);
      const path=active&&drag?.item.point!==undefined?points.map((p,i)=>i===drag.item.point?drag.latest:p):points;
      ctx.save();ctx.beginPath();
      path.forEach((p,i)=>i?ctx.lineTo(p.x,p.y):ctx.moveTo(p.x,p.y));
      ctx.strokeStyle=active?"#ffe2a3":row.color;ctx.lineWidth=(active?3:1.6)/z;
      if(!active){ctx.globalAlpha=.72;ctx.setLineDash([5/z,3/z]);}
      ctx.stroke();ctx.restore();
      if(active)for(const p of path){
        ctx.beginPath();ctx.arc(p.x,p.y,4.2/z,0,Math.PI*2);ctx.fillStyle="#152f33";ctx.fill();
        ctx.strokeStyle="#ffdd8f";ctx.lineWidth=2/z;ctx.stroke();
      }
    }
  }
  for(const row of scene){
    if(row.item.section!=="districts")continue;
    const d=location(row.item),x=row.x+d.x,y=row.y+d.y,active=selected(row.item);
    ctx.strokeStyle=active?"#ffe3af":"rgba(185,215,202,.35)";ctx.lineWidth=(active?2.3:1)/z;
    ctx.strokeRect(x,y,row.width,row.height);
    ctx.font="650 "+(11/z)+"px Inter, sans-serif";ctx.textAlign="center";ctx.lineJoin="round";
    ctx.strokeStyle="#1b333b";ctx.lineWidth=3/z;ctx.strokeText(row.label,x+row.width/2,y+22/z);
    ctx.fillStyle="#e3e6d9";ctx.fillText(row.label,x+row.width/2,y+22/z);
  }
}
