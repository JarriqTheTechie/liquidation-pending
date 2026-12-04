const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {Project,listImages,readSceneAssets} = require('./project.cjs');
const {inside,read} = require('./files.cjs');
const {artRequestsFile,contents,commit} = require('./edits.cjs');
const {inspectVectors,isVector} = require('./vector.cjs');
const {artPolicy,directionReferences,assertReferences} = require('./art-direction.cjs');

const tables = ['stages','districts','prefabs','instances','routes','vehicles','items','holdings','contacts','missions',
  'encounters','endings','screens','rules'];
const objects=['settings','presentation'];
const revision = text => createHash('sha256').update(text).digest('hex');
const campaignRevision=(source,bindings)=>revision(bindings===undefined?source:JSON.stringify([source,bindings]));
class AdventureProject extends Project {
  config() {
    const config = read(inside(this.root,'game.json'));
    if (config.starter !== 'adventure' || config.adventure !== 'campaign.json')
      throw Error('An adventure project needs a campaign.json and the adventure starter.');
    return config;
  }
  data() {
    const source = contents(inside(this.root,this.config().adventure));
    if (source === null) throw Error('Missing campaign.json');
    const bindings=this.config().mechanicBindings;
    return {data:{...JSON.parse(source),...(bindings===undefined?{}:{projectInputs:bindings})},revision:campaignRevision(source,bindings)};
  }
  snapshot() {
    const config = this.config(), adventure = this.data(), assets = listImages(this.root).sort();
    inspectVectors(assets.filter(isVector).map(name=>({name,bytes:fs.readFileSync(inside(this.root,name))})));
    const rigs = {}, controllers = {};
    for (const [directory,collection] of [['rigs',rigs],['controllers',controllers]]) {
      const folder=inside(this.root,directory);
      if (fs.existsSync(folder)) for (const file of fs.readdirSync(folder,{recursive:true}))
        if (file.endsWith('.json')) {
          const name=directory+'/'+file.split(path.sep).join('/');
          collection[name]=read(inside(this.root,name));
        }
    }
    this.serial++;
    return {path:this.root,name:config.title,config,adventure,assets,rigs,controllers,sceneAssets:readSceneAssets(this.root),
      assetURLs:Object.fromEntries(assets.map(f=>[f,this.url(f)])),
      artRequests:read(inside(this.root,artRequestsFile),[])};
  }
  async saveCampaign(request, service) {
    const name = this.config().adventure, original = contents(inside(this.root,name));
    const configSource=contents(inside(this.root,'game.json')), config=JSON.parse(configSource);
    if (original === null || campaignRevision(original,config.mechanicBindings) !== request.revision)
      throw Error('The campaign changed on disk. Reopen it before saving this edit.');
    const changes=[],names=new Set();
    const {projectInputs,...campaign}=request.data;
    if(JSON.stringify(projectInputs)!==JSON.stringify(config.mechanicBindings)){
      if(projectInputs===undefined) delete config.mechanicBindings;
      else config.mechanicBindings=projectInputs;
      changes.push({name:'game.json',before:configSource,after:JSON.stringify(config,null,2)+'\n'});
    }
    for (const row of request.motion || []) {
      if (!/^(rigs|controllers)\/(?:[\w.-]+\/)*[\w.-]+\.json$/i.test(row.name) || names.has(row.name.toLowerCase()))
        throw Error('Choose a unique existing rig or controller asset.');
      names.add(row.name.toLowerCase());
      const source=contents(inside(this.root,row.name));
      if (JSON.stringify(source === null ? null : JSON.parse(source))!==JSON.stringify(row.before))
        throw Error('Actor asset changed on disk. Reopen before saving '+row.name+'.');
      changes.push({name:row.name,before:source,after:row.after===null ? null : JSON.stringify(row.after,null,2)+'\n'});
    }
    if (changes.some(change => change.after === null)) {
      const before = contents(inside(this.root,'project.toml'));
      changes.push({name:'project.toml',before,after:before});
    }
    await service('adventure-inspect',this.root,{data:request.data});
    if (request.motion?.length) await service('adventure-motion-inspect',this.root,{data:request.data,edits:request.motion});
    const updated = JSON.stringify(campaign,null,2)+'\n';
    commit(this.root,[{name,before:original,after:updated},...changes]);
    return {data:request.data,revision:campaignRevision(updated,projectInputs)};
  }
  async exportEditable(destination) {
    const home = fs.realpathSync(path.dirname(destination));
    const target = path.join(home,path.basename(destination)), delta=path.relative(this.root,target);
    if (!delta || !delta.startsWith('..'+path.sep) && delta!=='..' && !path.isAbsolute(delta))
      throw Error('Choose a destination outside this project.');
    if (fs.existsSync(target)) throw Error('Choose a new folder for your editable project.');
    const stage=await fs.promises.mkdtemp(path.join(home,'.studio-copy-'));
    try {
      await fs.promises.cp(this.root,stage,{recursive:true,filter:async file=>
        !['.git','__pycache__','.venv'].includes(path.basename(file)) && !(await fs.promises.lstat(file)).isSymbolicLink()});
      await fs.promises.rename(stage,target);
      return target;
    } finally { await fs.promises.rm(stage,{recursive:true,force:true}); }
  }
}

