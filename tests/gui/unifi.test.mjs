import test from 'node:test';
import assert from 'node:assert/strict';
import {
  activeDeviceFilter,
  applyUnifiStatusResult,
  buildStepChartPaths,
  channelLabel,
  deviceKindLabel,
  doorbellBannerText,
  formatBitrate,
  formatBytes,
  formatUptime,
  fleetUpdateStatus,
  hostError,
  liveState,
  portError,
  protectCameraUrl,
  scheduleSerialPoll,
  showsUnifi,
  subscribeUnifiEvents,
  totalTraffic,
  updateStatus,
  watcherLabel,
} from '../../src/gui/unifi.js';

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

test('applyUnifiStatusResult updates on success and preserves status on transient failure', () => {
  const ok = applyUnifiStatusResult(
    { status: null, unread: 0, retry: true },
    { ok: true, status: { active: true, unread_alerts: 3 } },
  );
  assert.deepEqual(ok, { status: { active: true, unread_alerts: 3 }, unread: 3, retry: false });
  assert.equal(showsUnifi(ok.status), true);

  const failed = applyUnifiStatusResult(ok, { ok: false, error: new Error('network') });
  assert.deepEqual(failed, { status: { active: true, unread_alerts: 3 }, unread: 3, retry: true });
  assert.equal(showsUnifi(failed.status), true);

  const initialFail = applyUnifiStatusResult(
    { status: null, unread: 0, retry: false },
    { ok: false, error: new Error('timeout') },
  );
  assert.deepEqual(initialFail, { status: null, unread: 0, retry: true });

  const authFail = applyUnifiStatusResult(ok, { ok: false, error: { status: 401 } });
  assert.deepEqual(authFail, { status: { active: true, unread_alerts: 3 }, unread: 3, retry: false });

  const signedOutFail = applyUnifiStatusResult(ok, { ok: false, error: new Error('x'), signedOut: true });
  assert.deepEqual(signedOutFail, { status: { active: true, unread_alerts: 3 }, unread: 3, retry: false });
});

function fakeTimers() {
  let nextId = 1;
  const scheduled = [];
  const cleared = [];
  return {
    scheduled,
    cleared,
    setTimer: (fn, delay) => {
      const id = nextId++;
      scheduled.push({ id, fn, delay });
      return id;
    },
    clearTimer: id => { cleared.push(id); },
  };
}

test('subscribeUnifiEvents syncs on connected (including internal retries), backs off, and resets after a real event', () => {
  const timers = fakeTimers();
  const handlers = [];
  const stopped = [];
  const received = [];
  let opens = 0;

  const stop = subscribeUnifiEvents({
    subscribe: onEvent => {
      const idx = handlers.length;
      handlers.push(onEvent);
      return () => stopped.push(idx);
    },
    onEvent: ev => received.push(ev),
    onOpen: () => { opens += 1; },
    baseDelayMs: 2000,
    maxDelayMs: 8000,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
    now: () => 1000,
  });

  assert.equal(handlers.length, 1);
  assert.equal(opens, 0);

  // Server signals connected right after queue registration
  handlers[0]({ kind: 'connected' });
  assert.equal(opens, 1);
  assert.deepEqual(received, []);

  // Internal stream_error + recovery emits another connected event and triggers onOpen
  handlers[0]({ kind: 'stream_error' });
  assert.equal(timers.scheduled.length, 0);
  handlers[0]({ kind: 'connected' });
  assert.equal(opens, 2);

  // Exponential backoff capped at 8000: 2000, 4000, 8000, 8000 (even if connected fired before immediate EOF)
  handlers[0]({ kind: 'end', state: 'lost' });
  assert.equal(timers.scheduled[0].delay, 2000);
  timers.scheduled[0].fn();
  assert.equal(opens, 2);
  handlers[1]({ kind: 'connected' });
  assert.equal(opens, 3);

  handlers[1]({ kind: 'end', state: 'lost' });
  assert.equal(timers.scheduled[1].delay, 4000);
  timers.scheduled[1].fn();

  handlers[2]({ kind: 'end', state: 'lost' });
  assert.equal(timers.scheduled[2].delay, 8000);
  timers.scheduled[2].fn();

  handlers[3]({ kind: 'end', state: 'lost' });
  assert.equal(timers.scheduled[3].delay, 8000);
  timers.scheduled[3].fn();

  // A real event resets backoff back to 2000
  handlers[4]({ kind: 'doorbell_ring', id: 'evt-1' });
  assert.deepEqual(received, [{ kind: 'doorbell_ring', id: 'evt-1' }]);
  handlers[4]({ kind: 'end', state: 'lost' });
  assert.equal(timers.scheduled[4].delay, 2000);

  // Cleanup cancels pending retry timer without throwing
  stop();
  assert.deepEqual(timers.cleared, [timers.scheduled[4].id]);
  timers.scheduled[4].fn();
  assert.equal(handlers.length, 5);
});

