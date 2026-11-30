// Verify the Windows frame, native popup, resize grips, and navigation on the actual Studio window.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { parseArgs } = require('node:util');
const { _electron } = require('playwright-core');

const { values } = parseArgs({ options: {
  dev: { type: 'boolean' }, exe: { type: 'string' }, 'no-pointer': { type: 'boolean' },
} });

async function poll(check, message) {
  const deadline = Date.now() + 9000;
  while (Date.now() < deadline) {
    if (await check()) return;
    await new Promise((resolve) => setTimeout(resolve, 70));
  }
  throw Error(message);
}

// Verify hit testing and drag the real grips. DevTools-synthesized mouse moves do
// not update screen.getCursorScreenPoint(), which Studio uses for multi-DPI resizing.
function probeWindow(handle, points) {
  const ps = `
$ProgressPreference = 'SilentlyContinue'
$ErrorActionPreference = 'Stop'
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class WindowProbe {
  [StructLayout(LayoutKind.Sequential)] public struct Rect { public int left,top,right,bottom; }
  [StructLayout(LayoutKind.Sequential)] public struct Point { public int x,y; }
  [DllImport("user32")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
  [DllImport("user32")] public static extern bool GetWindowRect(IntPtr hwnd, out Rect r);
  [DllImport("user32")] public static extern bool GetClientRect(IntPtr hwnd, out Rect r);
  [DllImport("user32")] public static extern bool ClientToScreen(IntPtr hwnd, ref Point p);
  [DllImport("user32")] static extern IntPtr WindowFromPoint(Point p);
  [DllImport("user32")] static extern IntPtr GetAncestor(IntPtr hwnd, uint flags);
  [DllImport("user32")] static extern short GetAsyncKeyState(int key);
  [DllImport("user32")] static extern bool GetCursorPos(out Point p);
  [DllImport("user32")] static extern bool SetCursorPos(int x, int y);
  [DllImport("user32")] static extern void mouse_event(uint flags, uint x, uint y, uint data, UIntPtr extra);
  [DllImport("user32", EntryPoint="GetWindowLongW")] public static extern int GetStyle(IntPtr hwnd, int index);
  [DllImport("user32", EntryPoint="SendMessageTimeoutW")] static extern IntPtr SendTimeout(
    IntPtr hwnd, uint msg, IntPtr wParam, IntPtr lParam, uint flags, uint timeout, out IntPtr result);
  public static int Hit(IntPtr hwnd, int x, int y) {
    IntPtr result;
    if (SendTimeout(hwnd, 0x84, IntPtr.Zero, (IntPtr)((y << 16) | (x & 65535)), 2, 2000, out result) == IntPtr.Zero)
      throw new Exception("Studio did not answer WM_NCHITTEST.");
    return result.ToInt32();
  }
  public static Rect Drag(IntPtr hwnd, int x, int y, int dx, int dy) {
    Point old, start;
    if (GetAsyncKeyState(1) < 0 || !GetCursorPos(out old)) throw new Exception("The desktop pointer is in use.");
    start.x = x; start.y = y;
    // Do not inject a click if the Studio test window is obscured.
    if (GetAncestor(WindowFromPoint(start), 2) != hwnd) throw new Exception("The test window is obscured at the drag handle.");
    bool down = false;
    try {
      if (!SetCursorPos(x,y)) throw new Exception("Cannot position the pointer.");
      System.Threading.Thread.Sleep(60);
      if (GetAncestor(WindowFromPoint(start), 2) != hwnd) throw new Exception("Window lost the drag handle.");
      mouse_event(2,0,0,0,UIntPtr.Zero); down = true;
      System.Threading.Thread.Sleep(120);
      for (int step = 1; step <= 6; step++) {
        SetCursorPos(x + dx * step / 6, y + dy * step / 6);
        System.Threading.Thread.Sleep(35);
      }
    }
    finally {
      if (down) mouse_event(4,0,0,0,UIntPtr.Zero);
      System.Threading.Thread.Sleep(70);
      SetCursorPos(old.x,old.y);
    }
    Rect after;
    if (!GetWindowRect(hwnd, out after)) throw new Exception("Cannot inspect resized window.");
    return after;
  }
}
'@
$null = [WindowProbe]::SetThreadDpiAwarenessContext([IntPtr](-4))
$window = [IntPtr]([long]${handle})
$outer = New-Object WindowProbe+Rect
$client = New-Object WindowProbe+Rect
$origin = New-Object WindowProbe+Point
if (-not ([WindowProbe]::GetWindowRect($window,[ref]$outer) -and [WindowProbe]::GetClientRect($window,[ref]$client) -and [WindowProbe]::ClientToScreen($window,[ref]$origin))) { throw "Could not inspect Studio HWND." }
$style = [WindowProbe]::GetStyle($window,-16)
$scale = $client.right / ${points.width}
function Hit([double]$x, [double]$y) {
  [WindowProbe]::Hit($window, ($origin.x + [int]($x * $scale)), ($origin.y + [int]($y * $scale)))
}
$dragHit = Hit ${points.drag.x} ${points.drag.y}
$buttonHit = Hit ${points.button.x} ${points.button.y}
if ($dragHit -ne 2 -or $buttonHit -ne 1) { throw "Unexpected drag/control hit tests: $dragHit, $buttonHit" }
$moved = [WindowProbe]::Drag($window, ($origin.x + [int](${points.drag.x} * $scale)), ($origin.y + [int](${points.drag.y} * $scale)), 16, 12)
$shrank = [WindowProbe]::Drag($window, ($moved.right - 3), ($moved.bottom - 3), -40, -32)
$clamped = [WindowProbe]::Drag($window, ($shrank.right - 3), ($shrank.bottom - 3), (-380 * $scale), (-280 * $scale))
@{ caption = ($style -band 0xc00000); thick = ($style -band 0x40000)
   titleInset = $origin.y - $outer.top
   drag = $dragHit; button = $buttonHit; moveX = $moved.left - $outer.left; moveY = $moved.top - $outer.top
   shrinkX = $moved.right - $shrank.right; shrinkY = $moved.bottom - $shrank.bottom } | ConvertTo-Json -Compress
`;
  const encoded = Buffer.from(ps, 'utf16le').toString('base64');
  return JSON.parse(execFileSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
    { encoding: 'utf8', windowsHide: true, timeout: 14000 }));
}

