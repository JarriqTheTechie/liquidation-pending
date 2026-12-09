const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { promisify } = require('node:util');
const { execFile } = require('node:child_process');
const { ArtStore } = require('./desktop/art.cjs');
const { CodexClient } = require('./desktop/codex.cjs');

async function electronFixture() {
  const { app, BrowserWindow, nativeImage } = require('electron');
  await app.whenReady();
  const work = fs.mkdtempSync(path.join(os.tmpdir(),'studio-references-'));
  try {
    const root = path.join(work,'project'), external = path.join(work,'external');
    fs.mkdirSync(root);
    fs.mkdirSync(external);
    const sprite = fs.readFileSync(path.join(__dirname,'../engine/example/depot/art/parcel.png'));
    const pngPath = path.join(external,'takeoff.png');
    fs.writeFileSync(pngPath,sprite);
    const jpgPath = path.join(external,'composition.JPG');
    fs.writeFileSync(jpgPath,nativeImage.createFromBuffer(sprite).toJPEG(90));
    const webpPath = path.join(external,'palette.webp');
    const win = new BrowserWindow({show:false,webPreferences:{sandbox:true,nodeIntegration:false,contextIsolation:true}});
    try {
      await win.loadURL('about:blank');
      const webp = await win.webContents.executeJavaScript(`(() => {
        const c=document.createElement('canvas'); c.width=3;c.height=2;
        c.getContext('2d').fillRect(0,0,3,2); return c.toDataURL('image/webp').split(',')[1];
      })()`);
      fs.writeFileSync(webpPath,Buffer.from(webp,'base64'));
    } finally { win.destroy(); }
    const requests = [];
    const provider = { generate: async request => {
      requests.push(request);
      request.onProgress({stage:'generating',label:'Codex is generating the artwork',provider:{model:'fixture'}});
      return {bytes:sprite,model:'fixture',effort:'low',generationId:'offline-test'};
    }};
    const open = () => new ArtStore(root,path.join(work,'styles'),s=>'preview/'+s,provider,'depot');
    let art = open();
    const refs = await art.importReferences([pngPath,jpgPath,webpPath],nativeImage);
    assert.equal(refs.length,3);
    assert.equal(refs[2].width,3);
    assert.deepEqual((await art.importReferences([pngPath,pngPath],nativeImage)).map(r=>r.id),[refs[0].id]);
    fs.rmSync(external,{recursive:true});
    art = open();
    for (const ref of art.catalog().requestReferences) {
      assert.equal(ref.url,'preview/'+ref.file);
      assert.equal(nativeImage.createFromPath(path.join(root,ref.file)).isEmpty(),false);
    }
    const bad = path.join(work,'bad.jpg');
    fs.writeFileSync(bad,sprite);
    await assert.rejects(art.importReferences([bad],nativeImage), /format/);
    await assert.rejects(art.importReferences(Array(7).fill(bad),nativeImage), /six/);
    fs.writeFileSync(bad,'not an image');
    await assert.rejects(art.importReferences([bad],nativeImage),/format/);
    const big = path.join(work,'large.png'), oversized = Buffer.from(sprite);
    oversized.writeUInt32BE(9000,16);
    fs.writeFileSync(big,oversized);
    await assert.rejects(art.importReferences([big],nativeImage), /megapixels/);
    assert.equal(art.catalog().requestReferences.length,3);
    fs.mkdirSync(path.join(root,'art'));
    fs.writeFileSync(path.join(root,'art/style.png'),sprite);
    const style = art.saveStyle({id:'test-style',name:'Dock lights',references:['art/style.png']});
    const stages = [];
    const placement = {kind:'sprite',room:'sorting'};
    const request = {target:'art/collectible.png',prompt:'Draw a test pickup',styleId:style.id,placement,
      requestReferenceIds:[refs[1].id,refs[2].id],width:16,height:16};
    const batch = await art.generateBatch([{...request, transparent:true}], nativeImage,
      (_index, _total, _target, event) => { if (event) stages.push(event); });
    assert.equal(batch.length, 1);
    const [first] = batch;
    assert.equal(first.transparent, true);
    assert.deepEqual([first.width, first.height], [16, 16]);
    assert.deepEqual(stages.map(e=>e.stage),['preparing','generating','processing','saving']);
    assert(stages.every(e=>e.elapsedMs>=0 && !Object.hasOwn(e,'percent')));
    assert.deepEqual(first.requestReferences.map(r=>r.name),['composition.JPG','palette.webp']);
    assert.deepEqual(first.styleReferences,style.references);
    assert.equal(first.baseReference,null);
    assert.deepEqual(open().catalog().versions.find(row=>row.id===first.id).placement,placement);
    const revised = await art.generate({...request,placement:undefined,versionId:first.id,requestReferenceIds:[refs[0].id]},nativeImage);
    assert.deepEqual(revised.placement,placement);
    assert.deepEqual(requests[1].images.map(f=>path.relative(root,f).replaceAll('\\','/')),
      [first.file,refs[0].file,...style.references]);
    assert.equal(revised.parentId,first.id);
    assert.equal(revised.baseReference,first.file);
    art.adopt({versionId:revised.id});
    const state=open().catalog();
    assert.equal(state.active[request.target],revised.id);
    assert.equal(state.versions.find(v=>v.id===revised.id).requestReferences[0].name,'takeoff.png');
    const sourcePixels = nativeImage.createFromBuffer(sprite).toBitmap();
    const colors = bytes => new Set(Array.from({length:bytes.length/4}, (_,i)=>bytes.readUInt32LE(i*4)));
    const palette = colors(sourcePixels);
    const crisp = await art.generate({...request,width:71,height:47},nativeImage);
    const pixelColors = colors(nativeImage.createFromPath(path.join(root,crisp.file)).toBitmap());
    assert([...pixelColors].every(color=>palette.has(color)));
    fs.writeFileSync(path.join(root,'game.json'),JSON.stringify({artProfile:'hand-painted'}));
    const nativeSize = nativeImage.createFromBuffer(sprite).getSize();
    const nativeDraft = await art.generate({...request,width:71,height:47},nativeImage);
    assert.deepEqual({width:nativeDraft.width,height:nativeDraft.height},nativeSize);
    assert.deepEqual({width:nativeDraft.sourceWidth,height:nativeDraft.sourceHeight},nativeSize);
    assert.equal(nativeDraft.sourceURL,'preview/'+nativeDraft.sourceFile);
    assert.equal(nativeDraft.generationMethod,'image');
    assert.equal(nativeDraft.request.resizeOutput,false);
    assert.deepEqual(fs.readFileSync(path.join(root,nativeDraft.file)),sprite);
    const smooth = await art.generate({...request,width:71,height:47,resizeOutput:true},nativeImage);
    const paintedColors = colors(nativeImage.createFromPath(path.join(root,smooth.file)).toBitmap());
    assert([...paintedColors].some(color=>!palette.has(color)));
    assert.deepEqual([smooth.width,smooth.height],[71,47]);
    assert.deepEqual(fs.readFileSync(path.join(root,smooth.sourceFile)),sprite);
    const revisedPaint = await art.generate({prompt:'Revise the painted colors',versionId:smooth.id},nativeImage);
    assert.deepEqual({width:revisedPaint.width,height:revisedPaint.height},nativeSize);
    assert.equal(revisedPaint.target,smooth.target);
    assert.equal(revisedPaint.request.artProfile,'hand-painted');
    assert.equal(revisedPaint.request.width,undefined);
    await assert.rejects(art.generate({prompt:'Missing resize dimensions',resizeOutput:true},nativeImage),/dimensions/);
    await assert.rejects(art.generate({...request,requestReferenceIds:['missing']},nativeImage),/missing/);
    const vectorRequests=[];
    provider.propose=async packet=>{
      vectorRequests.push(packet);
      return {model:'fixture',effort:'low',data:{gradients:[],layers:[{id:'hood',transform:'',paths:[
        {id:'brass',d:'M 2 20 Q 9 2 28 12 L 20 25 Z',fill:'#aa7722',stroke:'none',strokeWidth:0}]}]}};
    };
    const svgRequest={...request,target:'art/keeper.svg',artProfile:'vector',width:48,height:48};
    const draft=await art.generate(svgRequest,nativeImage);
    assert.equal(vectorRequests[0].images.length,3);
    assert.match(draft.file,/\.svg$/);
    assert(!fs.existsSync(path.join(root,svgRequest.target)));
    art.adopt({versionId:draft.id});
    const before=art.readVector(svgRequest.target);
    assert(before.source.includes('id="hood"')&&before.source.includes('id="brass"'));
    art.saveVector({...before,target:svgRequest.target,source:before.source.replace('#aa7722','#2244bb')});
    assert.throws(()=>art.saveVector({...before,target:svgRequest.target}),/changed on disk/);
    const changed=art.readVector(svgRequest.target);
    assert(changed.source.includes('#2244bb'));
    assert.throws(()=>art.saveVector({target:svgRequest.target,revision:changed.revision,
      source:changed.source.replace('</svg>','<image id="foreign"/></svg>')}), /foreign/);
    const second=await art.generate({...svgRequest,baseAsset:svgRequest.target},nativeImage);
    assert(vectorRequests[1].prompt.includes('#2244bb'));
    assert(vectorRequests[1].images.every(f=>f.endsWith('.png')&&fs.existsSync(f)));
    assert.equal(art.readVector(svgRequest.target).revision,changed.revision);
    art.adopt({versionId:second.id});
    assert.equal(art.readVector(svgRequest.target).revision,before.revision);
    const policy={model:'gpt-6.2-astra',effort:'ultra',quality:'HIGH-RESOLUTION, HIGH-FIDELITY ASSETS ONLY.'};
    fs.writeFileSync(path.join(root,'game.json'),JSON.stringify({starter:'adventure',artProfile:'vector',assetGeneration:policy}));
    const boards=path.join(root,'.studio/asset-generation/references');
    fs.mkdirSync(boards,{recursive:true});
    fs.writeFileSync(path.join(boards,'a.png'),sprite);
    fs.copyFileSync(path.join(root,refs[2].file),path.join(boards,'b.png'));
    // Repeating direction, project, preset, current and imported images produces two unique attachments.
    const sameBoard=await art.importReferences([path.join(boards,'a.png')],nativeImage);
    const expected=art.catalog().directionReferences;
    assert.deepEqual(expected.map(r=>r.name),['a.png','b.png']);
    assert.equal((await art.addDirection([path.join(boards,'a.png')],nativeImage)).length,2);
    assert.equal(art.defaults({...policy,model:'wrong',effort:'low'}).model,policy.model);
    const locked={...svgRequest,model:'wrong',effort:'low',baseAsset:'art/style.png',references:['art/style.png'],requestReferenceIds:[sameBoard[0].id]};
    await assert.rejects(art.generate(locked,nativeImage),/confirm/);
    const bitmapRequest = {...locked,target:'art/direction-test.png'};
    await assert.rejects(art.generate(bitmapRequest,nativeImage),/confirm/);
    const illustration=(await provider.propose({})).data;
    const lockedRequest = packet => {
      assert.equal(packet.model,policy.model);assert.equal(packet.effort,policy.effort);
      assert(packet.prompt.includes(policy.quality));
      assert.deepEqual(packet.images.map(f=>fs.readFileSync(f)),expected.map(r=>fs.readFileSync(path.join(root,r.file))));
    };
    provider.propose=async packet=>{
      lockedRequest(packet);
      assert(packet.vectorDraft);
      return {...policy,generationId:'test-render',data:illustration};
    };
    provider.generate=async packet=>{
      lockedRequest(packet);
      assert.equal(packet.vectorDraft,undefined);
      return {...policy,generationId:'test-image',bytes:sprite};
    };
    const verifiedVector=await art.generate({...locked,target:'art/direction-test.svg'},nativeImage);
    assert.equal(verifiedVector.generationId,'test-render');
    assert.equal(verifiedVector.generationMethod,'svg');
    assert(verifiedVector.sourceFile.endsWith('.svg'));assert.equal(verifiedVector.width,48);
    const verifiedImage=await art.generate(bitmapRequest,nativeImage);
    assert.equal(verifiedImage.generationId,'test-image');
    assert.equal(verifiedImage.generationMethod,'image');
    assert(verifiedImage.sourceFile.endsWith('.png'));
    assert.deepEqual({width:verifiedImage.width,height:verifiedImage.height},nativeSize);
    assert.deepEqual(fs.readFileSync(path.join(root,verifiedImage.file)),sprite);
    for (const verified of [verifiedVector,verifiedImage]) {
      assert.equal(verified.directionReferences.length,2);
      assert(verified.effectivePrompt.includes(policy.quality));
    }
    const {draftAdventure}=require('./desktop/adventure.cjs');
    let validated='';
    const service=async command=>{validated=command;};
    async function review(request,dataResult){
      return draftAdventure({root},{prompt:'Fixture request',model:'wrong',effort:'low',...request},{propose:async packet=>{
        assert.equal(packet.model,policy.model);assert.equal(packet.effort,policy.effort);assert(packet.prompt.includes(policy.quality));
        assert.deepEqual(packet.images,expected.map(r=>path.join(root,r.file)));return {...policy,data:dataResult};
      }},service);
    }
    const campaignDraft=await review({data:{settings:{startCash:5}},section:'settings'},
      {summary:'Starting cash',changes:[{id:'',table:'settings',operation:'upsert',fields:'{"startCash":15}'}]});
    assert.equal(campaignDraft.data.settings.startCash,15);assert.equal(validated,'adventure-inspect');
    const actorDraft=await review({data:{rig:{version:1},controller:{}},
      actor:{slot:'rig',campaign:{presentation:{rig:'rigs/player.json',controller:'controllers/player.json'}}}},
      {summary:'Rig update',source:'{"version":1,"clips":{}}'});
    assert.deepEqual(actorDraft.data.rig.clips,{});assert.equal(validated,'adventure-motion-inspect');
    assert.equal(art.removeDirection(expected[1]).length,1);
    assert.throws(()=>art.removeDirection(expected[1]),/changed/);
    art.removeDirection(expected[0]);
    await assert.rejects(art.generate(locked,nativeImage),/Add an art direction reference/);
    console.log('Reference import, preview, draft, revise, adopt and provenance passed.');
  } finally { fs.rmSync(work,{recursive:true,force:true,maxRetries:3}); }
}

