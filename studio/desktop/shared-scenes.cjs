const fs=require('node:fs');
const path=require('node:path');
const {inside,read,write}=require('./files.cjs');

// Catalog instances retain ordinary project-relative paths, including in a portable export.
// The canonical source remains in its owning scene. Copies live in a reserved subdirectory.
function synchronize(root,catalog){
  for(const scene of catalog.scenes){
    const directory=inside(inside(root,scene.project),'emitters');
    if(!fs.existsSync(directory))continue;
    for(const entry of fs.readdirSync(directory,{withFileTypes:true})){
      if(!entry.isFile() || !entry.name.endsWith('.emitter.json'))continue;
      const file='emitters/'+entry.name;
      if(!(catalog.shared??=[]).some(item=>item.owner===scene.id && item.file===file))
        catalog.shared.push({owner:scene.id,file});
    }
  }
  for(const shared of catalog.shared??[]){
    const owner=catalog.scenes.find(scene=>scene.id===shared.owner);
    if(!owner)throw Error('The shared scene source has no catalog owner.');
    const source=inside(root,owner.project),files=new Map(),visiting=new Set();
    function collect(file){
      if(!/\.(json|png|svg|hlsli?)$/i.test(file) || /[:\r\n\0]/.test(file) || path.isAbsolute(file) ||
          file.split(/[\\/]/).includes('..') || !fs.existsSync(inside(source,file)))return file;
      const slash=file.indexOf('/'),ext=path.extname(file).toLowerCase();
      const group=slash>0?file.slice(0,slash):ext==='.json'?'resources':'art';
      const relative=group+'/catalog-shared/'+owner.id+'/'+(slash>0?file.slice(slash+1):file);
      if(files.has(relative))return relative;
      if(visiting.has(file))throw Error('Circular shared scene reference: '+file);
      visiting.add(file);
      let bytes=fs.readFileSync(inside(source,file));
      if(ext==='.json'){
        const data=JSON.parse(bytes);
        function references(value){
          if(Array.isArray(value))return value.map(references);
          if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,references(v)]));
          return typeof value==='string' && /\.(?:json|png|svg|hlsli?)$/i.test(value) ? collect(value) : value;
        }
        const mapped=references(data);
        if(data.format==='sprite-material-1' && data.sourceDigests) {
          mapped.sourceDigests=Object.fromEntries(Object.entries(data.sourceDigests).map(([file,digest])=>[collect(file),digest]));
          mapped.catalogShaderPaths=Object.fromEntries(Object.keys(data.sourceDigests).map(file=>[collect(file),file]));
        }
        if(file===shared.file)mapped.catalogSource={owner:owner.id,file};
        bytes=Buffer.from(JSON.stringify(mapped,null,2)+'\n');
      }
      visiting.delete(file);files.set(relative,bytes);
      return relative;
    }
    if(!/^(?:scenes\/.+\.scene|emitters\/.+\.emitter)\.json$/.test(shared.file))throw Error('Choose a reusable scene or particle emitter resource.');
    collect(shared.file);
    for(const row of catalog.scenes){
      if(row.project===owner.project)continue;
      const target=inside(root,row.project);
      for(const [name,bytes] of files){
        const file=inside(target,name);
        if(!fs.existsSync(file)||!fs.readFileSync(file).equals(bytes))write(file,bytes);
      }
    }
  }
}
module.exports={synchronize};
