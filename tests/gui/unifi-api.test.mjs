import test from 'node:test';
import assert from 'node:assert/strict';
import { createUnifiApi } from '../../src/gui/unifi-api.js';

test('createUnifiApi sends required JSON bodies and encodes event ids', async () => {
  const calls = [];
  const api = createUnifiApi(async (...args) => { calls.push(args); return { ok: true }; });
  await api.status();
  await api.saveSettings({ host: '192.168.1.1' });
  await api.saveKey('k-123');
  await api.forgetKey();
  await api.testConnection();
  await api.refresh();
  await api.events({ limit: 10, kind: 'doorbell_ring', unread: true });
  await api.markRead('evt/1');
  await api.markAllRead();
  await api.testAlert();
  assert.deepEqual(calls, [
    ['GET', '/unifi/status', undefined, undefined],
    ['PUT', '/unifi/settings', { host: '192.168.1.1' }],
    ['PUT', '/unifi/key', { key: 'k-123' }],
    ['DELETE', '/unifi/key'],
    ['POST', '/unifi/test-connection', {}],
    ['POST', '/unifi/refresh', {}],
    ['GET', '/unifi/events', undefined, { limit: 10, kind: 'doorbell_ring', unread: 'true' }],
    ['POST', '/unifi/events/evt%2F1/read', {}],
    ['POST', '/unifi/events/read-all', {}],
    ['POST', '/unifi/test-alert', {}],
  ]);

  const blobCalls = [];
  const apiWithBlob = createUnifiApi(async () => ({}), {
    fetchBlob: async (...args) => { blobCalls.push(args); return { size: 12 }; },
  });
  await apiWithBlob.cameraSnapshot('cam/1');
  await apiWithBlob.cameraSnapshot('cam-2', { highQuality: true });
  assert.deepEqual(blobCalls, [
    ['/unifi/cameras/cam%2F1/snapshot', undefined, 'image/jpeg', undefined],
    ['/unifi/cameras/cam-2/snapshot', { high_quality: 'true' }, 'image/jpeg', undefined],
  ]);
});
