const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const { test } = require('node:test');
const { artworkDeletion } = require('./desktop/art-deletion.cjs');
const { Authoring } = require('./desktop/authoring.cjs');
const { json, write } = require('./desktop/files.cjs');
const { commit, recover } = require('./desktop/edits.cjs');
const { watchProjectArtwork } = require('./desktop/artwork-watch.cjs');

test('the active artwork watch follows nested files and a replaced art directory', {timeout:10000}, async t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'liquid-art-watch-'));
  const art = path.join(root, 'art');
  let wake, updates = 0;
  const watch = watchProjectArtwork(root, () => { updates++; wake?.(); });
  t.after(() => { watch.close(); fs.rmSync(root, {recursive:true, force:true}); });
  async function change(action) {
    let timer;
    const next = new Promise((resolve, reject) => {
      wake = resolve;
      timer = setTimeout(() => reject(Error('Missing artwork change notification')), 2500);
    });
    try {
      action();
      await next;
    } finally {
      wake = undefined;
      clearTimeout(timer);
    }
  }
  await change(() => write(path.join(art, 'market', 'stall.PNG'), 'first version'));
  await change(() => write(path.join(art, 'market', 'stall.PNG'), 'second version'));
  await change(() => fs.renameSync(path.join(art, 'market'), path.join(art, 'props')));
  await change(() => fs.unlinkSync(path.join(art, 'props', 'stall.PNG')));
  await change(() => fs.renameSync(art, path.join(root, 'old-art')));
  await change(() => write(path.join(art, 'new.svg'), 'new artwork'));
  const before = updates;
  watch.refresh();
  watch.close();
  write(path.join(art, 'another.png'), 'after closing');
  await new Promise(resolve => setTimeout(resolve, 220));
  assert.equal(updates, before);
});

function projectFixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'liquid-art-delete-'));
  t.after(() => fs.rmSync(root, {recursive:true,force:true}));
  const snapshot = {config:{levels:[]}, documents:{}, assets:[], rigs:{}};
  const project = {root, token:randomUUID(), snapshot:()=>snapshot};
  const metadata = {versions:[], active:{}, styles:[]};
  const file = 'art/Test fixture.png';
  const bytes = Buffer.from([0, 128, 255, 10]);
  const art = path.join(root, file);
  write(art, bytes);
  write(path.join(root, 'project.toml'), 'scenes = []\nfiles = []\n');
  snapshot.assets.push(file);
  const update = () => json(path.join(root,'.studio/art.json'),metadata);
  update();
  return {project, snapshot, metadata, file, bytes, art, update};
}

test('artwork deletion lists current room, rig, campaign and manifest uses', t => {
  const {project,snapshot,file} = projectFixture(t);
  snapshot.config.levels.push({id:'pier',path:'levels/pier.json'});
  snapshot.documents.pier = {id:'pier',name:'Pier',asset_root:'..',world2d:{entities:[{name:'Lights',kind:'sprite',texture:file}]}};
  snapshot.rigs['rigs/bird.json'] = {parts:[{id:'wings',texture:file}]};
  snapshot.adventure = {data:{prefabs:[{id:'sign',name:'Sign',art:file}]}};
  const {review} = artworkDeletion(project,{kind:'asset',file},true);
  assert.deepEqual(review.uses.map(use=>use.kind),['room','rig','adventure','manifest']);
  assert.equal(review.uses[0].room,'pier');
  assert.equal(review.uses[2].id,'sign');
});

test('deleting a binary project asset preserves exact bytes through Undo and Redo', async t => {
  const {project,file,art,bytes} = projectFixture(t);
  const authoring = new Authoring({validate:async staging => {
    assert.notEqual(staging,project.root);
    assert.equal(fs.existsSync(path.join(staging,'project.toml')),true);
  }});
  const {review,edits} = artworkDeletion(project,{kind:'asset',file});
  assert.equal(review.uses.length,0);
  const result = await authoring.commitEdit(project,edits);
  assert.equal(fs.existsSync(art),false);
  const redo = await authoring.undo(project,{id:result.undoId});
  assert.deepEqual(fs.readFileSync(art),bytes);
  await authoring.undo(project,{id:redo.undoId});
  assert.equal(fs.existsSync(art),false);
});

test('active or parent revisions report the dependent revisions and preserve shared source files', t => {
  const {project,metadata,file,bytes,update} = projectFixture(t);
  const id = randomUUID(), child = randomUUID();
  const parentPath = '.studio/revisions/' + id + '.png';
  const childPath = '.studio/revisions/' + child + '.png';
  const sourceFile = '.studio/sources/source.png';
  metadata.versions.push({id,target:file,file:parentPath,sourceFile},
    {id:child,target:file,file:childPath,sourceFile,parentId:id});
  metadata.active[file] = id;
  for (const relative of [parentPath,childPath,sourceFile]) write(path.join(project.root,relative),bytes);
  update();
  const parent = artworkDeletion(project,{kind:'revision',id});
  assert.deepEqual(parent.review.uses.map(use=>use.id),[id,child]);
  const draft = artworkDeletion(project,{kind:'revision',id:child});
  assert.equal(draft.review.uses.length,0);
  commit(project.root,draft.edits);
  assert.equal(fs.existsSync(path.join(project.root,childPath)),false);
  assert.equal(fs.existsSync(path.join(project.root,sourceFile)),true);
});

test('an interrupted binary deletion recovers the original bytes', t => {
  const {project,art,file,bytes} = projectFixture(t);
  const {edits} = artworkDeletion(project,{kind:'asset',file});
  json(path.join(project.root,'.studio/content-transaction.json'),{changes:edits});
  fs.unlinkSync(art);
  recover(project.root);
  assert.deepEqual(fs.readFileSync(art),bytes);
});
