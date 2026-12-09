const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFile } = require('node:child_process');
const { promisify } = require('node:util');
const { Project, create } = require('./desktop/project.cjs');
const { materialize, readBase, rebaseProposal } = require('./desktop/proposals.cjs');
const { Authoring } = require('./desktop/authoring.cjs');
const { json, read } = require('./desktop/files.cjs');
const { commit, recover } = require('./desktop/edits.cjs');

test('renaming a shared rig clip updates its linked rooms, graph, combat timeline, cues and rules together',t=>{
  const {clipRenameEdits}=require('./desktop/clip-rename.cjs');
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'studio-clip-rename-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const save=(file,data)=>json(path.join(root,file),data), get=file=>read(path.join(root,file));
  const actor={kind:'rig',name:'hero',rig:'rigs/hero.json',animation_controller:'controllers/hero.json',initial_clip:'kick'};
  const definition={duration:1}, scope=['arena','hall'];
  const config={rules:'rules.json',levels:scope.map(id=>({id,path:'levels/'+id+'.json'}))};
  for(const {id,path:file} of config.levels)save(file,{id,world2d:{entities:[actor]}});
  save(actor.rig,{clips:{kick:definition,idle:definition}});
  save(actor.animation_controller,{states:{attack:'kick'}});
  save('rules.json',{rules:[{id:'hit',room:'arena',when:{event:'clip.finished',source:'arena/hero',filters:{clip:'kick'}},
    then:[{type:'clip.play',target:'arena/hero',value:'kick'},{type:'sequence.play',target:'finish'}]}]});
  save('.studio/rule-tests.json',[{id:'spar',room:'arena',when:[{event:'clip.started',source:'arena/hero',data:{clip:'kick'}}]}]);
  save('story.json',{sequences:{finish:[{kind:'animation',target:'hero',clip:'kick'}]},combat:{
    fighters:{boxer:{entity:'hero',moves:{jab:{clip:'kick',timeline:[{pose:0}]}}}},encounters:{duel:{room:'arena',player:'boxer',rival:'dummy'}}}});
  const rename=()=>clipRenameEdits({root,config:()=>config},{level:'arena',index:0,actor:'hero',from:'kick',to:'strike'});
  const edits=rename(), inverse=commit(root,edits);
  assert.deepEqual(Object.keys(get(actor.rig).clips),['strike','idle']);
  for(const row of config.levels)assert.equal(get(row.path).world2d.entities[0].initial_clip,'strike');
  assert.equal(get(actor.animation_controller).states.attack,'strike');
  assert.deepEqual(get('story.json').combat.fighters.boxer.moves.jab,{clip:'strike',timeline:[{pose:0}]});
  assert.equal(get('story.json').sequences.finish[0].clip,'strike');
  const rule=get('rules.json').rules[0];assert.equal(rule.when.filters.clip,'strike');assert.equal(rule.then[0].value,'strike');
  assert.equal(get('.studio/rule-tests.json')[0].when[0].data.clip,'strike');
  commit(root,inverse);assert.deepEqual(rename(),edits);
  save('levels/hall.json',{id:'hall',world2d:{entities:[{...actor,kind:'sprite',rig:undefined,clips:{kick:definition}}]}});
  assert.throws(rename,/another actor/);
});