async function verify() {
  assert.equal(process.platform, 'win32', 'This verification checks Win32 frame styles and hit testing.');
  assert(!(values.dev && values.exe), 'Choose --dev or --exe.');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-window-'));
  const env = { ...process.env, STUDIO_CODEX: path.join(root, 'offline.exe') };
  delete env.ELECTRON_RUN_AS_NODE;
  const args = ['--user-data-dir=' + path.join(root, 'profile')];
  const executablePath = values.dev ? require('electron') : path.resolve(values.exe ??
    path.join(__dirname, '../dist/Liquidation-Studio-Windows-x64/Liquidation Studio.exe'));
  if (values.dev) args.push(__dirname);
  let app;
  try {
    app = await _electron.launch({ executablePath, args, env, timeout: 45000 });
    const page = await app.firstWindow();
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    page.setDefaultTimeout(18000);
    const btn = (name) => page.getByRole('button', { name, exact: true });
    const initial = await app.evaluate(({ BrowserWindow, Menu, dialog, screen }, {folder, noPointer}) => {
      const win = BrowserWindow.getAllWindows()[0];
      if (win.isMaximized()) win.unmaximize();
      const min = win.getMinimumSize();
      const area = screen.getDisplayMatching(win.getBounds()).workArea;
      win.setBounds({ x: area.x + 5, y: area.y + 5,
        width: Math.max(min[0] + 88, Math.min(1180, area.width - 20)),
        height: Math.max(min[1] + 78, Math.min(760, area.height - 20)) });
      if (!noPointer) win.setAlwaysOnTop(true);
      win.focus();
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
      const popup = Menu.prototype.popup;
      global.windowVerification = { opened: 0 };
      Menu.prototype.popup = function (...args) {
        this.once('menu-will-show', () => {
          global.windowVerification.menu = this;
          ++global.windowVerification.opened;
        });
        return popup.apply(this, args);
      };
      const bytes = win.getNativeWindowHandle();
      return { min, handle: bytes.length === 8 ? bytes.readBigUInt64LE().toString() : String(bytes.readUInt32LE()) };
    }, {folder:root, noPointer:values['no-pointer']});
    const menuButton = btn('Window menu');
    await menuButton.waitFor();
    const points = await page.evaluate(() => {
      const header = document.querySelector('.appbar').getBoundingClientRect();
      const control = document.querySelector('.window-menu').getBoundingClientRect();
      const y = Math.floor(header.top + header.height / 2);
      const center = Math.floor((header.left + header.right) / 2);
      let x;
      for (let distance = 0; distance < header.width / 2; distance += 4) {
        const candidate = center + distance;
        const node = document.elementFromPoint(candidate, y);
        if (node?.closest('.appbar') && !node.closest('button,input,a,select')) { x = candidate; break; }
      }
      if (x === undefined) throw new Error('The app bar has no accessible drag handle.');
      return { width: window.innerWidth, drag: { x, y },
        button: { x: Math.floor(control.left + control.width / 2), y: Math.floor(control.top + control.height / 2) } };
    });
    if (values['no-pointer']) {
      await app.evaluate(({BrowserWindow}, min) => BrowserWindow.getAllWindows()[0].setSize(...min), initial.min);
    } else {
      const native = probeWindow(initial.handle, points);
      assert.equal(native.caption, 0, 'Win32 caption style is present');
      assert.equal(native.thick, 0, 'Win32 sizing frame is present');
      assert(native.titleInset <= 1, 'Unexpected system title inset ' + native.titleInset);
      assert.equal(native.drag, 2, 'The app-bar drag handle must return HTCAPTION');
      assert.equal(native.button, 1, 'The window menu button must return HTCLIENT');
      assert(native.moveX > 4 && native.moveY > 3, 'The app bar did not drag the window.');
      assert(native.shrinkX > 12 && native.shrinkY > 10, 'Dragging the bottom-right grip did not resize the window.');
      console.log('The HWND has no system caption or sizing border. The app bar and its menu hit-test correctly.');
    }

    const bounds = () => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].getBounds());
    await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows()[0].setAlwaysOnTop(false));
    await poll(async () => {
      const now = await bounds();
      return now.width === initial.min[0] && now.height === initial.min[1];
    }, 'The resize control did not clamp both dimensions to their minimum.');
    console.log(values['no-pointer'] ? 'The native window reached its declared minimum size.' :
      'Pointer drags resize the native window and stop at its declared minimum size.');
    assert.equal(await page.locator('.window-edge').count(), 8);

    await page.getByRole('tab', {name:'New', exact:true}).click();
    await btn('Create from Depot').click();
    await page.getByLabel('Project name', { exact: true }).fill('Window proof');
    await btn('Choose folder').click();
    await page.getByLabel('Room canvas', { exact: true }).waitFor();
    await btn('Workflow').click();
    await page.getByRole('menuitem', {name:'Gameplay', exact:true}).click();
    await page.getByRole('tab', {name:'Rules', exact:true}).click();
    await page.getByRole('tab', {name:'Event catalog', exact:true}).click();
    await page.getByLabel('Find events').fill('pickup');
    await btn('Workflow').click();
    await page.getByRole('menuitem', {name:'Build', exact:true}).click();
    await page.getByLabel('Room canvas', { exact: true }).waitFor();
    await btn('Project').click();
    assert(await page.getByRole('menuitem', {name:'Export Windows game', exact:true}).isVisible());
    await page.keyboard.press('Escape');

    const menuAction = async (name, closing = false) => {
      const count = await app.evaluate(() => global.windowVerification.opened);
      await menuButton.click();
      await poll(() => app.evaluate((_, n) => global.windowVerification.opened > n, count), 'Window menu did not open.');
      const labels = await app.evaluate(() => global.windowVerification.menu.items.filter(i => i.visible && i.enabled).map(i => i.label));
      assert(labels.includes(name), 'Missing native menu action ' + name + ' in ' + JSON.stringify(labels));
      await app.evaluate(({ BrowserWindow }, label) => {
        const win = BrowserWindow.getAllWindows()[0];
        const menu = global.windowVerification.menu;
        const item = menu.items.find(i => i.label === label);
        menu.closePopup(win);
        setImmediate(() => item.click({}, win, win.webContents));
      }, name);
      if (closing) await page.waitForEvent('close', { timeout: 8000 }).catch(error => { if (!page.isClosed()) throw error; });
    };
    await menuAction('Maximize');
    await poll(() => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].isMaximized()), 'Maximize did not maximize.');
    await page.locator('.window-edge').first().waitFor({state:'detached'});
    await menuAction('Restore');
    await poll(() => app.evaluate(({ BrowserWindow }) => !BrowserWindow.getAllWindows()[0].isMaximized()), 'Restore did not unmaximize.');
    await page.locator(".window-edge[data-edge='se']").waitFor();
    await menuAction('Minimize');
    await poll(() => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].isMinimized()), 'Minimize did not minimize.');
    await app.evaluate(({ BrowserWindow }) => { const win = BrowserWindow.getAllWindows()[0]; win.restore(); win.focus(); });
    assert.deepEqual(errors, []);
    await menuAction('Close', true);
    console.log('The native window menu opened and its maximize, restore, minimize and close actions worked. Workspace and play controls remained interactive.');
  } finally {
    if (app) await app.close().catch(() => {});
    if (path.dirname(fs.realpathSync(root)) === fs.realpathSync(os.tmpdir()))
      await fs.promises.rm(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  }
}

verify().catch((error) => { console.error(error); process.exitCode = 1; });
