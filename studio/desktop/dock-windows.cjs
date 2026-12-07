const fs = require('node:fs');
const path = require('node:path');
const {randomUUID} = require('node:crypto');

const defaultSizes = {
  screens: [960, 720], tree: [440, 650], assets: [540, 680], inspector: [496, 760],
  'animation-preview': [800, 640], animation: [1050, 760], hud: [1050, 760],
  shaders: [1050, 760], rendering: [880, 680], 'game-scenes': [880, 680],
  gameplay: [1000, 720], playtest: [880, 680], art: [1080, 780], build: [700, 640], settings: [780, 680],
};
const validId = id => Object.hasOwn(defaultSizes, id);
const validBounds = b => b && ['x','y','width','height'].every(k => Number.isFinite(b[k])) && b.width > 0 && b.height > 0;
function fitDock(rect, areas) {
  let best = areas[0], overlap = -1, distance = Infinity;
  for (const area of areas) {
    const w = Math.max(0, Math.min(rect.x + rect.width, area.x + area.width) - Math.max(rect.x, area.x));
    const h = Math.max(0, Math.min(rect.y + rect.height, area.y + area.height) - Math.max(rect.y, area.y));
    const d = (area.x + area.width/2 - rect.x - rect.width/2)**2 + (area.y + area.height/2 - rect.y - rect.height/2)**2;
    if (w*h > overlap || (w*h === overlap && d < distance)) {best = area; overlap = w*h; distance = d;}
  }
  const width = Math.min(best.width, Math.max(300, Math.round(rect.width)));
  const height = Math.min(best.height, Math.max(220, Math.round(rect.height)));
  return {x: Math.round(Math.max(best.x, Math.min(rect.x, best.x + best.width - width))),
    y: Math.round(Math.max(best.y, Math.min(rect.y, best.y + best.height - height))), width, height};
}
function installDockWindows(owner, screen, settingsFile, background) {
  let settings = {}, timer, closing = false;
  const pending = new Map(), live = new Map(), initialBounds = new WeakMap();
  try {const data = JSON.parse(fs.readFileSync(settingsFile, 'utf8')); if (data && typeof data === 'object') settings = data;} catch {}
  function save() {
    clearTimeout(timer);
    try {
      fs.mkdirSync(path.dirname(settingsFile), {recursive: true});
      fs.writeFileSync(settingsFile + '.tmp', JSON.stringify(settings));
      fs.renameSync(settingsFile + '.tmp', settingsFile);
    } catch (error) {console.warn('Could not save Studio dock layout:', error.message);}
  }
  function remember(id, win) {
    if (!win.isDestroyed() && !win.isMinimized()) {
      settings[id] = {open:true, bounds:win.getNormalBounds()};
      clearTimeout(timer); timer = setTimeout(save, 200);
    }
  }
  function placement(id, atPointer) {
    const [width, height] = defaultSizes[id], origin = owner.getBounds();
    let rect = validBounds(settings[id]?.bounds) ? settings[id].bounds : {x: origin.x + 44, y: origin.y + 42, width, height};
    if (atPointer) {
      const cursor = screen.getCursorScreenPoint();
      rect = {...rect, x: cursor.x - Math.min(130, rect.width/2), y: cursor.y - 17};
      return fitDock(rect, [screen.getDisplayNearestPoint(cursor).workArea]);
    }
    return fitDock(rect, screen.getAllDisplays().map(d => d.workArea));
  }
  function notify(id, kind) {
    if (!closing && !owner.isDestroyed()) owner.webContents.send('studio-dock-event', {id, kind});
  }
  owner.webContents.setWindowOpenHandler(({url, frameName}) => {
    const ticket = pending.get(frameName);
    if (!ticket || url !== 'about:blank' || ticket.allowed || closing || Date.now() > ticket.until) return {action:'deny'};
    ticket.allowed = true;
    ticket.bounds = placement(ticket.id, ticket.atPointer);
    return {action:'allow', overrideBrowserWindowOptions:{
      ...ticket.bounds, minWidth:300, minHeight:220, backgroundColor:background(),
      show:false, autoHideMenuBar:true,
      webPreferences:{sandbox:true, contextIsolation:true, nodeIntegration:false, preload:undefined},
    }};
  });
  owner.webContents.on('did-create-window', (win, {frameName}) => {
    const ticket = pending.get(frameName);
    pending.delete(frameName);
    if (!ticket?.allowed || live.has(ticket.id)) {win.destroy(); return;}
    const id = ticket.id;
    live.set(id, win);
    initialBounds.set(win, ticket.bounds);
    win.setMenu(null);
    win.webContents.setWindowOpenHandler(() => ({action:'deny'}));
    win.webContents.on('will-navigate', e => e.preventDefault());
    win.on('move', () => remember(id, win));
    win.on('resize', () => remember(id, win));
    win.on('close', e => {
      if (!closing && !owner.isDestroyed()) {e.preventDefault(); notify(id, 'redock');}
    });
    win.on('closed', () => {
      if (live.get(id) !== win) return;
      live.delete(id);
      notify(id, 'closed');
    });
    remember(id, win);
  });
  function close(id, preserve) {
    const win = live.get(id);
    if (win) {remember(id, win); live.delete(id); win.destroy();}
    settings[id] = {...settings[id], open:!!preserve};
    save();
  }
  // Windows adjusts a new native frame to the destination monitor's scale on first show.
  // Reapply its saved outer rectangle there so the frame does not grow on every launch.
  function place(win, rect) {
    const actual = win.getBounds();
    if (Object.keys(rect).every(k => actual[k] === rect[k])) return;
    let requested = rect;
    for (let attempt = 0; attempt < 3; attempt++) {
      win.setBounds(requested);
      const measured = win.getBounds();
      if (measured.x !== rect.x || measured.y !== rect.y || (measured.width === rect.width && measured.height === rect.height)) break;
      requested = {...rect, width:Math.max(300, requested.width + rect.width - measured.width),
        height:Math.max(220, requested.height + rect.height - measured.height)};
    }
  }
  function refit() {
    for (const [id, win] of live) {
      const before = win.getNormalBounds(), after = fitDock(before, screen.getAllDisplays().map(d => d.workArea));
      if (Object.keys(after).some(k => before[k] !== after[k])) {place(win, after); remember(id, win);}
    }
  }
  screen.on('display-removed', refit);
  screen.on('display-metrics-changed', refit);
  function shutdown() {
    closing = true;
    for (const [id, win] of live) remember(id, win);
    save();
  }
  owner.on('close', shutdown);
  owner.on('closed', () => {
    screen.off('display-removed', refit); screen.off('display-metrics-changed', refit);
    for (const win of live.values()) if (!win.isDestroyed()) win.destroy();
  });
  function command(cmd, {id, atPointer, preserve} = {}) {
    if (cmd === 'getDockLayout') return Object.keys(defaultSizes).filter(key => settings[key]?.open === true);
    if (cmd === 'resetDockLayout') {
      // The renderer moves all live hosts home before this call.
      for (const key of [...live.keys()]) close(key, false);
      pending.clear(); settings = {}; save(); return;
    }
    if (!validId(id)) throw Error('Unknown Studio dock.');
    const win = live.get(id);
    switch (cmd) {
      case 'getDockState': return {open:settings[id]?.open === true};
      case 'prepareDock': {
        if (win || closing) return null;
        for (const [key, value] of pending) if (value.id === id || Date.now() > value.until) pending.delete(key);
        const name = 'liquidation-dock-' + randomUUID();
        pending.set(name, {id, atPointer:atPointer === true, until:Date.now()+5000}); return name;
      }
      case 'showDock':
        if (win) {
          win.show();
          const bounds = initialBounds.get(win);
          if (bounds) {place(win, bounds); initialBounds.delete(win);}
          win.focus(); remember(id, win);
        }
        return;
      case 'focusDock': if (win) {if (win.isMinimized()) win.restore(); win.focus();} return;
      case 'closeDock': close(id, closing || preserve === true); return;
      default: throw Error('Unknown Studio dock operation.');
    }
  }
  return {command, shutdown};
}
module.exports = {installDockWindows, fitDock};
