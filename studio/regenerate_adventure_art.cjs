// Generate portable editable SVG sources with the project's pinned provider and visual reference.
const fs = require('node:fs');
const path = require('node:path');
const {createHash}=require('node:crypto');
const {CodexClient}=require('./desktop/codex.cjs');
const {inspectVectors}=require('./desktop/vector.cjs');
const {json,write}=require('./desktop/files.cjs');
const root=path.resolve(__dirname,'../proj'), store=path.join(root,'.studio/asset-generation');
const model='gpt-6.2-astra',effort='ultra',hash=b=>createHash('sha256').update(b).digest('hex');
const quality='HIGH-RESOLUTION, HIGH-FIDELITY ASSETS ONLY.';
const artDirection="Study every attached reference image as one art direction set, including both the crisp vector and hand-illustrated versions of the bank office, cutaway home, streets and waterfront. Use the vector versions for spatial clarity and the hand-inked versions for lively linework, color and finish. Begin each drawing from scratch. Create original premium storybook game art of contemporary Nassau: confident dark navy hand-inked outlines, saturated coral/teal/marigold Bahamian storefronts, warm limestone, expressive dark-skinned island characters, lush fronds, painted planes of turquoise and deep teal harbour water. Use shaped pools of light, irregular ink weight, expressive curves and fine cut-paper brush marks. Consistent elevated three-quarter view, warm sun from upper right, readable masses and silhouettes at normal play scale. Author as finished scalable vector production drawings with 4K-equivalent detail. The reference guides drawing style; each file is a separate game asset without HUD, embedded labels or frame.";
const schema={type:'object',additionalProperties:false,required:['assets'],properties:{assets:{type:'array',items:{
  type:'object',additionalProperties:false,required:['file','svg'],properties:{file:{type:'string'},svg:{type:'string'}}}}}};
const cast={mara:'confident local shopkeeper, ochre kerchief and turquoise dress',jules:'harbour pilot, navy work clothes and pale cap',
  inez:'experienced clinician, ivory overshirt and coral trousers',cal:'mechanic, cobalt work shirt and rust overalls',
  ben:'formal former bank colleague with tan jacket and glasses',sol:'resort concierge in hibiscus print and ivory slacks',
  pursuer:'arcade antagonist in plum windbreaker',boss:'broad late-campaign antagonist in indigo overcoat',pedestrian:'casual Nassau resident in a lively warm patterned shirt'};
