const { Menu, screen } = require('electron');

// Work in desktop DIPs so dragging across monitors also respects their scale.
function windowCommands(win) {
  let drag;
  win.on('blur', () => {
    drag = undefined;
  });
  win.on('maximize', () => {
    drag = undefined;
  });
  const state = () => ({ canResize: !win.isMaximized() && !win.isFullScreen() });
  const changed = () => {
    if (!win.isDestroyed()) win.webContents.send('studio-window-state', state());
  };
  for (const event of ['maximize', 'unmaximize', 'enter-full-screen', 'leave-full-screen'])
    win.on(event, changed);
  return function windowCommand(command, payload) {
    if (command === 'windowState') return state();
    if (command === 'windowMenu') {
      const maximized = win.isMaximized();
      const menu = Menu.buildFromTemplate([
        { label: 'Minimize', click: () => win.minimize() },
        {
          label: maximized ? 'Restore' : 'Maximize',
          click: () => (maximized ? win.unmaximize() : win.maximize()),
        },
        { type: 'separator' },
        { label: 'Close', click: () => win.close() },
      ]);
      const [width, height] = win.getContentSize();
      const x = Math.max(0, Math.min(width, Math.round(Number(payload.x) || 0)));
      const y = Math.max(0, Math.min(height, Math.round(Number(payload.y) || 0)));
      return new Promise((resolve) => menu.popup({ window: win, x, y, callback: () => resolve(true) }));
    }
    if (command === 'windowResizeStart') {
      drag = undefined;
      if (!win.isMaximized() && !win.isFullScreen() && /^(n|s|e|w|ne|nw|se|sw)$/.test(payload.edge)) {
        drag = { edge: payload.edge, start: screen.getCursorScreenPoint(), bounds: win.getBounds() };
      }
      return true;
    }
    if (drag && !win.isMaximized() && !win.isFullScreen()) {
      const { start, bounds, edge } = drag;
      const p = screen.getCursorScreenPoint();
      const [minW, minH] = win.getMinimumSize();
      const right = bounds.x + bounds.width,
        bottom = bounds.y + bounds.height;
      const x = edge.includes('w') ? Math.min(right - minW, bounds.x + p.x - start.x) : bounds.x;
      const y = edge.includes('n') ? Math.min(bottom - minH, bounds.y + p.y - start.y) : bounds.y;
      const width = edge.includes('e') ? Math.max(minW, bounds.width + p.x - start.x) : right - x;
      const height = edge.includes('s') ? Math.max(minH, bounds.height + p.y - start.y) : bottom - y;
      win.setBounds({ x, y, width, height });
    }
    if (command === 'windowResizeEnd') drag = undefined;
    return true;
  };
}
module.exports = { windowCommands };