if (process.versions.electron) {
  const { app } = require('electron');
  app.on('window-all-closed', () => {});
  electronFixture().then(()=>app.exit(0),e=>{console.error(e);app.exit(1);});
} else {
  const test = require('node:test');
  const electron = require('electron');
  test('raster references and editable SVG revisions survive deleting originals and restarting Studio', async () => {
    const {stdout} = await promisify(execFile)(electron,[__filename],{timeout:120000,windowsHide:true});
    assert.match(stdout,/provenance passed/);
  });
  test('provider progress follows actual session, turn and image item notifications', async () => {
    const client = new CodexClient();
    client.connect = async () => {};
    let includeGenerationId = true;
    client.call = async method => {
      switch (method) {
        case 'account/read': return {account:{type:'fixture'}};
        case 'model/list': return {data:[{model:'offline',displayName:'Offline',supportedReasoningEfforts:[{reasoningEffort:'low'}],defaultReasoningEffort:'low',isDefault:true}]};
        case 'thread/start': return {thread:{id:'thread'}};
        case 'turn/start': {
          setImmediate(()=>{
            const event = (method,extra) => client.job.event({method, params:{threadId:'thread',turnId:'turn',...extra}});
            event('turn/started',{turn:{id:'turn',status:'inProgress'}});
            event('item/started',{item:{type:'imageGeneration',id:'image',status:'inProgress'}});
            const bytes=fs.readFileSync(path.join(__dirname,'../engine/example/depot/art/parcel.png'));
            event('item/completed',{item:{type:'imageGeneration',id:'image',status:'completed',
              ...(includeGenerationId ? {generationId:'gen-1'} : {}), result:bytes.toString('base64')}});
            event('turn/completed',{turn:{id:'turn',status:'completed'}});
          });
          return {turn:{id:'turn'}};
        }
        default: assert.fail('Unexpected provider method '+method);
      }
    };
    const updates = [];
    const result = await client.generate({prompt:'fixture',images:[],onProgress:e=>updates.push(e)});
    assert.equal(result.generationId,'gen-1');
    assert.deepEqual(updates.map(e=>e.stage),
      ['connecting','authenticating','models','references','session','submitting','accepted','generating','receiving','reading']);
    assert.equal(updates.find(e=>e.stage==='receiving').provider.generationId,'gen-1');
    assert(updates.every(e=>!('percent' in e)));
    includeGenerationId = false;
    const fallback = await client.generate({prompt:'fixture',images:[]});
    assert.equal(fallback.generationId,'image');
  });
}
