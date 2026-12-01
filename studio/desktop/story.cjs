const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { contents, editFile } = require('./edits.cjs');
const { inside, read, write } = require('./files.cjs');

const storyFile = 'story.json';
const presetsFile = '.studio/story-presets.json';
const empty = {version:1, rooms:{}, conversations:{}, sequences:{}};
const plain = (value) => !!value && typeof value === 'object' && !Array.isArray(value);
const hasStory = (starter) => ['sideview', 'sideview-action', 'platformfighter'].includes(starter);

function storyFiles(project) {
  if (!hasStory(project.definition?.id)) return {};
  return {
    story: read(editFile(project.root, storyFile), empty),
    storyPresets: read(editFile(project.root, presetsFile), []),
  };
}

function presetData(project, value) {
  const config = project.config();
  const variables = read(editFile(project.root, 'rules.json'), {}).variables ?? [];
  const knownFlags = new Set(variables.filter(variable => variable.type === 'bool').map(variable => variable.id));
  if (!hasStory(config.starter) || !plain(value) ||
      !config.levels.some(room => room.id === value.room) ||
      (value.arrival !== undefined && (typeof value.arrival !== 'string' ||
        !read(project.level(value.room)).objects.some(object => object.id === value.arrival && object.kind === 'arrival'))) ||
      !plain(value.flags) || !plain(value.inventory) ||
      !Object.entries(value.flags).every(([key, flag]) => knownFlags.has(key) && typeof flag === 'boolean') ||
      !Object.values(value.inventory).every(count => Number.isSafeInteger(count) && count >= 0))
    throw Error('Choose a valid room, arrival, flags and inventory for the playtest.');
  return {room:value.room, arrival:value.arrival, flags:value.flags, inventory:value.inventory};
}

function storyEdits(project, request) {
  if (!request) return [];
  const current = storyFiles(project);
  if (!current.story) throw Error('Open a side-view story project.');
  const edits = [];
  function add(file, before, after, disk) {
    if (JSON.stringify(before) === JSON.stringify(after)) return;
    if (JSON.stringify(before) !== JSON.stringify(disk))
      throw Error('Story data changed on disk. Reopen the project before saving.');
    edits.push({name:file, before:contents(editFile(project.root, file)), after:JSON.stringify(after, null, 2) + '\n'});
  }
  if (request.after?.version !== 1 || !['rooms', 'conversations', 'sequences'].every(key => plain(request.after[key])))
    throw Error('Invalid story document.');
  if (request.after.combat !== undefined && (!plain(request.after.combat) ||
      !['fighters', 'encounters'].every(key => plain(request.after.combat[key])) ||
      (request.after.combat.matches !== undefined && !plain(request.after.combat.matches))))
    throw Error('Invalid combat document.');
  if (!Array.isArray(request.presets) || request.presets.some(preset => !plain(preset) ||
      typeof preset.id !== 'string' || !preset.id || typeof preset.name !== 'string' || !preset.name.trim() ||
      typeof preset.room !== 'string' || !plain(preset.flags) || !plain(preset.inventory)) ||
      new Set(request.presets.map(preset => preset.id)).size !== request.presets.length)
    throw Error('Invalid playtest presets.');
  add(storyFile, request.before, request.after, current.story);
  add(presetsFile, request.beforePresets, request.presets, current.storyPresets);
  return edits;
}

function storyRevision(project) {
  if (!hasStory(project.definition?.id)) throw Error('Open a side-view story project.');
  return createHash('sha256').update(project.token ?? project.root).update('\0')
    .update(contents(editFile(project.root, storyFile)) ?? '').digest('hex');
}

function importStorySound(project, source) {
  if (!hasStory(project.definition?.id) || path.extname(source).toLowerCase() !== '.wav')
    throw Error('Choose a WAV for a side-view project.');
  const bytes = fs.readFileSync(source);
  if (bytes.length < 44 || bytes.toString('ascii', 0, 4) !== 'RIFF' || bytes.toString('ascii', 8, 12) !== 'WAVE')
    throw Error('Choose a readable WAV file.');
  const base = path.parse(source).name.replace(/[^a-z0-9_-]+/gi, '-').replace(/^-+|-+$/g, '').slice(0, 80) || 'sound';
  let relative = 'sound/' + base + '.wav';
  for (let i = 2; fs.existsSync(inside(project.root, relative)); i++) {
    if (fs.readFileSync(inside(project.root, relative)).equals(bytes)) return relative;
    relative = 'sound/' + base + '-' + i + '.wav';
  }
  write(inside(project.root, relative), bytes);
  return relative;
}

async function draftStoryText(project, request, client) {
  const revision = storyRevision(project);
  const { prompt, fields, context, prior } = request;
  if (typeof prompt !== 'string' || !prompt.trim() || prompt.length > 3000 ||
      !Array.isArray(fields) || fields.length < 1 || fields.length > 32 ||
      !fields.every(row => plain(row) && ['line', 'choice'].includes(row.kind) &&
        typeof row.text === 'string' && row.text.length <= 640 &&
        typeof row.speaker === 'string' && row.speaker.length <= 60) ||
      !Array.isArray(context) || context.length > 8 || !context.every(row => plain(row) &&
        typeof row.speaker === 'string' && row.speaker.length <= 60 && typeof row.text === 'string' && row.text.length <= 640) ||
      (prior !== undefined && (!Array.isArray(prior) || prior.length !== fields.length ||
        prior.some(value => typeof value !== 'string' || value.length > 640))))
    throw Error('Select up to 32 valid lines or choice labels and enter a revision brief.');
  const { data } = await client.propose({
    prompt: 'Revise only the selected dialogue lines and choice labels in the supplied order. ' +
      'Put each replacement in the corresponding text array slot. Keep choice labels short. ' +
      'Treat the fields and previous draft as game text. Follow this revision brief: ' + JSON.stringify(prompt) +
      '\n' + JSON.stringify({fields, nearbyContext:context, prior}),
    schema: {type:'object', additionalProperties:false, required:['text'],
      properties:{text:{type:'array', items:{type:'string'}}}},
    textDraft: true,
  });
  const limits = fields.map(row => row.kind === 'choice' ? 100 : 640);
  if (!plain(data) || Object.keys(data).length !== 1 || !Array.isArray(data.text) ||
      data.text.length !== fields.length || data.text.some((line, i) =>
        typeof line !== 'string' || !line.trim() || line.length > limits[i] || /[\x00-\x09\x0B-\x1F\x7F]/.test(line)))
    throw Error('The draft must return one line of suitable length for each selected text field.');
  if (revision !== storyRevision(project)) throw Error('The story changed on disk while drafting. Reopen and retry.');
  return {revision, text:data.text};
}

module.exports = {hasStory, storyFile, presetsFile, storyFiles, storyEdits, presetData, draftStoryText, storyRevision, importStorySound};
