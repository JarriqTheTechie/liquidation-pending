const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { ArtStore } = require('./desktop/art.cjs');
const { json, inside, artworkInfo, write } = require('./desktop/files.cjs');
const { inspectVectors } = require('./desktop/vector.cjs');
const { directionReferences } = require('./desktop/art-direction.cjs');

function indexArtwork(root) {
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'nassau-styles-'));
  try {
    const art = new ArtStore(root,temporary,f=>f,null,'adventure');
    const gallery = directionReferences(root).map(row=>({...row,file:art.pinReference(row.file)}));
    const state = art.state();
    const style = state.styles.find(s=>s.id==='nassau-ink');
    const records = inside(root,'.studio/asset-generation/svg');
    const entries = fs.readdirSync(records).sort().map(f=>{
      const resolved=path.join(records,f);
      const row=JSON.parse(fs.readFileSync(resolved,'utf8'));
      return {target:row.asset,source:'.studio/asset-generation/'+row.source,created:fs.statSync(resolved).mtime.toISOString(),
        prompt:row.prompt,generationId:row.generationId,sha256:row.sha256,model:row.model,effort:row.effort,quality:row.quality};
    });
    const fontReceipt=inside(root,'.studio/asset-generation/outputs/ui--letterforms.png.json');
    const font=JSON.parse(fs.readFileSync(fontReceipt,'utf8'));
    const fontSources=font.sources.map(ref=>JSON.parse(fs.readFileSync(inside(root,'.studio/asset-generation/'+ref.record),'utf8')));
    const fontSource='.studio/asset-generation/sources/'+font.sha256+'.png';
    write(inside(root,fontSource),fs.readFileSync(inside(root,font.asset)));
    entries.push({target:font.asset,source:fontSource,created:fs.statSync(fontReceipt).mtime.toISOString(),
      prompt:fontSources[0].prompt,generationId:fontSources[0].generationId,generationIds:fontSources.map(r=>r.generationId),
      sha256:font.sha256,model:font.model,effort:font.effort,quality:font.quality});
    inspectVectors(entries.filter(row=>row.target.endsWith('.svg')).map(row=>({
      name:row.target,bytes:fs.readFileSync(inside(root,row.source))
    })));
    for(const {target,source,created,prompt,generationId,generationIds,sha256,model,effort,quality} of entries) {
      const bytes=fs.readFileSync(inside(root,source));
      if(createHash('sha256').update(bytes).digest('hex')!==sha256)throw Error('Original source changed: '+target);
      const id='astra-'+sha256;
      if(state.versions.some(record=>record.id===id && record.target===target))continue;
      const {width,height,alpha}=artworkInfo(bytes,target);
      state.versions.push({id,target,created,file:source,sourceFile:source,model,effort,generationId,generationIds,quality,
        effectivePrompt:prompt,prompt,parentId:state.active[target]||null,styleId:style.id,styleSnapshot:style,
        width,height,alpha,requestReferences:gallery,directionReferences:gallery,references:gallery.map(r=>r.file)});
      state.active[target]=id;
    }
    state.defaults={...state.defaults,model:'gpt-6.2-astra',effort:'ultra',styleId:style.id};
    json(art.file,state);
    console.log('Registered',entries.length,'production artworks and their references in Studio history.');
  } finally {
    fs.rmSync(temporary,{recursive:true,force:true});
  }
}
if(require.main===module)indexArtwork(fs.realpathSync(process.argv[2]||path.join(__dirname,'../proj')));
module.exports={indexArtwork};
