const fs = require('node:fs');
const path = require('node:path');
const { commit, contents, recover } = require('./edits.cjs');
const { createHash, randomUUID } = require('node:crypto');
const { inside, write, read, json, artwork, artworkInfo } = require('./files.cjs');
const {isVector, inspectVectors} = require('./vector.cjs');
const {controllerFiles,controllerEdits,adapterEdits} = require('./controllers.cjs');
const { ArtStore } = require('./art.cjs');
const { normalizeMovement, legacyScripts, saveMovement } = require('./movement.cjs');
const { readRuleFiles, revision } = require('./rule-files.cjs');
const { hasStory, storyFiles, storyEdits } = require('./story.cjs');
const { createBlank } = require('./blank-starter.cjs');

const stockScripts = {
  sideview: {'main.py': [
    '74be8af541d86102e62974434e388ef5e3f4723f93d5fab12711a65791880f48',
    '57e9616bf9819ef6f4db12d1a038be957d7874c82b0c54d685c349dcf4b91608',
  ]},
  bellhop: {
    'main.py': ['b90316ec0d1ef60020b041d8bd77f2a874ab4042e7b2f6b344117f032f8b8a80'],
    'presentation.py': ['265524f78b741dac4be2a1954b32f400335e5916c1556fa5f9b42acf04a76757'],
  },
  depot: {'main.py': ['45fceae5af176a7001e42e6139960bb7a35ed2b5a1d5b788e41258cc3f8fb080']},
};

function upgradeStockScripts(root, template, starter) {
  if (!Object.hasOwn(stockScripts, starter)) return;
  const edits = [];
  for (const [name, hashes] of Object.entries(stockScripts[starter])) {
    const before = contents(inside(root, name));
    if (!before || !hashes.includes(createHash('sha256').update(before.replaceAll('\r\n', '\n')).digest('hex'))) return;
    const after = contents(inside(template, name));
    if (!after) return;
    if (after !== before) edits.push({name, before, after});
  }
  if (edits.length && read(inside(template, 'game.json')).starter === starter) commit(root, edits);
}

