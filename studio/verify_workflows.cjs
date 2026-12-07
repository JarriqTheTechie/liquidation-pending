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
const workflows = ['Scene', 'Assets', 'Animation', 'Gameplay', 'Playtest'];

async function resize(app, page, width, height) {
  const client = await app.evaluate(({BrowserWindow}, size) => {
    const win = BrowserWindow.getAllWindows()[0];
    if (win.isMaximized()) win.unmaximize();
    win.setSize(...size);
    return win.getContentSize();
  }, [width, height]);
  await page.waitForFunction(([w, h]) => innerWidth === w && innerHeight === h, client);
}

async function verifyHeader(app, page, temp) {
  const button = (name, scope = page) => scope.getByRole('button', {name, exact:true});
  await app.evaluate(({dialog}, folder) => {
    dialog.showOpenDialog = async () => ({canceled:false, filePaths:[folder]});
  }, temp);
  const sizes = [[1460, 875], [980, 650]];
  for (const [width, height] of sizes) {
    await resize(app, page, width, height);
    await button('Appearance').click();
    await button('Done', page.getByRole('dialog', {name:'Appearance', exact:true})).click();
    assert.equal(await page.locator('.window-menu,.window-edge').count(), 0);
  }
  await page.getByRole('tab', {name:'New', exact:true}).click();
  await button('Create side-view adventure').click();
  await page.getByLabel('Project name', {exact:true}).fill('Header layout proof');
  await button('Choose folder').click();
  await button('Play').waitFor();
  const nav = page.getByRole('navigation', {name:'Studio workspaces'});
  for (const [width, height] of sizes) {
    await resize(app, page, width, height);
    assert.deepEqual(await nav.getByRole('button').allTextContents(), workflows);
    await checkLayout(page, 'Studio toolbar at ' + width);
    await button('Assets',nav).focus();
    await page.keyboard.press('Enter');
    assert.equal(await button('Assets',nav).getAttribute('aria-current'), 'page');
    await button('Scene',nav).click();
  }
  await button('Tools').click();
  await page.getByRole('dialog', {name:'Studio tools', exact:true}).waitFor();
}

