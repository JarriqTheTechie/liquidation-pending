// Refactor object references as one project edit. Display strings, literal
// comparisons, names, and messages can legitimately contain the old path.
function refactorObject(snapshot, { room, id, newId, remove, replacement }, catalog = [], actions = []) {
  const documents = structuredClone(snapshot.documents);
  const rules = structuredClone(snapshot.rules),
    scenarios = structuredClone(snapshot.scenarios);
  const doc = Object.hasOwn(documents, room) ? documents[room] : null;
  const object = doc?.objects.find((o) => o.id === id);
  if (!object) throw Error('Choose an existing object.');
  if (
    !remove &&
    (typeof newId !== 'string' ||
      !newId.trim() ||
      /[\/\\\x00-\x1f]/.test(newId) ||
      doc.objects.some((o) => o.id === newId))
  )
    throw Error('Choose an unused object ID in this room.');
  const oldRef = room + '/' + id,
    next = remove ? replacement : room + '/' + newId;
  if (remove && replacement) {
    const other = Object.entries(documents).flatMap(([r, level]) =>
      level.objects.filter((o) => r + '/' + o.id === replacement),
    );
    if (replacement === oldRef || other.length !== 1 || other[0].kind !== object.kind)
      throw Error('Choose another object of the same kind.');
  }
  const information = new Map(catalog.map((e) => [e.id, e]));
  const objectActions = new Set(actions.filter((a) => a.target === 'object').map((a) => a.id));
  const change = (value) => {
    if (value !== oldRef) return value;
    if (!next) throw Error('This object is referenced. Choose a replacement before deleting it.');
    return next;
  };
  function keys(table) {
    if (!table || typeof table !== 'object' || !Object.hasOwn(table, oldRef)) return;
    const dest = change(oldRef);
    if (Object.hasOwn(table, dest) && table[dest] !== table[oldRef])
      throw Error('These objects have different initial or scenario values.');
    table[dest] = table[oldRef];
    delete table[oldRef];
  }
  function condition(node) {
    if (!node || typeof node !== 'object') return;
    if (Array.isArray(node.conditions)) node.conditions.forEach(condition);
    for (const operand of [node.left, node.right]) {
      if (!operand) continue;
      if (['enabled', 'door', 'inside', 'switch', 'collected'].includes(operand.kind) && operand.key)
        operand.key = change(operand.key);
      if (Array.isArray(operand.sources)) operand.sources = [...new Set(operand.sources.map(change))];
    }
  }
  function event(row) {
    if (!row || typeof row !== 'object') return;
    if (row.source) row.source = change(row.source);
    if (Array.isArray(row.sources)) row.sources = [...new Set(row.sources.map(change))];
    const fields = information.get(row.event)?.payload ?? {};
    for (const obj of [row.filters, row.data]) {
      if (!obj) continue;
      for (const [field, type] of Object.entries(fields))
        if (type === 'object' && field in obj) obj[field] = change(obj[field]);
    }
  }
  function state(s) {
    if (!s) return;
    for (const table of ['doors', 'enabled', 'visible', 'switches', 'objects', 'tags', 'zones'])
      keys(s[table]);
    if (Array.isArray(s.collected)) s.collected = [...new Set(s.collected.map(change))];
  }
  state(rules.initial);
  for (const rule of rules.rules) {
    event(rule.when);
    condition(rule.if);
    for (const act of [...(rule.then ?? []), ...(rule.else ?? [])]) {
      if (objectActions.has(act.type) || /^(door|object|hazard|switch|clip)\./.test(act.type))
        act.target = change(act.target);
      if (act.type === 'custom.call' || act.type === 'event.emit') {
        const fields =
          act.type === 'event.emit'
            ? (information.get(act.target)?.payload ?? {})
            : (rules.hooks?.find((h) => h.kind === 'action' && h.id === act.target)?.payload ?? {});
        for (const [k, t] of Object.entries(fields))
          if (t === 'object' && act.data && k in act.data) act.data[k] = change(act.data[k]);
      }
    }
  }
  for (const s of scenarios) {
    state(s.given);
    (s.when ?? []).forEach(event);
    (s.then ?? []).forEach(condition);
  }
  if (object.kind === 'arrival') {
    for (const level of Object.values(documents))
      for (const door of level.objects) {
        if (door.kind === 'door' && door.targetLevel === room && door.targetArrival === id) {
          const target = change(oldRef),
            targetRoom =
              Object.keys(documents).find(
                (r) =>
                  target.startsWith(r + '/') && documents[r].objects.some((o) => r + '/' + o.id === target),
              ) ?? room;
          door.targetLevel = targetRoom;
          door.targetArrival = target.slice(targetRoom.length + 1);
        }
      }
  }
  for (const [from, to] of Object.entries(rules.aliases ?? {}))
    if (to === oldRef) {
      if (next) rules.aliases[from] = next;
      else delete rules.aliases[from];
    }
  if (!remove) {
    object.id = newId;
  } else doc.objects = doc.objects.filter((o) => o !== object);
  if (snapshot.config.rules && next) {
    rules.aliases ??= {};
    delete rules.aliases[next];
    rules.aliases[oldRef] = next;
  }
  return { documents, rules, scenarios };
}
module.exports = { refactorObject };
