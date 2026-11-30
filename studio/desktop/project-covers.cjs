const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { imageInfo, inside } = require('./files.cjs');

const maxBytes = 32 * 1024 * 1024;
let coverFolders = new Map();

function projectKey(folder) {
  const absolute = path.resolve(folder);
  return process.platform === 'win32' ? absolute.toLowerCase() : absolute;
}

function coverFile(folder) {
  const file = inside(folder, 'cover.png');
  const info = fs.lstatSync(file, { throwIfNoEntry: false });
  return info?.isFile() && info.size > 0 && info.size <= maxBytes ? { file, info } : undefined;
}

function projectPreviews(recent, showcases) {
  const examples = new Map(showcases.map(row => [projectKey(row.path), row]));
  const nextCovers = new Map();
  function annotate(row) {
    const key = projectKey(row.path);
    const example = examples.get(key)?.example;
    const result = example ? { ...row, example } : row;
    try {
      const cover = coverFile(row.path);
      if (cover) {
        const id = createHash('sha256').update(key).digest('hex');
        nextCovers.set(id, row.path);
        return { ...result, coverURL: `studio-asset://project-cover/${id}?v=${cover.info.mtimeMs}-${cover.info.size}` };
      }
    } catch {
      // A cover is optional, including when its project folder becomes unavailable.
    }
    return result;
  }
  const library = { recent: recent.map(annotate), showcases: showcases.map(annotate) };
  coverFolders = nextCovers;
  return library;
}

async function serveProjectCover(id) {
  const folder = coverFolders.get(id);
  const cover = folder && coverFile(folder);
  if (!cover) return new Response(null, { status: 404 });
  const bytes = await fs.promises.readFile(cover.file);
  const { width, height } = imageInfo(bytes);
  if (width * height > 40_000_000) return new Response(null, { status: 404 });
  return new Response(bytes, {
    headers: {
      'content-type': 'image/png',
      'content-security-policy': "default-src 'none'",
      'cache-control': 'no-store',
      'x-content-type-options': 'nosniff',
    },
  });
}

module.exports = { projectPreviews, serveProjectCover };
