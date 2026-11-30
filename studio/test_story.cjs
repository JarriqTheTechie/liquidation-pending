const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { draftStoryText, importStorySound, storyEdits, storyFiles, storyRevision } = require('./desktop/story.cjs');

const story = {version:1, rooms:{}, conversations:{}, sequences:{}};
const request = {
  prompt:'Make the line shorter.',
  fields:[{kind:'line', speaker:'Mara', text:'The boat is coming empty.'}],
  context:[{speaker:'Mara', text:'Wait by the tree.'}],
};

function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'liquidation-story-'));
  t.after(() => fs.rmSync(root, {recursive:true, force:true}));
  const file = path.join(root, 'story.json');
  fs.writeFileSync(file, JSON.stringify(story));
  return {project:{root, token:'original', definition:{id:'sideview'}}, file};
}

test('story AI proposes text in order with limited context', async t => {
  const {project, file} = fixture(t);
  const result = await draftStoryText(project, request, {propose: async packet => {
    assert.equal(packet.textDraft, true);
    assert.match(packet.prompt, /Wait by the tree/);
    assert.deepEqual(packet.schema.required, ['text']);
    return {data:{text:['The boat is empty.']}};
  }});
  assert.deepEqual(result.text, ['The boat is empty.']);
  assert.equal(result.revision, storyRevision(project));
  assert.notEqual(result.revision, storyRevision({...project,token:'reopened'}));
  assert.equal(fs.readFileSync(file, 'utf8'), JSON.stringify(story));
});

test('story AI rejects added fields, rows, and cancelled requests', async t => {
  const {project, file} = fixture(t);
  for (const data of [
    {text:['A line.'], edges:[]},
    {text:['First line.', 'Second line.']},
    {text:['']},
  ]) {
    await assert.rejects(draftStoryText(project, request, {propose:async () => ({data})}), /one line/);
  }
  await assert.rejects(draftStoryText(project, request, {propose:async () => {throw Error('Generation cancelled.');}}), /cancelled/);
  assert.equal(fs.readFileSync(file, 'utf8'), JSON.stringify(story));
});

test('a draft or save detects a newer story on disk', async t => {
  const {project, file} = fixture(t);
  const saved = storyFiles(project);
  await assert.rejects(draftStoryText(project, request, {propose:async () => {
    fs.writeFileSync(file, JSON.stringify({...story,rooms:{deck:{jump:true}}}));
    return {data:{text:['A shorter line.']}};
  }}), /changed on disk/);
  const after = {...saved.story, rooms:{hall:{jump:false}}};
  assert.throws(() => storyEdits(project, {before:saved.story,after,beforePresets:[],presets:[]}), /changed on disk/);
});

test('import a WAV into the project and reuse the imported file', t => {
  const {project} = fixture(t);
  const source = path.join(__dirname, '..', 'engine', 'example', 'sideview', 'sound', 'harbor-bell.wav');
  const file = importStorySound(project, source);
  assert.equal(file, 'sound/harbor-bell.wav');
  assert.equal(importStorySound(project, source), file);
  assert.deepEqual(fs.readFileSync(path.join(project.root,file)), fs.readFileSync(source));
});
