// Run with Electron: verify_authoring.cjs --real [--art-only | --reuse-art=<verified project>].
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { app, nativeImage } = require('electron');
const { ArtStore } = require('./desktop/art.cjs');
const { CodexClient } = require('./desktop/codex.cjs');

async function verify(directory, client) {
  const root = path.join(directory, 'Moonbase Courier');
  const template = path.join(__dirname, '../engine/example/depot');
  if (process.argv.includes('--art-only')) fs.mkdirSync(root);
  else fs.cpSync(template, root, { recursive: true });
  console.log('Working project:', root);
  const store = new ArtStore(root, path.join(directory, 'library'), (f) => f, client, 'depot');
  const models = await client.models();
  const model = models.find((m) => m.isDefault) || models[0];
  if (!model) throw Error('No signed-in Codex models available.');
  const options = { model: model.id, effort: model.efforts.includes('low') ? 'low' : model.defaultEffort };
  if (!process.argv.includes('--art-only')) {
    const { Project } = require('./desktop/project.cjs');
    const { generateProposal, assertCurrent } = require('./desktop/proposals.cjs');
    const { commit, diffProject } = require('./desktop/edits.cjs');
    const project = new Project(root, path.join(directory, 'library'), client, template);
    const draft = await generateProposal(project, client, {
      ...options,
      kind: 'idea',
      prompt:
        'Create Moonbase Courier, a two-room overhead lunar supply run. A dispatch airlock leads to a sample vault. Include collectible sample packs, a clear walkable route and return doors.',
    });
    assertCurrent(project, draft);
    fs.writeFileSync(path.join(directory, 'idea.json'), JSON.stringify(draft, null, 2));
    commit(root, diffProject(project, draft.config, draft.documents));
    fs.writeFileSync(
      path.join(root, '.studio', 'art-requests.json'),
      JSON.stringify(draft.artRequests, null, 2),
    );
    assert.equal(draft.config.levels.length, 2);
    console.log('Applied proposal:', draft.summary);
    const revision = await generateProposal(project, client, {
      ...options,
      kind: 'objects',
      level: 'dispatch',
      selection: 'The first room, dispatch. Existing pickup objects.',
      prompt:
        'Add a single extra collectible lunar sample pickup with a unique ID in the dispatch airlock. Place it on open floor and preserve the rest of the layout.',
    });
    assertCurrent(project, revision);
    fs.writeFileSync(path.join(directory, 'revision.json'), JSON.stringify(revision, null, 2));
    const changes = diffProject(project, revision.config, revision.documents);
    assert(changes.length > 0);
    const undo = commit(root, changes);
    commit(root, undo);
    assertCurrent(project, revision);
    console.log('Applied and undid proposal:', revision.summary);
  }
  const target = 'art/parcel.png';
  const reuse = process.argv.find((s) => s.startsWith('--reuse-art='));
  if (reuse) {
    const source = reuse.slice('--reuse-art='.length);
    // Preserve the signed-in provider's unmodified provenance, then adopt into this project.
    for (const rel of ['revisions', 'sources', 'art.json'])
      fs.cpSync(path.join(source, '.studio', rel), path.join(root, '.studio', rel), { recursive: true });
    const [version] = store.state().versions;
    store.adopt({ versionId: version.id });
    assert.deepEqual(
      fs.readFileSync(path.join(root, target)),
      fs.readFileSync(path.join(root, version.file)),
    );
    console.log('Adopted verified real PNG', version.id);
    return;
  }
  const size = fs.existsSync(path.join(root, target))
    ? nativeImage.createFromPath(path.join(root, target)).getSize()
    : { width: 16, height: 16 };
  const [revision] = await store.generateBatch(
    [
      {
        ...options,
        ...size,
        target,
        kind: 'sprite',
        transparent: true,
        prompt:
          'One isolated lunar sample canister pickup for Moonbase Courier, a top-down pixel art adventure. Squat sealed graphite capsule seen from above with a bold amber band and one turquoise light. Readable silhouette at tiny size. Single sprite centered on transparent background, no words, no floor, no shadows outside the sprite.',
      },
    ],
    nativeImage,
  );
  assert(revision.transparent);
  assert.deepEqual({ width: revision.width, height: revision.height }, size);
  store.adopt({ versionId: revision.id });
  assert.deepEqual(fs.readFileSync(path.join(root, target)), fs.readFileSync(path.join(root, revision.file)));
  console.log('Adopted real PNG', revision.id, revision.model, revision.width, revision.height, target);
}

if (!app || !process.argv.includes('--real'))
  throw Error('Run verify_authoring.cjs in Electron with --real.');
const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'liquidation-moonbase-'));
app.setPath('userData', path.join(directory, 'profile'));
const client = new CodexClient();
app
  .whenReady()
  .then(() => verify(directory, client))
  .then(
    () => {
      client.close();
      app.exit(0);
    },
    (error) => {
      console.error(error);
      client.close();
      app.exit(1);
    },
  );
