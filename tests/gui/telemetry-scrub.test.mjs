// What the renderer and the Electron main process send to GlitchTip carries no signed URL's fields (exp, sig, open,
// ok), no bearer, no Authorization or Cookie header and no #token= fragment. One case list, run over both scrubbers.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import * as page from '../../src/gui/telemetry-scrub.js';

const main = createRequire(import.meta.url)('../../src/electron/telemetry-scrub.cjs');
const TOKEN = 'tok_' + 'A'.repeat(40);
const SIGNED = 'http://127.0.0.1:8765/media?url=https%3A%2F%2Fx%2Fa.png&ok=K1&exp=1800021600&sig=S1&w=960';
const LEAKS = ['K1', '1800021600', 'S1', 'O1', TOKEN, 'c=1'];
const clean = (out, label) => { const s = JSON.stringify(out); for (const v of LEAKS) assert.ok(!s.includes(v), `${label}: ${v}`); };

for (const [side, scrub] of [['renderer', page], ['main', main]]) {
  test(`${side}: fetch and xhr breadcrumbs lose the signing fields`, () => {
    const crumb = { category: 'fetch', data: { method: 'GET', url: SIGNED, status_code: 200 } };
    const out = scrub.scrubBreadcrumb(crumb);
    clean(out, side);
    assert.equal(out.data.url, 'http://127.0.0.1:8765/media?url=https%3A%2F%2Fx%2Fa.png&ok=[filtered]&exp=[filtered]&sig=[filtered]&w=960');
    assert.equal(out.data.status_code, 200);
    const nav = scrub.scrubBreadcrumb({ category: 'navigation', data: { from: '/', to: `/#token=${TOKEN}` } });
    clean(nav, side);
  });

  test(`${side}: a transaction's spans lose the signing fields`, () => {
    const tx = {
      type: 'transaction',
      transaction: '/',
      spans: [
        { op: 'http.client', description: `GET ${SIGNED}`, data: { url: SIGNED, 'http.query': '?ok=K1&exp=1800021600&sig=S1' } },
        { op: 'resource.img', description: 'http://127.0.0.1:8765/conversations/c/attachments/a?exp=1800021600&sig=S1&open=O1',
          data: { 'http.request_headers': { Authorization: `Bearer ${TOKEN}` } } },
      ],
    };
    const out = scrub.scrubEvent(tx);
    clean(out, side);
    assert.equal(out.spans[0].op, 'http.client');
    assert.equal(out.spans[1].description, 'http://127.0.0.1:8765/conversations/c/attachments/a?exp=[filtered]&sig=[filtered]&open=[filtered]');
  });

  test(`${side}: an event loses the signing fields, the bearer and the credential headers`, () => {
    const event = {
      message: `request failed with Bearer ${TOKEN}`,
      request: { url: SIGNED, query_string: 'ok=K1&exp=1800021600&sig=S1&open=O1',
                 headers: { Authorization: `Bearer ${TOKEN}`, cookie: 'c=1', Accept: '*/*' } },
      breadcrumbs: [{ data: { url: SIGNED } }],
      exception: { values: [{ value: `fetch ${SIGNED}` }] },
    };
    const out = scrub.scrubEvent(event);
    clean(out, side);
    assert.equal(out.request.headers.Accept, '*/*');
    assert.equal(out.request.headers.Authorization, '[filtered]');
    assert.equal(out.request.query_string, 'ok=[filtered]&exp=[filtered]&sig=[filtered]&open=[filtered]');
  });

  test(`${side}: odd shapes pass and the scrub never throws`, () => {
    assert.equal(scrub.scrubEvent(null), null);
    assert.deepEqual(scrub.scrubEvent({ a: 1, b: [true, null] }), { a: 1, b: [true, null] });
    const loop = { a: 'x' };
    loop.self = loop;
    assert.doesNotThrow(() => scrub.scrubEvent(loop));
    assert.equal(scrub.scrubText('?okay=1&look=2'), '?okay=1&look=2');
  });
}

test('the renderer and the main process start Sentry with the scrubbers', () => {
  const src = readFileSync(new URL('../../src/electron/main.cjs', import.meta.url), 'utf8');
  assert.match(src, /beforeSend: scrubEvent/);
  assert.match(src, /beforeSendTransaction: scrubEvent/);
  assert.match(src, /beforeBreadcrumb: scrubBreadcrumb/);
});
