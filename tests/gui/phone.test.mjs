import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { canSwitch, switchedOn, pairLink, curlLine, qrModules, countdown, expiresLine, pollMs, SECTION_NOTE, DESKTOP_LINE } from '../../src/gui/phone.js';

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
test('the switch shows on while serve is on or open through Funnel', () => {
  // in funnel the switch reads on, so a click sends on: false (the harness switches off only its own handler)
  for (const s of ['on', 'funnel']) assert.equal(switchedOn(s), true, s);
  for (const s of ['off', 'taken', 'no_https', 'stopped', 'unknown', 'not_allowed', 'missing', undefined, null])
    assert.equal(switchedOn(s), false, String(s));
  const src = readFileSync(new URL('../../src/gui/PhoneSettings.jsx', import.meta.url), 'utf8');
  assert.ok(src.includes('checked={switchedOn(status.state)}'));
});
test('the line that carries the pairing code has no Copy button', () => {
  const src = readFileSync(new URL('../../src/gui/PhoneSettings.jsx', import.meta.url), 'utf8');
  for (const line of src.split(/\r?\n/).filter(l => l.includes('curlLine(') || l.includes('code.code')))
    assert.ok(!/copy\(/i.test(line), line.trim());
  assert.ok(!/copy\([^)]*code/.test(src));
});
test('a code made after the section is gone is voided', () => {
  const src = readFileSync(new URL('../../src/gui/PhoneSettings.jsx', import.meta.url), 'utf8');
  const body = src.slice(src.indexOf('async function makeCode'), src.indexOf('async function voidCode'));
  assert.ok(/!alive\.current/.test(body) && /voidCode\(\)\.catch/.test(body), body);
});
