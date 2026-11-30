const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { create } = require('./desktop/project.cjs');
const { read } = require('./desktop/files.cjs');

const examples = path.resolve(__dirname, '../engine/example');

test('each genre creates a blank room and still offers its gameplay example', t => {
  const temp = fs.realpathSync(os.tmpdir());
  const parent = fs.mkdtempSync(path.join(temp, 'liquidation-blank-'));
  t.after(() => {
    if (path.dirname(fs.realpathSync(parent)) === temp) fs.rmSync(parent, {recursive: true, force: true});
  });
  for (const [starter, profile, kinds] of [
    ['bellhop', 'pixel-art', ['spawn', 'solid', 'goal']],
    ['depot', 'hand-painted', ['spawn']],
    ['sideview', 'vector', ['spawn', 'solid']],
    ['sideview-action', 'vector', ['spawn', 'solid', 'arrival']],
    ['platformfighter', 'pixel-art', ['spawn', 'solid', 'arrival']],
    ['adventure', 'vector', null],
  ]) {
    const template = path.join(examples, starter.replaceAll('-', '_'));
    const original = read(path.join(template, 'game.json'));
    const blank = create(template, parent, starter + ' blank', profile, 'blank');
    const config = read(path.join(blank, 'game.json'));
    assert.equal(config.starter, starter);
    assert.equal(config.artProfile, profile);
    assert.equal(config.blank, true);
    const example = create(template, parent, starter + ' example', profile);
    const sampleConfig = read(path.join(example, 'game.json'));
    assert.deepEqual(sampleConfig.levels, original.levels);
    assert.deepEqual(read(path.join(template, 'game.json')), original);
    if (starter === 'adventure') {
      const campaign = read(path.join(blank, config.adventure));
      assert.equal(campaign.districts.length, 1);
      assert.deepEqual(campaign.missions, []);
      assert(read(path.join(example, config.adventure)).missions.length > 0);
      assert.notEqual(config.saveId, sampleConfig.saveId);
      assert(!fs.existsSync(path.join(example, '.blank')));
      continue;
    }
    assert.equal(config.startLevel, 'room');
    assert.deepEqual(config.levels, [{id: 'room', path: 'levels/room.json'}]);
    assert.deepEqual(fs.readdirSync(path.join(blank, 'levels')), ['room.json']);
    const room = read(path.join(blank, config.levels[0].path));
    assert.deepEqual(room.objects.map(object => object.kind), kinds);
    const actor = room.world2d.entities[0];
    assert(actor.clips.idle && actor.clips.walk);
    assert.equal(fs.existsSync(path.join(blank, actor.texture)), true);
    assert.deepEqual(room.world2d.transforms[actor.transform].position,
      {x: room.objects[0].x, y: room.objects[0].y});

    if (starter === 'sideview') {
      const floor = room.objects.find(object => object.kind === 'solid');
      assert.equal(floor.y - room.objects[0].y, 24);
      const art = room.world2d.entities.find(entity => entity.name === 'floor-art');
      assert.equal(room.world2d.transforms[art.transform].position.y, floor.y);
      assert.equal(art.size.x, floor.width);
      const story = read(path.join(blank, 'story.json'));
      assert.deepEqual(story.rooms, {room: {camera: {mode: 'follow'}}});
      assert.deepEqual(story.conversations, {});
      assert.deepEqual(story.sequences, {});
      const rules = read(path.join(blank, config.rules));
      assert.deepEqual(rules.rules, []);
      assert(rules.capabilities.includes('adventure'));
    }

    if (['platformfighter', 'sideview-action'].includes(starter)) {
      const story = read(path.join(blank, 'story.json'));
      assert.equal(story.combat.encounters['first-fight'].room, room.id);
      assert.equal(story.combat.encounters['first-fight'].rivalSpawn, 'rival-start');
      if (starter === 'platformfighter') {
        assert.deepEqual(Object.keys(story.combat.matches), ['solo', 'local', 'training']);
      } else {
        assert.equal(story.rooms.room.interactions[0].sequence, 'first-fight');
        assert.deepEqual(story.sequences['first-fight'], [{kind: 'battle', target: 'first-fight'}]);
      }
    }
  }
  for (const mode of ['example', 'blank']) {
    const template = path.join(examples, 'grounded_fighter');
    const target = create(template, parent, 'grounded ' + mode, 'hand-painted', mode);
    const config = read(path.join(target, 'game.json'));
    const story = read(path.join(target, 'story.json'));
    assert.equal(config.starter, 'platformfighter');
    assert.equal(config.fighterRules, 'grounded');
    assert.equal(Boolean(config.blank), mode === 'blank');
    assert.equal(Object.values(story.combat.encounters)[0].style, 'grounded');
    assert.equal(story.combat.matches.solo.roundsToWin, 2);
    assert.equal(story.combat.matches.training.mode, 'training');
  }
});
