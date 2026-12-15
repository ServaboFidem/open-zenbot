// The dev scripts run the harness on a vault of its own, so a dev run never edits the installed app's bots.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { devVault } = require('../../src/electron/dev-vault.cjs');

const home = path.join(os.tmpdir(), 'home-of-someone');

function scratchEnv(text) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dev-vault-'));
  const file = path.join(dir, '.env');
  if (text !== null) fs.writeFileSync(file, text);
  return file;
}

test('with no ZEN_VAULT anywhere, dev gets its own vault', () => {
  assert.equal(devVault({}, scratchEnv(null), home), path.join(home, '.zen-agents', 'dev-vault'));
});

test('a ZEN_VAULT in the shell wins', () => {
  assert.equal(devVault({ ZEN_VAULT: '/somewhere/vault' }, scratchEnv(null), home), '');
});

test('a ZEN_VAULT in the .env wins', () => {
  assert.equal(devVault({}, scratchEnv('# mine\nZEN_VAULT=/elsewhere/vault\n'), home), '');
});

test('an empty ZEN_VAULT counts as unset', () => {
  assert.equal(devVault({ ZEN_VAULT: '  ' }, scratchEnv('ZEN_VAULT=\n'), home), path.join(home, '.zen-agents', 'dev-vault'));
});

test('the .env is read into a copy, never the given environment', () => {
  const env = {};
  devVault(env, scratchEnv('OTHER=1\n'), home);
  assert.deepEqual(env, {});
});

test('a blank ZEN_VAULT in the shell gives way to the .env', () => {
  // the harness keeps a variable the shell set, blank or not, over the .env's: so the script exports the .env's
  assert.equal(devVault({ ZEN_VAULT: ' ' }, scratchEnv('ZEN_VAULT=/elsewhere/vault\n'), home), '/elsewhere/vault');
});

test('ZEN_ENV_FILE names the .env, as it does for the harness', () => {
  const moved = scratchEnv('ZEN_VAULT=/custom/vault\n');
  assert.equal(devVault({ ZEN_ENV_FILE: moved }, scratchEnv(null), home), '');
  assert.equal(devVault({ ZEN_ENV_FILE: moved, ZEN_VAULT: '' }, scratchEnv(null), home), '/custom/vault');
});
