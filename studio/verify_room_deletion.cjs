const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { _electron } = require('playwright-core');
const { tab } = require('./verify_navigation.cjs');

const argument = process.argv[2];
const dev = argument === '--dev';
const executablePath = dev ? require('electron') : path.resolve(argument ??
  path.join(__dirname, '../dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe'));
const button = (page, name) => page.getByRole('button', { name, exact: true });
const relativeRoom = 'levels/disused-store.json';

async function main() {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-verify-delete-room-'));
  const root = path.join(work, 'game');
  fs.cpSync(path.join(__dirname, '../engine/example/sideview_action'), root, { recursive: true });
  const read = name => JSON.parse(fs.readFileSync(path.join(root, name), 'utf8'));
  const put = (name, data) => fs.writeFileSync(path.join(root, name), JSON.stringify(data, null, 2) + '\n');
  const config = read('game.json');
  config.levels.splice(2, 0, {id: 'disused-store', path: relativeRoom});
  put('game.json', config);
  put(relativeRoom, { ...read('levels/signal-workshop.json'), id: 'disused-store', name: 'Disused store' });
  const story = read('story.json');
  story.rooms['disused-store'] = { jump: true };
  put('story.json', story);
  const { ELECTRON_RUN_AS_NODE, ...env } = process.env;
  let app;
  try {
    app = await _electron.launch({ executablePath, env,
      args: [...(dev ? [__dirname] : []), '--user-data-dir=' + path.join(work, 'profile')] });
    await app.evaluate(({ BrowserWindow, dialog }, folder) => {
      BrowserWindow.getAllWindows()[0].setSize(1400, 850);
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, root);
    const page = await app.firstWindow();
    await button(page, 'Open project').click();
    const dialog = page.getByRole('dialog', { name: /Delete .*\?/ });
    const open = () => button(page, 'Delete room').click();
    const room = name => page.locator('.document-bar').getByText(name, { exact: true });
    await page.getByRole('button', { name: /Signal House/ }).click();
    await room('Signal House').waitFor();
    await open();
    await dialog.getByRole('button', { name: /Signal Pier.*Door/ }).click();
    await room('Signal Pier').waitFor();
    assert.equal(await tab(page, 'Objects', 'Build purposes').getAttribute('aria-selected'), 'true');
    await tab(page, 'Rooms', 'Build purposes').click();
    await page.getByRole('button', { name: /Disused store/ }).click();
    await room('Disused store').waitFor();
    await open();
    await button(dialog, 'Delete room').click();
    await room('Trial Yard').waitFor();
    assert(!fs.existsSync(path.join(root, relativeRoom)));
    assert.equal(read('story.json').rooms['disused-store'], undefined);

    await button(page, 'Undo').click();
    await room('Disused store').waitFor();
    assert.equal(read(relativeRoom).id, 'disused-store');
    assert.equal(read('story.json').rooms['disused-store'].jump, true);
    await button(page, 'Redo').click();
    await room('Trial Yard').waitFor();
    assert(!fs.existsSync(path.join(root, relativeRoom)));
    await button(page, 'Project browser').click();
    await button(page, 'Open project').click();
    await room('Trial Yard').waitFor();
    assert.equal(await page.getByRole('button', { name: /Disused store/ }).count(), 0);

    await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setSize(1000, 720));
    await tab(page, 'Browser', 'Editor panels').click();
    await page.getByRole('button', { name: /Signal Pier/ }).click();
    await room('Signal Pier').waitFor();
    await tab(page, 'Inspector', 'Editor panels').click();
    await open();
    await button(dialog, 'Campaign starting room').click();
    assert.equal(await page.getByLabel('Starting room').inputValue(), 'platform');
    console.log('Verified room reference links, transactional deletion, Undo, Redo, and reopen at wide and compact widths.');
  } finally {
    await app?.close();
    fs.rmSync(work, { recursive: true, force: true, maxRetries: 3 });
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