function listFiles(root, pattern, relative = '') {
  const out = [];
  for (const entry of fs.readdirSync(path.join(root, relative), { withFileTypes: true })) {
    if (entry.name.startsWith('.') || entry.name === '__pycache__' || entry.isSymbolicLink()) continue;
    const file = path.posix.join(relative, entry.name);
    if (entry.isDirectory()) out.push(...listFiles(root, pattern, file));
    else if (entry.isFile() && pattern.test(entry.name)) out.push(file);
  }
  return out;
}
const listImages = (root) => listFiles(root, /\.(png|svg)$/i);
const listSounds = (root) => listFiles(root, /\.wav$/i).sort();
class Project {
  constructor(root, library, codex, template = path.resolve(__dirname, '../../engine/example/bellhop'), definition) {
    this.root = fs.realpathSync(root);
    recover(this.root);
    this.template = template;
    this.definition = definition;
    this.token = randomUUID();
    this.serial = 0;
    const config = this.config();
    upgradeStockScripts(this.root, this.template, config.starter);
    this.art = new ArtStore(this.root, library, (f) => this.url(f), codex, config.starter);
  }
  url(f) {
    return (
      'studio-asset://' +
      this.token +
      '/' +
      f.split('/').map(encodeURIComponent).join('/') +
      '?v=' +
      this.serial
    );
  }
  config() {
    const config = normalizeMovement(read(inside(this.root, 'game.json')), this.template);
    this.check(config);
    return config;
  }
  check(config) {
    if (config.artProfile !== undefined && !['pixel-art','hand-painted','vector'].includes(config.artProfile))
      throw Error('Choose a supported art profile.');
    if (this.definition && config.starter !== this.definition.id) throw new Error('Invalid starter for this project.');
    if (
      !Array.isArray(config.levels) ||
      !config.levels.length ||
      !config.levels.some((l) => l.id === config.startLevel)
    )
      throw new Error('Choose a starting room from the project’s rooms.');
    const ids = new Set(),
      names = new Set();
    for (const l of config.levels) {
      if (
        typeof l.id !== 'string' ||
        !l.id.trim() ||
        ids.has(l.id) ||
        !/^levels\/[^/\\:]+\.json$/i.test(l.path) ||
        names.has(l.path.toLowerCase())
      )
        throw new Error('Levels need unique IDs and files in levels/.');
      inside(this.root, l.path);
      ids.add(l.id);
      names.add(l.path.toLowerCase());
    }
    for (const f of Object.values(config.art || {})) artwork(this.root, f);
  }
  level(id, config = this.config()) {
    const row = config.levels.find((l) => l.id === id);
    if (!row) throw new Error('Unknown level: ' + id);
    return inside(this.root, row.path);
  }
  readRig(file) {
    const value = read(inside(this.root,file),null);
    if (!value) return null;
    for (const part of value.parts) {
      if (!part.size) {
        const dims = part.region ?? artworkInfo(fs.readFileSync(artwork(this.root,part.texture)), part.texture);
        part.size = {x:dims.width,y:dims.height};
      }
      part.pivot ??= {x:.5,y:.5};
      part.layer ??= 0;
    }
    for(const clip of Object.values(value.clips)) clip.loop ??= true;
    return value;
  }
  rigEdits(request = []) {
    return request.map(({name,before,after})=>{
      if (!/^rigs\/(?:[\w.-]+\/)*[\w.-]+\.json$/i.test(name)) throw Error('Choose a JSON rig in rigs/.');
      if (JSON.stringify(this.readRig(name)) !== JSON.stringify(before))
        throw Error('This rig changed on disk. Reopen the project before saving: '+name);
      if (after && (after.version !== 1 || !Array.isArray(after.bones) || !Array.isArray(after.parts) || !after.clips))
        throw Error('Invalid layered cutout rig.');
      return {name,before:contents(inside(this.root,name)),after:after===null ? null : JSON.stringify(after,null,2)+'\n'};
    });
  }
  snapshot(id) {
    const config = this.config(),
      activeLevel = config.levels.some((l) => l.id === id) ? id : config.startLevel;
    const assets = listImages(this.root).sort();
    inspectVectors(assets.filter(isVector).map(name => ({name,bytes:fs.readFileSync(artwork(this.root,name))})));
    const documents = Object.fromEntries(config.levels.map(l => [l.id, read(this.level(l.id, config))]));
    const rigs = {};
    const visit = (subdir) => {
      const dir = inside(this.root, subdir);
      if (!fs.existsSync(dir)) return;
      for (const entry of fs.readdirSync(dir, {withFileTypes:true})) {
        const file = path.posix.join(subdir, entry.name);
        if (entry.isDirectory()) visit(file);
        else if (entry.isFile() && entry.name.endsWith('.json')) rigs[file] = this.readRig(file);
      }
    };
    visit('rigs');
    const { rules, scenarios } = readRuleFiles(this.root, config);
    this.serial++;
    return {
      path: this.root,
      name: config.title,
      definition: this.definition,
      documents, rigs, controllers:controllerFiles(this.root), rules, scenarios, ruleRevision: revision(config, documents, rules, scenarios),
      ...storyFiles(this),
      ...(hasStory(config.starter) ? { storySounds: listSounds(this.root) } : {}),
      artRequests: read(inside(this.root, '.studio/art-requests.json'), []),
      compatibilityNotice: legacyScripts(this.root, this.template, read(inside(this.root, 'game.json'))).custom
        ? 'This project has custom gameplay scripts. Its original five movement settings follow the active preset. Your scripts control support for doors and moving lifts.'
        : undefined,
      config,
      levels: config.levels.map((l) => l.id),
      activeLevel,
      document: read(this.level(activeLevel, config)),
      assets,
      assetURLs: Object.fromEntries(assets.map((f) => [f, this.url(f)])),
    };
  }
  save({ level, document, config, rigChanges = [], controllerChanges = [], storyChanges }) {
    const next = config ? normalizeMovement(config, this.template) : this.config();
    this.check(next);
    const changes = [...this.rigEdits(rigChanges), ...controllerEdits(this.root,controllerChanges),
      ...adapterEdits(this,[document]), ...storyEdits(this, storyChanges)];
    const add = (name, data) => {
      const before = contents(inside(this.root,name));
      changes.push({name, before, after:data === null ? null : JSON.stringify(data,null,2)+'\n'});
    };
    if (document) {
      if (document.id !== level || ![14,15,16].includes(document.version)) throw new Error('Invalid Studio level document.');
      this.level(level,next);
      add(next.levels.find(l=>l.id===level).path,document);
    }
    if (config) {
      const file = inside(this.root, 'game.json');
      add('game.json', saveMovement(next, legacyScripts(this.root, this.template, read(file))));
    }
    if (changes.length) commit(this.root,changes);
  }
  import(files, nativeImage) {
    const imports = files.map((source) => {
      if(!/\.(png|svg)$/i.test(source))throw Error('Choose a PNG or SVG artwork file.');
      const bytes = fs.readFileSync(source);
      artworkInfo(bytes,source);
      if (!isVector(source) && nativeImage.createFromBuffer(bytes).isEmpty())
        throw new Error('Cannot decode ' + path.basename(source));
      return { stem: path.parse(source).name, ext:path.extname(source).toLowerCase(), bytes };
    });
    return imports.map(({ stem, ext, bytes }) => {
      let file = artwork(this.root, 'art/' + stem + ext),
        n = 1;
      while (fs.existsSync(file) && !bytes.equals(fs.readFileSync(file)))
        file = artwork(this.root, 'art/' + stem + '-' + ++n + ext);
      write(file, bytes);
      return 'art/' + path.basename(file);
    });
  }
}
function projectTarget(parent, name) {
  if (!name?.trim() || /[<>:"/\\|?*\x00-\x1f]/.test(name) || /[. ]$/.test(name) || name === '..')
    throw new Error('Choose a valid project name.');
  const target = inside(parent, name);
  if (fs.existsSync(target)) throw new Error('A project or folder already uses that name.');
  return target;
}
function create(template, parent, name, profile = 'pixel-art', mode = 'example') {
  if (!['pixel-art','hand-painted','vector'].includes(profile)) throw Error('Unknown art profile.');
  if (!['example', 'blank'].includes(mode)) throw Error('Unknown project starting point.');
  const target = projectTarget(parent, name);
  const stage = fs.mkdtempSync(path.join(parent, '.studio-new-'));
  try {
    let config = read(path.join(template, 'game.json'));
    if (mode === 'blank' && config.starter !== 'adventure') {
      config = createBlank(template, stage, config);
    } else {
      fs.cpSync(template, stage, {
        recursive: true,
        filter: (s) => !['__pycache__', '.studio', '.blank'].includes(path.basename(s)),
      });
      if (mode === 'blank') {
        config.blank = true;
        fs.copyFileSync(inside(template, '.blank/campaign.json'), inside(stage, 'campaign.json'));
      }
    }
    config.title = name;
    config.artProfile = profile;
    if (config.starter === 'adventure') config.saveId = 'adventure-' + randomUUID();
    json(path.join(stage, 'game.json'), config);
    fs.renameSync(stage, target);
  } finally {
    fs.rmSync(stage, { recursive: true, force: true });
  }
  return target;
}
module.exports = { Project, create, projectTarget, listImages, listSounds };
