import test from 'node:test';
import assert from 'node:assert/strict';
import { channelLabel, doorbellBannerText, hostError, portError, showsUnifi, watcherLabel } from '../../src/gui/unifi.js';

test('showsUnifi requires active status', () => {
  assert.equal(showsUnifi(null), false);
  assert.equal(showsUnifi({ active: false }), false);
  assert.equal(showsUnifi({ active: true }), true);
});

test('watcherLabel reports state clearly', () => {
  assert.equal(watcherLabel({ active: false }), 'Inactive');
  assert.equal(watcherLabel({ active: true, doorbell_watch: false }), 'Paused');
  assert.equal(watcherLabel({ active: true, doorbell_watch: true, watcher_state: 'watching' }), 'Watching');
  assert.equal(watcherLabel({ active: true, doorbell_watch: true, watcher_state: 'unavailable' }), 'Protect unavailable');
  assert.equal(watcherLabel({ active: true, doorbell_watch: true, watcher_state: 'error', watcher_error: 'auth' }), 'Error (auth)');
});

test('hostError and portError validate input', () => {
  assert.equal(hostError(''), '');
  assert.equal(hostError('192.168.1.1'), '');
  assert.match(hostError('https://192.168.1.1'), /valid local IP/);
  assert.equal(portError('443'), '');
  assert.match(portError('70000'), /1 to 65535/);
});

test('doorbellBannerText and channelLabel format alerts cleanly', () => {
  assert.equal(doorbellBannerText(null), '');
  assert.equal(doorbellBannerText({ summary: 'Doorbell rang at Front.' }), 'Doorbell rang at Front.');
  assert.equal(channelLabel('sonos', 'sent'), 'Sonos: sent');
  assert.equal(channelLabel('sms', 'capped'), 'SMS: daily limit');
  assert.equal(channelLabel('desktop', 'queued'), 'Desktop: notified');
});
