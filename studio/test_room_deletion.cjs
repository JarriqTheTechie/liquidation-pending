const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { Authoring } = require('./desktop/authoring.cjs');
const { contents, recover } = require('./desktop/edits.cjs');
const { inspectRoomDeletion, deleteRoom } = require('./desktop/room-deletion.cjs');

const template = path.resolve(__dirname, '../engine/example/sideview_action');
const python = path.resolve(__dirname, '../.venv/Scripts/python.exe');
const service = path.resolve(__dirname, 'service.py');

function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'liquidation-room-delete-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true, maxRetries: 3 }));
  const read = name => JSON.parse(fs.readFileSync(path.join(root, name), 'utf8'));
  const put = (name, value) => {
    const file = path.join(root, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, JSON.stringify(value, null, 2) + '\n');
  };
  fs.cpSync(template, root, { recursive: true });
  const project = { root, token: root, config: () => read('game.json'),
    snapshot: level => ({ level, config: read('game.json') }) };
  const authoring = new Authoring({
    validate: folder => execFileSync(python, [service, 'validate', folder], {
      cwd: folder, windowsHide: true, env: { ...process.env, PYTHONPATH: path.resolve(__dirname, '..') },
    }),
  });
  const loose = 'disused-store';
  const file = 'levels/' + loose + '.json';
  const room = { ...read('levels/signal-workshop.json'), name: 'Disused store', id: loose };
  const game = read('game.json');
  game.levels.splice(2, 0, { id: loose, path: file });
  put('game.json', game);
  put(file, room);
  const story = read('story.json');
  story.rooms[loose] = { jump: true };
  put('story.json', story);
  const review = () => inspectRoomDeletion(project, loose).review;
  const apply = fingerprint => deleteRoom(project, authoring, { room: loose, fingerprint }, () => true);
  return { root, read, put, project, authoring, loose, file, review, apply };
}

test('detects incoming references and a stale confirmation', async t => {
  const f = fixture(t);
  const fresh = f.review();
  assert.deepEqual(fresh.blockers, []);
  const waiting = f.read('levels/waiting.json');
  waiting.objects.push({ kind: 'door', id: 'incoming', targetLevel: f.loose });
  f.put('levels/waiting.json', waiting);
  const rules = f.read('rules.json');
  rules.rules.push({ id: 'disused', name: 'Unused rule', room: f.loose });
  f.put('rules.json', rules);
  f.put('.studio/rule-tests.json', [{ id: 'visit', name: 'Visit store', when: [{ enterRoom: f.loose }] }]);
  f.put('.studio/story-presets.json', [{ id: 'start', name: 'Store preset', room: f.loose }]);
  assert.deepEqual(f.review().blockers.map(value => value.kind), ['door', 'rule', 'scenario', 'preset']);
  const stale = await f.apply(fresh.fingerprint);
  assert.equal(stale.review.blockers[0].id, 'incoming');
  assert.equal(f.read(f.file).id, f.loose);
});

test('blocks starting and only rooms', t => {
  const f = fixture(t);
  const game = f.project.config();
  game.startLevel = f.loose;
  f.put('game.json', game);
  assert.deepEqual(f.review().blockers.map(value => value.kind), ['start']);
  game.levels = game.levels.filter(row => row.id === f.loose);
  f.put('game.json', game);
  assert.deepEqual(f.review().blockers.map(value => value.kind), ['only']);
});

test('deletes, undoes, and redoes room data and manifest in one validated edit', async t => {
  const f = fixture(t);
  const savedRoom = contents(path.join(f.root, f.file));
  const savedStory = contents(path.join(f.root, 'story.json'));
  const result = await f.apply(f.review().fingerprint);
  assert.equal(result.project.level, 'service-yard');
  assert.equal(contents(path.join(f.root, f.file)), null);
  assert.equal(f.read('story.json').rooms[f.loose], undefined);
  assert(!f.project.config().levels.some(row => row.id === f.loose));
  assert(!contents(path.join(f.root, 'project.toml')).includes(f.file));
  recover(f.root);
  const restored = await f.authoring.undo(f.project, { id: result.undoId, level: 'service-yard' });
  assert.equal(restored.project.level, f.loose);
  assert.equal(contents(path.join(f.root, f.file)), savedRoom);
  assert.equal(contents(path.join(f.root, 'story.json')), savedStory);
  assert(contents(path.join(f.root, 'project.toml')).includes(f.file));
  const redone = await f.authoring.undo(f.project, { id: restored.undoId, level: f.loose });
  assert.equal(redone.project.level, 'service-yard');
  assert.equal(contents(path.join(f.root, f.file)), null);
});

test('redo protects references introduced after undo', async t => {
  const f = fixture(t);
  const result = await f.apply(f.review().fingerprint);
  const restored = await f.authoring.undo(f.project, { id: result.undoId, level: 'service-yard' });
  f.put('.studio/rule-tests.json', [{ id: 'visit', name: 'Visit store', room: f.loose }]);
  await assert.rejects(f.authoring.undo(f.project, { id: restored.undoId, level: f.loose }), /Visit store/);
  assert.equal(f.read(f.file).id, f.loose);
});

test('opening after an interrupted room deletion restores the original data', t => {
  const f = fixture(t);
  const { changes } = inspectRoomDeletion(f.project, f.loose);
  f.put('.studio/content-transaction.json', { changes });
  fs.writeFileSync(path.join(f.root, 'game.json'), changes.find(row => row.name === 'game.json').after);
  fs.unlinkSync(path.join(f.root, f.file));
  recover(f.root);
  assert.equal(f.read(f.file).id, f.loose);
  assert.equal(f.read('story.json').rooms[f.loose].jump, true);
  assert(f.project.config().levels.some(row => row.id === f.loose));
});
