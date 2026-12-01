const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {inside, read} = require('./files.cjs');
const {contents} = require('./edits.cjs');

const controllerPath = name => typeof name === 'string' && /^controllers\/(?:[\w.-]+\/)*[\w.-]+\.json$/i.test(name);

// These are the stock pre-controller scripts from the 0.6 release. User
// scripts retain ownership of their tick loop and can feed custom signals.
const previousAdapters = {
  bellhop: {'game.py':'7152707266d62d6fb7dffb9434a70b63bddb0879ac8a55067b60cfa3196b4169',
    'main.py':'de3578fd4fe93c6890961754a8e79d465cebb21b8d838ec14c9e8478537482d3',
    'presentation.py':'5e759ea51178ba9d0ce59c1e33eadb397a1e33eadb397a1e115fdc8a47753496924853932e7d'},
  depot: {'main.py':'12cd23032cfc9f0b9c70f5148954494c7f17f14ff5d8b60d42eb34d61760ef7d'}
};

function adapterEdits(project, documents) {
  if (!documents.some(doc=>doc?.world2d?.entities?.some(actor=>actor.animation_controller))) return [];
  const changes = [];
  for (const [name,hash] of Object.entries(previousAdapters[project.config().starter || 'bellhop'] || {})) {
    const before = contents(inside(project.root,name)), after = contents(inside(project.template,name));
    if (before===null || after===null) return [];
    const normalized = before.replaceAll('\r\n','\n');
    if (normalized === after.replaceAll('\r\n','\n')) continue;
    if (createHash('sha256').update(normalized).digest('hex') !== hash) return [];
    changes.push({name,before,after});
  }
  return changes;
}

function controllerFiles(root) {
  const folder = inside(root, 'controllers');
  if (!fs.existsSync(folder)) return {};
  const files = {};
  function visit(directory) {
    for (const entry of fs.readdirSync(directory, {withFileTypes:true})) {
      const file = path.join(directory, entry.name);
      if (entry.isDirectory()) visit(file);
      if (entry.isFile() && /\.json$/i.test(entry.name)) {
        const name = path.relative(root, file).split(path.sep).join('/');
        files[name] = read(inside(root, name));
      }
    }
  }
  visit(folder);
  return files;
}

function controllerEdits(root, rows = []) {
  const names = new Set();
  return rows.map(({name, before, after}) => {
    if (!controllerPath(name) || names.has(name.toLowerCase())) throw Error('Choose a unique JSON asset in controllers/.');
    names.add(name.toLowerCase());
    const source = contents(inside(root,name));
    if (JSON.stringify(source === null ? null : JSON.parse(source)) !== JSON.stringify(before))
      throw Error('Controller changed on disk. Reopen before saving: ' + name);
    return {name, before:source, after:after === null ? null : JSON.stringify(after,null,2)+'\n'};
  });
}

// Every actor sharing an asset must be able to play its clips. Include unsaved
// rig and room edits so an asset and its binding can be saved in one transaction.
function validationItems(project, request, onlyPath) {
  const files = controllerFiles(project.root), rigs = new Map();
  for (const row of request.controllerChanges || []) {
    if (row.after === null) delete files[row.name];
    else files[row.name] = row.after;
  }
  for (const row of request.rigChanges || []) rigs.set(row.name,row.after);
  const config = request.config || project.config();
  const removedRigs = new Set((request.rigChanges ?? []).filter(row => row.after === null).map(row => row.name.toLowerCase()));
  const items = [], bound = new Set();
  for (const room of config.levels) {
    const doc = request.documents?.[room.id] || (room.id === request.level && request.document) ||
      read(inside(project.root,room.path));
    for (const actor of doc.world2d?.entities || []) {
      if (actor.kind === 'rig' && removedRigs.has(actor.rig?.toLowerCase()))
        throw Error('Rig is in use by ' + room.id + '/' + (actor.name ?? 'actor') + ': ' + actor.rig);
      const name = actor.animation_controller;
      if (!name || (onlyPath && onlyPath !== name)) continue;
      const graph = files[name] ?? (controllerPath(name) ? null : read(inside(project.root,name)));
      if (!graph) throw Error('Missing controller for ' + room.id + '/' + actor.name + ': ' + name);
      let clips = actor.clips;
      if (actor.kind === 'rig') {
        if (!rigs.has(actor.rig)) rigs.set(actor.rig,project.readRig(actor.rig));
        clips = rigs.get(actor.rig)?.clips;
      } else if (actor.kind !== 'sprite') throw Error('Animation controllers require a sprite or rig.');
      bound.add(name);
      items.push({name:room.id+'/'+actor.name+' ('+name+')',graph,clips:Object.keys(clips || {})});
    }
  }
  for (const row of request.controllerChanges || []) {
    if (row.after && !bound.has(row.name)) items.push({name:row.name,graph:row.after,clips:Object.values(row.after.states || {})});
  }
  return {items,bound};
}

async function validateEdits(project, request, service, onlyPath) {
  controllerEdits(project.root,request.controllerChanges);
  const {items,bound} = validationItems(project,request,onlyPath);
  const removed = [...request.rigChanges??[],...request.controllerChanges??[]]
    .filter(row => row.after === null).map(row => row.name);
  if (removed.length) await service('animation-delete-check',project.root,{removed});
  if (items.length) {
    await service('animation-validate',project.root,{items});
    // Animation validation runs in another process. Refuse edits whose bindings changed during the check.
    if (JSON.stringify(validationItems(project,request,onlyPath).items) !== JSON.stringify(items))
      throw Error('Animation bindings changed while validating. Reopen the project and try again.');
  }
  return bound;
}

const string = {type:'string'}, flag = {type:'boolean'};
const array = items => ({type:'array',items});
const record = properties => ({type:'object',properties,required:Object.keys(properties),additionalProperties:false});
const condition = record({input:string,op:{enum:['==','!=','<','<=','>','>='],type:'string'},value:{anyOf:[flag,{type:'number'}]}});
const proposalSchema = record({summary:string,initial:string,states:array(record({name:string,clip:string})),
  transitions:array(record({id:string,from:string,to:string,event:{type:['string','null']},conditions:array(condition),
    finished:flag,restart:flag}))});

async function draftController(project, request, client, service) {
  const {graph, clips, prompt, model, effort} = request;
  if (typeof prompt !== 'string' || !prompt.trim()) throw Error('Describe the animation change.');
  await service('animation-validate',project.root,{items:[{name:'Current controller',graph,clips}]});
  const {data} = await client.propose({model,effort,schema:proposalSchema,prompt:[
    'Draft a revision of the supplied 2D animation state machine. Use only the supplied clips, declared inputs and events.',
    'Preserve existing behavior except where the request changes it. Return all states and the complete ordered transition list.',
    'The first matching transition wins each fixed tick. * matches any source. Conditions are ANDed. finished checks clip completion.',
    'A null event means no pulse is required. A same-state edge needs restart=true. Inputs keep their declared bool or number types.',
    JSON.stringify({current:graph,availableClips:clips,request:prompt})
  ].join('\n')});
  const states = Object.fromEntries(data.states.map(s=>[s.name,s.clip]));
  if (Object.keys(states).length !== data.states.length) throw Error('Draft repeats a state name.');
  const candidate = {...graph,initial:data.initial,states,transitions:data.transitions.map(({event,...row})=>
    event === null ? row : {...row,event})};
  await service('animation-validate',project.root,{items:[{name:'AI draft',graph:candidate,clips}]});
  return {graph:candidate,summary:data.summary};
}
module.exports = {controllerFiles,controllerEdits,controllerPath,validateEdits,draftController,adapterEdits};
