// Publish validated multi-room edits as a unit and keep their exact inverse for Undo.
const fs = require('node:fs');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const { inside, read, write, json, artTargetKey } = require('./files.cjs');
const { legacyScripts, saveMovement } = require('./movement.cjs');
const { ruleFile, scenarioFile } = require('./rule-files.cjs');
const artRequestsFile = '.studio/art-requests.json';
const migrationFiles = new Set(['campaign.py', 'game.py', 'main.py', 'presentation.py']);

function editFile(root, name, encoding) {
  if (encoding === 'base64') {
    if (!/^(?:\.studio\/revisions\/)?(?:[^./\\:][^/\\:]*\/)*[^./\\:][^/\\:]*\.(?:png|svg)$/i.test(name))
      throw new Error('Choose a project artwork file.');
    const file = inside(root, name);
    if (fs.existsSync(file) && !fs.lstatSync(file).isFile()) throw Error('Artwork must be a regular project file.');
    return file;
  }
  if (
    name !== 'game.json' &&
    name !== 'project.toml' &&
    name !== 'campaign.json' &&
    name !== 'story.json' && name !== 'ui.json' && name !== '.studio/story-presets.json' && name !== '.studio/art.json' &&
    !/^fonts\/[a-z0-9][a-z0-9_.-]{0,59}\.font\.json$/i.test(name) &&
    name !== artRequestsFile &&
    name !== ruleFile && name !== scenarioFile &&
    !migrationFiles.has(name) &&
    !/^scenes\/[a-z0-9][a-z0-9-]*\.scene\.json$/.test(name) &&
    !/^controllers\/(?:[\w.-]+\/)*[\w.-]+\.json$/i.test(name) &&
    !/^rigs\/(?:[\w.-]+\/)*[\w.-]+\.json$/i.test(name) &&
    !/^tilesets\/[a-z0-9][a-z0-9_-]{0,59}\.json$/.test(name) &&
    !/^materials\/[a-z0-9][a-z0-9_-]{0,59}\.material\.json$/.test(name) &&
    !/^(?:[\w -]+\/)*[\w .-]+\.hlsli?$/i.test(name) &&
    !/^levels\/[^/\\:]+\.json$/i.test(name)
  )
    throw new Error('A content proposal can only edit project and room data.');
  return inside(root, name);
}
function contents(file, encoding = 'utf8') {
  return fs.existsSync(file) ? fs.readFileSync(file, encoding) : null;
}
function setContents(file, value, encoding) {
  if (value === null) fs.rmSync(file, { force: true });
  else write(file, encoding === 'base64' ? Buffer.from(value, encoding) : value);
}
function reverse(changes) {
  return changes.map(change => ({ ...change, before: change.after, after: change.before }));
}
function clearJournal(journal) {
  if (fs.statSync(journal).isDirectory()) {
    const completed = journal + '.done-' + randomUUID();
    fs.renameSync(journal, completed);
    fs.rmSync(completed, { recursive:true, force:true, maxRetries:3 });
  } else fs.unlinkSync(journal);
}
function recover(root) {
  const journal = inside(root, '.studio/content-transaction.json');
  if (!fs.existsSync(journal)) return;
  const directory = fs.statSync(journal).isDirectory();
  const { pid, changes } = read(directory ? path.join(journal, 'edits.json') : journal);
  if (Number.isInteger(pid) && pid > 0) {
    let active = true;
    try {
      process.kill(pid, 0);
    } catch (e) {
      if (e.code === 'ESRCH') active = false;
    }
    if (active) throw new Error('A content edit is in progress. Reopen the project when it finishes.');
  }
  for (const { name, before, after, encoding } of changes) {
    const file = editFile(root, name, encoding),
      current = contents(file, encoding);
    if (current !== before && current !== after)
      throw new Error('An interrupted edit overlaps an external change to ' + name + '.');
  }
  for (const {name, before, encoding} of changes) setContents(editFile(root, name, encoding), before, encoding);
  clearJournal(journal);
}
function commit(root, changes) {
  const journal = inside(root, '.studio/content-transaction.json');
  fs.mkdirSync(path.dirname(journal), { recursive: true });
  const prepared = fs.mkdtempSync(journal + '.');
  try {
    // Renaming a nonempty directory publishes the entire journal at once on
    // portable drives, including file systems without hard links.
    json(path.join(prepared, 'edits.json'), { pid: process.pid, changes });
    fs.renameSync(prepared, journal);
  } finally {
    fs.rmSync(prepared, {recursive:true,force:true});
  }
  const applied = [];
  try {
    for (const { name, before, encoding } of changes) {
      if (contents(editFile(root, name, encoding), encoding) !== before)
        throw new Error(name + ' has changed. Review the current project before applying this edit.');
    }
    for (const change of changes) {
      setContents(editFile(root, change.name, change.encoding), change.after, change.encoding);
      applied.push(change);
    }
  } catch (error) {
    for (const {name, before, encoding} of applied.reverse())
      setContents(editFile(root, name, encoding), before, encoding);
    clearJournal(journal);
    throw error;
  }
  clearJournal(journal);
  return reverse(changes);
}
function diffProject(project, config, documents, requests = [], ruleChanges) {
  project.check(config);
  if (config.starter !== project.config().starter)
    throw new Error('A proposal cannot change the project starter.');
  const changes = [];
  const known = new Set(project.config().levels.map((l) => l.path.toLowerCase()));
  function add(name, data, before = contents(editFile(project.root, name))) {
    if (before !== null && JSON.stringify(JSON.parse(before)) === JSON.stringify(data)) return;
    changes.push({ name, before, after: JSON.stringify(data, null, 2) + '\n' });
  }
  for (const level of config.levels) {
    const doc = documents[level.id];
    if (!doc || doc.id !== level.id || ![14,15,16].includes(doc.version))
      throw new Error('Missing or invalid proposed room: ' + level.id);
    if (!known.has(level.path.toLowerCase()) && fs.existsSync(editFile(project.root, level.path)))
      throw new Error('The new room would overwrite ' + level.path);
    add(level.path, doc);
  }
  // Only trusted release scripts with known fingerprints participate in migration.
  const stored = read(editFile(project.root, 'game.json'));
  const migration = legacyScripts(project.root, project.template, stored, {rules: !!ruleChanges});
  for (const { target, replacement } of migration.updates ?? [])
    changes.push({
      name: path.basename(target),
      before: contents(target),
      after: replacement.toString('utf8'),
    });
  if (ruleChanges) {
    if (!stored.rules && contents(editFile(project.root, ruleFile)) !== null)
      throw Error('rules.json already exists outside the project configuration. Link it in game.json before saving.');
    config = {...config, rules:ruleFile,...(!migration.custom ? {rulesAdapter:1} : {})};
    add(ruleFile, ruleChanges.rules);
    if (ruleChanges.scenarios.length || contents(editFile(project.root, scenarioFile)) !== null)
      add(scenarioFile, ruleChanges.scenarios);
  }
  add('game.json', migration.custom && !ruleChanges ? saveMovement(structuredClone(config), migration) : config);
  if (requests.length) {
    const before = contents(editFile(project.root, artRequestsFile));
    const saved = before === null ? [] : JSON.parse(before);
    const byTarget = new Map([...saved, ...requests].map((r) => [artTargetKey(r.target), r]));
    add(artRequestsFile, [...byTarget.values()], before);
  }
  return changes;
}
module.exports = { artRequestsFile, commit, contents, diffProject, editFile, recover, setContents };
