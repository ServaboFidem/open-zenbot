// The page's URL signer must agree byte for byte with src/harness/auth.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { WINDOW_S, isSignedRoute, setSigningKey, signUrl } from '../../src/gui/url-sign.js';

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
    setSigningKey(v.token);
    const out = new URL(signUrl(build(v.path, v.query), v.now * 1000));
    assert.equal(out.searchParams.get('exp'), v.exp, v.path);
    assert.equal(out.searchParams.get('sig'), v.sig, v.path);
  }
  setSigningKey(null);
});

test('a URL that is not a signed route is returned unchanged', () => {
  setSigningKey('t');
  const u = BASE + '/calendar/events?start=2026-01-01';
  assert.equal(signUrl(u, 1e12), u);
  setSigningKey(null);
});

test('with no key every URL is unchanged', () => {
  setSigningKey(null);
  const u = BASE + '/uploads/abc';
  assert.equal(signUrl(u, 1e12), u);
});

test('unsigned params added afterwards keep exp and sig', () => {
  setSigningKey('t');
  const s = signUrl(BASE + '/media?url=' + encodeURIComponent('https://a.b/c.png'), 1e12);
  const out = new URL(s + '&w=960');
  assert.ok(out.searchParams.get('sig'));
  assert.equal(out.searchParams.get('w'), '960');
  assert.equal(WINDOW_S, 21600);
  setSigningKey(null);
});

test('isSignedRoute matches exactly the eight harness routes', () => {
  for (const p of ['/media', '/conversations/c/attachments/a', '/rooms/r/attachments/a', '/uploads/u',
    '/discover/images/c', '/discover/events/e/image', '/music/covers/m', '/conversations/c/design/export.zip']) {
    assert.ok(isSignedRoute(p), p);
  }
  for (const p of ['/media/x', '/uploads', '/uploads/a/b', '/calendar/events', '/conversations/c/design/exportxzip',
    '/conversations/c/attachments', '/discover/events/e/image/x', '/']) {
    assert.ok(!isSignedRoute(p), p);
  }
});