test('scheduleSerialPoll waits for completion before arming the next poll and stops on cleanup', async () => {
  const timers = fakeTimers();
  let calls = 0;
  let release;
  const stop = scheduleSerialPoll(() => {
    calls += 1;
    return new Promise(resolve => { release = resolve; });
  }, 2000, { setTimer: timers.setTimer, clearTimer: timers.clearTimer });

  assert.equal(timers.scheduled.length, 1);
  assert.equal(timers.scheduled[0].delay, 2000);

  // Start first poll; while in flight, no second timer is armed
  const firstRun = timers.scheduled[0].fn();
  assert.equal(calls, 1);
  assert.equal(timers.scheduled.length, 1);

  release();
  await firstRun;
  assert.equal(timers.scheduled.length, 2);
  assert.equal(timers.scheduled[1].delay, 2000);

  // Cleanup while a poll is in flight cancels re-arming
  const secondRun = timers.scheduled[1].fn();
  assert.equal(calls, 2);
  stop();
  release();
  await secondRun;
  assert.equal(timers.scheduled.length, 2);
});

test('subscribeUnifiEvents keeps auth failures terminal and stops active streams on cleanup', () => {
  const timers = fakeTimers();
  const handlers = [];
  let stopped = 0;

  const stopAuth = subscribeUnifiEvents({
    subscribe: onEvent => { handlers.push(onEvent); return () => { stopped += 1; }; },
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
  });
  handlers[0]({ kind: 'end', state: 'auth' });
  assert.equal(timers.scheduled.length, 0);
  stopAuth();
  assert.equal(stopped, 0);

  let signedOut = false;
  const stopSignedOut = subscribeUnifiEvents({
    subscribe: onEvent => { handlers.push(onEvent); return () => { stopped += 1; }; },
    isSignedOut: () => signedOut,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
  });
  signedOut = true;
  handlers[1]({ kind: 'end', state: 'lost' });
  assert.equal(timers.scheduled.length, 0);
  stopSignedOut();
  assert.equal(stopped, 0);

  const timersActive = fakeTimers();
  let activeStopped = 0;
  const stopActive = subscribeUnifiEvents({
    subscribe: () => () => { activeStopped += 1; },
    setTimer: timersActive.setTimer,
    clearTimer: timersActive.clearTimer,
  });
  stopActive();
  assert.equal(activeStopped, 1);
});

test('subscribeUnifiEvents handles synchronous end during subscribe', () => {
  const timers = fakeTimers();
  let calls = 0;
  const stop = subscribeUnifiEvents({
    subscribe: onEvent => {
      calls += 1;
      if (calls === 1) onEvent({ kind: 'end', state: 'lost' });
      return () => {};
    },
    baseDelayMs: 2000,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
    now: () => 0,
  });
  assert.equal(calls, 1);
  assert.equal(timers.scheduled.length, 1);
  assert.equal(timers.scheduled[0].delay, 2000);
  timers.scheduled[0].fn();
  assert.equal(calls, 2);
  stop();
});

