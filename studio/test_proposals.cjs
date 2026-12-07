const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { Project } = require('./desktop/project.cjs');
const {
  materialize,
  readBase,
  generateProposal,
  assertCurrent,
  rebaseProposal,
} = require('./desktop/proposals.cjs');
const { commit, diffProject } = require('./desktop/edits.cjs');
const { json } = require('./desktop/files.cjs');

function fixture(t, starter = 'depot') {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-proposal-test-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const root = path.join(dir, 'game'),
    template = path.resolve(__dirname, '../engine/example', starter);
  fs.cpSync(template, root, { recursive: true });
  return new Project(root, path.join(dir, 'library'), null, template);
}
const data = (...operations) => ({ summary: 'Review changes', operations, artRequests: [] });
const paint = {
  type: 'paint',
  room: 'dispatch',
  layer: 'floor',
  column: 4,
  row: 5,
  columns: 2,
  rows: 1,
  tile: 3,
};
const clip = {
  type: 'clip',
  room: 'dispatch',
  sprite: 'player',
  name: 'salute',
  loop: false,
  frames: [{ x: 0, y: 0, width: 16, height: 16, seconds: 0.1 }],
};
const marker = { type: 'marker', room: 'dispatch', id: 'test-sample', kind: 'pickup', x: 88, y: 120 };

test('compact provider outlines produce the same artwork and editable geometry as existing scenery drafts', async t => {
  const project = fixture(t), base = readBase(project);
  const points = [{x:0,y:0}, {x:40,y:0}, {x:40,y:28}, {x:0,y:28}];
  const outline = '0,0 40,0 40,28 0,28';
  const scenery = vertices => ({type:'scenery', room:'dispatch', id:'market-awning',
    x:32, y:42, width:40, height:28, layer:2, shapes:[{fill:'#777755', points:vertices}]});
  const previous = {...data(scenery(points)), ...materialize(base, 'room', data(scenery(points)))};
  const prompt = 'Keep the market awning and change its layout';
  const draft = await generateProposal(project, {propose:async options => {
    const variant = options.schema.properties.operations.items.anyOf.find(item=>item.properties.type.enum[0]==='scenery');
    assert.equal(variant.properties.shapes.items.properties.points.type, 'string');
    assert(options.prompt.includes(JSON.stringify(scenery(outline))));
    assert(!options.prompt.includes(JSON.stringify(scenery(points))));
    return {data:data(scenery(outline))};
  }}, {kind:'room', previous, prompt});
  assert.deepEqual(draft.operations, previous.operations);
  assert.deepEqual(draft.sceneryArtwork, previous.sceneryArtwork);
  assert.deepEqual(rebaseProposal(project, draft).documents, draft.documents);
  for (const invalid of ['0,0 0,1', '0,0 40,0 nope', '0,0 40,0 1.5,28', '0,0 40,0 1,29', Array(33).fill('0,0').join(' ')])
    assert.throws(()=>materialize(base, 'room', data(scenery(invalid))), /Scenery points|vertices inside/);
});

test('room layout previews accept all 512 edits and enforce the same limits advertised to the provider', async t => {
  const project = fixture(t), base = readBase(project);
  const edits = Array.from({ length: 512 }, (_, i) => ({ ...marker, id: 'stall-' + i }));
  const provider = { propose: async ({ schema }) => {
    assert.equal(schema.properties.operations.minItems, 1);
    assert.equal(schema.properties.operations.maxItems, edits.length);
    assert.equal(schema.properties.artRequests.maxItems, 12);
    return { data: data(...edits), model: 'fixture', effort: 'low' };
  }};
  const draft = await generateProposal(project, provider, { kind: 'room', prompt: 'Build an expansive market' });
  assert.equal(draft.changes.length, edits.length);
  assert.equal(draft.documents.dispatch.objects.filter(o => o.id.startsWith('stall-')).length, edits.length);
  assert.equal(readBase(project).baseHash, base.baseHash);
  assert.throws(() => materialize(base, 'room', data(...edits, marker)), /513 edits.*up to 512/);
  assert.throws(() => materialize(base, 'objects', data(...edits.slice(0, 97))), /97 edits.*up to 96/);
  const artRequest = { target: 'art/parcel.png', kind: 'sprite', prompt: 'Market stall' };
  assert.throws(() => materialize(base, 'room', { ...data(marker), artRequests: Array(13).fill(artRequest) }),
    /13 textures.*up to 12/);
});

