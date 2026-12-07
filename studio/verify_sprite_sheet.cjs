// Run against the unpacked Windows Studio. Only the disposable starter is edited.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { _electron } = require("playwright-core");
const { tab } = require("./verify_navigation.cjs");

async function verify() {
  const work = fs.mkdtempSync(path.join(os.tmpdir(),"studio-sheet-"));
  const dev = process.argv[2]==="--dev";
  const executablePath = dev ? require("electron") : path.resolve(process.argv[2] || path.join(__dirname,"../dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe"));
  const env = {...process.env};
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await _electron.launch({executablePath,env,args:["--user-data-dir="+path.join(work,"profile"),...(dev?[__dirname]:[])]});
  try {
    await app.evaluate(({nativeImage,dialog}, {folder,file}) => {
      const bytes = Buffer.from([0,0,255,255, 0,255,0,255, 255,0,0,255, 255,255,255,255]);
      process.mainModule.require("node:fs").writeFileSync(file,nativeImage.createFromBitmap(bytes,{width:2,height:2}).toPNG());
      dialog.showOpenDialog = async (_,options) => ({canceled:false,filePaths:[options.title.includes("sprite sheet")?file:folder]});
    },{folder:work,file:path.join(work,"four-frames.png")});
    const page = await app.firstWindow();
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    const button = (scope,name) => scope.getByRole("button",{name,exact:true});
    await tab(page,"New").click();
    await button(page,"Create side-view adventure").click();
    await page.getByLabel("Project name",{exact:true}).fill("Filmstrip");
    await button(page,"Choose folder").click({timeout:90000});
    const tree = page.getByRole("navigation",{name:"Scene tree"});
    await button(tree,"wind-tree").click();
    await button(page.getByRole("complementary",{name:"Scene inspector"}),"Edit animation").click();
    for (const name of ["idle","walk"]) {
      await page.getByLabel("New clip name",{exact:true}).fill(name);
      await page.getByTitle("Create clip",{exact:true}).click();
    }
    await page.locator('summary[aria-label="Slice sprite sheet"]').click();
    await page.getByLabel("Frame width",{exact:true}).fill("1");
    await page.getByLabel("Frame height",{exact:true}).fill("1");
    await button(page,"Import sprite sheet").click();
    const frames=page.getByRole("group",{name:"Clip frames"});
    await button(frames,"Frame 4").click();
    assert.equal(await page.getByLabel("Scrub clip").inputValue(),"3");
    await page.getByLabel("Frame duration (seconds)").fill("0.91");
    assert((await button(frames,"Frame 4").innerText()).includes("0.91 s"));
    const library=page.getByRole("complementary",{name:"Clip library"});
    await button(library,"Duplicate").click();
    await button(library,"Rename").click();
    await page.getByLabel("Rename clip",{exact:true}).fill("held");
    await button(library,"Save name").click();
    assert.equal(await button(library,"held").getAttribute("aria-pressed"),"true");
    await button(frames,"Frame 4").dragTo(button(frames,"Frame 1"));
    assert.equal(await page.getByLabel("Frame duration (seconds)").inputValue(),"0.91");
    assert.equal(await button(frames,"Frame 1").getAttribute("aria-pressed"),"true");
    await button(page,"Duplicate frame").click();
    assert.equal(await frames.getByRole("button").count(),5);
    await button(page,"Remove frame").click();
    assert.equal(await frames.getByRole("button").count(),4);
    await button(library,"Delete clip").click();
    await button(page.getByRole("dialog",{name:"Delete clip"}),"Delete").click();
    assert.equal(await button(library,"held").count(),0);
    await button(library,"idle").click();
    await button(library,"Delete clip").click();
    assert(await button(page.getByRole("dialog",{name:"Delete clip"}),"Delete").isDisabled());
    await button(page.getByRole("dialog",{name:"Delete clip"}),"Cancel").click();
    await button(library,"walk").click();
    assert((await button(frames,"Frame 4").innerText()).includes("0.91 s"));
    await page.getByLabel("Clip FPS",{exact:true}).fill("10");
    await button(page,"Save project").click();
    await page.getByTitle("Save project (Ctrl+S)",{exact:true}).waitFor();
    const project=path.join(work,"Filmstrip");
    const room=JSON.parse(fs.readFileSync(path.join(project,"levels/platform.json"),"utf8"));
    const treeSprite=room.world2d.entities.find(entity=>entity.name==="wind-tree");
    const clip=treeSprite.clips.walk;
    assert.equal(treeSprite.clips.idle.frames.length,1);
    assert.equal(clip.frames.length,4);
    assert(Math.abs(clip.frames.reduce((sum,frame)=>sum+frame.seconds,0)-0.4)<1e-8);
    assert(Math.abs(clip.frames[3].seconds/clip.frames[0].seconds-.91/.12)<1e-8);
    const colors=await app.evaluate(({nativeImage},{file,frames})=>{
      const image=nativeImage.createFromPath(file);
      return frames.map(frame=>Array.from(image.crop(frame.region).toBitmap()));
    },{file:path.join(project,treeSprite.texture),frames:clip.frames});
    assert.deepEqual(colors,[[0,0,255,255],[0,255,0,255],[255,0,0,255],[255,255,255,255]]);
    const actor=page.getByRole("combobox",{name:"Actor",exact:true});
    await actor.selectOption("-1");
    await page.getByLabel("New rig name",{exact:true}).fill("lantern");
    await button(page,"Create and place rig").click();
    await page.getByLabel("Cutout rig preview").waitFor();
    assert.equal(await actor.locator("option:checked").innerText(),"lantern-1");
    await button(page,"Add key").click();
    await button(page,"Save project").click();
    await page.getByTitle("Save project (Ctrl+S)",{exact:true}).waitFor();
    const rig=JSON.parse(fs.readFileSync(path.join(project,"rigs/lantern.json"),"utf8"));
    assert.deepEqual(rig.clips.idle.tracks.root.map(key=>key.time),[0]);
    const nav=page.getByRole("navigation",{name:"Studio workspaces"});
    await button(nav,"Gameplay").click();
    await tab(page,"Rules","Gameplay purposes").click();
    await button(tree,"wind-tree").click();
    const canvas=page.getByLabel("Room canvas",{exact:true});
    await canvas.press("Control+d");
    await tree.getByRole("button",{name:/^wind-tree.+/}).waitFor();
    assert(await page.getByRole("region",{name:"Gameplay task",exact:true}).isVisible());
    await canvas.press("Control+z");
    await tree.getByRole("button",{name:/^wind-tree.+/}).waitFor({state:"detached"});
    assert.deepEqual(errors,[]);
    console.log("Verified clip CRUD, frame dragging, exact holds, sheet import, proportional FPS editing, and placing a rig from a sprite-only room.");
  } finally {
    await app.close();
    if (path.dirname(fs.realpathSync(work)) === fs.realpathSync(os.tmpdir()))
      fs.rmSync(work,{recursive:true,maxRetries:3});
  }
}
verify().catch(error=>{console.error(error);process.exitCode=1;});
