import {drawRegion} from "./atlas";
import {drawPolygon} from "./polygonArt";
import {drawRig} from "./rig";
import {previewSceneBranches} from "./sceneBranches";
import {tilePalette,transform,type Level,type Node2D,type Project} from "./data";
import {composeInstance,object,records,str,type RecordData} from "./adventureData";

export function branchLevel(row:RecordData):Level{
  const overrides=object(row.branch_overrides)?row.branch_overrides as Node2D["overrides"]:undefined;
  return {id:"world",name:"World",width:1,height:1,version:16,objects:[],world2d:{transforms:[{}],entities:[
    {kind:"scene_instance",transform:0,name:"branch",scene_asset:str(row.scene_asset),overrides}]}};
}
export function campaignTimelineTargets(data:RecordData,library:Project["sceneAssets"]){
  const player=object(data.presentation)?data.presentation:{};
  const placements:[string,RecordData][]=[["player",player],...records(data,"instances").map((row):[string,RecordData]=>[str(row.id),composeInstance(data,row)])];
  if(player.hudScene)placements.push(["@hud",{scene_asset:player.hudScene}]);
  return placements.flatMap<Pick<Node2D,"name"|"kind"|"displayName"|"material"|"rig">>(([name,row])=>{
    if(!row.scene_asset)return [{name,displayName:str(row.name),kind:name==="player"&&row.rig?"rig":"sprite",
      material:str(row.material),rig:name==="player"?str(row.rig):undefined}];
    const level=branchLevel(row);
    level.world2d.entities[0].name=name;
    return previewSceneBranches(level,library).level.world2d.entities;
  });
}
export function drawCampaignBranch(ctx:CanvasRenderingContext2D,row:RecordData,project:Pick<Project,"sceneAssets"|"rigs">,images:Map<string,HTMLImageElement>){
  if(!project.sceneAssets?.[str(row.scene_asset)])return false;
  const {level}=previewSceneBranches(branchLevel(row),project.sceneAssets);
  for(const node of [...level.world2d.entities].sort((a,b)=>(a.layer??0)-(b.layer??0))){
    if(node.visible===false)continue;
    ctx.save();const m=transform(level,node.transform);ctx.transform(m.a,m.b,m.c,m.d,m.e,m.f);
    ctx.globalAlpha*=node.opacity??1;
    if(node.kind==="rig"&&node.rig&&project.rigs?.[node.rig]){
      ctx.scale(node.flip_x?-1:1,node.flip_y?-1:1);drawRig(ctx,project.rigs[node.rig],node.initial_clip??"",0,images);
    }else if(node.kind==="tile_layer"&&node.tileset&&node.rows){
      const ts=node.tileset,im=images.get(ts.texture),tiles=tilePalette(ts.tiles);
      if(im)node.rows.forEach((r,y)=>r.forEach((id,x)=>{const t=tiles.get(id);if(t)drawRegion(ctx,im,t.region,x*ts.tile_width,y*ts.tile_height,ts.tile_width,ts.tile_height);}));
    }else if(node.kind==="sprite"){
      const frame=node.clips?.[node.initial_clip??""]?.frames[0],im=images.get(frame?.texture??node.texture??"");
      if(im){const r=frame?.region??node.region,w=node.size?.x??r?.width??im.width,h=node.size?.y??r?.height??im.height,p=frame?.pivot??node.pivot??{x:.5,y:.5};
        ctx.translate(-p.x*w+(node.flip_x?w:0),-p.y*h+(node.flip_y?h:0));ctx.scale(node.flip_x?-1:1,node.flip_y?-1:1);
        if(node.polygon)drawPolygon(ctx,im,r,node.polygon,w,h);else drawRegion(ctx,im,r,0,0,w,h);}
    }
    ctx.restore();
  }
  return true;
}
