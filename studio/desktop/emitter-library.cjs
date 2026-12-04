const fs = require('node:fs');
const {inside,read,json} = require('./files.cjs');
const {snapshot} = require('./scene-catalog.cjs');
const {synchronize} = require('./shared-scenes.cjs');

function library(root) {
  const directory=inside(root,'emitters');
  const files=fs.existsSync(directory)?fs.readdirSync(directory,{recursive:true}):[];
  return Object.fromEntries(files.filter(file=>file.endsWith('.emitter.json')).sort().map(entry=>{
    const file='emitters/'+entry.replaceAll('\\','/');
    return [file,read(inside(root,file))];
  }));
}

async function save(root,{file,definition,previous},inspect) {
  if(!/^emitters\/[a-z][a-z0-9-]{0,62}\.emitter\.json$/.test(file))
    throw Error('Choose a name beginning with a letter, followed by letters, numbers or hyphens.');
  await inspect('emitter-inspect',root,{definition});
  const target=inside(root,file);
  if(JSON.stringify(read(target,null))!==JSON.stringify(previous??null))
    throw Error('This emitter changed on disk. Reopen Rendering before saving it.');
  json(target,definition);
  const state=snapshot(root);
  if(state.enabled){
    const {catalog}=state;
    catalog.shared??=[];
    if(!catalog.shared.some(item=>item.owner===state.active && item.file===file)){
      catalog.shared.push({owner:state.active,file});
      json(inside(state.root,'scene-catalog.json'),catalog);
    }
    synchronize(state.root,catalog);
  }
  return library(root);
}
module.exports={library,save};
