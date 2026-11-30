const fs = require('node:fs');
const path = require('node:path');
const { inside, json, read, write } = require('./files.cjs');
const { empty, ruleFile } = require('./rule-files.cjs');
const { hasStory } = require('./story.cjs');

const engineFiles = {
  bellhop: [
    'main.py', 'campaign.py', 'game.py', 'presentation.py',
    'sound/checkpoint.wav', 'sound/finish.wav', 'sound/jump.wav', 'sound/pickup.wav', 'sound/respawn.wav',
  ],
  depot: ['main.py', 'art/crate.png'],
  sideview: ['main.py'],
  'sideview-action': ['main.py'],
  platformfighter: ['main.py'],
};

function blankRoom(starter, player, grounded) {
  const width = 640, height = 360, floorTop = height - 32;
  const position = {x: 84, y: starter === 'depot' ? height / 2 : floorTop - (grounded ? 35 : hasStory(starter) ? 24 : 16)};
  const objects = [{id: 'spawn', kind: 'spawn', ...position}];
  const world2d = {transforms: [{position}], entities: [{...player, transform: 0}]};
  if (starter !== 'depot') {
    objects.push({id: 'floor', kind: 'solid', x: 0, y: floorTop, width, height: height - floorTop});
  }
  if (starter === 'bellhop') {
    objects.push({id: 'goal', kind: 'goal', x: width - 48, y: floorTop});
  } else {
    const surfaceTop = starter === 'depot' ? 0 : floorTop;
    world2d.transforms.push({position: {x: 0, y: surfaceTop}});
    world2d.entities.push({
      kind: 'sprite', name: 'floor-art', transform: 1, texture: 'art/starter-surface.svg',
      size: {x: width, y: height - surfaceTop}, pivot: {x: 0, y: 0}, layer: -1,
    });
  }
  return {version: 14, asset_root: '..', id: 'room', name: 'Room 1', width, height, objects, world2d};
}

function firstBattle(template, config) {
  const {combat} = read(inside(template, 'story.json'));
  const encounter = Object.values(combat.encounters)[0];
  const scene = read(inside(template, config.levels.find(level => level.id === encounter.room).path));
  return [combat.fighters[encounter.player].entity || 'player', combat.fighters[encounter.rival].entity]
    .map(name => scene.world2d.entities.find(entity => entity.name === name && entity.kind === 'sprite'));
}

function addBattle(room, story, rival, isFighter, grounded) {
  const position = {x: 244, y: room.objects[0].y};
  room.objects.push({id: 'rival-start', kind: 'arrival', ...position});
  const transform = room.world2d.transforms.push({position}) - 1;
  room.world2d.entities.push({...rival, transform});
  const fighter = {moves: {strike: {damage: 14}}, combo: ['strike'], air: 'strike'};
  if (grounded) {
    fighter.moves = {
      strike: {damage: 14, cancels: {heavy: 'launcher'}},
      launcher: {damage: 18, launchY: 245, guardLevel: 'high'},
      sweep: {damage: 9, guardLevel: 'low'},
      throw: {kind: 'throw', damage: 14, reach: 34},
    };
    Object.assign(fighter, {heavy: 'launcher', low: 'sweep', throw: 'throw'});
  }
  story.combat = {
    fighters: {player: {...fighter, entity: 'player'}, rival: {...fighter, entity: rival.name}},
    encounters: {'first-fight': {name: 'First fight', room: room.id, player: 'player', rival: 'rival',
      rivalSpawn: 'rival-start', ...(grounded ? {style: 'grounded'} : {})}},
  };
  if (isFighter) {
    story.combat.matches = {
      solo: {name: 'Solo match', encounter: 'first-fight', mode: 'solo', seconds: 75, ...(grounded ? {roundsToWin: 2} : {})},
      local: {name: 'Local match', encounter: 'first-fight', mode: 'local', seconds: 75, ...(grounded ? {roundsToWin: 2} : {})},
      training: {name: 'Training', encounter: 'first-fight', mode: 'training', dummy: 'stand'},
    };
  } else {
    story.rooms[room.id].interactions = [{id: 'challenge', label: 'Challenge rival', ...position,
      radius: 48, sequence: 'first-fight'}];
    story.sequences['first-fight'] = [{kind: 'battle', target: 'first-fight'}];
  }
}

function createBlank(template, stage, config) {
  const {starter} = config;
  if (!Object.hasOwn(engineFiles, starter)) throw Error('This starter does not have a blank project.');
  const originalRoom = read(inside(template, config.levels.find(level => level.id === config.startLevel).path));
  const actor = starter === 'bellhop' ? 'courier' : 'player';
  const isFighter = starter === 'platformfighter';
  const grounded = config.fighterRules === 'grounded';
  const [player, rival] = isFighter || starter === 'sideview-action'
    ? firstBattle(template, config)
    : [originalRoom.world2d.entities.find(entity => entity.name === actor && entity.kind === 'sprite')];
  if (!player) throw Error('The starter needs an animated player sprite.');
  const room = blankRoom(starter, {...player, name: actor}, grounded);
  const copy = new Set([...engineFiles[starter], ...Object.values(config.art), player.texture]);
  if (rival) copy.add(rival.texture);
  for (const name of copy) {
    const target = inside(stage, name);
    fs.mkdirSync(path.dirname(target), {recursive: true});
    fs.copyFileSync(inside(template, name), target);
  }
  const level = 'levels/room.json';
  const files = [...copy].filter(name => name !== 'main.py').concat('game.json');
  const next = {
    ...config, blank: true, startLevel: room.id, levels: [{id: room.id, path: level}],
    movementPreset: 'Default', movementPresets: {Default: config.movementPresets[config.movementPreset]},
    settings: {...config.settings, cameraViewHeight: room.height},
  };
  if (hasStory(starter)) {
    const originalRules = read(inside(template, ruleFile));
    json(inside(stage, ruleFile), {
      ...empty(), capabilities: originalRules.capabilities, persistence: originalRules.persistence,
    });
    const story = {version: 1, rooms: {room: {camera: {mode: 'follow'}}}, conversations: {}, sequences: {}};
    if (rival) {
      story.rooms.room.jump = true;
      addBattle(room, story, rival, isFighter, grounded);
    }
    json(inside(stage, 'story.json'), story);
    files.push(ruleFile, 'story.json');
  }
  if (starter !== 'bellhop') {
    write(inside(stage, 'art/starter-surface.svg'),
      '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">' +
      '<rect width="16" height="16" fill="#536b77"/></svg>\n');
  }
  json(inside(stage, level), room);
  write(inside(stage, 'project.toml'), `scenes = ${JSON.stringify([level])}\nfiles = ${JSON.stringify(files.sort())}\n`);
  return next;
}

module.exports = {createBlank};