test('room layout generation can repair empty and oversized responses without dropping requested edits', async t => {
  const project = fixture(t);
  for (const [edits, error] of [[[], /no edits/], [Array(513).fill(marker), /513 edits/]]) {
    const prompts = [];
    const provider = { propose: async ({ prompt }) => {
      prompts.push(prompt);
      return { data: prompts.length === 1 ? data(...edits) : data(marker, paint), model: 'fixture', effort: 'low' };
    }};
    const draft = await generateProposal(project, provider, { kind: 'room', prompt: 'Build a market with a path' });
    assert.equal(prompts.length, 2);
    assert.match(prompts[1], error);
    assert.match(prompts[1], /Build a market with a path/);
    assert.deepEqual(draft.operations, [marker, paint]);
    if (edits.length) assert(!prompts[1].includes(JSON.stringify(edits)));
  }
  await assert.rejects(generateProposal(project, { propose: async () => ({ data: data() }) },
    { kind: 'room', prompt: 'Build a market' }), /no edits.*concrete change/);
});

test('room proposals preserve a rig-driven player and validate its required clips', t => {
  const project=fixture(t);
  const file=path.join(project.root,'levels/dispatch.json');
  const doc=JSON.parse(fs.readFileSync(file,'utf8'));
  const ix=doc.world2d.entities.findIndex(e=>e.name==='player');
  const transform=doc.world2d.entities[ix].transform;
  doc.world2d.entities[ix]={kind:'rig',name:'player',rig:'rigs/keeper.json',transform};
  json(file,doc);
  const rig=path.join(project.root,'rigs/keeper.json');
  json(rig,{clips:{idle:{},walk:{}}});
  const proposed=materialize(readBase(project),'objects',data(marker));
  assert.deepEqual(proposed.documents.dispatch.world2d.entities[ix],doc.world2d.entities[ix]);
  json(rig,{clips:{idle:{}}});
  assert.throws(()=>materialize(readBase(project),'objects',data(marker)),/required player clip/);
});

