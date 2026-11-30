// Export a design as PDF or PNG: the main process builds the closed attachment URL from two ids, renders it in a
// window it makes (a fake here: no test opens a real window), and writes the bytes where the Save dialog chose.
import test, { afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const require = createRequire(import.meta.url);
const { pageUrl, exportDesign, pdfOptions, freezeViewportUnits, FREEZE_UNITS, WIDTH, VIEW_HEIGHT, MAX_HEIGHT } = require('../../src/electron/export-design.cjs');
const { safeName } = require('../../src/electron/save-media.cjs');
const BASE = 'http://127.0.0.1:8765';
const roots = [];
afterEach(() => { for (const r of roots.splice(0)) fs.rmSync(r, { recursive: true, force: true }); });

function fakeWindow({ height = 900, fail = null, hang = false } = {}) {
  const w = {
    asked: [], closed: 0,
    height: async () => { if (fail === 'height') throw new Error('boom'); return hang ? new Promise(() => {}) : height; },
    pdf: async size => { w.asked.push(['pdf', size]); if (fail === 'render') throw new Error('boom'); return Buffer.from('%PDF-fake'); },
    png: async size => { w.asked.push(['png', size]); if (fail === 'render') throw new Error('boom'); return Buffer.from('PNGfake'); },
    close: () => { w.closed += 1; },
  };
  return w;
}

function setup({ win = fakeWindow(), choose, timeoutMs } = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'export-design-'));
  roots.push(root);
  const paths = { pictures: path.join(root, 'Pictures'), downloads: path.join(root, 'Downloads') };
  fs.mkdirSync(paths.pictures); fs.mkdirSync(paths.downloads);
  const calls = { dialog: [], windows: [], warned: [] };
  const deps = {
    harnessBase: BASE, paths, fs, storePath: path.join(root, 'media-save.json'), timeoutMs, warn: line => calls.warned.push(line),
    token: () => 'tok',
    dialog: { showSaveDialog: async opts => { calls.dialog.push(opts); return choose ? choose(opts) : { canceled: false, filePath: opts.defaultPath }; } },
    makeWindow: async (url, opts) => { calls.windows.push({ url, opts }); return win; },
  };
  return { root, paths, deps, calls, win };
}

test('the page url is the signed site page route on the harness origin, built from checked parts', () => {
  assert.equal(pageUrl('http://127.0.0.1:8765/', 'c1', 'site', 4, 'bio.html'), 'http://127.0.0.1:8765/conversations/c1/design/site/v/4/bio.html');
  assert.equal(pageUrl(BASE, 'c1', 'a_B-9', 12, 'Old.htm'), `${BASE}/conversations/c1/design/a_B-9/v/12/Old.htm`);
  for (const bad of [['c/1', 'site', 4, 'a.html'], ['c1', 'si te', 4, 'a.html'], ['c1', 'site', 0, 'a.html'], ['c1', 'site', 1.5, 'a.html'], ['c1', 'site', '4', 'a.html'], ['c1', 'site', 4, '../a.html'], ['c1', 'site', 4, 'a.css'], ['c1', 'site', 4, 'a/b.html'], ['c1', 'site', 4, 'a.html?x=1'], ['', 'site', 4, 'a.html'], [null, 'site', 4, 'a.html'], ['c1', 'x'.repeat(81), 4, 'a.html'], ['c1', '..', 4, 'a.html'], ['c1', '', 4, 'a.html'], ['c1', 'a/b', 4, 'a.html']])
    assert.throws(() => pageUrl(BASE, ...bad), JSON.stringify(bad));
  assert.equal(WIDTH, 1440); assert.equal(VIEW_HEIGHT, 900); assert.equal(MAX_HEIGHT, 16000);
});

test('an id holding a slash, a query or dots is an error and makes no window and no dialog', async () => {
  for (const [convId, design, page] of [['c/1', 'site', 'a.html'], ['c1', 'a?x=1', 'a.html'], ['..', 'site', 'a.html'], ['c1', 'site', '../../settings.html']]) {
    const { deps, calls } = setup();
    const out = await exportDesign({ convId, design, version: 4, page, kind: 'pdf', name: 'Page' }, deps);
    assert.ok(out.error, JSON.stringify(out));
    assert.deepEqual(calls.windows, []); assert.deepEqual(calls.dialog, []);
  }
});

