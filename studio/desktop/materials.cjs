const fs = require('node:fs');
const {randomUUID} = require('node:crypto');
const {inside} = require('./files.cjs');
const {commit, contents} = require('./edits.cjs');
const {hash,shaderFile,sourceLibrary,readSource} = require('./material-sources.cjs');
const {materialUsage} = require('./material-usage.cjs');

const history = new Map();
const validPath = /^materials\/[a-z0-9][a-z0-9_-]{0,59}\.material\.json$/;
const mirrored = /^materials\/catalog-shared\/[\w-]+\/(?:[\w -]+\/)*[\w -]+\.material\.json$/i;
const sharedPath = path=>path?.split('/').includes('catalog-shared');
function safeFile(root, file) {
  if (!validPath.test(file) && !mirrored.test(file)) throw Error('Choose a material in this project.');
  return inside(root, file);
}
function library(root) {
  const files=[];
  function visit(folder) {
    const path=inside(root,folder);
    if (!fs.existsSync(path)) return;
    for(const entry of fs.readdirSync(path,{withFileTypes:true})){
      const name=folder+'/'+entry.name;
      if(entry.isDirectory() && sharedPath(name))visit(name);
      else if(entry.isFile() && (validPath.test(name)||mirrored.test(name)))files.push(name);
    }
  }
  visit('materials');
  return files.sort();
}
function inspect(root, file) {
  if (!file) return null;
  const source = contents(safeFile(root, file));
  if (source === null) return null;
  const doc = JSON.parse(source);
  if (doc.format !== 'sprite-material-1') throw Error('Unsupported sprite material.');
  const shader = doc.sourceFile ? readSource(root,doc.sourceFile) : null;
  const changedSources=Object.entries(doc.sourceDigests ?? {}).filter(([name,digest])=>
    (name===doc.sourceFile ? shader.revision : readSource(root,name).revision)!==digest).map(([name])=>name);
  return {file, source:shader?.text ?? doc.source, sourceFile:doc.sourceFile, sourceRevision:shader?.revision,
    sourceDependencies:doc.sourceDependencies ?? [],changedSources,usedBy:materialUsage(root,file),readOnly:mirrored.test(file),
    parameters:doc.parameters,textures:doc.textures??[null,null],uniforms:doc.uniforms??[],revision:hash(source)};
}
function remember(root, edits, file) {
  const id = randomUUID();
  history.set(id, {root, edits, file});
  if (history.size > 100) history.delete(history.keys().next().value);
  return id;
}
function ensureUnassigned(root, file) {
  const uses = materialUsage(root,file);
  if (uses.length) throw Error('Remove this material from ' + uses.join(', ') + ' before undoing its creation.');
}
function result(root, file, changes=[]) {
  return {files:library(root),sources:sourceLibrary(root),document:inspect(root,file),
    undoId:changes.length ? remember(root,changes,file) : undefined};
}

function related(root, paths, except) {
  return library(root).filter(name=>validPath.test(name) && name !== except).flatMap(name=>{
    const before=contents(safeFile(root,name)), doc=JSON.parse(before);
    return Object.keys(doc.sourceDigests ?? {}).some(p=>paths.has(p)) ? [{name,before,doc}] : [];
  });
}

