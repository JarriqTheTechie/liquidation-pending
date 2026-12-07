const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {parseArgs} = require("node:util");
const {_electron} = require("playwright-core");
const {workflow,tab} = require("./verify_navigation.cjs");
const {ruleFile,scenarioFile} = require("./desktop/rule-files.cjs");

const {values} = parseArgs({options:{dev:{type:"boolean"},exe:{type:"string"},"rules-only":{type:"boolean"}}});
const button = (page,name) => page.getByRole("button",{name,exact:typeof name==="string"});
async function pop(app, page, name) {
  const opened = app.waitForEvent("window");
  await button(page,name).click();
  const child = await opened;
  child.setDefaultTimeout(10000);
  await child.getByRole("button",{name:/^Dock back /}).first().waitFor();
  return child;
}
async function nativeClose(app, page) {
  const win = await app.browserWindow(page);
  const closed = page.waitForEvent("close");
  await win.evaluate(child => child.close());
  await closed;
}
async function verifyRuleDocks(app,main,project) {
  await workflow(main,"Gameplay");
  await tab(main,"Mechanics","Gameplay purposes").click();
  const gameplay=await pop(app,main,"Pop out Gameplay");
  await gameplay.getByRole("heading",{name:"Mechanics",exact:true}).waitFor();
  await workflow(main,"Playtest");
  await tab(main,"Scenarios","Playtest purposes").click();
  const playtest=await pop(app,main,"Pop out Playtest");
  await button(playtest,"New scenario").waitFor();
  assert(await gameplay.getByRole("heading",{name:"Mechanics",exact:true}).isVisible());
  await tab(gameplay,"Rules","Gameplay purposes").click();
  await tab(gameplay,"State","Rules purposes").click();
  await button(gameplay,"New variable").click();
  assert(await button(playtest,"New scenario").isVisible());
  const variable=gameplay.getByLabel("Variable name",{exact:true});
  await variable.fill("Dock counter");
  await button(playtest,"New scenario").click();
  const name=playtest.getByLabel("Scenario name",{exact:true});
  await name.waitFor();
  await name.fill("Two windows");
  await button(playtest,"Add assertion").click();
  await button(playtest,"Delete assertion").waitFor();
  await button(gameplay,"Undo rule edit").click();
  assert.equal(await name.inputValue(),"Two windows");
  await button(playtest,"Delete assertion").waitFor({state:"detached"});
  await button(playtest,"Redo rule edit").click();
  await button(playtest,"Delete assertion").waitFor();
  await playtest.keyboard.press("Control+s");
  await gameplay.locator(".save-state").filter({hasText:/^Saved$/}).waitFor();
  const rules=JSON.parse(fs.readFileSync(path.join(project,ruleFile),"utf8"));
  const scenarios=JSON.parse(fs.readFileSync(path.join(project,scenarioFile),"utf8"));
  assert(rules.variables.some(row=>row.name==="Dock counter"));
  assert(scenarios.some(row=>row.name==="Two windows" && row.then.length===1));
  await tab(playtest,"Issues","Playtest purposes").click();
  await playtest.getByRole("heading",{name:"Problems",exact:true}).waitFor();
  assert.equal(await variable.inputValue(),"Dock counter");
  await tab(gameplay,"Mechanics","Gameplay purposes").click();
  assert(await playtest.getByRole("heading",{name:"Problems",exact:true}).isVisible());
  await nativeClose(app,playtest);
  assert(await gameplay.getByRole("heading",{name:"Mechanics",exact:true}).isVisible());
  await nativeClose(app,gameplay);
  console.log("Simultaneous Gameplay and Playtest panels retain their tools and share draft changes, undo, redo and saved files.");
}
async function verify() {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(),"studio-floating-docks-"));
  const project=path.join(temp,"game"), profile=path.join(temp,"profile");
  fs.cpSync(path.join(__dirname,"../engine/example/depot"), project, {recursive:true});
  const file = path.join(project,"levels/dispatch.json");
  const room=JSON.parse(fs.readFileSync(file,"utf8"));
  room.world2d.rendering={...room.world2d.rendering,hud:[{name:"Parcel",texture:"art/crate.png",anchor:"TOP_LEFT",position:{x:5,y:6},width:32,height:28,opacity:1}]};
  fs.writeFileSync(file,JSON.stringify(room));
  const env={...process.env,STUDIO_CODEX:path.join(profile,"offline.exe")};delete env.ELECTRON_RUN_AS_NODE;
  const exe=values.dev?require("electron"):path.resolve(values.exe||path.join(__dirname,"../dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe"));
  const args=["--user-data-dir="+profile];if(values.dev) args.push(__dirname);
  let app;
  try {
    app=await _electron.launch({executablePath:exe,args,env,timeout:45000});
    const errors=[];
    app.on("window",page=>page.on("pageerror",error=>{errors.push(error.message); console.error(error.message);}));
    const main=await app.firstWindow();main.setDefaultTimeout(12000);
    await app.evaluate(({BrowserWindow,dialog},folder)=>{
      dialog.showOpenDialog=async()=>({canceled:false,filePaths:[folder]});
      BrowserWindow.getAllWindows()[0].setContentSize(1440,860);
    },project);
    await button(main,"Open project").click();
    await main.getByRole("region",{name:"Project assets",exact:true}).waitFor();
    if(values["rules-only"]){
      await verifyRuleDocks(app,main,project);
      assert.deepEqual(errors,[]);
      return;
    }
    await workflow(main,"Animation");
    const clips=main.getByRole("group",{name:"Animation clips",exact:true});
    await button(clips,"walk").click();
    const anim=await pop(app,main,"Pop out Animation");
    assert.equal(await button(anim,"walk").getAttribute("aria-pressed"),"true");
    const preview=await pop(app,anim,/^Pop out .*preview$/i);
    const scrub=preview.getByLabel("Scrub clip",{exact:true});
    await button(preview,"Play clip").click();
    await preview.waitForFunction(()=>Number(document.querySelector('[aria-label="Scrub clip"]').value)>0);
    await button(preview,"Pause clip").click();
    await scrub.press("End");
    assert.equal(await scrub.inputValue(),"3");
    await nativeClose(app,preview);
    assert.equal(await anim.getByLabel("Scrub clip",{exact:true}).inputValue(),"3");
    console.log("Detached clip and independent artwork preview retain the selected clip and frame after native close.");
    await workflow(main,"Scene");
    const assets=main.getByRole("region",{name:"Project assets",exact:true});
    await button(assets,"HUD").click();
    const hud=await pop(app,main,"Pop out HUD");
    const editor=hud.getByRole("region",{name:"HUD editor",exact:true});
    await button(editor,"Select Parcel").click();
    await button(editor,"Duplicate element").click();
    assert.equal(await editor.getByRole("button",{name:/^Select Parcel/}).count(),2);
    await button(editor,"Duplicate element").focus();
    await hud.keyboard.press("Control+z");
    await editor.getByRole("button",{name:/^Select Parcel/}).nth(1).waitFor({state:"detached"});
    await button(editor,"Select Parcel").click();
    await editor.getByLabel("Height",{exact:true}).fill("37");
    await hud.keyboard.press("Control+s");
    const end = Date.now() + 10000;
    while (JSON.parse(fs.readFileSync(file,"utf8")).world2d.rendering.hud[0].height !== 37 && Date.now()<end)
      await new Promise(resolve=>setTimeout(resolve,80));
    assert.equal(JSON.parse(fs.readFileSync(file,"utf8")).world2d.rendering.hud[0].height,37);
    assert.equal(await button(anim,"walk").getAttribute("aria-pressed"),"true");
    console.log("Floating HUD edits, undo and save reach the project while the animation editor remains live.");
    await workflow(main,"Animation");
    const nativeAnim=await app.browserWindow(anim);
    await anim.waitForFunction(()=>document.hasFocus());
    assert.ok(await nativeAnim.evaluate(win=>win.isFocused()));
    await button(anim,"Dock back Animation").click();
    await workflow(main,"Animation");
    assert.equal(await main.getByLabel("Scrub clip",{exact:true}).inputValue(),"3");
    await nativeClose(app,hud);
    await workflow(main,"Scene");
    const tree=await pop(app,main,"Pop out Scene tree");
    const inspect=await pop(app,main,"Pop out Inspector");
    assert.ok(await tree.locator(".scene-tree").isVisible());
    assert.ok(await inspect.locator(".scene-inspector").isVisible());
    await button(tree,"station-sign").click();
    const clipboard = await tree.evaluate(() => {
      const data = new DataTransfer();
      const event = new ClipboardEvent("copy",{clipboardData:data,cancelable:true,bubbles:true});
      if (document.activeElement.dispatchEvent(event)) throw Error("Tree did not copy the selected object");
      return data.getData("application/x-liquidation-studio-scene");
    });
    assert.ok(clipboard);
    const count = await tree.locator(".scene-tree-row").count();
    await inspect.locator(".scene-inspector").evaluate((target, token) => {
      const data = new DataTransfer(); data.setData("application/x-liquidation-studio-scene",token);
      if (target.dispatchEvent(new ClipboardEvent("paste",{clipboardData:data,cancelable:true,bubbles:true}))) {
        throw Error("Floating inspector did not receive the scene clipboard");
      }
    }, clipboard);
    await tree.waitForFunction(before=>document.querySelectorAll(".scene-tree-row").length>before,count);
    await nativeClose(app,tree);await nativeClose(app,inspect);
    await button(main,"Pop out Scene tree").waitFor();
    await button(main,"Pop out Inspector").waitFor();
    assert.equal(app.windows().length,1);
    const again=await pop(app,main,"Pop out Inspector");
    const win=await app.browserWindow(again);
    const target=await app.evaluate(({screen})=>{
      const primary=screen.getPrimaryDisplay();
      const display=screen.getAllDisplays().find(d=>d.id!==primary.id)??primary;
      return {x:display.workArea.x+42,y:display.workArea.y+38,width:500,height:430};
    });
    await win.evaluate((w,rect)=>w.setBounds(rect),target);
    await win.evaluate((w,rect)=>w.setBounds(rect),target);
    const bounds=await win.evaluate(w=>w.getBounds());
    await nativeClose(app,again);
    const restored=await pop(app,main,"Pop out Inspector");
    const restoreWin=await app.browserWindow(restored);
    const actual=await restoreWin.evaluate(w=>w.getBounds());
    for(const key of Object.keys(bounds)) assert(Math.abs(actual[key]-bounds[key])<=1,"Restored native bounds differ at "+key);
    await button(main,"Find command").click();
    const finder=main.getByRole("combobox",{name:"Find a command"});
    await finder.fill("Reset layout"); await finder.press("Enter");
    await button(main,"Pop out Inspector").waitFor();
    assert.deepEqual(await main.evaluate(()=>window.studio.invoke("getDockLayout")),[]);
    assert.deepEqual(errors,[]);
    console.log("Scene tree and inspector detach and redock independently; the owner remains the sole editor session.");
  } finally {
    if(app) await app.close();
    fs.rmSync(temp,{recursive:true,force:true,maxRetries:5,retryDelay:150});
  }
}
verify().catch(error=>{console.error(error);process.exitCode=1;});
