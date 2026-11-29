// The page's own URLs for the harness's media routes carry exp and sig; presentation params are added after signing.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createApi } from '../../src/gui/api.js';
import { WINDOW_S, setSigningKey, signUrl } from '../../src/gui/url-sign.js';
import { previewFrameUrl, previewUrl, saveUrl, sized, viewerFrameUrl } from '../../src/gui/media.js';
import { studioFrameUrl } from '../../src/gui/design.js';
import { createDiscoverApi } from '../../src/gui/discover-api.js';
import { coverSrc } from '../../src/gui/music-api.js';

const BASE = 'http://127.0.0.1:8765';
const TOKEN = 'a-test-token';
const q = (url, k) => new URL(url).searchParams.get(k);
const signed = url => q(url, 'exp') && q(url, 'sig');
const reSign = (url, now) => signUrl(url, now);  // the same key signs the same message to the same sig

test.beforeEach(() => setSigningKey(TOKEN));
test.afterEach(() => setSigningKey(null));

test('every builder gives a signed absolute URL', () => {
  const api = createApi({ baseUrl: BASE, token: TOKEN, fetch: async () => {} });
  for (const u of [api.uploadUrl('u1'), api.designZipUrl('c1'), api.conversationAttachmentUrl('c1', 'a1'), api.attachmentUrl('r1', 'a1'),
    createDiscoverApi(() => {}).imageSrc(BASE, { image: '/discover/images/c1' }),
    createDiscoverApi(() => {}).eventImageSrc(BASE + '/', { image: '/discover/events/e1/image' }),
    coverSrc(BASE, '/music/covers/m1'),
    previewUrl('https://images.pexels.com/p/1.jpeg', { base: BASE, trusted: ['images.pexels.com'] }),
    saveUrl({ src: 'https://x.test/a.png' }, BASE, 'tok')]) {
    assert.ok(signed(u), u);
    assert.ok(u.startsWith(BASE + '/'), u);
  }
});

test('presentation params added after signing keep exp and sig and are not part of the signature', () => {
  const api = createApi({ baseUrl: BASE, token: TOKEN, fetch: async () => {} });
  const att = api.conversationAttachmentUrl('c1', 'a1');
  for (const out of [sized(att, 960), previewFrameUrl(att), studioFrameUrl(att), viewerFrameUrl(att, 'open-tok')]) {
    assert.equal(q(out, 'exp'), q(att, 'exp'));
    assert.equal(q(out, 'sig'), q(att, 'sig'));
    const keys = [...new URL(out).searchParams.keys()];
    assert.equal(new Set(keys).size, keys.length, 'no repeated key');
  }
  assert.equal(q(sized(att, 960), 'w'), '960');
  assert.equal(q(studioFrameUrl(att), 'studio'), '1');
  assert.equal(q(previewFrameUrl(att), 'preview'), '1');
  assert.equal(q(viewerFrameUrl(att, 'open-tok'), 'open'), 'open-tok');
  // a signature does not change when the unsigned params change
  const bare = new URL(att); bare.searchParams.delete('exp'); bare.searchParams.delete('sig');
  assert.equal(q(reSign(sized(bare.toString(), 960), Date.now()), 'sig'), q(att, 'sig'));
});

test('the consent token is part of the signed /media resource', () => {
  const ctx = { base: BASE, trusted: [], unlocked: new Map([['https://cdn.x.net/a.png', 't0k/n']]) };
  const u = previewUrl('https://cdn.x.net/a.png', ctx);
  assert.equal(q(u, 'ok'), 't0k/n');
  const without = new URL(u); without.searchParams.delete('ok');
  assert.notEqual(q(reSign(without.toString().replace(/[?&](exp|sig)=[^&]*/g, ''), Date.now()), 'sig'), q(u, 'sig'));
  assert.equal(previewUrl('https://cdn.x.net/b.png', ctx), null);  // an untrusted host without consent still waits
});

test('a URL signed in the last second of a window stays good for at least 6 hours', () => {
  const lastSecond = (Math.floor(1_800_000_000 / WINDOW_S) + 1) * WINDOW_S - 1;
  const exp = Number(q(signUrl(BASE + '/uploads/u1', lastSecond * 1000), 'exp'));
  assert.ok(exp - lastSecond >= 21600);
});

test('signUrl never throws on a URL it cannot parse', () => {
  assert.equal(signUrl('/uploads/u1'), '/uploads/u1');
  assert.equal(signUrl(''), '');
  assert.equal(signUrl('not a url'), 'not a url');
});

test('openToken posts to the bare route though the page holds the signed URL', async () => {
  const calls = [];
  const fetch = async (url, init = {}) => { calls.push({ url, headers: init.headers }); return { ok: true, status: 200, json: async () => ({ token: 't' }), text: async () => '' }; };
  const api = createApi({ baseUrl: BASE, token: TOKEN, fetch });
  assert.equal(await api.openToken(api.conversationAttachmentUrl('c1', 'a1')), 't');
  assert.equal(calls[0].url, BASE + '/conversations/c1/attachments/a1/open');
});

test('fetchUrl sends the bearer to the harness only, and 401 "Sign in required." signs the page out', async () => {
  const calls = [];
  let status = 200;
  const fetch = async (url, init = {}) => { calls.push({ url, headers: init.headers || {} }); return { ok: status < 400, status, clone() { return this; }, json: async () => ({ detail: 'Sign in required.' }) }; };
  let out = 0;
  const api = createApi({ baseUrl: BASE, token: TOKEN, fetch, onSignedOut: () => { out++; } });
  await api.fetchUrl(BASE + '/uploads/u1?exp=1&sig=x');
  assert.equal(calls[0].headers.Authorization, `Bearer ${TOKEN}`);
  await api.fetchUrl('https://elsewhere.test/a.png');
  assert.equal(calls[1].headers.Authorization, undefined);
  status = 401;
  await api.fetchUrl(BASE + '/uploads/u1');
  assert.equal(out, 1);
  await assert.rejects(api.fetchUrl(BASE + '/uploads/u2'));
});

test('no bare fetch is left in MediaCards, ExportMenu or pdf', () => {
  for (const f of ['MediaCards.jsx', 'ExportMenu.jsx', 'pdf.js']) {
    const text = readFileSync(new URL('../../src/gui/' + f, import.meta.url), 'utf8');
    assert.equal(/(?<![\w.])fetch\(/.test(text), false, f);
  }
});