const str={type:'string'};
const schema={type:'object',additionalProperties:false,required:['summary','changes'],properties:{
  summary:str,changes:{type:'array',items:{type:'object',additionalProperties:false,
    required:['table','id','operation','fields'],properties:{table:{type:'string',enum:[...tables,...objects]},id:str,
      operation:{type:'string',enum:['upsert','remove']},fields:str}}}}};

async function creativeDraft(project,request,client,shape,instructions) {
  const policy=artPolicy(project.root), refs=policy ? directionReferences(project.root) : [];
  if (policy) assertReferences(refs);
  const images=[...new Map(refs.map(ref=>[ref.id,inside(project.root,ref.file)])).values()];
  const response=await client.propose({model:policy?.model||request.model,effort:policy?.effort||request.effort,images,schema:shape,
    prompt:[...(policy?[policy.quality,'Use the attached project art direction for creative decisions.']:[]),
      ...instructions].join('\n')});
  if (policy && (response.model!==policy.model || response.effort!==policy.effort))
    throw Error('The provider did not confirm the required model and effort.');
  return response.data;
}
async function draftAdventure(project,request,client,service) {
  if (!request.prompt?.trim()) throw Error('Describe the change you want to make.');
  const data = structuredClone(request.data), selected = request.selection;
  const section = request.section || selected?.collection;
  const selectionId=typeof selected==='string'?selected:selected?.id;
  if (request.actor) {
    const {campaign,slot}=request.actor;
    if (!['rig','controller'].includes(slot)) throw Error('Choose a rig or controller to draft.');
    const profile={...campaign.presentation};
    for (const [key, legacy] of [['rig', 'rigs/banker.json'], ['controller', 'controllers/banker.json']]) {
      if (profile[key] === undefined && fs.existsSync(inside(project.root, legacy))) profile[key] = legacy;
    }
    if (!profile[slot] || !data[slot]) throw Error('Choose a player animation asset in Presentation first.');
    const shape={type:'object',required:['summary','source'],additionalProperties:false,properties:{summary:str,source:str}};
    const result=await creativeDraft(project,request,client,shape,[
      'Revise the requested player animation asset. Return a short summary and its complete JSON encoded as a string.',
      'Preserve unrelated bones, artwork references, clips and transitions. The rig and controller must agree about clips.',
      JSON.stringify({request:request.prompt,assetToChange:slot,assets:data,availableTextures:listImages(project.root)})]);
    data[slot]=JSON.parse(result.source);
    const edits=['rig','controller'].filter(key=>profile[key]&&data[key]).map(key=>({name:profile[key],after:data[key]}));
    await service('adventure-motion-inspect',project.root,{data:campaign,edits});
    return {data,summary:result.summary};
  }
  const inventory = Object.fromEntries(tables.map(key=>[key,(data[key]||[]).map(row=>row.id)]));
  const rows=Array.isArray(data[section])?data[section]:[];
  const focus=objects.includes(section)?[data[section]]:rows.filter(r=>r.id===selectionId || !selectionId).slice(0,15);
  const proposal=await creativeDraft(project,request,client,schema,[
      'Propose data edits for an authored top-down adventure game. Return individual record changes; fields is a JSON object encoded as a string.',
      'Existing rows are merged at the top level. Preserve IDs and references. Use the requested scope. The user reviews the proposal before saving.',
      'Choose upsert for settings or presentation and supply changed properties in fields. Optional removal must preserve valid references.',
      JSON.stringify({request:request.prompt,section,selection:selectionId,settings:data.settings,available:inventory,
        selectedRows:focus,examples:Object.fromEntries(tables.map(key=>[key,data[key]?.[0]]))})]);
  for (const change of proposal.changes) {
    if (![...tables,...objects].includes(change.table)) throw Error('Invalid campaign table.');
    const fields=JSON.parse(change.fields);
    if (!fields || Array.isArray(fields) || typeof fields!=='object') throw Error('Expected campaign fields.');
    if (objects.includes(change.table)) {
      if (change.operation!=='upsert') throw Error('The campaign must retain its '+change.table+'.');
      data[change.table]={...data[change.table],...fields};
      continue;
    }
    if (typeof change.id!=='string' || !change.id.trim()) throw Error('Give the proposed row a stable ID.');
    const entries=data[change.table]??=[], index=entries.findIndex(row=>row.id===change.id);
    if (change.operation==='remove') {
      if (index<0) throw Error('Cannot remove an unknown '+change.table+' entry.');
      entries.splice(index,1);
    } else {
      const row={...entries[index],...fields,id:change.id};
      if (index<0) entries.push(row); else entries[index]=row;
    }
    data[change.table]=entries;
  }
  await service('adventure-inspect',project.root,{data});
  return {data,summary:proposal.summary};
}
module.exports={AdventureProject,draftAdventure};
