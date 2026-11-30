const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { execFile } = require('node:child_process');
const { EventEmitter } = require('node:events');
const { PassThrough } = require('node:stream');
const { Authoring } = require('./desktop/authoring.cjs');
const { Project } = require('./desktop/project.cjs');
const { refactorObject } = require('./desktop/rule-objects.cjs');
const { RuleDebugger } = require('./desktop/rule-debug.cjs');
const { read, json } = require('./desktop/files.cjs');

const repo = path.resolve(__dirname, '..'),
  template = path.join(repo, 'engine/example/depot');
function service(command, root, input) {
  return new Promise((resolve, reject) => {
    const proc = execFile(
      path.join(repo, '.venv/Scripts/python.exe'),
      ['-B', '-m', 'studio.service', command, root],
      {
        cwd: repo,
        encoding: 'utf8',
        windowsHide: true,
        maxBuffer: 16 * 1024 * 1024,
      },
      (err, out, stderr) => (err ? reject(Error(stderr || err.message)) : resolve(JSON.parse(out))),
    );
    proc.stdin.end(input ? JSON.stringify(input) : '');
  });
}
function fixture(t, provider) {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-rule-proof-'));
  t.after(() => fs.rmSync(work, { recursive: true, force: true, maxRetries: 3 }));
  const root = path.join(work, 'game');
  fs.cpSync(template, root, { recursive: true });
  const projectAt = (dir) => new Project(dir, path.join(work, 'styles'), {}, template);
  const author = new Authoring({
    client: { propose: provider },
    projectAt,
    template: () => template,
    validate: (dir) => service('validate', dir),
    ruleService: service,
  });
  return { root, author, p: projectAt(root) };
}
const pickups = ['dispatch/parcel-1', 'dispatch/parcel-2', 'dispatch/parcel-3'],
  door = 'dispatch/to-sorting';
const allCollected = {
  op: 'eq',
  left: { kind: 'collected', sources: pickups },
  right: { kind: 'literal', value: 3 },
};
const gate = {
  id: 'gate',
  name: 'Open the vault',
  enabled: true,
  policy: 'run',
  when: { event: 'pickup.collected', sources: pickups },
  if: allCollected,
  then: [{ type: 'door.unlock', target: door }],
  else: [],
};
function scenario(id, sources, open) {
  return {
    id,
    name: id,
    room: 'dispatch',
    given: {},
    when: sources.map((source) => ({ event: 'pickup.collected', room: source.split('/')[0], source })),
    then: [{ op: 'eq', left: { kind: 'door', key: door }, right: { kind: 'literal', value: open } }],
  };
}
const examples = [scenario('at-two', pickups.slice(0, 2), false), scenario('at-three', pickups, true)];
const entry = (section, value) => ({ type: 'ruleEntry', section, id: value.id, json: JSON.stringify(value) });
const grant = {
  summary: 'Unlock after three distinct samples.',
  operations: [
    { type: 'doorInitial', room: 'dispatch', id: 'to-sorting', unlocked: false },
    entry('rules', gate),
    ...examples.map((s) => entry('scenarios', s)),
  ],
  artRequests: [],
};

test('AI gate goes through native validation, scenarios, staleness, apply, undo and redo', async (t) => {
  const { p, root, author } = fixture(t, async ({ prompt }) => {
    assert(prompt.includes('pickup.collected') && prompt.includes('door.unlock'));
    return { data: grant, model: 'recording', effort: 'low' };
  });
  const draft = await author.generate(p, {
    kind: 'rules',
    prompt: 'Lock the vault until three samples are collected.',
  });
  assert.deepEqual(
    draft.ruleResults.map((r) => r.passed),
    [true, true],
  );
  assert(!fs.existsSync(path.join(root, 'rules.json')));
  const room = read(p.level('dispatch'));
  room.name = 'Edited hall';
  json(p.level('dispatch'), room);
  const review = await author.apply(p, { id: draft.id });
  assert(review.stale);
  const applied = await author.apply(p, { id: review.proposal.id, reviewHash: review.proposal.baseHash });
  assert.equal(applied.project.config.rules, 'rules.json');
  assert.equal(applied.project.documents.dispatch.name, 'Edited hall');
  assert((await service('validate', root)).valid);
  const undone = await author.undo(p, { id: applied.undoId });
  assert(!fs.existsSync(path.join(root, 'rules.json')));
  const redone = await author.undo(p, { id: undone.undoId });
  assert.equal(redone.project.rules.rules[0].id, 'gate');
});

test('an unfinished rule saves with diagnostics, blocks validation and remains undoable', async (t) => {
  const { p, root, author } = fixture(t);
  const snap = p.snapshot(),
    rules = snap.rules;
  rules.rules = [{ ...gate, when: { event: 'combat.unregistered' } }];
  const result = await author.saveRules(p, { rules, scenarios: [], revision: snap.ruleRevision });
  assert(result.problems.some((problem) => problem.severity === 'error'));
  await assert.rejects(service('validate', root), /event|producer/i);
  await assert.rejects(author.saveRules(p, { rules, scenarios: [], revision: snap.ruleRevision }), /changed/);
  await author.undo(p, { id: result.undoId });
  assert((await service('validate', root)).valid);
});

