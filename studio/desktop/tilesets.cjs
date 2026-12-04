const fs = require('node:fs');
const {inside, read, artwork, artworkInfo} = require('./files.cjs');
const {contents} = require('./edits.cjs');

const resourceName = /^tilesets\/[a-z0-9][a-z0-9_-]{0,59}\.json$/;

function readTileSets(root) {
  const folder = inside(root,'tilesets');
  if (!fs.existsSync(folder)) return {};
  const sets = {};
  for (const entry of fs.readdirSync(folder,{withFileTypes:true})) {
    const name = 'tilesets/'+entry.name;
    if (entry.isFile() && resourceName.test(name)) sets[name]=read(inside(root,name));
  }
  return sets;
}

function resolveTileSets(document,sets) {
  for (const node of document.world2d?.entities ?? []) {
    if (node.kind!=='tile_layer'||!node.tileset_source) continue;
    const definition=sets[node.tileset_source];
    if (!definition) throw Error('Missing TileSet: '+node.tileset_source);
    node.tileset=structuredClone(definition);
  }
  return document;
}

function tileSetEdits(root,changes=[]) {
  return changes.map(({name,before,after})=>{
    if (!resourceName.test(name)) throw Error('Use a project TileSet in tilesets/.');
    const file=inside(root,name);
    if (JSON.stringify(read(file,null))!==JSON.stringify(before)) throw Error('TileSet changed on disk. Reopen the project before saving '+name);
    if (after!==null) {
      const {texture,tile_width,tile_height,tiles}=after;
      if (after.version!==1 || ![tile_width,tile_height].every(n=>Number.isInteger(n)&&n>0) || !Array.isArray(tiles)||!tiles.length)
        throw Error('Invalid TileSet dimensions or palette in '+name);
      const dimensions=artworkInfo(fs.readFileSync(artwork(root,texture)),texture);
      const ids=new Set(tiles.map((tile,index)=>tile.id??index+1));
      if(ids.size!==tiles.length||[...ids].some(id=>!Number.isSafeInteger(id)||id<1))throw Error('Tile IDs must be distinct positive integers.');
      for(const pair of [after.atlas_margin??[0,0],after.atlas_spacing??[0,0]])
        if(!Array.isArray(pair)||pair.length!==2||pair.some(n=>!Number.isInteger(n)||n<0))throw Error('Invalid atlas margin or spacing.');
      for(const [key,rows] of Object.entries(after.stamps??{})){
        if(!key.trim()||!Array.isArray(rows)||!rows.length||!rows[0]?.length||rows.some(row=>!Array.isArray(row)||row.length!==rows[0].length||
          row.some(id=>id!==0&&!ids.has(id))))throw Error('Tile stamp needs a rectangle of existing tile IDs.');
      }
      for (const {region,collision,terrain,connections=0,collision_polygon:polygon} of tiles) {
        if (!region || !['empty','solid','top'].includes(collision) || (terrain!==undefined&&typeof terrain!=='string') ||
            !Number.isInteger(connections)||connections<0||connections>15 ||
            ![region.x,region.y,region.width,region.height].every(Number.isInteger) || region.x<0||region.y<0||region.width<1||region.height<1 ||
            region.x+region.width>dimensions.width || region.y+region.height>dimensions.height) throw Error('Invalid tile in '+name);
        if(polygon!==undefined){
          if(collision!=='solid'||!Array.isArray(polygon)||polygon.length<3||
              polygon.some(p=>!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite)||p[0]<0||p[0]>tile_width||p[1]<0||p[1]>tile_height))
            throw Error('Invalid tile collision outline in '+name);
          let winding=0;
          for(let i=0;i<polygon.length;i++){
            const [x,y]=polygon[i],next=(i+1)%polygon.length,[u,v]=polygon[next];
            for(let j=0;j<polygon.length;j++)if(j!==i&&j!==next){
              const [px,py]=polygon[j],side=Math.sign((u-x)*(py-y)-(v-y)*(px-x));
              if(!side||winding&&side!==winding)throw Error('Outline must be a convex boundary in '+name);
              winding=side;
            }
          }
        }
      }
    }
    return {name,before:contents(file),after:after===null?null:JSON.stringify(after,null,2)+'\n'};
  });
}
module.exports={readTileSets,resolveTileSets,tileSetEdits};
