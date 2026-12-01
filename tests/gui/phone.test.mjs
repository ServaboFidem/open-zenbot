import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createCodeActions, canSwitch, switchedOn, pairLink, curlLine, qrModules, countdown, expiresLine, pollMs, SECTION_NOTE, DESKTOP_LINE } from '../../src/gui/phone.js';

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
function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}
// A stand-in for the section: what the code actions tell it, and an api whose calls answer when the test says.
function rig() {
  const calls = { make: [], void: [] };
  const phones = {
    makeCode: () => { const d = deferred(); calls.make.push(d); return d.promise; },
    voidCode: () => { const d = deferred(); calls.void.push(d); return d.promise; },
  };
  const seen = { shown: [], errors: [], busy: [], reloads: 0, alive: true };
  const view = {
    alive: () => seen.alive,
    show: c => seen.shown.push(c),
    error: e => seen.errors.push(e),
    busy: b => seen.busy.push(b),
    reload: async () => { seen.reloads += 1; },
  };
  return { calls, seen, actions: createCodeActions(phones, view) };
}
const tick = () => new Promise(r => setTimeout(r, 0));

test('a second Make while one is out starts nothing, and busy holds until the code is shown', async () => {
  const { calls, seen, actions } = rig();
  const first = actions.make();
  const second = actions.make();
  await tick();
  assert.equal(calls.make.length, 1);
  assert.equal(await second, null);
  assert.deepEqual(seen.busy, ['code']);
  calls.make[0].resolve({ code: 'A' });
  await first;
  assert.deepEqual(seen.shown, [{ code: 'A' }]);
  assert.deepEqual(seen.busy, ['code', '']);  // cleared only once the code was shown
  const third = actions.make();  // free again once the code is applied
  await tick();
  assert.equal(calls.make.length, 2);
  calls.make[1].resolve({ code: 'B' });
  await third;
  assert.deepEqual(seen.shown, [{ code: 'A' }, { code: 'B' }]);
});
test('a failed Make shows its error and can be tried again', async () => {
  const { calls, seen, actions } = rig();
  const p = actions.make();
  calls.make[0].reject(new Error('nope'));
  assert.equal(await p, null);
  assert.equal(seen.errors.at(-1)?.message, 'nope');
  assert.deepEqual(seen.shown, []);
  assert.equal(seen.busy.at(-1), '');
  const again = actions.make();
  await tick();
  assert.equal(calls.make.length, 2);
  calls.make[1].resolve({ code: 'C' });
  await again;
  assert.deepEqual(seen.shown, [{ code: 'C' }]);
});
test('a code made after the section is gone is voided, not shown', async () => {
  const { calls, seen, actions } = rig();
  const p = actions.make();
  seen.alive = false;
  calls.make[0].resolve({ code: 'late' });
  await p;
  assert.deepEqual(seen.shown, []);
  assert.equal(calls.void.length, 1);
});
test('Cancel clears the code only once the harness voided it; a failure keeps it to retry', async () => {
  const { calls, seen, actions } = rig();
  let p = actions.cancel();
  await tick();
  assert.deepEqual(seen.shown, []);  // still shown while the void is out
  calls.void[0].reject(new Error('offline'));
  assert.equal(await p, false);
  assert.deepEqual(seen.shown, []);  // the code and its Cancel stay
  assert.equal(seen.errors.at(-1)?.message, 'offline');
  assert.equal(seen.busy.at(-1), '');
  p = actions.cancel();
  await tick();
  calls.void[1].resolve();
  assert.equal(await p, true);
  assert.deepEqual(seen.shown, [null]);
});
test('the section goes through the code actions', () => {
  const src = readFileSync(new URL('../../src/gui/PhoneSettings.jsx', import.meta.url), 'utf8');
  assert.ok(src.includes('createCodeActions('));
  assert.ok(!/live\.current = false; setCode\(null\);\s*\n\s*await act\('void'/.test(src));
});

// ZenBot on its own HTTPS port (8443 by default) beside other `tailscale serve` handlers
import { pairHost, portProblem, canChangePort, PORT_BUSY, BAD_PORT } from '../../src/gui/phone.js';

test('the pairing host carries the port unless it is 443', () => {
  assert.equal(pairHost('pc.t.ts.net', 8443), 'pc.t.ts.net:8443');
  assert.equal(pairHost('pc.t.ts.net', 443), 'pc.t.ts.net');
  assert.equal(pairHost('pc.t.ts.net', undefined), 'pc.t.ts.net');
  assert.equal(pairLink(pairHost('pc.t.ts.net', 8443), 'a'), 'openzenbot-pair:v1?host=pc.t.ts.net%3A8443&code=a');
});
test('a port is a whole number from 1 to 65535, digits only', () => {
  for (const ok of ['8443', ' 1 ', '65535', '443']) assert.equal(portProblem(ok), null, ok);
  for (const bad of ['', '0', '65536', '84a3', '1.5', '-1', '08443', '1e3', ' ', undefined]) assert.equal(portProblem(bad), BAD_PORT, String(bad));
  assert.equal(BAD_PORT, 'Pick a port from 1 to 65535.');
});
test('the port can change only while ZenBot is not served', () => {
  for (const s of ['on', 'funnel']) assert.equal(canChangePort(s), false, s);
  for (const s of ['off', 'taken', 'stopped', 'no_https', 'missing', 'unknown', 'not_allowed']) assert.equal(canChangePort(s), true, s);
  assert.equal(PORT_BUSY, 'Turn off Reach ZenBot from your phone first.');
});

test('keptPortDraft clears only the draft that was saved', async () => {
  const { keptPortDraft } = await import('../../src/gui/phone.js');
  assert.equal(keptPortDraft('9443', '9443'), null);
  assert.equal(keptPortDraft('9444', '9443'), '9444');
  assert.equal(keptPortDraft(null, '9443'), null);
});
