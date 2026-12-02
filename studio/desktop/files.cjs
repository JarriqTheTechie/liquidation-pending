const fs = require('node:fs');
const path = require('node:path');
const { randomUUID } = require('node:crypto');

function inside(root, relative) {
  if (
    typeof relative !== 'string' ||
    !relative ||
    path.isAbsolute(relative) ||
    /[:\0]/.test(relative) ||
    relative.split(/[\\/]/).some((part) => part === '..')
  )
    throw new Error('Expected a project-relative path.');
  const absolute = path.resolve(root, relative);
  const canonical = fs.realpathSync(root);
  let existing = absolute;
  while (!fs.existsSync(existing)) existing = path.dirname(existing);
  const delta = path.relative(canonical, fs.realpathSync(existing));
  if (delta === '..' || delta.startsWith('..' + path.sep) || path.isAbsolute(delta))
    throw new Error('Path leaves project.');
  return absolute;
}
function write(file, data) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const temp = file + '.' + randomUUID() + '.tmp';
  try {
    fs.writeFileSync(temp, data);
    fs.renameSync(temp, file);
  } finally {
    fs.rmSync(temp, { force: true });
  }
}
function read(file, fallback) {
  if (arguments.length > 1 && !fs.existsSync(file)) return structuredClone(fallback);
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}
function json(file, data) {
  write(file, JSON.stringify(data, null, 2) + '\n');
}
function png(root, relative) {
  if (typeof relative !== 'string' || path.extname(relative).toLowerCase() !== '.png')
    throw new Error('Expected a PNG file.');
  return inside(root, relative);
}
function artwork(root, relative) {
  if (typeof relative !== 'string' || !/\.(png|svg)$/i.test(relative))
    throw Error('Choose a PNG or SVG artwork file.');
  return inside(root, relative);
}
function artworkInfo(bytes, name) {
  if (!/\.svg$/i.test(name)) return imageInfo(bytes);
  const [{width,height}] = require('./vector.cjs').inspectVectors([{name,bytes}]);
  return {width,height,alpha:true};
}
function targetName(name) {
  if (
    typeof name !== 'string' ||
    !/\.(png|svg)$/i.test(name) ||
    name.split(/[\\/]/).some((p) => p.startsWith('.'))
  ) {
    throw new Error('Choose a project artwork destination such as art/chime.png or art/chime.svg.');
  }
  return name.replaceAll('\\', '/');
}
function artTargetKey(name) {
  return name.replace(/[\\/]+/g, '/').toLowerCase();
}
function imageInfo(bytes) {
  if (
    bytes.length < 33 ||
    !bytes.subarray(0, 8).equals(Buffer.from('89504e470d0a1a0a', 'hex')) ||
    bytes.readUInt32BE(8) !== 13 ||
    bytes.toString('ascii', 12, 16) !== 'IHDR'
  )
    throw new Error('Invalid PNG.');
  const width = bytes.readUInt32BE(16),
    height = bytes.readUInt32BE(20);
  if (!width || !height) throw new Error('The PNG has invalid dimensions.');
  let alpha = [4, 6].includes(bytes[25]);
  for (let offset = 33; offset + 12 <= bytes.length;) {
    const length = bytes.readUInt32BE(offset);
    const type = bytes.toString('ascii', offset + 4, offset + 8);
    offset += 12 + length;
    if (offset > bytes.length) break;
    if (type === 'tRNS') alpha = true;
    if (type === 'IEND') return { width, height, alpha };
  }
  throw new Error('The PNG is incomplete.');
}
module.exports = { inside, write, read, json, png, artwork, artworkInfo, targetName, artTargetKey, imageInfo };
