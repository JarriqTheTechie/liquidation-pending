const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const { json, inside, read } = require('./files.cjs');
const { artRequestsFile, commit, contents, diffProject, editFile, setContents } = require('./edits.cjs');
const { projectTarget } = require('./project.cjs');
const { generateProposal, readBase, rebaseProposal } = require('./proposals.cjs');
const { scenarioFile, revision } = require('./rule-files.cjs');
const ruleChange = (proposal) =>
  proposal.rulesChanged ? { rules: proposal.rules, scenarios: proposal.scenarios } : undefined;
const proposedEdits = (project, p) => [
  ...Object.entries(p.sceneryArtwork ?? {}).map(([name, source]) => ({
    name, before: null, after: Buffer.from(source, 'utf8').toString('base64'), encoding: 'base64',
  })),
  ...diffProject(project, p.config, p.documents, p.artRequests, ruleChange(p)),
];

async function copyProject(from, to) {
  await fs.promises.cp(from, to, {
    recursive: true,
    filter(file) {
      if (file === from) return true;
      return (
        !['.studio', '.git', '__pycache__', 'node_modules', '.venv'].includes(path.basename(file)) &&
        !fs.lstatSync(file).isSymbolicLink()
      );
    },
  });
}
function remember(cache, id, value) {
  cache.set(id, value);
  if (cache.size > 80) cache.delete(cache.keys().next().value);
}

