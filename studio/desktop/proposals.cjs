const fs = require('node:fs');
const { createHash, randomUUID } = require('node:crypto');
const { isDeepStrictEqual } = require('node:util');
const { inside, read, artwork, artworkInfo, artTargetKey } = require('./files.cjs');
const { listImages } = require('./project.cjs');
const { artRequestsFile } = require('./edits.cjs');
const { presetDocument } = require('./movement.cjs');
const { proposalSchema, checkSchema, mapSceneryPoints, expandPoints, compactPoints } = require('./proposal-schema.cjs');
const { readRuleFiles } = require('./rule-files.cjs');
const ruleEdits = require('./rule-proposals.cjs');

const digest = (bytes) => createHash('sha256').update(bytes).digest('hex');
function requireThat(condition, message) {
  if (!condition) throw Error(message);
}
function readBase(project) {
  const config = project.config();
  const documents = Object.fromEntries(config.levels.map((l) => [l.id, read(inside(project.root, l.path))]));
  const assets = Object.fromEntries(
    listImages(project.root)
      .sort()
      .map((file) => {
        const bytes = fs.readFileSync(artwork(project.root, file));
        return [file, { ...artworkInfo(bytes,file), hash: digest(bytes) }];
      }),
  );
  const queuedArt = read(inside(project.root, artRequestsFile), []);
  const rigFiles = new Set(Object.values(documents).flatMap(doc =>
    doc.world2d.entities.filter(e => e.kind === 'rig').map(e => e.rig)));
  const rigClips = Object.fromEntries([...rigFiles].map(file => [file,
    Object.keys(read(inside(project.root,file)).clips || {})]));
  const snapshot = { config, documents, assets, rigClips, queuedArt, ...readRuleFiles(project.root, config) };
  return { baseHash: digest(JSON.stringify(snapshot)), ...snapshot };
}
function assertCurrent(project, draft) {
  requireThat(
    readBase(project).baseHash === draft.baseHash,
    'The project changed since generation. Refresh the proposal and review it again.',
  );
}
function safeName(name) {
  requireThat(
    typeof name === 'string' &&
      name.trim() &&
      name.length <= 128 &&
      !/[\x00-\x1f]/.test(name) &&
      !['__proto__', 'prototype', 'constructor'].includes(name),
    'Invalid name or ID: ' + name,
  );
  return name;
}
function entity(doc, name, kind) {
  const found = doc.world2d.entities.find((e) => e.name === name && e.kind === kind);
  requireThat(found, 'Unknown ' + kind + ' ' + name + ' in ' + doc.id + '.');
  return found;
}
function knownAsset(base, file) {
  requireThat(Object.hasOwn(base.assets, file), 'Use an existing project PNG or SVG: ' + file);
  return base.assets[file];
}
function bounds(doc, obj) {
  const { x, y, width = 0, height = 0 } = obj;
  requireThat(
    x >= 0 &&
      y >= 0 &&
      width >= 0 &&
      height >= 0 &&
      x < doc.width &&
      y < doc.height &&
      x + width <= doc.width &&
      y + height <= doc.height,
    (obj.id || obj.name) + ' falls outside ' + doc.id + ' (' + doc.width + ' × ' + doc.height + ').',
  );
}
function frameFits(frame, image) {
  return (
    Number.isInteger(frame.x) &&
    Number.isInteger(frame.y) &&
    frame.x >= 0 &&
    frame.y >= 0 &&
    Number.isInteger(frame.width) &&
    Number.isInteger(frame.height) &&
    frame.width > 0 &&
    frame.height > 0 &&
    frame.x + frame.width <= image.width &&
    frame.y + frame.height <= image.height
  );
}
function sceneryTexture(base, artwork, op) {
  const {width, height} = op;
  requireThat(width > 0 && height > 0 && width <= 8192 && height <= 8192, 'Scenery needs dimensions from 1 to 8192 pixels.');
  requireThat(Number.isSafeInteger(op.layer), 'Use a whole-number scenery layer.');
  const shapes = op.shapes.map(({fill, points}, index) => {
    requireThat(/^#[a-f\d]{6}$/i.test(fill), 'Use a six-digit hex color for each scenery shape.');
    requireThat(points.every(p => p.x >= 0 && p.y >= 0 && p.x <= width && p.y <= height),
      'Keep scenery vertices inside the local ' + width + ' × ' + height + ' artwork.');
    const area = points.reduce((sum, p, i) => {
      const q = points[(i + 1) % points.length];
      return sum + p.x * q.y - p.y * q.x;
    }, 0);
    requireThat(area !== 0, 'Give every scenery polygon a visible area.');
    return '<polygon id="shape-' + (index + 1) + '" fill="' + fill.toLowerCase() + '" points="' +
      points.map(p => p.x + ',' + p.y).join(' ') + '"/>';
  });
  const source = '<svg xmlns="http://www.w3.org/2000/svg" width="' + width + '" height="' + height +
    '" viewBox="0 0 ' + width + ' ' + height + '">\n' + shapes.join('\n') + '\n</svg>\n';
  const hash = digest(source);
  const existing = Object.keys(base.assets).find(name => name.startsWith('art/scenery/') && base.assets[name].hash === hash);
  if (existing) return existing;
  const stem = (op.id.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'shape') + '-' + hash.slice(0, 16);
  let name = 'art/scenery/' + stem + '.svg';
  for (let i = 2; Object.hasOwn(base.assets, name); i++) name = 'art/scenery/' + stem + '-' + i + '.svg';
  artwork[name] = source;
  base.assets[name] = {width, height, alpha: true, hash};
  return name;
}
function applyOperation(base, config, docs, op, sceneryArtwork) {
  if (op.type === 'title') {
    config.title = safeName(op.name);
    return 'Name the project “' + op.name + '”';
  }
  if (op.type === 'preset') {
    const name = safeName(op.name);
    const prev = Object.hasOwn(config.movementPresets, name)
      ? config.movementPresets[name]
      : config.movementPresets[config.movementPreset];
    requireThat(op.settings.length > 0, 'Specify at least one movement setting.');
    const values = { ...prev };
    for (const s of op.settings) values[s.field] = s.value;
    config.movementPresets[name] = presetDocument({ name, values }, config.starter).values;
    config.movementPreset = name;
    return (
      'Activate ' + name + ' movement (' + op.settings.map((s) => s.field + ' ' + s.value).join(', ') + ')'
    );
  }
  safeName(op.room);
  let doc = Object.hasOwn(docs, op.room) ? docs[op.room] : undefined;
  if (op.type === 'room') {
    const existed = Boolean(doc);
    if (!doc) {
      requireThat(
        /^[a-z0-9][a-z0-9_-]{0,63}$/i.test(op.room) && !/^(con|nul|prn|aux|com\d|lpt\d)$/i.test(op.room),
        'Choose a filename-safe room ID.',
      );
      requireThat(
        !config.levels.some((l) => l.id.toLowerCase() === op.room.toLowerCase()),
        'Room ID already exists.',
      );
      requireThat(Object.hasOwn(docs, op.copyFrom), 'Unknown source room ' + op.copyFrom + '.');
      doc = docs[op.room] = structuredClone(docs[op.copyFrom]);
      doc.id = op.room;
      config.levels.push({ id: op.room, path: 'levels/' + op.room + '.json' });
    }
    doc.name = safeName(op.name);
    return (existed ? 'Rename ' : 'Add ') + op.room + ' as “' + op.name + '”';
  }
  requireThat(doc, 'Unknown room ' + op.room + '.');
  if (op.type === 'expandRoom') {
    requireThat(op.width >= doc.width && op.height >= doc.height && op.width <= 8192 && op.height <= 8192,
      'Expand ' + doc.id + ' from ' + doc.width + ' × ' + doc.height + ' to equal or larger dimensions, up to 8192 pixels per side.');
    doc.width = op.width;
    doc.height = op.height;
    return 'Expand ' + doc.id + ' to ' + doc.width + ' × ' + doc.height + ' pixels';
  }
  if (op.type === 'paint') {
    const layer = entity(doc, op.layer, 'tile_layer');
    const { row, column, rows, columns, tile } = op;
    requireThat(
      Number.isInteger(tile) && (tile===0 || layer.tileset.tiles.some((entry,index)=>(entry.id??index+1)===tile)),
      'Unknown tile ID ' + tile + ' in ' + layer.name + '.',
    );
    requireThat(
      row >= 0 &&
        column >= 0 &&
        rows > 0 &&
        columns > 0 &&
        row + rows <= layer.rows.length &&
        layer.rows.slice(row, row + rows).every((r) => column + columns <= r.length),
      'Paint rectangle is outside ' + doc.id + '/' + layer.name + '.',
    );
    for (let y = row; y < row + rows; ++y) layer.rows[y].fill(tile, column, column + columns);
    return (
      'Paint ' +
      columns +
      ' × ' +
      rows +
      ' cells at ' +
      column +
      ', ' +
      row +
      ' with tile ' +
      tile +
      ' in ' +
      doc.id +
      '/' +
      layer.name
    );
  }
  if (op.type === 'clip') {
    const sprite = entity(doc, op.sprite, 'sprite'),
      image = knownAsset(base, sprite.texture);
    safeName(op.name);
    requireThat(
      op.frames.length > 0 &&
        op.frames.length <= 128 &&
        op.frames.every((f) => f.seconds > 0 && frameFits(f, image)),
      'Clip ' +
        op.name +
        ' needs timed frames inside ' +
        sprite.texture +
        ' (' +
        image.width +
        ' × ' +
        image.height +
        ').',
    );
    sprite.clips ??= {};
    sprite.clips[op.name] = {
      frames: op.frames.map(({ seconds, ...region }) => ({ region, seconds })),
      loop: op.loop,
    };
    return 'Set ' + doc.id + '/' + sprite.name + '/' + op.name + ' to ' + op.frames.length + ' frames';
  }
  safeName(op.id);
  if (op.type === 'sprite' || op.type === 'scenery') {
    bounds(doc, op);
    const scenery = op.type === 'scenery';
    let sprite = doc.world2d.entities.find((e) => e.name === op.id);
    if (sprite) requireThat(sprite.kind === 'sprite' && (!scenery || sprite.texture?.startsWith('art/scenery/')),
      'A different scene entity uses ' + op.id + '.');
    else {
      sprite = { kind: 'sprite', name: op.id, transform: doc.world2d.transforms.length, layer: 2 };
      doc.world2d.transforms.push({});
      doc.world2d.entities.push(sprite);
    }
    if (scenery) {
      sprite.texture = sceneryTexture(base, sceneryArtwork, op);
      sprite.layer = op.layer;
      sprite.size = {x: op.width, y: op.height};
      sprite.pivot = {x: 0, y: 0};
    } else {
      knownAsset(base, op.texture);
      sprite.texture = op.texture;
    }
    // Moving a sprite with a shared transform must leave its siblings in place.
    if (doc.world2d.entities.some((e) => e !== sprite && e.transform === sprite.transform)) {
      const transform = structuredClone(doc.world2d.transforms[sprite.transform]);
      sprite.transform = doc.world2d.transforms.push(transform) - 1;
    }
    doc.world2d.transforms[sprite.transform].position = { x: op.x, y: op.y };
    return 'Place ' + (scenery ? 'scenery ' : 'sprite ') + op.id + ' at ' + op.x + ', ' + op.y + ' in ' + doc.id;
  }
  const ix = doc.objects.findIndex((o) => o.id === op.id);
  if (op.type === 'remove') {
    requireThat(ix >= 0, 'Could not find object ' + op.id + ' in ' + doc.id + '.');
    doc.objects.splice(ix, 1);
    return 'Remove object ' + op.id + ' from ' + doc.id;
  }
  const { type, room, ...fields } = op;
  const obj = { ...fields, kind: fields.kind || type };
  requireThat(
    ix < 0 || doc.objects[ix].kind === obj.kind,
    'A different kind of object uses ID ' + obj.id + '.',
  );
  if ('width' in obj) requireThat(obj.width > 0 && obj.height > 0, 'Object dimensions must be positive.');
  if ('speed' in obj) requireThat(obj.speed > 0, 'Object speed must be positive.');
  if (op.type === 'beetle') requireThat(obj.range > 0, 'Patrol range must be positive.');
  if (op.type === 'lift') {
    requireThat(obj.travelX !== 0 || obj.travelY !== 0, 'Choose a nonzero lift travel distance.');
    bounds(doc, { ...obj, x: obj.x + obj.travelX, y: obj.y + obj.travelY });
  }
  bounds(doc, obj);
  if (ix < 0) doc.objects.push(obj);
  else doc.objects[ix] = { ...doc.objects[ix], ...obj };
  return (
    (ix < 0 ? 'Add ' : 'Edit ') +
    obj.kind +
    ' ' +
    obj.id +
    ' in ' +
    doc.id +
    (type === 'door' ? ' → ' + obj.targetLevel + '/' + obj.targetArrival : ' at ' + obj.x + ', ' + obj.y)
  );
}

function validateResult(base, config, documents, kind) {
  const empty = config.starter === 'empty-2d';
  for (const doc of Object.values(documents)) {
    const spawns = doc.objects.filter(o => o.kind === 'spawn').length;
    requireThat(
      empty ? spawns <= 1 : spawns === 1,
      doc.id + (empty ? ' can have at most one spawn.' : ' needs exactly one spawn.'),
    );
    const platformer = config.starter === 'bellhop';
    if (platformer)
      requireThat(
        doc.objects.filter((o) => o.kind === 'goal').length === 1,
        doc.id + ' needs exactly one goal.',
      );
    if (!empty) {
      const player = doc.world2d.entities.find(e =>
        e.name === (platformer ? 'courier' : 'player') && (e.kind === 'sprite' || e.kind === 'rig'));
      requireThat(player, doc.id + ' needs a player sprite or rig.');
      const clips = platformer ? ['idle', 'walk', 'jump'] : ['idle', 'walk'];
      requireThat(
        clips.every((name) => player.kind === 'rig'
          ? base.rigClips?.[player.rig]?.includes(name) : player.clips?.[name]?.frames?.length),
        doc.id + ' is missing a required player clip.',
      );
    }
    for (const door of doc.objects.filter((o) => o.kind === 'door')) {
      requireThat(
        Object.hasOwn(documents, door.targetLevel) &&
          documents[door.targetLevel].objects.some(
            (o) => o.kind === 'arrival' && o.id === door.targetArrival,
          ),
        'Door ' + doc.id + '/' + door.id + ' needs an existing arrival in ' + door.targetLevel + '.',
      );
    }
    for (const e of doc.world2d.entities) {
      if (e.kind === 'tile_layer') {
        const atlas = knownAsset(base, e.tileset.texture);
        requireThat(
          e.tileset.tiles.every((tile) => frameFits(tile.region, atlas)),
          'Tile region exceeds ' + e.tileset.texture + '.',
        );
      }
      if (e.kind !== 'sprite') continue;
      const image = knownAsset(base, e.texture);
      if (e.region) requireThat(frameFits(e.region, image), e.name + ' region exceeds ' + e.texture + '.');
      for (const [name, clip] of Object.entries(e.clips || {})) {
        requireThat(
          clip.frames.every((f) => frameFits(f.region, image) && f.seconds > 0),
          e.name + '/' + name + ' exceeds its sprite sheet or has an invalid frame duration.',
        );
      }
    }
  }
  if (kind === 'idea') {
    const rooms = config.levels.map((l) => l.id);
    requireThat(
      rooms.length === 2 &&
        rooms.every((id) => documents[id].objects.some((o) => o.kind === 'door' && o.targetLevel !== id)),
      'The concept needs two rooms with a playable return link.',
    );
  }
}
function checkRegion(base, kind, level, region) {
  if (region == null) return;
  requireThat(
    kind === 'tiles' && Object.hasOwn(base.documents, level),
    'Choose an active tile layer before limiting the rectangle.',
  );
  const rows = entity(base.documents[level], region.layer, 'tile_layer').rows;
  const { column, row, columns, rows: count } = region;
  requireThat(
    [column, row, columns, count].every(Number.isInteger) &&
      column >= 0 &&
      row >= 0 &&
      columns > 0 &&
      count > 0 &&
      row + count <= rows.length &&
      rows.slice(row, row + count).every((r) => column + columns <= r.length),
    'Select a whole-cell rectangle inside the active tile layer.',
  );
}
function atlasLayout(documents, target) {
  const regions = new Set();
  for (const doc of Object.values(documents)) {
    for (const entity of doc.world2d.entities) {
      if (entity.kind === 'tile_layer' && entity.tileset.texture === target) {
        const tiles = entity.tileset.tiles.map(
          ({ id,region, collision }, i) =>
            (id??i+1) + ' at ' + region.x + ',' + region.y + ' (' + (collision || 'empty') + ')',
        );
        return (
          'Keep the ' +
          entity.tileset.tile_width +
          ' × ' +
          entity.tileset.tile_height +
          ' pixel tile cells at their existing coordinates: ' +
          tiles.join(', ')
        );
      }
      if (entity.kind === 'sprite' && entity.texture === target) {
        for (const [name, clip] of Object.entries(entity.clips || {})) {
          regions.add(
            name +
              ' ' +
              clip.frames.map(({ region: r }) => [r.x, r.y, r.width, r.height].join(',')).join(' / '),
          );
        }
      }
    }
  }
  if (regions.size) return 'Keep all animation frames at x,y,width,height: ' + [...regions].join('; ');
}
function materialize(base, kind, proposal, level = base.config.startLevel, region) {
  const data = { ...proposal, operations: mapSceneryPoints(proposal?.operations, expandPoints) };
  const config = structuredClone(base.config),
    documents = structuredClone(base.documents);
  const schema = proposalSchema(
    kind,
    config.starter,
    Object.keys(config.movementPresets[config.movementPreset]),
  );
  checkSchema(schema, data);
  checkRegion(base, kind, level, region);
  if (region)
    requireThat(
      data.operations.every(
        (op) =>
          op.type === 'paint' &&
          op.room === level &&
          op.layer === region.layer &&
          op.row >= region.row &&
          op.column >= region.column &&
          op.row + op.rows <= region.row + region.rows &&
          op.column + op.columns <= region.column + region.columns,
      ),
      'Every paint edit must stay inside the selected rectangle in ' + level + '/' + region.layer + '.',
    );
  const authored = ruleEdits.authorRules(base);
  const sceneryArtwork = {}, working = {...base, assets: {...base.assets}};
  const changes = data.operations.map((op) => authored.apply(op) ?? applyOperation(working, config, documents, op, sceneryArtwork));
  for (const op of data.operations.filter(op => op.type === 'scenery'))
    requireThat(!documents[op.room].objects.some(o => o.id === op.id), 'A gameplay object uses the scenery ID ' + op.id + '.');
  for (const op of data.operations.filter(op => op.type === 'doorInitial'))
    requireThat(documents[op.room]?.objects.some(o => o.id === op.id && o.kind === 'door'), 'Unknown door: '+op.room+'/'+op.id);
  const rulesChanged = ruleEdits.changedRuleValues(base, authored);
  if (rulesChanged) config.rules = 'rules.json';
  validateResult(working, config, documents, kind);
  const artRequests = data.artRequests.map((request) => {
    const { width, height, alpha } = knownAsset(base, request.target);
    const grid = atlasLayout(documents, request.target);
    return { ...request, width, height, transparent: alpha, ...(grid ? { grid } : {}) };
  });
  const placed = new Set(Object.values(documents).flatMap(doc => doc.world2d.entities.map(e => e.texture)));
  for (const name of Object.keys(sceneryArtwork)) if (!placed.has(name)) delete sceneryArtwork[name];
  return { base, baseHash: base.baseHash, config, documents, changes, artRequests, operations: data.operations, rulesChanged, sceneryArtwork,
    rules:authored.rules,scenarios:authored.scenarios,expectationChanges:ruleEdits.expectationChanges(base.scenarios ?? [],authored.scenarios) };
}

function context(base) {
  const rooms = Object.values(base.documents).map((doc) => ({
    id: doc.id,
    name: doc.name,
    width: doc.width,
    height: doc.height,
    objects: doc.objects,
    entities: doc.world2d.entities.map((e) => {
      if (e.kind === 'tile_layer')
        return {
          kind: e.kind,
          name: e.name,
          columns: e.rows[0].length,
          rows: e.rows.length,
          tileset: e.tileset,
          cells: e.rows.map((row) => {
            const runs = [];
            for (const tile of row) {
              if (runs.at(-1)?.[0] === tile) runs.at(-1)[1]++;
              else runs.push([tile, 1]);
            }
            return runs;
          }),
        };
      return { ...e, position: doc.world2d.transforms[e.transform]?.position,
        ...(e.kind==='rig' ? {rigClips:base.rigClips[e.rig]} : {}) };
    }),
  }));
  return {
    config: base.config,
    rooms,
    assets: Object.fromEntries(
      Object.entries(base.assets).map(([path, { width, height }]) => [path, [width, height]]),
    ),
  };
}
async function generateProposal(project, codex, options) {
  const { kind, prompt, selection, model, effort, previous, region } = options;
  requireThat(
    typeof prompt === 'string' && prompt.trim() && prompt.length <= 16000,
    'Describe the change in 1–16000 characters.',
  );
  const base = readBase(project);
  const schema = proposalSchema(
    kind,
    base.config.starter,
    Object.keys(base.config.movementPresets[base.config.movementPreset]),
    {compactPoints: true},
  );
  const level = options.level || base.config.startLevel;
  requireThat(Object.hasOwn(base.documents, level), 'Choose an existing active room.');
  checkRegion(base, kind, level, region);
  const guidance = [
    'Design the requested ' +
      kind +
      ' edit for an editable 2D game. Return a concise summary, explicit operations, and optional artRequests for existing artwork targets only.',
    `Return 1–${schema.properties.operations.maxItems} concrete operations and up to ${schema.properties.artRequests.maxItems} art requests. Artwork requests are separate from the edits that build the scene.`,
    kind === 'room'
      ? 'Build in the active room. Use expandRoom first for a larger layout. Keep spawn and aisles clear. Preserve objectives and mechanics unless the user asks for gameplay changes.'
      : '',
    ['room', 'idea'].includes(kind)
      ? 'Reuse suitable project textures. For original artwork, group nearby details in one scenery sprite. Use broad ground and prop silhouettes with a few accents in the requested style. Each shape has a #RRGGBB fill and a compact points string such as "0,0 40,0 40,28 0,28" (3–32 local x,y integer pairs). Place scenery at its top-left. Draw ground behind props and the player. Give scenery and collision footprints distinct IDs. Paint only inside existing tile grids. Request replacement art only for relevant existing textures.'
      : '',
    'Objects are in world pixels. Spawn, arrival, and pickup are points. Doors and areas use top-left x,y,width,height. Use existing object IDs to move them.',
    base.config.starter === 'empty-2d'
      ? 'An empty 2D room may have zero or one spawn. Only add actors and objectives the user requests.'
      : 'Keep exactly one spawn per room and all required actors and goals.',
    'Every door needs targetLevel equal to an existing room ID and targetArrival equal to an arrival object ID there. Keep traversable routes. A room operation on an existing ID names it; to add a room use a unique safe ID and copyFrom equal to an existing room ID.',
    'Paint uses 0-based tile column/row and rectangle extents. Tile IDs start at 1 in tileset.tiles; 0 means empty. Supplied cell rows are run-length encoded [tile ID, count]. Do not place interactive objects inside collision tiles or blockers.',
    'Frame clip operations target sprite entities with PNG or SVG sheets. Use the listed sheet dimensions and positive frame durations. Rig entities animate using their listed rigClips and retain their shared rigs. Preset settings use only the named starter fields. For a sprite operation, id is its world entity name. Remove applies to object IDs only.',
    base.config.artProfile === 'vector' ? 'Art profile: Vector. Use editable named SVG shapes, clear silhouettes and gradients for vector artwork requests.' : base.config.artProfile === 'hand-painted'
      ? 'Art profile: Hand Painted. Use painted shapes, brushwork and smooth edges in artwork requests. World dimensions and collision spacing are independent of source image resolution.'
      : 'Art profile: Pixel Art. Use crisp pixel silhouettes and deliberate clusters in artwork requests.',
    kind === 'idea'
      ? 'Design exactly two interlinked rooms using the two existing IDs. Rename the project and both rooms, theme the ground and place purposeful objects. Return relevant optional art requests with exact paths. Keep the prototype playable with the existing images.'
      : '',
    'Active room: ' + level + '. Selection (if present): ' + String(selection || '').slice(0, 8000),
    region
      ? 'Only paint INSIDE this selected tile rectangle in the active room: ' + JSON.stringify(region)
      : '',
    'Project context: ' + JSON.stringify(kind === 'rules' ? ruleEdits.ruleContext(base,options.catalog,options.actions) : context(base)),
    ...(['rules','idea'].includes(kind) ? [ruleEdits.guidance] : []),
    kind === 'idea' ? 'For requested mechanics, use the following rule catalog and author playable rules: '+JSON.stringify(ruleEdits.ruleContext(base,options.catalog,options.actions)) : '',
    options.diagnostics ? 'Engine feedback from the previous attempt: ' + String(options.diagnostics) : '',
    previous
      ? 'Revise the following prior draft. Return the complete replacement proposal against the current project, including retained edits: ' +
        JSON.stringify({
          summary: previous.summary,
          operations: mapSceneryPoints(previous.operations, compactPoints),
          artRequests: previous.artRequests?.map(({target, kind, prompt}) => ({target, kind, prompt})),
        })
      : '',
    'Developer request: ' + prompt,
  ]
    .filter(Boolean)
    .join('\n');
  let input = guidance;
  for (let attempt = 0; ; attempt++) {
    options.checkCancelled?.();
    const progress = info => options.onProgress?.({...info, attempt:(options.previousAttempts ?? 0) + attempt + 1});
    const correcting = attempt > 0 || !!options.diagnostics;
    progress({stage:correcting ? 'retry' : 'request', label:correcting ? 'Requesting a corrected draft' : 'Requesting the first draft'});
    const response = await codex.propose({ prompt: input, model, effort, schema, onProgress:progress });
    options.checkCancelled?.();
    progress({stage:'checking', label:'Checking the proposed edits', operationCount:response.data?.operations?.length});
    try {
      const result = materialize(base, kind, response.data, level, region);
      return {
        id: randomUUID(),
        kind,
        prompt,
        level,
        region,
        summary: response.data.summary,
        model: response.model,
        effort: response.effort,
        createdAt: new Date().toISOString(),
        conflicts: [],
        ...result,
      };
    } catch (e) {
      if (attempt) throw Error('Could not prepare this proposal for review. ' + e.message);
      input =
        guidance +
        '\nGenerate a complete corrected proposal. ' + e.message;
      if (response.data?.operations?.length > schema.properties.operations.maxItems) {
        input += '\nRegroup the requested changes into fewer edits while preserving the layout and its connections.';
      } else {
        input += '\nPrior response: ' + JSON.stringify({
          ...response.data, operations: mapSceneryPoints(response.data?.operations, compactPoints),
        });
      }
    }
  }
}

function touched(base, op) {
  if (['ruleEntry','removeRuleEntry','doorInitial','rulePosition'].includes(op.type)) return ruleEdits.touchedRule(base,op);
  const doc = Object.hasOwn(base.documents, op.room) ? base.documents[op.room] : undefined;
  if (op.type === 'title') return base.config.title;
  if (op.type === 'preset') {
    const presets = base.config.movementPresets,
      active = base.config.movementPreset;
    const values = Object.hasOwn(presets, op.name) ? presets[op.name] : presets[active];
    return [active, Object.hasOwn(presets, op.name), op.settings.map((s) => values[s.field])];
  }
  if (op.type === 'room') return doc ? doc.name : base.documents[op.copyFrom];
  if (!doc) return undefined;
  if (op.type === 'scenery') {
    const sprite = doc.world2d.entities.find(e => e.name === op.id);
    return [sprite, doc.world2d.transforms[sprite?.transform], base.assets[sprite?.texture]];
  }
  if (op.type === 'expandRoom') return [doc.width, doc.height];
  if (op.type === 'paint') {
    const layer = doc.world2d.entities.find((e) => e.name === op.layer);
    return [
      layer?.tileset,
      base.assets[layer?.tileset?.texture],
      layer?.rows?.slice(op.row, op.row + op.rows).map((r) => r.slice(op.column, op.column + op.columns)),
    ];
  }
  if (op.type === 'sprite' || op.type === 'clip') {
    const e = doc.world2d.entities.find((e) => e.name === (op.sprite || op.id));
    return op.type === 'clip'
      ? [e?.texture, e?.clips?.[op.name], base.assets[e?.texture]]
      : [e?.texture, doc.world2d.transforms[e?.transform]?.position, base.assets[op.texture]];
  }
  const current = doc.objects.find((o) => o.id === op.id);
  if (op.type === 'door')
    return [current, base.documents[op.targetLevel]?.objects?.find((o) => o.id === op.targetArrival)];
  return current;
}
function rebaseProposal(project, draft) {
  const base = readBase(project);
  const artRequests = draft.artRequests.map(({ target, prompt, kind }) => ({ target, prompt, kind }));
  const data = { summary: draft.summary, operations: draft.operations, artRequests };
  const result = materialize(base, draft.kind, data, draft.level, draft.region);
  const conflicts = draft.operations.flatMap((op, i) =>
    isDeepStrictEqual(touched(draft.base, op), touched(base, op))
      ? []
      : ['Changed since generation: ' + result.changes[i]],
  );
  for (const { target } of artRequests) {
    if (!isDeepStrictEqual(draft.base.assets[target], base.assets[target]))
      conflicts.push('The artwork changed since generation: ' + target);
    const key = artTargetKey(target);
    const before = draft.base.queuedArt?.findLast((request) => artTargetKey(request.target) === key);
    const latest = base.queuedArt.findLast((request) => artTargetKey(request.target) === key);
    if (!isDeepStrictEqual(before, latest))
      conflicts.push('The queued art request changed since generation: ' + target);
  }
  return { ...draft, ...result, conflicts };
}
module.exports = { readBase, assertCurrent, generateProposal, materialize, rebaseProposal };
