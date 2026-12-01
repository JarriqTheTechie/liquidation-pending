const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { _electron } = require("playwright-core");
const { tab } = require("./verify_navigation.cjs");

async function verify() {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), "studio-scenery-resize-"));
  const dev = process.argv[2] === "--dev";
  const exe = dev ? require("electron") : path.resolve(process.argv[2] ||
    path.join(__dirname, "../dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe"));
  const env = { ...process.env };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await _electron.launch({
    executablePath: exe, env, args: [...(dev ? [__dirname] : []), "--user-data-dir=" + path.join(work, "profile")],
  });
  let passed = false;
  try {
    await app.evaluate(({ dialog, BrowserWindow }, parent) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [parent] });
      const window = BrowserWindow.getAllWindows()[0];
      if (window.isMaximized()) window.unmaximize();
      window.setSize(1440, 930);
    }, work);
    const page = await app.firstWindow();
    page.setDefaultTimeout(15000);
    const button = name => page.getByRole("button", { name, exact: true });
    const field = name => page.getByLabel(name, { exact: true });
    await tab(page, "New").click();
    await button("Create action adventure").click();
    await field("Project name").fill("Scenery resize");
    await button("Choose folder").click();
    const canvas = field("Room canvas");
    await canvas.waitFor();
    const roomFile = path.join(work, "Scenery resize", "levels", "platform.json");
    const read = () => JSON.parse(fs.readFileSync(roomFile, "utf8"));
    const treeIn = room => room.world2d.entities.find(entity => entity.name === "wind-tree");
    const room = read();
    const tree = treeIn(room);
    const origin = room.world2d.transforms[tree.transform].position;
    async function fit() {
      await page.getByTitle("Fit room", { exact: true }).click();
      const box = await canvas.boundingBox();
      assert(box);
      const z = Math.max(0.08, Math.min((box.width - 38) / room.width, (box.height - 48) / room.height, 3));
      return (x, y) => ({
        x: box.x + (box.width - room.width * z) / 2 + x * z,
        y: box.y + (box.height - room.height * z) / 2 + y * z,
      });
    }
    const initial = await fit();
    const point = initial(origin.x, origin.y);
    await page.mouse.click(point.x, point.y);
    await page.getByText("Scenery inspector", { exact: true }).waitFor();
    assert.equal(await field("Sprite").locator("option:checked").textContent(), "wind-tree");
    const fitted = await fit();
    const cornerX = origin.x + tree.size.x * (1 - (tree.pivot?.x ?? 0.5));
    const cornerY = origin.y + tree.size.y * (1 - (tree.pivot?.y ?? 0.5));
    const corner = fitted(cornerX, cornerY);
    const larger = fitted(cornerX + tree.size.x / 4, cornerY + tree.size.y / 4);
    await page.mouse.move(corner.x, corner.y);
    await page.mouse.down();
    await page.mouse.move(larger.x, larger.y, { steps: 8 });
    await page.mouse.up();

    const width = field("World width");
    const height = field("World height");
    const resized = { x: Number(await width.inputValue()), y: Number(await height.inputValue()) };
    assert(resized.x > tree.size.x + 10 && resized.y > tree.size.y + 15);
    assert(Math.abs(resized.x / resized.y - tree.size.x / tree.size.y) < 0.01);
    await button("Undo").click();
    assert.equal(Number(await width.inputValue()), tree.size.x);
    assert.equal(Number(await height.inputValue()), tree.size.y);
    await button("Redo").click();
    assert.equal(Number(await width.inputValue()), resized.x);
    await button("Save project").click();
    await page.locator(".save-state:visible").filter({ hasText: /^Saved$/ }).waitFor();
    assert.deepEqual(treeIn(read()).size, resized);
    passed = true;
    console.log("Selected a tree in Build, resized it by dragging, and verified aspect ratio, single-step Undo, Redo and save.");
  } finally {
    await app.close();
    if (passed && path.dirname(fs.realpathSync(work)) === fs.realpathSync(os.tmpdir()))
      fs.rmSync(work, { recursive: true, maxRetries: 3 });
    else console.log("Verification workspace:", work);
  }
}

verify().catch(error => { console.error(error); process.exitCode = 1; });
