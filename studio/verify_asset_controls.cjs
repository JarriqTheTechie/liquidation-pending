// Exercise reference selection through the renderer and real file picker boundary.
// --real replaces the deterministic test provider with the signed-in local provider.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { parseArgs } = require('node:util');
const { _electron } = require('playwright-core');
const { values } = parseArgs({
  options: { exe: { type: 'string' }, dev: { type: 'boolean' }, real: { type: 'boolean' } },
});
const exe = path.resolve(
  values.exe ??
    (values.dev
      ? path.join(__dirname, 'node_modules/electron/dist/electron.exe')
      : path.join(__dirname, '../dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe')),
);

async function verify() {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-art-controls-'));
  const env = { ...process.env };
  delete env.ELECTRON_RUN_AS_NODE;
  if (!values.real) env.STUDIO_CODEX = path.join(work, 'offline.exe');
  const args = ['--user-data-dir=' + path.join(work, 'profile')];
  if (values.dev) args.push(__dirname);
  const app = await _electron.launch({ executablePath: exe, args, env });
  try {
    const source = path.join(__dirname, '../engine/example/depot/art/door.png');
    if (!values.real) {
      await app.evaluate(({app}, file) => {
        const { createRequire } = process.getBuiltinModule('node:module');
        const { join } = process.getBuiltinModule('node:path');
        const bytes = process.getBuiltinModule('node:fs').readFileSync(file);
        const { CodexClient } = createRequire(join(app.getAppPath(), 'desktop/main.cjs'))('./codex.cjs');
        CodexClient.prototype.models = async () => [{id:'fixture',name:'Test provider',efforts:['low'],defaultEffort:'low'}];
        CodexClient.prototype.generate = async request => {
          request.onProgress({ stage:'generating', label:'Rendering test image', percent:45, provider:{name:'Test provider'} });
          await new Promise(resolve => { globalThis.finishArtFixture = resolve; });
          return {bytes, model:'fixture', effort:'low', generationId:'ui-fixture'};
        };
      }, source);
    }
    const ref = path.join(work, 'Door reference.jpg');
    const jpeg = await app.evaluate(
      ({ nativeImage }, file) => nativeImage.createFromPath(file).toJPEG(90).toString('base64'),
      source,
    );
    fs.writeFileSync(ref, Buffer.from(jpeg, 'base64'));
    await app.evaluate(
      ({ dialog }, { ref, work }) => {
        dialog.showOpenDialog = async (...args) => ({
          canceled: false,
          filePaths: args.at(-1).properties.includes('openDirectory') ? [work] : [ref],
        });
      },
      { ref, work },
    );
    const page = await app.firstWindow(),
      btn = (name) => page.getByRole('button', { name, exact: true });
    const purpose = (name) => page.getByRole('tablist', { name: 'Art purposes' }).getByRole('tab', { name, exact: true });
    const disclosure = (label) => page.locator('.art-workflows summary').filter({ hasText: label });
    async function workflow(name) {
      const switcher = btn('Workflow');
      if (await switcher.isVisible()) {
        await switcher.click();
        await page.getByRole('menuitem', { name, exact: true }).click();
      } else {
        await page.getByRole('navigation', { name: 'Studio workflows' }).getByRole('button', { name, exact: true }).click();
      }
    }
    const issues = [];
    page.on('pageerror', (err) => issues.push(err.message));
    await page.getByRole('tab', {name: 'New', exact: true}).click();
    await btn('Create from Depot').click();
    await page.getByLabel('Project name').fill('Art proof');
    await btn('Choose folder').click();
    await page.getByLabel('Room canvas').waitFor();
    await workflow('Animation');
    await page.getByLabel('Animation clip',{exact:true}).selectOption('walk');
    assert.equal(await page.locator('summary[aria-label="Controller simulation"]').count(),0);
    await btn('Play clip').click();
    await page.waitForFunction(()=>Number(document.querySelector('[aria-label="Preview playhead"]').value)>0);
    await btn('Pause clip').click();
    await btn('Edit clips').click();
    assert.equal(await page.getByRole('button',{name:'walk',exact:true}).getAttribute('class'),'on');
    await workflow('Art');
    await purpose('Create & Revise').waitFor();
    assert.equal(await page.getByLabel('Reasoning effort', {exact:true}).isVisible(), false);
    assert.equal(await page.getByLabel('Artwork format', {exact:true}).isVisible(), false);
    await page.getByLabel('Art direction', {exact:true}).fill('Keeper prompt');
    assert(await btn('Add reference images…').isVisible());
    await btn('Add reference images…').click();
    const remove = btn('Remove reference Door reference.jpg');
    await remove.waitFor();
    const picture = page.locator('.asset-refs li img').first();
    assert(
      await picture.evaluate(
        (img) =>
          (img.complete && img.naturalWidth > 0) ||
          new Promise((resolve) => {
            img.onload = () => resolve(img.naturalWidth > 0);
            img.onerror = () => resolve(false);
          }),
      ),
    );
    await remove.click();
    assert.equal(await remove.count(), 0);
    await btn('Add reference images…').click();
    await remove.waitFor();
    const catalog = () => page.evaluate(() => window.studio.invoke('artCatalog'));
    const library = (await catalog()).requestReferences;
    assert.equal(library.length, 1);
    assert(!library[0].file.includes(work) && library[0].file.startsWith('.studio/'));
    fs.unlinkSync(ref);
    assert(fs.existsSync(path.join(work, 'Art proof', library[0].file)));
    await purpose('Create & Revise').focus();
    await page.keyboard.press('End');
    await page.getByRole('tabpanel', { name: 'History', exact: true }).waitFor();
    await page.keyboard.press('ArrowLeft');
    await page.getByRole('tabpanel', { name: 'Styles & References', exact: true }).waitFor();
    assert.equal(await btn('Save preset').isVisible(), false);
    await page.keyboard.press('Home');
    assert.equal(await page.getByLabel('Art direction', {exact:true}).inputValue(), 'Keeper prompt');
    await page.getByRole('group',{name:'Request references (1)',exact:true}).waitFor();
    for (const size of [[980,650],[1440,930]]) {
      await app.evaluate(({ BrowserWindow }, wh) => BrowserWindow.getAllWindows()[0].setContentSize(...wh), size);
      const bounds = await page.locator('.art-layout').evaluate(root => {
        const rect = root.getBoundingClientRect();
        return { width: rect.width, left:rect.left, right:rect.right, viewport:innerWidth,
          stage:root.querySelector('.art-stage').clientWidth, controls:root.querySelector('.art-form').clientWidth };
      });
      assert(bounds.width > 600 && bounds.left >= 0 && bounds.right <= bounds.viewport + 1 && bounds.controls >= 200 && bounds.stage >= 250,
        'Art controls and preview fit the window: ' + JSON.stringify(bounds));
      assert(await page.locator('.art-submit button.primary').evaluate(button=>{
        const b=button.getBoundingClientRect();
        const point=document.elementFromPoint(b.left+b.width/2,b.top+b.height/2);
        return b.top>=0 && b.bottom<=innerHeight && button.contains(point);
      }), 'The generation action fits above the fold');
    }
    console.log(
      'External JPEG imported, previewed, removed, reused and pinned once inside the private project library.',
    );
    {
      await btn('New artwork').click();
      await page.getByLabel('Artwork name', {exact:true}).fill('Door');
      await disclosure('Output settings').click();
      assert.equal(await page.getByLabel('Target PNG', {exact:true}).inputValue(),'art/door-2.png');
      await page.getByLabel('Artwork name', {exact:true}).fill('Test Vault');
      assert.equal(await page.getByLabel('Target PNG', {exact:true}).inputValue(),'art/test-vault.png');
      await page
        .getByLabel('Art direction')
        .fill(
          'Use the attached reference for the upright silhouette. Draw a small closed teal vault door with a round brass handle, centered with a transparent background, for a top-down pixel art game.',
        );
      await disclosure('Generation settings').click();
      await page.getByLabel('Reasoning effort', { exact: true }).selectOption('low');
      await page.evaluate(() => {
        window.__artStages = [];
        window.studio.onArtProgress((p) => window.__artStages.push(p));
      });
      await btn('Generate image').click();
      await page.getByRole('progressbar', { name: 'Asset generation progress', exact: true }).waitFor();
      await workflow('Build');
      await page.getByRole('progressbar', { name: 'Current asset progress', exact: true }).waitFor();
      await workflow('Art');
      if (!values.real) {
        await purpose('Styles & References').click();
        await page.getByRole('progressbar', {name:'Asset generation progress'}).waitFor();
        await app.evaluate(() => globalThis.finishArtFixture());
      }
      await page.waitForFunction(
        () => window.__artStages.some((p) => p.status !== 'running'),
        {},
        { timeout: 540000 },
      );
      const records = await page.evaluate(() => window.__artStages);
      assert.equal(records.at(-1).status, 'ready', records.at(-1).label);
      assert(records.some((p) => p.provider?.name === (values.real ? 'Codex' : 'Test provider')) && records.every((p) => p.elapsedMs >= 0));
      const v = (await catalog()).versions.find((v) => v.target === 'art/test-vault.png');
      assert.equal(v.requestReferences[0].id, library[0].id);
      assert(!fs.existsSync(path.join(work, 'Art proof/art/test-vault.png')));
      if (!values.real) assert.equal(await purpose('Styles & References').getAttribute('aria-selected'), 'true');
      await workflow('Build');
      await btn('Review draft').click();
      assert.equal(await purpose('History').getAttribute('aria-selected'),'true');
      await btn('Use in game').click();
      await btn('Active revision').waitFor();
      console.log(
        'Generated a draft with its external reference. The stage and progress bar stayed visible after leaving Art.',
      );
    }
    // Exercise a real draft, compare and adopt without requiring a provider session.
    await purpose('Adjust').click();
    await page.getByLabel('Project artwork', {exact:true}).selectOption('art/door.png');
    await page.getByRole('spinbutton', {name:'width', exact:true}).fill('10');
    await page.getByRole('spinbutton', {name:'height', exact:true}).fill('12');
    await page.getByLabel('Crop destination').fill('art/crop-proof.png');
    await btn('Create cropped revision').click();
    await page.getByRole('tabpanel', {name:'History', exact:true}).waitFor();
    await btn('Use in game').waitFor();
    await btn('Compare').click();
    await page.getByLabel('Comparison revision').selectOption({label:'Revision 1'});
    await page.getByRole('img', {name:'Comparison artwork'}).waitFor();
    await btn('Use in game').click();
    await btn('Active revision').waitFor();
    assert(fs.existsSync(path.join(work, 'Art proof/art/crop-proof.png')));
    await purpose('Create & Revise').click();
    const format=page.getByLabel('Artwork format',{exact:true});
    if(await format.isVisible())await disclosure('Output settings').click();
    await workflow('Build');
    await page.keyboard.press('Control+k');
    const search=page.getByRole('combobox',{name:'Find a command'});
    await search.fill('Artwork format');await search.press('Enter');
    await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='Artwork format');
    assert(await format.isVisible());
    const imported=path.join(work,'external-door.png');
    fs.copyFileSync(source,imported);
    await app.evaluate(({dialog},file)=>{dialog.showOpenDialog=async()=>({canceled:false,filePaths:[file]});},imported);
    await btn('Import artwork…').click();
    await page.waitForFunction(()=>document.querySelector('[aria-label="Project artwork"]')?.value==='art/external-door.png');
    assert(fs.readFileSync(path.join(work,'Art proof/art/external-door.png')).equals(fs.readFileSync(source)));
    console.log('Verified clip playback without a controller, keyboard access to output settings, reference-guided drafts, offline artwork import, crop, comparison and adoption.');
    assert.deepEqual(issues, []);
  } finally {
    await app.close();
    if (path.dirname(fs.realpathSync(work)) === fs.realpathSync(os.tmpdir()))
      fs.rmSync(work, { recursive: true, maxRetries: 4 });
  }
}
verify().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
