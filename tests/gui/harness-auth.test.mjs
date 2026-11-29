// The main process's token helpers: the URL signer agrees with the harness's vectors; the token is random and URL-safe.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs, { readFileSync, writeFileSync, mkdirSync, mkdtempSync, existsSync, rmSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { PassThrough } from 'node:stream';
import { createRequire } from 'node:module';
const { makeToken, signUrl, authHeaders, devToken } = createRequire(import.meta.url)('../../src/electron/harness-auth.cjs');

const vectors = JSON.parse(readFileSync(new URL('../fixtures/url_sign_vectors.json', import.meta.url), 'utf8'));
const BASE = 'http://127.0.0.1:8765';
const build = (path, query) => {
  const p = path.split('/').map(encodeURIComponent).join('/');
  const qs = new URLSearchParams(query).toString();
  return BASE + p + (qs ? '?' + qs : '');
};

test('every shared vector signs to the same exp and sig as the harness', () => {
  assert.ok(vectors.length > 0);
  for (const v of vectors) {
    const out = new URL(signUrl(v.token, build(v.path, v.query), v.now * 1000));
    assert.equal(out.searchParams.get('exp'), v.exp, v.path);
    assert.equal(out.searchParams.get('sig'), v.sig, v.path);
  }
});

test('a route that is not signed comes back unchanged', () => {
  const u = BASE + '/calendar/events?start=2026-01-01';
  assert.equal(signUrl('t', u, 1e12), u);
  assert.equal(signUrl('t', 'not a url', 1e12), 'not a url');
});

test('makeToken is 43 URL-safe characters and never repeats', () => {
  const a = makeToken(), b = makeToken();
  assert.match(a, /^[A-Za-z0-9_-]{43}$/);
  assert.notEqual(a, b);
});

test('authHeaders is a bearer', () => {
  assert.deepEqual(authHeaders('abc'), { Authorization: 'Bearer abc' });
});

test('devToken reads one line, drops a BOM and answers at once', async () => {
  const s = new PassThrough();
  const p = devToken({ stdin: s });
  s.write('\uFEFFthe-token\r\nrest');
  assert.equal(await p, 'the-token');
});

test('devToken answers an empty string when stdin ends or nothing comes', async () => {
  const s = new PassThrough();
  const p = devToken({ stdin: s });
  s.end();
  assert.equal(await p, '');
  assert.equal(await devToken({ stdin: new PassThrough(), waitMs: 20 }), '');
  assert.equal(await devToken({ stdin: { isTTY: true, on() {} } }), '');
  assert.equal(await devToken({}), '');
});

// the one-time fallback file (developer mode, when stdin gives nothing)
const NAME = 'dev-token-' + 'a1b2c3d4'.repeat(4);
const fresh = () => {
  const root = mkdtempSync(join(tmpdir(), 'zen-token-'));
  const dir = join(root, 'vault-settings');
  mkdirSync(dir);
  return { root, dir };
};
const noStdin = () => ({ isTTY: true, on() {} });

test('devToken: a line on stdin wins over a file', async () => {
  const { root, dir } = fresh();
  const file = join(dir, NAME);
  writeFileSync(file, 'from-file\n');
  const s = new PassThrough();
  const p = devToken({ stdin: s, argv: ['--zen-token-file=' + file], fs, settingsDir: dir });
  s.write('from-stdin\n');
  assert.equal(await p, 'from-stdin');
  assert.ok(existsSync(file));
  rmSync(root, { recursive: true, force: true });
});

test('devToken: with no stdin the file at the allowed place is read and deleted', async () => {
  const { root, dir } = fresh();
  const file = join(dir, NAME);
  writeFileSync(file, '\uFEFFfile-token\r\nmore');
  const t = await devToken({ stdin: noStdin(), argv: ['x', '--zen-token-file=' + file], fs, settingsDir: dir });
  assert.equal(t, 'file-token');
  assert.ok(!existsSync(file));
  rmSync(root, { recursive: true, force: true });
});

test('devToken: a wrong name, another folder, or a link gives nothing and leaves the file', async () => {
  const { root, dir } = fresh();
  const bad = join(dir, 'dev-token-short');
  writeFileSync(bad, 'x\n');
  const other = join(root, NAME);
  writeFileSync(other, 'x\n');
  const nested = join(dir, 'sub');
  mkdirSync(nested);
  writeFileSync(join(nested, NAME), 'x\n');
  const target = join(root, 'target');
  writeFileSync(target, 'x\n');
  const link = join(dir, NAME);
  let linked = true;
  try { symlinkSync(target, link); } catch { linked = false; }
  const cases = [bad, other, join(nested, NAME), join(dir, 'missing')];
  if (linked) cases.push(link);
  for (const f of cases) {
    assert.equal(await devToken({ stdin: noStdin(), argv: ['--zen-token-file=' + f], fs, settingsDir: dir }), '', f);
  }
  for (const f of [bad, other, join(nested, NAME), target]) assert.ok(existsSync(f), f);
  if (linked) assert.ok(existsSync(link));
  assert.equal(await devToken({ stdin: noStdin(), argv: [], fs, settingsDir: dir }), '');
  rmSync(root, { recursive: true, force: true });
});
