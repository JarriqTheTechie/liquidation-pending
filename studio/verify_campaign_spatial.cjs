const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {_electron}=require('playwright-core');
async function verify(){
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),'studio-campaign-spatial-')),root=path.join(temp,'Adventure');
  let app,page;
  try{
    fs.cpSync(path.join(__dirname,'../engine/example/adventure'),root,{recursive:true});
    fs.mkdirSync(path.join(root,'scenes'),{recursive:true});
    const source='scenes/marker.scene.json';
    fs.copyFileSync(path.join(__dirname,'../engine/example/depot/art/dispatch-sign.png'),path.join(root,'sign.png'));
    fs.writeFileSync(path.join(root,source),JSON.stringify({version:1,world2d:{transforms:[{}],entities:[
      {kind:'sprite',transform:0,name:'sign',texture:'sign.png',size:{x:60,y:32},pivot:{x:.5,y:.5}}]}}));
    const owner=path.join(root,'scene-projects','depot'),shared='scenes/catalog-shared/depot/sign.scene.json';
    fs.cpSync(path.join(__dirname,'../engine/example/depot'),owner,{recursive:true});fs.mkdirSync(path.join(owner,'scenes'),{recursive:true});
    fs.writeFileSync(path.join(owner,'scenes/sign.scene.json'),JSON.stringify({version:1,source:{room:'sorting',entity:'station-sign'},
      world2d:{transforms:[{}],entities:[{kind:'sprite',name:'station-sign',transform:0,texture:'art/dispatch-sign.png'}]}}));
    const catalog={version:1,start:'world',scenes:[{id:'world',name:'World',project:'.',starter:'adventure',portals:[]},
      {id:'depot',name:'Depot',project:'scene-projects/depot',starter:'depot',portals:[]}],shared:[{owner:'depot',file:'scenes/sign.scene.json'}]};
    fs.writeFileSync(path.join(root,'scene-catalog.json'),JSON.stringify(catalog));
    require('./desktop/shared-scenes.cjs').synchronize(root,catalog);
    const read=()=>JSON.parse(fs.readFileSync(path.join(root,'campaign.json'),'utf8'));
    const dev=process.argv[2]==='--dev',env={...process.env,STUDIO_CODEX:path.join(temp,'offline.exe')};delete env.ELECTRON_RUN_AS_NODE;
    app=await _electron.launch({executablePath:dev?require('electron'):path.resolve(process.argv[2]||'dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe'),
      args:[...(dev?[__dirname]:[]),'--user-data-dir='+path.join(temp,'profile')],env});
    await app.evaluate(({dialog,BrowserWindow},folder)=>{dialog.showOpenDialog=async()=>({canceled:false,filePaths:[folder]});
      const win=BrowserWindow.getAllWindows()[0];win.unmaximize();win.setContentSize(1530,1010);},root);
    page=await app.firstWindow();page.setDefaultTimeout(12000);
    const button=(label,scope=page)=>scope.getByRole('button',{name:label,exact:true});
    async function expand(label,parent=page){const details=parent.locator('details[data-task-section="'+label+'"]:visible').first();
      if(!await details.evaluate(el=>el.open))await details.locator(':scope > summary').click();return details;}
    async function saveUntil(test){
      await page.keyboard.press('Control+s');
      for(let i=0;i<140;i++){if(test(read()))return;await page.waitForTimeout(100);}
      throw Error('Saved campaign did not contain the expected changes. '+await page.locator('[role=status]').allTextContents());
    }
    await button('Open project').click();
    const map=page.getByLabel('Adventure world map',{exact:true}),assets=page.getByRole('region',{name:'Files & Sprites'});
    await button(source,assets).dblclick();await map.click({position:{x:180,y:130}});
    const inspector=page.getByRole('complementary',{name:'World inspector'});
    const movement=await expand('Movement controller',inspector);
    await movement.getByLabel('Movement',{exact:true}).selectOption('top-down');
    await movement.getByLabel('Driven by').selectOption('follow');await movement.getByLabel('Follow target').selectOption('player');
    const shape=await expand('Physics shape',inspector);await shape.getByLabel('Shape',{exact:true}).selectOption('circle');
    const branch=await expand('Reusable scene',inspector);const members=await expand('Instance overrides',branch);
    await members.getByLabel('Instance opacity').fill('0.4');await members.getByLabel('Instance opacity').press('Tab');
    const instance=campaign=>campaign.instances.find(i=>campaign.prefabs.find(p=>p.id===i.prefab)?.scene_asset===source);
    await saveUntil(c=>instance(c)?.overrides?.branch_overrides?.$root?.opacity===.4);
    const placed=instance(read());assert.equal(placed.overrides.motion.target,'player');assert.equal(placed.overrides.physics.shape.kind,'circle');
    await button('Player',page.getByRole('navigation',{name:'World tree',exact:true})).click();
    const player=await expand('Movement controller',inspector);await player.getByRole('combobox',{name:'Movement',exact:true}).selectOption('platformer');
    await saveUntil(c=>c.presentation.motion?.mode==='platformer');
    await button('Screens').click();
    const layout=await expand('HUD scene');await layout.getByRole('combobox',{name:'HUD scene',exact:true}).selectOption(source);
    const x=layout.getByLabel('HUD X');await x.fill('70');await x.press('Tab');
    const y=layout.getByLabel('HUD Y');await y.fill('50');await y.press('Tab');
    await saveUntil(c=>c.presentation.hudPosition?.y===50);assert.equal(read().presentation.hudScene,source);
    await page.waitForFunction(()=>{const el=document.querySelector('canvas[aria-label="HUD scene artwork"]');if(!el)return false;
      return el.getContext('2d').getImageData(42,35,56,30).data.some((v,i)=>i%4===3&&v>0);});
    const workspaces=page.getByRole('navigation',{name:'Studio workspaces'});
    await button('World',workspaces).click();
    await page.getByRole('navigation',{name:'World collections'}).getByRole('button',{name:/Districts/}).click();
    await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows()[0].setContentSize(980,650));
    const dockButton=button('Inspector',page.getByRole('group',{name:'Editor docks'}));
    await dockButton.waitFor();
    if(await dockButton.getAttribute('aria-expanded')!=='true')await dockButton.click();
    const nav=await expand('Walkable regions and links',inspector);await button('Draw walkable region',nav).click();
    const outline=page.getByRole('application',{name:'Walkable region drawing'});
    await outline.waitFor();assert.equal(await inspector.isVisible(),false);
    for(const [x,y] of [[150,140],[235,140],[180,220]])await outline.click({position:{x,y}});
    await button('Finish region').click();await saveUntil(c=>c.navigation?.regions[0]?.points.length===3);
    const before=read().navigation.regions[0].points;
    await button('Edit vertices on map',nav).click();
    const area=await outline.boundingBox();
    await page.mouse.move(area.x+150,area.y+140);await page.mouse.down();
    await page.mouse.move(area.x+158,area.y+145,{steps:3});await page.mouse.up();
    await button('Finish region').click();
    await saveUntil(c=>c.navigation?.regions[0].points[0].x!==before[0].x);
    assert.deepEqual(read().navigation.regions[0].points.slice(1),before.slice(1));
    await button('Edit vertices on map',nav).click();await outline.press('Escape');await nav.waitFor();
    await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows()[0].setContentSize(1530,1010));
    await button('Animation',workspaces).click();
    const timeline=await expand('Scene property timeline');
    await button('Set keyframe',timeline).click();await timeline.getByLabel('Time (s)',{exact:true}).fill('1');
    await timeline.getByLabel('Value',{exact:true}).fill('2');await button('Set keyframe',timeline).click();
    await saveUntil(c=>c.timeline?.tracks[0]?.keys[1]?.value===2);
    const scrub=timeline.getByRole('slider',{name:'Property playhead'}),value=timeline.getByLabel('Value',{exact:true});
    await scrub.fill('0.5');assert.equal(await value.inputValue(),'1.5');
    await timeline.getByLabel('Interpolation').selectOption('step');assert.equal(await value.inputValue(),'1');
    await timeline.getByLabel('Interpolation').selectOption('linear');
    await timeline.getByLabel('Preview scene at playhead').check();
    const frame=timeline.getByRole('img',{name:'Scene at property playhead'});await frame.waitFor({timeout:45000});
    const half=await frame.getAttribute('src');await scrub.fill('1');
    await page.waitForFunction(before=>document.querySelector('img[alt="Scene at property playhead"]')?.src!==before,half,{timeout:45000});
    await button('Play timeline',timeline).click();await page.waitForFunction(()=>Number(document.querySelector('[aria-label="Property playhead"]').value)>1.05);
    await button('Pause timeline',timeline).click();await timeline.getByLabel('Preview scene at playhead').uncheck();
    await button('World',workspaces).click();await button('Lighting & Particles').click();await button('Preview camera in viewport').click();
    const img=page.getByRole('img',{name:'Rendered game camera'});await img.waitFor({timeout:45000});
    const first=await img.getAttribute('src');assert.ok(first.startsWith('data:image/png;base64,'));
    await page.getByRole('spinbutton',{name:'Preview time (s)',exact:true}).fill('1');await button('Refresh camera preview').click();
    await page.waitForFunction(before=>document.querySelector('img[alt="Rendered game camera"]')?.src!==before,first,{timeout:45000});
    await page.getByLabel('Compare with editor').check();const wipe=page.getByLabel('Game camera comparison');
    await wipe.fill('70');assert.ok((await img.evaluate(el=>getComputedStyle(el).clipPath)).includes('70%'));
    await button('Return to editing').click();assert.equal(await img.count(),0);
    await button('World',workspaces).click();
    await button(shared,assets).click();await button('Place',assets).click();await map.click({position:{x:240,y:160}});
    const sharedBranch=await expand('Reusable scene',inspector);await button('Edit source',sharedBranch).click();
    await page.waitForFunction(owner=>localStorage.getItem('studio-last:'+owner)==='sorting'&&
      document.querySelector('.scene-inspected-name')?.textContent==='station-sign',owner);
    assert.ok(read().instances.some(row=>read().prefabs.find(p=>p.id===row.prefab)?.scene_asset===shared));
    console.log('Verified campaign branches, actor movement, collision, HUD, navigation, timeline, fixed native camera comparison and canonical source editing.');
  }catch(error){if(page)console.error(await page.locator('#adventure-inspect').innerText().catch(()=>''));throw error;}
  finally{if(app)await app.close();fs.rmSync(temp,{recursive:true,force:true,maxRetries:5});}
}
verify().catch(e=>{console.error(e);process.exitCode=1;});