test('idea materializes normal game documents with bounded assets and contains no disk mutations', (t) => {
  const project = fixture(t),
    base = readBase(project);
  const result = materialize(base, 'idea', {
    ...data({ type: 'title', name: 'Lunar Dispatch' }, paint, marker, clip, {
      type: 'preset',
      name: 'Lunar',
      settings: [{ field: 'speed', value: 170 }],
    }),
    artRequests: [{ target: 'art/parcel.png', kind: 'sprite', prompt: 'Sample' }],
  });
  assert.equal(result.documents.dispatch.world2d.entities[0].rows[5][4], 3);
  assert.deepEqual(result.documents.dispatch.world2d.entities.find((e) => e.name === 'player').clips.salute, {
    frames: [{ region: { x: 0, y: 0, width: 16, height: 16 }, seconds: 0.1 }],
    loop: false,
  });
  assert.deepEqual(result.config.movementPresets.Lunar, { ...base.config.movementPresets.Depot, speed: 170 });
  assert.equal(result.artRequests[0].width, base.assets['art/parcel.png'].width);
  assert(result.documents.dispatch.objects.some((o) => o.id === 'test-sample'));
  assert.equal(readBase(project).baseHash, base.baseHash);
});
test('invalid edits, stale references and unknown paths are rejected before review', (t) => {
  const base = readBase(fixture(t));
  for (const [kind, op, reason] of [
    ['tiles', { ...paint, column: 900 }, /rectangle/],
    ['tiles', { ...paint, tile: 700 }, /tile ID/],
    ['objects', { ...marker, x: -2 }, /outside/],
    ['objects', { ...marker, kind: 'spawn' }, /one spawn/],
    ['objects', { ...marker, id: '__proto__' }, /Invalid name/],
    [
      'doors',
      {
        type: 'door',
        room: 'dispatch',
        id: 'exit',
        x: 90,
        y: 80,
        width: 16,
        height: 16,
        targetLevel: 'sorting',
        targetArrival: 'absent',
      },
      /arrival/,
    ],
    ['clips', { ...clip, frames: [{ ...clip.frames[0], x: 999 }] }, /timed frames/],
    ['movement', { type: 'preset', name: 'Slow', settings: [{ field: 'jump', value: 0 }] }, /Invalid/],
    [
      'objects',
      { type: 'sprite', room: 'dispatch', id: 'wire', x: 15, y: 28, texture: '../other.png' },
      /existing project PNG/,
    ],
    ['room', { type: 'room', room: '../outside', name: 'Lab', copyFrom: 'dispatch' }, /filename-safe/],
  ])
    assert.throws(() => materialize(base, kind, data(op)), reason);
  assert.throws(
    () =>
      materialize(base, 'objects', {
        ...data(marker),
        artRequests: [{ kind: 'sprite', target: '.studio/draft.png', prompt: 'texture' }],
      }),
    /existing project PNG/,
  );
});
test('rebasing isolated changes preserves manual edits and highlights overlapping cells', async (t) => {
  const project = fixture(t);
  const provider = { propose: async () => ({ data: data(paint), model: 'fixture', effort: 'low' }) };
  const draft = await generateProposal(project, provider, { kind: 'tiles', prompt: 'Mark cells' });
  assertCurrent(project, draft);
  const initial = readBase(project);
  const doc = initial.documents.dispatch;
  doc.name = 'Renamed by editor';
  const rows = doc.world2d.entities[0].rows;
  rows[2][2] = 4;
  json(project.level('dispatch'), doc);
  assert.throws(() => assertCurrent(project, draft), /changed/);
  let rebased = rebaseProposal(project, draft);
  assert.deepEqual(rebased.conflicts, []);
  assert.equal(rebased.documents.dispatch.name, 'Renamed by editor');
  assert.equal(rebased.documents.dispatch.world2d.entities[0].rows[2][2], 4);
  rows[5][4] = 4;
  json(project.level('dispatch'), doc);
  rebased = rebaseProposal(project, draft);
  assert.equal(rebased.conflicts.length, 1);
  assert.equal(rebased.base.documents.dispatch.world2d.entities[0].rows[5][4], 4);
  assert.equal(rebased.documents.dispatch.world2d.entities[0].rows[5][4], 3);
  const undo = commit(project.root, diffProject(project, rebased.config, rebased.documents));
  commit(project.root, undo);
  assertCurrent(project, rebased);
});
test('Bellhop supports validated room cloning, platform-specific objects and true multi-room undo', (t) => {
  const project = fixture(t, 'bellhop'),
    before = readBase(project);
  const result = materialize(
    before,
    'room',
    data(
      { type: 'room', room: 'annex', name: 'Roof annex', copyFrom: 'rooftops' },
      {
        type: 'lift',
        room: 'annex',
        id: 'new-lift',
        x: 30,
        y: 40,
        width: 16,
        height: 8,
        travelX: 10,
        travelY: 0,
        speed: 5,
      },
      {
        type: 'door',
        room: 'rooftops',
        id: 'to-annex',
        x: 20,
        y: 25,
        width: 16,
        height: 24,
        targetLevel: 'annex',
        targetArrival: 'from-clocktower',
      },
    ),
  );
  const undo = commit(project.root, diffProject(project, result.config, result.documents));
  assert(fs.existsSync(project.level('annex')));
  commit(project.root, undo);
  assert.equal(readBase(project).baseHash, before.baseHash);
  assert(!fs.existsSync(path.join(project.root, 'levels/annex.json')));
});
test('tile generation confines the provider to the selected room, layer and rectangle, including revised proposals', async (t) => {
  const project = fixture(t);
  const region = { layer: 'floor', column: 3, row: 5, columns: 3, rows: 1 };
  const options = { kind: 'tiles', prompt: 'Color this area', level: 'dispatch', region };
  const bad = {
    propose: async () => ({ data: data({ ...paint, column: 5 }), model: 'fixture', effort: 'low' }),
  };
  await assert.rejects(generateProposal(project, bad, options), /selected rectangle/);
  const good = { propose: async () => ({ data: data(paint), model: 'fixture', effort: 'low' }) };
  const draft = await generateProposal(project, good, options);
  assert.deepEqual(draft.region, region);
  assert.deepEqual(rebaseProposal(project, draft).region, region);
  const atlas = path.join(project.root, 'art/tiles.png');
  // An ancillary trailing byte changes the file fingerprint without changing the PNG dimensions.
  fs.appendFileSync(atlas, 'X');
  assert.throws(() => assertCurrent(project, draft), /changed/);
  assert.equal(rebaseProposal(project, draft).conflicts.length, 1);
});
function proposalClient() {
  const { CodexClient } = require('./desktop/codex.cjs');
  const client = new CodexClient();
  client.proc = {};
  client.models = async () => [{id:'fixture', efforts:['low'], defaultEffort:'low'}];
  return client;
}

