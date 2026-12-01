// The phone client: one function per /phones and /tailscale route.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createPhoneApi } from '../../src/gui/phone-api.js';

test('each function hits its route with the right method, path and body', async () => {
  const seen = [];
  const api = createPhoneApi(async (method, path, body, params) => { seen.push([method, path, body, params]); return {}; });
  await api.status();
  await api.serve(true);
  await api.list();
  await api.makeCode();
  await api.voidCode();
  await api.revoke('a/b');
  await api.revokeAll();
  assert.deepEqual(seen, [
    ['GET', '/tailscale/status', undefined, undefined],
    ['PUT', '/tailscale/serve', { on: true }, undefined],
    ['GET', '/phones', undefined, undefined],
    ['POST', '/phones/pairing', {}, undefined],
    ['DELETE', '/phones/pairing', undefined, undefined],
    ['DELETE', '/phones/a%2Fb', undefined, undefined],
    ['POST', '/phones/revoke-all', {}, undefined],
  ]);
});

test('setPort puts the port', async () => {
  const seen = [];
  const api = createPhoneApi(async (method, path, body, params) => { seen.push([method, path, body, params]); return {}; });
  await api.setPort(9443);
  assert.deepEqual(seen, [['PUT', '/tailscale/port', { port: 9443 }, undefined]]);
});