test('only pdf and png are made', async () => {
  const { deps, calls } = setup();
  const out = await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'html', name: 'Page' }, deps);
  assert.ok(out.error); assert.deepEqual(calls.windows, []); assert.deepEqual(calls.dialog, []);
});

test('a pdf is the page at 1440 px wide and its own height, written where the dialog chose', async () => {
  const { deps, calls, win, paths } = setup();
  const out = await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'Bakery landing' }, deps);
  const file = path.join(paths.downloads, 'Bakery landing.pdf');
  assert.deepEqual(out, { saved: file });
  assert.equal(calls.windows.length, 1);
  const loaded = new URL(calls.windows[0].url);
  assert.equal(`${loaded.origin}${loaded.pathname}`, `${BASE}/conversations/c1/design/site/v/4/bio.html`);
  assert.deepEqual([...loaded.searchParams.keys()], ['exp', 'sig']);  // signed: the window holds no bearer
  assert.deepEqual(calls.windows[0].opts, { width: WIDTH, height: VIEW_HEIGHT });
  assert.deepEqual(win.asked, [['pdf', { width: 1440, height: 900 }]]);
  assert.equal(fs.readFileSync(file, 'utf8'), '%PDF-fake');
  assert.equal(win.closed, 1);
  assert.deepEqual(JSON.parse(fs.readFileSync(deps.storePath, 'utf8')), { lastDir: paths.downloads });
});

test('a png starts in pictures, the next export in the last folder', async () => {
  const { deps, calls, win, paths, root } = setup();
  const out = await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'png', name: 'Bakery' }, deps);
  assert.deepEqual(out, { saved: path.join(paths.pictures, 'Bakery.png') });
  assert.deepEqual(win.asked, [['png', { width: 1440, height: 900 }]]);
  assert.equal(fs.readFileSync(path.join(paths.pictures, 'Bakery.png'), 'utf8'), 'PNGfake');
  const elsewhere = path.join(root, 'Keep'); fs.mkdirSync(elsewhere);
  fs.writeFileSync(deps.storePath, JSON.stringify({ lastDir: elsewhere }));
  await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'Bakery' }, deps);
  assert.equal(calls.dialog[1].defaultPath, path.join(elsewhere, 'Bakery.pdf'));
});

test('the height asked of the window is the page\'s, a whole number from 1 to 16,000', async () => {
  for (const [said, used] of [[99999, MAX_HEIGHT], [16000, 16000], [12.7, 12], ['640', 640], [-5, 1], [0, 1],
    [NaN, 1], [Infinity, 1], ['tall', 1], [null, 1], [{ valueOf: () => 50 }, 1], [[300], 1]]) {
    const win = fakeWindow({ height: said });
    const { deps } = setup({ win });
    await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps);
    assert.deepEqual(win.asked, [['pdf', { width: WIDTH, height: used }]], `page said ${String(said)}`);
  }
});

test('a cancelled dialog makes no window and writes nothing', async () => {
  const { deps, calls } = setup({ choose: () => ({ canceled: true }) });
  assert.deepEqual(await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'png', name: 'P' }, deps), { canceled: true });
  assert.deepEqual(calls.windows, []); assert.ok(!fs.existsSync(deps.storePath));
});

test('the window is closed after a thrown error, and the error is a sentence', async () => {
  for (const fail of ['height', 'render']) {
    const win = fakeWindow({ fail });
    const { deps, paths, calls } = setup({ win });
    const out = await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps);
    assert.deepEqual(out, { error: 'The design could not be exported.' });
    assert.equal(win.closed, 1);
    assert.deepEqual(fs.readdirSync(paths.downloads), []);
    assert.deepEqual(calls.warned, ['export-design: pdf failed: Error: boom']);  // the cause goes to the log, not the user
  }
});

test('a window that cannot be made is an error', async () => {
  const { deps } = setup();
  deps.makeWindow = async () => { throw new Error('load failed'); };
  assert.deepEqual(await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'png', name: 'P' }, deps), { error: 'The design could not be exported.' });
});

