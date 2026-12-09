const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { inside, read, write } = require('./files.cjs');

const fields = ['speed', 'jump', 'gravity', 'acceleration', 'airAcceleration', 'braking',
  'releaseSpeed', 'maxFallSpeed', 'jumpBuffer', 'coyoteTime'];
const optionalMotion = new Set(['releaseSpeed', 'jumpBuffer', 'coyoteTime']);
const legacyFields = fields.slice(0, 5);

const topDown = ['speed', 'acceleration', 'braking'];

function presetDocument(input, config = {}) {
  if (!input || typeof input.name !== 'string' || !input.name.trim() ||
      typeof input.values !== 'object' || !input.values || Array.isArray(input.values)) {
    throw new Error('Expected a movement preset with a name and numeric values.');
  }
  const values = {};
  const starter = typeof config === 'string' ? config : config.starter;
  const family = starter === 'empty-2d' ? config.movementFamily ?? 'topdown' : starter === 'depot' ? 'topdown' : 'platformer';
  const sourceFamily = input.family ?? (Object.hasOwn(input.values, 'jump') ? 'platformer' : 'topdown');
  if (sourceFamily !== family) throw new Error('Choose a ' + family + ' movement preset for this starter.');
  for (const key of family === 'topdown' ? topDown : fields) {
    const value = input.values[key];
    if (!Number.isFinite(value) || (optionalMotion.has(key) ? value < 0 : value <= 0))
      throw new Error('Invalid movement preset value for ' + key + '.');
    values[key] = value;
  }
  return family === 'topdown' ? { name: input.name, family, values } : { name: input.name, values };
}

function normalizeMovement(config, template) {
  let { movementPresets, movementPreset } = config;
  const settings = { ...config.settings };
  if ((config.starter ?? 'bellhop') === 'bellhop' && movementPresets === undefined && movementPreset === undefined) {
    const defaults = read(path.join(template, 'game.json')).movementPresets.Bellhop;
    movementPreset = 'Bellhop';
    const values = { ...defaults };
    for (const key of legacyFields) values[key] = settings[key];
    movementPresets = { Bellhop: values };
  }
  if (!movementPresets || typeof movementPresets !== 'object' || Array.isArray(movementPresets) ||
      typeof movementPreset !== 'string' || !Object.hasOwn(movementPresets, movementPreset))
    throw new Error('Choose an active movement preset from the project.');
  for (const [name, values] of Object.entries(movementPresets)) presetDocument({ name, values }, config);
  for (const key of legacyFields) delete settings[key];
  return { ...config, starter: config.starter ?? 'bellhop', settings, movementPresets, movementPreset };
}

// Fingerprints of the scripts shipped in the first portable Studio release.
// Only these exact scripts can be replaced automatically. A partially applied
// upgrade accepts the current template bytes, so a failed save can be retried.
const starter01 = {
  'campaign.py': '5a5afbf6d3a5ffbbdd224a7f8ae9d9ff1f0cfd488151c5fcd8cbf01acecd6ea4',
  'game.py': 'e3d28ab2db23fe4db4297a1370483bb0603060800567b82986bde9fb95219754',
  'main.py': '68f656126f790169ba79fec568aec30618e53dae940aa70da20a015bc175d3a2',
  'presentation.py': 'c6fc685ba82c3f213456524e4afef33d468bc13308b3d748738cd6a049af0f6f',
};
const starter02 = {
  'campaign.py': '494c4a341fdf2daca12862fcc1635546a3cf6791023699c17029500738b611c3',
  'game.py': '7f5f55460a4d75d76960e4e65f8053aad876d941d934f1e52ad8a255b5caca41',
  'main.py': starter01['main.py'],
  'presentation.py': '58c688946291c319562f1d804f63939352a9899aac6fa70245cde69f3b1f67c2',
};

const starter03 = {
  'campaign.py': '9617e32c52e083e60ec73b3d16e17bfb4af38d1d3225a7da9b76404c6dd42d31',
  'game.py': starter02['game.py'],
  'main.py': '0327b1dab7312ce9d5b0e390ecf216ebbc93aeb65a4b78348df599fae428852d',
  'presentation.py': '2e2b4f266bf3d54175d70893b33f1e157d9742ce019c396d119bc5a037c338eb',
};
const depot03 = { 'main.py': '09942e37b38afdc0bf649d73a25cb890a0214db28668e5d452fb0e0d6fac6727' };

function legacyScripts(root, template, stored, { rules = false } = {}) {
  if (stored.starter === 'empty-2d') return {updates: []};
  if (require('./story.cjs').hasStory(stored.starter)) {
    const script = 'main.py';
    const target = inside(root, script);
    const source = path.join(template, script);
    if (!fs.existsSync(target) || !fs.existsSync(source)) return { custom: true };
    return fs.readFileSync(source, 'utf8').replaceAll('\r\n', '\n') ===
      fs.readFileSync(target, 'utf8').replaceAll('\r\n', '\n') ? { updates: [] } : { custom: true };
  }
  if (!rules && stored.starter && stored.movementPresets && !Object.hasOwn(stored.settings ?? {}, 'speed')) return { updates: [] };
  const updates = [];
  const releases = stored.starter === 'depot' ? [depot03] : [starter01, starter02, starter03];
  for (const file of Object.keys(releases[0])) {
    const target = inside(root, file);
    const replacement = fs.readFileSync(path.join(template, file));
    if (!fs.existsSync(target)) return { custom: true };
    const current = fs.readFileSync(target, 'utf8').replaceAll('\r\n', '\n');
    if (current === replacement.toString('utf8').replaceAll('\r\n', '\n')) continue;
    if (!releases.some(release => release[file] === createHash('sha256').update(current).digest('hex'))) return { custom: true };
    updates.push({target, replacement});
  }
  return { updates };
}

function saveMovement(config, migration) {
  if (migration.custom) {
    const active = config.movementPresets[config.movementPreset];
    for (const key of legacyFields) config.settings[key] = active[key];
  } else {
    for (const {target, replacement} of migration.updates) write(target, replacement);
  }
  return config;
}
module.exports = { presetDocument, normalizeMovement, legacyScripts, saveMovement };
