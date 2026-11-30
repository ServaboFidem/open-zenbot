import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { canSwitch, pairLink, curlLine, qrModules, countdown, expiresLine, pollMs, SECTION_NOTE, DESKTOP_LINE } from '../../src/gui/phone.js';

test('off, on and funnel can be switched', () => {
  for (const s of ['off', 'on', 'funnel']) assert.equal(canSwitch(s), true, s);
  for (const s of ['missing', 'not_allowed', 'unknown', 'stopped', 'no_https', 'taken', '', undefined]) assert.equal(canSwitch(s), false, String(s));
});
test('the pairing link and the curl line', () => {
  assert.equal(pairLink('pc.t.ts.net', 'a_b-c'), 'openzenbot-pair:v1?host=pc.t.ts.net&code=a_b-c');
  assert.equal(curlLine('https://pc.t.ts.net/', 'C'),
    `curl -X POST https://pc.t.ts.net/phones/pair -H "Content-Type: application/json" -d '{"code":"C","name":"My phone"}'`);
});
test('qrModules is a square of at least 21', () => {
  const m = qrModules('x');
  assert.ok(m.length >= 21);
  assert.ok(m.every(r => r.length === m.length && r.every(c => typeof c === 'boolean')));
});
test('countdown', () => {
  const now = Date.parse('2026-11-29T10:00:00Z');
  assert.equal(countdown(new Date(now + 598000).toISOString(), now), '9:58 left');
  assert.equal(countdown(new Date(now - 1000).toISOString(), now), '');
  assert.equal(countdown('nonsense', now), '');
});
test('expiresLine and pollMs', () => {
  const d = '2027-02-01T00:00:00Z';
  assert.equal(expiresLine({ expires_at: d }), `Signs out if unused after ${new Date(d).toLocaleDateString()}`);
  assert.equal(pollMs({ live: true }), 3000);
  assert.equal(pollMs({ live: false }), 30000);
  assert.equal(pollMs(undefined), 30000);
});
test('the fixed sentences', () => {
  assert.equal(DESKTOP_LINE, "The desktop app's own sign-in ends when ZenBot quits: restart ZenBot to end it.");
  assert.equal(SECTION_NOTE, "Any device signed in to your tailnet can reach this address. It still needs a paired phone's sign-in.");
});
test('PhoneSettings.jsx avoids raw html and browser storage', () => {
  const src = readFileSync(new URL('../../src/gui/PhoneSettings.jsx', import.meta.url), 'utf8');
  for (const bad of ['dangerouslySetInnerHTML', 'localStorage', 'sessionStorage']) assert.ok(!src.includes(bad), bad);
});
