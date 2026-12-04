const fs = require('node:fs');
const path = require('node:path');
const {inside,read,json}=require('./files.cjs');
const {create}=require('./project.cjs');
const {synchronize}=require('./shared-scenes.cjs');
const filename='scene-catalog.json';
function catalogRoot(folder){
  const parent=path.dirname(folder),root=path.dirname(parent);
  return path.basename(parent)==='scene-projects' && fs.existsSync(path.join(root,filename)) ? root : folder;
}
function snapshot(folder){
  const root=catalogRoot(folder), file=inside(root,filename), config=read(inside(root,'game.json'));
  const catalog=fs.existsSync(file)?read(file):{version:1,start:'main',player:'player',
    scenes:[{id:'main',name:config.title,project:'.',starter:config.starter,portals:[]}]};
  const levels=Object.fromEntries(catalog.scenes.map(scene=>{
    const game=read(inside(inside(root,scene.project),'game.json'));
    return [scene.id,(game.levels??[]).map(level=>level.id)];
  }));
  return {root,catalog,levels,enabled:fs.existsSync(file),active:catalog.scenes.find(row=>inside(root,row.project)==folder)?.id??'main'};
}
function change(folder,request,template){
  const state=snapshot(folder),{catalog,root}=state;
  const row=catalog.scenes.find(row=>row.id===request.id);
  if(request.method==='open'){
    if(!row)throw Error('Choose a catalog scene.');
    return inside(root,row.project);
  }
  if(request.method==='share'){
    if(!row||row.id!==state.active||!/^scenes\/.+\.scene\.json$/.test(request.file)||request.file.includes('/catalog-shared/'))
      throw Error('Choose a local reusable scene to share.');
    const source=read(inside(folder,request.file));
    if(!source.world2d)throw Error('Expected a reusable 2D scene.');
    catalog.shared??=[];
    if(!catalog.shared.some(item=>item.owner===row.id&&item.file===request.file))catalog.shared.push({owner:row.id,file:request.file});
  }else if(request.method==='add'){
    const name=String(request.name??'').trim(),id=name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
    if(!id || catalog.scenes.some(row=>row.id===id))throw Error('Choose a distinct scene name.');
    const parent=inside(root,'scene-projects');
    fs.mkdirSync(parent,{recursive:true});
    const target=create(template,parent,id,request.profile??'pixel-art',request.example?'example':'blank');
    catalog.scenes.push({id,name,project:path.relative(root,target).split(path.sep).join('/'),starter:request.starter,portals:[]});
  }else if(request.method==='start'){
    if(!row)throw Error('Choose a catalog scene.');
    catalog.start=row.id;
  }else if(request.method==='portals'){
    if(!row||!Array.isArray(request.portals))throw Error('Choose a catalog scene.');
    for(const gate of request.portals){
      const dimensions=gate.shape==='rectangle'||'width' in gate||'height' in gate?['width','height']:['radius'];
      if(!catalog.scenes.some(s=>s.id===gate.to) || !['x','y','arrivalX','arrivalY'].every(k=>Number.isFinite(gate[k])) ||
          !dimensions.every(k=>Number.isFinite(gate[k])&&gate[k]>0))
        throw Error('Set a destination, portal coordinates and positive dimensions.');
      if((gate.level&&!state.levels[row.id].includes(gate.level))||(gate.arrivalLevel&&!state.levels[gate.to].includes(gate.arrivalLevel)))
        throw Error('Select a level belonging to the corresponding scene.');
    }
    row.portals=request.portals;
  }else return state;
  synchronize(root,catalog);
  json(inside(root,filename),catalog);
  return snapshot(folder);
}
function refresh(folder){
  const state=snapshot(folder);
  if(state.enabled)synchronize(state.root,state.catalog);
}
module.exports={catalogRoot,snapshot,change,refresh};
