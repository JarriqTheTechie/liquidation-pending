// Exercise graphics authoring in a disposable native Studio project, including offline previews.
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {_electron}=require('playwright-core');
const {parseArgs}=require('node:util');
const {values}=parseArgs({options:{exe:{type:'string'},dev:{type:'boolean'}}});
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
    await button('Shaders').click();
    await p.getByLabel('File name',{exact:true}).fill('test-effect');
    await p.getByLabel('Shader type',{exact:true}).selectOption('screen');
    await p.getByLabel(/^Start from/).selectOption('Underwater');
    assert.match(await p.getByLabel(/^Fragment body/).inputValue(),/sample_at/);
    await p.getByLabel('Shader type',{exact:true}).selectOption('object');
    await p.getByLabel(/^Start from/).selectOption('Outline');
    assert.match(await p.getByLabel(/^Fragment body/).inputValue(),/texel_size/);
    await p.getByLabel(/^Start from/).selectOption('Color separation');
    await button('Compile & save').click();
    await p.getByText('Material compiled and saved.',{exact:true}).waitFor();
    if(starter==='bellhop'){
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
      await p.getByText('Shader includes',{exact:true}).click();
      await p.getByLabel('Helper path').fill('shaders/color.hlsli');
      await p.getByLabel('Helper declarations').fill('float4 shift(float4 c) { return c.bgra; }');
      await button('Compile & save helper').click();await p.getByText('Shader helper saved.',{exact:true}).waitFor();
      await p.getByLabel(/^Fragment body/).fill('#include "color.hlsli"\nreturn shift(color);');
      await button('Compile & save').click();await p.getByText('Material compiled and saved.',{exact:true}).waitFor();
      await p.getByRole('combobox',{name:/^Material(?:\s|$)/}).selectOption('');
      await p.getByLabel('File name',{exact:true}).fill('second');
      await p.getByRole('combobox',{name:/^Shader source(?:\s|$)/}).selectOption('shaders/test-effect.hlsl');
      await p.waitForFunction(()=>document.querySelector('.shader-materials textarea')?.value.includes('shift(color)'));
      await p.getByText('Named uniforms',{exact:true}).click();
      await p.getByLabel('Uniform name').fill('velocity');await p.getByLabel('Uniform type').selectOption('vec2');
      await button('Add uniform').click();
      await button('Compile & save').click();await p.getByText('Material compiled and saved.',{exact:true}).waitFor();
      assert.deepEqual(JSON.parse(fs.readFileSync(path.join(folder,'materials/second.material.json'),'utf8')).uniforms,
        [{name:'velocity',type:'vec2'}]);
      await p.getByRole('combobox',{name:/^Material(?:\s|$)/}).selectOption('materials/test-effect.material.json');
      await p.waitForFunction(()=>document.querySelector('.shader-materials select')?.value==='materials/test-effect.material.json');
    }
    await button('Preview shader').click();
    await p.getByRole('img',{name:'Native shader preview'}).waitFor();
    await button('Preview original').click();
    await p.getByText(/^Original artwork rendered on /).waitFor();
    await button('Add to camera').click();
    await p.getByLabel('Camera target').selectOption('right');
    await p.getByLabel('Apply effect').selectOption('after_hud_effects');
    await button('Add to camera').click();
    await button('Make unique').click();
    await p.locator('.shader-materials select option[value="materials/test-effect-copy.material.json"]').waitFor({state:'attached'});
    await button('Rendering').click();
    await p.getByLabel('Rendering object').selectOption('directional');
    await button('Add directional light').click();
    await p.getByLabel('Intensity',{exact:true}).fill('0.7');
    await p.getByLabel('Rendering object').selectOption('emitters');
    await button('Add particle emitter').click();
    await p.getByLabel('Preview time (s)',{exact:true}).fill('1');
    await p.getByLabel('Split camera preview').check();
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
(async()=>{await verify('bellhop');await verify('adventure');})().catch(e=>{console.error(e);process.exitCode=1;});