function spec(name,w,h,water) {
  let guide;
  if(name.startsWith('district-')){
    guide='Seamless continuous outdoor ground plate only: NO buildings, cars, trees or characters, which are separate sprites. Preserve across-boundary streets and precisely place east-west road at y=200..286 across full width, north-south road x=275..365 across full height. Muted charcoal asphalt, inset limestone curbs, coral sidewalk pavers, concrete seams and intentional ground markings. Four building lots outside roads can carry subtler corresponding courtyard textures. ';
    guide+=water?'The water occupies this precise rectangle within this tile: '+JSON.stringify(water)+'. Paint layered wavelets and sun glints within that area.':'Use continuous land at the district edges.';
  } else if(name.startsWith('interior-')){
    const rooms={bank:'A Nassau financial office with tellers, potted palms, file cabinets and teal glass partitions, cream tiled floors, a central desk and two side bays. Closely study the two bank interior references.',safehouse:'Comfortable modest Nassau home with a saffron sofa, kitchen along the upper left, bedroom and bath at right, patterned rugs, ceiling fan and ornaments. Closely study the two cutaway apartment references.',shop:'Contemporary Nassau neighbourhood shop with shelves, fresh produce, an inviting teal counter and warm crates. Carry the bank and apartment references for perspective, local details and light into a new retail interior.'};
    guide='Complete distinct illustrated interior environment filling this design box, viewed from above and slightly from the front like a dollhouse stage. '+rooms[name.slice(9)]+' Leave open walking space toward the middle front. No people, UI, lettering, floating labels or exterior roof. Clear furniture and attractive graphic cast shadows.';
  } else if(name.startsWith('building-')) {
    guide='Single distinctive occupied building on transparent ground. South-facing facade. Roofline near y=9; south steps at y=130, building body fits x=9..208. High oblique perspective as in the attached storefronts, legible shutters, eaves, door, roof folds, shaded side and planted detail. Give this specific business an identifiable original silhouette, colorway and a pictorial sign. Avoid lettering.';
  } else if(name.startsWith('vehicle-')){
    guide='One vehicle on transparent ground, long axis horizontal, NOSE points RIGHT. Elevated top-down with modest visible near-facing side. Fit the viewBox tightly. Paint tires or wake, reflections, bodywork, crisp contour lines. Clearly distinct vehicle class.';
  } else if(name.startsWith('person-')){
    guide='Single full-body character facing mostly forward/right in 3/4, grounded feet centered at bottom; transparent elsewhere. Match the recognizable proportions, eyes, hands and clothing of the supplied illustrated game. Character: '+cast[name.slice(7)]+'.';
  } else if(name.startsWith('banker-')){
    guide='Single articulated character cutout, transparent elsewhere. Fit part tightly onto existing skeleton. Banker is an expressive dark-skinned Bahamian man with short close curls. Original professional navy suit, warm pale shirt and gold tie accent; casual variant has a teal tropical shirt. Vertically upright part, top is shoulder/hip for limbs, matching game proportions. Draw only the named body part, no other body parts. Face looks forward/three-quarter right.';
  } else guide='Single named promenade prop on transparent background, matching approved detailed island art style and elevated perspective. No unrelated scenery. The marker is a clearly visible golden mission diamond.';
  return {file:name+'.svg',viewBox:[0,0,w,h],intrinsic:[w,h],brief:guide};
}
function expected() {
  const dimensions=JSON.parse(fs.readFileSync(path.join(store,'geometry.json'),'utf8'));
  return Object.entries(dimensions).sort(([a],[b])=>a.localeCompare(b)).map(([name,row])=>
    spec(name.slice(0,-4),row.width,row.height,row.water));
}
async function main() {
  const referenceDirectory=path.join(store,'references');
  const names=fs.readdirSync(referenceDirectory).filter(f=>/\.(png|jpeg|jpg|webp)$/i.test(f)).sort();
  if(!names.length)throw Error('Place the project art direction images in '+referenceDirectory);
  const references=names.map(name=>path.join(referenceDirectory,name));
  const inputs=references.map((file,i)=>({name:names[i],sha256:hash(fs.readFileSync(file))}));
  const refHash=hash(JSON.stringify(inputs));
  const tracker=path.join(store,'svg'); fs.mkdirSync(tracker,{recursive:true});
  const directory=path.join(store,'sources');fs.mkdirSync(directory,{recursive:true});
  const items=expected().filter(spec=>{
    const log=path.join(tracker,spec.file+'.json'), output=path.join(root,'art',spec.file);
    if(!fs.existsSync(log)||!fs.existsSync(output))return true;
    const r=JSON.parse(fs.readFileSync(log,'utf8'));
    return r.model!==model || r.effort!==effort || r.reference!==refHash || r.sha256!==hash(fs.readFileSync(output));
  });
  const jobs=[];
  for(const prefix of ['interior-','district-','building-','vehicle-','person-','banker-','']){
    const same=items.filter(i=>prefix ? i.file.startsWith(prefix) : !/^(interior|district|building|vehicle|person|banker)-/.test(i.file));
    const n=['district-','interior-'].includes(prefix)?1:2;
    for(let i=0;i<same.length;i+=n)jobs.push(same.slice(i,i+n));
  }
  const failures=[];
  async function worker(){
    const client=new CodexClient();
    try{
      const models=await client.models();
      if(!models.find(m=>m.id===model)?.efforts.includes(effort))throw Error('Required Astra Ultra provider unavailable.');
      let batch;
      while((batch=jobs.shift())){
        const prompt=[quality,artDirection,
          'Return one complete self-contained SVG XML string per named file. Original art, editable named semantic groups. Supported tags: svg, title, desc, defs, g, path, rect, circle, ellipse, line, polyline, polygon, linearGradient, stop. Use inline SVG presentation attributes. Keep group elements free of opacity; assign fill-opacity or stroke-opacity on individual leaf shapes. Gradients use pad spread only. Omit accessibility or editor metadata attributes and namespaces except the standard SVG namespace. Separate arc flags and arc coordinates with spaces, or use cubic curves. No CSS, filters, textures, text elements, masks, clipPath, symbols, references to external files or use elements. Stroke and fill may use hex colors, none or local linear gradients. Use explicit width, height and viewBox exactly as in the spec to preserve rig and map registration; native rendering is resolution-independent. Match drawn silhouettes, foreshortening, material detail and strong color separation. Do not place a rectangular background on individual sprite assets.',
          JSON.stringify(batch)].join('\n');
        let error='';
        for(let attempt=0;attempt<3;attempt++)try{
          const actualPrompt=prompt+(error?'\nThe preceding response could not be used: '+error.slice(0,900)+'. Return complete fresh compliant art.':'');
          const response=await client.propose({model,effort,images:references,vectorDraft:true,prompt:actualPrompt,schema});
          if(response.model!==model||response.effort!==effort||!response.generationId)throw Error('Missing required model provenance.');
          const assets=response.data.assets;
          if(assets.length!==batch.length)throw Error('Return every requested file exactly once.');
          const produced=batch.map(spec=>{
            const asset=assets.find(a=>a.file===spec.file);
            if(!asset||typeof asset.svg!=='string')throw Error('Missing '+spec.file);
            return {name:spec.file,bytes:Buffer.from(asset.svg.trim()+'\n')};
          });
          const dims=inspectVectors(produced);
          for(const [i,d] of dims.entries())if(d.width!==batch[i].intrinsic[0]||d.height!==batch[i].intrinsic[1])throw Error('Keep exact intrinsic dimensions for '+batch[i].file);
          for(const {name,bytes} of produced){
            const sha256=hash(bytes), asset='art/'+name, content='sources/'+sha256+'.svg';
            write(path.join(store,content),bytes);
            write(path.join(root,asset),bytes);
            json(path.join(tracker,name+'.json'),{model,effort,generationId:response.generationId,asset,sha256,
              reference:refHash,references:inputs,quality,prompt:actualPrompt,source:content});
          }
          console.log('Astra Ultra approved:',batch.map(x=>x.file).join(', '));error='';break;
        }catch(e){error=e.message;console.error('Asset batch retry:',batch[0].file,error.slice(0,220));}
        if(error)failures.push(batch.map(x=>x.file).join(', ')+': '+error);
      }
    }finally{client.close();}
  }
  console.log('Astra Ultra:',items.length,'editable vector assets;',jobs.length,'reference-guided requests.');
  await Promise.all(Array.from({length:Math.min(8,jobs.length)},worker));
  if(failures.length)throw Error(failures.join('\n'));
}
main().catch(e=>{console.error(e);process.exitCode=1;});
