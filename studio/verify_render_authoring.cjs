// Exercise graphics authoring in a disposable native Studio project, including offline previews.
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {setTimeout:delay}=require('node:timers/promises');
const {_electron}=require('playwright-core');
const {parseArgs}=require('node:util');
const {values}=parseArgs({options:{exe:{type:'string'},dev:{type:'boolean'},'panel-only':{type:'boolean'},screenshots:{type:'string'}}});
const file='materials/test-effect.material.json';
const button=(scope,name)=>scope.getByRole('button',{name,exact:true});
async function showSource(page){
  const source=page.getByLabel(/^Fragment body/);
  if(!await source.isVisible())await page.locator('summary').filter({hasText:/^Shader source$/}).click();
  await source.waitFor();
}
async function addEffect(page,view,stage){
  await button(page,'Add effect').click();
  await page.getByRole('combobox',{name:/^Material to add/}).selectOption(file);
  await page.getByRole('combobox',{name:/^Camera target/}).selectOption(view);
  await page.getByRole('combobox',{name:/^Apply effect/}).selectOption(stage);
  await button(page,'Add to camera').click();
}
async function checkRoomPanel(page,app,folder){
  const surface=page.getByRole('region',{name:'Camera effects',exact:true});
  const before=surface.getByRole('group',{name:'test-effect · All game cameras · Before HUD',exact:true});
  const after=surface.getByRole('group',{name:'test-effect · Right split camera · After HUD',exact:true});
  const read=()=>JSON.parse(fs.readFileSync(path.join(folder,'levels','rooftops.json'),'utf8')).world2d.camera;
  async function saveAndCheck(wanted){
    await button(page,'Save project').click();
    for(let i=0;i<150;i++){
      const camera=read();
      if(JSON.stringify(camera?.effects??[])===JSON.stringify(wanted)&&
        camera?.view_effects?.right?.after_hud_effects?.[0]===file)return;
      await delay(40);
    }
    assert.fail('Saved camera should preserve the correct pre-HUD and split-camera assignments: '+JSON.stringify(read()));
  }
  await before.waitFor();await after.waitFor();
  await saveAndCheck([file]);
  // Reopening must expose the assigned effects directly, without opening a material editor.
  await button(page,'Lighting & Particles').click();
  await button(page,'Effects & Shaders').click();
  await before.waitFor();
  assert.equal(await page.getByLabel(/^Fragment body/).isVisible(),false);
  const remove=button(before,'Remove test-effect camera effect');
  for(const [width,height] of [[2213,650],[1024,720]]){
    await app.evaluate(({BrowserWindow},size)=>BrowserWindow.getAllWindows()[0].setContentSize(...size),[width,height]);
    await page.waitForFunction(w=>Math.abs(window.innerWidth-w)<=1,width);
    const metrics=await remove.evaluate(el=>{
      const body=el.closest('.editor-task-body'), box=el.getBoundingClientRect(), area=body.getBoundingClientRect();
      const hit=document.elementFromPoint(box.x+box.width/2,box.y+box.height/2);
      return {overflow:body.scrollWidth-body.clientWidth,visible:box.top>=area.top-1&&box.bottom<=area.bottom+1&&el.contains(hit)};
    });
    assert(metrics.overflow<=1,'Shader workspace overflows horizontally at '+width);
    assert(metrics.visible,'Remove should be visible immediately at '+width);
    if(values.screenshots){
      fs.mkdirSync(values.screenshots,{recursive:true});
      await page.screenshot({path:path.resolve(values.screenshots,'shader-panel-'+width+'.png')});
    }
  }
  await button(page,'Preview camera in viewport').click();
  const frame=page.getByRole('img',{name:'Rendered game camera'});
  await frame.waitFor();
  const withEffect=await frame.getAttribute('src');
  assert.match(withEffect,/^data:image\/png/);
  // The named camera material transforms visible pixels. Undo must restore this same frame.
  async function waitForFrame(src,match){
    await page.waitForFunction(({src,match})=>{
      const image=document.querySelector('img[alt="Rendered game camera"]');
      return image?.complete && image.naturalWidth>0 && (image.getAttribute('src')===src)===match;
    },{src,match});
  }
  await remove.focus();await page.keyboard.press('Enter');
  await before.waitFor({state:'hidden'});await after.waitFor();
  await waitForFrame(withEffect,false);
  const withoutEffect=await frame.getAttribute('src');
  await page.keyboard.press('Control+z');await before.waitFor();
  await waitForFrame(withEffect,true);
  await remove.click();await before.waitFor({state:'hidden'});
  await waitForFrame(withoutEffect,true);
  await saveAndCheck([]);
  assert(fs.existsSync(path.join(folder,file)),'Removing a camera effect should keep the library material.');
  await button(page,'Return to editing').click();
  await button(page,'Open test-effect material').click();
  await showSource(page);
  assert.equal(await page.getByLabel(/^Fragment body/).inputValue(),fs.readFileSync(path.join(folder,'shaders/test-effect.hlsl'),'utf8'));
  await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows()[0].setContentSize(1440,960));
}
async function verify(starter){
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),'studio-graphics-'));
  const folder=path.join(temp,'game');
  fs.cpSync(path.resolve(__dirname,'../engine/example',starter),folder,{recursive:true});
  const env={...process.env,STUDIO_CODEX:path.join(temp,'offline.exe')};delete env.ELECTRON_RUN_AS_NODE;
  const args=['--user-data-dir='+path.join(temp,'profile')];
  if(values.dev)args.push(__dirname);
  const exe=values.dev?require('electron'):path.resolve(values.exe??path.join(__dirname,'../dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe'));
  let app;
  try{
    app=await _electron.launch({executablePath:exe,args,env});
    await app.evaluate(({dialog,BrowserWindow},folder)=>{dialog.showOpenDialog=async()=>({canceled:false,filePaths:[folder]});
      BrowserWindow.getAllWindows()[0]?.setSize(1440,960);},folder);
    const p=await app.firstWindow();p.setDefaultTimeout(25000);
    const errors=[];p.on('pageerror',e=>errors.push(e.message));
    const button=name=>p.getByRole('button',{name,exact:true});
    await button('Open project').click();
    await button('Effects & Shaders').click();
    await p.getByRole('region',{name:'Camera effects',exact:true}).waitFor();
    await p.getByRole('region',{name:'Material library',exact:true}).waitFor();
    assert.equal(await p.getByLabel(/^Fragment body/).isVisible(),false);
    assert.equal(await p.getByLabel('File name',{exact:true}).isVisible(),false);
    await button('New material').focus();await p.keyboard.press('Enter');
    await p.getByLabel('File name',{exact:true}).fill('test-effect');
    await p.getByLabel('Shader type',{exact:true}).selectOption('screen');
    await p.getByLabel(/^Start from/).selectOption('Underwater');
    await p.getByRole('slider',{name:'Blue tint slider'}).waitFor();
    await p.getByText('Draft shader with AI',{exact:true}).waitFor();
    await showSource(p);
    assert.match(await p.getByLabel(/^Fragment body/).inputValue(),/sample_at/);
    await p.getByLabel('Shader type',{exact:true}).selectOption('object');
    await p.getByLabel(/^Start from/).selectOption('Outline');
    assert.equal(await p.getByLabel('Outline color',{exact:true}).getAttribute('type'),'color');
    assert.match(await p.getByLabel(/^Fragment body/).inputValue(),/texel_size/);
    await p.getByLabel(/^Start from/).selectOption('Color separation');
    await button('Compile & save').click();
    await p.getByText('Material compiled and saved.',{exact:true}).waitFor();
    if(starter==='bellhop'&&!values['panel-only']){
      const applied=path.join(folder,'materials','test-effect.material.json'),original=fs.readFileSync(applied,'utf8');
      await app.evaluate(({app:desktop})=>{
        const require=process.mainModule.require.bind(process.mainModule);
        const client=require(require('node:path').join(desktop.getAppPath(),'desktop','codex.cjs')).CodexClient;
        client.prototype.propose=async ({prompt})=>({data:{summary:'Reviewed shader draft.',
          source:prompt.includes('diagnostic fixture')?'return invalid_draft_symbol;':'return float4(color.bgr, color.a);'}});
      });
      await p.getByText('Draft shader with AI',{exact:true}).click();
      await p.getByLabel('Desired effect').fill('diagnostic fixture');await button('Generate draft').click();
      await p.getByRole('alert').filter({hasText:'invalid_draft_symbol'}).waitFor();
      assert.equal(fs.readFileSync(applied,'utf8'),original);
      await button('Discard draft').click();
      await p.getByLabel('Desired effect').fill('Swap red and blue');await button('Generate draft').click();
      await button('Use draft in shader editor').click();
      assert.equal(fs.readFileSync(applied,'utf8'),original);
      await button('Compile & save').click();
      await p.waitForFunction(()=>document.querySelector('.shader-materials output')?.textContent==='Material compiled and saved.');
      assert.match(fs.readFileSync(applied,'utf8'),/return float4\(color\.bgr/);
      await button('Undo material edit').click();await p.getByText('Material edit undone.',{exact:true}).waitFor();
      assert.equal(fs.readFileSync(applied,'utf8'),original);
      await showSource(p);
      await p.getByText('Shader includes',{exact:true}).click();
      await p.getByLabel('Helper path').fill('shaders/color.hlsli');
      await p.getByLabel('Helper declarations').fill('float4 shift(float4 c) { return c.bgra; }');
      await button('Compile & save helper').click();await p.getByText('Shader helper saved.',{exact:true}).waitFor();
      await p.getByLabel(/^Fragment body/).fill('#include "color.hlsli"\nreturn shift(color);');
      await button('Compile & save').click();await p.getByText('Material compiled and saved.',{exact:true}).waitFor();
      await button('New material').click();
      await p.getByLabel('File name',{exact:true}).fill('second');
      await showSource(p);
      await p.getByRole('combobox',{name:/^Shader source(?:\s|$)/}).selectOption('shaders/test-effect.hlsl');
      await p.waitForFunction(()=>document.querySelector('.shader-source textarea')?.value.includes('shift(color)'));
      await p.getByText('Named uniforms',{exact:true}).click();
      await p.getByLabel('Uniform name').fill('velocity');await p.getByLabel('Uniform type').selectOption('vec2');
      await button('Add uniform').click();
      await button('Compile & save').click();await p.getByText('Material compiled and saved.',{exact:true}).waitFor();
      assert.deepEqual(JSON.parse(fs.readFileSync(path.join(folder,'materials/second.material.json'),'utf8')).uniforms,
        [{name:'velocity',type:'vec2'}]);
      await button('Open test-effect material').click();
    }
    await button('Preview shader').click();
    await p.getByRole('img',{name:'Native shader preview'}).waitFor();
    await button('Preview original').click();
    await p.getByText(/^Original artwork rendered on /).waitFor();
    await addEffect(p,'all','effects');
    await addEffect(p,'right','after_hud_effects');
    if(starter==='bellhop'){
      await checkRoomPanel(p,app,folder);
      if(values['panel-only']){
        assert.deepEqual(errors,[]);
        console.log('Shader library, native preview, multi-stage assignments, viewport layout, removal and undo passed.');
        return;
      }
    }
    await button('Make unique').click();
    await button('Open test-effect-copy material').waitFor();
    await button('Lighting & Particles').click();
    await p.getByLabel('Rendering object').selectOption('directional');
    await button('Add directional light').click();
    await p.getByLabel('Intensity',{exact:true}).fill('0.7');
    await p.getByLabel('Rendering object').selectOption('emitters');
    await button('Add particle emitter').click();
    await p.getByRole('spinbutton',{name:'Preview time (s)',exact:true}).fill('1');
    await p.getByRole('checkbox',{name:'Split camera preview'}).check();
    await button('Preview camera in viewport').click();
    await p.getByRole('img',{name:'Rendered game camera'}).waitFor();
    assert.match(await p.getByRole('img',{name:'Rendered game camera'}).getAttribute('src'),/^data:image\/png/);
    await button('Return to editing').click();
    assert.deepEqual(errors,[]);
    console.log(starter+' graphics authoring and split preview passed');
  }finally{
    if(app)await app.close();
    fs.rmSync(temp,{recursive:true,force:true,maxRetries:5});
  }
}
(async()=>{await verify('bellhop');if(!values['panel-only'])await verify('adventure');})().catch(e=>{console.error(e);process.exitCode=1;});