test('shared scene source updates reach other catalog scenes and preserve placement overrides',t=>{
  const {synchronize}=require('./desktop/shared-scenes.cjs');
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'studio-shared-scenes-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const other=path.join(root,'scene-projects','arena');
  fs.mkdirSync(other,{recursive:true});fs.mkdirSync(path.join(root,'art'));
  fs.writeFileSync(path.join(root,'art','Guard.png'),Buffer.from([1,2,3]));
  const source='scenes/guard.scene.json',target='scenes/catalog-shared/main/guard.scene.json';
  const node={kind:'sprite',name:'guard',texture:'art/Guard.png',opacity:1};
  const asset={version:1,source:{room:'home',entity:'guard'},world2d:{entities:[node]}};
  const catalog={scenes:[{id:'main',project:'.'},{id:'arena',project:'scene-projects/arena'}],shared:[{owner:'main',file:source}]};
  const room={kind:'scene_instance',scene_asset:target,overrides:{$root:{opacity:.6}}};
  json(path.join(other,'levels','room.json'),room);
  json(path.join(root,source),asset);synchronize(root,catalog);
  const copy=()=>read(path.join(other,target)),texture=copy().world2d.entities[0].texture;
  assert.deepEqual(fs.readFileSync(path.join(other,texture)),Buffer.from([1,2,3]));
  node.opacity=.25;json(path.join(root,source),asset);synchronize(root,catalog);
  assert.equal(copy().world2d.entities[0].opacity,.25);
  assert.deepEqual(copy().catalogSource,{owner:'main',file:source});
  assert.deepEqual(read(path.join(other,'levels','room.json')),room);
});

const repo = path.resolve(__dirname, '..');
const template = path.join(repo, 'engine/example/depot');
const run = promisify(execFile);
const stall = {
  type: 'scenery', room: 'room', id: 'fish-stall', x: 54, y: 88, width: 80, height: 32, layer: 2,
  shapes: [
    { fill: '#4a4943', points: [{x: 0, y: 0}, {x: 80, y: 0}, {x: 80, y: 32}, {x: 0, y: 32}] },
    { fill: '#967583', points: [{x: 0, y: 0}, {x: 80, y: 0}, {x: 74, y: 8}, {x: 4, y: 8}] },
  ],
};
function fixture(t, data) {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-transaction-check-'));
  t.after(() => fs.rmSync(work, { recursive: true, force: true, maxRetries: 3 }));
  const root = path.join(work, 'game');
  fs.cpSync(template, root, { recursive: true });
  const projectAt = (folder) => new Project(folder, path.join(work, 'library'), {}, template);
  const author = new Authoring({
    client: { propose: async () => ({ data, model: 'fixture', effort: 'low' }) },
    template: () => template,
    projectAt,
    validate: (folder) =>
      run(path.join(repo, '.venv/Scripts/python.exe'), ['-m', 'studio.service', 'validate', folder], {
        cwd: repo,
      }),
  });
  return { root, work, project: projectAt(root), author };
}
test('an empty room can preview, apply and undo editable market scenery with no source artwork', async t => {
  const data = {summary: 'Add two market stalls.', operations: [stall, {...stall, id: 'tea-stall', x: 174}], artRequests: []};
  const {work, author} = fixture(t, data);
  const root = create(path.join(repo,'engine/example/empty_2d'), work, 'Market', 'hand-painted', 'empty');
  const project = author.projectAt(root);
  const draft = await author.generate(project, {kind: 'room', prompt: 'Lay out the stalls', level: 'room'});
  const room = draft.documents.room;
  const stalls = room.world2d.entities.filter(e => e.name?.endsWith('-stall'));
  assert.equal(stalls.length, 2);
  assert.equal(stalls[0].texture, stalls[1].texture);
  const texture = stalls[0].texture;
  assert.deepEqual(Object.keys(draft.sceneryArtwork), [texture]);
  assert.match(draft.sceneryArtwork[texture], /<polygon id="shape-2" fill="#967583"/);
  const file = path.join(root, texture);
  assert.equal(fs.existsSync(file), false);
  const applied = await author.apply(project, {id: draft.id});
  assert.equal(fs.readFileSync(file, 'utf8'), draft.sceneryArtwork[texture]);
  assert.deepEqual(applied.project.documents.room.world2d.transforms[stalls[0].transform].position, {x: 54, y: 88});

  const revision = await author.generate(project, {kind: 'room', prompt: 'Keep the existing shops', level: 'room'})
    .then(() => null, error => error.message);
  assert.match(revision, /unchanged/);
  data.operations = [{...stall, y: 92}];
  const moved = await author.generate(project, {kind: 'room', prompt: 'Move the fish stall', level: 'room'});
  assert.deepEqual(moved.sceneryArtwork, {});
  const level = project.level('room'), saved = read(level);
  saved.world2d.entities.find(e => e.name === stall.id).layer = 3;
  json(level, saved);
  assert.match(rebaseProposal(project, moved).conflicts.join(' '), /fish-stall/);
  json(level, room);

  const undone = await author.undo(project, {id: applied.undoId});
  assert.equal(fs.existsSync(file), false);
  assert.equal(undone.project.documents.room.world2d.entities.length, 0);
  await author.undo(project, {id: undone.undoId});
  assert.equal(fs.readFileSync(file, 'utf8'), draft.sceneryArtwork[texture]);
});

