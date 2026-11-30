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

function proposalSchema(kind, starter, movementKeys) {
  const platformer = starter === 'bellhop';
  const ops = {
    title: operation('title', { name: text }),
    room: operation('room', { ...room, name: text, copyFrom: text }),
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
    idea: ['title', 'room', 'paint', ...objectOps, 'door', 'preset', 'clip', ...ruleOps],
    rules: [...ruleOps, 'area','marker','door'],
    room: ['room', 'paint', ...objectOps, 'door', 'clip'],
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
    operations: list(variants.length === 1 ? variants[0] : { anyOf: variants }),
    artRequests: list(
      record({
        target: text,
        prompt: text,
        kind: choice('sprite', 'sprite sheet', 'tileset', 'background', 'interface'),
      }),
    ),
  });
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
    if (!Array.isArray(v) || v.length > 512) invalid();
    v.forEach((item, i) => checkSchema(s.items, item, key + '[' + i + ']'));
  } else if (s.type === 'string') {
    if (typeof v !== 'string' || !v.trim() || v.length > 4096 || (s.enum && !s.enum.includes(v))) invalid();
  } else if (s.type === 'boolean') {
    if (typeof v !== 'boolean') invalid();
  } else if (!Number.isFinite(v) || (s.type === 'integer' && !Number.isInteger(v))) invalid();
}
module.exports = { proposalSchema, checkSchema };