test('a page that never answers is stopped after the time limit and its window closed', async () => {
  const win = fakeWindow({ hang: true });
  const { deps } = setup({ win, timeoutMs: 30 });
  const out = await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps);
  assert.deepEqual(out, { error: 'The design took too long to export.' });
  assert.equal(win.closed, 1);
});

test('a page that does not load within the window\'s own limit is too slow, not broken', async () => {
  const { deps } = setup();
  deps.makeWindow = async () => { throw Object.assign(new Error('the page did not load in time'), { name: 'TimeoutError' }); };
  assert.deepEqual(await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps), { error: 'The design took too long to export.' });
});

test('a window made after the time limit is closed at once', async () => {
  const win = fakeWindow();
  const { deps } = setup({ win, timeoutMs: 20 });
  deps.makeWindow = () => new Promise(resolve => setTimeout(() => resolve(win), 60));
  const out = await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps);
  assert.deepEqual(out, { error: 'The design took too long to export.' });
  await new Promise(r => setTimeout(r, 80));
  assert.equal(win.closed, 1); assert.deepEqual(win.asked, []);
});

test('a write failure answers an error, leaves no file and closes the window', async () => {
  const { deps, win, root } = setup({ choose: () => ({ canceled: false, filePath: path.join(root, 'missing', 'P.pdf') }) });
  const out = await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps);
  assert.match(out.error, /^The file could not be saved \(/);
  assert.ok(!fs.existsSync(path.join(root, 'missing')));
  assert.equal(win.closed, 1); assert.ok(!fs.existsSync(deps.storePath));
});

test('a failed save leaves the file the user chose to overwrite as it was, and no temporary file', async () => {
  for (const fail of ['write', 'rename']) {
    const { deps, paths } = setup();
    const file = path.join(paths.downloads, 'P.pdf');
    fs.writeFileSync(file, 'the old file');
    const broken = Object.assign(new Error('disk full'), { code: 'ENOSPC' });
    deps.fs = {
      ...fs,
      writeFileSync: (p, data, opts) => {
        if (fail === 'write' && p !== deps.storePath) { fs.writeFileSync(p, 'half', opts); throw broken; }
        return fs.writeFileSync(p, data, opts);
      },
      renameSync: (a, b) => { if (fail === 'rename') throw broken; return fs.renameSync(a, b); },
    };
    const out = await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps);
    assert.deepEqual(out, { error: 'The file could not be saved (ENOSPC).' }, fail);
    assert.equal(fs.readFileSync(file, 'utf8'), 'the old file', fail);
    assert.deepEqual(fs.readdirSync(paths.downloads), ['P.pdf'], fail);
  }
});

test('a save over an existing file replaces it whole', async () => {
  const { deps, paths } = setup();
  const file = path.join(paths.downloads, 'P.pdf');
  fs.writeFileSync(file, 'the old file, longer than the new one');
  assert.deepEqual(await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps), { saved: file });
  assert.equal(fs.readFileSync(file, 'utf8'), '%PDF-fake');
  assert.deepEqual(fs.readdirSync(paths.downloads), ['P.pdf']);
});

test('the suggested name is the title made safe, ending .pdf or .png', async () => {
  for (const [name, kind, want] of [['..\\..\\evil', 'pdf', 'evil.pdf'], ['a:b?', 'png', 'ab.png'], ['???', 'pdf', 'design.pdf'],
    ['', 'png', 'design.png'], [undefined, 'pdf', 'design.pdf'], ['x'.repeat(300), 'pdf', null]]) {
    const { deps, calls } = setup({ choose: () => ({ canceled: true }) });
    await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind, name }, deps);
    const base = path.basename(calls.dialog[0].defaultPath);
    if (want) assert.equal(base, want);
    assert.ok(base.endsWith(`.${kind}`), base);
    assert.equal(safeName(base), base);
  }
});

// a stand-in for the page's globals: style sheets (nested rules too) and elements with a style attribute
function fakePage(sheets, inline, { width = 1440, height = 900 } = {}) {
  const style = cssText => ({ cssText });
  const saved = { document: globalThis.document, innerWidth: globalThis.innerWidth, innerHeight: globalThis.innerHeight };
  globalThis.innerWidth = width; globalThis.innerHeight = height;
  const rules = sheets.map(list => ({ cssRules: list.map(r => (Array.isArray(r) ? { cssRules: r.map(t => ({ style: style(t) })) } : { style: style(r) })) }));
  const els = inline.map(t => (t === null ? {} : { style: style(t) }));  // null: an element with no style property (SVG, MathML)
  globalThis.document = { styleSheets: [...rules, { get cssRules() { throw new Error('SecurityError'); } }], querySelectorAll: () => els };
  return { rules, els, restore: () => Object.assign(globalThis, saved) };
}

