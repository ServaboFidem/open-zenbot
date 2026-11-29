// The main process's token helpers: the URL signer agrees with the harness's vectors; the token is random and URL-safe.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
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
