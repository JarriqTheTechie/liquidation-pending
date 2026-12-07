const test = require("node:test");
const assert = require("node:assert/strict");
const {EventEmitter} = require("node:events");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const {fitDock, installDockWindows} = require("./desktop/dock-windows.cjs");

const left = {x:-1920, y:-100, width:1920, height:1080};
const primary = {x:0, y:0, width:1440, height:900};

test("dock bounds preserve left-hand display coordinates and recover onto the remaining display", () => {
  const rect = {x:-1600, y:-20, width:800, height:640};
  assert.deepEqual(fitDock(rect, [primary, left]), rect);
  assert.deepEqual(fitDock(rect, [primary]), {...rect,x:0,y:0});
  assert.deepEqual(fitDock({...rect,width:1800,height:1000}, [primary]), primary);
});
class WindowFixture extends EventEmitter {
  constructor(bounds) {
    super(); this.bounds = bounds; this.webContents = new EventEmitter(); this.messages = [];
    this.webContents.setWindowOpenHandler = cb => {this.onOpen = cb;};
    this.webContents.send = (...args) => this.messages.push(args);
  }
  getBounds() {return this.bounds;}
  getNormalBounds() {return this.bounds;}
  setBounds(rect) {this.bounds=rect;}
  setMenu() {}
  show() {this.visible=true;}
  focus() {this.focused=true;}
  restore() {this.minimized=false;}
  isMinimized() {return !!this.minimized;}
  isDestroyed() {return !!this.destroyed;}
  destroy() {this.destroyed=true; this.emit("closed");}
}
function fixture(t) {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "studio-docks-test-"));
  t.after(() => fs.rmSync(folder, {recursive:true,force:true}));
  const file = path.join(folder, "dock-layout.json");
  const owner = new WindowFixture(primary), screen = new EventEmitter();
  let displays = [primary,left];
  screen.getAllDisplays = () => displays.map(workArea => ({workArea}));
  screen.getCursorScreenPoint = () => ({x:-800,y:200});
  screen.getDisplayNearestPoint = () => ({workArea:left});
  const {command,shutdown} = installDockWindows(owner,screen,file,()=>"#fff");
  function open(id, atPointer=false) {
    const frameName=command("prepareDock",{id,atPointer});
    const spec=owner.onOpen({url:"about:blank",frameName});
    assert.equal(spec.action,"allow");
    const {x,y,width,height}=spec.overrideBrowserWindowOptions;
    const child=new WindowFixture({x,y,width,height});
    owner.webContents.emit("did-create-window",child,{frameName});
    return child;
  }
  return {owner,command,shutdown,open,file,unplug(){displays=[primary];screen.emit("display-removed");}};
}
test("native close waits for the editor to move the host, and redock preserves its last bounds", t => {
  const {owner, command, open, unplug, file} = fixture(t);
  const child = open("tree", true);
  assert.ok(child.bounds.x < 0);
  assert.deepEqual(command("getDockLayout"),["tree"]);
  command("showDock",{id:"tree"});
  assert.ok(child.visible && child.focused);
  child.minimized=true; command("focusDock",{id:"tree"});
  assert.equal(child.minimized,false);
  unplug(); assert.equal(child.bounds.x,0);
  let prevented=false;
  child.emit("close",{preventDefault:()=>{prevented=true;}});
  assert.ok(prevented && !child.destroyed);
  assert.deepEqual(owner.messages.at(-1),["studio-dock-event",{kind:"redock",id:"tree"}]);
  command("closeDock",{id:"tree"});
  assert.ok(child.destroyed);
  const saved=JSON.parse(fs.readFileSync(file,"utf8"));
  assert.deepEqual(saved.tree,{open:false,bounds:child.bounds});
  assert.deepEqual(command("getDockLayout"),[]);
});
test("shutdown keeps open docks for restoration and reset clears native preferences", t => {
  const {owner,command,open,file,shutdown} = fixture(t);
  open("assets");open("animation");shutdown();
  const saved=JSON.parse(fs.readFileSync(file,"utf8"));
  assert.ok(saved.assets.open && saved.animation.open);
  command("resetDockLayout");assert.deepEqual(JSON.parse(fs.readFileSync(file,"utf8")),{});
  owner.emit("closed");
});
test("only named Studio docks prepared by the owner can open, and each ticket opens once", t => {
  const {owner,command} = fixture(t);
  assert.throws(()=>command("prepareDock",{id:"other"}));
  assert.equal(owner.onOpen({url:"about:blank",frameName:"random"}).action,"deny");
  const frameName=command("prepareDock",{id:"inspector"});
  assert.equal(owner.onOpen({url:"about:blank",frameName}).action,"allow");
  assert.equal(owner.onOpen({url:"about:blank",frameName}).action,"deny");
});

test("restoring a dock compensates for mixed-DPI native frame sizing", t => {
  const {command, open} = fixture(t);
  const child = open("inspector", true);
  const saved = {...child.bounds};
  child.show = () => {child.bounds = {...saved,width:saved.width+5,height:saved.height+6};};
  child.setBounds = rect => {child.bounds = {...rect,width:rect.width+1,height:rect.height+2};};
  command("showDock",{id:"inspector"});
  assert.deepEqual(child.bounds,saved);
  command("closeDock",{id:"inspector"});
});