async function checkLayout(page, label) {
  const issues = await page.evaluate(()=>{
    const viewport = document.documentElement.clientWidth;
    const result = [];
    if(document.documentElement.scrollWidth > viewport+1) result.push('Window scrolls horizontally');
    // These controls must remain reachable without scrolling or overlapping another action.
    const surface = document.querySelector('.workflow-shell');
    const visible = b=>b.getClientRects().length && !b.closest('[hidden],[inert]');
    for(const selector of ['.animation-workspace','.rules-workspace']) {
      if([...document.querySelectorAll(selector)].filter(visible).length>1) result.push('Repeated editor panel: '+selector);
    }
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
      console.log('Verified keyboard and pointer access to Studio header actions at wide and minimum window sizes.');
      return;
    }
    const button=name=>page.getByRole('button',{name,exact:true});
    const nav=page.getByRole('navigation',{name:'Studio workspaces'});
    async function navigate(name) {
      const entry=nav.getByRole('button',{name,exact:true});
      await entry.click();
      assert.equal(await entry.getAttribute('aria-current'),'page');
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
      const surface=await page.locator('canvas[data-studio-viewport="2d"]').elementHandle();
      assert(surface,'The starter must open the shared 2D surface.');
      for(const [width,height] of [[980,650],[1200,720],[1280,720],[1440,930]]) {
        await resize(app,page,width,height);
        assert.deepEqual(await nav.getByRole('button').allTextContents(),workflows);
        for(const name of workflows) {
          await navigate(name);
          assert(await surface.evaluate(canvas=>canvas.isConnected && canvas===document.querySelector('canvas[data-studio-viewport="2d"]')),
            'Switching to '+name+' replaced the scene viewport.');
          await checkLayout(page,format+' '+name+' '+width);
          const viewport=page.locator('.editor-viewport');
          const view=await viewport.boundingBox();
          assert(view && view.width>180 && view.height>85, 'Scene viewport must stay visible in '+name);
          if(name!=='Scene') {
            const task=page.getByRole('region',{name:/ task$/i});
            const box=await task.boundingBox();
            assert(box && box.y>=view.y+view.height-1 && box.height>80, 'Task must open below the viewport: '+name);
            const splitter=page.getByRole('separator',{name:'Resize task panel'});
            await splitter.waitFor();
            await page.getByRole('button',{name:'Collapse task panel'}).waitFor();
            if(name==='Assets' && width===980) {
              const original=await splitter.getAttribute('aria-valuenow');
              await splitter.press('ArrowUp');
              assert(Number(await splitter.getAttribute('aria-valuenow'))>Number(original));
              assert((await viewport.boundingBox()).height<view.height);
              await splitter.press('ArrowDown');
              assert.equal(await splitter.getAttribute('aria-valuenow'),original);
              await page.getByRole('button',{name:'Collapse task panel'}).click();
              assert.equal(await nav.getByRole('button',{name:'Scene',exact:true}).getAttribute('aria-current'),'page');
              const focused=await viewport.evaluate(el=>new Promise(resolve=>{
                requestAnimationFrame(()=>resolve(el===document.activeElement));
              }));
              assert(focused,format+' must return focus to the scene viewport after collapsing '+name);
              await navigate(name);
            }
          }
          const purpose={Assets:'Create & Revise',Animation:'Preview',Gameplay:'Rules',Playtest:'Run'}[name];
          if(purpose) await page.getByRole('tab',{name:purpose,exact:true}).first().waitFor();
          if(width>=1200) {
            const left=await page.locator('.editor-tree').boundingBox();
            const right=await page.locator('.editor-right').boundingBox();
            assert(left && right && left.x+left.width<=view.x+1 && right.x>=view.x+view.width-1);
            await page.getByRole('region',{name:'Project assets',exact:true}).waitFor();
          } else {
            await page.getByRole('group',{name:'Editor docks'}).getByRole('button',{name:'Tree & Assets'}).waitFor();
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
        await input.fill('Assets');
        await page.keyboard.press('Enter');
        await page.getByRole('tab',{name:'Create & Revise',exact:true}).click();
        const tabs=page.getByRole('tablist',{name:'Art purposes'});
        await tabs.getByRole('tab',{name:'Create & Revise'}).focus();
        await page.keyboard.press('End');
        assert.equal(await tabs.getByRole('tab',{name:'History'}).getAttribute('aria-selected'),'true');
        await page.keyboard.press('Home');
        assert.equal(await tabs.getByRole('tab').first().getAttribute('aria-selected'),'true');
        await tabs.getByRole('tab',{name:'Create & Revise'}).click();
      }
      // The same real disclosure can be reached by sight or by keyboard search.
      const generate=page.getByRole('tabpanel',{name:'Create & Revise'});
      const output=generate.locator('details[data-task-section="Output settings"]');
      const summary=output.locator('summary').first();
      await summary.click();
      await generate.getByLabel('Artwork format',{exact:true}).waitFor();
      await navigate('Gameplay');
      await navigate('Assets');
      await page.getByRole('tab',{name:'Create & Revise',exact:true}).click();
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
      await navigate('Assets');
      await page.getByRole('tab',{name:'Create & Revise',exact:true}).click();
      await output.waitFor();
      assert(await output.evaluate(el=>el.open),'Advanced display preference should survive reopening the project');
      await button('Project browser').click();
      await button('Open project').waitFor();
    }
    assert.deepEqual(errors,[]);
    console.log('Both project formats passed the shared workspace navigation, command search, keyboard focus, and layout checks.');
  } finally {
    if(app) await app.close();
    fs.rmSync(temp,{recursive:true,force:true,maxRetries:4});
  }
}
verify().catch(error=>{console.error(error);process.exitCode=1;});
