const fs = require('node:fs');
const {inside, read} = require('./files.cjs');

function materialUsage(root, material) {
  const files = new Set(['game.json', 'campaign.json']);
  for (const level of read(inside(root, 'game.json')).levels ?? []) files.add(level.path);
  function collect(folder) {
    const directory = inside(root, folder);
    if (!fs.existsSync(directory)) return;
    for (const entry of fs.readdirSync(directory, {withFileTypes:true})) {
      const relative = folder + '/' + entry.name;
      if (entry.isDirectory()) collect(relative);
      else if (entry.isFile() && entry.name.endsWith('.json')) files.add(relative);
    }
  }
  for (const folder of ['rigs', 'scenes', 'tilesets']) collect(folder);
  function uses(value) {
    if (value === material) return true;
    return value !== null && typeof value === 'object' && Object.values(value).some(uses);
  }
  return [...files].filter(name => uses(read(inside(root, name), null))).sort();
}
module.exports = {materialUsage};