test('project ideas carry scenery files into the created game and reject invalid artwork or conflicting IDs', async t => {
  const shop = {...stall, room: 'dispatch'};
  const data = {summary: 'Place a stall', operations: [shop], artRequests: []};
  const {project, work, author} = fixture(t, data);
  const base = readBase(project);
  for (const [update, message] of [
    [{id: 'player'}, /different scene entity/], [{id: base.documents.dispatch.objects[0].id}, /gameplay object/],
    [{width: 1}, /vertices inside/], [{shapes: [{...shop.shapes[0], fill: 'url(external)'}]}, /hex color/],
  ]) {
    assert.throws(() => materialize(base, 'room', {...data, operations: [{...shop, ...update}]}), message);
  }
  const draft = await author.generate(null, {kind: 'idea', starter: 'depot', prompt: 'Add the market stall'});
  const root = await author.create(draft.id, work, 'Generated Market');
  const texture = read(path.join(root, 'levels/dispatch.json')).world2d.entities.find(e => e.name === stall.id).texture;
  assert.equal(fs.readFileSync(path.join(root, texture), 'utf8'), draft.sceneryArtwork[texture]);
});
const request = { kind: 'doors', prompt: 'Add a delivery route with a marked arrival.', level: 'dispatch' };
const data = {
  summary: 'Connect the dispatch door to a new arrival.',
  operations: [
    { type: 'marker', kind: 'arrival', room: 'sorting', id: 'delivery-arrival', x: 80, y: 100 },
    {
      type: 'door',
      room: 'dispatch',
      id: 'delivery-door',
      x: 72,
      y: 72,
      width: 18,
      height: 25,
      targetLevel: 'sorting',
      targetArrival: 'delivery-arrival',
    },
  ],
  artRequests: [{ target: 'art/door.png', prompt: 'A blue door.', kind: 'sprite' }],
};

test('preview, concurrent edit, re-review and one-step undo preserve both rooms and artwork requests', async (t) => {
  const { root, project, author } = fixture(t, data);
  const draft = await author.generate(project, request);
  const sorting = path.join(root, 'levels/sorting.json');
  const dispatch = path.join(root, 'levels/dispatch.json');
  assert(!read(dispatch).objects.some((o) => o.id === 'delivery-door'));
  const changed = read(sorting);
  changed.name = 'Hand-edited sorting room';
  json(sorting, changed);
  const before = [dispatch, sorting].map((f) => fs.readFileSync(f, 'utf8'));
  const refreshed = await author.apply(project, { id: draft.id });
  assert(refreshed.stale && refreshed.proposal.id !== draft.id);
  assert((await author.apply(project, { id: refreshed.proposal.id })).stale);
  const applied = await author.apply(project, {
    id: refreshed.proposal.id,
    reviewHash: refreshed.proposal.baseHash,
  });
  assert.equal(applied.project.documents.sorting.name, changed.name);
  assert.equal(applied.project.artRequests[0].target, 'art/door.png');
  assert(read(sorting).objects.some((o) => o.id === 'delivery-arrival'));
  assert(read(dispatch).objects.some((o) => o.targetArrival === 'delivery-arrival'));
  const undone = await author.undo(project, { id: applied.undoId });
  assert.deepEqual(
    [dispatch, sorting].map((f) => fs.readFileSync(f, 'utf8')),
    before,
  );
  assert.deepEqual(undone.project.artRequests, []);
  const redone = await author.undo(project, { id: undone.undoId });
  assert.deepEqual(redone.project.documents, applied.project.documents);
});