test('before printing, vh-style units become the pixels they are in the 1440 x 900 window', () => {
  const page = fakePage([['min-height: 60vh; color: red;', 'height: calc(100svh - 80px); margin: -2.5dvh 0 .5lvh;', ['--hero: 72vh;', 'padding: 10vmin 1vmax;']]],
    ['height: 50vb;', 'width: 50vw; top: 1e1vh;']);
  try {
    assert.equal(freezeViewportUnits(), 6);
    const [a, b, c] = page.rules[0].cssRules;
    assert.equal(a.style.cssText, 'min-height: 540px; color: red;');
    assert.equal(b.style.cssText, 'height: calc(900px - 80px); margin: -22.5px 0 4.5px;');
    assert.deepEqual(c.cssRules.map(r => r.style.cssText), ['--hero: 648px;', 'padding: 90px 14.4px;']);
    assert.deepEqual(page.els.map(e => e.style.cssText), ['height: 450px;', 'width: 50vw; top: 90px;']);  // vw does not change with the height
  } finally { page.restore(); }
});

test('nothing else that ends in vh is touched, and an unchanged rule is not written', () => {
  const page = fakePage([['content: "a"; animation-name: fade60vh; color: #60vh0a;', 'grid-area: x.5vh; animation-name: fade-1vh;']], []);
  try {
    const before = page.rules[0].cssRules.map(r => r.style.cssText);
    assert.equal(freezeViewportUnits(), 0);
    assert.deepEqual(page.rules[0].cssRules.map(r => r.style.cssText), before);
  } finally { page.restore(); }
});

test('quoted strings and url(...) stay as written, data: URIs included; the units around them are still fixed', () => {
  const data = 'url("data:image/png;base64,iVBORw0KGgo/12vh/AAAA+3vh==")';
  const kept = [
    'content: "60vh";',
    "content: 'label 60vh';",
    'content: "a \\"60vh\\" b";',
    'font-family: "Grid 3vh", sans-serif;',
    'background: url("a-1vh.png");',
    "background: url('a-1vh.png');",
    'background: url(a-1vh.png);',
    'background: URL( a 2vh.png );',
    `background-image: ${data};`,
    'background-image: url(data:image/svg+xml;utf8,<svg height=%2212vh%22/>);',
  ];
  const page = fakePage([[...kept, `min-height: 60vh; background: ${data} 0 0 / 100% 10vh; content: "10vh";`]], []);
  try {
    assert.equal(freezeViewportUnits(), 1);
    const texts = page.rules[0].cssRules.map(r => r.style.cssText);
    assert.deepEqual(texts.slice(0, kept.length), kept);
    assert.equal(texts.at(-1), `min-height: 540px; background: ${data} 0 0 / 100% 90px; content: "10vh";`);
  } finally { page.restore(); }
});

test('an element whose style attribute has no style property is skipped, not a failure', () => {
  const page = fakePage([[]], [null, 'height: 10vh;', null]);
  try {
    assert.equal(freezeViewportUnits(), 1);
    assert.deepEqual(page.els.map(e => e.style?.cssText), [undefined, 'height: 90px;', undefined]);
  } finally { page.restore(); }
});

test('a long run of digits is passed over quickly, and a number longer than 12 digits is left alone', () => {
  const run = '1'.repeat(200000);
  const page = fakePage([[`--x: ${run}x;`, 'height: 1234567890123vh;']], []);
  try {
    const t = Date.now();
    assert.equal(freezeViewportUnits(), 0);
    assert.ok(Date.now() - t < 1000, `${Date.now() - t} ms`);
    assert.equal(page.rules[0].cssRules[1].style.cssText, 'height: 1234567890123vh;');
  } finally { page.restore(); }
});

test('the code run in the page is the freeze function, called', () => {
  assert.ok(FREEZE_UNITS.startsWith('(function freezeViewportUnits()'));
  assert.ok(FREEZE_UNITS.endsWith(')()'));
});

