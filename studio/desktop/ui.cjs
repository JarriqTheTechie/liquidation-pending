const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { contents, editFile } = require('./edits.cjs');
const { inside, read, write } = require('./files.cjs');

const uiFile = 'ui.json';
const plain = (value) => !!value && typeof value === 'object' && !Array.isArray(value);

function readGameUi(root) {
  return read(editFile(root, uiFile), null);
}

function listUiFonts(root) {
  const dir = inside(root, 'fonts');
  if (!fs.existsSync(dir)) return [];
  let entries;
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return [];
  }
  const fonts = [];
  for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    if (!entry.isFile() || entry.isSymbolicLink() || entry.name.startsWith('.') || !/\.font\.json$/i.test(entry.name)) {
      continue;
    }
    const relative = 'fonts/' + entry.name;
    const stem = entry.name.replace(/\.font\.json$/i, '');
    let data;
    try {
      data = read(inside(root, relative));
    } catch {
      continue;
    }
    if (!plain(data)) continue;
    const outlineColor = data.outlineColor ?? data.outline_color;
    fonts.push({
      id: typeof data.id === 'string' && data.id.trim() ? data.id.trim() : stem,
      name: typeof data.name === 'string' && data.name.trim() ? data.name.trim() : stem,
      file: relative,
      size: Number.isFinite(data.size) && data.size > 0 ? data.size : 32,
      ...(Number.isFinite(data.outline) ? { outline: data.outline } : {}),
      ...(typeof outlineColor === 'string' && outlineColor ? { outlineColor } : {}),
      ...(data.shadow !== undefined ? { shadow: Boolean(data.shadow) } : {}),
    });
  }
  return fonts;
}

function readUiFontMeta(root, fontId) {
  if (typeof fontId !== 'string' || !/^[a-z0-9][a-z0-9_.-]{0,59}$/i.test(fontId)) return null;
  const relative = 'fonts/' + fontId + '.font.json';
  const file = inside(root, relative);
  if (!fs.existsSync(file)) return null;
  try {
    const data = read(file, null);
    return plain(data) ? data : null;
  } catch {
    return null;
  }
}

function fontPreviewURLs(root, urlFor) {
  const dir = inside(root, 'fonts');
  if (!fs.existsSync(dir)) return {};
  let entries;
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return {};
  }
  const urls = {};
  for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    if (!entry.isFile() || entry.isSymbolicLink() || entry.name.startsWith('.') || !/\.png$/i.test(entry.name)) {
      continue;
    }
    const relative = 'fonts/' + entry.name;
    const full = path.join(dir, entry.name);
    let stat;
    try {
      stat = fs.lstatSync(full, { bigint: true, throwIfNoEntry: false });
    } catch {
      continue;
    }
    if (!stat?.isFile()) continue;
    const version = [stat.mtimeNs, stat.ctimeNs, stat.ino, stat.size].join('-');
    urls[relative] = urlFor ? urlFor(relative, version) : pathToFileURL(full).href + '?v=' + version;
  }
  return urls;
}

function slugFontId(name, existing = []) {
  const base = String(name || 'font')
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 48) || 'font';
  const taken = new Set(existing.map((id) => String(id).toLowerCase()));
  if (!taken.has(base)) return base;
  let n = 2;
  while (taken.has(base + '-' + n)) n++;
  return base + '-' + n;
}

function validateGameUi(doc) {
  if (!plain(doc) || doc.version !== 1) return false;
  if (typeof doc.referenceHeight !== 'number' || !Number.isFinite(doc.referenceHeight) || doc.referenceHeight <= 0) {
    return false;
  }
  if (!Array.isArray(doc.fonts) || !plain(doc.theme)) return false;
  if (!plain(doc.hud) || typeof doc.hud.enabled !== 'boolean' || !Array.isArray(doc.hud.widgets)) return false;
  if (!plain(doc.screens)) return false;
  for (const key of ['start', 'pause', 'victory', 'gameover']) {
    if (!plain(doc.screens[key]) || !Array.isArray(doc.screens[key].buttons)) return false;
  }
  return true;
}

function uiEdits(project, uiChanges) {
  if (!uiChanges) return [];
  const before = uiChanges.before ?? null;
  const after = uiChanges.after ?? null;
  if (JSON.stringify(before) === JSON.stringify(after)) return [];
  const disk = readGameUi(project.root);
  if (JSON.stringify(before) !== JSON.stringify(disk)) {
    throw Error('Game interface data changed on disk. Reopen the project before saving.');
  }
  if (after !== null && !validateGameUi(after)) {
    throw Error('Invalid game interface document.');
  }
  return [
    {
      name: uiFile,
      before: contents(editFile(project.root, uiFile)),
      after: after === null ? null : JSON.stringify(after, null, 2) + '\n',
    },
  ];
}

function importUiMusicFile(project, source) {
  if (typeof source !== 'string' || path.extname(source).toLowerCase() !== '.wav') {
    throw Error('Choose a WAV audio file.');
  }
  const bytes = fs.readFileSync(source);
  if (bytes.length < 44 || bytes.toString('ascii', 0, 4) !== 'RIFF' || bytes.toString('ascii', 8, 12) !== 'WAVE') {
    throw Error('Choose a readable WAV file.');
  }
  const base =
    path
      .parse(source)
      .name.replace(/[^a-z0-9_-]+/gi, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 80) || 'music';
  let relative = 'sounds/' + base + '.wav';
  for (let i = 2; fs.existsSync(inside(project.root, relative)); i++) {
    if (fs.readFileSync(inside(project.root, relative)).equals(bytes)) return relative;
    relative = 'sounds/' + base + '-' + i + '.wav';
  }
  write(inside(project.root, relative), bytes);
  return relative;
}

module.exports = {
  uiFile,
  readGameUi,
  listUiFonts,
  readUiFontMeta,
  fontPreviewURLs,
  slugFontId,
  uiEdits,
  importUiMusicFile,
};
