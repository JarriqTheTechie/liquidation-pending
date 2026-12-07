const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { readArtQueue, saveArtQueue } = require('./desktop/art-queue.cjs');
const { artRequestsFile, commit, diffProject } = require('./desktop/edits.cjs');
const { Project } = require('./desktop/project.cjs');
const { AdventureProject } = require('./desktop/adventure.cjs');
const { readBase, rebaseProposal } = require('./desktop/proposals.cjs');

function fixture(t, starter) {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-art-queue-'));
  t.after(() => fs.rmSync(directory, { recursive: true, force: true }));
  const root = path.join(directory, 'game');
  const library = path.join(directory, 'library');
  const template = path.resolve(__dirname, '../engine/example', starter);
  fs.cpSync(template, root, { recursive: true });
  return starter === 'adventure' ? new AdventureProject(root, library, null)
    : new Project(root, library, null, template);
}

const request = {
  target: 'art/backgrounds/river.png',
  prompt: 'A river under low clouds',
  kind: 'background',
  width: 1920,
  height: 1080,
  transparent: false,
};

for (const starter of ['depot', 'adventure']) {
  test('discovers on-disk artwork and refreshes individual file URLs in ' + starter, t => {
    const project = fixture(t, starter);
    const initial = project.snapshot();
    const name = 'art/Market/灯 #1.SvG';
    const file = path.join(project.root, name);
    fs.mkdirSync(path.dirname(file), {recursive:true});
    fs.writeFileSync(file, '<svg');
    const external = 'Title Card.PNG';
    fs.copyFileSync(path.resolve(__dirname, '../engine/example/depot/art/parcel.png'), path.join(project.root, external));
    fs.writeFileSync(path.join(project.root, '.studio/hidden.png'), 'private');

    // A file still being written must not prevent the remaining library from opening.
    const opened = project.snapshot();
    assert.deepEqual(opened.assets, [...initial.assets, name, external].sort());
    const discovered = project.artworkSnapshot();
    assert.deepEqual(opened.assetURLs, discovered.assetURLs);
    assert.equal(decodeURIComponent(new URL(discovered.assetURLs[name]).pathname), '/' + name);
    for (const [known, url] of Object.entries(initial.assetURLs)) assert.equal(opened.assetURLs[known], url);

    const source = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>';
    fs.writeFileSync(file, source);
    const written = project.artworkSnapshot();
    assert.notEqual(written.assetURLs[name], discovered.assetURLs[name]);
    fs.writeFileSync(file + '.tmp', source.replaceAll('10', '11'));
    fs.renameSync(file + '.tmp', file);
    const replaced = project.artworkSnapshot();
    assert.notEqual(replaced.assetURLs[name], written.assetURLs[name]);
    assert.equal(replaced.assetURLs[external], discovered.assetURLs[external]);
    assert.deepEqual(project.artworkSnapshot(), replaced);
    fs.unlinkSync(file);
    assert(!project.artworkSnapshot().assets.includes(name));
  });

  test('artwork queue survives opening, editing and deleting requests in ' + starter, t => {
    const project = fixture(t, starter);
    const original = readArtQueue(project.root);
    assert.deepEqual(original.requests, []);
    const added = saveArtQueue(project.root, {
      requests: [{ ...request, target: '  art\\backgrounds//river.png  ' }],
      revision: original.revision,
    });
    assert.notEqual(added.revision, original.revision);
    assert.deepEqual(added.requests, [request]);
    assert.deepEqual(readArtQueue(project.root), added);
    assert.deepEqual(project.snapshot().artRequests, [request]);
    assert.equal(saveArtQueue(project.root, added).revision, added.revision);

    const updated = { ...request, prompt: 'A river at twilight', grid: 'Keep the 2x2 layout', transparent: true };
    const edited = saveArtQueue(project.root, { requests: [updated], revision: added.revision });
    assert.deepEqual(project.snapshot().artRequests, [updated]);
    assert.throws(() => saveArtQueue(project.root, { requests: [], revision: added.revision }), /changed on disk/);
    assert.deepEqual(readArtQueue(project.root), edited);

    const cleared = saveArtQueue(project.root, { requests: [], revision: edited.revision });
    assert.deepEqual(cleared.requests, []);
    assert.deepEqual(project.snapshot().artRequests, []);
  });
}

test('proposal and queue changes share a revision and cannot overwrite an intervening save', t => {
  const project = fixture(t, 'depot');
  const original = readArtQueue(project.root);
  const snapshot = project.snapshot();
  const proposal = { ...request, target: 'art/parcel.png', prompt: 'A battered satchel' };
  const staleChanges = diffProject(project, snapshot.config, snapshot.documents, [proposal]);
  const draft = { base: readBase(project), kind: 'idea', summary: 'Update the parcel',
    operations: [{ type: 'title', name: 'Parcel depot' }], artRequests: [proposal] };
  assert.deepEqual(rebaseProposal(project, draft).conflicts, []);
  const saved = saveArtQueue(project.root, { requests: [
    request, { ...proposal, target: 'ART/PARCEL.PNG', prompt: 'A plain parcel' },
  ], revision: original.revision });
  assert.match(rebaseProposal(project, draft).conflicts.join('\n'), /queued art request changed/);
  assert.throws(() => commit(project.root, staleChanges), /has changed/);
  assert.deepEqual(readArtQueue(project.root), saved);
  commit(project.root, diffProject(project, snapshot.config, snapshot.documents, [proposal]));
  assert.throws(() => saveArtQueue(project.root, saved), /changed on disk/);
  assert.deepEqual(readArtQueue(project.root).requests, [request, proposal]);
});

test('invalid artwork requests leave the existing queue untouched', t => {
  const { root } = fixture(t, 'adventure');
  const original = readArtQueue(root);
  const save = requests => saveArtQueue(root, { requests, revision: original.revision });
  for (const target of ['../escape.png', '/outside.png', 'C:\\outside.png', 'art/.hidden/tree.svg',
    'art/CON.png', 'art/some?.svg', 'art/tree.jpg'])
    assert.throws(() => save([{ ...request, target }]), /project artwork destination/);
  assert.throws(() => save([request, { ...request, target: 'ART\\BACKGROUNDS\\RIVER.PNG' }]), /already queued/);
  assert.throws(() => save([{ ...request, height: 8193 }]), /8192 pixels/);
  assert.throws(() => save([{ ...request, width: 1.5 }]), /whole-number/);
  assert.throws(() => save([{ ...request, prompt: '' }]), /prompt/);
  assert.throws(() => save([{ ...request, prompt: 'x'.repeat(4097) }]), /4096 characters/);
  assert.throws(() => save([{ ...request, transparent: 'false' }]), /transparent/);
  assert.throws(() => save(Array(1025).fill(request)), /1024 requests/);
  assert.equal(fs.existsSync(path.join(root, artRequestsFile)), false);
  assert.deepEqual(readArtQueue(root), original);
});
