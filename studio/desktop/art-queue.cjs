const { createHash } = require('node:crypto');
const { artRequestsFile, commit, contents, editFile } = require('./edits.cjs');
const { artTargetKey, targetName } = require('./files.cjs');

const maxRequests = 1024;

function revision(source) {
  const hash = createHash('sha256').update(source === null ? 'missing:' : 'file:');
  if (source !== null) hash.update(source);
  return hash.digest('hex');
}

function readArtQueue(root) {
  const source = contents(editFile(root, artRequestsFile));
  const requests = source === null ? [] : JSON.parse(source);
  if (!Array.isArray(requests)) throw Error('The project artwork queue must contain a list of requests.');
  return { requests, revision: revision(source) };
}

function requestText(value, label, limit) {
  if (typeof value !== 'string' || !value.trim() || value.length > limit)
    throw Error(label + ' must contain 1–' + limit + ' characters.');
  return value;
}

function requestTarget(root, input) {
  const target = targetName(requestText(input, 'The artwork destination', 240).trim());
  const segments = target.split('/').filter(Boolean);
  if (target.startsWith('/') || /[\x00-\x1f<>:"|?*]/.test(target) ||
      segments.some(segment => /[ .]$/.test(segment) || /^(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\.|$)/i.test(segment)))
    throw Error('Choose a project artwork destination such as art/chime.png or art/chime.svg.');
  const normalized = segments.join('/');
  editFile(root, normalized, 'base64');
  return normalized;
}

function normalizeRequest(root, request) {
  if (!request || typeof request !== 'object' || Array.isArray(request))
    throw Error('Enter the artwork request details.');
  const { width, height, transparent, grid } = request;
  if (![width, height].every(value => Number.isInteger(value) && value >= 1 && value <= 8192))
    throw Error('Choose whole-number image dimensions between 1 and 8192 pixels.');
  if (typeof transparent !== 'boolean') throw Error('Choose whether the artwork has a transparent background.');
  return {
    target: requestTarget(root, request.target),
    prompt: requestText(request.prompt, 'The prompt', 4096),
    kind: requestText(request.kind, 'The asset kind', 120).trim(),
    width,
    height,
    transparent,
    ...(grid === undefined ? {} : { grid: requestText(grid, 'The atlas layout', 8192) }),
  };
}

function saveArtQueue(root, { requests, revision: expected }) {
  const source = contents(editFile(root, artRequestsFile));
  const currentRevision = revision(source);
  if (expected !== currentRevision)
    throw Error('The artwork queue changed on disk. Reload the queue before saving your edits.');
  if (!Array.isArray(requests) || requests.length > maxRequests)
    throw Error('The artwork queue can contain up to ' + maxRequests + ' requests.');
  const targets = new Set();
  const normalized = Array.from(requests, (request, index) => {
    try {
      const result = normalizeRequest(root, request);
      const key = artTargetKey(result.target);
      if (targets.has(key)) throw Error('The artwork destination is already queued.');
      targets.add(key);
      return result;
    } catch (error) {
      throw Error('Artwork request ' + (index + 1) + '. ' + error.message);
    }
  });
  const after = JSON.stringify(normalized, null, 2) + '\n';
  if (after !== source) commit(root, [{ name: artRequestsFile, before: source, after }]);
  return { requests: normalized, revision: revision(after) };
}

module.exports = { readArtQueue, saveArtQueue };
