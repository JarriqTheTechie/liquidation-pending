const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { inside, read, write } = require('./files.cjs');
const { dimensions, loadReferences } = require('./art-references.cjs');

const directory = '.studio/asset-generation/references';
const quality = 'HIGH-RESOLUTION, HIGH-FIDELITY ASSETS ONLY.';
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const formats = {'.png':'png','.jpg':'jpeg','.jpeg':'jpeg','.webp':'webp'};

function artPolicy(root) {
  const config = read(inside(root,'game.json'), {});
  if (!config.assetGeneration) return null;
  const {model, effort} = config.assetGeneration;
  if (config.starter === 'adventure' && (model !== 'gpt-6.2-astra' || effort !== 'ultra'))
    throw Error('This adventure requires gpt-6.2-astra with ultra reasoning.');
  if (!model || !effort) throw Error('The project generation model and reasoning effort are missing.');
  return {model,effort,quality};
}

function directionReferences(root) {
  const folder = inside(root,directory);
  if (!fs.existsSync(folder)) return [];
  return fs.readdirSync(folder,{withFileTypes:true})
    .filter(entry => entry.isFile() && formats[path.extname(entry.name).toLowerCase()])
    .map(entry => entry.name).sort().map(name => {
      const file = directory + '/' + name;
      const bytes = fs.readFileSync(inside(root,file));
      const {width,height} = dimensions(bytes,formats[path.extname(name).toLowerCase()]);
      return {name,file,id:digest(bytes),width,height};
    });
}

function assertReferences(rows) {
  if (!rows.length) throw Error('Add an art direction reference to this project before generating.');
}

async function addDirection(root, paths, nativeImage) {
  const rows = directionReferences(root);
  const known = new Set(rows.map(r=>r.id));
  // Validate every chosen file before extending the shared project collection.
  const incoming=[];
  for (const file of paths) incoming.push(...await loadReferences([file],nativeImage,true));
  for (const {bytes,record} of incoming) {
    if (known.has(record.id) || known.has(record.sourceSha256)) continue;
    const stem = path.parse(record.name).name;
    let name = stem+'.png', suffix=1;
    while (fs.existsSync(inside(root,directory+'/'+name))) name=stem+'-'+(++suffix)+'.png';
    write(inside(root,directory+'/'+name),bytes);
    known.add(record.id);
  }
}

function removeDirection(root, {file,id}) {
  const entry = directionReferences(root).find(r=>r.file===file && r.id===id);
  if (!entry) throw Error('The reference changed. Reopen the art direction gallery.');
  fs.unlinkSync(inside(root,entry.file));
}

module.exports = {directory,quality,artPolicy,directionReferences,assertReferences,addDirection,removeDirection,digest};
