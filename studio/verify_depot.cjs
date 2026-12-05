const {tab, workflow, projectAction, settings} = require("./verify_navigation.cjs");
// Exercise the portable editor. --real submits a project idea and one room edit
// to the signed-in Codex account. The default path exercises offline authoring.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { parseArgs } = require('node:util');
const { _electron } = require('playwright-core');
const { values } = parseArgs({
  options: { exe: { type: 'string' }, real: { type: 'boolean' }, dev: { type: 'boolean' } },
});
const repo = path.resolve(__dirname, '..');
const executablePath = values.exe
  ? path.resolve(values.exe)
  : values.dev
    ? path.join(__dirname, 'node_modules/electron/dist/electron.exe')
    : path.join(repo, 'dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe');
const button = (page, name) => page.getByRole('button', { name, exact: true });
const read = (file) => JSON.parse(fs.readFileSync(file, 'utf8'));
const invoke = (page, cmd, payload) =>
  page.evaluate(([cmd, payload]) => window.studio.invoke(cmd, payload), [cmd, payload]);

async function generate(page, next) {
  await button(page, 'Generate proposal').click();
  const error = page.getByRole('dialog').getByRole('alert');
  await next.or(error).first().waitFor({timeout:480000});
  if (await error.count()) throw Error(await error.innerText());
}

async function saveChanges(page) {
  await button(page, 'Save project').click();
  await page.locator('.save-state:visible').filter({ hasText: /^Saved$/ }).waitFor();
}

async function editDepot(page, app, root) {
  const preset = 'Express courier';
  const arrival = 'priority-bay';
  await page.locator('summary[aria-label="Manage presets"]').click();
  await button(page, 'Duplicate preset').click();
  await page.getByLabel('Preset name', { exact: true }).fill(preset);
  await button(page, 'Duplicate').click();
  await page.getByLabel('Walk speed (px/s)', { exact: true }).fill('185');
  await button(page, 'Use preset').click();
  await saveChanges(page);

  await workflow(page,"Build");
  await tab(page,"Rooms").click();
  await page.getByRole('button', { name: /^Sorting Office\s*02$/ }).click();
  await page.locator('.document-bar').getByText('Sorting Office').waitFor();
  await workflow(page,"Build");
  await tab(page, 'Objects').click();
  const selected = page.getByLabel('Selected object', { exact: true });
  await selected.selectOption('from-dispatch');
  const id = page.getByLabel('ID', { exact: true });
  await page.getByLabel('Object identity',{exact:true}).click();
  await id.fill(arrival);
  await id.press('Tab');
  const review = page.getByRole('dialog', { name: 'Object references' });
  assert.equal(await review.getByLabel('New object ID', { exact: true }).inputValue(), arrival);
  await review.getByRole('button', { name: 'Apply reference changes', exact: true }).click();
  await review.waitFor({ state: 'detached' });
  assert.equal(await selected.inputValue(), arrival);
  await page.getByLabel('Precise placement',{exact:true}).click();
  await page.getByLabel('x', { exact: true }).fill('72');
  await saveChanges(page);

  await workflow(page,"Build");
  await tab(page,"Rooms").click();
  await page.getByRole('button', { name: /^Dispatch Hall\s*01$/ }).click();
  await page.locator('.document-bar').getByText('Dispatch Hall').waitFor();
  await workflow(page,"Build");
  await tab(page, 'Objects').click();
  await selected.selectOption('to-sorting');
  assert.equal(await page.getByLabel('Destination room', { exact: true }).inputValue(), 'sorting');
  assert.equal(await page.getByLabel('Destination arrival', { exact: true }).inputValue(), arrival);
  await projectAction(page,"Validate project");
  await page.getByRole('status').getByText('Project validated.').waitFor();

  await app.evaluate(({ dialog }, folder) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
  }, root);
  await page.getByTitle('Project browser').click();
  await button(page, 'Open project').click();
  await page.getByLabel('Room canvas').waitFor();
  await settings(page, 'Movement');
  assert.equal(await page.getByLabel('Movement preset', { exact: true }).inputValue(), preset);
  assert.equal(await page.getByLabel('Walk speed (px/s)', { exact: true }).inputValue(), '185');
  await workflow(page,"Build");
  await tab(page, 'Objects').click();
  await selected.selectOption('to-sorting');
  assert.equal(await page.getByLabel('Destination arrival', { exact: true }).inputValue(), arrival);
  await workflow(page,"Build");
  await tab(page,"Rooms").click();
  await page.getByRole('button', { name: /^Sorting Office\s*02$/ }).click();
  await page.locator('.document-bar').getByText('Sorting Office').waitFor();
  await workflow(page,"Build");
  await tab(page, 'Objects').click();
  await selected.selectOption(arrival);
  assert.equal(await page.getByLabel('x', { exact: true }).inputValue(), '72');
  console.log('Reopened the edited Depot speed preset, cross-room door and arrival in the editor.');
}

