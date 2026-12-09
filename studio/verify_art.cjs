// PowerShell in studio: .\node_modules\electron\dist\electron.exe .\verify_art.cjs --real | Out-Host
// This opt-in check sends two image requests to the signed-in account.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { app, nativeImage } = require('electron');
const { create, Project } = require('./desktop/project.cjs');
const { CodexClient } = require('./desktop/codex.cjs');

function inspect(image) {
  assert.ok(!image.isEmpty(), 'Expected a decodable PNG');
  assert.deepEqual(image.getSize(), { width: 32, height: 32 });
  const bytes = image.toBitmap();
  let visible = 0, warm = 0, cool = 0, transparent = 0;
  for (let i = 0; i < bytes.length; i += 4) {
    const [blue, green, red, alpha] = bytes.subarray(i, i + 4);
    if (alpha < 16) transparent++;
    if (alpha < 160) continue;
    visible++;
    if (red > blue * 1.2 && red > 45) warm++;
    if (blue > red * 1.2 && Math.max(blue, green) > 45) cool++;
  }
  assert.ok(visible && transparent, 'Expected a visible sprite with transparent background pixels');
  return { visible, transparent, warm, cool };
}

async function verify(directory, client) {
  const template = path.join(__dirname, '..', 'engine', 'example', 'bellhop');
  const root = create(template, directory, 'Harbor Chime');
  const library = path.join(directory, 'library');
  let art = new Project(root, library, client).art;
  const resolve = file => path.join(root, file);
  const bytes = file => fs.readFileSync(resolve(file));
  console.log('Editable project:', root);

  const { models, issue } = await art.describe();
  assert.ifError(issue ? new Error(issue) : null);
  const model = process.env.STUDIO_VERIFY_ART_MODEL
    ? models.find(entry => entry.id === process.env.STUDIO_VERIFY_ART_MODEL)
    : models.find(entry => entry.isDefault) || models[0];
  assert.ok(model, 'Requested Codex model is unavailable');
  const effort = process.env.STUDIO_VERIFY_ART_EFFORT || model.defaultEffort;
  assert.ok(model.efforts.includes(effort), 'Requested reasoning effort is unavailable');

  const target = 'art/harbor_chime.png';
  const ref = 'art/chime.png';
  const styleRef = 'art/courier.png';
  const style = art.saveStyle({
    id: 'harbor-pixel', name: 'Harbor pixel', direction: 'A single readable collectible for a rooftop courier.',
    palette: 'Deep ink outlines with brass, rust and ivory highlights.', scale: '32 by 32 pixel icon.',
    outline: 'One dark pixel around the silhouette.', shading: 'Light from the upper left.',
    references: [styleRef]
  });
  const pinnedStyle = style.references[0];
  assert.ok(pinnedStyle.startsWith('.studio/style-refs/'));
  assert.deepEqual(bytes(pinnedStyle), bytes(styleRef));
  const defaults = art.defaults({ model: model.id, effort, styleId: style.id });
  art = new Project(root, library, client).art;
  assert.deepEqual(art.state().defaults, defaults);
  assert.deepEqual(art.state().styles.find(entry => entry.id === style.id), style);
  const original = nativeImage.createFromPath(resolve(ref)).crop({ x: 0, y: 0, width: 16, height: 24 })
    .resize({ width: 32, height: 32, quality: 'best' }).toPNG();
  fs.writeFileSync(resolve(target), original);

  console.log('Generating original with', model.id, effort);
  const request = { target, kind: 'sprite', width: 32, height: 32, transparent: true };
  const first = await art.generate({
    ...request, references: [ref],
    prompt: 'Draw a single ORIGINAL amber brass harbor wind chime collectible, shaped like a tiny hanging lighthouse bell. Front view, complete centered silhouette with margin, bright amber body and a little ivory glint. Use real transparency around it. One bell only, no labels, no text, no atlas. The references suggest the game palette and pixel style.'
  }, nativeImage);
  const warm = inspect(nativeImage.createFromPath(resolve(first.file)));
  assert.deepEqual(bytes(target), original, 'Generation must leave the project artwork intact');
  const pinnedRef = art.pinReference(ref);
  assert.deepEqual(bytes(pinnedRef), bytes(ref));
  assert.ok(first.references.includes(pinnedRef) && first.references.includes(pinnedStyle));
  assert.deepEqual(first.styleSnapshot, style);
  assert.equal(first.model, model.id);
  assert.equal(first.effort, effort);
  assert.equal(first.parentId, null);
  assert.ok(fs.existsSync(resolve(first.sourceFile)));

  console.log('Revising', first.id);
  const next = await art.generate({
    ...request, versionId: first.id,
    prompt: 'Recolor the SAME bell in the first image. Keep its hanging loop, lighthouse bell silhouette, composition and transparent background. Change the dominant amber brass body to vivid sapphire blue with bright cyan highlights. One isolated blue game sprite only, no text, no atlas.'
  }, nativeImage);
  const blue = inspect(nativeImage.createFromPath(resolve(next.file)));
  assert.equal(next.parentId, first.id);
  assert.equal(next.references[0], first.file);
  assert.deepEqual(next.styleSnapshot, first.styleSnapshot);
  assert.notDeepEqual(bytes(first.sourceFile), bytes(next.sourceFile));
  assert.ok(blue.cool > warm.cool, 'The edited icon should contain more blue pixels than the original');
  assert.deepEqual(bytes(target), original);

  art.adopt({ versionId: next.id });
  art = new Project(root, library, client).art;
  const history = art.state();
  const preserved = history.versions.find(entry => entry.prompt === 'Original project artwork');
  assert.ok(preserved);
  assert.equal(history.versions.length, 3);
  assert.equal(history.active[target], next.id);
  assert.deepEqual(bytes(target), bytes(next.file));
  art.adopt({ versionId: preserved.id });
  assert.deepEqual(bytes(target), original);
  art.adopt({ versionId: first.id });
  assert.deepEqual(bytes(target), bytes(first.file));
  art.adopt({ versionId: next.id });
  assert.deepEqual(bytes(target), bytes(next.file));
  assert.deepEqual(art.state().defaults, defaults);
  assert.equal(art.state().versions.length, 3);
  const sourceSizes = [first, next].map(v => nativeImage.createFromPath(resolve(v.sourceFile)).getSize());
  const report = { project: root, model: model.id, effort, original: first.id,
    revision: next.id, sourceSizes, normalizedSize: [32, 32], warm, blue, promoted: target };
  fs.writeFileSync(path.join(directory, 'verification.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify(report, null, 2));
}

async function verifyVector(directory,client) {
  const template=path.resolve(__dirname,'../engine/example/bellhop');
  const root=create(template,directory,'Vector workroom','vector');
  const art=new Project(root,path.join(directory,'library'),client).art;
  const ref=path.join(root,'art/chime.png');
  const [reference]=await art.importReferences([ref],nativeImage);
  const target='art/vector-seed.svg';
  const request={target,width:96,height:96,requestReferenceIds:[reference.id],
    prompt:'Draw a small Art Deco seed token for an orbital station. Brass and jade. Use three named layers, a strong silhouette, and simple paths.'};
  const first=await art.generate(request,nativeImage,p=>console.log(p.stage,p.label));
  assert(!fs.existsSync(path.join(root,target)));
  assert(fs.readFileSync(path.join(root,first.file),'utf8').includes('<path id='));
  art.adopt({versionId:first.id});
  const next=await art.generate({...request,versionId:first.id,prompt:'Revise this same token with a scarlet inset. Keep its distinctive silhouette and named layers.'},nativeImage);
  assert.equal(next.parentId,first.id);
  assert.equal(next.requestReferences[0].id,reference.id);
  assert.notEqual(fs.readFileSync(path.join(root,next.file),'utf8'),art.readVector(target).source);
  art.adopt({versionId:next.id});
  assert.equal(art.state().active[target],next.id);
  console.log('Reference-based SVG generation, revision and adoption passed for',root);
}
// --reuse-art=<Moonbase project> verifies adoption of archived artwork offline.
function verifyReusedArt(directory, source) {
  const template = path.resolve(__dirname, '../engine/example/depot');
  const root = create(template, directory, 'Moonbase Courier');
  for (const entry of ['revisions', 'sources', 'art.json']) {
    fs.cpSync(path.join(source, '.studio', entry), path.join(root, '.studio', entry), {recursive:true});
  }
  const art = new Project(root, path.join(directory, 'library'), null, template).art;
  const target = 'art/parcel.png';
  const revision = art.state().versions.find(row => row.target === target && row.sourceFile);
  assert.ok(revision, 'Expected a generated Moonbase parcel revision');
  art.adopt({versionId:revision.id});
  assert.deepEqual(fs.readFileSync(path.join(root, target)), fs.readFileSync(path.join(source, revision.file)));
  assert.equal(art.state().active[target], revision.id);
  console.log('Adopted archived Moonbase parcel artwork in', root);
}

const reuse = process.argv.find(arg => arg.startsWith('--reuse-art='));
if (reuse && app) {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'moonbase-art-'));
  app.setPath('userData', path.join(directory, 'electron'));
  app.whenReady().then(() => verifyReusedArt(directory, reuse.slice('--reuse-art='.length))).then(
    () => app.exit(0),
    error => { console.error(error); app.exit(1); }
  );
} else if (!process.argv.includes('--real') || !app) {
  console.error('Run in Electron with --real to use the signed-in account for two artwork requests.');
  if (app) app.exit(2);
  else process.exitCode = 2;
} else {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'bellhop-art-'));
  app.setPath('userData', path.join(directory, 'electron'));
  const client = new CodexClient();
  app.on('window-all-closed',()=>{});
  app.whenReady().then(() => process.argv.includes('--vector') ? verifyVector(directory,client) : verify(directory, client)).then(
    () => { client.close(); app.exit(0); },
    error => { console.error(error); client.close(); app.exit(1); }
  );
}
