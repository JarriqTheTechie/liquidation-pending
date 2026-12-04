const fs = require('node:fs');
const {createHash} = require('node:crypto');
const {inside} = require('./files.cjs');
const {contents} = require('./edits.cjs');

const hash = text => text === null ? null : createHash('sha256').update(text).digest('hex');
const sourcePath = /^(?:[\w -]+\/)*[\w -][\w .-]*\.hlsli?$/i;

function shaderFile(root, name, suffix) {
  if (typeof name !== 'string' || !sourcePath.test(name) || (suffix && !name.toLowerCase().endsWith(suffix))) {
    throw Error('Choose a project shader file ending in ' + (suffix || '.hlsl or .hlsli') + '.');
  }
  const path = inside(root, name);
  if (fs.existsSync(path) && !fs.lstatSync(path).isFile()) throw Error('Choose a regular shader file.');
  return path;
}

function sourceLibrary(root) {
  const files = [];
  function visit(folder) {
    for (const entry of fs.readdirSync(folder ? inside(root,folder) : root, {withFileTypes:true})) {
      if (entry.name.startsWith('.') || ['node_modules','__pycache__','dist','build'].includes(entry.name)) continue;
      const name = folder ? folder + '/' + entry.name : entry.name;
      if (entry.isDirectory()) visit(name);
      else if (entry.isFile() && sourcePath.test(name)) files.push(name);
    }
  }
  visit('');
  return files.sort();
}

function readSource(root, file) {
  const text = contents(shaderFile(root,file));
  return {file,text,revision:hash(text)};
}

module.exports = {hash,shaderFile,sourceLibrary,readSource};
