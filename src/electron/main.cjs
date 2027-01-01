const { app, BrowserWindow, protocol, net, ipcMain, dialog, shell, Notification, powerMonitor, session, Tray, Menu, nativeImage, powerSaveBlocker } = require('electron');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { saveMedia } = require('./save-media.cjs');
const { exportDesign, pdfOptions, FREEZE_UNITS, TIMEOUT_MS: EXPORT_TIMEOUT_MS } = require('./export-design.cjs');
const { loadEnvFile } = require('./env-file.cjs');
const { createArrival } = require('./arrival.cjs');
const { createUnifiAlerts } = require('./unifi-alerts.cjs');
const { createWebcamAlerts } = require('./webcam-alerts.cjs');
const { createIdleReport } = require('./idle-report.cjs');
const { applySavedDsn, settingsDir } = require('./tracing-settings.cjs');
const { registerMorningEmail } = require('./morning-email.cjs');
const { registerTelnyxTexts } = require('./telnyx-texts.cjs');
const { allowFrameNavigation } = require('./frame-nav.cjs');
const { createUpdateChecker } = require('./update-check.cjs');
const { runtimePaths } = require('./runtime-paths.cjs');
const { openTray, closeToTray, allClosed, startsHidden } = require('./tray.cjs');
const { createBriefingKeeper } = require('./briefing-keeper.cjs');
const { makeToken, devToken, createGate } = require('./harness-auth.cjs');

// The installed app (or ZEN_MANAGED=1 from the repo) sets itself up, runs its own harness and checks for updates
// (managed-app.cjs); a developer run does none of that. Its bundled uv and harness are in <resources>: from the repo
// only ZEN_RESOURCES points at them, else a folder that does not exist, so setup fails at its first uv step.
const managed = app.isPackaged || process.env.ZEN_MANAGED === '1';
// one app, in a tray: a second launch hands over to the first ('second-instance') and quits
if (!app.requestSingleInstanceLock()) { app.quit(); return; }
// Closing the window hides it (tray.cjs); only a real quit closes it. Registered before the managed handler, which
// calls app.quit() again after stopping the harness, so that second quit still sees this flag.
let quitting = false;
app.on('before-quit', () => { quitting = true; });
let trayParts = null;
const resources = app.isPackaged ? process.resourcesPath : (process.env.ZEN_RESOURCES || path.join(__dirname, 'no-bundled-resources'));
const paths = managed ? runtimePaths({ userData: app.getPath('userData'), resources, platform: process.platform }) : null;

// first: every setting below reads the environment; the .env (the repo's, or <userData>/.env for the installed
// app) fills what the shell left unset
const envLoaded = loadEnvFile(managed ? paths.envFile : path.join(__dirname, '..', '..', '.env'));
if (envLoaded.length) console.log(`.env: ${envLoaded.length} ${envLoaded.length === 1 ? 'setting' : 'settings'} (${envLoaded.sort().join(', ')})`);

// Settings > Tracing's saved DSN wins over .env (and '' saved turns it off); the preload reads the same env
// a relative ZEN_VAULT counts from the folder the harness runs in: the installed app's own harness runs in paths.harness
const vaultBase = managed ? paths.harness : process.cwd();
const dsnSource = applySavedDsn(process.env, vaultBase);
if (dsnSource === 'saved') console.log('sentry: DSN from vault-settings/tracing.json');

// The installed app runs its own harness, always on 127.0.0.1: ZEN_HARNESS_URL can only move its port. The URL is
// written back, so the page (the preload reads the same env), the harness it starts and everything below name one.
const managedPort = managed ? (require('./harness-process.cjs').ownPort(process.env.ZEN_HARNESS_URL) || 8765) : null;
if (managed) process.env.ZEN_HARNESS_URL = `http://127.0.0.1:${managedPort}`;

