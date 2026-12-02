// Verify that the Grapple anchor and rope are independent artwork slots.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { parseArgs } = require("node:util");
const { _electron } = require("playwright-core");
const { tab } = require("./verify_navigation.cjs");

const { values } = parseArgs({ options: { exe: { type: "string" } } });
const executablePath = path.resolve(values.exe ??
  path.join(__dirname, "../dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe"));
const sandbox = path.join(__dirname, ".pack");
const button = (scope, name) => scope.getByRole("button", { name, exact: true });
const field = (scope, name) => scope.getByLabel(name, { exact: true });
const ropeGraphic = scope => scope.getByRole("group", { name: "Rope graphic options", exact: true });

async function savedGrapple(page, project, rope) {
  const read = file => JSON.parse(fs.readFileSync(path.join(project, file), "utf8"));
  const game = read("game.json");
  const room = game.levels.find(level => level.id === game.startLevel).path;
  const deadline = Date.now() + 10000;
  await button(page, "Save project").click();
  while (Date.now() < deadline) {
    const mechanics = read(room).mechanics;
    const grapple = mechanics?.stages?.find(stage => stage.kind === "grapple");
    if (grapple && mechanics.graphics?.[grapple.id] === "art/chime.png" &&
        mechanics.graphics?.[grapple.id + "/rope"] === rope) return grapple;
    await delay(80);
  }
  assert.fail("Grapple graphics did not save. Studio status: " + await page.locator("footer.statusbar").innerText());
}

async function checkRope() {
  fs.mkdirSync(sandbox, { recursive: true });
  const work = fs.mkdtempSync(path.join(sandbox, "verify-grapple-rope-"));
  const project = path.join(work, "Grapple rope proof");
  const fixture = path.join(work, "custom-rope.svg");
  fs.writeFileSync(fixture, '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="4"><rect width="96" height="4" fill="#c87836"/></svg>');
  const env = { ...process.env, STUDIO_CODEX: path.join(work, "offline.exe") };
  delete env.ELECTRON_RUN_AS_NODE;
  let app, passed = false;
  try {
    app = await _electron.launch({ executablePath, env, args: ["--user-data-dir=" + path.join(work, "profile")] });
    await app.evaluate(({ BrowserWindow, dialog }, directory) => {
      BrowserWindow.getAllWindows()[0].setSize(1440, 900);
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [directory] });
    }, work);
    const page = await app.firstWindow();
    page.setDefaultTimeout(18000);
    await tab(page, "New").click();
    await button(page, "Create from starter").click();
    await field(page, "Project name").fill(path.basename(project));
    await button(page, "Choose folder").click();
    await field(page, "Room canvas").waitFor();
    await button(page, "Tools").click();
    await page.getByRole("menuitem", { name: "Mechanics", exact: true }).click();
    const picker = page.getByRole("region", { name: "Mechanics", exact: true });
    await field(picker, "Find mechanics").fill("Grappling swing");
    await picker.locator(".rule-list").getByRole("button", { name: "Grappling swing" }).click();

    const rope = ropeGraphic(picker);
    assert.equal(await field(rope, "Rope graphic").inputValue(), "");
    const preview = rope.getByRole("img", { name: /Built-in.*preview/i });
    assert.deepEqual(await preview.evaluate(async image => {
      await image.decode();
      return [image.naturalWidth, image.naturalHeight];
    }), [96, 2]);
    await button(rope, "Generate graphic").click();
    const generator = page.getByRole("dialog", { name: "Generate mechanic graphic", exact: true });
    assert.match(await field(generator, "Artwork prompt").inputValue(), /horizontal.*rope|rope.*horizontal/i);
    await button(generator, "Close").click();

    await app.evaluate(({ dialog }, file) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [file] });
    }, fixture);
    await button(rope, "Import graphic").click();
    await rope.getByRole("img", { name: "Rope graphic preview", exact: true }).evaluate(image => image.decode());
    assert.equal(await field(rope, "Rope graphic").inputValue(), "art/custom-rope.svg");
    await field(picker, "Anchor graphic").selectOption("art/chime.png");
    await button(picker, "Apply mechanic").click();
    const grapple = await savedGrapple(page, project, "art/custom-rope.svg");

    await app.evaluate(({ dialog }, directory) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [directory] });
    }, project);
    await button(page, "Project browser").click();
    await button(page, "Open project").click();
    await field(page, "Room canvas").waitFor();
    const tree = page.getByRole("navigation", { name: "Scene tree", exact: true });
    if (!await tree.isVisible()) await button(page, "Show scene tree").click();
    await button(tree, grapple.label ?? grapple.id).click();
    const inspector = page.getByRole("complementary", { name: "Scene inspector", exact: true });
    assert.equal(await field(inspector, "Anchor graphic").inputValue(), "art/chime.png");
    assert.equal(await field(inspector, "Rope graphic").inputValue(), "art/custom-rope.svg");
    await field(inspector, "Rope graphic").selectOption("");
    await savedGrapple(page, project, undefined);
    await ropeGraphic(inspector).getByRole("img", { name: /Built-in.*preview/i }).waitFor();
    passed = true;
    console.log("Grapple rope default preview, generation prompt, SVG import, save/reopen, and independent reset passed.");
  } finally {
    await app?.close();
    if (passed && path.dirname(fs.realpathSync(work)) === fs.realpathSync(sandbox))
      fs.rmSync(work, { recursive: true, maxRetries: 4 });
    else console.log("Verification workspace:", work);
  }
}

checkRope().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