test('object refactoring preserves literal text and rewrites references across rooms, scenarios and doors', async (t) => {
  const { p, author } = fixture(t);
  const snap = p.snapshot();
  snap.rules.rules = [
    { ...gate, comment: pickups[0], then: [...gate.then, { type: 'message.show', value: pickups[0] }] },
  ];
  snap.rules.initial.doors = { [door]: false };
  snap.scenarios = structuredClone(examples);
  const a = await author.saveRules(p, {
    rules: snap.rules,
    scenarios: snap.scenarios,
    revision: snap.ruleRevision,
  });
  const renamed = refactorObject(a.project, { room: 'dispatch', id: 'parcel-1', newId: 'moon-rock' });
  assert.equal(renamed.rules.rules[0].when.sources[0], 'dispatch/moon-rock');
  assert.equal(renamed.rules.rules[0].then[1].value, pickups[0]);
  assert.equal(renamed.scenarios[1].when[0].source, 'dispatch/moon-rock');
  assert.throws(
    () => refactorObject(a.project, { room: 'dispatch', id: 'parcel-1', remove: true }),
    /replacement/,
  );
  const r = await author.saveRules(p, { ...renamed, revision: a.revision });
  assert(!r.problems.some((d) => d.severity === 'error'), JSON.stringify(r.problems));
  const arrival = refactorObject(r.project, { room: 'sorting', id: 'from-dispatch', newId: 'new-arrival' });
  assert.equal(
    arrival.documents.dispatch.objects.find((o) => o.id === 'to-sorting').targetArrival,
    'new-arrival',
  );
  assert.equal(r.project.rules.aliases[pickups[0]], 'dispatch/moon-rock');
});

test('changes to an existing assertion need separate review', async (t) => {
  const changed = { ...examples[0], then: examples[1].then };
  const { p, author } = fixture(t, async () => ({
    data: { summary: 'Change the assertion', artRequests: [], operations: [entry('scenarios', changed)] },
  }));
  const snap = p.snapshot();
  await author.saveRules(p, {
    revision: snap.ruleRevision,
    rules: { ...snap.rules, rules: [gate], initial: { doors: { [door]: false } } },
    scenarios: examples,
  });
  const draft = await author.generate(p, { kind: 'rules', prompt: 'Change the expected outcome.' });
  assert.equal(draft.expectationChanges.length, 1);
  assert.equal(draft.ruleResults[0].passed, false);
  await assert.rejects(author.apply(p, { id: draft.id }), /expected outcomes/);
  const result = await author.apply(p, { id: draft.id, acknowledgeExpectations: true });
  assert.deepEqual(result.project.scenarios[0].then, changed.then);
});

test('shared controller edits validate every actor and detect external changes before writing', async t => {
  const {p,root} = fixture(t);
  const {validateEdits} = require('./desktop/controllers.cjs');
  const graph = {version:1,initial:'rest',states:{rest:'idle'},transitions:[]};
  const name = 'controllers/heroes.json';
  json(path.join(root,name),graph);
  const snapshot = p.snapshot();
  const actors = Object.values(snapshot.documents).map(doc=>doc.world2d.entities.find(e=>e.name==='player'));
  for (const actor of actors) actor.animation_controller = name;
  const edited = {...graph,states:{...graph.states,run:'dash'}};
  actors[0].clips.dash = actors[0].clips.idle;
  const request = {documents:snapshot.documents,controllerChanges:[{name,before:graph,after:edited}]};
  await assert.rejects(validateEdits(p,request,service),/missing clip 'dash'/);
  assert.deepEqual(read(path.join(root,name)),graph);
  actors[1].clips.dash = actors[1].clips.idle;
  await validateEdits(p,request,service);
  json(path.join(root,name),{...graph,events:['external']});
  assert.throws(()=>p.save(request),/changed on disk/);
  assert.deepEqual(read(path.join(root,name)).events,['external']);
});

test('native debug stream is bounded and stale sessions cannot control the next playtest', () => {
  const createChild = () =>
    Object.assign(new EventEmitter(), { stdin: new PassThrough(), stdout: new PassThrough() });
  const debug = new RuleDebugger(),
    first = createChild();
  debug.attach(first);
  const original = debug.snapshot({}).session;
  first.stdout.write('SDL GPU driver: test\nSTUDIO_RULE {"type":"debug","paused":true,"state":{"tick":4}}\n');
  assert(debug.snapshot({}).paused);
  const second = createChild();
  debug.attach(second);
  first.emit('close');
  first.stdout.write('STUDIO_RULE {"type":"debug","paused":true}\n');
  assert(debug.snapshot({}).live && !debug.snapshot({}).paused);
  assert.throws(() => debug.command({ session: original, command: 'resume' }), /ended/);
  second.stdout.write('STUDIO_RULE {"type":"animation","room":"intake","actor":"courier","id":"touchdown","to":"land"}\n');
  for (let i = 0; i < 800; i++)
    second.stdout.write('STUDIO_RULE {"type":"trace","record":{"tick":' + i + '}}\n');
  assert.equal(debug.snapshot({}).entries.length, 768);
  assert.deepEqual(debug.animationSnapshot().entries.map(row=>row.transition),['touchdown']);
  debug.command({ command: 'stepTick' });
  assert.match(second.stdin.read().toString(), /stepTick/);
  [first, second].forEach((p) => {
    p.stdin.end();
    p.stdout.end();
  });
});
