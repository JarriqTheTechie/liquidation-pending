const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { spawnSync } = require('node:child_process');

const cache = new Map();
const checksum = bytes => createHash('sha256').update(bytes).digest('hex');
const isVector = name => typeof name === 'string' && /\.svg$/i.test(name);

// The editor and the exported game use the same SVG subset and intrinsic dimensions.
// Batch new files on project open, and invalidate individual entries by content.
function inspectVectors(files) {
  const pending = new Map();
  const keys = files.map(({name, bytes}) => {
    if (bytes.length > 4 * 1024 * 1024) throw Error(name + ' exceeds the 4 MiB SVG source limit.');
    const hash = checksum(bytes);
    if (!cache.has(hash)) pending.set(hash, {name, source: bytes.toString('utf8')});
    return hash;
  });
  if (pending.size) {
    const packed = process.resourcesPath && fs.existsSync(path.join(process.resourcesPath, 'service.py'));
    const workspace = path.resolve(__dirname, '../..');
    const folder = packed ? process.resourcesPath : path.join(workspace, 'studio');
    const python = packed ? path.join(folder, 'runtime/python.exe') : path.join(workspace, '.venv/Scripts/python.exe');
    let batch=[],size=0;
    function inspect() {
      const result = spawnSync(python, ['-B', path.join(folder, 'service.py'), 'vector-inspect', folder], {
        cwd: folder, env: {...process.env, PYTHONPATH: packed ? '' : workspace, PYTHONIOENCODING: 'utf-8'},
        input: JSON.stringify({files:batch.map(entry=>entry[1])}), encoding: 'utf8', windowsHide: true, maxBuffer: 64*1024*1024,
      });
      if (result.error || result.status) throw Error(result.stderr?.trim() || result.error?.message || 'SVG validation failed.');
      const metadata = JSON.parse(result.stdout);
      batch.forEach(([hash],i) => cache.set(hash,metadata[i]));
      batch=[];size=0;
    }
    for (const entry of pending) {
      if(size>8*1024*1024)inspect();
      batch.push(entry);size+=entry[1].source.length;
    }
    if(batch.length)inspect();
  }
  const values = keys.map(k => cache.get(k));
  while (cache.size > 256) cache.delete(cache.keys().next().value);
  return values;
}

module.exports = { isVector, checksum, inspectVectors };
