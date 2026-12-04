// Verify both project formats persist the controls edited in Gameplay > Settings.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {parseArgs} = require("node:util");
const {setTimeout:delay} = require("node:timers/promises");
const {_electron} = require("playwright-core");
const {settings, tab, workflow} = require("./verify_navigation.cjs");

const {values} = parseArgs({options:{dev:{type:"boolean"},exe:{type:"string"}}});
const repo = path.resolve(__dirname,"..");
const executable = values.dev ? require("electron") : path.resolve(values.exe || path.join(repo,"dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe"));
const templates = values.dev ? path.join(repo,"engine/example") : path.join(path.dirname(executable),"resources/templates");
const id = "project.parry";
const expected = {keys:["C"],mouse:["RIGHT"],gamepad:["WEST"],axis:{source:"rightX",direction:-1,deadzone:.35}};
const button = (scope,name)=>scope.getByRole("button",{name,exact:true});

async function verify() {
  const scratch = fs.mkdtempSync(path.join(os.tmpdir(),"studio-project-actions-"));
  const env = {...process.env};
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await _electron.launch({executablePath:executable,env,args:["--user-data-dir="+path.join(scratch,"profile"),...(values.dev?[__dirname]:[])]});
  let passed = false;
  try {
    const page = await app.firstWindow();
    page.setDefaultTimeout(20000);
    const field = name => page.getByLabel(name,{exact:true});
    const errors = [];
    page.on("pageerror",error=>errors.push(error.message));
    for(const starter of ["depot","adventure"]) {
      const root = path.join(scratch,starter);
      fs.cpSync(path.join(templates,starter),root,{recursive:true});
      await app.evaluate(({BrowserWindow,dialog},folder)=>{
        BrowserWindow.getAllWindows()[0].setContentSize(1450,900);
        dialog.showOpenDialog = async()=>({canceled:false,filePaths:[folder]});
      },root);
      const controls = async()=>{
        await button(page,"Open project").click();
        if(starter==="depot") await settings(page,"Controls");
        else {
          await workflow(page,"Gameplay");
          await tab(page,"Settings","Gameplay purposes").click();
          await button(page.getByRole("navigation",{name:"Settings collections"}),"Controls").click();
        }
      };
      await controls();
      await field("Project action name").fill("parry");
      await button(page,"Add action").click();
      await field(id+" keyboard binding 1").selectOption("C");
      await field(id+" mouse binding 1").selectOption("RIGHT");
      await field(id+" gamepad binding 1").selectOption("WEST");
      await field(id+" stick axis").selectOption("rightX");
      await field(id+" axis direction").selectOption("-1");
      await field(id+" deadzone").fill("0.35");
      await button(page,"Save project").click();
      const read = ()=>JSON.parse(fs.readFileSync(path.join(root,"game.json"))).mechanicBindings?.[id];
      for(let i=0;i<100&&!read()?.axis;i++) await delay(100);
      assert.deepEqual(read(),expected,starter);
      if(starter==="adventure") assert.equal(JSON.parse(fs.readFileSync(path.join(root,"campaign.json"))).projectInputs,undefined);
      await button(page,"Project browser").click();
      await controls();
      assert.equal(await field(id+" deadzone").inputValue(),"0.35",starter);
      assert.equal(await field(id+" mouse binding 1").inputValue(),"RIGHT",starter);
      await button(page,"Project browser").click();
    }
    assert.deepEqual(errors,[]);
    passed=true;
    console.log("Room and continuous custom actions persisted keyboard, mouse, gamepad and stick bindings after reopening.");
  } finally {
    await app.close();
    if(passed)fs.rmSync(scratch,{recursive:true,force:true});else console.error("Fixture:",scratch);
  }
}
verify().catch(error=>{console.error(error);process.exitCode=1;});