test('proposal progress reports model activity and streamed draft size before review', {timeout:5000}, async t => {
  const project = fixture(t), client = proposalClient(), updates = [];
  const reply = JSON.stringify(data(paint));
  client.call = async method => {
    if (method === 'thread/start') return {thread:{id:'thread'}};
    if (method === 'thread/archive') return new Promise(() => {}); // Review can open during cleanup.
    assert.equal(method, 'turn/start');
    setImmediate(() => {
      const emit = (method, params) => client.job.event({method, params:{threadId:'thread', turnId:'turn', ...params}});
      emit('turn/started', {turn:{id:'turn'}});
      emit('item/started', {item:{type:'reasoning', id:'plan'}});
      emit('item/started', {item:{type:'agentMessage', phase:'commentary', id:'comment'}});
      emit('item/agentMessage/delta', {itemId:'comment', delta:'private commentary'});
      emit('item/started', {item:{type:'agentMessage', id:'answer', phase:'final_answer'}});
      emit('item/agentMessage/delta', {itemId:'answer', delta:reply.slice(0, 12)});
      emit('item/agentMessage/delta', {itemId:'answer', delta:reply.slice(12)});
      emit('item/completed', {item:{type:'agentMessage', id:'answer', text:reply, phase:'final_answer'}});
      emit('turn/completed', {turn:{id:'turn', status:'completed'}});
    });
    return {turn:{id:'turn'}};
  };
  const draft = await generateProposal(project, client, {kind:'room', prompt:'Paint the floor', onProgress:e => updates.push(e)});
  assert.deepEqual(draft.operations, [paint]);
  assert(updates.some(e => e.stage === 'planning'));
  assert(updates.some(e => e.stage === 'receiving' && e.receivedChars === 12));
  assert.equal(updates.find(e => e.stage === 'received').receivedChars, reply.length);
  assert.equal(updates.at(-1).operationCount, 1);
  assert(updates.every(e => e.attempt === 1));
  assert(!JSON.stringify(updates).includes('private commentary'));
});

test('cancellation releases a proposal waiting for either provider acknowledgement', {timeout:5000}, async () => {
  for (const pending of ['thread/start', 'turn/start']) {
    const client = proposalClient(), calls = [];
    let ready, acknowledge;
    const started = new Promise(resolve => { ready = resolve; });
    client.call = async method => {
      calls.push(method);
      if (method === pending) return new Promise(resolve => { acknowledge = resolve; ready(); });
      if (method === 'thread/start') return {thread:{id:'thread'}};
      if (method === 'turn/start') return {turn:{id:'turn'}};
      return {};
    };
    const request = client.propose({prompt:'Room',schema:{}});
    await started;
    client.cancel();
    await assert.rejects(request, /cancelled/);
    assert.equal(client.job, null);
    assert.equal(client.starting, null);
    acknowledge(pending === 'thread/start' ? {thread:{id:'thread'}} : {turn:{id:'turn'}});
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(calls.filter(m => m === 'thread/archive').length, 1);
    assert.equal(calls.includes('turn/interrupt'), pending === 'turn/start');
  }
});

test('cancelling during provider startup rejects immediately and allows another request', async () => {
  const { CodexClient } = require('./desktop/codex.cjs');
  const client = new CodexClient();
  let release;
  client.models = () =>
    new Promise((resolve) => {
      release = resolve;
    });
  const running = client.propose({ prompt: 'Room', schema: {} });
  client.cancel();
  await assert.rejects(running, /cancelled/);
  release([]);
  client.models = async () => [];
  await assert.rejects(client.propose({ prompt: 'Room', schema: {} }), /model or effort is unavailable/);
});

test('rebasing art requests detects changed prompts and preserves unrelated queued work', async (t) => {
  const project = fixture(t);
  const target = 'art/parcel.png';
  const queued = { target, kind: 'sprite', prompt: 'Initial concept' };
  const queueFile = path.join(project.root, '.studio/art-requests.json');
  json(queueFile, [queued]);
  const provider = {
    propose: async () => ({
      data: { ...data(marker), artRequests: [{ ...queued, prompt: 'Lunar canister' }] },
      model: 'fixture',
      effort: 'low',
    }),
  };
  const draft = await generateProposal(project, provider, { kind: 'objects', prompt: 'Add a lunar sample' });
  const unrelated = { target: 'art/door.png', kind: 'sprite', prompt: 'Hatch' };
  json(queueFile, [queued, unrelated]);
  assert.throws(() => assertCurrent(project, draft), /changed/);
  assert.deepEqual(rebaseProposal(project, draft).conflicts, []);
  json(queueFile, [{ ...queued, prompt: 'Manual update' }, unrelated]);
  const refreshed = rebaseProposal(project, draft);
  assert.deepEqual(refreshed.conflicts, ['The queued art request changed since generation: ' + target]);
  commit(project.root, diffProject(project, refreshed.config, refreshed.documents, refreshed.artRequests));
  const queue = JSON.parse(fs.readFileSync(queueFile, 'utf8'));
  assert.deepEqual(queue.find((r) => r.target === unrelated.target), unrelated);
  assert.equal(queue.find((r) => r.target === target).prompt, 'Lunar canister');
});