class Authoring {
  constructor({ client, template, projectAt, validate, ruleService }) {
    this.client = client;
    this.template = template;
    this.projectAt = projectAt;
    this.validate = validate;
    this.ruleService = ruleService;
    this.previews = new Map();
    this.history = new Map();
  }
  async ideaTemplate(starter, artProfile, staging) {
    if (!['pixel-art','hand-painted','vector'].includes(artProfile)) throw Error('Choose a supported art profile.');
    await copyProject(await this.template(starter), staging);
    const file = inside(staging, 'game.json');
    json(file, { ...read(file), artProfile });
    // Project initializes the new artwork library from the saved profile.
    return this.projectAt(staging);
  }
  async checkedChanges(project, changes) {
    const staging = await fs.promises.mkdtemp(path.join(os.tmpdir(), 'liquidation-preview-'));
    const manifest = 'project.toml';
    const original = contents(editFile(project.root, manifest));
    try {
      await copyProject(project.root, staging);
      const privateFiles = new Map([[artRequestsFile, undefined], [scenarioFile, undefined],
        ['.studio/story-presets.json', undefined]]);
      for (const {name, encoding} of changes)
        if (name.startsWith('.studio/')) privateFiles.set(name, encoding);
      for (const [name, encoding] of privateFiles) {
        const privateFile = editFile(project.root, name, encoding);
        if (fs.existsSync(privateFile)) setContents(editFile(staging, name, encoding), contents(privateFile, encoding), encoding);
      }
      for (const { name, before, after, encoding } of changes) {
        const target = editFile(staging, name, encoding);
        if (contents(target, encoding) !== before)
          throw new Error(name + ' was edited. Review the current room and retry.');
        setContents(target, after, encoding);
      }
      await this.validate(staging);
      const next = contents(editFile(staging, manifest));
      const result = changes.filter((c) => c.name !== manifest);
      if (original !== next) result.push({ name: manifest, before: original, after: next });
      return result;
    } finally {
      await fs.promises.rm(staging, { recursive: true, force: true, maxRetries: 3 });
    }
  }
  async generate(project, request, job = {}) {
    let staging;
    let providerAttempts = 0;
    const progress = info => {
      if (info.attempt) providerAttempts = info.attempt;
      if (!job.cancelled) job.onProgress?.({...info, attempt: providerAttempts || undefined});
    };
    const checkCancelled = () => {
      if (job.cancelled) throw new Error('Generation cancelled.');
    };
    try {
      progress({stage:'preparing', label:'Preparing the project context'});
      if (request.kind === 'idea') {
        staging = await fs.promises.mkdtemp(path.join(os.tmpdir(), 'liquidation-idea-'));
        const original = this.previews.get(request.previousId)?.proposal.config;
        project = await this.ideaTemplate(request.starter ?? original?.starter ?? 'depot',
          original?.artProfile ?? request.artProfile ?? 'pixel-art', staging);
      }
      if (!project) throw new Error('Open a project first.');
      let previous;
      if (request.previousId) {
        const entry = this.previews.get(request.previousId);
        if (
          !entry ||
          entry.token !== (staging ? null : project.token) ||
          entry.proposal.kind !== request.kind ||
          entry.proposal.config.starter !== project.config().starter
        )
          throw new Error('Generate a fresh draft for this starter and project.');
        previous = entry.proposal;
      }
      checkCancelled();
      const ruleScope = this.ruleService && ['rules', 'idea'].includes(request.kind);
      const vocabulary = ruleScope ? await this.ruleService('rule-inspect', project.root, {}) : {};
      let proposal, diagnostics;
      for (let attempt = 0; attempt < 2; attempt++) {
        checkCancelled();
        proposal = await generateProposal(project, this.client, {
          ...request,
          previous,
          ...vocabulary,
          diagnostics,
          previousAttempts: providerAttempts,
          onProgress: progress,
          checkCancelled,
        });
        checkCancelled();
        try {
          const changes = proposedEdits(project, proposal);
          if (request.kind !== 'idea' && !changes.length)
            throw new Error(
              'The proposal leaves the selected content unchanged. Try a more specific request.',
            );
          progress({stage:'validating', label:'Validating the draft with the game engine', operationCount:proposal.operations.length});
          await this.checkedChanges(project, changes);
          checkCancelled();
          if (this.ruleService && proposal.rulesChanged) {
            progress({stage:'testing', label:'Running draft rule scenarios', operationCount:proposal.operations.length});
            await this.testProposal(project, proposal);
          }
          break;
        } catch (error) {
          if (!ruleScope || attempt || job.cancelled) throw error;
          diagnostics = error.message + '\nPrevious operations: ' + JSON.stringify(proposal.operations);
        }
      }
      checkCancelled();
      remember(this.previews, proposal.id, { proposal, token: staging ? null : project.token });
      return proposal;
    } finally {
      if (staging) await fs.promises.rm(staging, { recursive: true, force: true, maxRetries: 3 });
    }
  }
  async create(id, parent, name) {
    const entry = this.previews.get(id);
    if (!entry || entry.proposal.kind !== 'idea') throw new Error('Generate a project draft first.');
    const proposal = entry.proposal;
    const title = name?.trim() || proposal.config.title;
    // A generated display title can contain punctuation that Windows reserves.
    let folder = title
      .replace(/[<>:"/\\|?*\x00-\x1f]/g, '-')
      .trim()
      .replace(/[. ]+$/g, '')
      .slice(0, 100)
      .trimEnd();
    if (!folder) folder = 'New game';
    if (/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)/i.test(folder)) folder = '_' + folder;
    const target = projectTarget(parent, folder);
    const staging = await fs.promises.mkdtemp(path.join(parent, '.studio-idea-'));
    try {
      const project = await this.ideaTemplate(proposal.config.starter, proposal.config.artProfile ?? 'pixel-art', staging);
      for (const { name, after, encoding } of proposedEdits(project, {
        ...proposal,
        config: { ...proposal.config, title },
      })) {
        setContents(editFile(staging, name, encoding), after, encoding);
      }
      await this.validate(staging);
      json(inside(staging, '.studio/art-requests.json'), proposal.artRequests);
      fs.renameSync(staging, target);
      this.previews.delete(id);
      return target;
    } finally {
      await fs.promises.rm(staging, { recursive: true, force: true, maxRetries: 3 });
    }
  }
  async apply(project, request) {
    const entry = this.previews.get(request.id);
    if (!entry || entry.token !== project.token) throw new Error('Open a new proposal for this project.');
    const proposal = entry.proposal;
    const stale = () => readBase(project).baseHash !== proposal.baseHash;
    const refresh = async () => {
      const updated = { ...(await rebaseProposal(project, proposal)), id: randomUUID() };
      await this.checkedChanges(project, proposedEdits(project, updated));
      await this.testProposal(project, updated);
      this.previews.delete(proposal.id);
      remember(this.previews, updated.id, { proposal: updated, token: project.token, reviewed: true });
      return { stale: true, proposal: updated };
    };
    if (stale()) return refresh();
    if (entry.reviewed && request.reviewHash !== proposal.baseHash) return { stale: true, proposal };
    if (proposal.expectationChanges?.length && request.acknowledgeExpectations !== true)
      throw new Error('Review changes to existing expected outcomes before applying this proposal.');
    const changes = await this.checkedChanges(project, proposedEdits(project, proposal));
    if (stale()) return refresh();
    const inverse = commit(project.root, changes);
    this.previews.delete(proposal.id);
    const undoId = randomUUID();
    remember(this.history, undoId, { token: project.token, changes: inverse });
    return { stale: false, project: project.snapshot(request.level), undoId };
  }
  async testProposal(project, proposal) {
    if (!this.ruleService || !proposal.rulesChanged) return;
    const { results } = await this.ruleService('rule-scenarios', project.root, {
      rules: proposal.rules,
      scenarios: proposal.scenarios,
      documents: proposal.documents,
    });
    proposal.ruleResults = results;
  }
  async saveRules(project, request, adopt = true) {
    const base = readBase(project);
    const hash = revision(base.config, base.documents, base.rules, base.scenarios);
    if (hash !== request.revision)
      throw Error('Rules or rooms changed on disk. Reload before saving this draft.');
    if (
      !request.rules ||
      typeof request.rules !== 'object' ||
      !Array.isArray(request.rules.rules) ||
      request.rules.version !== 1 ||
      !Array.isArray(request.scenarios)
    )
      throw Error('Expected a version 1 rule sheet and a list of scenarios.');
    const documents = { ...base.documents, ...request.documents };
    const config = request.config ?? base.config;
    const {controllerEdits,validateEdits,adapterEdits} = require('./controllers.cjs');
    const inspection = await this.ruleService('rule-inspect', project.root, { ...request, documents, story:request.storyChanges?.after });
    await validateEdits(project,{...request,documents},this.ruleService);
    const current = readBase(project);
    if (revision(current.config, current.documents, current.rules, current.scenarios) !== hash)
      throw Error('The project was edited while checking the rules. Reload before saving.');
    const changes = diffProject(project, config, documents, [], adopt ? request : undefined);
    changes.push(...require('./story.cjs').storyEdits(project,request.storyChanges));
    changes.push(...project.rigEdits(request.rigChanges),...controllerEdits(project.root,request.controllerChanges));
    if(request.tileSetChanges?.length)changes.push(...project.tileSetEdits(request.tileSetChanges));
    for (const edit of adapterEdits(project,Object.values(documents)))
      if (!changes.some(row=>row.name===edit.name)) changes.push(edit);
    const inverse = commit(project.root, changes);
    const undoId = randomUUID();
    remember(this.history, undoId, { token: project.token, changes: inverse, draft: true });
    const snapshot = project.snapshot(request.level);
    return { project: snapshot, undoId, revision: snapshot.ruleRevision, problems: inspection.problems };
  }
  async commitEdit(project, edits, level, stillCurrent = () => {}, {undoLevel, redoLevel} = {}) {
    const changes = await this.checkedChanges(project, edits);
    stillCurrent();
    const inverse = commit(project.root, changes);
    const undoId = randomUUID();
    remember(this.history, undoId, {token: project.token, changes: inverse, level: undoLevel, nextLevel: redoLevel});
    return {project: project.snapshot(level), undoId};
  }
  async undo(project, request) {
    const entry = this.history.get(request.id);
    if (!entry || entry.token !== project.token)
      throw new Error('This edit is no longer in the project history.');
    // Redoing a room deletion must check references added since Undo restored it.
    const deletedRoom = entry.level && entry.nextLevel &&
      entry.changes.find(change => change.after === null && change.name.startsWith('levels/'));
    const checkRoom = () => {
      if (!deletedRoom) return;
      const id = project.config().levels.find(level => level.path === deletedRoom.name)?.id;
      const { review } = require('./room-deletion.cjs').inspectRoomDeletion(project, id);
      if (!review || review.blockers.length) {
        throw Error(review?.blockers.map(use => use.label).join(', ') || 'The room changed.');
      }
      return review.fingerprint;
    };
    const fingerprint = checkRoom();
    const changes = entry.draft ? entry.changes : await this.checkedChanges(project, entry.changes);
    if (fingerprint !== checkRoom()) throw Error('Room references changed. Review the room before deleting it.');
    const inverse = commit(project.root, changes);
    this.history.delete(request.id);
    const undoId = randomUUID();
    remember(this.history, undoId, { token: project.token, changes: inverse, draft: entry.draft,
      level: entry.nextLevel, nextLevel: entry.level });
    return { project: project.snapshot(entry.level ?? request.level), undoId };
  }
}
module.exports = { Authoring };
