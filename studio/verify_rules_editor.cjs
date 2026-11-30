const {tab, workflow} = require("./verify_navigation.cjs");
// Exercise Rules authoring through Electron with a disposable project and profile.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { parseArgs } = require("node:util");
const { _electron } = require("playwright-core");

async function main() {
  const { values } = parseArgs({ options: { exe: { type: "string" } } });
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "studio-rules-editor-"));
  const env = { ...process.env, STUDIO_CODEX: path.join(dir, "offline.exe") };
  delete env.ELECTRON_RUN_AS_NODE;
  const args = ["--user-data-dir=" + path.join(dir, "profile")];
  if (!values.exe) args.push(__dirname);
  const app = await _electron.launch({
    executablePath: values.exe ? path.resolve(values.exe) : require("electron"),
    env,
    args,
    timeout: 45000,
  });
  let window;
  try {
    await app.evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, dir);
    const page = (window = await app.firstWindow());
    const errors = [];
    page.on("pageerror", (e) => {
      errors.push(e.message);
      console.error("Renderer error", e.message);
    });
    page.setDefaultTimeout(20000);
    const button = (name) => page.getByRole("button", { name, exact: true });
    const field = (name) => page.getByLabel(name, { exact: true });
    const save = async () => {
      await button("Save project").click();
      await page
        .locator(".rules-workspace .save-state")
        .filter({ hasText: /^Saved$/ })
        .waitFor();
    };
    await tab(page, "New").click();
    await button("Create from Depot").click();
    await field("Project name").fill("Depot Rules");
    await button("Choose folder").click();
    await field("Room canvas").waitFor();
    await workflow(page, "Gameplay");
    await button("New rule").click();
    assert(await button("Start from a template").isVisible());
    await field("Find events").fill("pickup.collected");
    await button("Create rule from event").click();
    await field("Rule name").fill("Courier arrival message");
    await button("Edit actions").click();
    await button("Add then action").click();
    await field("Action value").fill("Your parcel is ready");
    await button("Undo rule edit").click();
    assert.equal(await field("Action value").inputValue(), "Message");
    await button("Redo rule edit").click();
    assert.equal(await field("Action value").inputValue(), "Your parcel is ready");
    await page.keyboard.press("Control+k");
    await field("Find a command").fill("Firing policy");
    await field("Find a command").press("Enter");
    await field("Firing policy").waitFor();
    assert(await field("Firing policy").evaluate(el=>document.activeElement===el));
    await field("Firing policy").selectOption("visit");
    await page.keyboard.press("Control+k");
    await field("Find a command").fill("Alternate actions");
    await field("Find a command").press("Enter");
    await button("Add else action").click();
    await page.locator('[data-clause="else"]').getByLabel("Action value").fill("Come back later");
    await save();
    await tab(page, "Event catalog").click();
    await field("Include unavailable events").check();
    await field("Find events").fill("combat");
    assert((await page.locator(".rule-list button").count()) > 0);
    assert(await button("Create rule from event").isDisabled());
    await tab(page, "Templates").click();
    const templates = page.locator(".rule-list button");
    await templates.first().waitFor();
    await templates.filter({ hasText: "Multi-room objective" }).click();
    await field("Starting room").selectOption("dispatch");
    await field("Destination room").selectOption("sorting");
    await button("Insert template").click();
    await field("Rule name").waitFor();
    await workflow(page, "Playtest");
    await tab(page, "Scenarios").click();
    await button("Run all scenarios").click();
    await page.locator(".rule-results summary.rule-pass").first().waitFor();
    assert.equal(await page.locator(".rule-results summary.rule-fail").count(), 0);
    await save();
    await workflow(page,"Gameplay");
    await tab(page, "Event sheet").click();
    await button("Map and references").click();
    await field("Referenced object").selectOption("dispatch/to-sorting");
    await button("Open in level").click();
    assert.equal(await field("Selected object").inputValue(), "to-sorting");
    await workflow(page, "Gameplay");
    await tab(page, "State").click();
    await button("New variable").click();
    await field("Variable name").fill("Courier points");
    await save();
    await tab(page, "Event sheet").click();
    if(await button("Return to rule").isVisible()) await button("Return to rule").click();
    const ruleName = field("Rule name");
    await ruleName.fill("Unsaved rule navigation");
    await workflow(page, "Art");
    await tab(page, "Styles & References").click();
    await page.keyboard.press("Alt+ArrowLeft");
    assert.equal(await tab(page,"Create & Revise").getAttribute("aria-selected"),"true");
    await page.evaluate(() => history.back());
    assert.equal(await ruleName.inputValue(), "Unsaved rule navigation");
    await button("Draft rule").click();
    await field("Instructions").fill("Keep this draft through back navigation");
    await page.keyboard.press("Escape");
    assert.equal(await ruleName.inputValue(), "Unsaved rule navigation");
    await button("Draft rule").click();
    assert.equal(await field("Instructions").inputValue(), "Keep this draft through back navigation");
    await button("Back to Event sheet").click();
    await workflow(page, "Build");
    await page.keyboard.press("Control+k");
    await page.getByRole("combobox",{name:"Find a command"}).fill("Walk speed");
    await page.keyboard.press("Enter");
    const speed = field("Walk speed (px/s)");
    await speed.waitFor();
    assert(await speed.evaluate(el=>document.activeElement===el));
    await button("Back to Objects").click();
    assert.equal(await field("Selected object").inputValue(), "to-sorting");
    if(!await field("x").isVisible()) await page.locator('summary[aria-label="Precise placement"]').click();
    const coordinate = await field("x").inputValue();
    await field("x").fill(String(Number(coordinate) + 1));
    await page.getByTitle("Project browser").click();
    await button("Back to Objects").click();
    assert.equal(await field("Selected object").inputValue(), "to-sorting");
    assert.equal(await field("x").inputValue(), String(Number(coordinate) + 1));
    await workflow(page, "Gameplay");
    await tab(page,"Rules","Gameplay purposes").click();
    await ruleName.waitFor();
    await save();
    const book = JSON.parse(fs.readFileSync(path.join(dir, "Depot Rules", "rules.json"), "utf8"));
    const levelFile = JSON.parse(
      fs.readFileSync(path.join(dir, "Depot Rules", "levels", "dispatch.json"), "utf8"),
    );
    assert.equal(levelFile.objects.find((o) => o.id === "to-sorting").x, Number(coordinate) + 1);
    assert(book.rules.some((r) => r.then?.some((a) => a.value === "Your parcel is ready")));
    const authored=book.rules.find(r=>r.then?.some(a=>a.value==="Your parcel is ready"));
    assert.equal(authored.policy,"visit");
    assert.equal(authored.else[0].value,"Come back later");
    assert(book.rules.some((r) => r.name === "Unsaved rule navigation"));
    assert.equal(
      JSON.parse(fs.readFileSync(path.join(dir, "Depot Rules", "game.json"), "utf8")).rules,
      "rules.json",
    );
    assert(book.variables.some((v) => v.name === "Courier points"));
    assert.deepEqual(errors, []);
    console.log(
      "Passed desktop rule authoring, local history, catalog filtering, template binding, scenarios, map navigation, variable editing, save, Back control, browser navigation, Alt+Left and modal Escape with drafts.",
    );
  } catch (e) {
    if (window && !window.isClosed()) console.error((await window.locator("body").innerText()).slice(-3200));
    throw e;
  } finally {
    await app.close();
    fs.rmSync(dir, { force: true, recursive: true, maxRetries: 3 });
  }
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
