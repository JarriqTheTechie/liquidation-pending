const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFile } = require('node:child_process');
const { promisify } = require('node:util');
const { Project } = require('./desktop/project.cjs');
const { Authoring } = require('./desktop/authoring.cjs');
const { json, read } = require('./desktop/files.cjs');
const { commit, recover } = require('./desktop/edits.cjs');

const repo = path.resolve(__dirname, '..');
const template = path.join(repo, 'engine/example/depot');
const run = promisify(execFile);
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
