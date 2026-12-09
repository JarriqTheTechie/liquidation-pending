const fs = require('node:fs');
const path = require('node:path');
const { artRequestsFile, commit, contents, recover } = require('./edits.cjs');
const { createHash, randomUUID } = require('node:crypto');
const { inside, write, read, json, artwork, artworkInfo } = require('./files.cjs');
const {isVector} = require('./vector.cjs');
const {controllerFiles,controllerEdits,adapterEdits} = require('./controllers.cjs');
const { ArtStore } = require('./art.cjs');
const { normalizeMovement, legacyScripts, saveMovement } = require('./movement.cjs');
const { readRuleFiles, revision, scenarioFile } = require('./rule-files.cjs');
const { hasStory, storyFiles, storyEdits } = require('./story.cjs');
const { fontPreviewURLs, listUiFonts, readGameUi, uiEdits } = require('./ui.cjs');
const { createBlank } = require('./blank-starter.cjs');
const {readTileSets,resolveTileSets,tileSetEdits}=require('./tilesets.cjs');

const stockScripts = {
  sideview: {'main.py': [
    '74be8af541d86102e62974434e388ef5e3f4723f93d5fab12711a65791880f48',
    '57e9616bf9819ef6f4db12d1a038be957d7874c82b0c54d685c349dcf4b91608',
  ]},
  bellhop: {
    'main.py': [
      'b90316ec0d1ef60020b041d8bd77f2a874ab4042e7b2f6b344117f032f8b8a80',
      '8b85d17940a3272581343ef40a9a23faa151bcf4d8309f138b91789620f69f55',
      'aa7a6641f9bcfa8da4c94496bd183dec9b1f2ff2230d10553b6efebc36e97ee3',
      'e430cf4fac20c38e031ab1e79ba9d41c0b8bf4b8cab40758c93637ba137032fa',
      '9184942feb2812ff2e73aef96805d92b8d73fc4b2e82bc3bb0af61be38dc6327',
    ],
    'game.py': ['d69f44f78507c220387b8948ce2af105921772ee63b6e63556e2748ebed9faa1',
      'b68c729c5f0d092bd7e2be7488055620d2eca34d702091d6fa5195f5cbb7ebe9'],
    'presentation.py': [
      '265524f78b741dac4be2a1954b32f400335e5916c1556fa5f9b42acf04a76757',
      '31ea82ff9a80ae8c08128858552fa49cbc7cedc936fa968b577b266b3691b88a',
      '9841c1edfc6000227fc80a57318691858f85b8317fde975e5c1d9916510ecc33',
      '86afa931aed28a588e68f41bea0a065e18eb60bf34216530f3eae6c7d34fc395',
      'af24f3d4739537d41da8edd674cef752095ee080c9fe69d1f82149d153693e25',
    ],
  },
  depot: {'main.py': [
    '2d5615f242301998e422a929181805a21b7e20de75191568c9a4304aa88bb214',
    '45fceae5af176a7001e42e6139960bb7a35ed2b5a1d5b788e41258cc3f8fb080',
    '314ee67e4ba898e331d3459d85e42e9d2ad6b58fd1966765ab7a8189159b6bd4',
    '8e6f3da75e523e05be00ad3824ea414957d349e677a517b5fd151c011f9ec925',
    'd0585c52c9112c1babedab5f2c1df54756b518ccf601116d8fd20d7eb9f693c6',
    'ec6596d58b9f268ed2ab61a7622f1328d0c2480479cbfdc154d02f4e127eceb5',
    '79104c0d393fa0315e63316b56d9c83f603ef6a1600becfbbab3e3bf0e754c84',
  ]},
};

function upgradeStockScripts(root, template, starter) {
  if (!Object.hasOwn(stockScripts, starter)) return;
  const edits = [];
  for (const [name, hashes] of Object.entries(stockScripts[starter])) {
    const before = contents(inside(root, name));
    const after = contents(inside(template, name));
    if (!before || !after) return;
    const normalized = before.replaceAll('\r\n', '\n');
    if (normalized === after.replaceAll('\r\n', '\n')) continue;
    if (!hashes.includes(createHash('sha256').update(normalized).digest('hex'))) return;
    edits.push({name, before, after});
  }
  if (edits.length && read(inside(template, 'game.json')).starter === starter) commit(root, edits);
}

