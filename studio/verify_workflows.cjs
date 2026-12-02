// Exercise the same navigation and focus contracts on the two project formats in a real Studio window.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {parseArgs} = require('node:util');
const {_electron} = require('playwright-core');

const {values} = parseArgs({options:{
  dev:{type:'boolean'}, exe:{type:'string'}, screenshots:{type:'string'}, 'header-only':{type:'boolean'},
}});
const root = path.resolve(__dirname, '..');
const workflows = ['Build','Gameplay','Art','Animation','Playtest'];

async function verifyHeader(app, page, temp) {
  const button = (name, scope = page) => scope.getByRole('button', {name, exact: true});
  await app.evaluate(({dialog, Menu}, folder) => {
    dialog.showOpenDialog = async () => ({canceled: false, filePaths: [folder]});
    globalThis.headerWindowMenus = [];
    Menu.prototype.popup = function ({callback}) {
      globalThis.headerWindowMenus.push(this.items.filter(item => item.type !== 'separator').map(item => item.label));
      callback();
    };
  }, temp);
  let expectedMenus = 0;
  async function checkHeader(neighbor, width, height) {
    await app.evaluate(({BrowserWindow}, size) => BrowserWindow.getAllWindows()[0].setSize(...size), [width, height]);
    await page.waitForFunction(w => innerWidth === w, width);
    const [action, menu] = await page.evaluate(names => names.map(name => {
      const control = Array.from(document.querySelectorAll('button')).find(button =>
        button.getAttribute('aria-label') === name && button.getClientRects().length);
      const r = control.getBoundingClientRect();
      const y = r.top + r.height / 2;
      return {name, left: r.left, right: r.right, y, hit: [.15, .5, .85].every(fraction =>
        control.contains(document.elementFromPoint(r.left + r.width * fraction, y)))};
    }), [neighbor, 'Window menu']);
    assert(action.right + 2 <= menu.left, `${neighbor} and Window menu should have a gap at ${width}px.`);
    assert(Math.abs(action.y - menu.y) <= 1, `${neighbor} and Window menu should share the same centerline.`);
    assert(action.hit && menu.hit, `Both header buttons should remain independently clickable at ${width}px.`);
    const clicksBefore = expectedMenus++;
    await button('Window menu').click();
    const nativeMenus = await app.evaluate(async (_electron, previous) => {
      const deadline = Date.now() + 2000;
      while (globalThis.headerWindowMenus.length <= previous && Date.now() < deadline) {
        await new Promise(resolve => setTimeout(resolve, 20));
      }
      return globalThis.headerWindowMenus;
    }, clicksBefore);
    assert.equal(nativeMenus.length, expectedMenus);
    assert.deepEqual(nativeMenus.at(-1), ['Minimize', 'Maximize', 'Close']);
  }
  const sizes = [[1460, 875], [980, 650]];
  await button('Appearance').waitFor();
  for (const [width, height] of sizes) {
    await checkHeader('Appearance', width, height);
    await button('Appearance').click();
    const appearance = page.getByRole('dialog', {name: 'Appearance', exact: true});
    await button('Done', appearance).click();
    await appearance.waitFor({state: 'hidden'});
  }
  await page.getByRole('tab', {name: 'New', exact: true}).click();
  await button('Create side-view adventure').click();
  await page.getByLabel('Project name', {exact: true}).fill('Header layout proof');
  await button('Choose folder').click();
  await button('Play').waitFor();
  for (const [width, height] of sizes) await checkHeader('Play', width, height);
  await button('Tools').click();
  await page.getByRole('dialog', {name: 'Studio tools', exact: true}).waitFor();
}

async function checkLayout(page, label) {
  const issues = await page.evaluate(()=>{
    const viewport = document.documentElement.clientWidth;
    const result = [];
    if(document.documentElement.scrollWidth > viewport+1) result.push('Window scrolls horizontally');
    for(const selector of ['.animation-workspace','.rules-workspace']) {
      if(document.querySelectorAll(selector).length>1) result.push('Repeated editor panel: '+selector);
    }
    // These controls must remain reachable without scrolling or overlapping another action.
    const surface = document.querySelector('.workflow-shell');
    const visible = b=>b.getClientRects().length && !b.closest('[hidden],[inert]');
    for(const button of surface.querySelectorAll('button')) {
      if(!visible(button)) continue;
      const box = button.getBoundingClientRect();
      const hit = document.elementFromPoint(box.x+box.width/2,box.y+box.height/2);
      if(box.left<0 || box.right>viewport+1 || !button.contains(hit))
        result.push('Covered top-bar control: '+(button.getAttribute('aria-label')||button.textContent));
    }
    for(const tab of document.querySelectorAll('[role="tab"]')) {
      if(!visible(tab)) continue;
      const box=tab.getBoundingClientRect();
      if(box.x < -1 || box.right > viewport+1) result.push('Clipped purpose tab: '+tab.textContent);
    }
    return result;
  });
  assert.deepEqual(issues,[],label);
}

