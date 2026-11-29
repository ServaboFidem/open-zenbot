// The page's and Electron's signed routes against the fixture the harness's list is checked with
// (tests/test_signed_routes.py): a route added to one of the three lists only fails a test.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { SIGNED_ROUTES as PAGE, isSignedRoute as pageSigned } from '../../src/gui/url-sign.js';

const electron = createRequire(import.meta.url)('../../src/electron/harness-auth.cjs');
const fixture = JSON.parse(readFileSync(new URL('../fixtures/signed_routes.json', import.meta.url), 'utf8'));

for (const [side, routes, signed] of [
  ['page', PAGE, pageSigned],
  ['electron', electron.SIGNED_ROUTES, electron.isSignedRoute],
]) {
  test(`${side}: every signed route has exactly one sample`, () => {
    assert.equal(routes.length, fixture.signed.length);
    for (const re of routes) assert.equal(fixture.signed.filter(p => re.test(p)).length, 1, String(re));
    for (const p of fixture.signed) {
      assert.equal(routes.filter(re => re.test(p)).length, 1, p);
      assert.equal(signed(p), true, p);
    }
  });

  test(`${side}: look-alikes are not signed`, () => {
    for (const p of fixture.not_signed) assert.equal(signed(p), false, p);
  });
}