// The harness this app talks to: frame navigation, arrival polling and Save… all name the same base.
// The harness's sign-in token, for this whole run: the installed app makes it here and hands it to every harness it
// starts; developer mode takes the one scripts/dev.* wrote to stdin (devToken, in whenReady). Only the page's own
// index.html may ask for it (harness:token); it is never in an environment, a command line, a URL or a log.
let harnessToken = managed ? makeToken() : '';
// Every call this process makes to the harness asks this one gate first (the bearer, a signed URL): in the installed
// app it is open only while our own harness child is established, from when it said on its stdout that it is listening
// and answered our token until it exits or is being stopped (harness-process.cjs opens and closes it), so nothing that
// happens to hold the port meanwhile (a leftover, a stray) is sent the token; in developer mode it opens once the token
// the dev script gave this run is read, since that script started the harness with it.
const gate = createGate(() => harnessToken);
const NO_TOKEN = "Start ZenBot with scripts/dev.sh or scripts/dev.ps1: the app needs the harness's sign-in token.";
const harnessBase = () => (process.env.ZEN_HARNESS_URL || 'http://127.0.0.1:8765').replace(/\/+$/, '');

// ZEN_GLITCHTIP_DSN set: errors and crashes from the shell, errors and traces from the renderer, go to GlitchTip.
// Started before the app is ready. The renderer reaches it over IPC only (the bundled preload), never the network.
const glitchtipDsn = (process.env.ZEN_GLITCHTIP_DSN || '').trim();
if (glitchtipDsn) {
  const Sentry = require('@sentry/electron/main');
  // errors and crashes only: the main process's own requests are the app's files; the renderer traces
  const { scrubEvent, scrubBreadcrumb } = require('./telemetry-scrub.cjs');
  Sentry.init({
    dsn: glitchtipDsn, sendDefaultPii: false, dataCollection: { userInfo: false }, ipcMode: Sentry.IPCMode.Classic,
    // the main process's own calls carry the bearer and sign URLs: no exp, sig, open, ok, bearer or #token= leaves
    beforeSend: scrubEvent,
    beforeSendTransaction: scrubEvent,
    beforeBreadcrumb: scrubBreadcrumb,
  });
}

// The renderer is served from its own origin, app://openzenbot, so the harness
// can admit exactly that origin in CORS (ZEN_GUI_ORIGINS) and the page's
// CSP can name the harness loopback origin as its only connect target.
protocol.registerSchemesAsPrivileged([{ scheme: 'app', privileges: { standard: true, secure: true, supportFetchAPI: true } }]);
const ROOT = path.join(__dirname, '..', '..', 'dist');  // the built app: `npm run build`

function serveApp(request) {
  const { pathname } = new URL(request.url);
  const rel = pathname === '/' ? 'index.html' : pathname.replace(/^\/+/, '');
  const file = path.normalize(path.join(ROOT, rel));
  if (!file.startsWith(ROOT + path.sep) || rel.includes('..')) return new Response('not found', { status: 404 });
  return net.fetch(pathToFileURL(file).toString());
}

