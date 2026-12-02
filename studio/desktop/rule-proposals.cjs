const { isDeepStrictEqual } = require('node:util');
const { empty, expectationChanges } = require('./rule-files.cjs');

function authorRules(base) {
  const rules = structuredClone(base.rules ?? empty());
  const scenarios = structuredClone(base.scenarios ?? []);
  const section = (name) => (name === 'scenarios' ? scenarios : rules[name]);

  function apply(op) {
    if (op.type === 'doorInitial') {
      const ref = op.room + '/' + op.id;
      rules.initial ??= {};
      rules.initial.doors ??= {};
      rules.initial.doors[ref] = op.unlocked;
      return 'Start ' + ref + (op.unlocked ? ' unlocked' : ' locked');
    }
    if (!['ruleEntry', 'removeRuleEntry', 'rulePosition'].includes(op.type)) return null;
    const rows = section(op.type === 'rulePosition' ? 'rules' : op.section);
    if (!Array.isArray(rows)) throw Error('Unknown rule section.');
    const index = rows.findIndex((r) => r.id === op.id);
    if (op.type === 'rulePosition') {
      if (index < 0 || op.index < 0 || op.index >= rows.length) throw Error('Unknown rule position.');
      rows.splice(op.index, 0, rows.splice(index, 1)[0]);
      return 'Move ' + op.id + ' to row ' + (op.index + 1);
    }
    if (op.type === 'removeRuleEntry') {
      if (index < 0) throw Error('Unknown ' + op.section + ' entry ' + op.id);
      rows.splice(index, 1);
      return 'Remove ' + op.section + ' / ' + op.id;
    }
    const value = JSON.parse(op.json);
    if (!value || typeof value !== 'object' || Array.isArray(value) || value.id !== op.id)
      throw Error('Rule entries must contain the matching ID.');
    if (index < 0) rows.push(value);
    else rows[index] = value;
    return (index < 0 ? 'Add ' : 'Revise ') + op.section + ' / ' + (value.name || value.id);
  }
  return { rules, scenarios, apply };
}

function changedRuleValues(base, after) {
  return (
    !isDeepStrictEqual(base.rules ?? empty(), after.rules) ||
    !isDeepStrictEqual(base.scenarios ?? [], after.scenarios)
  );
}

function touchedRule(base, op) {
  if (op.type === 'doorInitial')
    return [
      base.rules?.initial?.doors?.[op.room + '/' + op.id],
      base.documents[op.room]?.objects.find((o) => o.id === op.id),
    ];
  if (op.type === 'rulePosition') return base.rules?.rules.map((r) => r.id);
  const rows = op.section === 'scenarios' ? base.scenarios : base.rules?.[op.section];
  const current = rows?.find((r) => r.id === op.id);
  if (op.type !== 'ruleEntry') return current;
  const references = new Map();
  const trackObject = (ref) => {
    if (typeof ref !== 'string' || !ref.includes('/')) return;
    const [room, id] = ref.split('/');
    const doc = base.documents[room];
    references.set(
      ref,
      doc?.objects.find((o) => o.id === id) ?? doc?.world2d?.entities.find((e) => e.name === id)
      ?? mechanicsObjects(doc).find((row) => row.id === id),
    );
  };
  const trackVariable = (key) =>
    references.set(
      'variable:' + key,
      base.rules?.variables?.find((v) => v.id === key),
    );
  function visit(node) {
    if (!node || typeof node !== 'object') return;
    if (Array.isArray(node)) {
      node.forEach(visit);
      return;
    }
    trackObject(node.source);
    if (Array.isArray(node.sources)) node.sources.forEach(trackObject);
    if (['door', 'enabled', 'switch'].includes(node.kind)) trackObject(node.key);
    if (node.kind === 'variable') trackVariable(node.key);
    if (/^(door|object|switch|clip)\./.test(node.type)) trackObject(node.target);
    if (/^(variable|flag)\./.test(node.type)) trackVariable(node.target);
    Object.values(node).forEach(visit);
  }
  visit(JSON.parse(op.json));
  return [current, [...references], base.rules?.capabilities, base.rules?.hooks, base.rules?.persistence];
}

function mechanicsObjects(doc) {
  const mechanics=doc?.mechanics;
  return [
    ['enemy', mechanics?.enemies], ['prop', mechanics?.props], ['room-object', mechanics?.objects],
    ['socket', mechanics?.sockets], ['surface', mechanics?.surfaces], ['feature', mechanics?.features],
    ['power-up', mechanics?.player?.powerUps], ['stage', mechanics?.stages],
  ].flatMap(([kind, rows]) => (rows ?? []).map(row => ({ ...row, kind: row.kind ?? kind })));
}

function ruleContext(base, catalog, actions) {
  return {
    rules: base.rules,
    scenarios: base.scenarios,
    rooms: Object.fromEntries(
      Object.entries(base.documents).map(([id, doc]) => [
        id,
        [...doc.objects.map((o) => ({ id: o.id, kind: o.kind, tags: o.tags })),
          ...mechanicsObjects(doc).map(({id, kind}) => ({id, kind}))],
      ]),
    ),
    events: (catalog ?? []).filter((e) => e.available).map((e) => [e.id, e.payload]),
    actions: (actions ?? []).map((a) => [a.id, a.target, a.value]),
  };
}

const guidance = [
  'A ruleEntry contains section, id and json, a string encoding one native JSON record with the same id. Use only listed events and actions.',
  'Rule records are {id,name,enabled,policy:"every"|"visit"|"run",when:{event,source?,sources?,filters?},if?,then:[actions],else:[]}. Source/target refs use room/object. Omit optional keys instead of null.',
  'Use expression operands {kind:"literal",value:3}, {kind:"collected",sources:["room/object"]}, {kind:"variable"|"inventory"|"door"|"field"|"timer"|"objective",key:"..."} in {op:"eq"|"ne"|"gte"|"gt"|"lt"|"lte",left,right}; combine with {op:"all"|"any"|"not",conditions:[...]}. Actions use {type,target?,value?}.',
  'Declare a variable as {id,name,type:"bool"|"int"|"number"|"string",scope:"project"|"room",default:<matching value>}. Set it with {type:"variable.set",target:<variable id>,value:<typed literal>}.',
  'A doorInitial operation sets initial access. An example rule uses pickup.collected, a distinct collected count, and door.unlock. Use an interaction.denied rule for a locked-door hint. Preserve stable IDs and unrelated rules.',
  'Scenarios have {id,name,room,given:{},when:[{event,source?,room?,data?}|{ticks:N}],then:[condition,...]}. Keep existing assertions unless the user explicitly asks to change them. Include a passing case and a non-firing case for a new mechanic.',
].join('\n');

module.exports = { authorRules, changedRuleValues, expectationChanges, guidance, ruleContext, touchedRule };