async function compileChanges(root,payload,service,current,isHelper) {
  const file = isHelper ? payload.material : payload.file;
  if (mirrored.test(file)) throw Error('Edit this catalog material in its owning scene or make a unique copy.');
  const before = isHelper ? null : contents(safeFile(root,file));
  const doc = before === null ? {} : JSON.parse(before);
  if (!isHelper && hash(before) !== (payload.revision ?? null)) throw Error('This material changed on disk. Reopen it before saving.');
  const sourceFile = isHelper ? payload.file :
    payload.sourceFile || doc.sourceFile || 'shaders/' + file.slice('materials/'.length,-'.material.json'.length) + '.hlsl';
  if(sharedPath(sourceFile))throw Error('Edit this shader in its owning scene or make a unique material copy.');
  const sourceBefore = contents(shaderFile(root,sourceFile,isHelper ? '.hlsli' : '.hlsl'));
  const expected = isHelper ? payload.revision : ('sourceRevision' in payload ? payload.sourceRevision : doc.sourceDigests?.[sourceFile]);
  const source = isHelper ? payload.text : payload.source;
  if (typeof source !== 'string' || (isHelper && source.length > 65536)) throw Error('Enter shader source text.');
  if (hash(sourceBefore)!==(expected ?? null) && sourceBefore!==source) throw Error(sourceFile+' changed on disk. Reopen the source before saving.');
  const changes = [], baked = [];
  const overrides = {[sourceFile]:source};
  const paths = new Set([sourceFile]);
  const compile = async (name,original,settings,entry,text)=>{
    const compiled = await service('material-compile',root,{source:text,sourceFile:entry,
      uniforms:settings.uniforms ?? [],sourceOverrides:overrides});
    compiled.parameters=settings.parameters;
    compiled.textures=settings.textures ?? [null,null];
    baked.push(compiled);
    const after = JSON.stringify(compiled) + '\n';
    if (after!==original) changes.push({name,before:original,after});
    return compiled;
  };
  if (!isHelper) {
    const params=payload.parameters, textures=payload.textures ?? [null,null];
    if (!Array.isArray(params) || params.length!==4 || params.some(p=>!Number.isFinite(p) || Math.abs(p)>1e30))
      throw Error('Enter four finite parameters between -1e30 and 1e30.');
    if (!Array.isArray(textures) || textures.length!==2) throw Error('Choose two material texture inputs.');
    for (const name of textures) if (name!==null && (!/\.(png|svg)$/i.test(name) || !fs.statSync(inside(root,name)).isFile()))
      throw Error('Choose a project PNG or SVG texture.');
    const compiled=await compile(file,before,payload,sourceFile,source);
    // An externally saved include can be picked up by recompiling any user of it.
    for (const [name,digest] of Object.entries(compiled.sourceDigests)) {
      if (doc.sourceDigests?.[name] && doc.sourceDigests[name]!==digest) paths.add(name);
    }
  }
  const except=isHelper ? undefined : file;
  const users=related(root,paths,except);
  for (const {name,before:original,doc:material} of users) {
    const entry = material.sourceFile;
    const text=entry===sourceFile ? source : readSource(root,entry).text;
    if (text===null) throw Error('Missing shader source ' + entry);
    await compile(name,original,material,entry,text);
  }
  if (isHelper && !users.length) {
    await service('material-compile',root,{sourceFile:'helper-check.hlsl',source:'#include "'+sourceFile+'"\nreturn color;',sourceOverrides:overrides});
  }
  if (!current()) throw Error('The project changed during compilation.');
  const names=users.map(u=>u.name);
  if (related(root,paths,except).map(u=>u.name).join('\n')!==names.join('\n')) throw Error('A material using this source changed during compilation. Reopen the source before saving.');
  for (const record of baked) for (const [name,digest] of Object.entries(record.sourceDigests)) {
    if (hash(name===sourceFile ? source : contents(shaderFile(root,name)))!==digest) throw Error(name+' changed during compilation.');
  }
  if (sourceBefore!==source) changes.push({name:sourceFile,before:sourceBefore,after:source});
  return result(root,file,changes.length ? commit(root,changes) : []);
}
async function materialCommand(command, project, payload, service, current) {
  const root = project.root;
  if (payload.projectPath !== root) throw Error('Reopen materials in the current project.');
  if (command === 'materialLibrary') return result(root,payload.file);
  if (command === 'materialSourceRead') return readSource(root,payload.file);
  if (command === 'materialIncludeSave') return compileChanges(root,payload,service,current,true);
  if (command === 'materialPreview') {
    if(payload.compiledMaterial) safeFile(root,payload.compiledMaterial);
    return service('material-preview',root,payload);
  }
  if (command === 'materialCamera') return service('material-camera',root,payload);
  if (command === 'materialUnique') {
    const source=contents(safeFile(root,payload.file));
    if(source===null||hash(source)!==payload.revision)throw Error('Reopen the current material before copying it.');
    const base=payload.file.split('/').at(-1).slice(0,-'.material.json'.length).toLowerCase().replace(/[^a-z0-9_-]/g,'-').slice(0,48);
    let copy='materials/'+base+'-copy.material.json';
    const folder=()=> 'shaders/'+copy.split('/').at(-1).split('.')[0]+'/';
    for(let i=2;fs.existsSync(safeFile(root,copy)) || fs.existsSync(inside(root,folder()));i++)
      copy='materials/'+base+'-copy-'+i+'.material.json';
    let after=source;
    const edits=[];
    if(mirrored.test(payload.file)){
      const doc=JSON.parse(source), pending={};
      function local(name) {
        const canonical=doc.catalogShaderPaths?.[name] ?? name.replace(/\/catalog-shared\/[\w-]+\//,'/');
        shaderFile(root,folder()+canonical);
        return folder()+canonical;
      }
      for(const [name,digest] of Object.entries(doc.sourceDigests ?? {})){
        const value=readSource(root,name);
        if(value.revision!==digest)throw Error('Reopen the owning scene to refresh '+name+'.');
        pending[local(name)]=value.text;
      }
      const sourceFile=doc.sourceFile ? local(doc.sourceFile) : folder()+'shader.hlsl';
      pending[sourceFile] ??= doc.source;
      const compiled=await service('material-compile',root,{source:pending[sourceFile],sourceFile,sourceOverrides:pending,uniforms:doc.uniforms ?? []});
      if(!current() || contents(safeFile(root,payload.file))!==source)throw Error('The shared material changed during copying.');
      after=JSON.stringify({...compiled,parameters:doc.parameters,textures:doc.textures ?? [null,null]})+'\n';
      for(const [name,text] of Object.entries(pending))edits.push({name,before:null,after:text});
    }
    const inverse=commit(root,[{name:copy,before:null,after},...edits]);
    return result(root,copy,inverse);
  }
  if (command === 'materialUndo') {
    const entry = history.get(payload.id);
    if (!entry || entry.root !== root) throw Error('This material edit has expired.');
    for (const edit of entry.edits) if (edit.after === null) {
      if (validPath.test(edit.name)) ensureUnassigned(root,edit.name);
      else if (related(root,new Set([edit.name])).some(user=>!entry.edits.some(change=>change.name===user.name)))
        throw Error('Remove other material references to '+edit.name+' before undoing its creation.');
    }
    const inverse = commit(root,entry.edits);
    history.delete(payload.id);
    return result(root,entry.file,inverse);
  }
  return compileChanges(root,payload,service,current,false);
}
module.exports = {materialCommand};
