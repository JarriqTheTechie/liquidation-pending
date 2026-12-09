const { contents, editFile } = require('./edits.cjs');
const { inside } = require('./files.cjs');
const { readSceneAssets } = require('./project.cjs');
const { ruleFile, scenarioFile } = require('./rule-files.cjs');
const clipEvents = new Set(['clip.started','clip.paused','clip.resumed','clip.interrupted','clip.looped','clip.finished','frame.reached','marker.reached']);

// A clip belongs to one sprite or to every placement of the same rig. Only
// rewrite typed references whose possible actors agree about that ownership.
function clipRenameEdits(project, {level, index, actor, from, to}) {
  const files = new Map(), config = project.config();
  function load(name) {
    if (!files.has(name)) {
      const before = contents(inside(project.root, name));
      const data = before === null ? null : JSON.parse(before);
      files.set(name, {before, data, original: JSON.stringify(data)});
    }
    return files.get(name).data;
  }
  const rooms = new Map(config.levels.map(row => [row.id, load(row.path)]));
  const node = rooms.get(level)?.world2d.entities[index];
  if (!node || !['sprite','rig'].includes(node.kind) || node.name !== actor)
    throw Error('The actor changed. Select its clip again.');
  const rig = node.kind === 'rig' && node.rig;
  const clips = (rig ? load(rig) : node)?.clips;
  if (!clips || !Object.hasOwn(clips, from) || typeof to !== 'string' || !to.trim() || to !== to.trim() ||
      to in clips || /[\x00-\x1f]/.test(to)) throw Error('Choose an unused clip name.');
  const owns = row => row === node || !!rig && row.rig === rig;
  const actors = [], assets = readSceneAssets(project.root), bindings = [];
  function visit(row, room, name, path = []) {
    if (row.kind === 'scene_instance') {
      const file = row.scene_asset;
      if (!assets[file] || path.includes(file)) return;
      load(file).world2d.entities.forEach((child,i) =>
        visit(child, room, i ? name + '.' + (child.name ?? i) : name, [...path,file]));
    } else if (['sprite','rig'].includes(row.kind)) {
      bindings.push(row);
      if (room) actors.push({row, room, name});
      if (owns(row) && row.initial_clip === from) row.initial_clip = to;
    }
  }
  for (const [room,doc] of rooms) for (const row of doc.world2d.entities) visit(row,room,row.name);
  for (const file of Object.keys(assets)) for (const row of load(file).world2d.entities) visit(row,null,row.name,[file]);
  if (actors.some(({row,name}) => owns(row) && name === project.definition?.player && project.definition.clips?.includes(from)))
    throw Error('The starter uses the player clip named ' + from + '. Duplicate it to make a variation.');
  if (['idle','walk'].includes(from) && actors.some(({row,room,name}) => owns(row) && name && !row.animation_controller &&
      rooms.get(room).mechanics?.enemies?.some(enemy=>enemy.entity===name)))
    throw Error('This enemy plays '+from+' by name. Assign an animation controller before renaming it.');
  const hasClip = row => Object.hasOwn((row.rig ? load(row.rig) : row)?.clips ?? {}, from);
  function rewrite(candidates, label) {
    if (!candidates.some(owns)) return false;
    if (candidates.some(row => !owns(row) && hasClip(row)))
      throw Error(label + ' also uses this clip on another actor. Give those actors separate bindings first.');
    return true;
  }
  for (const file of new Set(bindings.filter(owns).map(row=>row.animation_controller).filter(Boolean))) {
    const states = load(file)?.states ?? {};
    for (const key of Object.keys(states)) if (states[key] === from &&
        rewrite(bindings.filter(row=>row.animation_controller===file),file)) states[key] = to;
  }
  const candidates = (scope, refs) => actors.filter(({room,name}) =>
    (!scope.length || scope.includes(room)) && (!refs.length || refs.includes(name) || refs.includes(room+'/'+name))).map(a=>a.row);
  const rules = config.rules ? load(ruleFile).rules : [];
  const story = load('story.json'), sequences = new Map();
  function link(id, scope) {
    sequences.set(id,[...new Set([...(sequences.get(id)??[]), ...scope])]);
  }
  const sourceRefs = when => when.source ? [when.source] : when.sources??[];
  function conditions(test, rows, label) {
    if (!test) return;
    for (const [field,value] of [[test.left,test.right],[test.right,test.left]]) {
      if (field?.kind==='field' && field.key==='clip' && value?.kind==='literal' && value.value===from &&
          rewrite(rows,label)) value.value=to;
    }
    for (const child of test.conditions??[]) conditions(child,rows,label);
  }
  for (const rule of rules) {
    const refs = sourceRefs(rule.when);
    const scope = rule.room ? [rule.room] : refs.length && refs.every(ref=>ref.includes('/')) ?
      refs.map(ref=>ref.split('/')[0]) : [...rooms.keys()];
    const rows = candidates(scope,refs), label = 'Rule '+rule.id;
    if (clipEvents.has(rule.when.event)) {
      if (rule.when.filters?.clip===from && rewrite(rows,label)) rule.when.filters.clip=to;
      conditions(rule.if,rows,label);
    }
    for (const action of [...rule.then,...rule.else??[]]) {
      if (action.type==='sequence.play') link(action.target,scope);
      if (action.type==='clip.play' && action.value===from &&
          rewrite(candidates(action.target?.includes('/')?[]:scope,[action.target]),label)) action.value=to;
      if (action.type==='event.emit' && clipEvents.has(action.target) && action.data?.clip===from && rewrite(rows,label)) action.data.clip=to;
    }
  }
  for (const [room,data] of Object.entries(story?.rooms??{}))
    for (const item of data.interactions??[]) if (item.sequence) link(item.sequence,[room]);
  for (const [id,cues] of Object.entries(story?.sequences??{}))
    for (const cue of cues) if (cue.kind==='animation' && cue.clip===from &&
        rewrite(candidates(sequences.get(id)??[],[cue.target]),'Sequence '+id)) cue.clip=to;
  const combat = story?.combat;
  for (const [id,fighter] of Object.entries(combat?.fighters??{})) {
    const scope = Object.values(combat.encounters??{}).filter(e=>e.player===id||e.rival===id).map(e=>e.room);
    const rows = candidates(scope,[fighter.entity??'player']);
    if (scope.length && rows.some(owns) && ['defeat','hit','evade','crouch-guard','guard','crouch','dash','jump','walk','idle'].includes(from))
      throw Error('Combat plays the '+from+' pose by name. Duplicate it to make a variation.');
    for (const move of Object.values(fighter.moves)) {
      const clip = move.clip || (move.kind==='projectile'?'throw':'attack');
      if (clip===from && rewrite(rows,'Fighter '+id)) move.clip=to;
    }
  }
  for (const scenario of load(scenarioFile)??[]) {
    let room = scenario.room, rows = [], label = 'Scenario '+scenario.id;
    for (const step of scenario.when) {
      room = step.enterRoom ?? room;
      if (!step.event) continue;
      rows = clipEvents.has(step.event) ? candidates([step.room??room],step.source?[step.source]:[]) : [];
      if (step.data?.clip===from && rewrite(rows,label)) step.data.clip=to;
    }
    for (const test of scenario.then??[]) conditions(test,rows,label);
  }
  // Preserve the clip's position: some actors default to their first clip.
  (rig ? load(rig) : node).clips = Object.fromEntries(Object.entries(clips).map(([key,clip])=>[key===from?to:key,clip]));
  return [...files].filter(([,f])=>f.original!==JSON.stringify(f.data)).map(([name,{before,data}])=>{
    if (name.includes('/catalog-shared/')) throw Error('Rename the clip in the project that owns '+name+'.');
    editFile(project.root,name);
    return {name,before,after:JSON.stringify(data,null,2)+'\n'};
  });
}
module.exports = {clipRenameEdits};