test('overview formatters and stepped throughput chart paths handle normal and empty inputs', () => {
  assert.equal(formatUptime(null), '—');
  assert.equal(formatUptime(115461), '1d 8h 4m 21s');
  assert.equal(formatUptime(3665), '1h 1m 5s');
  assert.equal(formatUptime(42), '42s');

  assert.equal(formatBitrate(null), '—');
  assert.equal(formatBitrate(5_320_000), '5.32 Mbps');
  assert.equal(formatBitrate(66_300), '66.3 Kbps');
  assert.equal(formatBitrate(1_500_000_000), '1.50 Gbps');
  assert.equal(formatBitrate(500), '500 bps');

  assert.equal(formatBytes(null), '—');
  assert.equal(formatBytes(2_150_000_000_000), '2.15 TB');
  assert.equal(formatBytes(4_500_000_000), '4.50 GB');

  assert.equal(deviceKindLabel('gateway'), 'Gateway');
  assert.equal(deviceKindLabel('switch'), 'Switch');
  assert.equal(deviceKindLabel('ap'), 'Access point');
  assert.equal(deviceKindLabel('other'), 'Device');

  const empty = buildStepChartPaths([]);
  assert.equal(empty.rxLine, '');
  assert.equal(empty.maxBps, 0);

  const single = buildStepChartPaths([{ rx_bps: 2_000_000, tx_bps: 500_000 }], 200, 60);
  assert.match(single.rxLine, /^M 0 /);
  assert.match(single.rxArea, /Z$/);
  assert.equal(single.maxBps, 2_000_000);

  const multi = buildStepChartPaths([
    { rx_bps: 1_000_000, tx_bps: 100_000 },
    { rx_bps: 5_000_000, tx_bps: 250_000 },
    { rx_bps: 2_500_000, tx_bps: 150_000 },
  ], 300, 76);
  assert.equal(multi.maxBps, 5_000_000);
  assert.match(multi.rxLine, /V /);
  assert.match(multi.txLine, /V /);

  assert.equal(protectCameraUrl({ host: '192.168.1.1', port: 443 }, 'cam-1'), 'https://192.168.1.1/protect/devices/cam-1');
  assert.equal(protectCameraUrl({ host: '192.168.1.1', port: 8443 }, 'cam/1'), 'https://192.168.1.1:8443/protect/devices/cam%2F1');
  assert.equal(protectCameraUrl({ host: 'fd00::1', port: 443 }, 'cam-1'), 'https://[fd00::1]/protect/devices/cam-1');
  assert.equal(protectCameraUrl({ host: '' }, 'cam-1'), '');
  assert.equal(protectCameraUrl({ host: '192.168.1.1' }, ''), '');
});

test('throughput chart leaves gaps for unknown samples and keeps measured zero', () => {
  const gap = buildStepChartPaths([
    { rx_bps: 1000, tx_bps: null },
    { rx_bps: null, tx_bps: null },
    { rx_bps: 0, tx_bps: null },
  ], 300, 76);
  assert.equal(gap.rxLine, 'M 0 6 H 100 M 200 74 H 300');
  assert.equal(gap.rxArea, 'M 0 6 H 100 V 74 H 0 Z M 200 74 H 300 V 74 H 200 Z');
  assert.equal(gap.txLine, '');
  assert.equal(gap.txArea, '');
});

test('totalTraffic needs both counters', () => {
  assert.equal(totalTraffic(null), null);
  assert.equal(totalTraffic({ rx_bytes: 1000, tx_bytes: null }), null);
  assert.equal(totalTraffic({ rx_bytes: undefined, tx_bytes: 5 }), null);
  assert.equal(totalTraffic({ rx_bytes: 1000, tx_bytes: 0 }), 1000);
});

test('update status keeps unknown apart from up to date', () => {
  assert.equal(updateStatus(true).text, 'Up to date');
  assert.equal(updateStatus(false).text, 'Update available');
  assert.equal(updateStatus(null).text, 'Unknown');
  assert.equal(updateStatus(undefined).text, 'Unknown');

  assert.equal(fleetUpdateStatus(null).text, '—');
  assert.equal(fleetUpdateStatus({ devices_total: 0 }).text, '—');
  assert.equal(fleetUpdateStatus({ devices_total: 3, devices_updatable: 2, devices_update_unknown: 1 }).text, '2 updates');
  assert.equal(fleetUpdateStatus({ devices_total: 3, devices_updatable: 0, devices_update_unknown: 1 }).text, 'Unknown');
  assert.equal(fleetUpdateStatus({ devices_total: 3, devices_updatable: 0, devices_update_unknown: 0 }).text, 'Up to date');
});

test('liveState only says Live when the last refresh worked', () => {
  assert.equal(liveState({ online: true, snap: null, failed: false }), 'Connecting');
  assert.equal(liveState({ online: true, snap: null, failed: true }), 'Unavailable');
  assert.equal(liveState({ online: true, snap: {}, failed: false }), 'Live');
  assert.equal(liveState({ online: true, snap: {}, failed: true }), 'Stale');
  assert.equal(liveState({ online: false, snap: {}, failed: false }), 'Offline');
});

test('activeDeviceFilter falls back to all when the filter cannot be shown or matched', () => {
  const [gw, sw, ap] = ['gateway', 'switch', 'ap'].map(kind => ({ kind }));
  assert.equal(activeDeviceFilter([gw, sw, ap], 'ap'), 'ap');
  assert.equal(activeDeviceFilter([gw, sw, sw], 'ap'), 'all');
  assert.equal(activeDeviceFilter([gw, ap], 'ap'), 'all');
  assert.equal(activeDeviceFilter([], 'ap'), 'all');
});
