// The model describes game edits; only the local materializer creates scene JSON.
const text = { type: 'string' },
  number = { type: 'number' },
  integer = { type: 'integer' };
const list = (items) => ({ type: 'array', items });
const choice = (...values) => ({ type: 'string', enum: values });
const record = (properties) => ({
  type: 'object',
  properties,
  required: Object.keys(properties),
  additionalProperties: false,
});
const operation = (type, properties) => record({ type: choice(type), ...properties });
const room = { room: text };
const location = { ...room, id: text, x: number, y: number };
const dimension = { width: number, height: number };
const frame = record({ x: integer, y: integer, width: integer, height: integer, seconds: number });

function proposalSchema(kind, starter, movementKeys, {compactPoints = false} = {}) {
  const platformer = starter === 'bellhop';
  const ops = {
    title: operation('title', { name: text }),
    room: operation('room', { ...room, name: text, copyFrom: text }),
    expandRoom: operation('expandRoom', { ...room, width: integer, height: integer }),
    paint: operation('paint', {
      ...room,
      layer: text,
      column: integer,
      row: integer,
      columns: integer,
      rows: integer,
      tile: integer,
    }),
    marker: operation('marker', {
      ...location,
      kind: choice(
        ...(platformer
          ? ['spawn', 'arrival', 'chime', 'checkpoint', 'goal']
          : ['spawn', 'arrival', 'pickup','checkpoint','goal']),
      ),
    }),
    area: operation('area', {
      ...location,
      ...dimension,
      kind: choice('solid','hazard','zone','switch','plate',...(platformer ? ['oneway'] : [])),
    }),
    lift: operation('lift', { ...location, ...dimension, travelX: number, travelY: number, speed: number }),
    beetle: operation('beetle', { ...location, range: number, speed: number }),
    door: operation('door', { ...location, ...dimension, targetLevel: text, targetArrival: text }),
    ruleEntry: operation('ruleEntry',{section:choice('rules','variables','groups','scenarios'), id:text,json:text}),
    removeRuleEntry: operation('removeRuleEntry',{section:choice('rules','variables','groups','scenarios'), id:text}),
    rulePosition: operation('rulePosition',{id:text,index:integer}),
    doorInitial: operation('doorInitial',{...room,id:text,unlocked:{type:'boolean'}}),
    remove: operation('remove', { ...room, id: text }),
    sprite: operation('sprite', { ...location, texture: text }),
    scenery: operation('scenery', {
      ...location, width: integer, height: integer, layer: integer,
      shapes: { ...list(record({
        fill: text,
        points: compactPoints ? text : { ...list(record({ x: integer, y: integer })), minItems: 3, maxItems: 32 },
      })), minItems: 1, maxItems: 16 },
    }),
    preset: operation('preset', {
      name: text,
      settings: list(record({ field: choice(...movementKeys), value: number })),
    }),
    clip: operation('clip', {
      ...room,
      sprite: text,
      name: text,
      loop: { type: 'boolean' },
      frames: list(frame),
    }),
  };
  const objectOps = ['marker', 'area', 'sprite', 'remove', ...(platformer ? ['lift', 'beetle'] : [])];
  const ruleOps = ['ruleEntry','removeRuleEntry','rulePosition','doorInitial'];
  const groups = {
    idea: ['title', 'room', 'expandRoom', 'paint', 'scenery', ...objectOps, 'door', 'preset', 'clip', ...ruleOps],
    rules: [...ruleOps, 'area','marker','door'],
    room: ['room', 'expandRoom', 'paint', 'scenery', ...objectOps, 'door', 'clip'],
    tiles: ['paint'],
    objects: objectOps,
    doors: ['door', 'marker'],
    movement: ['preset'],
    clips: ['clip'],
  };
  if (!Object.hasOwn(groups, kind)) throw Error('Choose a supported generation action.');
  const variants = groups[kind].map((k) => ops[k]);
  return record({
    summary: text,
    operations: {
      ...list(variants.length === 1 ? variants[0] : { anyOf: variants }),
      minItems: 1,
      maxItems: kind === 'room' ? 512 : 96,
    },
    artRequests: {
      ...list(record({
        target: text,
        prompt: text,
        kind: choice('sprite', 'sprite sheet', 'tileset', 'background', 'interface'),
      })),
      maxItems: 12,
    },
  });
}

// Keep editable polygons in their original numeric form locally. SVG point lists are shorter on the wire.
function mapSceneryPoints(operations, convert) {
  if (!Array.isArray(operations)) return operations;
  return operations.map(op => op?.type === 'scenery' && Array.isArray(op.shapes)
    ? {...op, shapes: op.shapes.map(shape => shape && Object.hasOwn(shape, 'points')
      ? {...shape, points: convert(shape.points)} : shape)}
    : op);
}
function expandPoints(points) {
  if (typeof points !== 'string') return points;
  if (points.length > 4096 || !/^\d{1,4},\d{1,4}(?:\s+\d{1,4},\d{1,4}){2,31}$/.test(points.trim()))
    throw Error('Scenery points need 3–32 integer x,y pairs separated by spaces.');
  return points.trim().split(/\s+/).map(pair => {
    const [x,y] = pair.split(',').map(Number);
    return {x,y};
  });
}
function compactPoints(points) {
  if (!Array.isArray(points) || !points.every(p => Number.isInteger(p?.x) && Number.isInteger(p?.y))) return points;
  return points.map(({x,y}) => x + ',' + y).join(' ');
}

function checkSchema(s, v, key = 'proposal') {
  const invalid = () => {
    throw Error('Invalid ' + key + '.');
  };
  if (s.anyOf) {
    const variant = s.anyOf.find((item) => item.properties.type.enum.includes(v?.type));
    if (!variant) invalid();
    checkSchema(variant, v, key);
  } else if (s.type === 'object') {
    if (!v || typeof v !== 'object' || Array.isArray(v)) invalid();
    if (Object.keys(v).some((k) => !Object.hasOwn(s.properties, k))) invalid();
    for (const [k, member] of Object.entries(s.properties)) checkSchema(member, v[k], key + '.' + k);
  } else if (s.type === 'array') {
    if (!Array.isArray(v)) invalid();
    if (key === 'proposal.operations' && v.length < s.minItems)
      throw Error('The generator returned no edits. Include at least one concrete change to the project.');
    if (key === 'proposal.operations' && v.length > s.maxItems)
      throw Error(`The generator returned ${v.length} edits. This proposal supports up to ${s.maxItems}.`);
    if (key === 'proposal.artRequests' && v.length > s.maxItems)
      throw Error(`The generator requested ${v.length} textures. A proposal can request up to ${s.maxItems}.`);
    if (v.length < (s.minItems ?? 0) || v.length > (s.maxItems ?? 512)) invalid();
    v.forEach((item, i) => checkSchema(s.items, item, key + '[' + i + ']'));
  } else if (s.type === 'string') {
    if (typeof v !== 'string' || !v.trim() || v.length > 4096 || (s.enum && !s.enum.includes(v))) invalid();
  } else if (s.type === 'boolean') {
    if (typeof v !== 'boolean') invalid();
  } else if (!Number.isFinite(v) || (s.type === 'integer' && !Number.isInteger(v))) invalid();
}
module.exports = { proposalSchema, checkSchema, mapSceneryPoints, expandPoints, compactPoints };