const appWindows = new WeakSet();
// page: index.html (the workspace) or setup.html (the installed app's setup and start screen)
// started hidden (--hidden, at sign-in): the first window stays out of sight and the tray is all there is; with no
// tray it shows, or nothing could open it
let firstWindow = true;
const hasTray = () => trayParts !== null;
function createWindow(page = 'index.html') {
  const show = !firstWindow || !startsHidden(process.argv, hasTray());
  firstWindow = false;
  const win = new BrowserWindow({
    show,
    width: 1440, height: 960, minWidth: 375, minHeight: 640,
    title: 'OpenZenBot', icon: path.join(__dirname, '..', 'assets', 'zenbot-enso-icon.png'), backgroundColor: '#f5f5f5', autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(ROOT, 'preload.cjs'), nodeIntegration: false, contextIsolation: true, sandbox: true,
      // the sandboxed preload cannot read package.json: it reads these from process.argv
      additionalArguments: [`--zen-version=${app.getVersion()}`, `--zen-managed=${managed ? '1' : '0'}`],
    }
  });
  appWindows.add(win.webContents);
  // links in a bot's reply (target=_blank) open in the system browser; only http(s), never a new app window
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) shell.openExternal(url);
    return { action: 'deny' };
  });
  win.webContents.on('will-navigate', (event, url) => {
    if (url !== win.webContents.getURL()) event.preventDefault();
  });
  // a framed page (a bot's design) can navigate its own frame, which will-navigate never sees: keep every
  // subframe on the harness's own origin or this machine
  win.webContents.on('will-frame-navigate', (event) => {
    if (!event.isMainFrame && !allowFrameNavigation(event.url, harnessBase())) event.preventDefault();
  });
  closeToTray(win, { isQuitting: () => quitting, hasTray, onHidden: () => trayParts && trayParts.onHidden() });
  if (!managed && !harnessToken) {
    // developer mode, started without the harness's token: say so instead of showing a workspace that can only fail
    win.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(`<!doctype html><meta charset="utf-8"><title>OpenZenBot</title><body style="font:16px system-ui;padding:2rem"><p>${NO_TOKEN}</p>`));
  } else {
    win.loadURL(`app://openzenbot/${page}`);
  }
  return win;
}
// Export as PDF or PNG: an offscreen window for one bot-made page (export-design.cjs builds its URL, never the renderer).
// Its scripts run as in the preview, under the harness's closed policy; the window has no preload, its own in-memory
// session (no permission, no download), goes nowhere else and opens nothing. A load that fails, answers other than
// 200 or takes longer than the limit closes it. Once loaded, the DevTools protocol pins the viewport at WIDTH x
// VIEW_HEIGHT and scale 1, as in a normal window on any display, and it stays so: the PNG is captured beyond that
// viewport (so vh is what it is on screen, and a 16,000 px page is not doubled on a display scaled above 1), and the
// PDF, whose print layout would resolve vh against the whole page, is printed after vh-style units are fixed to their
// on-screen pixels (FREEZE_UNITS). A hidden, non-offscreen window was tried first: a protocol screenshot never answered
// there, and capturePage after a resize sometimes failed (UnknownVizError).
const MEASURE = '(() => { const d = document.documentElement, b = document.body; return Math.max(d.scrollHeight, b ? b.scrollHeight : 0); })()';
let exportSessionReady = false;
function exportSession() {
  const ses = session.fromPartition('export-design');  // no persist: prefix, so in memory only
  if (!exportSessionReady) {
    ses.setPermissionRequestHandler((_wc, _permission, answer) => answer(false));
    ses.setPermissionCheckHandler(() => false);
    ses.setDevicePermissionHandler(() => false);
    ses.on('will-download', event => event.preventDefault());
    exportSessionReady = true;
  }
  return ses;
}
async function makeExportWindow(url, { width, height }) {
  const win = new BrowserWindow({
    show: false, width, height, useContentSize: true,
    webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false, session: exportSession(), offscreen: true, backgroundThrottling: false },
  });
  const wc = win.webContents;
  // One limit for everything this window does, from its making: when it passes the window is destroyed, whatever the
  // page is doing (a page that blocks its main thread after load would otherwise hold any call that needs it), and
  // every wait below races it (bounded), so none can outlive the window.
  let timer;
  const close = () => { clearTimeout(timer); if (!win.isDestroyed()) win.destroy(); };
  const limit = new Promise((_, reject) => {
    timer = setTimeout(() => { close(); reject(Object.assign(new Error('the export did not finish in time'), { name: 'TimeoutError' })); }, EXPORT_TIMEOUT_MS);
  });
  limit.catch(() => {});  // nobody may be waiting when it fires
  const bounded = work => Promise.race([work, limit]);
  const refuse = event => event.preventDefault();
  wc.on('will-navigate', refuse);
  wc.on('will-redirect', refuse);
  wc.on('will-frame-navigate', refuse);
  wc.setWindowOpenHandler(() => ({ action: 'deny' }));
  const cdp = wc.debugger;
  let status = 0;
  wc.once('did-navigate', (_event, _url, code) => { status = code; });
  try {
    await bounded(wc.loadURL(url));
    if (status !== 200) throw new Error(`the page answered ${status}`);
    // the viewport the page is measured, captured and frozen at, whatever size and scale the display gives the window
    // (with the display at scale 2 the window alone came out about 700 px tall)
    cdp.attach('1.3');
    await bounded(cdp.sendCommand('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false }));
  } catch (e) { close(); throw e; }
  return {
    // measured in a world of its own, so the page's scripts cannot replace what measures it; still only a number
    height: () => bounded(wc.executeJavaScriptInIsolatedWorld(1001, [{ code: MEASURE }])),
    pdf: async size => {
      await bounded(wc.executeJavaScriptInIsolatedWorld(1001, [{ code: FREEZE_UNITS }]));
      return bounded(wc.printToPDF(pdfOptions(size)));
    },
    png: async ({ width: w, height: h }) => {
      const shot = await bounded(cdp.sendCommand('Page.captureScreenshot',
        { format: 'png', clip: { x: 0, y: 0, width: w, height: h, scale: 1 }, captureBeyondViewport: true }));
      const png = Buffer.from(String(shot?.data || ''), 'base64');
      if (!png.length) throw new Error('the capture came back empty');
      return png;
    },
    close,
  };
}

// IPC from this app's own pages only (never a framed page or another origin)
const fromApp = (event, page = '') => String(event.senderFrame?.url || '').startsWith(`app://openzenbot/${page}`);
// The update check, on GitHub Releases: Settings checks by hand in every run; the installed app also checks at launch
// and daily (update-check.cjs). open() opens only this repo's release pages.
const updateStore = () => path.join(app.getPath('userData'), 'update-check.json');
const checker = createUpdateChecker({
  version: app.getVersion(),
  fetch: (url, opts) => net.fetch(url, opts),
  readStore: () => JSON.parse(require('node:fs').readFileSync(updateStore(), 'utf8')),
  writeStore: s => require('node:fs').writeFileSync(updateStore(), JSON.stringify(s)),
  openExternal: url => shell.openExternal(url),
});
function handleUpdates() {
  const handle = (channel, fn) => ipcMain.handle(channel, (event, arg) => {
    if (!fromApp(event)) throw new Error('not allowed');
    return fn(arg);
  });
  handle('updates:get', () => checker.get());
  handle('updates:check', () => checker.check());
  handle('updates:skip', v => {
    if (typeof v !== 'string' || v.length > 32) throw new Error('a version is a short string');
    return checker.skip(v);
  });
  handle('updates:set-auto', on => {
    if (typeof on !== 'boolean') throw new Error('on is true or false');
    return checker.setAuto(on);
  });
  handle('updates:open', () => checker.open());
}
let arrivalStarted = false;
// A new weekly digest: poll the harness every 60 s; the notice's click brings the window forward and opens Music > This week.
function startArrivalPolling() {
  if (arrivalStarted) return;
  arrivalStarted = true;
  const base = harnessBase();
  const store = path.join(app.getPath('userData'), 'arrival-notified.json');
  const fs = require('node:fs');
  const arrival = createArrival({
    headers: () => gate.headers(),
    load: () => { try { const v = JSON.parse(fs.readFileSync(store, 'utf8')); return Array.isArray(v) ? v : null; } catch { return null; } },
    save: ids => fs.writeFileSync(store, JSON.stringify(ids)),
    get: async (p, headers) => { const r = await net.fetch(base + p, { headers }); if (!r.ok) throw new Error(String(r.status)); return r.json(); },
    show: ({ title, body }) => {
      if (!Notification.isSupported()) return;
      const n = new Notification({ title, body });
      n.on('click', () => {
        let win = BrowserWindow.getAllWindows()[0];
        if (!win) { createWindow(); win = BrowserWindow.getAllWindows()[0]; }
        if (win.isMinimized()) win.restore();
        win.show(); win.focus();
        const open = () => win.webContents.send('open-music');
        if (win.webContents.isLoading()) win.webContents.once('did-finish-load', () => setTimeout(open, 500)); else open();
      });
      n.show();
    },
  });
  arrival.poll();
  setInterval(() => arrival.poll(), 60_000);
  const unifiStore = path.join(app.getPath('userData'), 'unifi-notified.json');
  const unifiAlerts = createUnifiAlerts({
    headers: () => gate.headers(),
    load: () => { try { const v = JSON.parse(fs.readFileSync(unifiStore, 'utf8')); return Array.isArray(v) ? v : null; } catch { return null; } },
    save: ids => fs.writeFileSync(unifiStore, JSON.stringify(ids)),
    get: async (p, headers) => { const r = await net.fetch(base + p, { headers }); if (!r.ok) throw new Error(String(r.status)); return r.json(); },
    show: ({ title, body }) => {
      if (!Notification.isSupported()) return;
      const n = new Notification({ title, body });
      n.on('click', () => {
        let win = BrowserWindow.getAllWindows()[0];
        if (!win) { createWindow(); win = BrowserWindow.getAllWindows()[0]; }
        if (win.isMinimized()) win.restore();
        win.show(); win.focus();
        const open = () => win.webContents.send('open-unifi');
        if (win.webContents.isLoading()) win.webContents.once('did-finish-load', () => setTimeout(open, 500)); else open();
      });
      n.show();
    },
  });
  unifiAlerts.poll();
  setInterval(() => unifiAlerts.poll(), 3_000);
  const webcamStore = path.join(app.getPath('userData'), 'webcam-notified.json');
  const webcamAlerts = createWebcamAlerts({
    headers: () => gate.headers(),
    load: () => { try { const v = JSON.parse(fs.readFileSync(webcamStore, 'utf8')); return Array.isArray(v) ? v : null; } catch { return null; } },
    save: ids => fs.writeFileSync(webcamStore, JSON.stringify(ids)),
    get: async (p, headers) => { const r = await net.fetch(base + p, { headers }); if (!r.ok) throw new Error(String(r.status)); return r.json(); },
    show: ({ title, body }) => {
      if (!Notification.isSupported()) return;
      const n = new Notification({ title, body });
      n.on('click', () => {
        let win = BrowserWindow.getAllWindows()[0];
        if (!win) { createWindow(); win = BrowserWindow.getAllWindows()[0]; }
        if (win.isMinimized()) win.restore();
        win.show(); win.focus();
        const open = () => win.webContents.send('open-webcam');
        if (win.webContents.isLoading()) win.webContents.once('did-finish-load', () => setTimeout(open, 500)); else open();
      });
      n.show();
    },
  });
  webcamAlerts.poll();
  setInterval(() => webcamAlerts.poll(), 3_000);
  startIdleReport();
}
// The computer's idle time goes to the harness every 60 s, and at once when the user comes back (checked every 5 s),
// so it knows when it may dream (POST /dream/idle).
let idleReport = null;
function startIdleReport() {
  if (idleReport) return;
  const base = harnessBase();
  idleReport = createIdleReport({
    idleSeconds: () => powerMonitor.getSystemIdleTime(),
    headers: () => gate.headers(),
    post: async (p, body, headers) => {
      await net.fetch(base + p, { method: 'POST', headers: { ...headers, 'content-type': 'application/json' }, body: JSON.stringify(body) });
    },
  });
  idleReport.start();
}
// the window the tray brings back: a hidden one is shown, a destroyed one made again
function showWindow() {
  const win = BrowserWindow.getAllWindows().find(w => !w.isDestroyed() && appWindows.has(w.webContents));
  if (!win) { createWindow(managed ? 'index.html' : undefined); return; }
  if (win.isMinimized()) win.restore();
  win.show(); win.focus();
}
function startTray() {
  const fs = require('node:fs');
  const store = path.join(app.getPath('userData'), 'tray.json');
  trayParts = openTray({
    Tray, Menu,
    icon: nativeImage.createFromPath(path.join(__dirname, '..', 'assets', 'zenbot-enso-icon.png')),
    showWindow, quit: () => app.quit(),
    notify: body => { if (Notification.isSupported()) new Notification({ title: 'ZenBot', body }).show(); },
    seenStore: {
      read: () => { try { return JSON.parse(fs.readFileSync(store, 'utf8')).seen === true; } catch { return false; } },
      write: () => fs.writeFileSync(store, JSON.stringify({ seen: true })),
    },
  });
}
// Wake tasks, the stay-awake hold and start at sign-in (briefing-keeper.cjs); the harness says when briefings are due
// Start at sign-in: Electron's login item on Windows and macOS; on Linux an XDG autostart entry (autostart.cjs)
function loginItem(fs) {
  if (process.platform !== 'linux') {
    return {
      setLoginItem: o => app.setLoginItemSettings(o),
      getLoginItem: () => app.getLoginItemSettings({ args: ['--hidden'] }).openAtLogin,
    };
  }
  const a = require('./autostart.cjs').createAutostart({
    env: process.env, home: app.getPath('home'), execPath: process.execPath, join: path.join,
    fs: {
      mkdir: d => fs.mkdirSync(d, { recursive: true }),
      write: (f, t) => fs.writeFileSync(f, t, { mode: 0o644 }),
      rename: (x, y) => fs.renameSync(x, y),
      remove: f => fs.rmSync(f, { force: true }),
      exists: f => fs.existsSync(f),
    },
  });
  return { setLoginItem: o => (o.openAtLogin ? a.enable() : a.disable()), getLoginItem: () => a.enabled() };
}
let keeper = null;
function startKeeper() {
  const fs = require('node:fs');
  const { execFile } = require('node:child_process');
  keeper = createBriefingKeeper({
    platform: process.platform, managed, headers: () => gate.headers(),
    fetchStatus: async headers => {
      const r = await net.fetch(`${harnessBase()}/briefings`, { headers, signal: AbortSignal.timeout(10_000) });
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    },
    // schtasks.exe from an argument array, never a shell
    runSchtasks: args => new Promise((resolve, reject) => {
      // by full path, as build/installer.nsh does, so no schtasks.exe found elsewhere on PATH is run
      const exe = path.join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'schtasks.exe');
      execFile(exe, args, { windowsHide: true, timeout: 20_000 }, err => (err ? reject(err) : resolve()));
    }),
    writeTaskXml: async xml => {
      const file = path.join(app.getPath('temp'), `openzenbot-wake-${process.pid}-${Date.now()}.xml`);
      fs.writeFileSync(file, String.fromCharCode(0xfeff) + xml, { encoding: 'utf16le', mode: 0o600 });  // schtasks reads UTF-16
      return { path: file, remove: () => { try { fs.unlinkSync(file); } catch { /* gone */ } } };
    },
    powerSaveBlocker,
    ...loginItem(fs),
  });
  const handle = (channel, fn) => ipcMain.handle(channel, (event, arg) => {
    if (!fromApp(event)) throw new Error('not allowed');
    return fn(arg);
  });
  handle('briefing-keeper:get', () => keeper.loginState());
  handle('briefing-keeper:set-login', on => {
    if (typeof on !== 'boolean') throw new Error('on is true or false');
    return keeper.setLogin(on);
  });
  handle('briefing-keeper:refresh', async () => { await keeper.sync(); return keeper.loginState(); });
  keeper.start();
}
app.whenReady().then(async () => {
  protocol.handle('app', serveApp);
  if (!managed) {
    harnessToken = await devToken({ stdin: process.stdin, argv: process.argv, fs: require('node:fs'), settingsDir: settingsDir(process.env, vaultBase) });
    if (harnessToken) gate.open('dev');  // the harness the dev script started with this token
  }
  // the workspace page asks for the token once, synchronously, before its first request; setup.html never gets it
  ipcMain.on('harness:token', event => { event.returnValue = fromApp(event, 'index.html') ? harnessToken : ''; });
  // The app's IPC channels (Sentry adds its own when the DSN is set): the renderer asks for a directory or a file, the user
  // picks one in the OS dialog; or it asks to save a preview, and the user picks where in the OS save dialog. Then the
  // update check's updates:* (handleUpdates) and, in the installed app, the setup page's setup:* (managed-app.cjs).
  ipcMain.handle('pick-directory', async () => {
    const r = await dialog.showOpenDialog({ properties: ['openDirectory'] });
    return r.canceled ? null : r.filePaths[0];
  });
  ipcMain.handle('pick-file', async () => {
    const r = await dialog.showOpenDialog({ properties: ['openFile'] });
    return r.canceled ? null : r.filePaths[0];
  });
  // Browse your vault: the vault's root in the OS file manager. The page sends no path (open-vault.cjs)
  ipcMain.handle('open-vault', event => {
    if (!fromApp(event)) throw new Error('not allowed');
    return require('./open-vault.cjs').openVault({ shell, base: vaultBase });
  });
  // Save…: the page names a harness URL and a file name; the dialog names the path; nothing else is written
  ipcMain.handle('save-media', (event, args) => saveMedia(args, {
    harnessBase: harnessBase(),
    dialog: { showSaveDialog: opts => dialog.showSaveDialog(BrowserWindow.fromWebContents(event.sender), opts) },
    headers: () => gate.headers(),
    fetch: (url, init) => net.fetch(url, init),
    storePath: path.join(app.getPath('userData'), 'media-save.json'),
    paths: { pictures: app.getPath('pictures'), downloads: app.getPath('downloads') },
    fs: require('node:fs'),
  }));
  // Export as PDF or PNG: the page sends ids, a version, a page name, a kind and a title; the URL is built here and the dialog names the path
  ipcMain.handle('export-design', (event, args) => {
    if (!fromApp(event)) throw new Error('not allowed');
    const { convId, design, version, page, kind, name } = args || {};
    return exportDesign({ convId, design, version, page, kind, name }, {
      harnessBase: harnessBase(), token: () => gate.token(),
      dialog: { showSaveDialog: opts => dialog.showSaveDialog(BrowserWindow.fromWebContents(event.sender), opts) },
      makeWindow: makeExportWindow,
      storePath: path.join(app.getPath('userData'), 'media-save.json'),
      paths: { pictures: app.getPath('pictures'), downloads: app.getPath('downloads') },
      fs: require('node:fs'),
    });
  });
  registerMorningEmail(ipcMain, appWindows, settingsDir(process.env, vaultBase));
  registerTelnyxTexts(ipcMain, appWindows, settingsDir(process.env, vaultBase));
  handleUpdates();
  startTray();
  startKeeper();
  if (managed) {
    require('./managed-app.cjs').startManaged({ app, ipcMain, shell, net, createWindow, checker, paths, port: managedPort, fromApp, startArrivalPolling, hidden: startsHidden(process.argv, hasTray()), token: harnessToken, gate });
    return;
  }
  createWindow();
  if (harnessToken) startArrivalPolling();
  app.on('second-instance', showWindow);
  app.on('activate', showWindow);  // macOS Dock: a window hidden to the tray is shown, none is made again
});
app.on('before-quit', () => { if (idleReport) idleReport.stop(); if (keeper) keeper.stop(); });
// closing the last window leaves ZenBot in the tray; the tray's Quit (or the OS) ends it. With no tray it quits.
app.on('window-all-closed', () => allClosed({ hasTray, quit: () => app.quit() }));
