const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { contents, editFile } = require('./edits.cjs');
const { inside, targetName } = require('./files.cjs');

const artFile = '.studio/art.json';
const samePath = (left, right) => typeof left === 'string' &&
  path.posix.normalize(left.replaceAll('\\', '/')).toLowerCase() === right.toLowerCase();
function hasPath(value, file) {
  if (typeof value === 'string') return samePath(value, file);
  return !!value && typeof value === 'object' && Object.values(value).some(item => hasPath(item, file));
}

function assetUses(snapshot, state, file, declared) {
  const uses = [];
  for (const room of Object.values(snapshot.documents ?? {})) {
    const base = room.asset_root === undefined ? '..' : room.asset_root;
    for (const [index, entity] of (room.world2d?.entities ?? []).entries()) {
      const textures = [entity.texture,entity.tileset?.texture,...Object.values(entity.clips??{})
        .flatMap(clip=>(clip.frames??[]).map(frame=>frame.texture))].filter(name=>typeof name==='string');
      const parent = snapshot.config.levels.find(level => level.id === room.id)?.path ?? 'levels/room.json';
      if (textures.some(texture=>samePath(path.posix.join(path.posix.dirname(parent),base.replaceAll('\\','/'),texture.replaceAll('\\','/')),file)
          || samePath(texture,file))) uses.push({
        kind: 'room', room: room.id, entity: index,
        label: `${room.name ?? room.id} · ${entity.name ?? entity.kind}`,
      });
    }
    for (const [key, texture] of Object.entries(room.mechanics?.graphics ?? {})) {
      if (samePath(texture, file)) uses.push({
        kind: 'mechanic', room: room.id, id: key.split('/')[0],
        label: `${room.name ?? room.id} · Mechanic graphic · ${key}`,
      });
    }
  }
  for (const [rig, data] of Object.entries(snapshot.rigs ?? {})) {
    for (const part of data.parts ?? [])
      if (samePath(part.texture, file)) uses.push({kind:'rig', file:rig, label:`${rig} · ${part.id}`});
  }
  for (const [resource,set] of Object.entries(snapshot.tileSets??{}))
    if(samePath(set.texture,file))uses.push({kind:'tileset',file:resource,label:resource});
  for (const [name, value] of Object.entries(snapshot.config.art ?? {}))
    if (samePath(value, file)) uses.push({kind:'project', label:`Project artwork · ${name}`});
  for (const [collection, rows] of Object.entries(snapshot.adventure?.data ?? {})) {
    for (const row of Array.isArray(rows) ? rows : [rows])
      for (const [field, value] of Object.entries(row ?? {}))
        if (hasPath(value, file)) uses.push({
          kind:'adventure', collection, id:row?.id, field,
          label:`${collection} · ${row?.name ?? row?.id ?? 'settings'} · ${field}`,
        });
  }
  for (const [kind, data] of [['story',snapshot.story],['rules',snapshot.rules],['scenarios',snapshot.scenarios]]) {
    if (hasPath(data, file)) uses.push({kind, label:`Project ${kind}`});
  }
  for (const request of snapshot.artRequests ?? [])
    if (hasPath(request, file)) uses.push({kind:'art-request', label:`Artwork request · ${request.target}`});
  for (const revision of state.versions) {
    const {target, placement, ...source} = revision;
    if (hasPath(source, file)) uses.push({
      kind:'revision', id:revision.id, file:target, label:`Revision for ${target}`,
    });
  }
  for (const style of state.styles)
    if (hasPath(style.references, file)) uses.push({kind:'style', label:`Style references · ${style.name}`});
  if (declared && !uses.some(use => use.kind === 'project'))
    uses.push({kind:'manifest', label:'Export files · project.toml'});
  return uses;
}

function artworkDeletion(project, request, declared = false) {
  const { kind, file: requested, id } = request;
  const before = contents(inside(project.root, artFile)), state = JSON.parse(before);
  const snapshot = project.snapshot(request.level);
  let label, uses, edits;
  if (kind === 'asset') {
    const file = targetName(requested);
    if (!snapshot.assets.includes(file)) throw Error('The artwork is no longer in the project library.');
    label = file;
    uses = assetUses(snapshot, state, file, declared);
    edits = [{name:file, before:contents(editFile(project.root, file, 'base64'), 'base64'), after:null, encoding:'base64'}];
    // Both directions compare history so Redo cannot strand a new draft or adoption.
    const active = Object.hasOwn(state.active, file);
    if (active) delete state.active[file];
    edits.push({name:artFile,before,after:active ? JSON.stringify(state,null,2)+'\n' : before});
  } else if (kind === 'revision') {
    const version = state.versions.find(row => row.id === id);
    if (!version) throw Error('The artwork revision has already been removed.');
    const index = state.versions.filter(row => row.target === version.target).indexOf(version);
    label = `Revision ${index+1} of ${version.target}`;
    uses = Object.entries(state.active).filter(([, active]) => active === id).map(([file]) => ({
      kind:'revision', id, file, label:`Active artwork · ${file}`,
    }));
    for (const row of state.versions) {
      if (row.id !== id && (row.parentId === id || hasPath(row, version.file)))
        uses.push({kind:'revision', id:row.id, file:row.target, label:`Dependent revision · ${row.target}`});
    }
    state.versions = state.versions.filter(row => row.id !== id);
    if (!/^\.studio\/revisions\/[0-9a-f-]{36}\.(?:png|svg)$/i.test(version.file))
      throw Error('The revision needs a Studio revision file.');
    const file = editFile(project.root, version.file, 'base64');
    edits = [
      {name:artFile,before,after:JSON.stringify(state,null,2)+'\n'},
      {name:version.file,before:contents(file,'base64'),after:null,encoding:'base64'},
    ];
  } else throw Error('Choose artwork or a revision to delete.');
  const revision = createHash('sha256').update(JSON.stringify([before, uses, edits])).digest('hex');
  return {review:{label, uses, revision}, edits};
}

module.exports = { artworkDeletion };