test('the pdf is one page of the given size in inches, with no margins and the backgrounds on', () => {
  assert.deepEqual(pdfOptions({ width: 1440, height: 960 }), {
    printBackground: true, pageSize: { width: 15, height: 10 }, margins: { top: 0, bottom: 0, left: 0, right: 0 },
    preferCSSPageSize: false, pageRanges: '1',
  });
});

test('with a token, pageUrl is signed with the harness algorithm', async () => {
  const { readFileSync } = await import('node:fs');
  const vectors = JSON.parse(readFileSync(new URL('../fixtures/url_sign_vectors.json', import.meta.url), 'utf8'));
  const { signUrl } = createRequire(import.meta.url)('../../src/electron/harness-auth.cjs');
  const token = vectors[0].token;
  const u = new URL(pageUrl(BASE, 'c1', 'site', 4, 'bio.html', token));
  assert.ok(u.searchParams.get('exp') && u.searchParams.get('sig'));
  const again = new URL(signUrl(token, `${BASE}/conversations/c1/design/site/v/4/bio.html`, Date.now()));
  assert.equal(u.searchParams.get('sig'), again.searchParams.get('sig'));
  assert.equal(u.pathname, '/conversations/c1/design/site/v/4/bio.html');
  assert.equal(u.searchParams.get('design'), null);
});

test('with the gate shut nothing is rendered: no dialog before, no window after one', async () => {
  const { deps, calls } = setup();
  deps.token = () => '';
  assert.deepEqual(await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps), { error: 'The design could not be exported (ZenBot is not running).' });
  assert.deepEqual([calls.dialog.length, calls.windows.length], [0, 0]);
  let open = true;
  deps.token = () => (open ? 'tok' : '');
  deps.dialog = { showSaveDialog: async opts => { calls.dialog.push(opts); open = false; return { canceled: false, filePath: opts.defaultPath }; } };
  assert.deepEqual(await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps), { error: 'The design could not be exported (ZenBot is not running).' });
  assert.deepEqual([calls.dialog.length, calls.windows.length], [1, 0]);
  delete deps.token;  // no gate given: fail closed
  assert.equal((await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps)).error, 'The design could not be exported (ZenBot is not running).');
});

test('the page url is signed only after the Save dialog closed, so a dialog left open cannot outlive its signature', async () => {
  const { deps, calls } = setup();
  let clock = 0;
  const realNow = Date.now;
  deps.dialog = { showSaveDialog: async opts => { calls.dialog.push(opts); clock = 1; return { canceled: false, filePath: opts.defaultPath }; } };
  let signedAfterDialog = null;
  deps.makeWindow = async (url, opts) => { signedAfterDialog = clock === 1 && new URL(url).searchParams.has('sig'); calls.windows.push({ url, opts }); return fakeWindow(); };
  try {
    // the signing reads Date.now(): a window more than 12 h after the dialog opened would still get a fresh signature
    Date.now = () => (clock === 0 ? 0 : 100 * 3600 * 1000);
    assert.ok((await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'pdf', name: 'P' }, deps)).saved);
  } finally { Date.now = realNow; }
  assert.equal(signedAfterDialog, true);
  const exp = Number(new URL(calls.windows[0].url).searchParams.get('exp'));
  assert.ok(exp * 1000 > 100 * 3600 * 1000, 'the signature is from after the dialog');
});

test('a failure whose message holds the signed url is logged without its query', async () => {
  const { deps, calls } = setup();
  deps.makeWindow = async url => { throw Object.assign(new Error(`ERR_FAILED (-2) loading '${url}'`), { name: 'Error' }); };
  assert.deepEqual(await exportDesign({ convId: 'c1', design: 'site', version: 4, page: 'bio.html', kind: 'png', name: 'P' }, deps), { error: 'The design could not be exported.' });
  assert.equal(calls.warned.length, 1);
  assert.doesNotMatch(calls.warned[0], /sig=|exp=|\?/);
  assert.match(calls.warned[0], /^export-design: png failed: Error: ERR_FAILED \(-2\) loading 'http:\/\/127\.0\.0\.1:8765\/conversations\/c1\/design\/site\/v\/4\/bio\.html'$/);
});