async function main() {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-depot-check-'));
  const env = { ...process.env };
  delete env.ELECTRON_RUN_AS_NODE;
  if (!values.real) env.STUDIO_CODEX = path.join(work, 'offline.exe');
  const args = ['--user-data-dir=' + path.join(work, 'profile')];
  if (values.dev) args.push(__dirname);
  const app = await _electron.launch({ executablePath, env, args, timeout: 45000 });
  let passed = false;
  try {
    await app.evaluate(({ dialog }, work) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [work] });
      dialog.showSaveDialog = async () => ({ canceled: false, filePath: work + '/standalone' });
    }, work);
    const page = await app.firstWindow();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.setDefaultTimeout(20000);
    await tab(page, 'New').click();
    await button(page, 'Create from Depot').click();
    await page.getByLabel('Project name').fill('Depot proof');
    await button(page, 'Choose folder').click();
    await page.getByLabel('Room canvas').waitFor();
    const home = await invoke(page, 'home');
    assert.deepEqual(home.starters.filter((s) => !s.tutorial).map((s) => s.id).sort(),
      ['adventure', 'bellhop', 'depot', 'platformfighter', 'sideview', 'sideview-action']);
    const depot = home.starters.find((s) => s.id === 'depot');
    assert(
      await page.evaluate(
        (url) =>
          new Promise((r) => {
            const img = new Image();
            img.onload = () => r(img.naturalWidth > 0);
            img.onerror = () => r(false);
            img.src = url;
          }),
        depot.assetURLs['art/door.png'],
      ),
    );
    await settings(page, 'Movement');
    await page.getByText('Top-down movement', { exact: true }).waitFor();
    const root = path.join(work, 'Depot proof');
    let config = read(path.join(root, 'game.json'));
    assert.equal(config.starter, 'depot');
    assert.deepEqual(Object.keys(config.movementPresets.Depot).sort(), ['acceleration', 'braking', 'speed']);
    assert((await invoke(page, 'validate')).valid);
    await invoke(page, 'play', { level: 'sorting' });
    await invoke(page, 'stopPlay');
    let game = root;
    if (values.real) {
      await page.getByTitle('Project browser').click();
      await tab(page,'New').click();
      await page.getByRole('button', { name: /Create from idea/ }).click();
      await page.getByLabel('Starter and art style', {exact:true}).click();
      await page.getByLabel('Starter', { exact: true }).selectOption('depot');
      await page
        .getByLabel('Game idea', { exact: true })
        .fill(
          'Make a two-room moonbase sample courier game. Name the rooms Airlock and Lab. Keep their return doors. Suggest custom art for the sample pickup.',
        );
      const create = button(page, 'Create project');
      await generate(page, create);
      assert.equal(await page.getByLabel('Preview room').locator('option').count(), 2);
      await create.click();
      await button(page, 'Project').click();
      await page.getByRole('menuitem',{name:'Codex asset generation',exact:true}).click();
      await tab(page, 'Asset generation', 'Art purposes').waitFor();
      await workflow(page, 'Build');
      game = (await invoke(page, 'home')).project;
      assert.notEqual(game, root);
      config = read(path.join(game, 'game.json'));
      const files = config.levels.map((l) => path.join(game, l.path));
      const before = files.map((f) => fs.readFileSync(f, 'utf8'));
      await button(page, 'Draft room').click();
      await page.getByLabel('Target and scope',{exact:true}).click();
      await page.getByLabel('Edit scope').selectOption('objects');
      await page
        .getByLabel('Instructions', { exact: true })
        .fill(
          'Add one reachable new pickup in the active room, close to its spawn. Use the ID bonus-sample. Leave other objects in place.',
        );
      const apply = button(page, 'Apply proposal');
      await generate(page, apply);
      assert.deepEqual(
        files.map((f) => fs.readFileSync(f, 'utf8')),
        before,
      );
      await apply.click();
      await page.waitForFunction(() => !document.querySelector('.proposal-review'));
      const after = files.map((f) => fs.readFileSync(f, 'utf8'));
      assert.notDeepEqual(after, before);
      await button(page, 'Undo').click();
      await page.locator('button[aria-label="Redo"]:enabled').waitFor();
      assert.deepEqual(
        files.map((f) => fs.readFileSync(f, 'utf8')),
        before,
      );
      console.log('Signed-in project idea and contextual proposal preview, adoption and Undo passed.');
    } else {
      await editDepot(page, app, root);
      assert(
        (await invoke(page, 'authorModels')).issue,
        'Offline model discovery should report the missing provider.',
      );
    }
    const reopened = await invoke(page, 'openProject', { path: game });
    assert.equal(reopened.config.starter, 'depot');
    assert((await invoke(page, 'validate')).valid);
    const launch = await invoke(page, 'exportProject');
    assert.equal(path.basename(launch), 'Launch.cmd');
    const standalone = path.dirname(launch);
    assert(!fs.existsSync(path.join(standalone, 'game/.studio')));
    for (const { id } of reopened.config.levels) {
      assert(/^[a-zA-Z0-9_-]+$/.test(id));
      const result = spawnSync(
        path.join(process.env.SystemRoot, 'System32/cmd.exe'),
        ['/d', '/c', '"' + launch + '" --level ' + id + ' --smoke'],
        {
          cwd: work,
          env: { ...env, PATH: '', PYTHONPATH: 'X:/absent', PYTHONHOME: 'X:/absent' },
          encoding: 'utf8',
          windowsVerbatimArguments: true,
          windowsHide: true,
          timeout: 45000,
        },
      );
      assert.equal(result.status, 0, result.stderr || result.error?.message);
    }
    assert.deepEqual(errors, []);
    console.log('Passed starter creation, native play, reopen, validation, export and both room launchers.');
    passed = true;
  } finally {
    await app.close();
    if (passed && path.dirname(fs.realpathSync(work)) === fs.realpathSync(os.tmpdir()))
      fs.rmSync(work, { recursive: true, maxRetries: 3 });
    else console.log('Verification workspace:', work);
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
