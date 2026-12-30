import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { createUnifiAlerts, STALE_MS } = require('../../src/electron/unifi-alerts.cjs');

test('createUnifiAlerts notifies fresh doorbell rings once and skips stale ones on first run', async () => {
  const now = Date.parse('2026-12-30T12:00:00Z');
  const shown = [];
  let saved = null;
  const fresh = {
    id: 'r-fresh',
    summary: 'Doorbell rang at Front Door.',
    occurred_at: new Date(now - 5000).toISOString(),
  };
  const stale = {
    id: 'r-stale',
    summary: 'Old ring.',
    occurred_at: new Date(now - STALE_MS - 10_000).toISOString(),
  };

  const poller = createUnifiAlerts({
    headers: () => ({ Authorization: 'Bearer tok' }),
    get: async () => ({ notify_desktop: true, events: [fresh, stale] }),
    show: msg => shown.push(msg),
    load: () => null,
    save: ids => { saved = ids; },
    now: () => now,
  });

  await poller.poll();
  assert.deepEqual(shown, [{ title: 'Doorbell', body: 'Doorbell rang at Front Door.', eventId: 'r-fresh' }]);
  assert.deepEqual(saved, ['r-stale', 'r-fresh']);

  // Second poll does not repeat
  await poller.poll();
  assert.equal(shown.length, 1);
});

test('createUnifiAlerts stays silent when gate is closed or notify_desktop is off', async () => {
  const shown = [];
  const closed = createUnifiAlerts({
    headers: () => null,
    get: async () => { throw new Error('should not be called'); },
    show: msg => shown.push(msg),
  });
  await closed.poll();
  assert.equal(shown.length, 0);

  const muted = createUnifiAlerts({
    headers: () => ({ Authorization: 'Bearer tok' }),
    get: async () => ({ notify_desktop: false, events: [{ id: 'r1', summary: 'Ring' }] }),
    show: msg => shown.push(msg),
  });
  await muted.poll();
  assert.equal(shown.length, 0);
});
