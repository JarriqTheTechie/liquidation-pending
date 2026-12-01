const { createHash } = require('node:crypto');
const { contents, editFile } = require('./edits.cjs');
const { ruleFile, scenarioFile } = require('./rule-files.cjs');
const { hasStory, storyFile, presetsFile } = require('./story.cjs');

const encode = (data) => JSON.stringify(data, null, 2) + '\n';

function roomReference(value, room, path, field = '') {
  if (typeof value === 'string') {
    if (['comment', 'description', 'id', 'name', 'text', 'label'].includes(field)) return;
    if (value.startsWith(room + '/') ||
      (value === room && ['room', 'enterRoom', 'target', 'targetLevel'].includes(field))) return path;
    return;
  }
  if (!value || typeof value !== 'object') return;
  for (const [key, entry] of Object.entries(value)) {
    const at = Array.isArray(value) ? path + '[' + key + ']' : path + '.' + key;
    if (key.startsWith(room + '/')) return at;
    const reference = roomReference(entry, room, at, Array.isArray(value) ? field : key);
    if (reference) return reference;
  }
}

function inspectRoomDeletion(project, id) {
  const config = project.config();
  const index = config.levels.findIndex(row => row.id === id);
  if (index < 0) return { missing: true };
  const row = config.levels[index];
  const files = new Map();
  const getContents = name => {
    if (!files.has(name)) files.set(name, contents(editFile(project.root, name)));
    return files.get(name);
  };
  const game = JSON.parse(getContents('game.json'));
  getContents('project.toml');
  const blockers = [];
  if (config.levels.length === 1) {
    blockers.push({ kind: 'only', label: 'This project needs at least one room.' });
  } else if (config.startLevel === id) {
    blockers.push({ kind: 'start', label: 'Campaign starting room' });
  }

  let room;
  for (const level of config.levels) {
    const data = JSON.parse(getContents(level.path));
    if (level.id === id) {
      room = data;
      continue;
    }
    for (const object of data.objects ?? []) {
      if (object.kind === 'door' && object.targetLevel === id) blockers.push({
        kind: 'door', id: object.id, room: level.id, label: (data.name || level.id) + ' · Door ' + object.id,
      });
    }
  }

  const sheet = config.rules ? JSON.parse(getContents(ruleFile)) : null;
  for (const [i, rule] of (sheet?.rules ?? []).entries()) {
    const path = roomReference(rule, id, 'rules[' + i + ']');
    if (path) blockers.push({
      kind: 'rule', id: rule.id, path, label: 'Rule · ' + (rule.name || rule.id),
    });
  }
  for (const field of ['initial', 'aliases']) {
    const path = roomReference(sheet?.[field], id, field);
    if (path) blockers.push({
      kind: 'rules-state', path, label: field === 'initial' ? 'Rule starting state' : 'Rule object aliases (rules.json)',
    });
  }
  for (const [i, scenario] of (JSON.parse(getContents(scenarioFile)) ?? []).entries()) {
    const path = roomReference(scenario, id, 'scenarios[' + i + ']');
    if (path) blockers.push({
      kind: 'scenario', id: scenario.id, path, label: 'Scenario · ' + (scenario.name || scenario.id),
    });
  }

  const changes = [{ name: 'game.json', before: getContents('game.json'),
    after: encode({ ...game, levels: game.levels.filter(level => level.id !== id) }) }];
  if (hasStory(config.starter)) {
    const story = JSON.parse(getContents(storyFile));
    for (const [encounterId, encounter] of Object.entries(story?.combat?.encounters ?? {})) {
      if (encounter.room === id) blockers.push({
        kind: 'encounter', id: encounterId, label: 'Encounter · ' + (encounter.name || encounterId),
      });
    }
    for (const preset of JSON.parse(getContents(presetsFile)) ?? []) {
      if (preset.room === id) blockers.push({ kind: 'preset', id: preset.id, label: 'Playtest preset · ' + (preset.name || preset.id) });
    }
    if (story?.rooms && Object.hasOwn(story.rooms, id)) {
      delete story.rooms[id];
      changes.push({ name: storyFile, before: getContents(storyFile), after: encode(story) });
    }
  }
  changes.push({ name: row.path, before: getContents(row.path), after: null });

  const fingerprint = createHash('sha256').update(JSON.stringify([...files])).digest('hex');
  const next = (config.levels[index + 1] ?? config.levels[index - 1])?.id;
  return { review: { room: id, name: room.name || id, fingerprint, blockers }, changes, next };
}

async function deleteRoom(project, authoring, request, isOpen) {
  const prepared = inspectRoomDeletion(project, request.room);
  if (prepared.missing) return { missing: true };
  if (prepared.review.blockers.length || prepared.review.fingerprint !== request.fingerprint) {
    return { review: prepared.review };
  }
  const stillCurrent = () => {
    if (!isOpen()) throw Error('The project changed. Open the room again before deleting it.');
    const current = inspectRoomDeletion(project, request.room);
    if (current.missing || current.review.fingerprint !== prepared.review.fingerprint) {
      const error = new Error('The project changed. Review the room references again.');
      error.roomDeletionChanged = true;
      throw error;
    }
  };
  try {
    return await authoring.commitEdit(project, prepared.changes, prepared.next, stillCurrent,
      { undoLevel: request.room, redoLevel: prepared.next });
  } catch (error) {
    if (!isOpen()) throw error;
    const current = inspectRoomDeletion(project, request.room);
    if (error.roomDeletionChanged || current.missing || current.review.fingerprint !== prepared.review.fingerprint) {
      return current.missing ? { missing: true } : { review: current.review };
    }
    throw error;
  }
}

module.exports = { inspectRoomDeletion, deleteRoom };