async function verify() {
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),'studio-workflows-'));
  const env={...process.env,STUDIO_CODEX:path.join(temp,'offline.exe')};
  delete env.ELECTRON_RUN_AS_NODE;
  const args=['--user-data-dir='+path.join(temp,'profile')];
  if(values.dev) args.push(__dirname);
  const executablePath=values.dev ? require('electron') : path.resolve(values.exe ??
    path.join(root,'dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe'));
  let app;
  try {
    app=await _electron.launch({executablePath,args,env});
    const page=await app.firstWindow();
    page.setDefaultTimeout(12000);
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    if (values['header-only']) {
      await verifyHeader(app, page, temp);
      assert.deepEqual(errors, []);
      console.log('Verified independent Appearance and Window menu clicks and aligned header actions at wide and minimum window sizes.');
      return;
    }
    const button=name=>page.getByRole('button',{name,exact:true});
    async function primary(name,control=button(name)) {
      await control.waitFor();
      assert(await control.evaluate(el=>{
        const r=el.getBoundingClientRect();
        return r.width>0 && r.height>0 && r.top>=0 && r.bottom<=innerHeight+1 &&
          el.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
      }),name+' must be on screen and clickable before scrolling');
    }
    async function navigate(name) {
      if(await button('Workflow').isVisible()) {
        await button('Workflow').click();
        await page.getByRole('menuitem',{name,exact:true}).click();
      } else await page.getByRole('navigation',{name:'Studio workflows'}).getByRole('button',{name,exact:true}).click();
    }
    const samples=[['adventure','proj'],['classic','engine/example/depot']];
    for(const [format,source] of samples) {
      const sample=path.join(temp,format);
      fs.cpSync(path.join(root,source),sample,{recursive:true,filter:f=>path.basename(f)!=='__pycache__'});
      await app.evaluate(({dialog},folder)=>{
        dialog.showOpenDialog=async()=>({canceled:false,filePaths:[folder]});
      },sample);
      await button('Open project').click();
      await page.locator('.workflow-shell').waitFor();
      for(const [width,height] of [[980,650],[1200,720],[1280,720],[1440,930]]) {
        await app.evaluate(({BrowserWindow},size)=>{
          const win=BrowserWindow.getAllWindows()[0];
          if(win.isMaximized())win.unmaximize();
          win.setSize(...size);
        },[width,height]);
        await page.waitForFunction(w=>innerWidth===w,width);
        assert.equal(await button('Workflow').isVisible(),width<1200);
        for(const name of workflows) {
          await navigate(name);
          await checkLayout(page,format+' '+name+' '+width);
          const action={Build:'Place object', Gameplay:format==='classic'?'New rule':'Add mission',
            Art:'New artwork',Animation:'Play clip',Playtest:'Run checks'}[name];
          await primary(action);
          if(name==='Art')await primary('Generate or revise artwork',page.locator('.art-submit button.primary'));
          if(name==='Animation') {
            const player=page.locator('.animation-playback:visible').first();
            const pose=await player.locator('canvas, .animation-sprite').first().boundingBox();
            const transport=await player.locator('.animation-transport').boundingBox();
            assert(pose && transport && pose.y+pose.height<=transport.y+2,
              'Clip artwork must fit above the playback controls');
          }
          if(values.screenshots && (width===980||width===1440)) {
            fs.mkdirSync(values.screenshots,{recursive:true});
            await page.screenshot({path:path.join(values.screenshots,[format,name,width].join('-')+'.png')});
          }
        }
        await button('Project').click();
        const first=page.getByRole('menuitem').first();
        await first.waitFor();
        assert(await first.evaluate(el=>el===document.activeElement));
        await page.keyboard.press('End');
        await page.keyboard.press('Escape');
        assert(await button('Project').evaluate(el=>el===document.activeElement));
        await button('Find command').click();
        const input=page.getByRole('combobox',{name:'Find a command'});
        assert(await input.evaluate(el=>el===document.activeElement));
        await input.fill('no-matching-command-xyz');
        await page.getByText('No matching commands',{exact:true}).waitFor();
        await page.keyboard.press('Escape');
        assert(await button('Find command').evaluate(el=>el===document.activeElement));
        await page.keyboard.press('Control+k');
        await input.fill('Art');
        await page.keyboard.press('Enter');
        await page.getByRole('tab',{name:'Create & Revise',exact:true}).waitFor();
        const tabs=page.getByRole('tablist',{name:'Art purposes'});
        await tabs.getByRole('tab',{name:'Create & Revise'}).focus();
        await page.keyboard.press('End');
        assert.equal(await tabs.getByRole('tab',{name:'History'}).getAttribute('aria-selected'),'true');
        await page.keyboard.press('Home');
        assert.equal(await tabs.getByRole('tab',{name:'Create & Revise'}).getAttribute('aria-selected'),'true');
      }
      // The same real disclosure can be reached by sight or by keyboard search.
      const generate=page.getByRole('tabpanel',{name:'Create & Revise'});
      const output=generate.locator('details[data-task-section="Output settings"]');
      const summary=output.locator('summary').first();
      await summary.click();
      await generate.getByLabel('Artwork format',{exact:true}).waitFor();
      await navigate('Gameplay');
      await navigate('Art');
      assert(await output.evaluate(el=>el.open),'Returning to Art should preserve expanded settings');
      await summary.click();
      await page.keyboard.press('Control+k');
      await page.getByRole('combobox',{name:'Find a command'}).fill('Artwork format');
      await page.keyboard.press('Enter');
      await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='Artwork format');
      assert(await output.evaluate(el=>el.open),'Finding a field opens its named disclosure');
      await button('Project browser').click();
      await button('Open project').waitFor();
      const headings=await page.locator('.home-wrap h2').allTextContents();
      assert.equal(headings[0],'Recent projects');
      await button('Open project').click();
      await page.locator('.workflow-shell').waitFor();
      await navigate('Art');
      await output.waitFor();
      assert(await output.evaluate(el=>el.open),'Advanced display preference should survive reopening the project');
      await button('Project browser').click();
      await button('Open project').waitFor();
    }
    assert.deepEqual(errors,[]);
    console.log('Both project formats passed workflow navigation, command search, keyboard focus, and layout checks, including the 1200px toolbar breakpoint.');
  } finally {
    if(app) await app.close();
    fs.rmSync(temp,{recursive:true,force:true,maxRetries:4});
  }
}
verify().catch(error=>{console.error(error);process.exitCode=1;});
