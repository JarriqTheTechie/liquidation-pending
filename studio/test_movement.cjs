const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { json, read } = require('./desktop/files.cjs');
const { Project } = require('./desktop/project.cjs');
const { presetDocument } = require('./desktop/movement.cjs');

const template = path.resolve(__dirname, '../engine/example/bellhop');
const builtin = read(path.join(template, 'game.json')).movementPresets.Bellhop;

function oldProject(t) {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-preset-check-'));
  t.after(() => fs.rmSync(directory, {recursive: true, force: true}));
  const root = path.join(directory, 'game');
  fs.cpSync(template, root, {recursive: true});
  const file = path.join(root, 'game.json');
  const { movementPreset, movementPresets, ...old } = read(file);
  old.settings = {...old.settings, speed: 214, jump: 390, gravity: 900, acceleration: 1180, airAcceleration: 740};
  json(file, old);
  return { root, file, open: () => new Project(root, path.join(directory, 'styles'), {}, template) };
}

test('opening legacy data preserves its movement and saving migrates it to a standalone named preset', t => {
  const { file, open } = oldProject(t);
  const project = open();
  const {config} = project.snapshot();
  assert.equal(read(file).movementPreset, undefined);
  assert.deepEqual(config.movementPresets.Bellhop, {...builtin, speed: 214, jump: 390});
  assert.equal(config.settings.speed, undefined);
  assert(config.settings.cameraViewHeight > 0);
  project.save({config});
  assert.deepEqual(read(file), config);
  assert.deepEqual(open().config(), config);
});

test('a customized legacy game keeps its scripts and receives the active preset in its old settings', t => {
  const {root, file, open} = oldProject(t);
  const script = path.join(root, 'game.py');
  const custom = fs.readFileSync(script, 'utf8') + '\n# Project-specific movement extension\n';
  fs.writeFileSync(script, custom);
  const project = open();
  const {config, compatibilityNotice} = project.snapshot();
  assert.match(compatibilityNotice, /custom gameplay scripts/);
  config.movementPresets.Fast = {...builtin, speed: 245};
  config.movementPreset = 'Fast';
  project.save({config});
  assert.equal(read(file).settings.speed, 245);
  assert.equal(fs.readFileSync(script, 'utf8'), custom);
  assert.equal(open().config().movementPreset, 'Fast');
});

test('portable JSON accepts zero jump timing and rejects an incomplete or invalid preset', () => {
  const preset = {name: 'Immediate', values: {...builtin, releaseSpeed: 0, coyoteTime: 0, jumpBuffer: 0}};
  assert.deepEqual(presetDocument(preset), preset);
  for (const bad of [{...builtin, speed: 0}, {...builtin, jumpBuffer: -1}, {speed: 100}])
    assert.throws(() => presetDocument({name: 'Broken', values: bad}));
});