test('invalid destination cannot partially create an arrival or change a room', async (t) => {
  const invalid = structuredClone(data);
  invalid.operations[1].targetArrival = 'missing';
  const { project, author } = fixture(t, invalid);
  const before = project.snapshot();
  await assert.rejects(author.generate(project, request), /arrival/);
  assert.deepEqual(project.snapshot().documents, before.documents);
});

test('a painted idea keeps its profile and art defaults through revision, review, and project creation', async t => {
  const {author,work}=fixture(t,data);
  const prompts=[];
  author.client.propose=async ({prompt})=>{
    prompts.push(prompt);
    return {model:'fixture',effort:'low',data:{summary:'Two connected painted gardens.',
      operations:[{type:'title',name:'Tidal Garden'}],artRequests:[]}};
  };
  const draft=await author.generate(null,{kind:'idea',starter:'depot',artProfile:'hand-painted',prompt:'A painted garden'});
  assert.equal(draft.config.artProfile,'hand-painted');
  const revision=await author.generate(null,{kind:'idea',previousId:draft.id,prompt:'Change the lighting'});
  assert.equal(revision.config.artProfile,'hand-painted');
  assert(prompts.every(prompt=>prompt.includes('Art profile: Hand Painted') && prompt.includes('"artProfile":"hand-painted"')));
  const created=await author.create(revision.id,work);
  assert.equal(read(path.join(created,'game.json')).artProfile,'hand-painted');
  assert.equal(read(path.join(created,'.studio/art.json')).defaults.styleId,'ink-and-watercolor');
  const pixel=await author.generate(null,{kind:'idea',starter:'depot',prompt:'An orbital depot'});
  assert.equal(pixel.config.artProfile,'pixel-art');
  assert(prompts.at(-1).includes('Art profile: Pixel Art'));
  const vector=await author.generate(null,{kind:'idea',starter:'depot',artProfile:'vector',prompt:'An orbital depot in vector art'});
  assert.equal(vector.config.artProfile,'vector');
  assert(prompts.at(-1).includes('Art profile: Vector'));
  const vectorProject=await author.create(vector.id,work,'Orbital Depot');
  assert.equal(read(path.join(vectorProject,'game.json')).artProfile,'vector');
  assert.equal(read(path.join(vectorProject,'.studio/art.json')).defaults.styleId,'orbital-deco');
});

test('transaction recovery rolls back an interrupted write and preserves unrelated external work', (t) => {
  const { root } = fixture(t, data);
  const journal = path.join(root, '.studio/content-transaction.json');
  const file = path.join(root, 'game.json'),
    before = fs.readFileSync(file, 'utf8');
  const changes = [{ name: 'game.json', before, after: 'interrupted' }];
  json(path.join(journal, 'edits.json'), { changes });
  fs.writeFileSync(file, 'external');
  assert.throws(() => recover(root), /external change/);
  assert.equal(fs.readFileSync(file, 'utf8'), 'external');
  fs.writeFileSync(file, 'interrupted');
  recover(root);
  assert.equal(fs.readFileSync(file, 'utf8'), before);
  assert(!fs.existsSync(journal));
  assert.throws(
    () => commit(root, [...changes, { name: 'levels/dispatch.json', before: 'obsolete', after: '{}' }]),
    /changed/,
  );
  assert.equal(fs.readFileSync(file, 'utf8'), before);
  assert(!fs.existsSync(journal));
});