function skippedArtworkError(error) {
  return ['ENOENT', 'ENOTDIR', 'EACCES', 'EPERM', 'EBUSY'].includes(error.code);
}
function listFiles(root, pattern, relative = '', skipUnavailable = false) {
  const out = [];
  let entries;
  try {
    entries = fs.readdirSync(path.join(root, relative), {withFileTypes:true});
  } catch (error) {
    if (skipUnavailable && relative && skippedArtworkError(error)) return out;
    throw error;
  }
  for (const entry of entries) {
    if (entry.name.startsWith('.') || entry.name === '__pycache__' || entry.isSymbolicLink()) continue;
    const file = path.posix.join(relative, entry.name);
    if (entry.isDirectory()) out.push(...listFiles(root, pattern, file, skipUnavailable));
    else if (entry.isFile() && pattern.test(entry.name)) out.push(file);
  }
  return out;
}
const listImages = (root) => listFiles(root, /\.(png|svg)$/i, '', true);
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
  url(f, version = this.serial) {
    return (
      'studio-asset://' +
      this.token +
      '/' +
      f.split('/').map(encodeURIComponent).join('/') +
      '?v=' +
      version
    );
  }
  artworkSnapshot() {
    const assets = [], assetURLs = {};
    for (const file of listImages(this.root).sort()) {
      let stat;
      try {
        stat = fs.lstatSync(path.join(this.root, file), {bigint:true, throwIfNoEntry:false});
      } catch (error) {
        if (skippedArtworkError(error)) continue;
        throw error;
      }
      if (!stat?.isFile()) continue;
      assets.push(file);
      assetURLs[file] = this.url(file, [stat.mtimeNs, stat.ctimeNs, stat.ino, stat.size].join('-'));
    }
    return {assets, assetURLs};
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
  ruleState(config = this.config(),sets=readTileSets(this.root)) {
    const documents = Object.fromEntries(config.levels.map(l => [l.id, this.readLevel(l.id,config,sets)]));
    const {rules, scenarios} = readRuleFiles(this.root, config);
    return {documents, rules, scenarios, ruleRevision: revision(config, documents, rules, scenarios)};
  }
  readLevel(id, config=this.config(), sets=readTileSets(this.root)) {
    return resolveTileSets(read(this.level(id,config)),sets);
  }
  tileSetEdits(request) {
    return tileSetEdits(this.root,request);
  }
  async saveSceneAsset({file,definition,previous},inspect) {
    if(!/^scenes\/[a-z0-9][a-z0-9-]*\.scene\.json$/.test(file))throw Error('Choose a reusable scene in the scenes folder.');
    const before=contents(inside(this.root,file));
    if(JSON.stringify(before===null?null:JSON.parse(before))!==JSON.stringify(previous))
      throw Error('The reusable scene changed on disk. Reopen the project before updating it.');
    await inspect('scene-asset-inspect',this.root,{file,definition});
    commit(this.root,[{name:file,before,after:JSON.stringify(definition,null,2)+'\n'}]);
    return definition;
  }
  snapshot(id) {
    const config = this.config(),
      activeLevel = config.levels.some((l) => l.id === id) ? id : config.startLevel;
    const rigs = {},tileSets=readTileSets(this.root);
    const ruleState = this.ruleState(config,tileSets);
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
    const sceneAssets=readSceneAssets(this.root);
    const artworkSnap = this.artworkSnapshot();
    const fontURLs = fontPreviewURLs(this.root, (f, v) => this.url(f, v));
    const sounds = listSounds(this.root);
    const hasSounds = hasStory(config.starter) || sounds.length > 0 ||
      fs.existsSync(inside(this.root, 'sounds')) || fs.existsSync(inside(this.root, 'sound'));
    this.serial++;
    return {
      path: this.root,
      name: config.title,
      definition: this.definition,
      ...ruleState, rigs, sceneAssets, tileSets, controllers:controllerFiles(this.root),
      ...storyFiles(this),
      ...(hasSounds ? { storySounds: sounds } : {}),
      gameUi: readGameUi(this.root),
      uiFonts: listUiFonts(this.root),
      artRequests: read(inside(this.root, artRequestsFile), []),
      compatibilityNotice: legacyScripts(this.root, this.template, read(inside(this.root, 'game.json'))).custom
        ? 'This project has custom gameplay scripts. Its original five movement settings follow the active preset. Your scripts control support for doors and moving lifts.'
        : undefined,
      config,
      levels: config.levels.map((l) => l.id),
      activeLevel,
      document: ruleState.documents[activeLevel],
      ...artworkSnap,
      assetURLs: { ...artworkSnap.assetURLs, ...fontURLs },
    };
  }
  save({ level, document, config, rigChanges = [], controllerChanges = [], storyChanges, tileSetChanges, uiChanges }) {
    const next = config ? normalizeMovement(config, this.template) : this.config();
    this.check(next);
    const changes = [...this.rigEdits(rigChanges), ...this.tileSetEdits(tileSetChanges), ...controllerEdits(this.root,controllerChanges),
      ...adapterEdits(this,[document]), ...storyEdits(this, storyChanges), ...uiEdits(this, uiChanges)];
    const add = (name, data) => {
      const before = contents(inside(this.root,name));
      changes.push({name, before, after:data === null ? null : JSON.stringify(data,null,2)+'\n'});
    };
    if (document) {
      if (document.id !== level || ![14,15,16].includes(document.version)) throw new Error('Invalid Studio level document.');
      this.level(level,next);
      add(next.levels.find(l=>l.id===level).path,document);
    }
    if (tileSetChanges?.length) {
      const changed=new Map(tileSetChanges.map(entry=>[entry.name,entry.after]));
      for (const room of next.levels) {
        const active=document&&room.id===level;
        const scene=active?document:read(this.level(room.id,next));
        let affected=false;
        for (const node of scene.world2d?.entities??[]) {
          if (!changed.has(node.tileset_source)) continue;
          const set=changed.get(node.tileset_source);
          if (!set) throw Error('The TileSet is still used in '+room.id+'.');
          node.tileset=set;affected=true;
        }
        if (affected) {
          if (active) changes.find(entry=>entry.name===room.path).after=JSON.stringify(scene,null,2)+'\n';
          else add(room.path,scene);
        }
      }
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
function copyTutorialKit(template, stage, starter) {
  const kit = inside(template, '.blank');
  const config = read(inside(kit, 'game.json'));
  if (config.starter !== starter || !fs.existsSync(inside(kit, 'project.toml')))
    throw Error('The build kit needs a manifest and the same runtime as its finished game.');
  const filter = (source) => !['__pycache__', '.studio'].includes(path.basename(source));
  for (const entry of fs.readdirSync(template, { withFileTypes: true })) {
    if ((entry.isFile() && entry.name.endsWith('.py')) ||
        (entry.isDirectory() && ['art', 'sound', 'audio', 'scenes'].includes(entry.name)))
      fs.cpSync(inside(template, entry.name), inside(stage, entry.name), { recursive: true, filter });
  }
  fs.cpSync(kit, stage, { recursive: true, filter });
  return { ...config, blank: true };
}
function create(template, parent, name, profile = 'pixel-art', mode = 'example', tutorialStarter, movementFamily = 'topdown') {
  if (!['pixel-art','hand-painted','vector'].includes(profile)) throw Error('Unknown art profile.');
  if (!['example', 'blank', 'empty'].includes(mode)) throw Error('Unknown project starting point.');
  const target = projectTarget(parent, name);
  const stage = fs.mkdtempSync(path.join(parent, '.studio-new-'));
  try {
    let config = read(path.join(template, 'game.json'));
    if (mode === 'empty' && config.starter !== 'empty-2d') throw Error('Choose the empty 2D runtime for this project.');
    if (mode === 'blank' && tutorialStarter) {
      config = copyTutorialKit(template, stage, config.starter);
    } else if (mode === 'blank' && config.starter !== 'adventure') {
      config = createBlank(template, stage, config);
    } else {
      fs.cpSync(template, stage, {
        recursive: true,
        filter: (s) => !['__pycache__', '.studio', '.blank'].includes(path.basename(s)),
      });
      if (mode === 'empty') {
        if (!['platformer', 'topdown'].includes(movementFamily)) throw Error('Choose how the player moves.');
        config.movementFamily = movementFamily;
        if (movementFamily === 'platformer') {
          const platformer = read(path.join(template, '../bellhop/game.json'));
          config.movementPresets = {Default: platformer.movementPresets[platformer.movementPreset]};
        }
        fs.mkdirSync(inside(stage,'art'), {recursive:true});
      }
      if (mode === 'blank') {
        config.blank = true;
        fs.copyFileSync(inside(template, '.blank/campaign.json'), inside(stage, 'campaign.json'));
      }
    }
    config.title = name;
    config.artProfile = profile;
    if (tutorialStarter) {
      config.tutorialStarter = tutorialStarter;
      const scenarios = read(inside(stage, 'scenarios.json'), null);
      if (scenarios !== null) {
        if (!Array.isArray(scenarios)) throw Error('Tutorial scenarios must be a list.');
        json(inside(stage, scenarioFile), scenarios);
      }
    }
    if (config.starter === 'adventure') config.saveId = 'adventure-' + randomUUID();
    json(path.join(stage, 'game.json'), config);
    fs.renameSync(stage, target);
  } finally {
    fs.rmSync(stage, { recursive: true, force: true });
  }
  return target;
}
function readSceneAssets(root){
  const files=fs.existsSync(inside(root,'scenes'))?listFiles(root,/\.scene\.json$/i,'scenes'):[];
  return Object.fromEntries(files.map(name=>[name,read(inside(root,name))]));
}
module.exports = { Project, create, projectTarget, listImages, listSounds,readSceneAssets };
