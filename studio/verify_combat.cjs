const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { _electron } = require("playwright-core");
const { tab, workflow } = require("./verify_navigation.cjs");

const executable = process.argv[2] ? path.resolve(process.argv[2]) :
  path.join(__dirname, "../dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe");
const button = (page, name) => page.getByRole("button", { name, exact: true });
const field = (page, name) => page.getByLabel(name, { exact: true });
const invoke = (page, command, payload) =>
  page.evaluate(([cmd, data]) => window.studio.invoke(cmd, data), [command, payload]);
const read = file => JSON.parse(fs.readFileSync(file, "utf8"));

async function main() {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), "studio-combat-"));
  const env = { ...process.env, STUDIO_RULE_SAVE_DIR: path.join(work, "standalone-save") };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await _electron.launch({
    executablePath: executable, env, args: ["--user-data-dir=" + path.join(work, "profile")], timeout: 45000,
  });
  let passed = false;
  try {
    await app.evaluate(({ dialog }, dir) => {
      const path = process.mainModule.require("node:path");
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
      dialog.showSaveDialog = async () => ({ canceled: false, filePath: path.join(dir, "exported") });
    }, work);
    const page = await app.firstWindow();
    page.setDefaultTimeout(20000);
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await tab(page, "New").click();
    await button(page, "Create side-view adventure").click();
    await field(page, "Project name").fill("Arena proof");
    await button(page, "Choose folder").click();
    await field(page, "Room canvas").waitFor();
    const root = path.join(work, "Arena proof");
    const original = read(path.join(root, "story.json"));
    const firstMove = original.combat.fighters.courier.combo[0];

    await workflow(page, "Gameplay");
    await tab(page, "Combat", "Gameplay purposes").click();
    await tab(page, "Fighters", "Combat editors").click();
    await field(page, "Fighter").selectOption("courier");
    await field(page, "Move").selectOption(firstMove);
    await field(page, "Damage").fill("26");
    await field(page, "Wind-up (s)").fill("0.09");
    await page.getByRole("img", { name: /Melee hitbox/ }).waitFor();

    await tab(page, "Encounters", "Combat editors").click();
    await field(page, "New encounter name").fill("Dockyard rematch");
    await button(page, "Add encounter").click();
    const id = await field(page, "Encounter").inputValue();
    assert.notEqual(id, "service-yard-spar");
    await field(page, "Arena room").selectOption("service-yard");
    await field(page, "Player fighter").selectOption("courier");
    await field(page, "AI rival").selectOption("ivo");
    await field(page, "Player start").selectOption("courier-mark");
    await field(page, "Rival start").selectOption("ivo-mark");
    await field(page, "Set flag on win").selectOption("signals-earned");
    await field(page, "Set flag on loss").selectOption("spar-lost");
    await page.getByRole("img", { name: /platforms and fighter starts/ }).waitFor();
    await button(page, "Playtest fight").click();
    await page.getByTitle("Stop playtest", { exact: true }).waitFor();
    await button(page, "Stop").click();

    await tab(page, "Sequences", "Gameplay purposes").click();
    await field(page, "Sequence").selectOption("ivo-challenge");
    const battleCue = page.getByRole("region", { name: "Cue 2" });
    assert.equal(await battleCue.getByLabel("Cue type", { exact: true }).inputValue(), "battle");
    await battleCue.getByLabel("Fight encounter", { exact: true }).selectOption(id);
    await button(page, "Save project").click();
    await field(page, "Unsaved changes").waitFor({ state: "hidden" });
    const story = read(path.join(root, "story.json"));
    assert.equal(story.combat.fighters.courier.moves[firstMove].damage, 26);
    assert.equal(story.combat.fighters.courier.moves[firstMove].startup, 0.09);
    assert.equal(story.sequences["ivo-challenge"][1].target, id);
    assert.equal((await invoke(page, "validate")).valid, true);

    const destination = path.dirname(await invoke(page, "exportProject"));
    const python = path.join(destination, "runtime", "python.exe");
    const options = { cwd: path.join(destination, "game"), env, encoding: "utf8", windowsHide: true, timeout: 45000 };
    function run(args) {
      const result = spawnSync(python, ["-B", ...args], options);
      assert.equal(result.status, 0, result.stderr || result.error?.message);
    }
    run(["main.py", "--battle", id, "--smoke", "--mute"]);
    run(["-c", `
import engine
from engine.input import Key
from main import Sideview

game = Sideview(resume=False)
game.controller.teleport(engine.Vec2(278, 206))

def ticks(count, inputs):
    engine.run_headless(scene=game.manager, controls=game.controls, ticks=count,
                        inputs=lambda i: engine.InputFrame(held=frozenset(inputs(i))))

ticks(1, lambda _: (Key.E,))
ticks(1, lambda _: ())
ticks(1, lambda _: (Key.ENTER,))
ticks(2, lambda _: ())
battle = game.battle
assert battle and battle.spec.id == ${JSON.stringify(id)}
ticks(800, lambda i: ((Key.L,) if i < 128 else (Key.K,)) if i % 32 == 0 else (Key.LEFT_SHIFT,))
assert battle.result == "player" and game.battle is None
assert game.story_player.near(engine.Vec2(278, 206)) == "Talk to Ivo"
`]);
    run(["-c", 'import engine; from main import Sideview; game = Sideview(); assert game.story_player.near(engine.Vec2(278, 206)) == "Talk to Ivo"']);
    assert.deepEqual(errors, []);
    console.log("Passed packaged combat editing, story cue, fight playtest, export, victory, and save/reload.");
    passed = true;
  } finally {
    await app.close();
    if (passed && path.dirname(fs.realpathSync(work)) === fs.realpathSync(os.tmpdir()))
      fs.rmSync(work, { recursive: true, maxRetries: 3 });
    else console.log("Verification workspace:", work);
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
